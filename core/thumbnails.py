import os
import re
import io
import time
import hashlib
import json
import threading
import tempfile
import subprocess
import shutil
import zipfile
from pathlib import Path
from PySide6.QtCore import QObject, Signal, QRunnable, QThreadPool, QTimer
from PIL import Image, ImageDraw, ImageChops
from core import rust_bridge

_MANIFEST_LOCK = threading.Lock()
_GEN_LOCKS_GUARD = threading.Lock()
_GEN_KEY_LOCKS = {}


def _get_key_lock(hash_key: str) -> threading.Lock:
    with _GEN_LOCKS_GUARD:
        lk = _GEN_KEY_LOCKS.get(hash_key)
        if lk is None:
            lk = threading.Lock()
            _GEN_KEY_LOCKS[hash_key] = lk
        return lk


def _natural_sort_key(s: str):
    return [int(c) if c.isdigit() else c.lower() for c in re.split(r'(\d+)', str(s))]


def _is_file_incomplete(file_path: str) -> bool:
    """Strict guard: never generate thumbnails for actively downloading or tiny/corrupt files."""
    for sidecar in (".aria2", ".part", ".crdownload", ".tmp", ".!qb"):
        if os.path.exists(file_path + sidecar):
            return True
    try:
        st = os.stat(file_path)
        ext = os.path.splitext(file_path)[1].lower()
        min_bytes = 1024 if ext in MANGA_EXTS else 65536
        if st.st_size < min_bytes:
            return True
    except OSError:
        return True
    return False


IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".ico"}
VIDEO_EXTS = {".mp4", ".mkv", ".webm", ".avi", ".mov", ".flv", ".m4v"}
MANGA_EXTS = {".cbz", ".pdf"}
TEXT_EXTS = {
    ".txt", ".md", ".py", ".rs", ".json", ".toml", ".yaml", ".yml",
    ".ini", ".conf", ".cfg", ".sh", ".c", ".cpp", ".h", ".hpp",
    ".js", ".ts", ".qml", ".html", ".css", ".xml", ".csv", ".log",
    ".srt", ".ass", ".sub"
}


def _get_ephemeral_preview_dir() -> Path:
    xdg_run = os.environ.get("XDG_RUNTIME_DIR", "")
    if xdg_run and os.path.isdir(xdg_run):
        d = Path(xdg_run) / "find" / "folder_previews"
    else:
        d = Path(tempfile.gettempdir()) / f"find_ephemeral_previews_{os.getuid()}"
    d.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(d, 0o700)
    except OSError:
        pass
    return d


EPHEMERAL_DIR = _get_ephemeral_preview_dir()


def _apply_rounded_corners_to_file(img_path: Path, radius: int = 18):
    """Applies clean anti-aliased rounded corners while preserving transparent PNG alpha channels!"""
    try:
        if not img_path.exists():
            return
        with Image.open(img_path) as im:
            im_rgba = im.convert("RGBA")
            w, h = im_rgba.size
            orig_alpha = im_rgba.getchannel("A")
            extrema = orig_alpha.getextrema()
            has_transparency = extrema is not None and extrema[0] < 250

            scale = 2
            mask = Image.new("L", (w * scale, h * scale), 0)
            draw = ImageDraw.Draw(mask)
            r = max(6, int(min(w, h) * 0.08)) * scale
            draw.rounded_rectangle((0, 0, w * scale - 1, h * scale - 1), radius=r, fill=255)
            mask = mask.resize((w, h), Image.Resampling.LANCZOS)

            if has_transparency:
                combined_alpha = ImageChops.multiply(orig_alpha, mask)
                im_rgba.putalpha(combined_alpha)
            else:
                im_rgba.putalpha(mask)
            im_rgba.save(str(img_path), "PNG", optimize=True)
    except Exception:
        pass


def _record_manifest_entry(cache_dir: Path, thumb_filename: str, src_path: str):
    manifest_path = cache_dir.parent / "thumb_manifest.json"
    with _MANIFEST_LOCK:
        try:
            data = {}
            if manifest_path.exists():
                with open(manifest_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    if isinstance(loaded, dict):
                        data = loaded
            data[thumb_filename] = {"src": src_path, "seen": int(time.time())}
            tmp = manifest_path.with_suffix(f".tmp.{os.getpid()}.{threading.get_ident()}")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(tmp, manifest_path)
        except Exception:
            pass


def generate_single_thumbnail_sync(file_path: str, cache_dir: Path, save_to_cache: bool = True) -> str:
    if rust_bridge.HAS_RUST_CORE:
        try:
            return rust_bridge.generate_single_thumbnail(file_path, str(cache_dir), save_to_cache)
        except Exception:
            pass
    try:
        p = Path(file_path)
        if not p.exists() or not p.is_file():
            return ""
        ext = p.suffix.lower()
        if ext not in IMAGE_EXTS and ext not in VIDEO_EXTS and ext not in MANGA_EXTS:
            return ""

        if not save_to_cache and ext == ".svg":
            return str(p)

        st = p.stat()
        if ext in VIDEO_EXTS:
            # Videos: filename + size so moving between folders keeps cache shared between Find & --mh without collisions
            key = f"{p.name}_{st.st_size}_v5_vid".encode("utf-8")
        elif ext in MANGA_EXTS:
            # Manga chapters: filename + size + mtime
            key = f"{p.name}_{st.st_size}_{int(st.st_mtime)}_v5_manga".encode("utf-8")
        else:
            # Images: full path + size + mtime so identical names like icon.ico in different folders NEVER collide
            key = f"{os.path.abspath(str(p))}_{st.st_size}_{int(st.st_mtime)}_v5_img".encode("utf-8")
        hash_base = hashlib.md5(key).hexdigest()
        target_dir = cache_dir

        # Fast-path cache check before acquiring lock
        for cand_ext in (".png", ".jpg"):
            cand = target_dir / f"{hash_base}{cand_ext}"
            if cand.exists() and cand.stat().st_size > 200:
                try:
                    if (time.time() - cand.stat().st_mtime) > 3600:
                        os.utime(cand, None)
                except OSError:
                    pass
                return str(cand)

        if ext == ".svg":
            return str(p)

        # Strict guard: skip incomplete/downloading video or manga files
        if (ext in VIDEO_EXTS or ext in MANGA_EXTS) and _is_file_incomplete(str(p)):
            return ""

        # Per-file lock prevents duplicate ffmpeg/mutool runs for the same item
        with _get_key_lock(hash_base):
            for cand_ext in (".png", ".jpg"):
                cand = target_dir / f"{hash_base}{cand_ext}"
                if cand.exists() and cand.stat().st_size > 200:
                    return str(cand)

            thumb_path = target_dir / f"{hash_base}.png"
            tmp_thumb = target_dir / f"{hash_base}.tmp.{os.getpid()}.{threading.get_ident()}.png"

            if ext == ".cbz":
                try:
                    with zipfile.ZipFile(str(p), "r") as zf:
                        img_names = [
                            name for name in zf.namelist()
                            if not name.endswith("/")
                            and "__MACOSX" not in name
                            and not os.path.basename(name).startswith(".")
                            and os.path.splitext(name)[1].lower() in IMAGE_EXTS
                        ]
                        if not img_names:
                            return ""
                        img_names.sort(key=_natural_sort_key)
                        first_data = zf.read(img_names[0])
                    with Image.open(io.BytesIO(first_data)) as img:
                        img.thumbnail((480, 720), Image.Resampling.LANCZOS)
                        img.convert("RGBA").save(str(tmp_thumb), "PNG", optimize=True)
                    _apply_rounded_corners_to_file(tmp_thumb)
                    os.replace(tmp_thumb, thumb_path)
                    if save_to_cache:
                        _record_manifest_entry(cache_dir, thumb_path.name, file_path)
                    return str(thumb_path)
                except Exception:
                    if tmp_thumb.exists():
                        try:
                            tmp_thumb.unlink()
                        except OSError:
                            pass
                    return ""

            if ext == ".pdf":
                tmp_raw = target_dir / f"{hash_base}.raw.{os.getpid()}.{threading.get_ident()}.png"
                rendered_ok = False
                try:
                    if shutil.which("mutool"):
                        res_mu = subprocess.run(
                            ["mutool", "draw", "-F", "png", "-w", "480", "-o", str(tmp_raw), str(p), "1"],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            timeout=4.0,
                        )
                        if res_mu.returncode == 0 and tmp_raw.exists() and tmp_raw.stat().st_size > 200:
                            rendered_ok = True
                    if not rendered_ok and shutil.which("pdftoppm"):
                        prefix = str(tmp_raw.with_suffix(""))
                        res_pp = subprocess.run(
                            ["pdftoppm", "-png", "-scale-to-x", "480", "-scale-to-y", "-1", "-f", "1", "-l", "1", "-singlefile", str(p), prefix],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            timeout=5.0,
                        )
                        pp_out = Path(prefix + ".png")
                        if res_pp.returncode == 0 and pp_out.exists() and pp_out.stat().st_size > 200:
                            if pp_out != tmp_raw:
                                os.replace(pp_out, tmp_raw)
                            rendered_ok = True
                    if rendered_ok:
                        with Image.open(tmp_raw) as img:
                            img.thumbnail((480, 720), Image.Resampling.LANCZOS)
                            img.convert("RGBA").save(str(tmp_thumb), "PNG", optimize=True)
                        _apply_rounded_corners_to_file(tmp_thumb)
                        os.replace(tmp_thumb, thumb_path)
                        if save_to_cache:
                            _record_manifest_entry(cache_dir, thumb_path.name, file_path)
                        return str(thumb_path)
                except Exception:
                    pass
                finally:
                    for junk in (tmp_raw, tmp_thumb):
                        if junk.exists():
                            try:
                                junk.unlink()
                            except OSError:
                                pass
                return ""

            if ext in IMAGE_EXTS:
                with Image.open(p) as img:
                    img.thumbnail((420, 420))
                    img.convert("RGBA").save(str(tmp_thumb), "PNG", optimize=True)
                _apply_rounded_corners_to_file(tmp_thumb)
                os.replace(tmp_thumb, thumb_path)
                _record_manifest_entry(cache_dir, thumb_path.name, file_path)
                return str(thumb_path)

            if ext in VIDEO_EXTS and shutil.which("ffmpeg"):
                seek_sec = 12.0
                if shutil.which("ffprobe"):
                    try:
                        probe_cmd = [
                            "ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "default=noprint_wrappers=1:nokey=1", str(p)
                        ]
                        pr = subprocess.run(probe_cmd, capture_output=True, text=True, timeout=1.5)
                        if pr.returncode == 0 and pr.stdout.strip():
                            duration = float(pr.stdout.strip())
                            if duration > 10.0:
                                seek_sec = round(min(180.0, max(5.0, duration * 0.12)), 2)
                            elif duration > 1.0:
                                seek_sec = round(duration * 0.2, 2)
                    except Exception:
                        pass

                cmd_smart = [
                    "ffmpeg", "-v", "quiet", "-y", "-ss", str(seek_sec), "-i", str(p),
                    "-vframes", "1", "-vf", "scale='min(480,iw)':-1", str(tmp_thumb)
                ]
                res2 = subprocess.run(cmd_smart, timeout=3.0)
                if res2.returncode == 0 and tmp_thumb.exists() and tmp_thumb.stat().st_size > 200:
                    _apply_rounded_corners_to_file(tmp_thumb)
                    os.replace(tmp_thumb, thumb_path)
                    _record_manifest_entry(cache_dir, thumb_path.name, file_path)
                    return str(thumb_path)
                if tmp_thumb.exists():
                    try:
                        tmp_thumb.unlink()
                    except OSError:
                        pass

            cmd_cover = [
                "ffmpeg", "-v", "quiet", "-y", "-i", str(p),
                "-map", "0:v:1", "-vframes", "1",
                "-vf", "scale='min(480,iw)':-1", str(thumb_path)
            ]
            res = subprocess.run(cmd_cover, timeout=1.5)
            if res.returncode == 0 and thumb_path.exists() and thumb_path.stat().st_size > 0:
                _apply_rounded_corners_to_file(thumb_path)
                if save_to_cache:
                    _record_manifest_entry(cache_dir, thumb_path.name, file_path)
                return str(thumb_path)

            cmd_zero = [
                "ffmpeg", "-v", "quiet", "-y", "-i", str(p),
                "-vframes", "1", "-vf", "scale='min(480,iw)':-1", str(thumb_path)
            ]
            res3 = subprocess.run(cmd_zero, timeout=2.0)
            if res3.returncode == 0 and thumb_path.exists() and thumb_path.stat().st_size > 0:
                _apply_rounded_corners_to_file(thumb_path)
                if save_to_cache:
                    _record_manifest_entry(cache_dir, thumb_path.name, file_path)
                return str(thumb_path)
    except Exception:
        pass
    return ""


class ThumbnailTask(QRunnable):
    def __init__(self, file_path: str, cache_dir: Path, callback_signal, is_valid_fn=None):
        super().__init__()
        self.file_path = file_path
        self.cache_dir = cache_dir
        self.callback_signal = callback_signal
        self.is_valid_fn = is_valid_fn

    def run(self):
        if callable(self.is_valid_fn) and not self.is_valid_fn(self.file_path):
            return
        res = generate_single_thumbnail_sync(self.file_path, self.cache_dir, save_to_cache=True)
        if res:
            if callable(self.is_valid_fn) and not self.is_valid_fn(self.file_path):
                return
            if hasattr(self.callback_signal, "emit"):
                self.callback_signal.emit(self.file_path, res)
            elif callable(self.callback_signal):
                self.callback_signal(self.file_path, res)


class FolderPreviewTask(QRunnable):
    """
    Fast Breadth-First search across the folder and its subfolders.
    Immediately stops scanning as soon as up to 4 media (video/image) files are found.
    """
    def __init__(self, folder_path: str, cache_dir: Path, show_hidden: bool, callback_signal):
        super().__init__()
        self.folder_path = folder_path
        self.cache_dir = cache_dir
        self.show_hidden = show_hidden
        self.callback_signal = callback_signal

    def run(self):
        if rust_bridge.HAS_RUST_CORE:
            try:
                previews = rust_bridge.scan_folder_preview(self.folder_path, str(self.cache_dir), self.show_hidden)
                if previews:
                    if hasattr(self.callback_signal, "emit"):
                        self.callback_signal.emit(self.folder_path, previews)
                    elif callable(self.callback_signal):
                        self.callback_signal(self.folder_path, previews)
                return
            except Exception:
                pass
        media_hits = []
        text_hits = []

        try:
            root_p = Path(self.folder_path)
            if not root_p.exists() or not root_p.is_dir():
                return

            queue = [(str(root_p), 0)]
            visited_dirs = 0
            max_dirs_to_visit = 25
            max_depth = 3

            while queue and len(media_hits) < 4 and visited_dirs < max_dirs_to_visit:
                curr_dir, depth = queue.pop(0)
                visited_dirs += 1
                sub_dirs = []

                try:
                    with os.scandir(curr_dir) as it:
                        for entry in it:
                            if not self.show_hidden and entry.name.startswith("."):
                                continue
                            try:
                                if entry.is_dir(follow_symlinks=False):
                                    if depth < max_depth:
                                        sub_dirs.append((entry.path, depth + 1))
                                elif entry.is_file(follow_symlinks=True):
                                    ext = Path(entry.name).suffix.lower()
                                    if ext in VIDEO_EXTS:
                                        media_hits.append(("video", entry.path, entry.name))
                                        if len(media_hits) >= 4:
                                            break
                                    elif ext in IMAGE_EXTS:
                                        media_hits.append(("image", entry.path, entry.name))
                                        if len(media_hits) >= 4:
                                            break
                                    elif ext in MANGA_EXTS:
                                        media_hits.append(("manga", entry.path, entry.name))
                                        if len(media_hits) >= 4:
                                            break
                                    elif ext in TEXT_EXTS and len(text_hits) < 2:
                                        text_hits.append(("text", entry.path, entry.name))
                            except OSError:
                                pass
                except OSError:
                    pass

                if len(media_hits) >= 4:
                    break
                queue.extend(sub_dirs)

            videos = [x for x in media_hits if x[0] == "video"]
            images = [x for x in media_hits if x[0] == "image"]
            mangas = sorted([x for x in media_hits if x[0] == "manga"], key=lambda it: _natural_sort_key(it[2]))
            combined = (videos + images + mangas + text_hits)[:4]

            previews = []
            for kind, fpath, fname in combined:
                if kind == "image":
                    thumb = generate_single_thumbnail_sync(fpath, self.cache_dir, save_to_cache=False)
                    previews.append({
                        "kind": "image",
                        "thumb": thumb if thumb else fpath,
                        "snippet": "",
                        "name": fname
                    })
                elif kind in ("video", "manga"):
                    thumb = generate_single_thumbnail_sync(fpath, self.cache_dir, save_to_cache=False)
                    previews.append({
                        "kind": "image" if kind == "manga" else "video",
                        "thumb": thumb,
                        "snippet": "",
                        "name": fname
                    })
                elif kind == "text":
                    snippet = ""
                    try:
                        with open(fpath, "rb") as tf:
                            raw = tf.read(260)
                            if b"\0" not in raw:
                                lines = [ln.strip() for ln in raw.decode("utf-8", errors="ignore").splitlines() if ln.strip()]
                                snippet = "\n".join(lines[:4])[:100]
                    except Exception:
                        pass
                    previews.append({
                        "kind": "text",
                        "thumb": "",
                        "snippet": snippet if snippet else fname,
                        "name": fname
                    })

            if previews:
                if hasattr(self.callback_signal, "emit"):
                    self.callback_signal.emit(self.folder_path, previews)
                elif callable(self.callback_signal):
                    self.callback_signal(self.folder_path, previews)
        except Exception:
            pass


class ThumbnailManager(QObject):
    thumbnailReady = Signal(str, str)
    folderPreviewReady = Signal(str, list)
    _internalThumbnailDone = Signal(str, str)
    _internalFolderPreviewDone = Signal(str, list)
    _internalScheduleFolderCacheSave = Signal()

    def __init__(self, cache_dir: Path, parent=None):
        super().__init__(parent)
        self.cache_dir = cache_dir / "thumbs"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.thread_pool = QThreadPool(self)
        self.thread_pool.setMaxThreadCount(4)
        self.folder_pool = QThreadPool(self)
        self.folder_pool.setMaxThreadCount(2)
        self.requested = set()
        self.in_flight = set()
        self.requested_folders = set()
        self.in_flight_folders = set()
        self._folder_cache_file = cache_dir / "folder_previews_cache.json"
        self.folder_cache = self._load_folder_cache_from_disk()
        self._folder_cache_save_timer = QTimer(self)
        self._folder_cache_save_timer.setSingleShot(True)
        self._folder_cache_save_timer.setInterval(1200)
        self._folder_cache_save_timer.timeout.connect(self._flush_folder_cache_to_disk)
        self._internalThumbnailDone.connect(self._on_thumb_task_done)
        self._internalFolderPreviewDone.connect(self._on_folder_task_done)
        self._internalScheduleFolderCacheSave.connect(self._save_folder_cache_to_disk)

    def _load_folder_cache_from_disk(self) -> dict:
        if self._folder_cache_file.exists():
            try:
                with open(self._folder_cache_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        return data
            except Exception:
                pass
        return {}

    def _save_folder_cache_to_disk(self):
        self._folder_cache_save_timer.start()

    def _flush_folder_cache_to_disk(self):
        snapshot = dict(self.folder_cache)
        def _write():
            try:
                tmp = self._folder_cache_file.with_suffix(f".tmp.{os.getpid()}.{threading.get_ident()}")
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(snapshot, f)
                os.replace(tmp, self._folder_cache_file)
            except Exception:
                pass
        QThreadPool.globalInstance().start(_write)

    def remove_thumbnail_for_path(self, file_path: str):
        try:
            manifest_path = self.cache_dir.parent / "thumb_manifest.json"
            if manifest_path.exists():
                with open(manifest_path, "r", encoding="utf-8") as f:
                    manifest = json.load(f)
                to_delete = [
                    k for k, v in manifest.items()
                    if v.get("src") == file_path or v.get("src", "").startswith(file_path + "/")
                ]
                for k in to_delete:
                    tp = self.cache_dir / k
                    if tp.exists():
                        try:
                            tp.unlink()
                        except OSError:
                            pass
                    manifest.pop(k, None)
                if to_delete:
                    with open(manifest_path, "w", encoding="utf-8") as f:
                        json.dump(manifest, f)
        except Exception:
            pass

    @staticmethod
    def is_supported_thumb_ext(file_path: str) -> bool:
        if not file_path:
            return False
        ext_low = os.path.splitext(file_path)[1].lower()
        return ext_low in IMAGE_EXTS or ext_low in VIDEO_EXTS or ext_low in MANGA_EXTS

    def get_existing_thumbnail(self, file_path: str):
        if not file_path:
            return ""
        if rust_bridge.HAS_RUST_CORE:
            try:
                return rust_bridge.get_existing_thumbnail(file_path, str(self.cache_dir))
            except Exception:
                pass
        ext_low = os.path.splitext(file_path)[1].lower()
        if ext_low == ".svg":
            return file_path
        if ext_low not in IMAGE_EXTS and ext_low not in VIDEO_EXTS and ext_low not in MANGA_EXTS:
            return ""
        try:
            st = os.stat(file_path)
            if ext_low in VIDEO_EXTS:
                key = f"{os.path.basename(file_path)}_{st.st_size}_v5_vid".encode("utf-8")
            elif ext_low in MANGA_EXTS:
                key = f"{os.path.basename(file_path)}_{st.st_size}_{int(st.st_mtime)}_v5_manga".encode("utf-8")
            else:
                key = f"{os.path.abspath(file_path)}_{st.st_size}_{int(st.st_mtime)}_v5_img".encode("utf-8")
            hash_base = hashlib.md5(key).hexdigest()
            for ext in (".png", ".jpg"):
                thumb_path = self.cache_dir / f"{hash_base}{ext}"
                if thumb_path.exists() and thumb_path.stat().st_size > 0:
                    return str(thumb_path)
        except Exception:
            pass
        return ""

    def get_cached_folder_preview(self, folder_path: str):
        cached = self.folder_cache.get(folder_path, [])
        if not cached:
            return []
        for entry in cached:
            th = entry.get("thumb", "") if isinstance(entry, dict) else ""
            if th and not os.path.exists(th):
                self.folder_cache.pop(folder_path, None)
                self._internalScheduleFolderCacheSave.emit()
                return []
        return cached

    def is_path_still_active(self, file_path: str) -> bool:
        return file_path in self.requested

    def _mark_in_flight(self, file_path: str) -> bool:
        if file_path not in self.requested:
            return False
        self.in_flight.add(file_path)
        return True

    def request_thumbnail(self, file_path: str, is_high_priority: bool = False):
        if not file_path:
            return

        ext = Path(file_path).suffix.lower()
        if ext not in IMAGE_EXTS and ext not in VIDEO_EXTS and ext not in MANGA_EXTS:
            return

        existing = self.get_existing_thumbnail(file_path)
        if existing:
            self.requested.discard(file_path)
            self.in_flight.discard(file_path)
            self.thumbnailReady.emit(file_path, existing)
            return

        if file_path in self.in_flight:
            return
        if file_path in self.requested and not is_high_priority:
            return

        self.requested.add(file_path)
        task = ThumbnailTask(file_path, self.cache_dir, self._internalThumbnailDone, self._mark_in_flight)
        prio = 100 if is_high_priority else 10
        self.thread_pool.start(task, priority=prio)

    def prune_stale_requests(self, active_window_paths: set):
        """Cancels queued (not yet running) tasks that scrolled out of the active viewport window."""
        if not active_window_paths:
            return
        to_drop = [p for p in list(self.requested) if p not in active_window_paths and p not in self.in_flight]
        for p in to_drop:
            self.requested.discard(p)

    def _on_thumb_task_done(self, file_path: str, thumb_path: str):
        self.requested.discard(file_path)
        self.in_flight.discard(file_path)
        if thumb_path:
            self.thumbnailReady.emit(file_path, thumb_path)

    def request_folder_preview(self, folder_path: str, show_hidden: bool = False, is_high_priority: bool = False):
        if not folder_path:
            return
        if folder_path in self.folder_cache:
            if self.folder_cache[folder_path]:
                self.folderPreviewReady.emit(folder_path, self.folder_cache[folder_path])
            return
        if folder_path in self.in_flight_folders or folder_path in self.requested_folders:
            return

        self.requested_folders.add(folder_path)
        self.in_flight_folders.add(folder_path)
        task = FolderPreviewTask(folder_path, self.cache_dir, show_hidden, self._internalFolderPreviewDone)
        prio = 90 if is_high_priority else 10
        self.folder_pool.start(task, priority=prio)

    def _on_folder_task_done(self, folder_path: str, previews: list):
        self.requested_folders.discard(folder_path)
        self.in_flight_folders.discard(folder_path)
        self.folder_cache[folder_path] = previews if previews else []
        if previews:
            self._save_folder_cache_to_disk()
            self.folderPreviewReady.emit(folder_path, previews)
