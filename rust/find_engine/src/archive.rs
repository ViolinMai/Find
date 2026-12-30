use std::fs::{self, File};
use std::io::{self, Read, Write};
use std::os::unix::fs::PermissionsExt;
use std::path::{Component, Path, PathBuf};

use bzip2::read::BzDecoder;
use flate2::read::GzDecoder;
use flate2::write::GzEncoder;
use flate2::Compression;
use walkdir::WalkDir;
use xz2::read::XzDecoder;
use xz2::write::XzEncoder;
use zip::write::SimpleFileOptions;
use zip::{CompressionMethod, ZipArchive, ZipWriter};

#[derive(Clone, Debug)]
pub struct ArchiveEntryInfo {
    pub name: String,
    pub rel_path: String,
    pub is_dir: bool,
    pub raw_size: u64,
    pub compressed_size: u64,
    pub encrypted: bool,
}

#[derive(Clone, Debug)]
pub struct ArchiveInspectResult {
    pub entries: Vec<ArchiveEntryInfo>,
    pub total_uncompressed: u64,
    pub total_compressed: u64,
    pub is_encrypted: bool,
}

fn is_safe_rel_path(rel: &str) -> bool {
    let p = Path::new(rel);
    if p.is_absolute() {
        return false;
    }
    for comp in p.components() {
        if matches!(comp, Component::ParentDir | Component::RootDir | Component::Prefix(_)) {
            return false;
        }
    }
    true
}

fn basename_of(rel: &str) -> String {
    let clean = rel.trim_end_matches('/');
    Path::new(clean)
        .file_name()
        .map(|s| s.to_string_lossy().into_owned())
        .unwrap_or_else(|| clean.to_string())
}

pub fn create_zip(target_paths: &[String], dest_path: &Path, level: u32) -> io::Result<()> {
    let file = File::create(dest_path)?;
    let mut zip = ZipWriter::new(file);
    let method = if level == 0 {
        CompressionMethod::Stored
    } else {
        CompressionMethod::Deflated
    };
    let clamped = level.min(9) as i64;
    let base_opts = SimpleFileOptions::default()
        .compression_method(method)
        .compression_level(Some(clamped));

    let mut buf = vec![0u8; 256 * 1024];
    for raw in target_paths {
        let root = Path::new(raw);
        if !root.exists() {
            continue;
        }
        let base_parent = root.parent().unwrap_or_else(|| Path::new("."));
        if root.is_file() {
            let nm = root.file_name().unwrap_or_default().to_string_lossy();
            let mode = fs::metadata(root).map(|m| m.permissions().mode()).unwrap_or(0o644);
            let opts = base_opts.unix_permissions(mode);
            zip.start_file(nm.as_ref(), opts)
                .map_err(|e| io::Error::new(io::ErrorKind::Other, e))?;
            let mut rf = File::open(root)?;
            loop {
                let n = rf.read(&mut buf)?;
                if n == 0 { break; }
                zip.write_all(&buf[..n])?;
            }
        } else if root.is_dir() {
            for ent in WalkDir::new(root).follow_links(false).into_iter().flatten() {
                let p = ent.path();
                let Ok(rel) = p.strip_prefix(base_parent) else { continue };
                let rel_str = rel.to_string_lossy().replace('\\', "/");
                if rel_str.is_empty() {
                    continue;
                }
                if ent.file_type().is_dir() {
                    let is_empty = fs::read_dir(p).map(|mut d| d.next().is_none()).unwrap_or(false);
                    if is_empty {
                        let _ = zip.add_directory(format!("{}/", rel_str.trim_end_matches('/')), base_opts);
                    }
                } else if ent.file_type().is_file() {
                    let mode = ent.metadata().map(|m| m.permissions().mode()).unwrap_or(0o644);
                    let opts = base_opts.unix_permissions(mode);
                    zip.start_file(rel_str, opts)
                        .map_err(|e| io::Error::new(io::ErrorKind::Other, e))?;
                    let mut rf = File::open(p)?;
                    loop {
                        let n = rf.read(&mut buf)?;
                        if n == 0 { break; }
                        zip.write_all(&buf[..n])?;
                    }
                }
            }
        }
    }
    zip.finish().map_err(|e| io::Error::new(io::ErrorKind::Other, e))?;
    Ok(())
}

pub fn create_tar(target_paths: &[String], dest_path: &Path, fmt: &str, level: u32) -> io::Result<()> {
    let file = File::create(dest_path)?;
    match fmt {
        "tar.xz" => {
            let enc = XzEncoder::new(file, level.min(9));
            let mut ar = tar::Builder::new(enc);
            append_tar_paths(&mut ar, target_paths)?;
            ar.into_inner()?.finish()?;
        }
        _ => {
            let enc = GzEncoder::new(file, Compression::new(level.min(9)));
            let mut ar = tar::Builder::new(enc);
            append_tar_paths(&mut ar, target_paths)?;
            ar.into_inner()?.finish()?;
        }
    }
    Ok(())
}

fn append_tar_paths<W: Write>(ar: &mut tar::Builder<W>, target_paths: &[String]) -> io::Result<()> {
    for raw in target_paths {
        let p = Path::new(raw);
        if !p.exists() {
            continue;
        }
        let name = p.file_name().unwrap_or_default();
        if p.is_dir() {
            ar.append_dir_all(name, p)?;
        } else if p.is_file() {
            ar.append_path_with_name(p, name)?;
        }
    }
    Ok(())
}

pub fn extract_zip(archive_path: &Path, dest_dir: &Path) -> Result<Vec<PathBuf>, String> {
    let f = File::open(archive_path).map_err(|e| e.to_string())?;
    let mut zip = ZipArchive::new(f).map_err(|e| e.to_string())?;
    for i in 0..zip.len() {
        let ent = zip.by_index_raw(i).map_err(|e| e.to_string())?;
        if ent.encrypted() {
            return Err("ENCRYPTED_ZIP".to_string());
        }
        if !is_safe_rel_path(ent.name()) {
            return Err(format!("Blocked unsafe path in archive: {}", ent.name()));
        }
    }
    fs::create_dir_all(dest_dir).map_err(|e| e.to_string())?;
    let mut created = Vec::new();
    for i in 0..zip.len() {
        let mut ent = zip.by_index(i).map_err(|e| e.to_string())?;
        let rel = ent.name().to_string();
        let out_path = dest_dir.join(&rel);
        if ent.is_dir() || rel.ends_with('/') {
            fs::create_dir_all(&out_path).map_err(|e| e.to_string())?;
        } else {
            if let Some(parent) = out_path.parent() {
                fs::create_dir_all(parent).map_err(|e| e.to_string())?;
            }
            let mut out_f = File::create(&out_path).map_err(|e| e.to_string())?;
            io::copy(&mut ent, &mut out_f).map_err(|e| e.to_string())?;
            if let Some(mode) = ent.unix_mode() {
                let _ = fs::set_permissions(&out_path, fs::Permissions::from_mode(mode & 0o777));
            }
        }
        created.push(out_path);
    }
    Ok(created)
}

pub fn extract_tar(archive_path: &Path, dest_dir: &Path) -> Result<(), String> {
    let low = archive_path.to_string_lossy().to_lowercase();
    let f = File::open(archive_path).map_err(|e| e.to_string())?;
    let reader: Box<dyn Read> = if low.ends_with(".tar.gz") || low.ends_with(".tgz") {
        Box::new(GzDecoder::new(f))
    } else if low.ends_with(".tar.bz2") || low.ends_with(".tbz2") {
        Box::new(BzDecoder::new(f))
    } else if low.ends_with(".tar.xz") || low.ends_with(".txz") {
        Box::new(XzDecoder::new(f))
    } else {
        Box::new(f)
    };
    let mut ar = tar::Archive::new(reader);
    fs::create_dir_all(dest_dir).map_err(|e| e.to_string())?;
    for entry in ar.entries().map_err(|e| e.to_string())? {
        let mut ent = entry.map_err(|e| e.to_string())?;
        let et = ent.header().entry_type();
        if et.is_symlink() || et.is_hard_link() {
            let nm = ent.path().map(|p| p.to_string_lossy().into_owned()).unwrap_or_default();
            return Err(format!("Blocked unsafe tar member: {}", nm));
        }
        let rel = ent.path().map_err(|e| e.to_string())?.to_string_lossy().into_owned();
        if !is_safe_rel_path(&rel) {
            return Err(format!("Blocked unsafe tar member: {}", rel));
        }
        ent.unpack_in(dest_dir).map_err(|e| e.to_string())?;
    }
    Ok(())
}

pub fn inspect_zip(archive_path: &Path) -> Result<ArchiveInspectResult, String> {
    let f = File::open(archive_path).map_err(|e| e.to_string())?;
    let mut zip = ZipArchive::new(f).map_err(|e| e.to_string())?;
    let mut entries = Vec::with_capacity(zip.len());
    let mut total_un = 0u64;
    let mut total_co = 0u64;
    let mut any_enc = false;

    for i in 0..zip.len() {
        let ent = zip.by_index_raw(i).map_err(|e| e.to_string())?;
        let enc = ent.encrypted();
        if enc {
            any_enc = true;
        }
        let sz = ent.size();
        let csz = ent.compressed_size();
        total_un = total_un.saturating_add(sz);
        total_co = total_co.saturating_add(csz);
        let raw_n = ent.name().to_string();
        let is_d = ent.is_dir() || raw_n.ends_with('/');
        let clean_n = raw_n.trim_end_matches('/').to_string();
        if clean_n.is_empty() {
            continue;
        }
        entries.push(ArchiveEntryInfo {
            name: basename_of(&clean_n),
            rel_path: clean_n,
            is_dir: is_d,
            raw_size: sz,
            compressed_size: csz,
            encrypted: enc,
        });
    }
    Ok(ArchiveInspectResult {
        entries,
        total_uncompressed: total_un,
        total_compressed: total_co,
        is_encrypted: any_enc,
    })
}

pub fn inspect_tar(archive_path: &Path) -> Result<ArchiveInspectResult, String> {
    let low = archive_path.to_string_lossy().to_lowercase();
    let f = File::open(archive_path).map_err(|e| e.to_string())?;
    let reader: Box<dyn Read> = if low.ends_with(".tar.gz") || low.ends_with(".tgz") {
        Box::new(GzDecoder::new(f))
    } else if low.ends_with(".tar.bz2") || low.ends_with(".tbz2") {
        Box::new(BzDecoder::new(f))
    } else if low.ends_with(".tar.xz") || low.ends_with(".txz") {
        Box::new(XzDecoder::new(f))
    } else {
        Box::new(f)
    };
    let mut ar = tar::Archive::new(reader);
    let mut entries = Vec::new();
    let mut total_un = 0u64;
    for entry in ar.entries().map_err(|e| e.to_string())? {
        let ent = entry.map_err(|e| e.to_string())?;
        let sz = ent.size();
        total_un = total_un.saturating_add(sz);
        let is_d = ent.header().entry_type().is_dir();
        let clean_n = ent
            .path()
            .map_err(|e| e.to_string())?
            .to_string_lossy()
            .trim_end_matches('/')
            .to_string();
        if clean_n.is_empty() {
            continue;
        }
        entries.push(ArchiveEntryInfo {
            name: basename_of(&clean_n),
            rel_path: clean_n,
            is_dir: is_d,
            raw_size: sz,
            compressed_size: 0,
            encrypted: false,
        });
    }
    Ok(ArchiveInspectResult {
        entries,
        total_uncompressed: total_un,
        total_compressed: 0,
        is_encrypted: false,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_zip_roundtrip_and_slip_guard() {
        let tmp = std::env::temp_dir().join(format!("find_zip_test_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(tmp.join("src")).unwrap();
        fs::write(tmp.join("src/a.txt"), b"hello world").unwrap();
        let arc = tmp.join("out.zip");
        create_zip(&[tmp.join("src").to_string_lossy().into_owned()], &arc, 5).unwrap();
        let info = inspect_zip(&arc).unwrap();
        assert_eq!(info.entries.len(), 1);
        assert_eq!(info.entries[0].name, "a.txt");
        let dst = tmp.join("dst");
        extract_zip(&arc, &dst).unwrap();
        assert_eq!(fs::read_to_string(dst.join("src/a.txt")).unwrap(), "hello world");
        assert!(!is_safe_rel_path("../evil.txt"));
        assert!(!is_safe_rel_path("/etc/passwd"));
        assert!(is_safe_rel_path("folder/ok.txt"));
        let _ = fs::remove_dir_all(&tmp);
    }
}
