use std::fs::{self, File};
use std::io::{self, Read, Write};
use std::os::unix::fs::symlink;
use std::os::unix::io::AsRawFd;
use std::path::Path;
use std::time::Instant;

use walkdir::WalkDir;

const COPY_BUF_SIZE: usize = 1024 * 1024;
const COPY_RANGE_CHUNK: usize = 16 * 1024 * 1024;

pub fn calc_total_bytes(src: &Path) -> u64 {
    let Ok(meta) = fs::symlink_metadata(src) else {
        return 0;
    };
    if meta.file_type().is_symlink() || meta.is_file() {
        return meta.len();
    }
    let mut total = 0u64;
    for entry in WalkDir::new(src).follow_links(false).into_iter().flatten() {
        if let Ok(m) = entry.metadata() {
            if m.is_file() {
                total = total.saturating_add(m.len());
            }
        }
    }
    total
}

fn copy_metadata_best_effort(src: &Path, dst: &Path) {
    if let Ok(meta) = fs::symlink_metadata(src) {
        if meta.file_type().is_symlink() {
            return;
        }
        let _ = fs::set_permissions(dst, meta.permissions());
    }
}

fn try_copy_file_range_loop<F>(
    src_f: &File,
    dst_f: &File,
    total_file_bytes: u64,
    copied: &mut u64,
    total_bytes: u64,
    name: &str,
    on_progress: &mut F,
) -> io::Result<bool>
where
    F: FnMut(u64, u64, &str),
{
    let mut remaining = total_file_bytes;
    let src_fd = src_f.as_raw_fd();
    let dst_fd = dst_f.as_raw_fd();
    let mut src_off: libc::loff_t = 0;
    let mut dst_off: libc::loff_t = 0;
    let mut made_progress = false;

    while remaining > 0 {
        let to_copy = remaining.min(COPY_RANGE_CHUNK as u64) as usize;
        let rc = unsafe {
            libc::copy_file_range(
                src_fd,
                &mut src_off,
                dst_fd,
                &mut dst_off,
                to_copy,
                0,
            )
        };
        if rc < 0 {
            let err = io::Error::last_os_error();
            let raw = err.raw_os_error().unwrap_or(0);
            if !made_progress
                && matches!(
                    raw,
                    libc::EXDEV | libc::ENOSYS | libc::EOPNOTSUPP | libc::EINVAL | libc::EBADF
                )
            {
                return Ok(false);
            }
            return Err(err);
        }
        if rc == 0 {
            break;
        }
        made_progress = true;
        let n = rc as u64;
        remaining = remaining.saturating_sub(n);
        *copied = copied.saturating_add(n);
        on_progress(*copied, total_bytes, name);
    }
    Ok(true)
}

fn copy_single_file<F>(
    src: &Path,
    dst: &Path,
    copied: &mut u64,
    total_bytes: u64,
    on_progress: &mut F,
) -> io::Result<()>
where
    F: FnMut(u64, u64, &str),
{
    let meta = fs::symlink_metadata(src)?;
    if meta.file_type().is_symlink() {
        let target = fs::read_link(src)?;
        symlink(target, dst)?;
        return Ok(());
    }
    let name = src
        .file_name()
        .map(|s| s.to_string_lossy().into_owned())
        .unwrap_or_default();
    let file_len = meta.len();
    let mut src_f = File::open(src)?;
    let mut dst_f = File::create(dst)?;

    // Fast path: Linux kernel copy_file_range (zero-copy & CoW reflink on Btrfs/XFS)
    if file_len > 0
        && try_copy_file_range_loop(
            &src_f,
            &dst_f,
            file_len,
            copied,
            total_bytes,
            &name,
            on_progress,
        )?
    {
        copy_metadata_best_effort(src, dst);
        return Ok(());
    }

    // Fallback buffered copy
    let mut buf = vec![0u8; COPY_BUF_SIZE];
    loop {
        let n = src_f.read(&mut buf)?;
        if n == 0 {
            break;
        }
        dst_f.write_all(&buf[..n])?;
        *copied = copied.saturating_add(n as u64);
        on_progress(*copied, total_bytes, &name);
    }
    drop(dst_f);
    copy_metadata_best_effort(src, dst);
    Ok(())
}

pub fn copy_path_with_progress<F>(src: &Path, dst: &Path, mut progress_cb: F) -> io::Result<u64>
where
    F: FnMut(u64, u64, &str),
{
    let total_bytes = calc_total_bytes(src);
    let mut copied = 0u64;
    let mut last_emit = Instant::now();
    let root_name = src
        .file_name()
        .map(|s| s.to_string_lossy().into_owned())
        .unwrap_or_default();
    progress_cb(0, total_bytes, &root_name);

    let mut throttled = |c: u64, tot: u64, nm: &str| {
        if c >= tot || last_emit.elapsed().as_millis() >= 80 {
            last_emit = Instant::now();
            progress_cb(c, tot, nm);
        }
    };

    let meta = fs::symlink_metadata(src)?;
    if meta.file_type().is_symlink() || meta.is_file() {
        copy_single_file(src, dst, &mut copied, total_bytes, &mut throttled)?;
    } else if meta.is_dir() {
        fs::create_dir_all(dst)?;
        for entry in WalkDir::new(src).follow_links(false) {
            let entry = entry.map_err(|e| io::Error::new(io::ErrorKind::Other, e))?;
            let rel = match entry.path().strip_prefix(src) {
                Ok(r) if r.as_os_str().is_empty() => continue,
                Ok(r) => r,
                Err(_) => continue,
            };
            let target = dst.join(rel);
            let ft = entry.file_type();
            if ft.is_symlink() {
                let link_t = fs::read_link(entry.path())?;
                symlink(link_t, &target)?;
            } else if ft.is_dir() {
                fs::create_dir_all(&target)?;
                copy_metadata_best_effort(entry.path(), &target);
            } else if ft.is_file() {
                if let Some(p) = target.parent() {
                    fs::create_dir_all(p)?;
                }
                copy_single_file(entry.path(), &target, &mut copied, total_bytes, &mut throttled)?;
            }
        }
        copy_metadata_best_effort(src, dst);
    }
    Ok(copied)
}
