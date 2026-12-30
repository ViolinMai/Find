use std::collections::{HashMap, VecDeque};
use std::fs::{self, File};
use std::io::{self, BufWriter, Read};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::{Mutex, OnceLock};
use std::time::{Instant, SystemTime, UNIX_EPOCH};

use fast_image_resize as fir;
use image::{DynamicImage, ImageReader, RgbaImage};
use zip::ZipArchive;

use crate::dir_scan::{compute_thumb_hash, ext_of_lower, is_image_ext, is_manga_ext, is_video_ext};
use crate::json_store::atomic_write_json;
use crate::natural_sort_cmp;

const TEXT_EXTS: &[&str] = &[
    ".txt", ".md", ".py", ".rs", ".json", ".toml", ".yaml", ".yml", ".ini", ".conf", ".cfg", ".sh",
    ".c", ".cpp", ".h", ".hpp", ".js", ".ts", ".qml", ".html", ".css", ".xml", ".csv", ".log",
    ".srt", ".ass", ".sub",
];

// =========================================================================
// Debounced Manifest Writer (eliminates O(N^2) full-file rewrite per thumb!)
// =========================================================================

struct ManifestState {
    cache_root: PathBuf,
    entries: HashMap<String, serde_json::Value>,
    loaded: bool,
    dirty: bool,
    last_flush: Instant,
}

static MANIFEST: OnceLock<Mutex<ManifestState>> = OnceLock::new();
static KEY_LOCKS: OnceLock<Mutex<HashMap<String, std::sync::Arc<Mutex<()>>>>> = OnceLock::new();

fn manifest_mutex() -> &'static Mutex<ManifestState> {
    MANIFEST.get_or_init(|| {
        Mutex::new(ManifestState {
            cache_root: PathBuf::new(),
            entries: HashMap::new(),
            loaded: false,
            dirty: false,
            last_flush: Instant::now(),
        })
    })
}

fn get_key_lock(key: &str) -> std::sync::Arc<Mutex<()>> {
    let m = KEY_LOCKS.get_or_init(|| Mutex::new(HashMap::new()));
    let mut map = m.lock().unwrap_or_else(|e| e.into_inner());
    map.entry(key.to_string())
        .or_insert_with(|| std::sync::Arc::new(Mutex::new(())))
        .clone()
}

pub fn record_manifest_entry(cache_root: &Path, thumb_filename: &str, src_path: &str) {
    let now_s = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs() as i64)
        .unwrap_or(0);
    let mut st = manifest_mutex().lock().unwrap_or_else(|e| e.into_inner());
    if !st.loaded || st.cache_root != cache_root {
        st.cache_root = cache_root.to_path_buf();
        let mp = cache_root.join("thumb_manifest.json");
        st.entries = match fs::read(&mp) {
            Ok(b) => serde_json::from_slice(&b).unwrap_or_default(),
            Err(_) => HashMap::new(),
        };
        st.loaded = true;
    }
    st.entries.insert(
        thumb_filename.to_string(),
        serde_json::json!({ "src": src_path, "seen": now_s }),
    );
    st.dirty = true;
    if st.last_flush.elapsed().as_millis() >= 1500 {
        let mp = st.cache_root.join("thumb_manifest.json");
        let snapshot = st.entries.clone();
        st.dirty = false;
        st.last_flush = Instant::now();
        drop(st);
        let _ = atomic_write_json(&mp, &snapshot, false, false);
    }
}

pub fn flush_manifest() {
    let mut st = manifest_mutex().lock().unwrap_or_else(|e| e.into_inner());
    if !st.dirty || st.cache_root.as_os_str().is_empty() {
        return;
    }
    let mp = st.cache_root.join("thumb_manifest.json");
    let snapshot = st.entries.clone();
    st.dirty = false;
    st.last_flush = Instant::now();
    drop(st);
    let _ = atomic_write_json(&mp, &snapshot, false, false);
}

// =========================================================================
// Fast Single-Pass Resize + Analytical SDF Anti-Aliased Rounded Corners
// =========================================================================

fn apply_sdf_rounded_corners(img: &mut RgbaImage, radius_ratio: f32, min_radius: f32) {
    let (w, h) = img.dimensions();
    if w < 4 || h < 4 {
        return;
    }
    let r = (w.min(h) as f32 * radius_ratio).max(min_radius).min((w.min(h) / 2) as f32);
    let raw = img.as_mut();
    let ri = r.ceil() as u32 + 1;
    let hw = w as f32 * 0.5;
    let hh = h as f32 * 0.5;
    let bx = (hw - r).max(0.0);
    let by = (hh - r).max(0.0);

    // Only touch the four corner regions (saves ~90%+ of pixel work on every image!)
    let mut process_pixel = |x: u32, y: u32| {
        let px = (x as f32 + 0.5 - hw).abs() - bx;
        let py = (y as f32 + 0.5 - hh).abs() - by;
        let ox = px.max(0.0);
        let oy = py.max(0.0);
        let outside_dist = (ox * ox + oy * oy).sqrt();
        let inside_dist = px.max(py).min(0.0);
        let sdf = outside_dist + inside_dist - r;
        // 1px smooth anti-aliased edge
        let cov = (0.5 - sdf).clamp(0.0, 1.0);
        if cov < 1.0 {
            let idx = ((y * w + x) * 4 + 3) as usize;
            let a = raw[idx] as f32 * cov;
            raw[idx] = a.round().clamp(0.0, 255.0) as u8;
        }
    };

    for y in 0..ri.min(h) {
        for x in 0..ri.min(w) {
            process_pixel(x, y);
        }
        let x_start = w.saturating_sub(ri);
        for x in x_start..w {
            process_pixel(x, y);
        }
    }
    let y_start = h.saturating_sub(ri);
    for y in y_start..h {
        for x in 0..ri.min(w) {
            process_pixel(x, y);
        }
        let x_start = w.saturating_sub(ri);
        for x in x_start..w {
            process_pixel(x, y);
        }
    }
}

fn fast_resize_rgba(src: &RgbaImage, dst_w: u32, dst_h: u32) -> RgbaImage {
    let (sw, sh) = src.dimensions();
    if sw == dst_w && sh == dst_h {
        return src.clone();
    }
    let src_img = fir::images::ImageRef::new(sw, sh, src.as_raw(), fir::PixelType::U8x4);
    if let Ok(src_ref) = src_img {
        let mut dst_img = fir::images::Image::new(dst_w, dst_h, fir::PixelType::U8x4);
        let mut resizer = fir::Resizer::new();
        let opts = fir::ResizeOptions::new()
            .resize_alg(fir::ResizeAlg::Convolution(fir::FilterType::CatmullRom));
        if resizer.resize(&src_ref, &mut dst_img, &opts).is_ok() {
            if let Some(buf) = RgbaImage::from_raw(dst_w, dst_h, dst_img.into_vec()) {
                return buf;
            }
        }
    }
    image::imageops::resize(src, dst_w, dst_h, image::imageops::FilterType::Triangle)
}

fn thumbnail_fit_dims(w: u32, h: u32, max_w: u32, max_h: u32) -> (u32, u32) {
    if w <= max_w && h <= max_h {
        return (w.max(1), h.max(1));
    }
    let sx = max_w as f64 / w.max(1) as f64;
    let sy = max_h as f64 / h.max(1) as f64;
    let s = sx.min(sy);
    (
        ((w as f64 * s).round() as u32).max(1),
        ((h as f64 * s).round() as u32).max(1),
    )
}

fn center_crop_fit(src: &RgbaImage, target_w: u32, target_h: u32) -> RgbaImage {
    let (sw, sh) = src.dimensions();
    if sw == 0 || sh == 0 {
        return RgbaImage::new(target_w, target_h);
    }
    let src_aspect = sw as f64 / sh as f64;
    let dst_aspect = target_w as f64 / target_h as f64;
    let (cw, ch, cx, cy) = if src_aspect > dst_aspect {
        let new_w = ((sh as f64 * dst_aspect).round() as u32).clamp(1, sw);
        let x = (sw - new_w) / 2;
        (new_w, sh, x, 0)
    } else {
        let new_h = ((sw as f64 / dst_aspect).round() as u32).clamp(1, sh);
        let y = (sh - new_h) / 2;
        (sw, new_h, 0, y)
    };
    let cropped = image::imageops::crop_imm(src, cx, cy, cw, ch).to_image();
    fast_resize_rgba(&cropped, target_w, target_h)
}

fn encode_png_fast_atomic(img: &RgbaImage, dest_path: &Path) -> io::Result<()> {
    let tmp = dest_path.with_extension(format!(
        "tmp.{}.{:?}.png",
        std::process::id(),
        std::thread::current().id()
    ));
    let res = (|| -> io::Result<()> {
        let file = File::create(&tmp)?;
        let w = BufWriter::with_capacity(64 * 1024, file);
        let mut encoder = png::Encoder::new(w, img.width(), img.height());
        encoder.set_color(png::ColorType::Rgba);
        encoder.set_depth(png::BitDepth::Eight);
        encoder.set_compression(png::Compression::Fast);
        encoder.set_filter(png::Filter::Sub);
        let mut writer = encoder.write_header().map_err(|e| io::Error::new(io::ErrorKind::Other, e))?;
        writer
            .write_image_data(img.as_raw())
            .map_err(|e| io::Error::new(io::ErrorKind::Other, e))?;
        writer
            .finish()
            .map_err(|e| io::Error::new(io::ErrorKind::Other, e))?;
        fs::rename(&tmp, dest_path)?;
        Ok(())
    })();
    if res.is_err() {
        let _ = fs::remove_file(&tmp);
    }
    res
}

fn decode_image_path(path: &Path) -> Option<DynamicImage> {
    ImageReader::open(path)
        .ok()?
        .with_guessed_format()
        .ok()?
        .decode()
        .ok()
}

pub fn save_rounded_poster(raw_bytes: &[u8], dest_png: &Path, zoom_crop_pct: f32) -> io::Result<()> {
    if let Some(parent) = dest_png.parent() {
        fs::create_dir_all(parent)?;
    }
    let dyn_img = image::load_from_memory(raw_bytes)
        .map_err(|e| io::Error::new(io::ErrorKind::InvalidData, e))?;
    let mut rgba = dyn_img.into_rgba8();
    let (w, h) = rgba.dimensions();
    if zoom_crop_pct > 0.0 && w > 40 && h > 40 {
        let dx = (w as f32 * zoom_crop_pct) as u32;
        let dy = (h as f32 * zoom_crop_pct) as u32;
        let nw = w.saturating_sub(dx * 2).max(1);
        let nh = h.saturating_sub(dy * 2).max(1);
        rgba = image::imageops::crop_imm(&rgba, dx, dy, nw, nh).to_image();
    }
    let mut fitted = center_crop_fit(&rgba, 360, 520);
    apply_sdf_rounded_corners(&mut fitted, 0.085, 6.0);
    encode_png_fast_atomic(&fitted, dest_png)
}

pub fn write_rounded_bgra_thumb(
    src_img_path: &Path,
    dest_bgra: &Path,
    target_w: u32,
    target_h: u32,
) -> bool {
    let Some(dyn_img) = decode_image_path(src_img_path) else {
        return false;
    };
    let rgba = dyn_img.into_rgba8();
    let mut fitted = center_crop_fit(&rgba, target_w, target_h);
    apply_sdf_rounded_corners(&mut fitted, 0.14, 8.0);
    let raw = fitted.as_mut();
    for px in raw.chunks_exact_mut(4) {
        px.swap(0, 2); // RGBA -> BGRA
    }
    let tmp = dest_bgra.with_extension("tmp");
    if let Some(parent) = dest_bgra.parent() {
        let _ = fs::create_dir_all(parent);
    }
    if fs::write(&tmp, raw).is_ok() {
        if fs::rename(&tmp, dest_bgra).is_ok() {
            return true;
        }
        let _ = fs::remove_file(&tmp);
    }
    false
}

fn is_file_incomplete(file_path: &str, ext_low: &str) -> bool {
    for sidecar in [".aria2", ".part", ".crdownload", ".tmp", ".!qb"] {
        if Path::new(&format!("{}{}", file_path, sidecar)).exists() {
            return true;
        }
    }
    let Ok(m) = fs::metadata(file_path) else {
        return true;
    };
    let min_bytes = if is_manga_ext(ext_low) { 1024 } else { 65536 };
    m.len() < min_bytes
}

fn which_exists(bin: &str) -> bool {
    if let Ok(path_var) = std::env::var("PATH") {
        for dir in std::env::split_paths(&path_var) {
            let cand = dir.join(bin);
            if cand.is_file() {
                return true;
            }
        }
    }
    false
}

fn run_cmd_timeout(mut cmd: Command, timeout_ms: u64) -> Option<std::process::Output> {
    cmd.stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::null());
    let mut child = cmd.spawn().ok()?;
    let start = Instant::now();
    loop {
        match child.try_wait() {
            Ok(Some(_)) => return child.wait_with_output().ok(),
            Ok(None) => {
                if start.elapsed().as_millis() as u64 >= timeout_ms {
                    let _ = child.kill();
                    let _ = child.wait();
                    return None;
                }
                std::thread::sleep(std::time::Duration::from_millis(15));
            }
            Err(_) => {
                let _ = child.kill();
                let _ = child.wait();
                return None;
            }
        }
    }
}

pub fn generate_single_thumbnail(file_path: &str, cache_dir: &Path, save_to_cache: bool) -> String {
    let p = Path::new(file_path);
    let Ok(st) = fs::metadata(p) else {
        return String::new();
    };
    if !st.is_file() {
        return String::new();
    }
    let name = p.file_name().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default();
    let nl = name.to_lowercase();
    let ext_low = ext_of_lower(&nl);
    if !is_image_ext(ext_low) && !is_video_ext(ext_low) && !is_manga_ext(ext_low) {
        return String::new();
    }
    if ext_low == ".svg" {
        return file_path.to_string();
    }

    let mtime = st
        .modified()
        .ok()
        .and_then(|t| t.duration_since(UNIX_EPOCH).ok())
        .map(|d| d.as_secs_f64())
        .unwrap_or(0.0);
    let hash_base = compute_thumb_hash(file_path, &name, ext_low, st.len(), mtime);
    let _ = fs::create_dir_all(cache_dir);

    for cand_ext in [".png", ".jpg"] {
        let cand = cache_dir.join(format!("{}{}", hash_base, cand_ext));
        if let Ok(cm) = fs::metadata(&cand) {
            if cm.is_file() && cm.len() > 200 {
                return cand.to_string_lossy().into_owned();
            }
        }
    }

    if (is_video_ext(ext_low) || is_manga_ext(ext_low)) && is_file_incomplete(file_path, ext_low) {
        return String::new();
    }

    let lk = get_key_lock(&hash_base);
    let _guard = lk.lock().unwrap_or_else(|e| e.into_inner());

    for cand_ext in [".png", ".jpg"] {
        let cand = cache_dir.join(format!("{}{}", hash_base, cand_ext));
        if let Ok(cm) = fs::metadata(&cand) {
            if cm.is_file() && cm.len() > 200 {
                return cand.to_string_lossy().into_owned();
            }
        }
    }

    let thumb_path = cache_dir.join(format!("{}.png", hash_base));
    let cache_root = cache_dir.parent().unwrap_or(cache_dir);

    // 1. CBZ manga chapters (pure Rust zip + fast resize + SDF rounding)
    if ext_low == ".cbz" {
        let Ok(file) = File::open(p) else { return String::new() };
        let Ok(mut zip) = ZipArchive::new(file) else { return String::new() };
        let mut img_names: Vec<String> = Vec::new();
        for i in 0..zip.len() {
            if let Ok(ent) = zip.by_index(i) {
                let nm = ent.name().to_string();
                if nm.ends_with('/') || nm.contains("__MACOSX") {
                    continue;
                }
                let bn = Path::new(&nm).file_name().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default();
                if bn.starts_with('.') {
                    continue;
                }
                let bnl = bn.to_lowercase();
                if is_image_ext(ext_of_lower(&bnl)) {
                    img_names.push(nm);
                }
            }
        }
        img_names.sort_by(|a, b| natural_sort_cmp(a, b));
        let Some(first_name) = img_names.first() else {
            return String::new();
        };
        let mut buf = Vec::new();
        if let Ok(mut entry) = zip.by_name(first_name) {
            if entry.read_to_end(&mut buf).is_err() {
                return String::new();
            }
        } else {
            return String::new();
        }
        let Ok(dyn_img) = image::load_from_memory(&buf) else {
            return String::new();
        };
        let rgba = dyn_img.into_rgba8();
        let (nw, nh) = thumbnail_fit_dims(rgba.width(), rgba.height(), 480, 720);
        let mut resized = fast_resize_rgba(&rgba, nw, nh);
        apply_sdf_rounded_corners(&mut resized, 0.08, 6.0);
        if encode_png_fast_atomic(&resized, &thumb_path).is_ok() {
            if save_to_cache {
                record_manifest_entry(cache_root, &format!("{}.png", hash_base), file_path);
            }
            return thumb_path.to_string_lossy().into_owned();
        }
        return String::new();
    }

    // 2. PDF manga chapters (mutool / pdftoppm -> Rust SDF rounding)
    if ext_low == ".pdf" {
        let tmp_raw = cache_dir.join(format!("{}.raw.{}.png", hash_base, std::process::id()));
        let mut rendered_ok = false;
        if which_exists("mutool") {
            let mut cmd = Command::new("mutool");
            cmd.args(["draw", "-F", "png", "-w", "480", "-o"])
                .arg(&tmp_raw)
                .arg(file_path)
                .arg("1");
            if let Some(out) = run_cmd_timeout(cmd, 4000) {
                if out.status.success() && fs::metadata(&tmp_raw).map(|m| m.len() > 200).unwrap_or(false) {
                    rendered_ok = true;
                }
            }
        }
        if !rendered_ok && which_exists("pdftoppm") {
            let prefix = tmp_raw.with_extension("");
            let mut cmd = Command::new("pdftoppm");
            cmd.args(["-png", "-scale-to-x", "480", "-scale-to-y", "-1", "-f", "1", "-l", "1", "-singlefile"])
                .arg(file_path)
                .arg(&prefix);
            let pp_out = PathBuf::from(format!("{}.png", prefix.to_string_lossy()));
            if let Some(out) = run_cmd_timeout(cmd, 5000) {
                if out.status.success() && fs::metadata(&pp_out).map(|m| m.len() > 200).unwrap_or(false) {
                    if pp_out != tmp_raw {
                        let _ = fs::rename(&pp_out, &tmp_raw);
                    }
                    rendered_ok = true;
                }
            }
        }
        if rendered_ok {
            let out_str = if let Some(dyn_img) = decode_image_path(&tmp_raw) {
                let rgba = dyn_img.into_rgba8();
                let (nw, nh) = thumbnail_fit_dims(rgba.width(), rgba.height(), 480, 720);
                let mut resized = fast_resize_rgba(&rgba, nw, nh);
                apply_sdf_rounded_corners(&mut resized, 0.08, 6.0);
                if encode_png_fast_atomic(&resized, &thumb_path).is_ok() {
                    if save_to_cache {
                        record_manifest_entry(cache_root, &format!("{}.png", hash_base), file_path);
                    }
                    thumb_path.to_string_lossy().into_owned()
                } else {
                    String::new()
                }
            } else {
                String::new()
            };
            let _ = fs::remove_file(&tmp_raw);
            return out_str;
        }
        let _ = fs::remove_file(&tmp_raw);
        return String::new();
    }

    // 3. Images (pure Rust decode -> fast resize -> single-pass SDF rounding -> fast PNG)
    if is_image_ext(ext_low) {
        let Some(dyn_img) = decode_image_path(p) else {
            return String::new();
        };
        let rgba = dyn_img.into_rgba8();
        let (nw, nh) = thumbnail_fit_dims(rgba.width(), rgba.height(), 420, 420);
        let mut resized = fast_resize_rgba(&rgba, nw, nh);
        apply_sdf_rounded_corners(&mut resized, 0.08, 6.0);
        if encode_png_fast_atomic(&resized, &thumb_path).is_ok() {
            record_manifest_entry(cache_root, &format!("{}.png", hash_base), file_path);
            return thumb_path.to_string_lossy().into_owned();
        }
        return String::new();
    }

    // 4. Videos (ffprobe seek + ffmpeg extract to temp -> Rust SDF rounding -> atomic rename)
    if is_video_ext(ext_low) && which_exists("ffmpeg") {
        let mut seek_sec = 12.0f64;
        if which_exists("ffprobe") {
            let mut pr = Command::new("ffprobe");
            pr.args(["-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1"])
                .arg(file_path);
            if let Some(out) = run_cmd_timeout(pr, 1500) {
                if out.status.success() {
                    if let Ok(s) = std::str::from_utf8(&out.stdout) {
                        if let Ok(dur) = s.trim().parse::<f64>() {
                            if dur > 10.0 {
                                seek_sec = (dur * 0.12).clamp(5.0, 180.0);
                            } else if dur > 1.0 {
                                seek_sec = dur * 0.2;
                            }
                        }
                    }
                }
            }
        }
        let tmp_raw = cache_dir.join(format!("{}.vidraw.{}.png", hash_base, std::process::id()));
        let attempts: Vec<Vec<String>> = vec![
            vec!["-v".into(), "quiet".into(), "-y".into(), "-ss".into(), format!("{:.2}", seek_sec), "-i".into(), file_path.into(), "-vframes".into(), "1".into(), "-vf".into(), "scale='min(480,iw)':-1".into(), tmp_raw.to_string_lossy().into_owned()],
            vec!["-v".into(), "quiet".into(), "-y".into(), "-i".into(), file_path.into(), "-map".into(), "0:v:1".into(), "-vframes".into(), "1".into(), "-vf".into(), "scale='min(480,iw)':-1".into(), tmp_raw.to_string_lossy().into_owned()],
            vec!["-v".into(), "quiet".into(), "-y".into(), "-i".into(), file_path.into(), "-vframes".into(), "1".into(), "-vf".into(), "scale='min(480,iw)':-1".into(), tmp_raw.to_string_lossy().into_owned()],
        ];
        for (idx, args) in attempts.into_iter().enumerate() {
            let mut cmd = Command::new("ffmpeg");
            cmd.args(&args);
            let timeout = if idx == 0 { 3000 } else { 2000 };
            if let Some(out) = run_cmd_timeout(cmd, timeout) {
                if out.status.success() && fs::metadata(&tmp_raw).map(|m| m.len() > 200).unwrap_or(false) {
                    if let Some(dyn_img) = decode_image_path(&tmp_raw) {
                        let mut rgba = dyn_img.into_rgba8();
                        apply_sdf_rounded_corners(&mut rgba, 0.08, 6.0);
                        let _ = fs::remove_file(&tmp_raw);
                        if encode_png_fast_atomic(&rgba, &thumb_path).is_ok() {
                            if save_to_cache {
                                record_manifest_entry(cache_root, &format!("{}.png", hash_base), file_path);
                            }
                            return thumb_path.to_string_lossy().into_owned();
                        }
                    }
                }
            }
            let _ = fs::remove_file(&tmp_raw);
        }
    }

    String::new()
}

// =========================================================================
// Fast BFS Folder Preview Scanner
// =========================================================================

#[derive(Clone, Debug)]
pub struct FolderPreviewItem {
    pub kind: String,
    pub thumb: String,
    pub snippet: String,
    pub name: String,
}

pub fn scan_folder_preview(folder_path: &str, cache_dir: &Path, show_hidden: bool) -> Vec<FolderPreviewItem> {
    let root = Path::new(folder_path);
    if !root.is_dir() {
        return Vec::new();
    }
    let mut media_hits: Vec<(&'static str, String, String)> = Vec::new();
    let mut text_hits: Vec<(String, String)> = Vec::new();
    let mut queue: VecDeque<(PathBuf, usize)> = VecDeque::new();
    queue.push_back((root.to_path_buf(), 0));
    let mut visited = 0usize;

    while let Some((curr, depth)) = queue.pop_front() {
        if media_hits.len() >= 4 || visited >= 25 {
            break;
        }
        visited += 1;
        let Ok(rd) = fs::read_dir(&curr) else { continue };
        let mut subdirs = Vec::new();
        for ent in rd.flatten() {
            let name = ent.file_name().to_string_lossy().into_owned();
            if !show_hidden && name.starts_with('.') {
                continue;
            }
            let p = ent.path();
            let is_dir = fs::metadata(&p).map(|m| m.is_dir()).unwrap_or(false);
            if is_dir {
                if depth < 3 {
                    subdirs.push((p, depth + 1));
                }
            } else {
                let nl = name.to_lowercase();
                let ext = ext_of_lower(&nl);
                let ps = p.to_string_lossy().into_owned();
                if is_video_ext(ext) {
                    media_hits.push(("video", ps, name));
                    if media_hits.len() >= 4 {
                        break;
                    }
                } else if is_image_ext(ext) {
                    media_hits.push(("image", ps, name));
                    if media_hits.len() >= 4 {
                        break;
                    }
                } else if is_manga_ext(ext) {
                    media_hits.push(("manga", ps, name));
                    if media_hits.len() >= 4 {
                        break;
                    }
                } else if TEXT_EXTS.contains(&ext) && text_hits.len() < 2 {
                    text_hits.push((ps, name));
                }
            }
        }
        for sd in subdirs {
            queue.push_back(sd);
        }
    }

    let mut videos: Vec<_> = media_hits.iter().filter(|x| x.0 == "video").cloned().collect();
    let mut images: Vec<_> = media_hits.iter().filter(|x| x.0 == "image").cloned().collect();
    let mut mangas: Vec<_> = media_hits.iter().filter(|x| x.0 == "manga").cloned().collect();
    mangas.sort_by(|a, b| natural_sort_cmp(&a.2, &b.2));

    let mut combined: Vec<(&'static str, String, String)> = Vec::new();
    combined.append(&mut videos);
    combined.append(&mut images);
    combined.append(&mut mangas);
    for (tp, tn) in text_hits {
        combined.push(("text", tp, tn));
    }
    combined.truncate(4);

    let mut previews = Vec::with_capacity(combined.len());
    for (kind, fpath, fname) in combined {
        match kind {
            "image" => {
                let th = generate_single_thumbnail(&fpath, cache_dir, false);
                previews.push(FolderPreviewItem {
                    kind: "image".to_string(),
                    thumb: if th.is_empty() { fpath } else { th },
                    snippet: String::new(),
                    name: fname,
                });
            }
            "video" | "manga" => {
                let th = generate_single_thumbnail(&fpath, cache_dir, false);
                previews.push(FolderPreviewItem {
                    kind: if kind == "manga" { "image" } else { "video" }.to_string(),
                    thumb: th,
                    snippet: String::new(),
                    name: fname,
                });
            }
            _ => {
                let mut snippet = String::new();
                if let Ok(mut f) = File::open(&fpath) {
                    let mut buf = [0u8; 260];
                    if let Ok(n) = f.read(&mut buf) {
                        if !buf[..n].contains(&0) {
                            let txt = String::from_utf8_lossy(&buf[..n]);
                            let lines: Vec<&str> = txt
                                .lines()
                                .map(|l| l.trim())
                                .filter(|l| !l.is_empty())
                                .take(4)
                                .collect();
                            snippet = lines.join("\n").chars().take(100).collect();
                        }
                    }
                }
                previews.push(FolderPreviewItem {
                    kind: "text".to_string(),
                    thumb: String::new(),
                    snippet: if snippet.is_empty() { fname.clone() } else { snippet },
                    name: fname,
                });
            }
        }
    }
    previews
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_sdf_rounded_corners_transparent() {
        let mut img = RgbaImage::from_pixel(100, 100, image::Rgba([255, 100, 50, 255]));
        apply_sdf_rounded_corners(&mut img, 0.08, 6.0);
        // Corner pixel must be transparent (alpha 0)
        assert_eq!(img.get_pixel(0, 0)[3], 0);
        // Center pixel must remain opaque
        assert_eq!(img.get_pixel(50, 50)[3], 255);
    }
}
