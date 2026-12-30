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
            if ft.is_file() {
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
                let name = entry.file_name().to_string_lossy();
                if name == "index_cache.json" || name == "index_cache.bin" {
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

    // Step 2: Enforce Allocated Cache Limit weighted by folder visit count then last_used mtime
    let max_bytes = (max_cache_mb * 1024.0 * 1024.0) as u64;
    let mut total_cache_size = get_cache_size_bytes(cache_dir);
    if total_cache_size > max_bytes {
        let mut candidates: Vec<(PathBuf, String, i64, f64, u64, bool)> = Vec::new();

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
                    candidates.push((ent.path().to_path_buf(), fname, visits, last_used, st.len(), true));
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
                        candidates.push((ent.path().to_path_buf(), fname, 0, last_used, st.len(), false));
                    }
                }
            }
        }

        candidates.sort_by(|a, b| {
            a.2.cmp(&b.2)
                .then_with(|| a.3.partial_cmp(&b.3).unwrap_or(std::cmp::Ordering::Equal))
        });

        let target_bytes = (max_bytes as f64 * 0.88) as u64;
        for (p, fname, _, _, sz, is_thumb) in candidates {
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
