use std::cmp::Reverse;
use std::collections::{BinaryHeap, HashMap, HashSet};
use std::fs;
use std::os::unix::fs::MetadataExt;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{Instant, UNIX_EPOCH};

use rayon::prelude::*;

use crate::dir_scan::{ext_of_lower, format_local_dt, get_existing_thumbnail_path, IconResolver};
use crate::format_size;

const SKIP_VIRTUAL_PREFIXES: &[&str] = &["/proc", "/sys", "/dev", "/run"];

const RECENT_SKIP_DIRS: &[&str] = &[
    ".cache",
    ".local",
    ".config",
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

static ACTIVE_FOLDER_SIZE_TOKEN: AtomicU64 = AtomicU64::new(0);

pub fn next_folder_size_token() -> u64 {
    ACTIVE_FOLDER_SIZE_TOKEN.fetch_add(1, Ordering::AcqRel) + 1
}

pub fn set_folder_size_token(token: u64) {
    ACTIVE_FOLDER_SIZE_TOKEN.store(token, Ordering::Release);
}

fn dir_size_same_dev(dir_path: &Path) -> u64 {
    let Ok(root_meta) = fs::symlink_metadata(dir_path) else {
        return 0;
    };
    let root_dev = root_meta.dev();
    let mut total = 0u64;
    let mut stack = vec![dir_path.to_path_buf()];
    while let Some(curr) = stack.pop() {
        let s = curr.to_string_lossy();
        if SKIP_VIRTUAL_PREFIXES.iter().any(|p| s.as_ref() == *p) {
            continue;
        }
        let Ok(rd) = fs::read_dir(&curr) else {
            continue;
        };
        for ent in rd.flatten() {
            let Ok(ft) = ent.file_type() else {
                continue;
            };
            if ft.is_symlink() {
                continue;
            }
            if ft.is_file() {
                if let Ok(m) = ent.metadata() {
                    total = total.saturating_add(m.len());
                }
            } else if ft.is_dir() {
                if let Ok(m) = ent.metadata() {
                    if m.dev() == root_dev {
                        stack.push(ent.path());
                    }
                }
            }
        }
    }
    total
}

#[derive(Clone, Debug)]
pub struct StorageEntry {
    pub name: String,
    pub path: String,
    pub is_dir: bool,
    pub size: String,
    pub modified: String,
    pub created: String,
    pub icon: String,
    pub file_type: String,
    pub raw_size: u64,
    pub raw_mod: f64,
    pub raw_created: f64,
    pub thumb: String,
    pub size_ratio: f64,
    pub percent_str: String,
    pub needs_app_icon_fallback: bool,
}

pub fn analyze_storage(
    target_dir: &str,
    show_hidden: bool,
    thumbs_dir: &Path,
    icon_resolver: &IconResolver,
    custom_ext_icons: &HashMap<String, String>,
    cached_folder_sizes: &HashMap<String, u64>,
) -> (Vec<StorageEntry>, u64, Vec<(String, u64)>) {
    let Ok(rd) = fs::read_dir(target_dir) else {
        return (Vec::new(), 0, Vec::new());
    };

    let mut children = Vec::new();
    for ent in rd.flatten() {
        let name = ent.file_name().to_string_lossy().into_owned();
        if !show_hidden && name.starts_with('.') {
            continue;
        }
        let p = ent.path();
        let ps = p.to_string_lossy().into_owned();
        if SKIP_VIRTUAL_PREFIXES.iter().any(|vp| ps == *vp) {
            continue;
        }
        children.push((name, p, ps));
    }

    let computed: Vec<Option<(u64, String, String, bool, f64, f64, bool)>> = children
        .par_iter()
        .map(|(name, p, ps)| {
            let m = fs::symlink_metadata(p).ok()?;
            let is_dir = m.is_dir();
            let rm = m
                .modified()
                .ok()
                .and_then(|t| t.duration_since(UNIX_EPOCH).ok())
                .map(|d| d.as_secs_f64())
                .unwrap_or(0.0);
            let rc = m
                .created()
                .ok()
                .and_then(|t| t.duration_since(UNIX_EPOCH).ok())
                .map(|d| d.as_secs_f64())
                .unwrap_or_else(|| m.ctime() as f64);
            if is_dir {
                if let Some(&cached) = cached_folder_sizes.get(ps) {
                    Some((cached, name.clone(), ps.clone(), true, rm, rc, false))
                } else {
                    let sz = dir_size_same_dev(p);
                    Some((sz, name.clone(), ps.clone(), true, rm, rc, true))
                }
            } else {
                Some((m.len(), name.clone(), ps.clone(), false, rm, rc, false))
            }
        })
        .collect();

    let mut raw_items: Vec<(u64, String, String, bool, f64, f64)> = Vec::new();
    let mut new_cache_entries: Vec<(String, u64)> = Vec::new();
    let mut total_bytes = 0u64;
    for item in computed.into_iter().flatten() {
        let (sz, name, ps, is_dir, rm, rc, was_computed) = item;
        total_bytes = total_bytes.saturating_add(sz);
        if was_computed {
            new_cache_entries.push((ps.clone(), sz));
        }
        raw_items.push((sz, name, ps, is_dir, rm, rc));
    }

    raw_items.sort_by(|a, b| b.0.cmp(&a.0));
    let safe_total = total_bytes.max(1) as f64;
    let mut entries = Vec::with_capacity(raw_items.len());
    for (sz, name, ps, is_dir, rm, rc) in raw_items {
        let (icon, ftype, needs_fb) = icon_resolver.resolve(
            &name,
            is_dir,
            false,
            "📁",
            "📄",
            "🖼️",
            "🎬",
            custom_ext_icons,
        );
        let ratio = if total_bytes > 0 {
            (sz as f64 / safe_total).clamp(0.0, 1.0)
        } else {
            0.0
        };
        let thumb = if !is_dir {
            let nl = name.to_lowercase();
            let ext = ext_of_lower(&nl);
            get_existing_thumbnail_path(&ps, &name, ext, sz, rm, thumbs_dir)
        } else {
            String::new()
        };
        entries.push(StorageEntry {
            name,
            path: ps,
            is_dir,
            size: format_size(sz),
            modified: format_local_dt(rm),
            created: format_local_dt(rc),
            icon,
            file_type: ftype,
            raw_size: sz,
            raw_mod: rm,
            raw_created: rc,
            thumb,
            size_ratio: (ratio * 10000.0).round() / 10000.0,
            percent_str: format!("{:.1}%", ratio * 100.0),
            needs_app_icon_fallback: needs_fb,
        });
    }

    (entries, total_bytes, new_cache_entries)
}

pub fn calc_folder_size(dir_path: &str, token: u64, deadline_ms: u64, max_files: usize) -> Option<u64> {
    if token != 0 && ACTIVE_FOLDER_SIZE_TOKEN.load(Ordering::Acquire) != token {
        return None;
    }
    let start = Instant::now();
    let mut total = 0u64;
    let mut visited = 0usize;
    let mut stack = vec![PathBuf::from(dir_path)];
    while let Some(curr) = stack.pop() {
        if token != 0 && ACTIVE_FOLDER_SIZE_TOKEN.load(Ordering::Acquire) != token {
            return None;
        }
        if start.elapsed().as_millis() as u64 > deadline_ms || visited > max_files {
            break;
        }
        let Ok(rd) = fs::read_dir(&curr) else {
            continue;
        };
        for ent in rd.flatten() {
            let Ok(ft) = ent.file_type() else {
                continue;
            };
            if ft.is_symlink() {
                continue;
            }
            if ft.is_dir() {
                stack.push(ent.path());
            } else if ft.is_file() {
                visited += 1;
                if let Ok(m) = ent.metadata() {
                    total = total.saturating_add(m.len());
                }
                if visited > max_files {
                    break;
                }
            }
        }
    }
    if token != 0 && ACTIVE_FOLDER_SIZE_TOKEN.load(Ordering::Acquire) != token {
        return None;
    }
    Some(total)
}

pub fn calc_multi_selection_size(paths: &[String]) -> (u64, u64, u64) {
    paths
        .par_iter()
        .map(|p| {
            let pb = Path::new(p);
            let Ok(meta) = fs::symlink_metadata(pb) else {
                return (0u64, 0u64, 0u64);
            };
            if meta.file_type().is_symlink() {
                (0, 1, 0)
            } else if meta.is_file() {
                (meta.len(), 1, 0)
            } else if meta.is_dir() {
                let mut b = 0u64;
                let mut stack = vec![pb.to_path_buf()];
                while let Some(curr) = stack.pop() {
                    let Ok(rd) = fs::read_dir(&curr) else { continue };
                    for ent in rd.flatten() {
                        let Ok(ft) = ent.file_type() else { continue };
                        if ft.is_symlink() {
                            continue;
                        }
                        if ft.is_dir() {
                            stack.push(ent.path());
                        } else if ft.is_file() {
                            if let Ok(m) = ent.metadata() {
                                b = b.saturating_add(m.len());
                            }
                        }
                    }
                }
                (b, 0, 1)
            } else {
                (0, 0, 0)
            }
        })
        .reduce(|| (0, 0, 0), |a, b| (a.0 + b.0, a.1 + b.1, a.2 + b.2))
}

pub fn calc_trash_size(trash_dirs: &[String]) -> (u64, u64) {
    let mut seen = HashSet::new();
    let mut total_bytes = 0u64;
    let mut count = 0u64;
    for td in trash_dirs {
        let Ok(rd) = fs::read_dir(td) else { continue };
        for ent in rd.flatten() {
            let p = ent.path();
            let ps = p.to_string_lossy().into_owned();
            if !seen.insert(ps) {
                continue;
            }
            count += 1;
            let Ok(meta) = fs::symlink_metadata(&p) else { continue };
            if meta.file_type().is_symlink() {
                continue;
            }
            if meta.is_file() {
                total_bytes = total_bytes.saturating_add(meta.len());
            } else if meta.is_dir() {
                let mut stack = vec![p];
                while let Some(curr) = stack.pop() {
                    let Ok(srd) = fs::read_dir(&curr) else { continue };
                    for se in srd.flatten() {
                        let Ok(ft) = se.file_type() else { continue };
                        if ft.is_symlink() { continue; }
                        if ft.is_dir() {
                            stack.push(se.path());
                        } else if ft.is_file() {
                            if let Ok(m) = se.metadata() {
                                total_bytes = total_bytes.saturating_add(m.len());
                            }
                        }
                    }
                }
            }
        }
    }
    (total_bytes, count)
}

#[derive(Clone, Debug)]
pub struct RecentFileHit {
    pub name: String,
    pub path: String,
    pub size: String,
    pub raw_size: u64,
    pub raw_mod: f64,
    pub raw_created: f64,
    pub modified: String,
    pub created: String,
}

#[derive(Clone)]
struct HeapItem {
    ts_bits: u64,
    ts: f64,
    path: String,
    name: String,
    raw_size: u64,
    mtime: f64,
    ctime: f64,
}
impl PartialEq for HeapItem {
    fn eq(&self, other: &Self) -> bool { self.ts_bits == other.ts_bits && self.path == other.path }
}
impl Eq for HeapItem {}
impl PartialOrd for HeapItem {
    fn partial_cmp(&self, other: &Self) -> Option<std::cmp::Ordering> { Some(self.cmp(other)) }
}
impl Ord for HeapItem {
    fn cmp(&self, other: &Self) -> std::cmp::Ordering {
        self.ts_bits.cmp(&other.ts_bits).then_with(|| self.path.cmp(&other.path))
    }
}

pub fn scan_recent_files(roots_with_depth: &[(String, usize)], show_hidden: bool, max_keep: usize) -> Vec<RecentFileHit> {
    let mut heap: BinaryHeap<Reverse<HeapItem>> = BinaryHeap::with_capacity(max_keep + 1);
    let mut seen = HashSet::new();

    for (base_path, max_depth) in roots_with_depth {
        if base_path.is_empty() || !Path::new(base_path).is_dir() {
            continue;
        }
        let mut stack = vec![(PathBuf::from(base_path), 0usize)];
        let mut visited_dirs = 0usize;
        while let Some((curr, depth)) = stack.pop() {
            if visited_dirs >= 3500 {
                break;
            }
            visited_dirs += 1;
            let Ok(rd) = fs::read_dir(&curr) else { continue };
            for ent in rd.flatten() {
                let name = ent.file_name().to_string_lossy().into_owned();
                if !show_hidden && name.starts_with('.') {
                    continue;
                }
                if name.starts_with(".Trash") || RECENT_SKIP_DIRS.contains(&name.as_str()) {
                    continue;
                }
                let Ok(ft) = ent.file_type() else { continue };
                if ft.is_symlink() {
                    continue;
                }
                if ft.is_dir() {
                    if depth < *max_depth {
                        stack.push((ent.path(), depth + 1));
                    }
                } else if ft.is_file() {
                    let fp = ent.path().to_string_lossy().into_owned();
                    if seen.contains(&fp) {
                        continue;
                    }
                    let Ok(m) = ent.metadata() else { continue };
                    let mtime = m
                        .modified()
                        .ok()
                        .and_then(|t| t.duration_since(UNIX_EPOCH).ok())
                        .map(|d| d.as_secs_f64())
                        .unwrap_or(0.0);
                    let ctime = m
                        .created()
                        .ok()
                        .and_then(|t| t.duration_since(UNIX_EPOCH).ok())
                        .map(|d| d.as_secs_f64())
                        .unwrap_or_else(|| m.ctime() as f64);
                    let newest = mtime.max(ctime).max(0.0);
                    let ts_bits = newest.to_bits();
                    if heap.len() < max_keep {
                        seen.insert(fp.clone());
                        heap.push(Reverse(HeapItem {
                            ts_bits,
                            ts: newest,
                            path: fp,
                            name,
                            raw_size: m.len(),
                            mtime,
                            ctime,
                        }));
                    } else if let Some(top) = heap.peek() {
                        if newest > top.0.ts {
                            seen.insert(fp.clone());
                            heap.pop();
                            heap.push(Reverse(HeapItem {
                                ts_bits,
                                ts: newest,
                                path: fp,
                                name,
                                raw_size: m.len(),
                                mtime,
                                ctime,
                            }));
                        }
                    }
                }
            }
        }
    }

    let mut items: Vec<HeapItem> = heap.into_iter().map(|r| r.0).collect();
    items.sort_by(|a, b| b.ts.partial_cmp(&a.ts).unwrap_or(std::cmp::Ordering::Equal));
    items
        .into_iter()
        .map(|it| RecentFileHit {
            name: it.name,
            path: it.path,
            size: format_size(it.raw_size),
            raw_size: it.raw_size,
            raw_mod: it.mtime,
            raw_created: it.ctime,
            modified: format_local_dt(it.mtime),
            created: format_local_dt(it.ctime),
        })
        .collect()
}

pub fn scan_icon_gallery(root_dirs: &[String], search_filter: &str, max_icons: usize) -> Vec<(String, String, String)> {
    let filter_low = search_filter.trim().to_lowercase();
    let mut out = Vec::new();
    let mut seen = HashSet::new();

    for base in root_dirs {
        if base.is_empty() || !Path::new(base).is_dir() {
            continue;
        }
        let mut stack = vec![PathBuf::from(base)];
        while let Some(curr) = stack.pop() {
            let Ok(rd) = fs::read_dir(&curr) else { continue };
            for ent in rd.flatten() {
                let name = ent.file_name().to_string_lossy().into_owned();
                let Ok(ft) = ent.file_type() else { continue };
                if ft.is_dir() {
                    if !name.starts_with('.') {
                        stack.push(ent.path());
                    }
                } else if ft.is_file() {
                    let nl = name.to_lowercase();
                    let ext = ext_of_lower(&nl);
                    if !matches!(ext, ".svg" | ".png" | ".ico" | ".webp") {
                        continue;
                    }
                    if !filter_low.is_empty() && !nl.contains(&filter_low) {
                        continue;
                    }
                    let fp = ent.path().to_string_lossy().into_owned();
                    if seen.insert(fp.clone()) {
                        let stem = match name.rfind('.') {
                            Some(idx) if idx > 0 => name[..idx].to_string(),
                            _ => name.clone(),
                        };
                        out.push((stem, name, fp));
                        if out.len() >= max_icons {
                            return out;
                        }
                    }
                }
            }
        }
    }
    out
}
