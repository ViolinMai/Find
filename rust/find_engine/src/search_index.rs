use std::collections::{HashMap, HashSet};
use std::fs::{self, File};
use std::io::{self, BufReader, BufWriter, Read, Write};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex, RwLock};
use std::time::{Instant, UNIX_EPOCH};

use rayon::prelude::*;
use regex::RegexBuilder;
use serde::de::{MapAccess, SeqAccess, Visitor};
use serde::Deserializer;

use crate::format_size;

pub const SKIP_INDEX_DIRS: &[&str] = &[
    ".cache",
    ".local",
    ".git",
    "node_modules",
    "__pycache__",
    "target",
    "build",
    "dist",
    "venv",
    ".venv",
    ".cargo",
    ".rustup",
    ".mozilla",
    ".thunderbird",
    ".steam",
    "Steam",
    "steamapps",
    ".wine",
    "proc",
    "sys",
    "dev",
    "run",
    "tmp",
    "var",
    "usr",
    "lib",
    "lib64",
    "etc",
    "boot",
    "srv",
    "opt",
    "timeshift",
    "lost+found",
    "$RECYCLE.BIN",
    "System Volume Information",
];

fn is_skipped_dir(name: &str) -> bool {
    if name.starts_with(".Trash") {
        return true;
    }
    SKIP_INDEX_DIRS.contains(&name)
}

const BIN_MAGIC: &[u8; 8] = b"FIDX0001";

#[derive(Clone, Copy, Debug)]
struct StrSpan {
    off: u32,
    len: u32,
}

#[derive(Clone, Debug)]
struct DirRecord {
    path: StrSpan,
    mtime: f64,
    files_start: u32,
    files_len: u32,
    dirs_start: u32,
    dirs_len: u32,
}

/// Ultra-compact flat-slab search index.
/// Replaces ~143 MB JSON / ~800+ MB Python dicts with ~35-55 MB contiguous memory.
#[derive(Default)]
struct ArenaIndex {
    /// Directory path strings
    path_slab: Vec<u8>,
    /// File/subdirectory basename strings
    name_slab: Vec<u8>,
    /// Flat array of name spans referenced by DirRecord.files_* and DirRecord.dirs_*
    entries: Vec<StrSpan>,
    /// Directory records
    dirs: Vec<DirRecord>,
    /// Maps directory path -> index in `dirs` (for incremental updates)
    path_to_dir: HashMap<u64, Vec<u32>>,
}

fn fnv1a_hash(bytes: &[u8]) -> u64 {
    let mut h: u64 = 0xcbf29ce484222325;
    for &b in bytes {
        h ^= b as u64;
        h = h.wrapping_mul(0x100000001b3);
    }
    h
}

impl ArenaIndex {
    #[inline]
    fn get_path(&self, span: StrSpan) -> &str {
        let s = span.off as usize;
        let e = s + span.len as usize;
        unsafe { std::str::from_utf8_unchecked(&self.path_slab[s..e]) }
    }

    #[inline]
    fn get_name(&self, span: StrSpan) -> &str {
        let s = span.off as usize;
        let e = s + span.len as usize;
        unsafe { std::str::from_utf8_unchecked(&self.name_slab[s..e]) }
    }

    fn push_path(&mut self, s: &str) -> StrSpan {
        let off = self.path_slab.len() as u32;
        self.path_slab.extend_from_slice(s.as_bytes());
        StrSpan {
            off,
            len: s.len() as u32,
        }
    }

    fn push_name(&mut self, s: &str) -> StrSpan {
        let off = self.name_slab.len() as u32;
        self.name_slab.extend_from_slice(s.as_bytes());
        StrSpan {
            off,
            len: s.len() as u32,
        }
    }

    fn find_dir_idx(&self, path: &str) -> Option<usize> {
        let h = fnv1a_hash(path.as_bytes());
        let bucket = self.path_to_dir.get(&h)?;
        for &idx in bucket {
            if self.get_path(self.dirs[idx as usize].path) == path {
                return Some(idx as usize);
            }
        }
        None
    }

    fn insert_or_replace_dir(&mut self, path: &str, mtime: f64, files: &[String], subdirs: &[String]) {
        if self.path_slab.len() + path.len() > u32::MAX as usize
            || self.entries.len() + files.len() + subdirs.len() > u32::MAX as usize
        {
            return;
        }
        let files_start = self.entries.len() as u32;
        for f in files {
            if self.name_slab.len() + f.len() > u32::MAX as usize {
                return;
            }
            let sp = self.push_name(f);
            self.entries.push(sp);
        }
        let files_len = files.len() as u32;

        let dirs_start = self.entries.len() as u32;
        for d in subdirs {
            if self.name_slab.len() + d.len() > u32::MAX as usize {
                return;
            }
            let sp = self.push_name(d);
            self.entries.push(sp);
        }
        let dirs_len = subdirs.len() as u32;

        if let Some(existing) = self.find_dir_idx(path) {
            let rec = &mut self.dirs[existing];
            rec.mtime = mtime;
            rec.files_start = files_start;
            rec.files_len = files_len;
            rec.dirs_start = dirs_start;
            rec.dirs_len = dirs_len;
        } else {
            let sp = self.push_path(path);
            let idx = self.dirs.len() as u32;
            self.dirs.push(DirRecord {
                path: sp,
                mtime,
                files_start,
                files_len,
                dirs_start,
                dirs_len,
            });
            let h = fnv1a_hash(path.as_bytes());
            self.path_to_dir.entry(h).or_default().push(idx);
        }
    }

    fn rebuild_lookup(&mut self) {
        self.path_to_dir.clear();
        self.path_to_dir.reserve(self.dirs.len());
        for (i, rec) in self.dirs.iter().enumerate() {
            let s = rec.path.off as usize;
            let e = s + rec.path.len as usize;
            let h = fnv1a_hash(&self.path_slab[s..e]);
            self.path_to_dir.entry(h).or_default().push(i as u32);
        }
    }

    /// Compacts slabs by dropping orphaned entry spans after many incremental updates.
    fn compact_if_bloated(&mut self) {
        let live_entries: usize = self
            .dirs
            .iter()
            .map(|d| d.files_len as usize + d.dirs_len as usize)
            .sum();
        if self.entries.len() <= live_entries.saturating_mul(2).max(10_000) {
            return;
        }
        let mut new_name_slab = Vec::with_capacity(self.name_slab.len());
        let mut new_entries = Vec::with_capacity(live_entries);
        for d in &mut self.dirs {
            let fs = new_entries.len() as u32;
            for i in d.files_start..(d.files_start + d.files_len) {
                let sp = self.entries[i as usize];
                let bytes = &self.name_slab[sp.off as usize..(sp.off + sp.len) as usize];
                let off = new_name_slab.len() as u32;
                new_name_slab.extend_from_slice(bytes);
                new_entries.push(StrSpan { off, len: sp.len });
            }
            d.files_start = fs;

            let ds = new_entries.len() as u32;
            for i in d.dirs_start..(d.dirs_start + d.dirs_len) {
                let sp = self.entries[i as usize];
                let bytes = &self.name_slab[sp.off as usize..(sp.off + sp.len) as usize];
                let off = new_name_slab.len() as u32;
                new_name_slab.extend_from_slice(bytes);
                new_entries.push(StrSpan { off, len: sp.len });
            }
            d.dirs_start = ds;
        }
        self.name_slab = new_name_slab;
        self.entries = new_entries;
    }

    fn save_bin(&self, path: &Path) -> io::Result<()> {
        if let Some(parent) = path.parent() {
            fs::create_dir_all(parent)?;
        }
        let tmp = path.with_extension(format!("bin.tmp.{}", std::process::id()));
        let res = (|| -> io::Result<()> {
            let f = File::create(&tmp)?;
            let mut w = BufWriter::with_capacity(256 * 1024, f);
            w.write_all(BIN_MAGIC)?;
            w.write_all(&(self.path_slab.len() as u64).to_le_bytes())?;
            w.write_all(&(self.name_slab.len() as u64).to_le_bytes())?;
            w.write_all(&(self.entries.len() as u64).to_le_bytes())?;
            w.write_all(&(self.dirs.len() as u64).to_le_bytes())?;
            w.write_all(&self.path_slab)?;
            w.write_all(&self.name_slab)?;
            for sp in &self.entries {
                w.write_all(&sp.off.to_le_bytes())?;
                w.write_all(&sp.len.to_le_bytes())?;
            }
            for d in &self.dirs {
                w.write_all(&d.path.off.to_le_bytes())?;
                w.write_all(&d.path.len.to_le_bytes())?;
                w.write_all(&d.mtime.to_le_bytes())?;
                w.write_all(&d.files_start.to_le_bytes())?;
                w.write_all(&d.files_len.to_le_bytes())?;
                w.write_all(&d.dirs_start.to_le_bytes())?;
                w.write_all(&d.dirs_len.to_le_bytes())?;
            }
            w.flush()?;
            let inner = w.into_inner().map_err(|e| e.into_error())?;
            inner.sync_all()?;
            drop(inner);
            fs::rename(&tmp, path)?;
            Ok(())
        })();
        if res.is_err() {
            let _ = fs::remove_file(&tmp);
        }
        res
    }

    fn load_bin(path: &Path) -> io::Result<Self> {
        let f = File::open(path)?;
        let mut r = BufReader::with_capacity(256 * 1024, f);
        let mut magic = [0u8; 8];
        r.read_exact(&mut magic)?;
        if &magic != BIN_MAGIC {
            return Err(io::Error::new(io::ErrorKind::InvalidData, "bad index magic"));
        }
        let read_u64 = |rr: &mut BufReader<File>| -> io::Result<u64> {
            let mut b = [0u8; 8];
            rr.read_exact(&mut b)?;
            Ok(u64::from_le_bytes(b))
        };
        let path_slab_len = read_u64(&mut r)? as usize;
        let name_slab_len = read_u64(&mut r)? as usize;
        let entries_len = read_u64(&mut r)? as usize;
        let dirs_len = read_u64(&mut r)? as usize;

        let mut path_slab = vec![0u8; path_slab_len];
        r.read_exact(&mut path_slab)?;
        let mut name_slab = vec![0u8; name_slab_len];
        r.read_exact(&mut name_slab)?;

        let mut raw_entries = vec![0u8; entries_len * 8];
        r.read_exact(&mut raw_entries)?;
        let mut entries = Vec::with_capacity(entries_len);
        for chunk in raw_entries.chunks_exact(8) {
            let off = u32::from_le_bytes(chunk[0..4].try_into().unwrap());
            let len = u32::from_le_bytes(chunk[4..8].try_into().unwrap());
            entries.push(StrSpan { off, len });
        }

        let mut raw_dirs = vec![0u8; dirs_len * 32];
        r.read_exact(&mut raw_dirs)?;
        let mut dirs = Vec::with_capacity(dirs_len);
        for chunk in raw_dirs.chunks_exact(32) {
            let p_off = u32::from_le_bytes(chunk[0..4].try_into().unwrap());
            let p_len = u32::from_le_bytes(chunk[4..8].try_into().unwrap());
            let mtime = f64::from_le_bytes(chunk[8..16].try_into().unwrap());
            let files_start = u32::from_le_bytes(chunk[16..20].try_into().unwrap());
            let files_len = u32::from_le_bytes(chunk[20..24].try_into().unwrap());
            let dirs_start = u32::from_le_bytes(chunk[24..28].try_into().unwrap());
            let dirs_len = u32::from_le_bytes(chunk[28..32].try_into().unwrap());
            dirs.push(DirRecord {
                path: StrSpan { off: p_off, len: p_len },
                mtime,
                files_start,
                files_len,
                dirs_start,
                dirs_len,
            });
        }

        let mut idx = ArenaIndex {
            path_slab,
            name_slab,
            entries,
            dirs,
            path_to_dir: HashMap::new(),
        };
        idx.rebuild_lookup();
        Ok(idx)
    }

    /// Streams legacy index_cache.json directly into the flat arena WITHOUT building a Value tree in RAM!
    fn load_legacy_json_streaming(path: &Path) -> io::Result<Self> {
        struct DirMetaVisitor<'a> {
            arena: &'a mut ArenaIndex,
            dir_path: String,
        }

        struct StringVecVisitor<'a> {
            slab: &'a mut Vec<u8>,
            entries: &'a mut Vec<StrSpan>,
        }

        impl<'de, 'a> Visitor<'de> for StringVecVisitor<'a> {
            type Value = (u32, u32);
            fn expecting(&self, formatter: &mut std::fmt::Formatter) -> std::fmt::Result {
                formatter.write_str("list of strings")
            }
            fn visit_seq<A: SeqAccess<'de>>(self, mut seq: A) -> Result<Self::Value, A::Error> {
                let start = self.entries.len() as u32;
                let mut count = 0u32;
                while let Some(s) = seq.next_element::<String>()? {
                    if self.slab.len() + s.len() <= u32::MAX as usize && self.entries.len() < u32::MAX as usize {
                        let off = self.slab.len() as u32;
                        self.slab.extend_from_slice(s.as_bytes());
                        self.entries.push(StrSpan { off, len: s.len() as u32 });
                        count += 1;
                    }
                }
                Ok((start, count))
            }
        }

        struct SpanListSeed<'a> {
            slab: &'a mut Vec<u8>,
            entries: &'a mut Vec<StrSpan>,
        }
        impl<'de, 'a> serde::de::DeserializeSeed<'de> for SpanListSeed<'a> {
            type Value = (u32, u32);
            fn deserialize<D: Deserializer<'de>>(self, deserializer: D) -> Result<Self::Value, D::Error> {
                deserializer.deserialize_seq(StringVecVisitor {
                    slab: self.slab,
                    entries: self.entries,
                })
            }
        }

        impl<'de, 'a> Visitor<'de> for DirMetaVisitor<'a> {
            type Value = ();
            fn expecting(&self, formatter: &mut std::fmt::Formatter) -> std::fmt::Result {
                formatter.write_str("dir metadata object")
            }
            fn visit_map<A: MapAccess<'de>>(self, mut map: A) -> Result<(), A::Error> {
                let mut mtime = 0.0f64;
                let mut files_start = 0u32;
                let mut files_len = 0u32;
                let mut dirs_start = 0u32;
                let mut dirs_len = 0u32;
                while let Some(k) = map.next_key::<String>()? {
                    match k.as_str() {
                        "mtime" => {
                            mtime = map.next_value::<f64>().unwrap_or(0.0);
                        }
                        "files" => {
                            let (s, l) = map.next_value_seed(SpanListSeed {
                                slab: &mut self.arena.name_slab,
                                entries: &mut self.arena.entries,
                            })?;
                            files_start = s;
                            files_len = l;
                        }
                        "dirs" => {
                            let (s, l) = map.next_value_seed(SpanListSeed {
                                slab: &mut self.arena.name_slab,
                                entries: &mut self.arena.entries,
                            })?;
                            dirs_start = s;
                            dirs_len = l;
                        }
                        _ => {
                            let _ = map.next_value::<serde::de::IgnoredAny>()?;
                        }
                    }
                }
                if self.arena.path_slab.len() + self.dir_path.len() <= u32::MAX as usize {
                    let sp = self.arena.push_path(&self.dir_path);
                    self.arena.dirs.push(DirRecord {
                        path: sp,
                        mtime,
                        files_start,
                        files_len,
                        dirs_start,
                        dirs_len,
                    });
                }
                Ok(())
            }
        }

        struct DirMetaSeed<'a> {
            arena: &'a mut ArenaIndex,
            dir_path: String,
        }
        impl<'de, 'a> serde::de::DeserializeSeed<'de> for DirMetaSeed<'a> {
            type Value = ();
            fn deserialize<D: Deserializer<'de>>(self, deserializer: D) -> Result<(), D::Error> {
                deserializer.deserialize_map(DirMetaVisitor {
                    arena: self.arena,
                    dir_path: self.dir_path,
                })
            }
        }

        struct RootVisitor<'a>(&'a mut ArenaIndex);
        impl<'de, 'a> Visitor<'de> for RootVisitor<'a> {
            type Value = ();
            fn expecting(&self, formatter: &mut std::fmt::Formatter) -> std::fmt::Result {
                formatter.write_str("root index object")
            }
            fn visit_map<A: MapAccess<'de>>(self, mut map: A) -> Result<(), A::Error> {
                while let Some(dir_path) = map.next_key::<String>()? {
                    map.next_value_seed(DirMetaSeed {
                        arena: self.0,
                        dir_path,
                    })?;
                }
                Ok(())
            }
        }

        let file = File::open(path)?;
        let reader = BufReader::with_capacity(512 * 1024, file);
        let mut de = serde_json::Deserializer::from_reader(reader);
        let mut arena = ArenaIndex::default();
        de.deserialize_map(RootVisitor(&mut arena))
            .map_err(|e| io::Error::new(io::ErrorKind::InvalidData, e))?;
        arena.rebuild_lookup();
        Ok(arena)
    }

    fn total_files(&self) -> usize {
        self.dirs.iter().map(|d| d.files_len as usize).sum()
    }
}

#[derive(Clone, Debug)]
pub struct SearchHit {
    pub name: String,
    pub path: String,
    pub is_dir: bool,
    pub size: String,
}

#[derive(Clone, Debug)]
pub struct IndexStats {
    pub dirs: usize,
    pub files: usize,
    pub updated_dirs: usize,
    pub elapsed_ms: f64,
    pub path_slab_bytes: usize,
    pub name_slab_bytes: usize,
}

pub struct SearchIndex {
    cache_dir: PathBuf,
    bin_file: PathBuf,
    json_file: PathBuf,
    arena: RwLock<ArenaIndex>,
    active_token: AtomicU64,
    load_lock: Mutex<()>,
    loaded: RwLock<bool>,
}

fn dir_mtime_f64(path: &Path) -> Option<f64> {
    let meta = fs::metadata(path).ok()?;
    let modified = meta.modified().ok()?;
    Some(
        modified
            .duration_since(UNIX_EPOCH)
            .ok()
            .map(|d| d.as_secs_f64())
            .unwrap_or(0.0),
    )
}

fn walk_collect_dirs(root: &Path, out: &mut Vec<(String, f64, Vec<String>, Vec<String>)>, known_mtimes: &HashMap<String, f64>) {
    let mut stack = vec![root.to_path_buf()];
    while let Some(cur) = stack.pop() {
        let cur_str = cur.to_string_lossy().into_owned();
        let Ok(rd) = fs::read_dir(&cur) else {
            continue;
        };
        let cur_mtime = dir_mtime_f64(&cur).unwrap_or(0.0);
        let unchanged = known_mtimes
            .get(&cur_str)
            .map(|&old| (old - cur_mtime).abs() < 1e-6)
            .unwrap_or(false);

        let mut files = Vec::new();
        let mut subdirs = Vec::new();
        for ent in rd.flatten() {
            let name = ent.file_name().to_string_lossy().into_owned();
            let Ok(ft) = ent.file_type() else {
                continue;
            };
            if ft.is_dir() {
                if !is_skipped_dir(&name) {
                    stack.push(ent.path());
                    if !unchanged {
                        subdirs.push(name);
                    }
                }
            } else if !unchanged {
                files.push(name);
            }
        }
        if !unchanged {
            out.push((cur_str, cur_mtime, files, subdirs));
        }
    }
}

fn stem_of(name: &str) -> &str {
    match name.rfind('.') {
        Some(idx) if idx > 0 => &name[..idx],
        _ => name,
    }
}

fn ext_lower_of(name: &str) -> Option<String> {
    let idx = name.rfind('.')?;
    if idx == 0 {
        return None;
    }
    Some(name[idx..].to_ascii_lowercase())
}

fn build_allowed_exts(ext_filter: &str) -> HashSet<String> {
    let mut set = HashSet::new();
    let trimmed = ext_filter.trim();
    if trimmed.is_empty() {
        return set;
    }
    for part in trimmed.split(|c: char| c == ',' || c == ';' || c.is_whitespace()) {
        let clean = part.trim().trim_start_matches('*').to_ascii_lowercase();
        if clean.is_empty() {
            continue;
        }
        if clean.starts_with('.') {
            set.insert(clean);
        } else {
            set.insert(format!(".{}", clean));
        }
    }
    set
}

#[inline]
fn contains_ascii_case_insensitive(haystack: &str, needle_lower: &str) -> bool {
    if needle_lower.is_empty() {
        return true;
    }
    if haystack.is_ascii() && needle_lower.is_ascii() {
        let hb = haystack.as_bytes();
        let nb = needle_lower.as_bytes();
        if nb.len() > hb.len() {
            return false;
        }
        return hb
            .windows(nb.len())
            .any(|w| w.iter().zip(nb.iter()).all(|(a, b)| a.to_ascii_lowercase() == *b));
    }
    haystack.to_lowercase().contains(needle_lower)
}

impl SearchIndex {
    pub fn new(cache_dir: PathBuf) -> Arc<Self> {
        let bin_file = cache_dir.join("index_cache.bin");
        let json_file = cache_dir.join("index_cache.json");
        Arc::new(Self {
            cache_dir,
            bin_file,
            json_file,
            arena: RwLock::new(ArenaIndex::default()),
            active_token: AtomicU64::new(0),
            load_lock: Mutex::new(()),
            loaded: RwLock::new(false),
        })
    }

    pub fn new_token(&self) -> u64 {
        self.active_token.fetch_add(1, Ordering::AcqRel) + 1
    }

    pub fn cancel(&self) {
        self.active_token.fetch_add(1, Ordering::AcqRel);
    }

    #[inline]
    fn is_cancelled(&self, token: u64) -> bool {
        token != 0 && self.active_token.load(Ordering::Acquire) != token
    }

    pub fn dir_count(&self) -> usize {
        self.arena.read().map(|a| a.dirs.len()).unwrap_or(0)
    }

    pub fn load_from_disk(&self) -> io::Result<IndexStats> {
        let _g = self.load_lock.lock().unwrap_or_else(|e| e.into_inner());
        let t0 = Instant::now();

        // Clean up any stale temp files left by crashed legacy Python indexers
        if let Ok(rd) = fs::read_dir(&self.cache_dir) {
            for ent in rd.flatten() {
                let name = ent.file_name().to_string_lossy().into_owned();
                if name.starts_with("index_cache.tmp.") || name.starts_with("index_cache.bin.tmp.") {
                    let _ = fs::remove_file(ent.path());
                }
            }
        }

        let loaded_arena = if self.bin_file.is_file() {
            match ArenaIndex::load_bin(&self.bin_file) {
                Ok(a) => a,
                Err(_) if self.json_file.is_file() => {
                    let a = ArenaIndex::load_legacy_json_streaming(&self.json_file)?;
                    let _ = a.save_bin(&self.bin_file);
                    a
                }
                Err(e) => return Err(e),
            }
        } else if self.json_file.is_file() {
            let a = ArenaIndex::load_legacy_json_streaming(&self.json_file)?;
            let _ = a.save_bin(&self.bin_file);
            a
        } else {
            ArenaIndex::default()
        };

        let stats = IndexStats {
            dirs: loaded_arena.dirs.len(),
            files: loaded_arena.total_files(),
            updated_dirs: 0,
            elapsed_ms: t0.elapsed().as_secs_f64() * 1000.0,
            path_slab_bytes: loaded_arena.path_slab.len(),
            name_slab_bytes: loaded_arena.name_slab.len(),
        };

        if let Ok(mut w) = self.arena.write() {
            *w = loaded_arena;
        }
        if let Ok(mut fl) = self.loaded.write() {
            *fl = true;
        }
        Ok(stats)
    }

    pub fn build_incremental(&self, root_paths: &[String]) -> io::Result<IndexStats> {
        // Ensure initial index is loaded once before incremental merge
        if !*self.loaded.read().unwrap_or_else(|e| e.into_inner()) {
            let _ = self.load_from_disk();
        }
        let t0 = Instant::now();

        // Snapshot known directory mtimes once
        let known_mtimes: HashMap<String, f64> = {
            let r = self.arena.read().unwrap_or_else(|e| e.into_inner());
            let mut m = HashMap::with_capacity(r.dirs.len());
            for rec in &r.dirs {
                m.insert(r.get_path(rec.path).to_string(), rec.mtime);
            }
            m
        };

        // Scan roots in parallel
        let updates_nested: Vec<Vec<(String, f64, Vec<String>, Vec<String>)>> = root_paths
            .par_iter()
            .map(|rp| {
                let mut local = Vec::new();
                let p = Path::new(rp);
                if p.exists() && p.is_dir() {
                    walk_collect_dirs(p, &mut local, &known_mtimes);
                }
                local
            })
            .collect();

        let mut updated_dirs = 0usize;
        {
            let mut w = self.arena.write().unwrap_or_else(|e| e.into_inner());
            for batch in &updates_nested {
                for (dp, mt, files, subdirs) in batch {
                    w.insert_or_replace_dir(dp, *mt, files, subdirs);
                    updated_dirs += 1;
                }
            }
            if updated_dirs > 0 {
                w.compact_if_bloated();
                let _ = w.save_bin(&self.bin_file);
            }
            let stats = IndexStats {
                dirs: w.dirs.len(),
                files: w.total_files(),
                updated_dirs,
                elapsed_ms: t0.elapsed().as_secs_f64() * 1000.0,
                path_slab_bytes: w.path_slab.len(),
                name_slab_bytes: w.name_slab.len(),
            };
            return Ok(stats);
        }
    }

    pub fn query(
        &self,
        token: u64,
        search_text: &str,
        scope: &str,
        current_dir: &str,
        match_mode: &str,
        target_type: &str,
        ext_filter: &str,
        max_results: usize,
    ) -> Vec<SearchHit> {
        let raw_q = search_text.trim();
        if raw_q.is_empty() || self.is_cancelled(token) {
            return Vec::new();
        }
        let q_lower = raw_q.to_lowercase();
        let allowed_exts = build_allowed_exts(ext_filter);
        let regex_opt = if match_mode == "regex" {
            match RegexBuilder::new(raw_q).case_insensitive(true).build() {
                Ok(re) => Some(re),
                Err(_) => return Vec::new(),
            }
        } else {
            None
        };

        let matches = |name: &str, is_dir: bool| -> bool {
            if target_type == "folders" && !is_dir {
                return false;
            }
            if target_type == "files" && is_dir {
                return false;
            }
            if !allowed_exts.is_empty() {
                if is_dir {
                    return false;
                }
                match ext_lower_of(name) {
                    Some(ext) if allowed_exts.contains(&ext) => {}
                    _ => return false,
                }
            }
            match match_mode {
                "exact" => {
                    let nl = name.to_lowercase();
                    nl == q_lower || (!is_dir && stem_of(name).to_lowercase() == q_lower)
                }
                "starts_with" => {
                    let nl = name.to_lowercase();
                    nl.starts_with(&q_lower)
                        || (!is_dir && stem_of(name).to_lowercase().starts_with(&q_lower))
                }
                "ends_with" => {
                    let nl = name.to_lowercase();
                    nl.ends_with(&q_lower)
                        || (!is_dir && stem_of(name).to_lowercase().ends_with(&q_lower))
                }
                "regex" => regex_opt
                    .as_ref()
                    .map(|re| re.is_match(name))
                    .unwrap_or(false),
                _ => contains_ascii_case_insensitive(name, &q_lower),
            }
        };

        let make_hit = |full_p: String, name: String, is_dir: bool| -> SearchHit {
            let size = if !is_dir {
                fs::metadata(&full_p)
                    .map(|m| format_size(m.len()))
                    .unwrap_or_default()
            } else {
                String::new()
            };
            SearchHit {
                name,
                path: full_p,
                is_dir,
                size,
            }
        };

        let is_special = current_dir.is_empty()
            || matches!(
                current_dir,
                "recent://" | "trash://" | "favorites://" | "mediahub://"
            )
            || current_dir.starts_with("analyzer://");
        let clean_curr = current_dir
            .strip_prefix("analyzer://")
            .unwrap_or(current_dir);

        let mut results = Vec::with_capacity(max_results.min(256));
        let mut seen = HashSet::with_capacity(max_results.min(256));

        // Scope 1: current_only
        if scope == "current_only" && !clean_curr.is_empty() && Path::new(clean_curr).is_dir() {
            if let Ok(rd) = fs::read_dir(clean_curr) {
                for ent in rd.flatten() {
                    if self.is_cancelled(token) {
                        return Vec::new();
                    }
                    let name = ent.file_name().to_string_lossy().into_owned();
                    let is_d = ent.file_type().map(|ft| ft.is_dir()).unwrap_or(false);
                    if matches(&name, is_d) {
                        let fp = ent.path().to_string_lossy().into_owned();
                        if seen.insert(fp.clone()) {
                            results.push(make_hit(fp, name, is_d));
                            if results.len() >= max_results {
                                break;
                            }
                        }
                    }
                }
            }
            return results;
        }

        // Scope 2: here / recursive live walk
        if (scope == "here" || scope == "recursive")
            && !clean_curr.is_empty()
            && !is_special
            && Path::new(clean_curr).is_dir()
        {
            let mut stack = vec![PathBuf::from(clean_curr)];
            while let Some(dir) = stack.pop() {
                if self.is_cancelled(token) {
                    return Vec::new();
                }
                let Ok(rd) = fs::read_dir(&dir) else {
                    continue;
                };
                let mut subdirs_to_push = Vec::new();
                for ent in rd.flatten() {
                    let name = ent.file_name().to_string_lossy().into_owned();
                    let Ok(ft) = ent.file_type() else {
                        continue;
                    };
                    if ft.is_dir() {
                        if is_skipped_dir(&name) {
                            continue;
                        }
                        let fp = ent.path().to_string_lossy().into_owned();
                        if matches(&name, true) && seen.insert(fp.clone()) {
                            results.push(make_hit(fp, name, true));
                            if results.len() >= max_results {
                                return results;
                            }
                        }
                        subdirs_to_push.push(ent.path());
                    } else if matches(&name, false) {
                        let fp = ent.path().to_string_lossy().into_owned();
                        if seen.insert(fp.clone()) {
                            results.push(make_hit(fp, name, false));
                            if results.len() >= max_results {
                                return results;
                            }
                        }
                    }
                }
                // Push reversed for deterministic top-down order
                for sd in subdirs_to_push.into_iter().rev() {
                    stack.push(sd);
                }
            }
            return results;
        }

        // Scope 3: everywhere across compact arena
        let Ok(arena) = self.arena.read() else {
            return Vec::new();
        };
        for (idx, rec) in arena.dirs.iter().enumerate() {
            if idx & 4095 == 0 && self.is_cancelled(token) {
                return Vec::new();
            }
            let dir_path = arena.get_path(rec.path);
            if let Some(dir_name) = Path::new(dir_path).file_name().and_then(|s| s.to_str()) {
                if !dir_name.is_empty() && matches(dir_name, true) && seen.insert(dir_path.to_string()) {
                    results.push(make_hit(dir_path.to_string(), dir_name.to_string(), true));
                    if results.len() >= max_results {
                        break;
                    }
                }
            }

            let d_end = (rec.dirs_start + rec.dirs_len) as usize;
            for i in (rec.dirs_start as usize)..d_end {
                let name = arena.get_name(arena.entries[i]);
                if matches(name, true) {
                    let fp = if dir_path == "/" {
                        format!("/{}", name)
                    } else {
                        format!("{}/{}", dir_path, name)
                    };
                    if seen.insert(fp.clone()) {
                        results.push(make_hit(fp, name.to_string(), true));
                        if results.len() >= max_results {
                            break;
                        }
                    }
                }
            }
            if results.len() >= max_results {
                break;
            }

            let f_end = (rec.files_start + rec.files_len) as usize;
            for i in (rec.files_start as usize)..f_end {
                let name = arena.get_name(arena.entries[i]);
                if matches(name, false) {
                    let fp = if dir_path == "/" {
                        format!("/{}", name)
                    } else {
                        format!("{}/{}", dir_path, name)
                    };
                    if seen.insert(fp.clone()) {
                        results.push(make_hit(fp, name.to_string(), false));
                        if results.len() >= max_results {
                            break;
                        }
                    }
                }
            }
            if results.len() >= max_results {
                break;
            }
        }
        results
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_arena_roundtrip_and_query() {
        let tmp = std::env::temp_dir().join(format!("find_sidx_test_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("sub")).unwrap();
        fs::write(tmp.join("Blue Box - 01.mkv"), b"abc").unwrap();
        fs::write(tmp.join("sub/notes.txt"), b"def").unwrap();

        let idx = SearchIndex::new(tmp.clone());
        let st = idx.build_incremental(&[tmp.to_string_lossy().into_owned()]).unwrap();
        assert!(st.dirs >= 2);
        assert!(st.files >= 2);

        let hits = idx.query(0, "blue", "everywhere", "", "contains", "all", "", 50);
        assert_eq!(hits.len(), 1);
        assert_eq!(hits[0].name, "Blue Box - 01.mkv");

        let re_hits = idx.query(0, r"^.*\.mkv$", "everywhere", "", "regex", "files", "", 50);
        assert_eq!(re_hits.len(), 1);

        let ext_hits = idx.query(0, "note", "everywhere", "", "contains", "files", "*.txt", 50);
        assert_eq!(ext_hits.len(), 1);

        // Reload from binary cache
        let idx2 = SearchIndex::new(tmp.clone());
        let st2 = idx2.load_from_disk().unwrap();
        assert_eq!(st2.dirs, st.dirs);
        let hits2 = idx2.query(0, "blue", "everywhere", "", "contains", "all", "", 50);
        assert_eq!(hits2.len(), 1);

        let _ = fs::remove_dir_all(&tmp);
    }
}
