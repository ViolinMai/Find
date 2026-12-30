use std::collections::HashMap;
use std::fs;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

use rayon::prelude::*;
use serde::{Deserialize, Serialize};
use walkdir::WalkDir;

use crate::json_store::atomic_write_json;

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct ManifestEntry {
    pub src: String,
    #[serde(default)]
    pub seen: i64,
}

fn now_epoch_f64() -> f64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs_f64())
        .unwrap_or(0.0)
}

fn mtime_f64(meta: &fs::Metadata) -> f64 {
    meta.modified()
        .ok()
        .and_then(|t| t.duration_since(UNIX_EPOCH).ok())
        .map(|d| d.as_secs_f64())
        .unwrap_or(0.0)
}

fn is_excluded_from_cache_budget(cache_dir: &Path, path: &Path) -> bool {
    let Ok(rel) = path.strip_prefix(cache_dir) else {
        return false;
    };
    let mut components = rel.components();
    let Some(first) = components.next() else {
        return false;
    };
    let first_str = first.as_os_str().to_string_lossy();
    // Exclude mpv_shaders directory completely
    if first_str == "mpv_shaders" {
        return true;
    }
    // Only check top-level files for index, manifest, logs, and conf exclusions
    if components.next().is_some() {
        return false;
    }
    matches!(
        first_str.as_ref(),
        "index_cache.json"
            | "index_cache.bin"
            | "thumb_manifest.json"
            | "thumb_manifest.json.lock"
            | "folder_previews_cache.json"
    ) || first_str.ends_with(".log")
        || first_str.contains(".log.")
        || first_str.ends_with(".conf")
}

pub fn get_cache_size_bytes(cache_dir: &Path) -> u64 {
    if !cache_dir.is_dir() {
        return 0;
    }
    let entries: Vec<_> = WalkDir::new(cache_dir)
        .follow_links(false)
        .into_iter()
        .flatten()
        .collect();
    entries
        .par_iter()
        .filter_map(|e| {
            let ft = e.file_type();
            if ft.is_file() && !is_excluded_from_cache_budget(cache_dir, e.path()) {
                e.metadata().ok().map(|m| m.len())
            } else {
                None
            }
        })
        .sum()
}

pub fn clean_cache(
    cache_dir: &Path,
    max_cache_mb: f64,
    visit_counts: &HashMap<String, i64>,
    force_all: bool,
) -> (usize, u64) {
    let thumbs_dir = cache_dir.join("thumbs");
    let manifest_path = cache_dir.join("thumb_manifest.json");
    let mut removed_files = 0usize;
    let mut freed_bytes = 0u64;

    if force_all {
        for entry in WalkDir::new(cache_dir).into_iter().flatten() {
            if entry.file_type().is_file() {
                if is_excluded_from_cache_budget(cache_dir, entry.path()) {
                    continue;
                }
                let sz = entry.metadata().map(|m| m.len()).unwrap_or(0);
                if fs::remove_file(entry.path()).is_ok() {
                    removed_files += 1;
                    freed_bytes = freed_bytes.saturating_add(sz);
                }
            }
        }
        return (removed_files, freed_bytes);
    }

    let mut manifest: HashMap<String, ManifestEntry> = match fs::read(&manifest_path) {
        Ok(b) => serde_json::from_slice(&b).unwrap_or_default(),
        Err(_) => HashMap::new(),
    };

    let mut dirty_manifest = false;
    let now_ts = now_epoch_f64();
    let max_unseen_sec = 14.0 * 86400.0;

    // Step 1: Purge orphaned, stale (>14 days), or deleted-source thumbnails
    if thumbs_dir.is_dir() {
        if let Ok(rd) = fs::read_dir(&thumbs_dir) {
            for ent in rd.flatten() {
                let p = ent.path();
                if !p.is_file() {
                    continue;
                }
                let fname = ent.file_name().to_string_lossy().into_owned();
                let meta_opt = manifest.get(&fname).cloned();
                let Some(meta) = meta_opt else {
                    let sz = ent.metadata().map(|m| m.len()).unwrap_or(0);
                    if fs::remove_file(&p).is_ok() {
                        removed_files += 1;
                        freed_bytes = freed_bytes.saturating_add(sz);
                    }
                    continue;
                };
                if let Ok(st) = ent.metadata() {
                    let last_seen = mtime_f64(&st);
                    if (now_ts - last_seen) > max_unseen_sec {
                        if fs::remove_file(&p).is_ok() {
                            removed_files += 1;
                            freed_bytes = freed_bytes.saturating_add(st.len());
                        }
                        manifest.remove(&fname);
                        dirty_manifest = true;
                        continue;
                    }
                }
                if meta.src.is_empty() || !Path::new(&meta.src).exists() {
                    let sz = ent.metadata().map(|m| m.len()).unwrap_or(0);
                    if fs::remove_file(&p).is_ok() {
                        removed_files += 1;
                        freed_bytes = freed_bytes.saturating_add(sz);
                    }
                    manifest.remove(&fname);
                    dirty_manifest = true;
                }
            }
        }
    }

    // Step 2: Enforce Allocated Cache Limit — always evict thumbs/ (tier 0) before posters/backdrops (tier 1)
    let max_bytes = (max_cache_mb * 1024.0 * 1024.0) as u64;
    let mut total_cache_size = get_cache_size_bytes(cache_dir);
    if total_cache_size > max_bytes {
        // (path, fname, tier, visits, last_used, size, is_thumb)
        let mut candidates: Vec<(PathBuf, String, u8, i64, f64, u64, bool)> = Vec::new();

        if thumbs_dir.is_dir() {
            for ent in WalkDir::new(&thumbs_dir).into_iter().flatten() {
                if !ent.file_type().is_file() {
                    continue;
                }
                if let Ok(st) = ent.metadata() {
                    let last_used = mtime_f64(&st);
                    if (now_ts - last_used) < 600.0 {
                        continue;
                    }
                    let fname = ent.file_name().to_string_lossy().into_owned();
                    let src_path = manifest.get(&fname).map(|m| m.src.as_str()).unwrap_or("");
                    let parent_dir = if !src_path.is_empty() {
                        Path::new(src_path)
                            .parent()
                            .map(|pp| pp.to_string_lossy().into_owned())
                            .unwrap_or_default()
                    } else {
                        String::new()
                    };
                    let visits = visit_counts.get(&parent_dir).copied().unwrap_or(0);
                    candidates.push((ent.path().to_path_buf(), fname, 0, visits, last_used, st.len(), true));
                }
            }
        }

        for extra_name in ["jf_posters_v2", "jf_backdrops", "airing_posters"] {
            let extra_dir = cache_dir.join(extra_name);
            if extra_dir.is_dir() {
                for ent in WalkDir::new(&extra_dir).into_iter().flatten() {
                    if !ent.file_type().is_file() {
                        continue;
                    }
                    if let Ok(st) = ent.metadata() {
                        let last_used = mtime_f64(&st);
                        if (now_ts - last_used) < 3600.0 {
                            continue;
                        }
                        let fname = ent.file_name().to_string_lossy().into_owned();
                        candidates.push((ent.path().to_path_buf(), fname, 1, 0, last_used, st.len(), false));
                    }
                }
            }
        }

        candidates.sort_by(|a, b| {
            a.2.cmp(&b.2)
                .then_with(|| a.3.cmp(&b.3))
                .then_with(|| a.4.partial_cmp(&b.4).unwrap_or(std::cmp::Ordering::Equal))
        });

        let target_bytes = (max_bytes as f64 * 0.88) as u64;
        for (p, fname, _, _, _, sz, is_thumb) in candidates {
            if fs::remove_file(&p).is_ok() {
                removed_files += 1;
                freed_bytes = freed_bytes.saturating_add(sz);
                if is_thumb {
                    manifest.remove(&fname);
                    dirty_manifest = true;
                }
                total_cache_size = total_cache_size.saturating_sub(sz);
                if total_cache_size <= target_bytes {
                    break;
                }
            }
        }
    }

    if dirty_manifest {
        let _ = atomic_write_json(&manifest_path, &manifest, false, false);
    }

    (removed_files, freed_bytes)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn make_temp_cache(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!(
            "find_cache_gc_test_{}_{}",
            name,
            std::process::id()
        ));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(dir.join("thumbs")).unwrap();
        fs::create_dir_all(dir.join("jf_posters_v2")).unwrap();
        fs::create_dir_all(dir.join("mpv_shaders")).unwrap();
        dir
    }

    fn write_sized(path: &Path, bytes: usize) {
        if let Some(parent) = path.parent() {
            fs::create_dir_all(parent).unwrap();
        }
        fs::write(path, vec![1u8; bytes]).unwrap();
    }

    fn set_old_mtime(path: &Path, secs_ago: u64) {
        let t = SystemTime::now() - std::time::Duration::from_secs(secs_ago);
        let f = fs::OpenOptions::new().write(true).open(path).unwrap();
        let _ = f.set_modified(t);
    }

    #[test]
    fn test_get_cache_size_excludes_non_budget_files() {
        let dir = make_temp_cache("size");
        write_sized(&dir.join("index_cache.bin"), 10_000);
        write_sized(&dir.join("index_cache.json"), 10_000);
        write_sized(&dir.join("thumb_manifest.json"), 500);
        write_sized(&dir.join("thumb_manifest.json.lock"), 50);
        write_sized(&dir.join("folder_previews_cache.json"), 500);
        write_sized(&dir.join("app.log"), 1_000);
        write_sized(&dir.join("app.log.1"), 1_000);
        write_sized(&dir.join("mpv.conf"), 200);
        write_sized(&dir.join("mpv_shaders/shader.glsl"), 4_000);
        write_sized(&dir.join("thumbs/t1.png"), 1_234);
        write_sized(&dir.join("jf_posters_v2/p1.png"), 2_345);

        let sz = get_cache_size_bytes(&dir);
        assert_eq!(sz, 1_234 + 2_345);
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn test_clean_cache_force_all_preserves_excluded() {
        let dir = make_temp_cache("force_all");
        write_sized(&dir.join("index_cache.bin"), 200);
        write_sized(&dir.join("index_cache.json"), 200);
        write_sized(&dir.join("thumb_manifest.json"), 50);
        write_sized(&dir.join("app.log"), 100);
        write_sized(&dir.join("mpv.conf"), 50);
        write_sized(&dir.join("mpv_shaders/s.glsl"), 100);
        write_sized(&dir.join("thumbs/t1.png"), 500);
        write_sized(&dir.join("jf_posters_v2/p1.png"), 500);

        let (removed, freed) = clean_cache(&dir, 500.0, &HashMap::new(), true);
        assert_eq!(removed, 2);
        assert_eq!(freed, 1000);
        assert!(dir.join("index_cache.bin").exists());
        assert!(dir.join("index_cache.json").exists());
        assert!(dir.join("thumb_manifest.json").exists());
        assert!(dir.join("app.log").exists());
        assert!(dir.join("mpv.conf").exists());
        assert!(dir.join("mpv_shaders/s.glsl").exists());
        assert!(!dir.join("thumbs/t1.png").exists());
        assert!(!dir.join("jf_posters_v2/p1.png").exists());
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn test_clean_cache_evicts_thumbs_before_posters() {
        let dir = make_temp_cache("evict_order");
        let src = dir.join("source_media.mkv");
        write_sized(&src, 10);
        // Use a source file outside cache_dir budget (put in temp_dir)
        let ext_src = std::env::temp_dir().join(format!("find_cache_gc_src_{}", std::process::id()));
        write_sized(&ext_src, 10);

        let t_path = dir.join("thumbs/t1.png");
        write_sized(&t_path, 900_000); // ~0.86 MB
        set_old_mtime(&t_path, 3600);

        let p_path = dir.join("jf_posters_v2/p1.png");
        write_sized(&p_path, 400_000); // ~0.38 MB
        set_old_mtime(&p_path, 7200); // Older than thumb!

        let mut manifest = HashMap::new();
        manifest.insert(
            "t1.png".to_string(),
            ManifestEntry {
                src: ext_src.to_string_lossy().into_owned(),
                seen: 0,
            },
        );
        atomic_write_json(&dir.join("thumb_manifest.json"), &manifest, false, false).unwrap();

        let mut visits = HashMap::new();
        if let Some(parent) = ext_src.parent() {
            visits.insert(parent.to_string_lossy().into_owned(), 99);
        }

        // Remove internal src file so it doesn't count toward budget
        let _ = fs::remove_file(&src);

        // Max 1.0 MB -> total ~1.24 MB -> target 0.88 MB -> deleting thumb (0.86 MB) drops to 0.38 MB <= 0.88 MB
        clean_cache(&dir, 1.0, &visits, false);
        assert!(!t_path.exists(), "thumb should be evicted first even with high visit count");
        assert!(p_path.exists(), "poster should be preserved when evicting thumbs suffices");

        let _ = fs::remove_file(&ext_src);
        let _ = fs::remove_dir_all(&dir);
    }
}
