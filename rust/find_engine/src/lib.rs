pub mod archive;
pub mod cache_gc;
pub mod dir_scan;
pub mod disk_usage;
pub mod hashing;
pub mod json_store;
pub mod media_match;
pub mod mpv_ipc;
pub mod search_index;
pub mod thumb_engine;
pub mod transfer;

pub const ENGINE_VERSION: &str = env!("CARGO_PKG_VERSION");

pub fn init_thread_pool(max_threads: usize) -> Result<(), String> {
    let n = std::thread::available_parallelism()
        .map(|p| p.get())
        .unwrap_or(4)
        .min(max_threads.max(1));
    rayon::ThreadPoolBuilder::new()
        .num_threads(n)
        .build_global()
        .map_err(|e| e.to_string())
}

pub fn format_size(size: u64) -> String {
    let mut val = size as f64;
    if val < 1024.0 {
        return format!("{} B", size);
    }
    for unit in ["KB", "MB", "GB", "TB"] {
        val /= 1024.0;
        if val < 1024.0 {
            return format!("{:.1} {}", val, unit);
        }
    }
    format!("{:.1} PB", val)
}

pub fn natural_sort_cmp(a: &str, b: &str) -> std::cmp::Ordering {
    let ab = a.as_bytes();
    let bb = b.as_bytes();
    let mut i = 0usize;
    let mut j = 0usize;
    while i < ab.len() && j < bb.len() {
        let ca = ab[i];
        let cb = bb[j];
        if ca.is_ascii_digit() && cb.is_ascii_digit() {
            let sa = i;
            while i < ab.len() && ab[i].is_ascii_digit() {
                i += 1;
            }
            let sb = j;
            while j < bb.len() && bb[j].is_ascii_digit() {
                j += 1;
            }
            // Strip leading zeros for numeric comparison
            let mut na = sa;
            while na + 1 < i && ab[na] == b'0' {
                na += 1;
            }
            let mut nb = sb;
            while nb + 1 < j && bb[nb] == b'0' {
                nb += 1;
            }
            let len_cmp = (i - na).cmp(&(j - nb));
            if len_cmp != std::cmp::Ordering::Equal {
                return len_cmp;
            }
            let dig_cmp = ab[na..i].cmp(&bb[nb..j]);
            if dig_cmp != std::cmp::Ordering::Equal {
                return dig_cmp;
            }
        } else {
            let la = ca.to_ascii_lowercase();
            let lb = cb.to_ascii_lowercase();
            if la != lb {
                return la.cmp(&lb);
            }
            i += 1;
            j += 1;
        }
    }
    (ab.len() - i).cmp(&(bb.len() - j))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_format_size() {
        assert_eq!(format_size(0), "0 B");
        assert_eq!(format_size(512), "512 B");
        assert_eq!(format_size(1024), "1.0 KB");
        assert_eq!(format_size(1536), "1.5 KB");
        assert_eq!(format_size(1024 * 1024 * 2), "2.0 MB");
    }

    #[test]
    fn test_natural_sort_cmp() {
        use std::cmp::Ordering;
        assert_eq!(natural_sort_cmp("ep2.mkv", "ep10.mkv"), Ordering::Less);
        assert_eq!(natural_sort_cmp("ep01.mkv", "ep2.mkv"), Ordering::Less);
        assert_eq!(natural_sort_cmp("abc", "ABD"), Ordering::Less);
        assert_eq!(natural_sort_cmp("a10b", "a2b"), Ordering::Greater);
    }
}
