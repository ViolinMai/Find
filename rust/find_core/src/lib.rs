use std::collections::HashMap;
use std::path::PathBuf;
use std::sync::{Arc, OnceLock};

use pyo3::exceptions::{PyOSError, PyRuntimeError};
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList};

use find_engine::archive;
use find_engine::cache_gc;
use find_engine::dir_scan::{self, IconResolver, ScanDirOptions};
use find_engine::disk_usage;
use find_engine::hashing;
use find_engine::media_match;
use find_engine::search_index::SearchIndex;
use find_engine::thumb_engine;
use find_engine::transfer;
use find_engine::ENGINE_VERSION;

static ICON_RESOLVER: OnceLock<IconResolver> = OnceLock::new();

fn get_icon_resolver(icons_dir: &str) -> &'static IconResolver {
    ICON_RESOLVER.get_or_init(|| IconResolver::new(PathBuf::from(icons_dir)))
}

#[pyfunction]
fn version() -> &'static str {
    ENGINE_VERSION
}

#[pyfunction]
fn init_icon_resolver(icons_dir: String) {
    let _ = ICON_RESOLVER.get_or_init(|| IconResolver::new(PathBuf::from(icons_dir)));
}

// =========================================================================
// P1: Compact Search Index
// =========================================================================

#[pyclass]
struct PySearchIndex {
    inner: Arc<SearchIndex>,
}

#[pymethods]
impl PySearchIndex {
    #[new]
    fn new(cache_dir: String) -> Self {
        Self {
            inner: SearchIndex::new(PathBuf::from(cache_dir)),
        }
    }

    fn new_token(&self) -> u64 {
        self.inner.new_token()
    }

    fn cancel(&self) {
        self.inner.cancel();
    }

    fn dir_count(&self) -> usize {
        self.inner.dir_count()
    }

    fn load_from_disk<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyDict>> {
        let inner = self.inner.clone();
        let stats = py
            .detach(move || inner.load_from_disk())
            .map_err(|e| PyOSError::new_err(e.to_string()))?;
        let d = PyDict::new(py);
        d.set_item("dirs", stats.dirs)?;
        d.set_item("files", stats.files)?;
        d.set_item("elapsed_ms", stats.elapsed_ms)?;
        d.set_item("path_slab_bytes", stats.path_slab_bytes)?;
        d.set_item("name_slab_bytes", stats.name_slab_bytes)?;
        Ok(d)
    }

    fn build_incremental<'py>(
        &self,
        py: Python<'py>,
        root_paths: Vec<String>,
    ) -> PyResult<Bound<'py, PyDict>> {
        let inner = self.inner.clone();
        let stats = py
            .detach(move || inner.build_incremental(&root_paths))
            .map_err(|e| PyOSError::new_err(e.to_string()))?;
        let d = PyDict::new(py);
        d.set_item("dirs", stats.dirs)?;
        d.set_item("files", stats.files)?;
        d.set_item("updated_dirs", stats.updated_dirs)?;
        d.set_item("elapsed_ms", stats.elapsed_ms)?;
        d.set_item("path_slab_bytes", stats.path_slab_bytes)?;
        d.set_item("name_slab_bytes", stats.name_slab_bytes)?;
        Ok(d)
    }

    #[pyo3(signature = (token, search_text, scope, current_dir, match_mode, target_type, ext_filter, max_results=200))]
    fn query<'py>(
        &self,
        py: Python<'py>,
        token: u64,
        search_text: String,
        scope: String,
        current_dir: String,
        match_mode: String,
        target_type: String,
        ext_filter: String,
        max_results: usize,
    ) -> PyResult<Bound<'py, PyList>> {
        let inner = self.inner.clone();
        let hits = py.detach(move || {
            inner.query(
                token,
                &search_text,
                &scope,
                &current_dir,
                &match_mode,
                &target_type,
                &ext_filter,
                max_results,
            )
        });
        let out = PyList::empty(py);
        for h in hits {
            let d = PyDict::new(py);
            d.set_item("name", h.name)?;
            d.set_item("path", h.path)?;
            d.set_item("is_dir", h.is_dir)?;
            d.set_item("size", h.size)?;
            out.append(d)?;
        }
        Ok(out)
    }
}

// =========================================================================
// P2: Single-Pass Directory Scan, Parsers, Sorting & Disk Analyzers
// =========================================================================

#[pyfunction]
#[pyo3(signature = (
    target_path,
    icons_dir,
    thumbs_dir,
    show_hidden,
    is_media_lib,
    is_movie_mode,
    show_subtitles,
    mediahub_only_videos,
    lib_mode,
    picker_active,
    picker_mode,
    picker_patterns,
    folder_size_cache,
    custom_ext_icons,
    default_folder_icon="📁",
    default_file_icon="📄",
    default_image_icon="🖼️",
    default_video_icon="🎬",
))]
fn scan_directory<'py>(
    py: Python<'py>,
    target_path: String,
    icons_dir: String,
    thumbs_dir: String,
    show_hidden: bool,
    is_media_lib: bool,
    is_movie_mode: bool,
    show_subtitles: bool,
    mediahub_only_videos: bool,
    lib_mode: String,
    picker_active: bool,
    picker_mode: String,
    picker_patterns: Vec<String>,
    folder_size_cache: HashMap<String, u64>,
    custom_ext_icons: HashMap<String, String>,
    default_folder_icon: &str,
    default_file_icon: &str,
    default_image_icon: &str,
    default_video_icon: &str,
) -> PyResult<Bound<'py, PyList>> {
    let resolver = get_icon_resolver(&icons_dir);
    let opts = ScanDirOptions {
        target_path,
        show_hidden,
        is_media_lib,
        is_movie_mode,
        show_subtitles,
        mediahub_only_videos,
        lib_mode,
        picker_active,
        picker_mode,
        picker_patterns,
        thumbs_dir: PathBuf::from(thumbs_dir),
        folder_size_cache,
        custom_ext_icons,
        default_folder_icon: default_folder_icon.to_string(),
        default_file_icon: default_file_icon.to_string(),
        default_image_icon: default_image_icon.to_string(),
        default_video_icon: default_video_icon.to_string(),
    };
    let entries = py
        .detach(move || dir_scan::scan_directory(&opts, resolver))
        .map_err(PyOSError::new_err)?;

    let out = PyList::empty(py);
    for e in entries {
        let d = PyDict::new(py);
        d.set_item("name", e.name)?;
        d.set_item("path", e.path)?;
        d.set_item("is_dir", e.is_dir)?;
        d.set_item("size", e.size)?;
        d.set_item("modified", e.modified)?;
        d.set_item("created", e.created)?;
        d.set_item("icon", e.icon)?;
        d.set_item("type", e.file_type)?;
        d.set_item("raw_size", e.raw_size)?;
        d.set_item("raw_mod", e.raw_mod)?;
        d.set_item("raw_created", e.raw_created)?;
        d.set_item("thumb", e.thumb)?;
        d.set_item("is_movie_item", e.is_movie_item)?;
        d.set_item("is_manga_item", e.is_manga_item)?;
        d.set_item("_needs_app_fb", e.needs_app_icon_fallback)?;
        d.set_item("_ext_low", e.ext_low)?;
        out.append(d)?;
    }
    Ok(out)
}

#[pyfunction]
fn parse_episode_info(filename: &str) -> (Option<String>, Option<f64>) {
    dir_scan::parse_episode_info(filename)
}

#[pyfunction]
fn parse_chapter_info(filename: &str) -> (String, (f64, f64)) {
    dir_scan::parse_chapter_info(filename)
}

#[pyfunction]
#[pyo3(signature = (filename, fallback_idx=0))]
fn format_manga_display_title(filename: &str, fallback_idx: usize) -> String {
    dir_scan::format_manga_display_title(filename, fallback_idx)
}

#[pyfunction]
#[pyo3(signature = (names, is_dirs, raw_sizes, raw_mods, raw_createds, is_pinned, ep_sorts, sort_by, sort_ascending, is_series_lib=false, has_manual_override=false, ep_rev=false))]
fn sort_entry_indices(
    py: Python<'_>,
    names: Vec<String>,
    is_dirs: Vec<bool>,
    raw_sizes: Vec<u64>,
    raw_mods: Vec<f64>,
    raw_createds: Vec<f64>,
    is_pinned: Vec<bool>,
    ep_sorts: Vec<Option<f64>>,
    sort_by: String,
    sort_ascending: bool,
    is_series_lib: bool,
    has_manual_override: bool,
    ep_rev: bool,
) -> Vec<usize> {
    py.detach(move || {
        dir_scan::sort_entry_indices(
            &names,
            &is_dirs,
            &raw_sizes,
            &raw_mods,
            &raw_createds,
            &is_pinned,
            &ep_sorts,
            &sort_by,
            sort_ascending,
            is_series_lib,
            has_manual_override,
            ep_rev,
        )
    })
}

#[pyfunction]
fn set_folder_size_token(token: u64) {
    disk_usage::set_folder_size_token(token);
}

#[pyfunction]
#[pyo3(signature = (dir_path, token=0, deadline_ms=2500, max_files=60000))]
fn calc_folder_size(
    py: Python<'_>,
    dir_path: String,
    token: u64,
    deadline_ms: u64,
    max_files: usize,
) -> Option<u64> {
    py.detach(move || disk_usage::calc_folder_size(&dir_path, token, deadline_ms, max_files))
}

#[pyfunction]
fn calc_multi_selection_size(py: Python<'_>, paths: Vec<String>) -> (u64, u64, u64) {
    py.detach(move || disk_usage::calc_multi_selection_size(&paths))
}

#[pyfunction]
fn calc_trash_size(py: Python<'_>, trash_dirs: Vec<String>) -> (u64, u64) {
    py.detach(move || disk_usage::calc_trash_size(&trash_dirs))
}

#[pyfunction]
fn analyze_storage<'py>(
    py: Python<'py>,
    target_dir: String,
    show_hidden: bool,
    icons_dir: String,
    thumbs_dir: String,
    custom_ext_icons: HashMap<String, String>,
    cached_folder_sizes: HashMap<String, u64>,
) -> PyResult<(Bound<'py, PyList>, u64, Vec<(String, u64)>)> {
    let resolver = get_icon_resolver(&icons_dir);
    let tp = PathBuf::from(thumbs_dir);
    let (entries, total_bytes, new_cache) = py.detach(move || {
        disk_usage::analyze_storage(
            &target_dir,
            show_hidden,
            &tp,
            resolver,
            &custom_ext_icons,
            &cached_folder_sizes,
        )
    });
    let out = PyList::empty(py);
    for e in entries {
        let d = PyDict::new(py);
        d.set_item("name", e.name)?;
        d.set_item("path", e.path)?;
        d.set_item("is_dir", e.is_dir)?;
        d.set_item("size", e.size)?;
        d.set_item("modified", e.modified)?;
        d.set_item("created", e.created)?;
        d.set_item("icon", e.icon)?;
        d.set_item("type", e.file_type)?;
        d.set_item("raw_size", e.raw_size)?;
        d.set_item("raw_mod", e.raw_mod)?;
        d.set_item("raw_created", e.raw_created)?;
        d.set_item("thumb", e.thumb)?;
        d.set_item("size_ratio", e.size_ratio)?;
        d.set_item("percent_str", e.percent_str)?;
        d.set_item("_needs_app_fb", e.needs_app_icon_fallback)?;
        out.append(d)?;
    }
    Ok((out, total_bytes, new_cache))
}

#[pyfunction]
#[pyo3(signature = (roots_with_depth, show_hidden, max_keep=200))]
fn scan_recent_files<'py>(
    py: Python<'py>,
    roots_with_depth: Vec<(String, usize)>,
    show_hidden: bool,
    max_keep: usize,
) -> PyResult<Bound<'py, PyList>> {
    let hits = py.detach(move || disk_usage::scan_recent_files(&roots_with_depth, show_hidden, max_keep));
    let out = PyList::empty(py);
    for h in hits {
        let d = PyDict::new(py);
        d.set_item("name", h.name)?;
        d.set_item("path", h.path)?;
        d.set_item("size", h.size)?;
        d.set_item("raw_size", h.raw_size)?;
        d.set_item("raw_mod", h.raw_mod)?;
        d.set_item("raw_created", h.raw_created)?;
        d.set_item("modified", h.modified)?;
        d.set_item("created", h.created)?;
        out.append(d)?;
    }
    Ok(out)
}

#[pyfunction]
#[pyo3(signature = (root_dirs, search_filter="", max_icons=600))]
fn scan_icon_gallery<'py>(
    py: Python<'py>,
    root_dirs: Vec<String>,
    search_filter: &str,
    max_icons: usize,
) -> PyResult<Bound<'py, PyList>> {
    let flt = search_filter.to_string();
    let hits = py.detach(move || disk_usage::scan_icon_gallery(&root_dirs, &flt, max_icons));
    let out = PyList::empty(py);
    for (stem, filename, path) in hits {
        let d = PyDict::new(py);
        d.set_item("name", stem)?;
        d.set_item("filename", filename)?;
        d.set_item("path", path)?;
        out.append(d)?;
    }
    Ok(out)
}

// =========================================================================
// P3: Thumbnails, Rounded Posters, Folder Previews & Cache GC
// =========================================================================

#[pyfunction]
#[pyo3(signature = (file_path, cache_dir, save_to_cache=true))]
fn generate_single_thumbnail(
    py: Python<'_>,
    file_path: String,
    cache_dir: String,
    save_to_cache: bool,
) -> String {
    let cd = PathBuf::from(cache_dir);
    py.detach(move || thumb_engine::generate_single_thumbnail(&file_path, &cd, save_to_cache))
}

#[pyfunction]
fn get_existing_thumbnail(file_path: String, thumbs_dir: String) -> String {
    let p = PathBuf::from(&file_path);
    let Ok(m) = std::fs::metadata(&p) else {
        return String::new();
    };
    if !m.is_file() {
        return String::new();
    }
    let name = p.file_name().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default();
    let nl = name.to_lowercase();
    let ext = dir_scan::ext_of_lower(&nl);
    let mtime = m
        .modified()
        .ok()
        .and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok())
        .map(|d| d.as_secs_f64())
        .unwrap_or(0.0);
    dir_scan::get_existing_thumbnail_path(&file_path, &name, ext, m.len(), mtime, &PathBuf::from(thumbs_dir))
}

#[pyfunction]
fn flush_thumb_manifest(py: Python<'_>) {
    py.detach(thumb_engine::flush_manifest);
}

#[pyfunction]
#[pyo3(signature = (raw_bytes, dest_png, zoom_crop_pct=0.035))]
fn save_rounded_poster(
    py: Python<'_>,
    raw_bytes: Vec<u8>,
    dest_png: String,
    zoom_crop_pct: f32,
) -> PyResult<()> {
    let dp = PathBuf::from(dest_png);
    py.detach(move || thumb_engine::save_rounded_poster(&raw_bytes, &dp, zoom_crop_pct))
        .map_err(|e| PyOSError::new_err(e.to_string()))
}

#[pyfunction]
#[pyo3(signature = (src_img_path, dest_bgra, target_w=120, target_h=68))]
fn write_rounded_bgra_thumb(
    py: Python<'_>,
    src_img_path: String,
    dest_bgra: String,
    target_w: u32,
    target_h: u32,
) -> bool {
    let sp = PathBuf::from(src_img_path);
    let dp = PathBuf::from(dest_bgra);
    py.detach(move || thumb_engine::write_rounded_bgra_thumb(&sp, &dp, target_w, target_h))
}

#[pyfunction]
fn scan_folder_preview<'py>(
    py: Python<'py>,
    folder_path: String,
    cache_dir: String,
    show_hidden: bool,
) -> PyResult<Bound<'py, PyList>> {
    let cd = PathBuf::from(cache_dir);
    let items = py.detach(move || thumb_engine::scan_folder_preview(&folder_path, &cd, show_hidden));
    let out = PyList::empty(py);
    for it in items {
        let d = PyDict::new(py);
        d.set_item("kind", it.kind)?;
        d.set_item("thumb", it.thumb)?;
        d.set_item("snippet", it.snippet)?;
        d.set_item("name", it.name)?;
        out.append(d)?;
    }
    Ok(out)
}

#[pyfunction]
fn get_cache_size_bytes(py: Python<'_>, cache_dir: String) -> u64 {
    let cd = PathBuf::from(cache_dir);
    py.detach(move || cache_gc::get_cache_size_bytes(&cd))
}

#[pyfunction]
#[pyo3(signature = (cache_dir, max_cache_mb, visit_counts, force_all=false))]
fn clean_cache(
    py: Python<'_>,
    cache_dir: String,
    max_cache_mb: f64,
    visit_counts: HashMap<String, i64>,
    force_all: bool,
) -> (usize, u64) {
    let cd = PathBuf::from(cache_dir);
    py.detach(move || {
        thumb_engine::flush_manifest();
        cache_gc::clean_cache(&cd, max_cache_mb, &visit_counts, force_all)
    })
}

// =========================================================================
// P5: Zero-Copy Transfer, Single-Pass Hashing, Native Archives & Media Match
// =========================================================================

#[pyfunction]
#[pyo3(signature = (src, dst, progress_cb=None))]
fn copy_path_with_progress(
    py: Python<'_>,
    src: String,
    dst: String,
    progress_cb: Option<Py<PyAny>>,
) -> PyResult<u64> {
    let sp = PathBuf::from(src);
    let dp = PathBuf::from(dst);
    py.detach(move || {
        transfer::copy_path_with_progress(&sp, &dp, |copied, total, name| {
            if let Some(ref cb) = progress_cb {
                Python::attach(|py_inner| {
                    let _ = cb.call1(py_inner, (copied, total, name));
                });
            }
        })
    })
    .map_err(|e| PyOSError::new_err(e.to_string()))
}

#[pyfunction]
fn hash_file_md5_sha256(py: Python<'_>, path: String) -> PyResult<(String, String)> {
    let p = PathBuf::from(path);
    py.detach(move || hashing::hash_file_md5_sha256(&p))
        .map_err(|e| PyOSError::new_err(e.to_string()))
}

#[pyfunction]
#[pyo3(signature = (target_paths, dest_path, archive_format, level=5))]
fn create_archive(
    py: Python<'_>,
    target_paths: Vec<String>,
    dest_path: String,
    archive_format: String,
    level: u32,
) -> PyResult<()> {
    let dp = PathBuf::from(dest_path);
    let res = py.detach(move || match archive_format.as_str() {
        "zip" => archive::create_zip(&target_paths, &dp, level),
        "tar.gz" | "tar.xz" => archive::create_tar(&target_paths, &dp, &archive_format, level),
        other => Err(std::io::Error::new(
            std::io::ErrorKind::InvalidInput,
            format!("Unsupported native archive format: {}", other),
        )),
    });
    res.map_err(|e| PyRuntimeError::new_err(e.to_string()))
}

#[pyfunction]
fn extract_archive(py: Python<'_>, archive_path: String, dest_dir: String) -> PyResult<()> {
    let ap = PathBuf::from(archive_path);
    let dd = PathBuf::from(dest_dir);
    let low = ap.to_string_lossy().to_lowercase();
    let res = py.detach(move || {
        if low.ends_with(".zip") || low.ends_with(".cbz") {
            archive::extract_zip(&ap, &dd).map(|_| ())
        } else {
            archive::extract_tar(&ap, &dd)
        }
    });
    res.map_err(PyRuntimeError::new_err)
}

#[pyfunction]
fn inspect_archive<'py>(py: Python<'py>, archive_path: String) -> PyResult<Bound<'py, PyDict>> {
    let ap = PathBuf::from(archive_path);
    let low = ap.to_string_lossy().to_lowercase();
    let info = py
        .detach(move || {
            if low.ends_with(".zip") || low.ends_with(".cbz") {
                archive::inspect_zip(&ap)
            } else {
                archive::inspect_tar(&ap)
            }
        })
        .map_err(PyRuntimeError::new_err)?;

    let out = PyDict::new(py);
    let list = PyList::empty(py);
    for e in info.entries {
        let d = PyDict::new(py);
        d.set_item("name", e.name)?;
        d.set_item("rel_path", e.rel_path)?;
        d.set_item("is_dir", e.is_dir)?;
        d.set_item("raw_size", e.raw_size)?;
        d.set_item("compressed_size", e.compressed_size)?;
        d.set_item("encrypted", e.encrypted)?;
        list.append(d)?;
    }
    out.set_item("entries", list)?;
    out.set_item("total_uncompressed", info.total_uncompressed)?;
    out.set_item("total_compressed", info.total_compressed)?;
    out.set_item("is_encrypted", info.is_encrypted)?;
    Ok(out)
}

#[pyfunction]
fn parse_season_episode(filename: &str) -> (Option<i32>, Option<f64>, String) {
    media_match::parse_season_episode(filename)
}

#[pyfunction]
fn trim_log_file_if_needed(py: Python<'_>, log_path: String, max_bytes: u64, trim_target_bytes: u64) -> bool {
    let lp = PathBuf::from(log_path);
    py.detach(move || media_match::trim_log_file_if_needed(&lp, max_bytes, trim_target_bytes))
        .unwrap_or(false)
}

#[pyfunction]
fn scan_mediahub_recent_files<'py>(
    py: Python<'py>,
    libs: Vec<(String, String)>,
    window_sec: f64,
) -> PyResult<Bound<'py, PyList>> {
    let hits = py.detach(move || media_match::scan_mediahub_recent_files(&libs, window_sec));
    let out = PyList::empty(py);
    for h in hits {
        let d = PyDict::new(py);
        d.set_item("ts", h.ts)?;
        d.set_item("is_movie", h.is_movie)?;
        d.set_item("is_manga", h.is_manga)?;
        d.set_item("show_path", h.show_path)?;
        d.set_item("show_name", h.show_name)?;
        d.set_item("file_path", h.file_path)?;
        d.set_item("file_name", h.file_name)?;
        out.append(d)?;
    }
    Ok(out)
}

#[pymodule]
fn find_core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    // Cap global Rayon pool to <= 8 threads to avoid 28+ glibc malloc arenas on high-core CPUs.
    let _ = find_engine::init_thread_pool(8);
    m.add_function(wrap_pyfunction!(version, m)?)?;
    m.add_function(wrap_pyfunction!(init_icon_resolver, m)?)?;
    m.add_class::<PySearchIndex>()?;
    m.add_function(wrap_pyfunction!(scan_directory, m)?)?;
    m.add_function(wrap_pyfunction!(parse_episode_info, m)?)?;
    m.add_function(wrap_pyfunction!(parse_chapter_info, m)?)?;
    m.add_function(wrap_pyfunction!(format_manga_display_title, m)?)?;
    m.add_function(wrap_pyfunction!(sort_entry_indices, m)?)?;
    m.add_function(wrap_pyfunction!(set_folder_size_token, m)?)?;
    m.add_function(wrap_pyfunction!(calc_folder_size, m)?)?;
    m.add_function(wrap_pyfunction!(calc_multi_selection_size, m)?)?;
    m.add_function(wrap_pyfunction!(calc_trash_size, m)?)?;
    m.add_function(wrap_pyfunction!(analyze_storage, m)?)?;
    m.add_function(wrap_pyfunction!(scan_recent_files, m)?)?;
    m.add_function(wrap_pyfunction!(scan_icon_gallery, m)?)?;
    m.add_function(wrap_pyfunction!(generate_single_thumbnail, m)?)?;
    m.add_function(wrap_pyfunction!(get_existing_thumbnail, m)?)?;
    m.add_function(wrap_pyfunction!(flush_thumb_manifest, m)?)?;
    m.add_function(wrap_pyfunction!(save_rounded_poster, m)?)?;
    m.add_function(wrap_pyfunction!(write_rounded_bgra_thumb, m)?)?;
    m.add_function(wrap_pyfunction!(scan_folder_preview, m)?)?;
    m.add_function(wrap_pyfunction!(get_cache_size_bytes, m)?)?;
    m.add_function(wrap_pyfunction!(clean_cache, m)?)?;
    m.add_function(wrap_pyfunction!(copy_path_with_progress, m)?)?;
    m.add_function(wrap_pyfunction!(hash_file_md5_sha256, m)?)?;
    m.add_function(wrap_pyfunction!(create_archive, m)?)?;
    m.add_function(wrap_pyfunction!(extract_archive, m)?)?;
    m.add_function(wrap_pyfunction!(inspect_archive, m)?)?;
    m.add_function(wrap_pyfunction!(parse_season_episode, m)?)?;
    m.add_function(wrap_pyfunction!(trim_log_file_if_needed, m)?)?;
    m.add_function(wrap_pyfunction!(scan_mediahub_recent_files, m)?)?;
    Ok(())
}
