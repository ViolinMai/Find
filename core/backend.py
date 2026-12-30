import os
import sys
import re
import time
import socket
import hashlib
import tempfile
import stat as stat_mod
import json
import heapq
import configparser
import mimetypes
import subprocess
import shutil
import threading
from urllib.parse import unquote
from datetime import datetime
from pathlib import Path
from PySide6.QtCore import QObject, Slot, Property, Signal, QRunnable, QThreadPool, QFileSystemWatcher, QTimer, QUrl, Qt
from PySide6.QtGui import QGuiApplication, QDrag, QPixmap, QPainter, QColor, QFont, QDesktopServices
from PySide6.QtCore import QMimeData
from core.models import FileListModel, MediaHubSectionModel
from core.config import ConfigManager
from core.thumbnails import ThumbnailManager, IMAGE_EXTS, VIDEO_EXTS, MANGA_EXTS

SUBTITLE_EXTS = {".srt", ".ass", ".ssa", ".sub", ".vtt", ".idx", ".sup", ".smi"}
FONT_EXTS = {".ttf", ".otf", ".woff", ".woff2", ".ttc"}
ARCHIVE_EXTS = {".zip", ".tar", ".gz", ".tgz", ".bz2", ".tbz2", ".xz", ".txz", ".7z", ".rar"}
from core.search import SearchManager
from core.picker_context import PickerContext
from core.portal_service import SystemIntegrationBridge, install_desktop_and_set_default, is_default_file_manager
from core.jellyfin_bridge import JellyfinBridge, JellyfinSignals, JellyfinFolderSyncTask, post_jellyfin_playback_event
from core.airing_tracker import AiringTracker
from core.debug_profiler import PERF
from core import rust_bridge

import pwd
import grp

EXECUTABLE_EXTS = {".appimage", ".sh", ".bin", ".run", ".out", ".py"}

BUNDLED_ICONS_DIR = Path(__file__).resolve().parent.parent / "icons"

CURATED_EXT_ICONS = {
    ".py": ("python.svg", "Python Script"),
    ".pyc": ("python-misc.svg", "Python Bytecode"),
    ".pyd": ("python-misc.svg", "Python Extension"),
    ".ipynb": ("jupyter.svg", "Jupyter Notebook"),
    ".rs": ("rust.svg", "Rust Source"),
    ".c": ("c.svg", "C Source"),
    ".h": ("h.svg", "C Header"),
    ".cpp": ("cpp.svg", "C++ Source"),
    ".cc": ("cpp.svg", "C++ Source"),
    ".cxx": ("cpp.svg", "C++ Source"),
    ".hpp": ("hpp.svg", "C++ Header"),
    ".hxx": ("hpp.svg", "C++ Header"),
    ".cs": ("csharp.svg", "C# Source"),
    ".go": ("go.svg", "Go Source"),
    ".mod": ("go-mod.svg", "Go Module"),
    ".java": ("java.svg", "Java Source"),
    ".class": ("javaclass.svg", "Java Class"),
    ".jar": ("jar.svg", "Java Archive"),
    ".kt": ("kotlin.svg", "Kotlin Source"),
    ".kts": ("kotlin.svg", "Kotlin Script"),
    ".js": ("javascript.svg", "JavaScript"),
    ".mjs": ("javascript.svg", "JS Module"),
    ".cjs": ("javascript.svg", "CommonJS"),
    ".jsx": ("react.svg", "React JSX"),
    ".ts": ("typescript.svg", "TypeScript"),
    ".tsx": ("react_ts.svg", "React TSX"),
    ".d.ts": ("typescript-def.svg", "TypeScript Definitions"),
    ".vue": ("vue.svg", "Vue Component"),
    ".svelte": ("svelte.svg", "Svelte Component"),
    ".astro": ("astro.svg", "Astro Component"),
    ".html": ("html.svg", "HTML Document"),
    ".htm": ("html.svg", "HTML Document"),
    ".css": ("css.svg", "CSS Stylesheet"),
    ".scss": ("sass.svg", "Sass Stylesheet"),
    ".sass": ("sass.svg", "Sass Stylesheet"),
    ".less": ("less.svg", "Less Stylesheet"),
    ".json": ("json.svg", "JSON Document"),
    ".jsonc": ("json.svg", "JSON with Comments"),
    ".toml": ("toml.svg", "TOML Config"),
    ".yaml": ("yaml.svg", "YAML Config"),
    ".yml": ("yaml.svg", "YAML Config"),
    ".xml": ("xml.svg", "XML Document"),
    ".xaml": ("xaml.svg", "XAML Document"),
    ".svg": ("svg.svg", "SVG Vector Image"),
    ".md": ("markdown.svg", "Markdown Document"),
    ".mdx": ("mdx.svg", "MDX Document"),
    ".txt": ("document.svg", "Text Document"),
    ".log": ("log.svg", "Log File"),
    ".pdf": ("pdf.svg", "PDF Document"),
    ".epub": ("epub.svg", "EPUB Book"),
    ".doc": ("word.svg", "Word Document"),
    ".docx": ("word.svg", "Word Document"),
    ".ppt": ("powerpoint.svg", "PowerPoint Presentation"),
    ".pptx": ("powerpoint.svg", "PowerPoint Presentation"),
    ".xls": ("table.svg", "Spreadsheet"),
    ".xlsx": ("table.svg", "Excel Spreadsheet"),
    ".csv": ("table.svg", "CSV Spreadsheet"),
    ".tsv": ("table.svg", "TSV Spreadsheet"),
    ".sql": ("database.svg", "SQL Database Script"),
    ".db": ("database.svg", "SQLite Database"),
    ".sqlite": ("database.svg", "SQLite Database"),
    ".sqlite3": ("database.svg", "SQLite Database"),
    ".sh": ("console.svg", "Shell Script"),
    ".bash": ("console.svg", "Bash Script"),
    ".zsh": ("console.svg", "Zsh Script"),
    ".fish": ("console.svg", "Fish Script"),
    ".ps1": ("powershell.svg", "PowerShell Script"),
    ".bat": ("console.svg", "Batch Script"),
    ".cmd": ("command.svg", "Command Script"),
    ".lua": ("lua.svg", "Lua Script"),
    ".luau": ("luau.svg", "Luau Script"),
    ".php": ("php.svg", "PHP Script"),
    ".rb": ("ruby.svg", "Ruby Script"),
    ".pl": ("perl.svg", "Perl Script"),
    ".swift": ("swift.svg", "Swift Source"),
    ".dart": ("dart.svg", "Dart Source"),
    ".zig": ("zig.svg", "Zig Source"),
    ".nim": ("nim.svg", "Nim Source"),
    ".ex": ("elixir.svg", "Elixir Source"),
    ".exs": ("elixir.svg", "Elixir Script"),
    ".erl": ("erlang.svg", "Erlang Source"),
    ".hs": ("haskell.svg", "Haskell Source"),
    ".ml": ("ocaml.svg", "OCaml Source"),
    ".r": ("r.svg", "R Script"),
    ".jl": ("julia.svg", "Julia Source"),
    ".scala": ("scala.svg", "Scala Source"),
    ".groovy": ("groovy.svg", "Groovy Source"),
    ".gradle": ("gradle.svg", "Gradle Config"),
    ".cmake": ("cmake.svg", "CMake Script"),
    ".makefile": ("makefile.svg", "Makefile"),
    ".mk": ("makefile.svg", "Makefile"),
    ".dockerfile": ("docker.svg", "Dockerfile"),
    ".nix": ("nix.svg", "Nix Expression"),
    ".qml": ("slint.svg", "QML UI File"),
    ".slint": ("slint.svg", "Slint UI File"),
    ".graphql": ("graphql.svg", "GraphQL Query"),
    ".gql": ("graphql.svg", "GraphQL Query"),
    ".proto": ("proto.svg", "Protocol Buffers"),
    ".wasm": ("webassembly.svg", "WebAssembly Binary"),
    ".asm": ("assembly.svg", "Assembly Source"),
    ".s": ("assembly.svg", "Assembly Source"),
    ".vim": ("vim.svg", "Vim Script"),
    ".ini": ("settings.svg", "INI Config"),
    ".conf": ("settings.svg", "Configuration File"),
    ".cfg": ("settings.svg", "Configuration File"),
    ".env": ("tune.svg", "Environment File"),
    ".service": ("systemd.svg", "systemd Service"),
    ".lock": ("lock.svg", "Lockfile"),
    ".key": ("key.svg", "Security Key"),
    ".pem": ("certificate.svg", "SSL Certificate"),
    ".crt": ("certificate.svg", "Certificate"),
    ".cer": ("certificate.svg", "Certificate"),
    ".pub": ("key.svg", "Public Key"),
    ".zip": ("zip.svg", "ZIP Archive"),
    ".tar": ("zip.svg", "TAR Archive"),
    ".gz": ("zip.svg", "GZip Archive"),
    ".tgz": ("zip.svg", "TAR.GZ Archive"),
    ".bz2": ("zip.svg", "BZip2 Archive"),
    ".xz": ("zip.svg", "XZ Archive"),
    ".txz": ("zip.svg", "TAR.XZ Archive"),
    ".7z": ("zip.svg", "7-Zip Archive"),
    ".rar": ("zip.svg", "RAR Archive"),
    ".zst": ("zip.svg", "Zstandard Archive"),
    ".mp3": ("audio.svg", "MP3 Audio"),
    ".flac": ("audio.svg", "FLAC Audio"),
    ".wav": ("audio.svg", "WAV Audio"),
    ".ogg": ("audio.svg", "OGG Audio"),
    ".m4a": ("audio.svg", "M4A Audio"),
    ".aac": ("audio.svg", "AAC Audio"),
    ".opus": ("audio.svg", "Opus Audio"),
    ".srt": ("srt.png", "SubRip Subtitles"),
    ".ass": ("ass.png", "ASS Subtitles"),
    ".ssa": ("ass.png", "SSA Subtitles"),
    ".vtt": ("subtitles.svg", "WebVTT Subtitles"),
    ".sub": ("subtitles.svg", "Subtitle File"),
    ".ttf": ("font.svg", "TrueType Font"),
    ".otf": ("font.svg", "OpenType Font"),
    ".woff": ("font.svg", "WOFF Font"),
    ".woff2": ("font.svg", "WOFF2 Font"),
    ".ttc": ("font.svg", "TrueType Collection Font"),
    ".exe": ("exe.svg", "Executable Binary"),
    ".msi": ("installation.svg", "Windows Installer"),
    ".dll": ("dll.svg", "Dynamic Library"),
    ".so": ("lib.svg", "Shared Object Library"),
    ".a": ("lib.svg", "Static Library"),
    ".apk": ("android.svg", "Android Package"),
    ".iso": ("disc.svg", "Disc Image"),
    ".img": ("disc.svg", "Disk Image"),
    ".blend": ("blender.svg", "Blender 3D Project"),
    ".fbx": ("3d.svg", "FBX 3D Model"),
    ".obj": ("3d.svg", "OBJ 3D Model"),
    ".stl": ("3d.svg", "STL 3D Model"),
    ".gltf": ("3d.svg", "glTF 3D Model"),
    ".glb": ("3d.svg", "GLB 3D Model"),
    ".psd": ("adobe-photoshop.svg", "Photoshop Document"),
    ".ai": ("adobe-illustrator.svg", "Illustrator Document"),
    ".fig": ("figma.svg", "Figma Design"),
    ".drawio": ("drawio.svg", "Draw.io Diagram"),
    ".excalidraw": ("excalidraw.svg", "Excalidraw Board"),
    ".diff": ("diff.svg", "Diff Patch"),
    ".patch": ("diff.svg", "Patch File"),
    ".torrent": (" url.svg".strip(), "BitTorrent File"),
}

SPECIAL_FILENAME_ICONS = {
    "cmakelists.txt": ("cmake.svg", "CMakeLists"),
    "makefile": ("makefile.svg", "Makefile"),
    "dockerfile": ("docker.svg", "Dockerfile"),
    "docker-compose.yml": ("docker.svg", "Docker Compose"),
    "docker-compose.yaml": ("docker.svg", "Docker Compose"),
    "cargo.toml": ("rust.svg", "Cargo Manifest"),
    "cargo.lock": ("lock.svg", "Cargo Lockfile"),
    "package.json": ("nodejs.svg", "Node Package"),
    "package-lock.json": ("npm.svg", "NPM Lockfile"),
    "tsconfig.json": ("tsconfig.svg", "TypeScript Config"),
    "jsconfig.json": ("jsconfig.svg", "JavaScript Config"),
    "pyproject.toml": ("python.svg", "Python Project"),
    "requirements.txt": ("python-misc.svg", "Python Requirements"),
    "readme.md": ("readme.svg", "README Document"),
    "readme": ("readme.svg", "README Document"),
    "license": ("license.svg", "License"),
    "license.md": ("license.svg", "License"),
    "license.txt": ("license.svg", "License"),
    "changelog.md": ("changelog.svg", "Changelog"),
    ".gitignore": ("git.svg", "Git Ignore"),
    ".gitattributes": ("git.svg", "Git Attributes"),
    ".gitmodules": ("git.svg", "Git Submodules"),
    ".gitconfig": ("git.svg", "Git Config"),
    ".viminfo": ("vim.svg", "Vim Info"),
    ".vimrc": ("vim.svg", "Vim Config"),
    ".bashrc": ("console.svg", "Bash Config"),
    ".bash_profile": ("console.svg", "Bash Profile"),
    ".bash_history": ("console.svg", "Bash History"),
    ".zshrc": ("console.svg", "Zsh Config"),
    ".zsh_history": ("console.svg", "Zsh History"),
    ".profile": ("console.svg", "Shell Profile"),
    ".gtkrc-2.0": ("settings.svg", "GTK2 Config"),
    ".xinitrc": ("settings.svg", "X11 Init Config"),
    ".Xresources": ("settings.svg", "X11 Resources"),
    ".steampid": ("controller.svg", "Steam PID"),
    ".editorconfig": ("editorconfig.svg", "EditorConfig"),
    ".env": ("tune.svg", "Environment Config"),
}

EXTENSION_GROUPS = {
    "coding": {
        "title": "💻 Coding & Scripts",
        "extensions": {
            ".py", ".rs", ".c", ".h", ".cpp", ".hpp", ".cs", ".go", ".java", ".kt",
            ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".html",
            ".css", ".scss", ".sass", ".less", ".json", ".toml", ".yaml", ".yml",
            ".xml", ".sql", ".sh", ".bash", ".zsh", ".fish", ".lua", ".php", ".rb",
            ".pl", ".swift", ".dart", ".zig", ".nim", ".ex", ".exs", ".hs", ".r",
            ".jl", ".scala", ".qml", ".slint", ".cmake", ".nix", ".graphql", ".proto",
            ".ini", ".conf", ".cfg", ".env", ".service", ".dockerfile", ".makefile"
        }
    },
    "documents": {
        "title": "📄 Documents & Text",
        "extensions": {
            ".txt", ".md", ".mdx", ".pdf", ".epub", ".doc", ".docx", ".ppt", ".pptx",
            ".xls", ".xlsx", ".csv", ".tsv", ".log", ".rtf", ".odt", ".ods"
        }
    },
    "images": {
        "title": "🖼️ Images & Vector Art",
        "extensions": {
            ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".ico", ".svg", ".psd", ".ai"
        }
    },
    "videos": {
        "title": "🎬 Videos & Anime",
        "extensions": {
            ".mp4", ".mkv", ".webm", ".avi", ".mov", ".flv", ".m4v", ".ts", ".m2ts"
        }
    },
    "audio": {
        "title": "🎵 Audio & Music",
        "extensions": {
            ".mp3", ".flac", ".wav", ".ogg", ".m4a", ".aac", ".opus", ".wma"
        }
    },
    "archives": {
        "title": "📦 Archives & Packages",
        "extensions": {
            ".zip", ".tar", ".gz", ".tgz", ".bz2", ".tbz2", ".xz", ".txz", ".7z", ".rar", ".zst"
        }
    },
    "subtitles": {
        "title": "💬 Subtitles",
        "extensions": {
            ".srt", ".ass", ".ssa", ".vtt", ".sub", ".idx", ".sup", ".smi"
        }
    }
}

PROTECTED_SYSTEM_PATHS = {
    "/", "/bin", "/boot", "/dev", "/etc", "/home", "/lib", "/lib64",
    "/mnt", "/opt", "/proc", "/root", "/run", "/sbin", "/srv", "/sys",
    "/tmp", "/usr", "/var", str(Path.home())
}


def find_matching_external_subs_for_video(video_file_path: str) -> list:
    """
    Scans the video file's directory (and Subs/Subtitles subfolders) for external subtitle files
    matching the original video filename stem so MPV always loads them regardless of Jellyfin titles.
    """
    if not video_file_path or not os.path.isfile(video_file_path):
        return []
    vp = Path(video_file_path)
    parent = vp.parent
    stem = vp.stem
    stem_low = stem.lower()
    matched = []
    seen = set()

    search_dirs = [parent]
    for sd_name in ("Subs", "subs", "Subtitles", "subtitles", stem):
        sd = parent / sd_name
        if sd.is_dir():
            search_dirs.append(sd)

    for sdir in search_dirs:
        try:
            with os.scandir(str(sdir)) as it:
                for entry in it:
                    if not entry.is_file():
                        continue
                    sp = Path(entry.name)
                    if sp.suffix.lower() not in SUBTITLE_EXTS:
                        continue
                    sub_stem_low = sp.stem.lower()
                    if (
                        sub_stem_low == stem_low
                        or sub_stem_low.startswith(stem_low + ".")
                        or sub_stem_low.startswith(stem_low + "_")
                        or sub_stem_low.startswith(stem_low + "-")
                        or sub_stem_low.startswith(stem_low + " ")
                    ):
                        abs_sub = os.path.abspath(entry.path)
                        if abs_sub not in seen:
                            seen.add(abs_sub)
                            matched.append(abs_sub)
        except OSError:
            pass

    def _sub_prio(p_str: str):
        nl = Path(p_str).stem.lower()
        is_ar = any(x in nl for x in (".ar", "_ar", "-ar", "arabic", "ara"))
        is_ass = p_str.lower().endswith((".ass", ".ssa"))
        return (0 if is_ar else 1, 0 if is_ass else 1, p_str)

    matched.sort(key=_sub_prio)
    return matched


def _get_secure_runtime_dir() -> Path:
    xdg_run = os.environ.get("XDG_RUNTIME_DIR", "")
    if xdg_run and os.path.isdir(xdg_run):
        rt = Path(xdg_run) / "find"
    else:
        rt = Path("/tmp") / f"find_runtime_{os.getuid()}"
    rt.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(rt, 0o700)
    except OSError:
        pass
    return rt


def _is_safe_extract_path(dest_dir: Path, member_name: str) -> bool:
    if not member_name:
        return False
    base_real = os.path.realpath(str(dest_dir))
    target_real = os.path.realpath(os.path.join(base_real, member_name))
    return target_real == base_real or target_real.startswith(base_real.rstrip(os.sep) + os.sep)


def _is_hdr_currently_enabled() -> bool:
    candidates = [
        shutil.which("toggle-hdr.sh"),
        str(Path.home() / ".local" / "bin" / "toggle-hdr.sh"),
    ]
    script_path = next((c for c in candidates if c and os.path.exists(c)), None)
    if not script_path:
        return False
    try:
        res = subprocess.run([script_path, "--status"], capture_output=True, text=True, timeout=3)
        if res.returncode == 0:
            out = (res.stdout or "").lower()
            return "hdr" in out and "srgb" not in out
    except Exception:
        pass
    return False


def _run_toggle_hdr_script(arg: str):
    """Executes toggle-hdr.sh with the given argument (--on, --off, --status)."""
    candidates = [
        shutil.which("toggle-hdr.sh"),
        str(Path.home() / ".local" / "bin" / "toggle-hdr.sh"),
    ]
    script_path = next((c for c in candidates if c and os.path.exists(c)), None)
    if not script_path:
        return
    try:
        subprocess.run(
            [script_path, arg],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=4
        )
    except Exception:
        pass


def detect_video_hdr_sync(file_path_str: str) -> bool:
    """
    Detects whether a video file contains HDR metadata (HDR10, HDR10+, Dolby Vision, PQ, HLG)
    primarily using `mediainfo --Output=JSON`, with fallback to `ffprobe`.
    """
    if shutil.which("mediainfo"):
        try:
            res = subprocess.run(
                ["mediainfo", "--Output=JSON", file_path_str],
                capture_output=True,
                text=True,
                timeout=2.5
            )
            if res.returncode == 0 and res.stdout:
                data = json.loads(res.stdout)
                tracks = data.get("media", {}).get("track", [])
                for t in tracks:
                    if t.get("@type") == "Video":
                        hdr_fmt = str(t.get("HDR_Format", "") or t.get("HDR_Format_Commercial", "") or "").upper()
                        transfer = str(t.get("transfer_characteristics", "") or t.get("transfer_characteristics_Original", "") or "").upper()
                        primaries = str(t.get("colour_primaries", "") or t.get("colour_primaries_Original", "") or "").upper()
                        if any(k in hdr_fmt for k in ("HDR", "DOLBY VISION", "SMPTE ST 2086", "SMPTE ST 2094", "SL-HDR")):
                            return True
                        if any(k in transfer for k in ("PQ", "SMPTE ST 2084", "HLG", "ARIB STD-B67")):
                            return True
                        if "BT.2020" in primaries and ("10" in str(t.get("BitDepth", "")) or "12" in str(t.get("BitDepth", ""))):
                            return True
                return False
        except Exception:
            pass

    if shutil.which("ffprobe"):
        try:
            res = subprocess.run(
                ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", "-select_streams", "v:0", file_path_str],
                capture_output=True,
                text=True,
                timeout=2.0
            )
            if res.returncode == 0 and res.stdout:
                data = json.loads(res.stdout)
                for s in data.get("streams", []):
                    tr = str(s.get("color_transfer", "")).lower()
                    prim = str(s.get("color_primaries", "")).lower()
                    if tr in ("smpte2084", "arib-std-b67"):
                        return True
                    for sd in s.get("side_data_list", []):
                        sd_type = str(sd.get("side_data_type", "")).lower()
                        if "mastering display" in sd_type or "content light" in sd_type or "dovi" in sd_type or "dolby" in sd_type:
                            return True
                    if "bt2020" in prim and tr not in ("", "bt709", "unknown"):
                        return True
        except Exception:
            pass
    return False


class HdrBatchDetectorTask(QRunnable):
    def __init__(self, items_to_probe: list, config_mgr, signals):
        super().__init__()
        self.items_to_probe = items_to_probe
        self.config_mgr = config_mgr
        self.signals = signals

    def run(self):
        dirty = False
        for fpath, mtime in self.items_to_probe:
            try:
                is_hdr = detect_video_hdr_sync(fpath)
                self.config_mgr.set_cached_hdr(fpath, mtime, is_hdr, flush=False)
                dirty = True
                self.signals.hdrStatusDetected.emit(fpath, is_hdr)
            except Exception:
                pass
        if dirty:
            self.config_mgr.save_hdr_cache()


class IconGalleryScannerTask(QRunnable):
    """Recursively scans icon directories for SVG/PNG/ICO/WEBP files and streams them to the Icon Browser."""
    def __init__(self, root_dirs: list, search_filter: str, signals):
        super().__init__()
        self.root_dirs = root_dirs
        self.search_filter = search_filter.strip().lower()
        self.signals = signals

    def run(self):
        if rust_bridge.HAS_RUST_CORE:
            try:
                icons = rust_bridge.scan_icon_gallery(self.root_dirs, self.search_filter, 600)
                self.signals.iconGalleryReady.emit(icons)
                return
            except Exception:
                pass
        icons = []
        seen = set()
        valid_exts = {".svg", ".png", ".ico", ".webp"}
        max_icons = 600

        for base_dir in self.root_dirs:
            if not base_dir or not os.path.isdir(base_dir):
                continue
            for root, dirs, files in os.walk(base_dir):
                dirs[:] = [d for d in dirs if not d.startswith(".")]
                for f in files:
                    ext = os.path.splitext(f)[1].lower()
                    if ext not in valid_exts:
                        continue
                    if self.search_filter and self.search_filter not in f.lower():
                        continue
                    full_p = os.path.join(root, f)
                    if full_p in seen:
                        continue
                    seen.add(full_p)
                    icons.append({
                        "name": os.path.splitext(f)[0],
                        "filename": f,
                        "path": full_p
                    })
                    if len(icons) >= max_icons:
                        self.signals.iconGalleryReady.emit(icons)
                        return
        self.signals.iconGalleryReady.emit(icons)


class CallableTask(QRunnable):
    """Wraps any Python callable in a proper QRunnable with autoDelete so QThreadPool never drops or GCs it."""
    def __init__(self, fn, on_done=None):
        super().__init__()
        self.setAutoDelete(True)
        self.fn = fn
        self.on_done = on_done

    def run(self):
        try:
            self.fn()
        finally:
            if callable(self.on_done):
                self.on_done(self)


class AsyncWorkerSignals(QObject):
    directoryLoaded = Signal(str, list)
    directoryLoadError = Signal(str, str)
    # Use object instead of 32-bit C++ int so folders > 2GB never overflow into negative bytes!
    folderSizeReady = Signal(str, object)
    multiSelectionSizeReady = Signal(str, object, int, int)
    trashSizeReady = Signal(object, int)
    recentEntriesReady = Signal(list)
    favoritesEntriesReady = Signal(list)
    mediaInfoReady = Signal(str, dict)
    mpvProgressUpdated = Signal(str, float, float, bool)
    mpvExternalSubDetected = Signal(str, str)
    mpvHdrSessionEnded = Signal(int)
    hdrStatusDetected = Signal(str, bool)
    externalPickerFinished = Signal(list)
    iconGalleryReady = Signal(list)
    archiveProgress = Signal(float, str)
    archiveFinished = Signal(bool, str, list)
    archivePasswordRequired = Signal(str, str, str, str)
    archiveContentsReady = Signal(str, dict)
    fileHashesReady = Signal(str, dict)
    mediaHubSectionsReady = Signal(list)
    storageAnalyzerReady = Signal(str, list, object)
    episodeQuickDetailsReady = Signal(str, str, str, bool)
    folderMediaSummaryReady = Signal(str, dict)
    cacheSizeCalculated = Signal(str)
    textPreviewReady = Signal(str, str)
    requestRefresh = Signal()


class ArchiveTask(QRunnable):
    """Background multi-file/folder compressor with WinRAR-style compression levels & AES-256 encryption."""
    def __init__(
        self,
        target_paths: list,
        dest_archive_path: Path,
        archive_format: str,
        signals,
        compression_level: int = 5,
        password: str = "",
        encrypt_names: bool = False
    ):
        super().__init__()
        self.target_paths = [Path(p) for p in target_paths if os.path.exists(p)]
        self.dest_archive_path = dest_archive_path
        self.archive_format = archive_format
        self.signals = signals
        self.compression_level = max(0, min(9, int(compression_level)))
        self.password = str(password or "")
        self.encrypt_names = bool(encrypt_names)

    def run(self):
        import zipfile
        import tarfile

        if not self.target_paths:
            self.signals.archiveFinished.emit(False, "No valid files selected to compress.", [])
            return

        try:
            file_items = []
            empty_dirs = []
            for root_item in self.target_paths:
                base_parent = root_item.parent
                if root_item.is_file() or root_item.is_symlink():
                    file_items.append((root_item, root_item.name))
                elif root_item.is_dir():
                    has_children = False
                    for r, dirs, files in os.walk(str(root_item)):
                        rel_dir = os.path.relpath(r, str(base_parent))
                        if not dirs and not files:
                            empty_dirs.append((Path(r), rel_dir))
                        for f in files:
                            has_children = True
                            fp = Path(r) / f
                            rel_arc = os.path.relpath(str(fp), str(base_parent))
                            file_items.append((fp, rel_arc))
                    if not has_children and not empty_dirs:
                        empty_dirs.append((root_item, root_item.name))

            total_items = max(1, len(file_items) + len(empty_dirs))
            processed = 0

            self.signals.archiveProgress.emit(0.02, f"Creating {self.dest_archive_path.name}...")

            if self.archive_format == "7z":
                if not shutil.which("7z"):
                    raise RuntimeError("Install '7zip' (7z) to create .7z archives")
                cmd = ["7z", "a", f"-mx={self.compression_level}"]
                if self.password:
                    cmd.append(f"-p{self.password}")
                    if self.encrypt_names:
                        cmd.append("-mhe=on")
                cmd.append(str(self.dest_archive_path))
                cmd.extend([str(p) for p in self.target_paths])
                self.signals.archiveProgress.emit(0.4, f"Compressing {self.dest_archive_path.name} (7z)...")
                res = subprocess.run(cmd, capture_output=True, text=True)
                if res.returncode != 0:
                    raise RuntimeError(res.stderr.strip() or res.stdout.strip() or "7z failed")
            elif self.archive_format == "zip":
                if not self.password and rust_bridge.HAS_RUST_CORE:
                    self.signals.archiveProgress.emit(0.25, f"Compressing {self.dest_archive_path.name}...")
                    rust_bridge.create_archive(
                        [str(p) for p in self.target_paths],
                        str(self.dest_archive_path),
                        "zip",
                        self.compression_level,
                    )
                    self.signals.archiveProgress.emit(1.0, f"Created {self.dest_archive_path.name}")
                elif self.password:
                    if shutil.which("7z"):
                        cmd = [
                            "7z", "a", "-tzip", "-mem=AES256",
                            f"-mx={self.compression_level}",
                            f"-p{self.password}",
                            str(self.dest_archive_path)
                        ] + [str(p) for p in self.target_paths]
                        self.signals.archiveProgress.emit(0.4, f"Encrypting {self.dest_archive_path.name} (AES-256)...")
                        res = subprocess.run(cmd, capture_output=True, text=True)
                        if res.returncode != 0:
                            raise RuntimeError(res.stderr.strip() or res.stdout.strip() or "7z zip encryption failed")
                    elif shutil.which("zip"):
                        base_cwd = str(self.target_paths[0].parent)
                        rel_names = [os.path.relpath(str(p), base_cwd) for p in self.target_paths]
                        cmd = ["zip", "-r", f"-{self.compression_level}", "-P", self.password, str(self.dest_archive_path)] + rel_names
                        self.signals.archiveProgress.emit(0.4, f"Encrypting {self.dest_archive_path.name} (zip)...")
                        res = subprocess.run(cmd, cwd=base_cwd, capture_output=True, text=True)
                        if res.returncode != 0:
                            raise RuntimeError(res.stderr.strip() or "zip encryption failed")
                    else:
                        raise RuntimeError("Install '7zip' (7z) or 'zip' to create encrypted .zip archives")
                else:
                    comp_mode = zipfile.ZIP_STORED if self.compression_level == 0 else zipfile.ZIP_DEFLATED
                    with zipfile.ZipFile(str(self.dest_archive_path), "w", compression=comp_mode, compresslevel=self.compression_level) as zf:
                        for d_path, rel_arc in empty_dirs:
                            zf.writestr(rel_arc.rstrip("/") + "/", "")
                            processed += 1
                            self.signals.archiveProgress.emit(processed / total_items, f"Packing {rel_arc}")
                        for f_path, rel_arc in file_items:
                            if f_path.exists():
                                zf.write(str(f_path), arcname=rel_arc)
                            processed += 1
                            self.signals.archiveProgress.emit(processed / total_items, f"Compressing {f_path.name}")
            else:
                if rust_bridge.HAS_RUST_CORE and self.archive_format in ("tar.gz", "tar.xz"):
                    self.signals.archiveProgress.emit(0.25, f"Compressing {self.dest_archive_path.name}...")
                    rust_bridge.create_archive(
                        [str(p) for p in self.target_paths],
                        str(self.dest_archive_path),
                        self.archive_format,
                        self.compression_level,
                    )
                    self.signals.archiveProgress.emit(1.0, f"Created {self.dest_archive_path.name}")
                else:
                    mode_str = "w:xz" if self.archive_format == "tar.xz" else "w:gz"
                    with tarfile.open(str(self.dest_archive_path), mode_str) as tf:
                        for d_path, rel_arc in empty_dirs:
                            if d_path.exists():
                                tf.add(str(d_path), arcname=rel_arc, recursive=False)
                            processed += 1
                            self.signals.archiveProgress.emit(processed / total_items, f"Packing {rel_arc}")
                        for f_path, rel_arc in file_items:
                            if f_path.exists():
                                tf.add(str(f_path), arcname=rel_arc, recursive=False)
                            processed += 1
                            self.signals.archiveProgress.emit(processed / total_items, f"Compressing {f_path.name}")

            enc_tag = " 🔒" if self.password else ""
            self.signals.archiveFinished.emit(True, f"✔ Created archive{enc_tag}: {self.dest_archive_path.name}", [str(self.dest_archive_path)])
        except Exception as e:
            try:
                if self.dest_archive_path.exists():
                    self.dest_archive_path.unlink()
            except OSError:
                pass
            self.signals.archiveFinished.emit(False, f"⚠️ Compression failed: {e}", [])


class ExtractTask(QRunnable):
    """Background archive extractor supporting ZIP, TAR/GZ/BZ2/XZ, 7Z, and RAR with encrypted archive detection."""
    def __init__(self, archive_path: Path, dest_dir: Path, signals, mode: str = "here", password: str = ""):
        super().__init__()
        self.archive_path = archive_path
        self.dest_dir = dest_dir
        self.signals = signals
        self.mode = mode
        self.password = str(password or "")

    def _is_password_error(self, text: str) -> bool:
        low = str(text or "").lower()
        return any(k in low for k in (
            "wrong password", "bad password", "encrypted", "enter password",
            "password is required", "incorrect password", "data error in encrypted"
        ))

    def run(self):
        import zipfile
        import tarfile

        if not self.archive_path.exists():
            self.signals.archiveFinished.emit(False, "⚠️ Archive file not found.", [])
            return

        try:
            pre_existing = set()
            if self.dest_dir.exists():
                try:
                    pre_existing = {p.name for p in self.dest_dir.iterdir()}
                except OSError:
                    pass
            self.dest_dir.mkdir(parents=True, exist_ok=True)
            name_lower = self.archive_path.name.lower()
            self.signals.archiveProgress.emit(0.05, f"Extracting {self.archive_path.name}...")

            if rust_bridge.HAS_RUST_CORE and not self.password and (
                name_lower.endswith(".zip")
                or any(name_lower.endswith(x) for x in (".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz"))
            ):
                try:
                    self.signals.archiveProgress.emit(0.25, f"Extracting {self.archive_path.name}...")
                    rust_bridge.extract_archive(str(self.archive_path), str(self.dest_dir))
                    created_paths = []
                    try:
                        for p in self.dest_dir.iterdir():
                            if p.name not in pre_existing:
                                created_paths.append(os.path.abspath(str(p)))
                    except OSError:
                        pass
                    if not created_paths and os.path.abspath(str(self.dest_dir)) != os.path.abspath(str(self.archive_path.parent)):
                        created_paths = [os.path.abspath(str(self.dest_dir))]
                    self.signals.archiveFinished.emit(True, f"✔ Extracted to {self.dest_dir.name}", created_paths)
                    return
                except Exception as r_err:
                    if "ENCRYPTED_ZIP" in str(r_err):
                        self.signals.archiveFinished.emit(False, "", [])
                        self.signals.archivePasswordRequired.emit(
                            str(self.archive_path), self.mode, str(self.dest_dir),
                            "This ZIP archive is password-protected."
                        )
                        return
                    if "Blocked unsafe" in str(r_err):
                        raise
            if zipfile.is_zipfile(str(self.archive_path)):
                try:
                    zf_ctx = zipfile.ZipFile(str(self.archive_path), "r", metadata_encoding="cp1256")
                except TypeError:
                    zf_ctx = zipfile.ZipFile(str(self.archive_path), "r")
                with zf_ctx as zf:
                    members = zf.infolist()
                    is_encrypted = any((m.flag_bits & 0x1) for m in members)
                    if is_encrypted and not self.password:
                        self.signals.archiveFinished.emit(False, "", [])
                        self.signals.archivePasswordRequired.emit(
                            str(self.archive_path), self.mode, str(self.dest_dir),
                            "This ZIP archive is password-protected."
                        )
                        return
                    if is_encrypted and shutil.which("7z"):
                        self.signals.archiveProgress.emit(0.4, f"Decrypting & extracting {self.archive_path.name}...")
                        res = subprocess.run(
                            ["7z", "x", "-y", f"-p{self.password}", f"-o{self.dest_dir}", str(self.archive_path)],
                            capture_output=True, text=True
                        )
                        if res.returncode != 0:
                            err_out = (res.stderr or "") + "\n" + (res.stdout or "")
                            if self._is_password_error(err_out):
                                self.signals.archiveFinished.emit(False, "", [])
                                self.signals.archivePasswordRequired.emit(
                                    str(self.archive_path), self.mode, str(self.dest_dir),
                                    "Incorrect password. Please try again."
                                )
                                return
                            raise RuntimeError(res.stderr.strip() or "7z extraction failed")
                    else:
                        total = max(1, len(members))
                        pwd_bytes = self.password.encode("utf-8") if self.password else None
                        for idx, m in enumerate(members, 1):
                            if not _is_safe_extract_path(self.dest_dir, m.filename):
                                raise RuntimeError(f"Blocked unsafe path in archive: {m.filename}")
                            try:
                                extracted_p = zf.extract(m, str(self.dest_dir), pwd=pwd_bytes)
                            except RuntimeError as re_err:
                                if self._is_password_error(str(re_err)):
                                    self.signals.archiveFinished.emit(False, "", [])
                                    self.signals.archivePasswordRequired.emit(
                                        str(self.archive_path), self.mode, str(self.dest_dir),
                                        "Incorrect password or AES-256 ZIP (install '7zip' for AES-256)."
                                    )
                                    return
                                raise
                            unix_attr = m.external_attr >> 16
                            if unix_attr and os.path.exists(extracted_p) and not os.path.islink(extracted_p):
                                try:
                                    os.chmod(extracted_p, unix_attr & 0o777)
                                except OSError:
                                    pass
                            if idx % 5 == 0 or idx == total:
                                self.signals.archiveProgress.emit(idx / total, f"Extracting {m.filename}")
            elif tarfile.is_tarfile(str(self.archive_path)) or any(name_lower.endswith(x) for x in (".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz")):
                with tarfile.open(str(self.archive_path), "r:*") as tf:
                    members = tf.getmembers()
                    total = max(1, len(members))
                    for idx, m in enumerate(members, 1):
                        if not _is_safe_extract_path(self.dest_dir, m.name) or m.issym() or m.islnk():
                            raise RuntimeError(f"Blocked unsafe tar member: {m.name}")
                        try:
                            tf.extract(m, str(self.dest_dir), filter="data")
                        except TypeError:
                            tf.extract(m, str(self.dest_dir))
                        if idx % 5 == 0 or idx == total:
                            self.signals.archiveProgress.emit(idx / total, f"Extracting {m.name}")
            elif name_lower.endswith(".7z") or name_lower.endswith(".rar"):
                if shutil.which("7z"):
                    self.signals.archiveProgress.emit(0.4, f"Extracting {self.archive_path.name} via 7z...")
                    pwd_arg = f"-p{self.password}"
                    res = subprocess.run(
                        ["7z", "x", "-y", pwd_arg, f"-o{self.dest_dir}", str(self.archive_path)],
                        capture_output=True, text=True
                    )
                    if res.returncode != 0:
                        err_out = (res.stderr or "") + "\n" + (res.stdout or "")
                        if self._is_password_error(err_out):
                            self.signals.archiveFinished.emit(False, "", [])
                            msg = "Incorrect password. Please try again." if self.password else "This archive is password-protected."
                            self.signals.archivePasswordRequired.emit(str(self.archive_path), self.mode, str(self.dest_dir), msg)
                            return
                        raise RuntimeError(res.stderr.strip() or "7z extraction failed")
                elif shutil.which("unrar") and name_lower.endswith(".rar"):
                    self.signals.archiveProgress.emit(0.4, f"Extracting {self.archive_path.name} via unrar...")
                    pwd_arg = f"-p{self.password}" if self.password else "-p-"
                    res = subprocess.run(
                        ["unrar", "x", "-y", pwd_arg, str(self.archive_path), str(self.dest_dir) + "/"],
                        capture_output=True, text=True
                    )
                    if res.returncode != 0:
                        err_out = (res.stderr or "") + "\n" + (res.stdout or "")
                        if self._is_password_error(err_out):
                            self.signals.archiveFinished.emit(False, "", [])
                            msg = "Incorrect password. Please try again." if self.password else "This RAR archive is password-protected."
                            self.signals.archivePasswordRequired.emit(str(self.archive_path), self.mode, str(self.dest_dir), msg)
                            return
                        raise RuntimeError(res.stderr.strip() or "unrar extraction failed")
                elif shutil.which("bsdtar"):
                    res = subprocess.run(["bsdtar", "-xf", str(self.archive_path), "-C", str(self.dest_dir)], capture_output=True, text=True)
                    if res.returncode != 0:
                        raise RuntimeError(res.stderr.strip() or "bsdtar extraction failed")
                else:
                    raise RuntimeError("Install '7zip' (7z) or 'unrar' to extract .7z/.rar archives")
            else:
                shutil.unpack_archive(str(self.archive_path), str(self.dest_dir))

            created_paths = []
            try:
                for p in self.dest_dir.iterdir():
                    if p.name not in pre_existing:
                        created_paths.append(os.path.abspath(str(p)))
            except OSError:
                pass
            if not created_paths and os.path.abspath(str(self.dest_dir)) != os.path.abspath(str(self.archive_path.parent)):
                created_paths = [os.path.abspath(str(self.dest_dir))]

            self.signals.archiveFinished.emit(True, f"✔ Extracted to {self.dest_dir.name}", created_paths)
        except Exception as e:
            self.signals.archiveFinished.emit(False, f"⚠️ Extraction failed: {e}", [])


class MpvSessionMonitorTask(QRunnable):
    """
    Connects to mpv's JSON IPC socket while playing a video from a Media Library
    and streams live playback progress, episode changes, and drag-and-dropped subtitles back to Find.
    Also automatically turns off HDR via toggle-hdr.sh --off when an HDR mpv session exits.
    """
    def __init__(self, file_path_str: str, ipc_sock_path: str, proc, hdr_mode: bool, initial_start_pos: float, get_progress_func, signals, jf_meta: dict = None, stream_to_local: dict = None):
        super().__init__()
        self.file_path_str = file_path_str
        self.ipc_sock_path = ipc_sock_path
        self.proc = proc
        self.hdr_mode = hdr_mode
        self.initial_start_pos = float(initial_start_pos or 0.0)
        self.get_progress_func = get_progress_func
        self.signals = signals
        self.jf_meta = dict(jf_meta) if isinstance(jf_meta, dict) else {}
        self.stream_to_local = dict(stream_to_local) if isinstance(stream_to_local, dict) else {}

    def _send_ipc_command(self, sock, cmd_list: list, req_id: int = 99):
        try:
            payload = json.dumps({"command": cmd_list, "request_id": req_id}) + "\n"
            sock.sendall(payload.encode("utf-8"))
            sock.settimeout(0.15)
            try:
                sock.recv(4096)
            except Exception:
                pass
            sock.settimeout(0.8)
        except Exception:
            pass

    def _query_ipc_property(self, sock, prop_name: str, req_id: int):
        cmd = json.dumps({"command": ["get_property", prop_name], "request_id": req_id}) + "\n"
        try:
            sock.sendall(cmd.encode("utf-8"))
        except Exception:
            return None
        buf = b""
        deadline = time.time() + 0.55
        while time.time() < deadline:
            try:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                buf += chunk
                for line in buf.decode("utf-8", errors="ignore").splitlines():
                    try:
                        msg = json.loads(line)
                        if msg.get("request_id") == req_id:
                            if msg.get("error") == "success":
                                return msg.get("data")
                            return None
                    except Exception:
                        pass
            except Exception:
                break
        return None

    def _read_mpv_watch_later_pos(self, target_path: str) -> float:
        try:
            md5_hex = hashlib.md5(target_path.encode("utf-8")).hexdigest().upper()
            candidates = [
                Path.home() / ".local" / "state" / "mpv" / "watch_later" / md5_hex,
                Path.home() / ".config" / "mpv" / "watch_later" / md5_hex,
            ]
            for wl_file in candidates:
                if wl_file.exists():
                    with open(wl_file, "r", encoding="utf-8", errors="ignore") as f:
                        for ln in f:
                            if ln.startswith("start="):
                                return float(ln.split("=", 1)[1].strip())
        except Exception:
            pass
        return -1.0

    def _resolve_active_path(self, raw_path_prop: str, fallback_dir: str) -> str:
        if not raw_path_prop:
            return ""
        p = str(raw_path_prop).strip()
        if p.startswith("file://"):
            p = QUrl(p).toLocalFile() or p[7:]
        if not os.path.isabs(p):
            p = os.path.abspath(os.path.join(fallback_dir, p))
        else:
            p = os.path.abspath(p)
        return p

    def _get_loaded_external_subs(self, sock, fallback_dir: str) -> set:
        loaded = set()
        tracks = self._query_ipc_property(sock, "track-list", 6)
        if not isinstance(tracks, list):
            return loaded
        for tr in tracks:
            if isinstance(tr, dict) and tr.get("type") == "sub" and tr.get("external") is True:
                ext_fn = tr.get("external-filename", "")
                if ext_fn:
                    resolved = self._resolve_active_path(ext_fn, fallback_dir)
                    if resolved:
                        loaded.add(resolved)
        return loaded

    def _detect_active_external_sub(self, sock, fallback_dir: str) -> str:
        tracks = self._query_ipc_property(sock, "track-list", 5)
        if not isinstance(tracks, list):
            return ""
        for tr in tracks:
            if isinstance(tr, dict) and tr.get("type") == "sub" and tr.get("selected") is True and tr.get("external") is True:
                ext_fn = tr.get("external-filename", "")
                if ext_fn:
                    resolved = self._resolve_active_path(ext_fn, fallback_dir)
                    if resolved and os.path.exists(resolved):
                        return resolved
        return ""

    def run(self):
        active_file = os.path.abspath(self.file_path_str)
        base_dir = os.path.dirname(active_file)
        last_pos = 0.0
        duration = 0.0
        eof_reached = False
        initial_seek_done = False
        chapters_injected = False
        jf_started = False
        last_jf_sync_ts = 0.0
        last_recorded_sub = ""
        file_switch_ts = 0.0
        prev_file_final_pos = -1.0

        # Wait up to 3s for mpv to create the UNIX socket
        for _ in range(15):
            if os.path.exists(self.ipc_sock_path) or self.proc.poll() is not None:
                break
            time.sleep(0.2)

        while self.proc.poll() is None:
            if os.path.exists(self.ipc_sock_path):
                try:
                    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                        s.settimeout(0.8)
                        s.connect(self.ipc_sock_path)
                        cur_mpv_path = str(self._query_ipc_property(s, "path", 4) or "").strip()
                        is_http_stream = cur_mpv_path.startswith(("http://", "https://"))
                        if is_http_stream:
                            resolved_mpv_path = self.stream_to_local.get(cur_mpv_path, active_file)
                        else:
                            resolved_mpv_path = self._resolve_active_path(cur_mpv_path, base_dir)

                        # Detect when the user switches to the next/previous episode inside MPV!
                        if resolved_mpv_path and os.path.exists(resolved_mpv_path) and resolved_mpv_path != active_file:
                            if duration > 0 and last_pos > 0:
                                prev_done = eof_reached or (last_pos / duration >= 0.88)
                                self.signals.mpvProgressUpdated.emit(active_file, last_pos, duration, prev_done)
                            prev_file_final_pos = last_pos
                            active_file = resolved_mpv_path
                            base_dir = os.path.dirname(active_file)
                            last_pos = 0.0
                            duration = 0.0
                            eof_reached = False
                            last_recorded_sub = ""
                            file_switch_ts = time.time()

                            # Remove any external subtitles carried over from the previous episode before loading new ones
                            tracks_prev = self._query_ipc_property(s, "track-list", 7)
                            if isinstance(tracks_prev, list):
                                for tr in tracks_prev:
                                    if isinstance(tr, dict) and tr.get("type") == "sub" and tr.get("external") is True and tr.get("id") is not None:
                                        self._send_ipc_command(s, ["sub-remove", int(tr["id"])], 8)

                            # Load saved subtitle and any matching external subtitles for the newly switched episode (deduplicated)
                            saved_next = self.get_progress_func(active_file) if callable(self.get_progress_func) else {}
                            loaded_subs = self._get_loaded_external_subs(s, base_dir)
                            next_sub = saved_next.get("ext_sub", "")
                            if next_sub and os.path.exists(next_sub):
                                abs_next_sub = os.path.abspath(next_sub)
                                if abs_next_sub not in loaded_subs:
                                    self._send_ipc_command(s, ["sub-add", abs_next_sub, "select"], 10)
                                    loaded_subs.add(abs_next_sub)
                                last_recorded_sub = abs_next_sub
                            for auto_sub in find_matching_external_subs_for_video(active_file):
                                if auto_sub not in loaded_subs:
                                    self._send_ipc_command(s, ["sub-add", auto_sub, "select" if not loaded_subs else "auto"], 10)
                                    loaded_subs.add(auto_sub)

                            if not saved_next.get("watched", False) and float(saved_next.get("position", 0.0) or 0.0) > 5.0:
                                self._send_ipc_command(s, ["set_property", "time-pos", float(saved_next["position"])], 11)
                            else:
                                self._send_ipc_command(s, ["set_property", "time-pos", 0.0], 11)
                            time.sleep(0.45)
                            continue

                        dur_val = self._query_ipc_property(s, "duration", 2)
                        pos_val = self._query_ipc_property(s, "time-pos", 1)
                        eof_val = self._query_ipc_property(s, "eof-reached", 3)

                        if isinstance(dur_val, (int, float)) and dur_val > 0:
                            duration = float(dur_val)
                            if not chapters_injected:
                                chapters_injected = True
                                jf_chapters = self.jf_meta.get("chapters") or []
                                if jf_chapters:
                                    existing_ch = self._query_ipc_property(s, "chapter-list", 14)
                                    if not existing_ch:
                                        self._send_ipc_command(s, ["set_property", "chapter-list", jf_chapters], 15)
                            # Perform initial resume seek ONLY for the first launched file via IPC (never global --start!)
                            if not initial_seek_done:
                                initial_seek_done = True
                                if self.initial_start_pos > 5.0 and self.initial_start_pos < duration * 0.95:
                                    self._send_ipc_command(s, ["set_property", "time-pos", self.initial_start_pos], 12)
                                    pos_val = self.initial_start_pos

                        if isinstance(pos_val, (int, float)) and pos_val >= 0:
                            f_pos = float(pos_val)
                            # Guard against stale time-pos right after switching files in MPV
                            if file_switch_ts > 0 and (time.time() - file_switch_ts) < 4.5:
                                if prev_file_final_pos > 15.0 and abs(f_pos - prev_file_final_pos) < 12.0:
                                    continue
                            last_pos = f_pos

                        if eof_val is True:
                            eof_reached = True

                        # Track external subtitle drag-and-dropped into MPV
                        ext_sub = self._detect_active_external_sub(s, base_dir)
                        if ext_sub and ext_sub != last_recorded_sub:
                            last_recorded_sub = ext_sub
                            self.signals.mpvExternalSubDetected.emit(active_file, ext_sub)

                        if duration > 0 and last_pos > 0:
                            is_done = eof_reached or (last_pos / duration >= 0.90)
                            self.signals.mpvProgressUpdated.emit(active_file, last_pos, duration, is_done)
                            if self.jf_meta.get("item_id"):
                                now_t = time.time()
                                if not jf_started:
                                    jf_started = True
                                    last_jf_sync_ts = now_t
                                    QThreadPool.globalInstance().start(
                                        lambda p=last_pos, d=duration: post_jellyfin_playback_event(self.jf_meta, "start", p, d, False)
                                    )
                                elif (now_t - last_jf_sync_ts) >= 2.5:
                                    last_jf_sync_ts = now_t
                                    QThreadPool.globalInstance().start(
                                        lambda p=last_pos, d=duration: post_jellyfin_playback_event(self.jf_meta, "progress", p, d, False)
                                    )
                except Exception:
                    pass
            time.sleep(0.8)

        # Clean up socket file
        try:
            if os.path.exists(self.ipc_sock_path):
                os.unlink(self.ipc_sock_path)
        except OSError:
            pass

        # Final check on exit for whichever episode was playing last (only if not stale from previous episode)
        wl_pos = self._read_mpv_watch_later_pos(active_file)
        if wl_pos >= 0 and (file_switch_ts == 0.0 or abs(wl_pos - prev_file_final_pos) > 12.0):
            last_pos = wl_pos
        if duration > 0 and last_pos > 0:
            is_done = eof_reached or (last_pos / duration >= 0.90)
            self.signals.mpvProgressUpdated.emit(active_file, last_pos, duration, is_done)
            if self.jf_meta.get("item_id"):
                QThreadPool.globalInstance().start(
                    lambda p=last_pos, d=duration: post_jellyfin_playback_event(self.jf_meta, "stop", p, d, True)
                )

        if self.hdr_mode:
            self.signals.mpvHdrSessionEnded.emit(int(self.proc.pid))


class DirectoryLoaderTask(QRunnable):
    def __init__(
        self,
        target_path_str: str,
        show_hidden: bool,
        is_media_lib: bool,
        is_movie_mode: bool,
        show_subtitles: bool,
        picker_ctx,
        format_size_func,
        determine_icon_func,
        get_progress_func,
        get_cached_hdr_func,
        thumb_mgr,
        folder_size_cache,
        signals,
        mediahub_only_videos: bool = False,
        lib_mode: str = ""
    ):
        super().__init__()
        self.target_path_str = target_path_str
        self.show_hidden = show_hidden
        self.is_media_lib = is_media_lib
        self.is_movie_mode = is_movie_mode
        self.show_subtitles = show_subtitles
        self.picker_ctx = picker_ctx
        self.format_size_func = format_size_func
        self.determine_icon_func = determine_icon_func
        self.get_progress_func = get_progress_func
        self.get_cached_hdr_func = get_cached_hdr_func
        self.thumb_mgr = thumb_mgr
        self.folder_size_cache = folder_size_cache
        self.signals = signals
        self.mediahub_only_videos = bool(mediahub_only_videos)
        self.lib_mode = str(lib_mode or "")

    def run(self):
        entries = []
        now_ts = time.time()
        seven_days_sec = 7 * 86400

        if rust_bridge.HAS_RUST_CORE:
            try:
                cfg_mgr = getattr(self.get_progress_func, "__self__", None)
                defaults = (cfg_mgr.get("default_type_icons", {}) or {}) if cfg_mgr is not None else {}
                custom_ext = (cfg_mgr.get("custom_extension_icons", {}) or {}) if cfg_mgr is not None else {}
                use_app_fb = bool(cfg_mgr.get("use_app_icon_fallback", True)) if cfg_mgr is not None else True
                raw_list = rust_bridge.scan_directory(
                    target_path=self.target_path_str,
                    icons_dir=rust_bridge.BUNDLED_ICONS_DIR,
                    thumbs_dir=str(self.thumb_mgr.cache_dir),
                    show_hidden=self.show_hidden,
                    is_media_lib=self.is_media_lib,
                    is_movie_mode=self.is_movie_mode,
                    show_subtitles=self.show_subtitles,
                    mediahub_only_videos=self.mediahub_only_videos,
                    lib_mode=self.lib_mode,
                    picker_active=bool(self.picker_ctx.isActive),
                    picker_mode=str(self.picker_ctx.mode),
                    picker_patterns=list(getattr(self.picker_ctx, "_filter_patterns", []) or []),
                    folder_size_cache={str(k): int(v) for k, v in dict(self.folder_size_cache).items() if isinstance(v, (int, float)) and v >= 0},
                    custom_ext_icons={str(k): str(v) for k, v in custom_ext.items()},
                    default_folder_icon=str(defaults.get("folder", "📁")),
                    default_file_icon=str(defaults.get("file", "📄")),
                    default_image_icon=str(defaults.get("image", "🖼️")),
                    default_video_icon=str(defaults.get("video", "🎬")),
                )
                for e in raw_list:
                    is_dir = bool(e["is_dir"])
                    ext_lower = e.pop("_ext_low", "")
                    needs_fb = e.pop("_needs_app_fb", False)
                    if needs_fb and use_app_fb:
                        icon_val, type_val = self.determine_icon_func(Path(e["path"]), False)
                        e["icon"] = icon_val
                        e["type"] = type_val
                    e["folder_previews"] = self.thumb_mgr.get_cached_folder_preview(e["path"]) if is_dir else []
                    progress_val = 0.0
                    is_watched = False
                    is_new = False
                    is_hdr = False
                    raw_mod = e["raw_mod"]
                    raw_created = e["raw_created"]
                    if self.is_media_lib and not is_dir and ext_lower in VIDEO_EXTS:
                        p_info = self.get_progress_func(e["path"])
                        progress_val = float(p_info.get("progress", 0.0))
                        is_watched = bool(p_info.get("watched", False))
                        if not is_watched and (now_ts - max(raw_mod, raw_created)) <= seven_days_sec:
                            is_new = True
                        cached_hdr = self.get_cached_hdr_func(e["path"], raw_mod)
                        if cached_hdr is not None:
                            is_hdr = bool(cached_hdr)
                    elif self.lib_mode == "manga" and not is_dir and ext_lower in MANGA_EXTS:
                        p_info = self.get_progress_func(e["path"])
                        progress_val = float(p_info.get("progress", 0.0))
                        is_watched = bool(p_info.get("watched", False))
                        if not is_watched and (now_ts - max(raw_mod, raw_created)) <= seven_days_sec:
                            is_new = True
                    e["episode_num"] = ""
                    e["progress"] = progress_val
                    e["is_watched"] = is_watched
                    e["is_new"] = is_new
                    e["is_hdr"] = is_hdr
                    e["episode_title"] = ""
                    e["overview"] = ""
                    e["rating"] = ""
                    e["poster"] = ""
                    entries.append(e)
                self.signals.directoryLoaded.emit(self.target_path_str, entries)
                return
            except OSError as os_err:
                self.signals.directoryLoadError.emit(self.target_path_str, str(os_err))
                self.signals.directoryLoaded.emit(self.target_path_str, [])
                return
            except Exception:
                entries.clear()

        try:
            target_path = Path(self.target_path_str)
            if target_path.exists() and target_path.is_dir():
                with os.scandir(str(target_path)) as it:
                    for entry in it:
                        if not self.show_hidden and entry.name.startswith("."):
                            continue

                        try:
                            is_dir = entry.is_dir(follow_symlinks=True)
                        except OSError:
                            is_dir = False

                        ext_lower = Path(entry.name).suffix.lower() if not is_dir else ""

                        # In standalone MediaHub (--mh), show directories & videos (or CBZ/PDF inside manga libraries)
                        if self.mediahub_only_videos and not is_dir:
                            if self.lib_mode == "manga":
                                if ext_lower not in MANGA_EXTS:
                                    continue
                            elif ext_lower not in VIDEO_EXTS:
                                continue

                        # Hide subtitle files automatically inside Media Library unless toggled with 'C'
                        if self.is_media_lib and not is_dir and not self.show_subtitles and ext_lower in SUBTITLE_EXTS:
                            continue

                        if self.picker_ctx.isActive:
                            if self.picker_ctx.mode == "folder" and not is_dir:
                                continue
                            if not self.picker_ctx.matches_filter(entry.name, is_dir):
                                continue

                        raw_size = 0
                        raw_mod = 0
                        raw_created = 0
                        size_str = ""
                        mod_str = ""
                        created_str = ""

                        try:
                            st = entry.stat(follow_symlinks=True)
                            raw_mod = st.st_mtime
                            mod_str = datetime.fromtimestamp(raw_mod).strftime("%Y-%m-%d %H:%M")
                            raw_created = getattr(st, "st_birthtime", st.st_ctime)
                            created_str = datetime.fromtimestamp(raw_created).strftime("%Y-%m-%d %H:%M")

                            if not is_dir:
                                raw_size = max(0, int(st.st_size))
                                size_str = self.format_size_func(raw_size)
                            else:
                                cached_sz = self.folder_size_cache.get(entry.path)
                                if cached_sz is not None:
                                    raw_size = cached_sz
                                    size_str = self.format_size_func(cached_sz)
                        except OSError:
                            size_str = "-"
                            mod_str = "-"
                            created_str = "-"

                        icon, file_type = self.determine_icon_func(Path(entry.path), is_dir)
                        existing_thumb = self.thumb_mgr.get_existing_thumbnail(entry.path) if not is_dir else ""
                        folder_previews = self.thumb_mgr.get_cached_folder_preview(entry.path) if is_dir else []

                        progress_val = 0.0
                        is_watched = False
                        is_new = False
                        is_movie_item = False
                        is_manga_item = False
                        is_hdr = False

                        if self.is_media_lib and not is_dir and ext_lower in VIDEO_EXTS:
                            p_info = self.get_progress_func(entry.path)
                            progress_val = float(p_info.get("progress", 0.0))
                            is_watched = bool(p_info.get("watched", False))
                            newest_ts = max(raw_mod, raw_created)
                            if not is_watched and (now_ts - newest_ts) <= seven_days_sec:
                                is_new = True
                            if self.is_movie_mode:
                                is_movie_item = True
                            cached_hdr = self.get_cached_hdr_func(entry.path, raw_mod)
                            if cached_hdr is not None:
                                is_hdr = bool(cached_hdr)
                        elif self.lib_mode == "manga" and not is_dir and ext_lower in MANGA_EXTS:
                            is_manga_item = True
                            p_info = self.get_progress_func(entry.path)
                            progress_val = float(p_info.get("progress", 0.0))
                            is_watched = bool(p_info.get("watched", False))
                            newest_ts = max(raw_mod, raw_created)
                            if not is_watched and (now_ts - newest_ts) <= seven_days_sec:
                                is_new = True
                        elif self.lib_mode == "manga" and is_dir:
                            is_manga_item = True

                        entries.append({
                            "name": entry.name,
                            "path": entry.path,
                            "is_dir": is_dir,
                            "size": size_str,
                            "modified": mod_str,
                            "created": created_str,
                            "icon": icon,
                            "type": file_type,
                            "raw_size": raw_size,
                            "raw_mod": raw_mod,
                            "raw_created": raw_created,
                            "thumb": existing_thumb,
                            "folder_previews": folder_previews,
                            "episode_num": "",
                            "progress": progress_val,
                            "is_watched": is_watched,
                            "is_new": is_new,
                            "is_movie_item": is_movie_item,
                            "is_manga_item": is_manga_item,
                            "is_hdr": is_hdr,
                            "episode_title": "",
                            "overview": "",
                            "rating": "",
                            "poster": ""
                        })
        except PermissionError:
            self.signals.directoryLoadError.emit(self.target_path_str, f"🔒 Permission denied: {self.target_path_str} (Use 'Open as Admin')")
        except Exception as e:
            self.signals.directoryLoadError.emit(self.target_path_str, f"⚠️ Failed to read folder: {e}")

        self.signals.directoryLoaded.emit(self.target_path_str, entries)


ISO_LANG_MAP = {
    "ara": "ar", "arabic": "ar", "ar": "ar", "العربية": "ar", "عربي": "ar",
    "mar": "mr", "marathi": "mr", "bar": "bar", "arg": "an", "arm": "hy", "hye": "hy",
    "gle": "ga", "bul": "bg", "hrv": "hr", "srp": "sr", "slk": "sk", "slv": "sl",
    "lit": "lt", "lav": "lv", "est": "et", "isl": "is", "sqi": "sq", "alb": "sq",
    "mkd": "mk", "mac": "mk", "bos": "bs", "cat": "ca", "glg": "gl", "eus": "eu",
    "baq": "eu", "aze": "az", "kaz": "kk", "uzb": "uz", "mon": "mn", "mya": "my",
    "bur": "my", "khm": "km", "lao": "lo", "sin": "si", "nep": "ne", "ben": "bn",
    "pan": "pa", "guj": "gu", "ori": "or", "tam": "ta", "tel": "te", "kan": "kn",
    "mal": "ml", "urd": "ur", "pus": "ps", "kur": "ku", "amh": "am", "swa": "sw",
    "yor": "yo", "ibo": "ig", "hau": "ha", "zul": "zu", "xho": "xh", "afr": "af",
    "tgl": "tl", "fil": "tl", "ceb": "ceb", "jav": "jv", "sun": "su", "epo": "eo",
    "lat": "la", "san": "sa", "bel": "be", "kat": "ka", "geo": "ka",
    "eng": "en", "english": "en", "en": "en",
    "jpn": "ja", "japanese": "ja", "ja": "ja", "jp": "ja",
    "spa": "es", "spanish": "es", "es": "es",
    "fre": "fr", "fra": "fr", "french": "fr", "fr": "fr",
    "ger": "de", "deu": "de", "german": "de", "de": "de",
    "ita": "it", "italian": "it", "it": "it",
    "rus": "ru", "russian": "ru", "ru": "ru",
    "por": "pt", "portuguese": "pt", "pt": "pt", "pt-br": "pt", "por-br": "pt",
    "chi": "zh", "zho": "zh", "chinese": "zh", "zh": "zh", "chs": "zh", "cht": "zh",
    "kor": "ko", "korean": "ko", "ko": "ko",
    "tur": "tr", "turkish": "tr", "tr": "tr",
    "hin": "hi", "hindi": "hi", "hi": "hi",
    "ind": "id", "indonesian": "id", "id": "id",
    "may": "ms", "msa": "ms", "malay": "ms", "ms": "ms",
    "vie": "vi", "vietnamese": "vi", "vi": "vi",
    "tha": "th", "thai": "th", "th": "th",
    "pol": "pl", "polish": "pl", "pl": "pl",
    "dut": "nl", "nld": "nl", "dutch": "nl", "nl": "nl",
    "swe": "sv", "swedish": "sv", "sv": "sv",
    "nor": "no", "norwegian": "no", "no": "no", "nob": "no",
    "dan": "da", "danish": "da", "da": "da",
    "fin": "fi", "finnish": "fi", "fi": "fi",
    "gre": "el", "ell": "el", "greek": "el", "el": "el",
    "heb": "he", "hebrew": "he", "he": "he",
    "per": "fa", "fas": "fa", "persian": "fa", "fa": "fa",
    "ukr": "uk", "ukrainian": "uk", "uk": "uk",
    "rum": "ro", "ron": "ro", "romanian": "ro", "ro": "ro",
    "hun": "hu", "hungarian": "hu", "hu": "hu",
    "cze": "cs", "ces": "cs", "czech": "cs", "cs": "cs",
}


def _normalize_short_lang(raw_lang: str, title_hint: str = "") -> str:
    s = str(raw_lang or "").strip().lower()
    if s and s not in ("und", "unk", "unknown", "none", "mul", "zxx"):
        if s in ISO_LANG_MAP:
            return ISO_LANG_MAP[s]
        if "-" in s:
            base = s.split("-", 1)[0]
            if base in ISO_LANG_MAP:
                return ISO_LANG_MAP[base]
        if len(s) == 2 and s.isalpha():
            return s
        if len(s) == 3 and s.isalpha():
            return ISO_LANG_MAP.get(s, s)
    if title_hint:
        th = title_hint.lower()
        for k, v in ISO_LANG_MAP.items():
            if len(k) >= 3 and re.search(rf'\b{re.escape(k)}\b', th):
                return v
    return "und"


def _sort_langs_arabic_first(lang_codes: list) -> list:
    seen = set()
    unique = []
    for c in lang_codes:
        if not c or c in seen:
            continue
        seen.add(c)
        unique.append(c)
    # Priority: Arabic ('ar' / 'ar (ext)') always first, then English ('en'), Japanese ('ja'), then alphabetical
    def _prio(code: str):
        base = code.split(" ")[0].lower()
        if base == "ar":
            return (0, code)
        if base == "en":
            return (1, code)
        if base == "ja":
            return (2, code)
        if base == "und":
            return (9, code)
        return (3, code)
    return sorted(unique, key=_prio)


class ImageInfoTask(QRunnable):
    """Lightweight image metadata extractor (format/codec, resolution, color mode, compression)."""
    def __init__(self, file_path_str: str, signals):
        super().__init__()
        self.file_path_str = file_path_str
        self.signals = signals

    def run(self):
        from PIL import Image
        info = {
            "resolution": "N/A",
            "codec": Path(self.file_path_str).suffix.upper().lstrip(".") or "IMAGE",
            "color_profile": "N/A",
            "compression": "N/A"
        }
        try:
            file_sz = max(1, os.path.getsize(self.file_path_str))
            with Image.open(self.file_path_str) as im:
                w, h = im.size
                fmt = str(im.format or info["codec"]).upper()
                mode = str(im.mode or "RGB")
                info["resolution"] = f"{w}x{h}"
                info["codec"] = fmt
                info["color_profile"] = mode

                bpp_map = {"1": 0.125, "L": 1, "P": 1, "RGB": 3, "RGBA": 4, "CMYK": 4, "YCbCr": 3, "I": 4, "F": 4}
                raw_bytes = max(1.0, float(w * h) * bpp_map.get(mode, 3.0))
                ratio = raw_bytes / float(file_sz)
                ratio_str = f"{ratio:.1f}:1" if ratio >= 1.05 else "Uncompressed"

                meta = im.info or {}
                comp_parts = []
                if fmt in ("JPEG", "JPG"):
                    comp_parts.append("Lossy (Progressive)" if meta.get("progressive") else "Lossy (Baseline)")
                elif fmt == "PNG":
                    comp_parts.append("Lossless (Interlaced)" if meta.get("interlace") else "Lossless (Deflate)")
                elif fmt == "WEBP":
                    comp_parts.append("Lossless" if meta.get("lossless") else "Lossy")
                elif fmt == "GIF":
                    comp_parts.append("Lossless (LZW)")
                elif fmt == "BMP":
                    comp_parts.append("Uncompressed")
                elif meta.get("compression"):
                    comp_parts.append(str(meta.get("compression")))

                comp_parts.append(ratio_str)
                info["compression"] = " • ".join(comp_parts)
        except Exception:
            pass
        self.signals.mediaInfoReady.emit(self.file_path_str, info)


class MediaInfoTask(QRunnable):
    def __init__(self, file_path_str: str, saved_ext_sub: str, signals):
        super().__init__()
        self.file_path_str = file_path_str
        self.saved_ext_sub = saved_ext_sub or ""
        self.signals = signals

    def _scan_external_subtitles(self) -> list:
        ext_langs = []
        p = Path(self.file_path_str)
        parent = p.parent
        stem = p.stem
        stem_low = stem.lower()

        candidates = []
        if self.saved_ext_sub and os.path.isfile(self.saved_ext_sub):
            candidates.append(Path(self.saved_ext_sub))

        try:
            if parent.is_dir():
                for entry in os.scandir(str(parent)):
                    if not entry.is_file():
                        continue
                    sf = Path(entry.name)
                    if sf.suffix.lower() not in SUBTITLE_EXTS:
                        continue
                    sub_stem_low = sf.stem.lower()
                    if sub_stem_low == stem_low or sub_stem_low.startswith(stem_low + ".") or sub_stem_low.startswith(stem_low + "_") or sub_stem_low.startswith(stem_low + "-") or sub_stem_low.startswith(stem_low + " "):
                        candidates.append(sf)
                # Also check 'Subs' or 'Subtitles' subfolder if present
                for sub_dir_name in ("Subs", "subs", "Subtitles", "subtitles"):
                    sd = parent / sub_dir_name
                    if sd.is_dir():
                        for entry in os.scandir(str(sd)):
                            if entry.is_file() and Path(entry.name).suffix.lower() in SUBTITLE_EXTS:
                                sf = Path(entry.name)
                                if sf.stem.lower().startswith(stem_low):
                                    candidates.append(sf)
        except OSError:
            pass

        seen_files = set()
        for sub_p in candidates:
            if sub_p.name in seen_files:
                continue
            seen_files.add(sub_p.name)
            sub_stem = sub_p.stem
            tail = sub_stem[len(stem):].strip("._- []()") if sub_stem.lower().startswith(stem_low) else sub_stem
            lang_code = _normalize_short_lang(tail, title_hint=sub_stem)
            if lang_code == "und":
                # Default external subtitle with exact video name (frequently Arabic in user's library)
                lang_code = "ext"
            ext_langs.append(f"{lang_code} (ext)" if lang_code != "ext" else "ext")
        return ext_langs

    def run(self):
        info = {
            "resolution": "N/A",
            "codec": "N/A",
            "bit_depth": "8-bit",
            "color_profile": "Standard",
            "bitrate": "N/A",
            "fps": "N/A",
            "audio_codec": "N/A",
            "audio_langs": [],
            "sub_langs": []
        }
        if shutil.which("ffprobe"):
            try:
                cmd = [
                    "ffprobe", "-v", "quiet", "-print_format", "json",
                    "-show_streams", "-show_format", self.file_path_str
                ]
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=2.0)
                if res.returncode == 0 and res.stdout:
                    data = json.loads(res.stdout)
                    streams = data.get("streams", [])
                    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
                    a_streams = [s for s in streams if s.get("codec_type") == "audio"]
                    s_streams = [s for s in streams if s.get("codec_type") == "subtitle"]
                    fmt = data.get("format", {})

                    if v_stream:
                        w, h = v_stream.get("width"), v_stream.get("height")
                        if w and h:
                            info["resolution"] = f"{w}x{h}"
                        info["codec"] = v_stream.get("codec_name", "N/A").upper()

                        pix_fmt = v_stream.get("pix_fmt", "")
                        bits = v_stream.get("bits_per_raw_sample")
                        if bits:
                            info["bit_depth"] = f"{bits}-bit"
                        elif "10le" in pix_fmt or "p10" in pix_fmt or "10be" in pix_fmt:
                            info["bit_depth"] = "10-bit"
                        elif "12le" in pix_fmt or "p12" in pix_fmt:
                            info["bit_depth"] = "12-bit"
                        elif pix_fmt:
                            info["bit_depth"] = "8-bit"

                        prim = v_stream.get("color_primaries") or v_stream.get("color_space")
                        tr = v_stream.get("color_transfer")
                        if prim or tr:
                            info["color_profile"] = " / ".join([p for p in [prim, tr] if p])

                        r_fps = v_stream.get("r_frame_rate", "")
                        if "/" in r_fps:
                            num, den = map(float, r_fps.split("/"))
                            if den > 0:
                                info["fps"] = f"{round(num / den, 2)} fps"

                    br_raw = fmt.get("bit_rate") or (v_stream.get("bit_rate") if v_stream else None)
                    if br_raw:
                        try:
                            br_kbps = int(br_raw) / 1000
                            info["bitrate"] = f"{round(br_kbps / 1000, 2)} Mbps" if br_kbps >= 1000 else f"{int(br_kbps)} kbps"
                        except Exception:
                            pass

                    if a_streams:
                        info["audio_codec"] = a_streams[0].get("codec_name", "N/A").upper()
                        raw_a_langs = []
                        for ast in a_streams:
                            tags = ast.get("tags") or {}
                            l_raw = tags.get("language") or tags.get("LANGUAGE") or ""
                            t_raw = tags.get("title") or tags.get("TITLE") or ""
                            raw_a_langs.append(_normalize_short_lang(l_raw, t_raw))
                        info["audio_langs"] = _sort_langs_arabic_first(raw_a_langs)

                    raw_s_langs = []
                    for sst in s_streams:
                        tags = sst.get("tags") or {}
                        l_raw = tags.get("language") or tags.get("LANGUAGE") or ""
                        t_raw = tags.get("title") or tags.get("TITLE") or ""
                        raw_s_langs.append(_normalize_short_lang(l_raw, t_raw))

                    ext_subs = self._scan_external_subtitles()
                    info["sub_langs"] = _sort_langs_arabic_first(raw_s_langs + ext_subs)
            except Exception:
                pass
        self.signals.mediaInfoReady.emit(self.file_path_str, info)


class FolderSizeTask(QRunnable):
    def __init__(self, dir_path: str, token: int, get_active_token_fn, signals):
        super().__init__()
        self.dir_path = dir_path
        self.token = token
        self.get_active_token_fn = get_active_token_fn
        self.signals = signals

    def run(self):
        if callable(self.get_active_token_fn) and self.get_active_token_fn() != self.token:
            return
        if rust_bridge.HAS_RUST_CORE:
            try:
                rust_bridge.set_folder_size_token(self.token)
                res = rust_bridge.calc_folder_size(self.dir_path, self.token, 2500, 60000)
                if res is not None and (not callable(self.get_active_token_fn) or self.get_active_token_fn() == self.token):
                    self.signals.folderSizeReady.emit(self.dir_path, int(max(0, res)))
                return
            except Exception:
                pass
        total = 0
        visited_files = 0
        deadline = time.time() + 2.5
        try:
            for root, _, files in os.walk(self.dir_path, followlinks=False):
                if callable(self.get_active_token_fn) and self.get_active_token_fn() != self.token:
                    return
                if time.time() > deadline or visited_files > 60000:
                    break
                for f in files:
                    visited_files += 1
                    try:
                        fp = os.path.join(root, f)
                        if not os.path.islink(fp):
                            sz = os.path.getsize(fp)
                            if sz > 0:
                                total += int(sz)
                    except OSError:
                        pass
        except Exception:
            pass
        if callable(self.get_active_token_fn) and self.get_active_token_fn() != self.token:
            return
        self.signals.folderSizeReady.emit(self.dir_path, int(max(0, total)))


class MultiSelectionSizeTask(QRunnable):
    """Calculates total combined size (including all subfolders) and file/folder counts for multiple selected items."""
    def __init__(self, paths_list: list, token: str, signals):
        super().__init__()
        self.paths_list = list(paths_list)
        self.token = token
        self.signals = signals

    def run(self):
        if rust_bridge.HAS_RUST_CORE:
            try:
                tot, fc, dc = rust_bridge.calc_multi_selection_size(self.paths_list)
                self.signals.multiSelectionSizeReady.emit(self.token, int(tot), int(fc), int(dc))
                return
            except Exception:
                pass
        total_bytes = 0
        file_count = 0
        dir_count = 0
        for p in self.paths_list:
            try:
                if os.path.islink(p):
                    file_count += 1
                elif os.path.isfile(p):
                    file_count += 1
                    sz = os.path.getsize(p)
                    if sz > 0:
                        total_bytes += int(sz)
                elif os.path.isdir(p):
                    dir_count += 1
                    for root, _, files in os.walk(p, followlinks=False):
                        for f in files:
                            try:
                                fp = os.path.join(root, f)
                                if not os.path.islink(fp):
                                    sz = os.path.getsize(fp)
                                    if sz > 0:
                                        total_bytes += int(sz)
                            except OSError:
                                pass
            except OSError:
                pass
        self.signals.multiSelectionSizeReady.emit(self.token, int(max(0, total_bytes)), file_count, dir_count)


class StorageAnalyzerTask(QRunnable):
    """Calculates immediate child folder & file sizes sorted descending for Storage Analyzer tabs."""
    SKIP_VIRTUAL = {"/proc", "/sys", "/dev", "/run"}

    def __init__(self, target_dir: str, show_hidden: bool, format_size_func, determine_icon_func, thumb_mgr, folder_cache: dict, signals):
        super().__init__()
        self.target_dir = os.path.abspath(target_dir)
        self.show_hidden = show_hidden
        self.format_size_func = format_size_func
        self.determine_icon_func = determine_icon_func
        self.thumb_mgr = thumb_mgr
        self.folder_cache = folder_cache
        self.signals = signals

    def _calc_dir_size(self, dir_path: str) -> int:
        if dir_path in self.folder_cache:
            return self.folder_cache[dir_path]
        total = 0
        try:
            root_dev = os.stat(dir_path, follow_symlinks=False).st_dev
        except OSError:
            return 0
        stack = [dir_path]
        while stack:
            curr = stack.pop()
            if curr in self.SKIP_VIRTUAL:
                continue
            try:
                with os.scandir(curr) as it:
                    for entry in it:
                        try:
                            if entry.is_symlink():
                                continue
                            if entry.is_file(follow_symlinks=False):
                                st = entry.stat(follow_symlinks=False)
                                total += max(0, int(st.st_size))
                            elif entry.is_dir(follow_symlinks=False):
                                st = entry.stat(follow_symlinks=False)
                                if st.st_dev == root_dev:
                                    stack.append(entry.path)
                        except OSError:
                            pass
            except OSError:
                pass
        self.folder_cache[dir_path] = total
        return total

    def run(self):
        if rust_bridge.HAS_RUST_CORE:
            try:
                clean_cache = {str(k): int(v) for k, v in dict(self.folder_cache).items() if isinstance(v, (int, float)) and v >= 0}
                raw_entries, total_bytes, new_cache = rust_bridge.analyze_storage(
                    self.target_dir,
                    self.show_hidden,
                    str(self.thumb_mgr.cache_dir),
                    {},
                    clean_cache,
                )
                for k, v in new_cache:
                    self.folder_cache[k] = int(v)
                for e in raw_entries:
                    needs_fb = e.pop("_needs_app_fb", False)
                    if needs_fb:
                        ic, ft = self.determine_icon_func(Path(e["path"]), bool(e["is_dir"]))
                        e["icon"] = ic
                        e["type"] = ft
                    e["folder_previews"] = self.thumb_mgr.get_cached_folder_preview(e["path"]) if e["is_dir"] else []
                    e["episode_num"] = ""
                    e["progress"] = 0.0
                    e["is_watched"] = False
                    e["is_new"] = False
                    e["is_movie_item"] = False
                    e["is_hdr"] = False
                    e["episode_title"] = ""
                    e["overview"] = ""
                    e["rating"] = ""
                    e["poster"] = ""
                self.signals.storageAnalyzerReady.emit(self.target_dir, raw_entries, int(total_bytes))
                return
            except Exception:
                pass
        raw_items = []
        total_dir_bytes = 0
        try:
            with os.scandir(self.target_dir) as it:
                for entry in it:
                    if not self.show_hidden and entry.name.startswith("."):
                        continue
                    if entry.path in self.SKIP_VIRTUAL:
                        continue
                    try:
                        is_dir = entry.is_dir(follow_symlinks=False)
                        st = entry.stat(follow_symlinks=False)
                        mtime = st.st_mtime
                        ctime = getattr(st, "st_birthtime", st.st_ctime)
                        if is_dir:
                            sz = self._calc_dir_size(entry.path)
                        else:
                            sz = max(0, int(st.st_size))
                        total_dir_bytes += sz
                        raw_items.append((sz, entry.name, entry.path, is_dir, mtime, ctime))
                    except OSError:
                        pass
        except OSError:
            pass

        raw_items.sort(key=lambda x: x[0], reverse=True)
        entries = []
        safe_total = max(1, total_dir_bytes)
        for sz, name, full_p, is_dir, mtime, ctime in raw_items:
            icon, ftype = self.determine_icon_func(Path(full_p), is_dir)
            ratio = min(1.0, max(0.0, float(sz) / float(safe_total))) if total_dir_bytes > 0 else 0.0
            pct_str = f"{ratio * 100.0:.1f}%"
            entries.append({
                "name": name,
                "path": full_p,
                "is_dir": is_dir,
                "size": self.format_size_func(sz),
                "modified": datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M"),
                "created": datetime.fromtimestamp(ctime).strftime("%Y-%m-%d %H:%M"),
                "icon": icon,
                "type": ftype,
                "raw_size": sz,
                "raw_mod": mtime,
                "raw_created": ctime,
                "thumb": self.thumb_mgr.get_existing_thumbnail(full_p) if not is_dir else "",
                "folder_previews": self.thumb_mgr.get_cached_folder_preview(full_p) if is_dir else [],
                "episode_num": "",
                "progress": 0.0,
                "is_watched": False,
                "is_new": False,
                "is_movie_item": False,
                "is_hdr": False,
                "episode_title": "",
                "overview": "",
                "rating": "",
                "poster": "",
                "size_ratio": round(ratio, 4),
                "percent_str": pct_str
            })

        self.signals.storageAnalyzerReady.emit(self.target_dir, entries, int(total_dir_bytes))


class TrashSizeTask(QRunnable):
    """Calculates the total size of all items across all Trash directories."""
    def __init__(self, trash_dirs: list, signals):
        super().__init__()
        self.trash_dirs = list(trash_dirs)
        self.signals = signals

    def run(self):
        if rust_bridge.HAS_RUST_CORE:
            try:
                tot, cnt = rust_bridge.calc_trash_size(self.trash_dirs)
                self.signals.trashSizeReady.emit(int(tot), int(cnt))
                return
            except Exception:
                pass
        total_bytes = 0
        item_count = 0
        seen = set()
        for t_dir in self.trash_dirs:
            try:
                with os.scandir(t_dir) as it:
                    for entry in it:
                        if entry.path in seen:
                            continue
                        seen.add(entry.path)
                        item_count += 1
                        try:
                            if entry.is_file(follow_symlinks=False):
                                total_bytes += max(0, int(entry.stat(follow_symlinks=False).st_size))
                            elif entry.is_dir(follow_symlinks=False):
                                for r, _, files in os.walk(entry.path, followlinks=False):
                                    for f in files:
                                        try:
                                            fp = os.path.join(r, f)
                                            if not os.path.islink(fp):
                                                total_bytes += max(0, int(os.path.getsize(fp)))
                                        except OSError:
                                            pass
                        except OSError:
                            pass
            except OSError:
                pass
        self.signals.trashSizeReady.emit(int(max(0, total_bytes)), item_count)


class RecentScannerTask(QRunnable):
    """Fast multi-drive scanner that collects the most recently modified/created files across all drives."""
    SKIP_DIRS = {
        ".cache", ".local", ".config", ".git", "node_modules", "__pycache__",
        "target", "build", "dist", "venv", ".venv", ".cargo", ".rustup",
        ".mozilla", ".thunderbird", ".steam", "Steam", ".wine", "proc", "sys",
        "dev", "run", "tmp", "var", "usr", "lib", "lib64", "etc", "boot", "srv", "opt",
        "timeshift", "lost+found", "$RECYCLE.BIN", "System Volume Information"
    }

    def __init__(self, scan_roots: list, show_hidden: bool, format_size_func, determine_icon_func, thumb_mgr, signals):
        super().__init__()
        self.scan_roots = list(scan_roots)
        self.show_hidden = show_hidden
        self.format_size_func = format_size_func
        self.determine_icon_func = determine_icon_func
        self.thumb_mgr = thumb_mgr
        self.signals = signals

    def run(self):
        if rust_bridge.HAS_RUST_CORE:
            try:
                hits = rust_bridge.scan_recent_files(self.scan_roots, self.show_hidden, 200)
                entries = []
                for h in hits:
                    fp = h["path"]
                    icon, file_type = self.determine_icon_func(Path(fp), False)
                    entries.append({
                        "name": h["name"],
                        "path": fp,
                        "is_dir": False,
                        "size": h["size"],
                        "modified": h["modified"],
                        "created": h["created"],
                        "icon": icon,
                        "type": file_type,
                        "raw_size": h["raw_size"],
                        "raw_mod": h["raw_mod"],
                        "raw_created": h["raw_created"],
                        "thumb": self.thumb_mgr.get_existing_thumbnail(fp),
                        "folder_previews": [],
                        "episode_num": "",
                        "progress": 0.0,
                        "is_watched": False,
                        "is_new": False,
                        "is_movie_item": False,
                        "is_hdr": False,
                        "episode_title": "",
                        "overview": "",
                        "rating": "",
                        "poster": "",
                    })
                self.signals.recentEntriesReady.emit(entries)
                return
            except Exception:
                pass
        heap = []  # min-heap of (timestamp, full_path, name, raw_size, mtime, ctime)
        seen_paths = set()
        max_keep = 200

        for root_Info in self.scan_roots:
            base_path, max_depth = root_Info
            if not base_path or not os.path.isdir(base_path):
                continue
            stack = [(base_path, 0)]
            visited_dirs = 0
            while stack and visited_dirs < 3500:
                curr_dir, depth = stack.pop()
                visited_dirs += 1
                try:
                    with os.scandir(curr_dir) as it:
                        for entry in it:
                            name = entry.name
                            if not self.show_hidden and name.startswith("."):
                                continue
                            if name in self.SKIP_DIRS or name.startswith(".Trash"):
                                continue
                            try:
                                if entry.is_dir(follow_symlinks=False):
                                    if depth < max_depth:
                                        stack.append((entry.path, depth + 1))
                                elif entry.is_file(follow_symlinks=False):
                                    fp = entry.path
                                    if fp in seen_paths:
                                        continue
                                    st = entry.stat(follow_symlinks=False)
                                    mtime = st.st_mtime
                                    ctime = getattr(st, "st_birthtime", st.st_ctime)
                                    newest_ts = max(mtime, ctime)
                                    if len(heap) < max_keep:
                                        seen_paths.add(fp)
                                        heapq.heappush(heap, (newest_ts, fp, name, max(0, int(st.st_size)), mtime, ctime))
                                    elif newest_ts > heap[0][0]:
                                        seen_paths.add(fp)
                                        heapq.heapreplace(heap, (newest_ts, fp, name, max(0, int(st.st_size)), mtime, ctime))
                            except OSError:
                                pass
                except OSError:
                    pass

        sorted_top = sorted(heap, key=lambda x: x[0], reverse=True)
        entries = []
        for newest_ts, full_p, fname, raw_sz, mtime, ctime in sorted_top:
            icon, file_type = self.determine_icon_func(Path(full_p), False)
            entries.append({
                "name": fname,
                "path": full_p,
                "is_dir": False,
                "size": self.format_size_func(raw_sz),
                "modified": datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M"),
                "created": datetime.fromtimestamp(ctime).strftime("%Y-%m-%d %H:%M"),
                "icon": icon,
                "type": file_type,
                "raw_size": raw_sz,
                "raw_mod": mtime,
                "raw_created": ctime,
                "thumb": self.thumb_mgr.get_existing_thumbnail(full_p),
                "folder_previews": [],
                "episode_num": "",
                "progress": 0.0,
                "is_watched": False,
                "is_new": False,
                "is_movie_item": False,
                "is_hdr": False,
                "episode_title": "",
                "overview": "",
                "rating": "",
                "poster": ""
            })

        self.signals.recentEntriesReady.emit(entries)


class MediaHubBuilderTask(QRunnable):
    """Builds the smart rows for mediahub:// (Continue Watching, Recently Added Episodes, Next Up)."""
    def __init__(self, backend_ref, signals, force_poster_sync: bool = False, skip_network: bool = False):
        super().__init__()
        self.backend = backend_ref
        self.signals = signals
        self.force_poster_sync = bool(force_poster_sync)
        self.skip_network = bool(skip_network)

    def _format_ep_num(self, val: float) -> str:
        if float(val).is_integer():
            return str(int(val))
        return str(val)

    def _compress_ep_ranges(self, ep_numbers: list) -> str:
        if not ep_numbers:
            return "New EP added"
        unique_eps = sorted(set(ep_numbers))
        if len(unique_eps) == 1:
            return f"EP {self._format_ep_num(unique_eps[0])} added"

        is_all_int = all(float(x).is_integer() for x in unique_eps)
        if is_all_int:
            ints = [int(x) for x in unique_eps]
            ranges = []
            start = ints[0]
            prev = ints[0]
            for n in ints[1:]:
                if n == prev + 1:
                    prev = n
                else:
                    ranges.append((start, prev))
                    start = n
                    prev = n
            ranges.append((start, prev))
            if len(ranges) == 1:
                s, e = ranges[0]
                return f"EP {s}-{e} added" if s != e else f"EP {s} added"
            parts = [f"{s}-{e}" if s != e else f"{s}" for s, e in ranges[:2]]
            suffix = "..." if len(ranges) > 2 else ""
            return f"EP {', '.join(parts)}{suffix} added"
        return f"EP {self._format_ep_num(unique_eps[0])}-{self._format_ep_num(unique_eps[-1])} added"

    def _build_entry_dict(self, target_path: str, badge_text: str = "", subtitle_text: str = "", override_poster: str = "", override_prog: float = None, override_watched: bool = None) -> dict:
        p_obj = Path(target_path)
        is_dir = p_obj.is_dir()
        raw_size = 0
        raw_mod = 0.0
        raw_created = 0.0
        size_str = "-"
        mod_str = "-"
        created_str = "-"
        try:
            st = p_obj.stat()
            raw_mod = st.st_mtime
            mod_str = datetime.fromtimestamp(raw_mod).strftime("%Y-%m-%d %H:%M")
            raw_created = getattr(st, "st_birthtime", st.st_ctime)
            created_str = datetime.fromtimestamp(raw_created).strftime("%Y-%m-%d %H:%M")
            if not is_dir:
                raw_size = max(0, int(st.st_size))
                size_str = self.backend._format_size(raw_size)
        except OSError:
            pass

        icon, file_type = self.backend._determine_icon_and_type(p_obj, is_dir)
        ext_low = p_obj.suffix.lower() if not is_dir else ""
        lib_mode = self.backend._get_media_library_mode(target_path)
        is_manga_flag = bool(lib_mode in ("manga", "novels") or (not is_dir and ext_low in MANGA_EXTS and self.backend._is_tracked_manga_path(target_path)))
        existing_thumb = self.backend.thumb_mgr.get_existing_thumbnail(target_path) if not is_dir else ""
        if not existing_thumb and not is_dir and (ext_low in VIDEO_EXTS or ext_low in MANGA_EXTS):
            self.backend.thumb_mgr.request_thumbnail(target_path)

        p_info = self.backend.config_mgr.get_media_progress(target_path) if not is_dir else {}
        prog_val = float(override_prog if override_prog is not None else p_info.get("progress", 0.0))
        watched_val = bool(override_watched if override_watched is not None else p_info.get("watched", False))

        _, is_in_movie_dir = self.backend._check_path_in_media_library(target_path)
        jf_meta = {} if is_manga_flag else self.backend.jf_bridge.get_cached_item(target_path)

        parent_jf = {} if is_manga_flag else (self.backend.jf_bridge.get_cached_item(str(p_obj.parent)) if not is_dir else {})
        if not is_manga_flag and not parent_jf and not is_dir and self.backend.jf_bridge.is_season_folder_name(p_obj.parent.name):
            parent_jf = self.backend.jf_bridge.get_cached_item(str(p_obj.parent.parent))

        is_movie_flag = False if is_manga_flag else bool(is_in_movie_dir or (jf_meta and jf_meta.get("item_type") == "Movie"))
        poster = override_poster or (jf_meta.get("poster") if jf_meta else "") or (parent_jf.get("poster") if parent_jf else "")
        if not poster:
            if is_manga_flag:
                work_dir = target_path if is_dir else str(p_obj.parent)
                poster = self.backend._resolve_manga_poster_candidate(work_dir)
            elif is_dir:
                poster = self.backend._resolve_folder_poster_candidate(target_path)
            elif not is_movie_flag:
                cand_show_dir = str(p_obj.parent.parent if self.backend.jf_bridge.is_season_folder_name(p_obj.parent.name) else p_obj.parent)
                poster = self.backend._resolve_folder_poster_candidate(cand_show_dir)
            else:
                poster = self.backend._resolve_folder_poster_candidate(str(p_obj.parent))

        folder_previews = self.backend.thumb_mgr.get_cached_folder_preview(target_path) if is_dir else []
        if is_dir and not poster and not folder_previews:
            self.backend.thumb_mgr.request_folder_preview(target_path, False)

        series_title = (jf_meta.get("series_name") if jf_meta else "") or (parent_jf.get("title") if parent_jf else "")

        if is_dir:
            show_folder_path = target_path
        elif is_manga_flag:
            show_folder_path = str(p_obj.parent)
        elif not is_movie_flag:
            show_folder_path = str(p_obj.parent.parent if self.backend.jf_bridge.is_season_folder_name(p_obj.parent.name) else p_obj.parent)
        else:
            show_folder_path = str(p_obj.parent)

        if not series_title and not is_dir and not is_movie_flag:
            series_title = Path(show_folder_path).name

        if is_manga_flag and not is_dir:
            ch_badge, _ = self.backend._parse_chapter_info(p_obj.name)
            ep_badge = ch_badge
            if not badge_text and ch_badge:
                badge_text = ch_badge
            clean_ch = self.backend._format_manga_display_title(p_obj.name)
            ep_title = clean_ch
            display_title = clean_ch
            sub_line = subtitle_text or series_title or p_obj.parent.name
        else:
            ep_badge, _ = self.backend._parse_episode_info(p_obj.name) if not is_dir else ("", None)
            if not badge_text and ep_badge:
                badge_text = f"EP {ep_badge.lstrip('0') or '0'}"

            raw_jf_title = (jf_meta.get("title") if jf_meta else "")
            if not is_dir and not is_movie_flag:
                if raw_jf_title and raw_jf_title.lower() != series_title.lower():
                    ep_title = f"EP {ep_badge.lstrip('0') or '0'} - {raw_jf_title}" if ep_badge and not raw_jf_title.lower().startswith(("ep", "episode")) else raw_jf_title
                elif ep_badge:
                    ep_title = f"Episode {ep_badge.lstrip('0') or '0'}"
                else:
                    ep_title = p_obj.stem
                # Headline is the episode name; subtitle is the clickable show name
                display_title = ep_title
                sub_line = subtitle_text or series_title or p_obj.parent.name
            else:
                ep_title = raw_jf_title or p_obj.stem
                display_title = ep_title if not is_dir else (raw_jf_title or p_obj.name)
                sub_line = subtitle_text or (series_title if series_title else p_obj.name)

        is_hdr = False
        is_new_flag = False
        now_sec = time.time()
        seven_days = 7 * 86400
        if not is_dir and ext_low in VIDEO_EXTS:
            newest_ts = max(raw_mod, raw_created)
            if not watched_val and newest_ts > 0 and (now_sec - newest_ts) <= seven_days:
                is_new_flag = True
            cached_hdr = self.backend.config_mgr.get_cached_hdr(target_path, raw_mod)
            if cached_hdr is not None:
                is_hdr = bool(cached_hdr)
            elif hasattr(self, "_unprobed_hdr_items"):
                self._unprobed_hdr_items.append((target_path, raw_mod))
        elif not is_dir and is_manga_flag:
            newest_ts = max(raw_mod, raw_created)
            if not watched_val and newest_ts > 0 and (now_sec - newest_ts) <= seven_days:
                is_new_flag = True

        return {
            "name": p_obj.name,
            "display_title": display_title,
            "subtitle": sub_line,
            "badge": badge_text,
            "path": target_path,
            "show_path": show_folder_path,
            "is_dir": is_dir,
            "size": size_str,
            "modified": mod_str,
            "created": created_str,
            "icon": icon,
            "type": file_type,
            "raw_size": raw_size,
            "raw_mod": raw_mod,
            "raw_created": raw_created,
            "thumb": existing_thumb,
            "folder_previews": folder_previews,
            "episode_num": ep_badge or "",
            "progress": round(prog_val, 4),
            "is_watched": watched_val,
            "is_new": is_new_flag,
            "is_movie_item": is_movie_flag,
            "is_manga_item": is_manga_flag,
            "is_hdr": is_hdr,
            "episode_title": ep_title,
            "overview": (jf_meta.get("overview") if jf_meta else "") or (parent_jf.get("overview") if parent_jf else ""),
            "rating": str(jf_meta.get("rating", "")) if (jf_meta and jf_meta.get("rating")) else (str(parent_jf.get("rating", "")) if (parent_jf and parent_jf.get("rating")) else ""),
            "poster": poster
        }

    def run(self):
        self._unprobed_hdr_items = []
        self.backend.jf_bridge.reload_cache_from_disk()
        rows_cfg = self.backend.getMediaHubRowConfig()
        hidden_map = dict(self.backend.config_mgr.get("media_hub_hidden", {}) or {})
        show_manga_in_mh = bool(self.backend.config_mgr.get("show_manga_in_media_hub", True))
        dirty_hidden = False

        def _is_hidden_item(fpath: str, cur_prog: float, cur_pos: float) -> bool:
            nonlocal dirty_hidden
            norm = os.path.abspath(fpath)
            if norm not in hidden_map:
                return False
            rec = hidden_map[norm]
            saved_prog = float(rec.get("progress", 0.0) or 0.0)
            saved_pos = float(rec.get("position", 0.0) or 0.0)
            if abs(cur_prog - saved_prog) >= 0.015 or abs(cur_pos - saved_pos) >= 15.0:
                hidden_map.pop(norm, None)
                dirty_hidden = True
                return False
            return True

        # 1. Continue Watching (Merge Jellyfin Resume + Local In-Progress)
        cw_map = {}
        if not self.skip_network and self.backend.jf_bridge.is_enabled:
            self.backend._last_internal_progress_ts = time.time()
            for loc_p, meta in self.backend.jf_bridge.fetch_resume_items_sync():
                if not meta.get("watched", False) and (meta.get("progress", 0.0) > 0.01 or meta.get("position", 0.0) > 10.0):
                    cw_map[loc_p] = {
                        "path": loc_p,
                        "progress": float(meta.get("progress", 0.0)),
                        "position": float(meta.get("position", 0.0)),
                        "ts": float(meta.get("server_updated_at", 0.0) or time.time())
                    }

        self.backend.config_mgr.reload_progress_from_disk()
        for fpath, pdata in list(self.backend.config_mgr._progress.items()):
            if not isinstance(pdata, dict) or not os.path.isfile(fpath):
                continue
            in_lib, _ = self.backend._check_path_in_media_library(fpath)
            if not in_lib:
                continue
            if not show_manga_in_mh and (
                self.backend._get_media_library_mode(fpath) in ("manga", "novels")
                or Path(fpath).suffix.lower() in MANGA_EXTS
            ):
                continue
            watched = bool(pdata.get("watched", False))
            prog = float(pdata.get("progress", 0.0) or 0.0)
            pos = float(pdata.get("position", 0.0) or 0.0)
            ts = float(pdata.get("updated_at", 0.0) or 0.0)
            if not watched and (prog > 0.01 or pos > 10.0) and prog < 0.92:
                norm_p = os.path.abspath(fpath)
                if norm_p not in cw_map or ts > cw_map[norm_p]["ts"]:
                    cw_map[norm_p] = {
                        "path": norm_p,
                        "progress": prog,
                        "position": pos,
                        "ts": ts if ts > 0 else os.path.getmtime(norm_p)
                    }

        cw_sorted = sorted(cw_map.values(), key=lambda x: x["ts"], reverse=True)
        continue_items = []
        for item in cw_sorted:
            if _is_hidden_item(item["path"], item["progress"], item["position"]):
                continue
            mins, secs = divmod(int(item["position"]), 60)
            pct_int = int(round(item["progress"] * 100))
            p_ext = Path(item["path"]).suffix.lower()
            if p_ext in MANGA_EXTS:
                ch_b, _ = self.backend._parse_chapter_info(Path(item["path"]).name)
                pd = self.backend.config_mgr.get_media_progress(item["path"])
                tot_pg = int(pd.get("total_pages") or pd.get("duration") or 0)
                cur_pg = int(pd.get("page", max(0, int(item["position"]) - 1))) + 1 if tot_pg > 0 else int(item["position"])
                if tot_pg > 0:
                    b_str = f"{ch_b} • P.{cur_pg}/{tot_pg}"
                else:
                    b_str = f"{ch_b} • {pct_int}%"
            else:
                ep_b, _ = self.backend._parse_episode_info(Path(item["path"]).name)
                b_str = f"EP {ep_b.lstrip('0') or '0'} • {pct_int}%" if ep_b else f"{pct_int}% ({mins:02d}:{secs:02d})"
            continue_items.append(
                self._build_entry_dict(
                    item["path"],
                    badge_text=b_str,
                    override_prog=item["progress"],
                    override_watched=False
                )
            )
            if len(continue_items) >= 25:
                break

        # 2. Next Up (Jellyfin /Shows/NextUp + Local Fallback for active shows)
        next_up_items = []
        seen_next_paths = {x["path"] for x in continue_items}
        seen_series = set()

        if not self.skip_network and self.backend.jf_bridge.is_enabled:
            for loc_p, meta in self.backend.jf_bridge.fetch_next_up_items_sync():
                if loc_p in seen_next_paths:
                    continue
                p_info = self.backend.config_mgr.get_media_progress(loc_p)
                cur_prog = float(p_info.get("progress", meta.get("progress", 0.0)) or 0.0)
                cur_pos = float(p_info.get("position", meta.get("position", 0.0)) or 0.0)
                is_already_watched = bool(meta.get("watched", False) or p_info.get("watched", False) or cur_prog >= 0.90)
                if is_already_watched:
                    continue
                if _is_hidden_item(loc_p, cur_prog, cur_pos):
                    continue
                seen_next_paths.add(loc_p)
                s_name = meta.get("series_name") or str(Path(loc_p).parent)
                seen_series.add(s_name.lower())
                idx_num = meta.get("index_number")
                s_num = meta.get("season_number")
                if s_num is not None and idx_num is not None:
                    b_lbl = f"S{int(s_num):02d}E{int(idx_num):02d}"
                elif idx_num is not None:
                    b_lbl = f"EP {int(idx_num)}"
                else:
                    b_lbl = "NEXT UP"
                next_up_items.append(
                    self._build_entry_dict(
                        loc_p,
                        badge_text=b_lbl,
                        override_poster=meta.get("poster", ""),
                        override_prog=cur_prog,
                        override_watched=False
                    )
                )

        # Local Next-Up fallback for series where the user finished an episode
        libs = self.backend.getMediaLibraries()
        for lib in libs:
            if lib.get("mode") == "movies":
                continue
            if not show_manga_in_mh and lib.get("mode") in ("manga", "novels"):
                continue
            lp = lib.get("path", "")
            if not lp or not os.path.isdir(lp):
                continue
            try:
                with os.scandir(lp) as it:
                    for entry in it:
                        if not entry.is_dir() or entry.name.startswith("."):
                            continue
                        if entry.name.lower() in seen_series:
                            continue
                        # Check if folder has any watched episode
                        res_ep = self.backend._find_resume_episode_in_folder(entry.path)
                        if not res_ep or res_ep in seen_next_paths:
                            continue
                        p_info = self.backend.config_mgr.get_media_progress(res_ep)
                        # Only include in Next Up if this target episode/chapter hasn't been started yet, but a previous one was completed
                        if p_info.get("position", 0.0) <= 5.0 and not p_info.get("watched", False):
                            if lib.get("mode") in ("manga", "novels"):
                                ch_b, ch_key = self.backend._parse_chapter_info(Path(res_ep).name)
                                if ch_key and ch_key != (0, 1.0) and ch_key != (999999.0, 999999.0):
                                    if not _is_hidden_item(res_ep, 0.0, 0.0):
                                        seen_next_paths.add(res_ep)
                                        next_up_items.append(
                                            self._build_entry_dict(
                                                res_ep,
                                                badge_text=f"NEXT • {ch_b}",
                                                override_poster=self.backend._resolve_manga_poster_candidate(entry.path)
                                            )
                                        )
                            else:
                                ep_b, ep_v = self.backend._parse_episode_info(Path(res_ep).name)
                                if ep_v is not None and ep_v > 1:
                                    if not _is_hidden_item(res_ep, 0.0, 0.0):
                                        seen_next_paths.add(res_ep)
                                        show_jf = self.backend.jf_bridge.get_cached_item(entry.path)
                                        next_up_items.append(
                                            self._build_entry_dict(
                                                res_ep,
                                                badge_text=f"NEXT • EP {ep_b.lstrip('0') or '1'}",
                                                override_poster=show_jf.get("poster", "") if show_jf else ""
                                            )
                                        )
            except OSError:
                pass

        # 3. New Episodes (Strictly last 7 days only, then automatically disappears!)
        raw_recent_events = []
        now_ts = time.time()
        window_sec = 7 * 86400  # 7 days (1 week) window

        for lib in libs:
            lp = lib.get("path", "")
            lib_mode = lib.get("mode", "series")
            if not show_manga_in_mh and lib_mode in ("manga", "novels"):
                continue
            is_movie_lib = (lib_mode == "movies")
            is_manga_lib = (lib_mode in ("manga", "novels"))
            if not lp or not os.path.isdir(lp):
                continue
            target_exts = MANGA_EXTS if is_manga_lib else VIDEO_EXTS
            try:
                with os.scandir(lp) as it:
                    for show_entry in it:
                        if show_entry.name.startswith("."):
                            continue
                        if is_movie_lib and show_entry.is_file() and Path(show_entry.name).suffix.lower() in VIDEO_EXTS:
                            st = show_entry.stat()
                            ts = max(st.st_mtime, getattr(st, "st_birthtime", st.st_ctime))
                            if (now_ts - ts) <= window_sec:
                                mov_jf = self.backend.jf_bridge.get_cached_item(show_entry.path)
                                mov_poster = mov_jf.get("poster", "") if mov_jf else ""
                                mov_title = (mov_jf.get("title") if mov_jf else "") or Path(show_entry.name).stem
                                raw_recent_events.append({
                                    "ts": ts,
                                    "is_movie": True,
                                    "is_manga": False,
                                    "show_path": show_entry.path,
                                    "show_name": mov_title,
                                    "poster": mov_poster,
                                    "file_path": show_entry.path,
                                    "file_name": show_entry.name,
                                    "ep_val": None
                                })
                            continue

                        if not show_entry.is_dir():
                            continue

                        if is_manga_lib:
                            poster_p = self.backend._resolve_manga_poster_candidate(show_entry.path)
                            show_display = show_entry.name
                        else:
                            show_jf = self.backend.jf_bridge.get_cached_item(show_entry.path)
                            poster_p = show_jf.get("poster", "") if show_jf else ""
                            show_display = (show_jf.get("title") if show_jf else "") or show_entry.name

                        try:
                            with os.scandir(show_entry.path) as sub_it:
                                for sub_e in sub_it:
                                    if sub_e.name.startswith("."):
                                        continue
                                    if sub_e.is_file() and Path(sub_e.name).suffix.lower() in target_exts:
                                        st = sub_e.stat()
                                        ts = max(st.st_mtime, getattr(st, "st_birthtime", st.st_ctime))
                                        if (now_ts - ts) <= window_sec:
                                            if is_manga_lib:
                                                _, ch_t = self.backend._parse_chapter_info(sub_e.name)
                                                ep_v = ch_t[1] if ch_t and ch_t[1] < 999999.0 else None
                                            else:
                                                _, ep_v = self.backend._parse_episode_info(sub_e.name)
                                            raw_recent_events.append({
                                                "ts": ts,
                                                "is_movie": False,
                                                "is_manga": is_manga_lib,
                                                "show_path": show_entry.path,
                                                "show_name": show_display,
                                                "poster": poster_p,
                                                "file_path": sub_e.path,
                                                "file_name": sub_e.name,
                                                "ep_val": ep_v
                                            })
                                    elif not is_manga_lib and sub_e.is_dir() and self.backend.jf_bridge.is_season_folder_name(sub_e.name):
                                        try:
                                            with os.scandir(sub_e.path) as s_it:
                                                for se in s_it:
                                                    if se.is_file() and not se.name.startswith(".") and Path(se.name).suffix.lower() in VIDEO_EXTS:
                                                        st = se.stat()
                                                        ts = max(st.st_mtime, getattr(st, "st_birthtime", st.st_ctime))
                                                        if (now_ts - ts) <= window_sec:
                                                            _, ep_v = self.backend._parse_episode_info(se.name)
                                                            raw_recent_events.append({
                                                                "ts": ts,
                                                                "is_movie": False,
                                                                "is_manga": False,
                                                                "show_path": show_entry.path,
                                                                "show_name": show_display,
                                                                "poster": poster_p,
                                                                "file_path": se.path,
                                                                "file_name": se.name,
                                                                "ep_val": ep_v
                                                            })
                                        except OSError:
                                            pass
                        except OSError:
                            pass
            except OSError:
                pass

        # Sort all individual episode/movie additions strictly by timestamp (Newest first)
        raw_recent_events.sort(key=lambda e: e["ts"], reverse=True)

        # 3b. Per-Library Recently Added Rows (Each library in Media Libraries / Jellyfin)
        per_lib_rows = {}
        for lib in libs:
            lp = lib.get("path", "")
            lib_name = lib.get("name") or Path(lp).name or "Library"
            lib_mode = lib.get("mode", "series")
            if not show_manga_in_mh and lib_mode in ("manga", "novels"):
                continue
            is_movie_lib = (lib_mode == "movies")
            is_manga_lib = (lib_mode in ("manga", "novels"))
            target_exts = MANGA_EXTS if is_manga_lib else VIDEO_EXTS
            if not lp or not os.path.isdir(lp):
                continue
            row_id = f"lib_recent_{hashlib.md5(os.path.abspath(lp).encode('utf-8')).hexdigest()[:8]}"
            lib_events = []
            try:
                with os.scandir(lp) as it:
                    for entry in it:
                        if entry.name.startswith("."):
                            continue
                        try:
                            st = entry.stat()
                            mtime = max(st.st_mtime, getattr(st, "st_birthtime", st.st_ctime))
                        except OSError:
                            continue
                        if is_movie_lib and entry.is_file() and Path(entry.name).suffix.lower() in VIDEO_EXTS:
                            lib_events.append((mtime, entry.path, True, entry.path))
                        elif entry.is_dir():
                            latest_ep_ts = mtime
                            latest_ep_file = ""
                            try:
                                with os.scandir(entry.path) as sub_it:
                                    for sub_e in sub_it:
                                        if sub_e.name.startswith("."):
                                            continue
                                        if sub_e.is_file() and Path(sub_e.name).suffix.lower() in target_exts:
                                            sst = sub_e.stat()
                                            ts = max(sst.st_mtime, getattr(sst, "st_birthtime", sst.st_ctime))
                                            if ts >= latest_ep_ts or not latest_ep_file:
                                                latest_ep_ts = max(latest_ep_ts, ts)
                                                latest_ep_file = sub_e.path
                                        elif not is_manga_lib and sub_e.is_dir() and self.backend.jf_bridge.is_season_folder_name(sub_e.name):
                                            with os.scandir(sub_e.path) as s_it:
                                                for se in s_it:
                                                    if se.is_file() and not se.name.startswith(".") and Path(se.name).suffix.lower() in VIDEO_EXTS:
                                                        sst = se.stat()
                                                        ts = max(sst.st_mtime, getattr(sst, "st_birthtime", sst.st_ctime))
                                                        if ts >= latest_ep_ts or not latest_ep_file:
                                                            latest_ep_ts = max(latest_ep_ts, ts)
                                                            latest_ep_file = se.path
                            except OSError:
                                pass
                            if is_manga_lib and not latest_ep_file:
                                continue
                            lib_events.append((latest_ep_ts, entry.path, False, latest_ep_file))
            except OSError:
                pass

            lib_events.sort(key=lambda x: x[0], reverse=True)
            lib_cards = []
            for ts, target_p, is_mov, latest_file in lib_events[:25]:
                p_info = self.backend.config_mgr.get_media_progress(target_p) if not os.path.isdir(target_p) else {"progress": 0.0, "position": 0.0}
                if _is_hidden_item(target_p, float(p_info.get("progress", 0.0)), float(p_info.get("position", 0.0))):
                    continue
                if is_manga_lib:
                    poster_p = self.backend._resolve_manga_poster_candidate(target_p)
                    show_title = Path(target_p).name
                    if latest_file:
                        ch_b, _ = self.backend._parse_chapter_info(Path(latest_file).name)
                        badge_s = f"Latest {ch_b}" if ch_b else "MANGA"
                    else:
                        badge_s = "MANGA"
                    sub_d = lib_name
                else:
                    show_jf = self.backend.jf_bridge.get_cached_item(target_p)
                    poster_p = show_jf.get("poster", "") if show_jf else ""
                    show_title = (show_jf.get("title") if show_jf else "") or (Path(target_p).stem if is_mov else ((show_jf.get("title") if show_jf else "") or Path(target_p).name))
                    if is_mov:
                        badge_s = "MOVIE"
                        sub_d = lib_name
                    else:
                        if latest_file:
                            ep_b, _ = self.backend._parse_episode_info(Path(latest_file).name)
                            badge_s = f"Latest EP {ep_b.lstrip('0') or '1'}" if ep_b else "SERIES"
                        else:
                            badge_s = "SERIES"
                        sub_d = lib_name
                card = self._build_entry_dict(
                    target_p,
                    badge_text=badge_s,
                    subtitle_text=sub_d,
                    override_poster=poster_p
                )
                card["display_title"] = show_title
                card["subtitle"] = sub_d
                card["show_path"] = target_p
                card["is_movie_item"] = not is_manga_lib
                card["is_manga_item"] = is_manga_lib
                card["is_recently_added_card"] = not is_mov
                lib_cards.append(card)

            per_lib_rows[row_id] = {
                "id": row_id,
                "title": f"Recently Added — {lib_name}",
                "subtitle": f"",
                "items": lib_cards
            }

        # Sequential Run-Length Grouping: only merge consecutive events that belong to the same show_path!
        chronological_runs = []
        for ev in raw_recent_events:
            if ev["is_movie"]:
                chronological_runs.append([ev])
                continue
            if chronological_runs and not chronological_runs[-1][0]["is_movie"] and chronological_runs[-1][0]["show_path"] == ev["show_path"]:
                chronological_runs[-1].append(ev)
            else:
                chronological_runs.append([ev])

        recently_added_items = []
        for batch in chronological_runs:
            first_ev = batch[0]
            if first_ev["is_movie"]:
                target_p = first_ev["file_path"]
                badge_s = "NEW MOVIE"
                sub_d = first_ev["file_name"]
                poster_p = first_ev["poster"]
                show_title = first_ev["show_name"]
            else:
                ep_nums = [x["ep_val"] for x in batch if x["ep_val"] is not None]
                badge_s = self._compress_ep_ranges(ep_nums) if ep_nums else (f"{len(batch)} EP added" if len(batch) > 1 else "New EP added")
                nice_added = badge_s[:-6] + " Added" if badge_s.endswith(" added") else badge_s
                poster_p = first_ev["poster"]
                show_title = first_ev["show_name"]
                # Always navigate to the show's folder page when clicking a card in New Episodes
                target_p = first_ev["show_path"]
                if len(batch) == 1:
                    ep_b, _ = self.backend._parse_episode_info(first_ev["file_name"])
                    ep_headline = f"EP {ep_b.lstrip('0') or '1'} Added" if ep_b else Path(first_ev["file_name"]).stem
                else:
                    ep_headline = nice_added
                badge_s = nice_added
                sub_d = show_title

            batch_watched = True
            batch_prog_sum = 0.0
            for bev in batch:
                bp_info = self.backend.config_mgr.get_media_progress(bev["file_path"])
                b_w = bool(bp_info.get("watched", False))
                b_pr = float(bp_info.get("progress", 0.0) or 0.0)
                if not b_w and b_pr < 0.90:
                    batch_watched = False
                batch_prog_sum += (1.0 if b_w else b_pr)
            avg_batch_prog = batch_prog_sum / max(1, len(batch))

            p_info = self.backend.config_mgr.get_media_progress(target_p) if not os.path.isdir(target_p) else {"progress": avg_batch_prog, "position": 0.0}
            if _is_hidden_item(target_p, float(p_info.get("progress", 0.0)), float(p_info.get("position", 0.0))):
                continue

            card = self._build_entry_dict(
                target_p,
                badge_text=badge_s,
                subtitle_text=sub_d,
                override_poster=poster_p,
                override_prog=1.0 if batch_watched else avg_batch_prog,
                override_watched=batch_watched
            )
            if first_ev["is_movie"]:
                if show_title:
                    card["display_title"] = show_title
            else:
                card["display_title"] = ep_headline
                card["subtitle"] = show_title
                card["show_path"] = first_ev["show_path"]
                latest_file_p = first_ev["file_path"]
                try:
                    f_mtime = os.path.getmtime(latest_file_p)
                    c_hdr = self.backend.config_mgr.get_cached_hdr(latest_file_p, f_mtime)
                    if c_hdr is not None:
                        card["is_hdr"] = bool(c_hdr)
                    else:
                        self._unprobed_hdr_items.append((latest_file_p, f_mtime))
                except OSError:
                    pass
            card["is_new"] = not batch_watched
            card["is_recently_added_card"] = True
            recently_added_items.append(card)
            if len(recently_added_items) >= 25:
                break

        if dirty_hidden:
            self.backend.config_mgr.set("media_hub_hidden", hidden_map)

        # 4. Airing Weekly Tracker (100% Instant Local Read — Never blocks Media Hub on network I/O!)
        airing_items = []
        try:
            self.backend.airing_tracker.check_and_advance_airing_timers_sync(send_os_notification=True)
            airing_items = self.backend._build_airing_hub_items()
            if self.backend.airing_tracker.needs_background_sync():
                self.backend._trigger_background_airing_sync(force=False)
        except Exception:
            pass

        row_map = {
            "continue_watching": {
                "id": "continue_watching",
                "title": "Continue Watching",
                "subtitle": "",
                "items": continue_items
            },
            "recently_added": {
                "id": "recently_added",
                "title": "New Episodes",
                "subtitle": "",
                "items": recently_added_items
            },
            "next_up": {
                "id": "next_up",
                "title": "Next Up",
                "subtitle": "",
                "items": next_up_items
            },
            "airing": {
                "id": "airing",
                "title": "📡  Airing Weekly Tracker",
                "subtitle": f"",
                "items": airing_items
            },
            **per_lib_rows
        }

        final_sections = []
        for r_cfg in rows_cfg:
            if not r_cfg.get("visible", True):
                continue
            rid = r_cfg.get("id", "")
            if rid in row_map:
                sec = dict(row_map[rid])
                if r_cfg.get("title"):
                    sec["raw_title"] = r_cfg["title"]
                final_sections.append(sec)

        if self._unprobed_hdr_items:
            hdr_task = HdrBatchDetectorTask(self._unprobed_hdr_items, self.backend.config_mgr, self.signals)
            self.backend.thread_pool.start(hdr_task)

        self.signals.mediaHubSectionsReady.emit(final_sections)


class FileManagerBackend(QObject):
    currentPathChanged = Signal()
    jellyfinSyncLogChanged = Signal()
    breadcrumbsChanged = Signal()
    canGoBackChanged = Signal()
    canGoForwardChanged = Signal()
    viewModeChanged = Signal()
    gridColumnsChanged = Signal()
    gridStyleChanged = Signal()
    sidebarModeChanged = Signal()
    sortByChanged = Signal()
    sortOrderChanged = Signal()
    selectedItemChanged = Signal()
    selectedPathsChanged = Signal()
    showHiddenChanged = Signal()
    swapMouseButtonsChanged = Signal()
    autoPlayHdrChanged = Signal()
    mpvAutoFullscreenChanged = Signal()
    recentFoldersChanged = Signal()
    isLoadingRecentChanged = Signal()
    isLoadingDirectoryChanged = Signal()
    daemonStateChanged = Signal()
    mediaLibraryStateChanged = Signal()
    showSubtitlesChanged = Signal()
    tabsChanged = Signal()
    cacheSizeChanged = Signal()
    maxCacheMbChanged = Signal()
    transparentBlurChanged = Signal()
    sidebarUpdated = Signal()
    favoritesUpdated = Signal()
    desktopAppsUpdated = Signal()
    fontsDirChanged = Signal()
    defaultFmStateChanged = Signal()
    sessionConfigChanged = Signal()
    iconGalleryChanged = Signal()
    toastMessage = Signal(str)
    compressionProgressChanged = Signal()
    archivePasswordRequired = Signal(str, str, str, str)
    archiveContentsReady = Signal(str, dict)
    fileHashesReady = Signal(str, dict)
    jellyfinConfigChanged = Signal()
    anonymousModeChanged = Signal()
    mediaHubDataChanged = Signal()
    mediaHubConfigChanged = Signal()
    seasonStateChanged = Signal()
    clipboardChanged = Signal()
    renameConflictDetected = Signal(str, str, str)
    trashInfoChanged = Signal()
    searchResultsChanged = Signal()
    searchStateChanged = Signal()
    searchScopeChanged = Signal()
    searchFiltersChanged = Signal()
    analyzerStateChanged = Signal()
    folderSizeReady = Signal(str, str)
    pickerCompleted = Signal(list)

    scaleFactorChanged = Signal()
    scrollSpeedChanged = Signal()
    themeColorChanged = Signal()
    windowActivationRequested = Signal()
    notificationSettingsChanged = Signal()
    folderMediaSummaryChanged = Signal(str, dict)
    requestRefreshSignal = Signal()
    scrollToSelectionRequested = Signal()
    scrollToRowRequested = Signal(int, bool)
    driveMountedNavigate = Signal(str)
    fontInstallConflictPrompt = Signal(dict)
    directoryModelLoaded = Signal(str)
    defaultOpenRulesChanged = Signal()
    automationsChanged = Signal()
    privilegeElevationRequired = Signal(str, str)

    def __init__(self, parent=None, is_picker_mode: bool = False, is_mediahub_mode: bool = False):
        super().__init__(parent)
        self._launched_as_picker = bool(is_picker_mode)
        self._launched_as_mediahub = bool(is_mediahub_mode)
        self.config_mgr = ConfigManager()
        self.jf_bridge = JellyfinBridge(self.config_mgr)
        self.airing_tracker = AiringTracker(self.config_mgr)
        self.jf_signals = JellyfinSignals()
        self.jf_signals.folderMetadataReady.connect(self._on_jellyfin_folder_metadata_ready)
        self.picker_ctx = PickerContext(self)

        self._default_view_mode = self.config_mgr.get("view_mode", "details")
        self._default_sort_by = self.config_mgr.get("sort_by", "modified")
        self._default_sort_ascending = self.config_mgr.get("sort_ascending", False)

        self._view_mode = self._default_view_mode
        self._icon_gallery_items = []

        # Determine initial startup path or restore previous session
        startup_raw = str(self.config_mgr.get("startup_path", str(Path.home()))).strip()
        if startup_raw not in ("favorites://", "recent://", "trash://", "mediahub://") and not startup_raw.startswith("analyzer://"):
            startup_raw = os.path.abspath(os.path.expanduser(startup_raw))
            if not os.path.isdir(startup_raw):
                startup_raw = os.path.abspath(str(Path.home()))

        restore_enabled = bool(self.config_mgr.get("restore_last_session", True))
        saved_session = self.config_mgr.get("last_session", {}) if restore_enabled else {}
        saved_tabs = saved_session.get("tabs", []) if isinstance(saved_session, dict) else []

        valid_restored_tabs = []
        for st in saved_tabs:
            if isinstance(st, dict) and st.get("path"):
                tp = st["path"]
                if tp in ("favorites://", "recent://", "trash://", "mediahub://") or tp.startswith("analyzer://") or os.path.isdir(tp):
                    valid_restored_tabs.append({
                        "path": tp,
                        "title": st.get("title") or self._tab_title_for_path(tp),
                        "history": [tp],
                        "history_idx": 0
                    })

        if self._launched_as_mediahub:
            self._current_path = "mediahub://"
            self._history = ["mediahub://"]
            self._history_idx = 0
            self._tabs = [{
                "path": "mediahub://",
                "title": "Media Hub",
                "history": ["mediahub://"],
                "history_idx": 0
            }]
            self._active_tab_index = 0
        elif valid_restored_tabs:
            self._tabs = valid_restored_tabs
            act_idx = int(saved_session.get("active_index", 0) or 0)
            self._active_tab_index = max(0, min(len(self._tabs) - 1, act_idx))
            self._current_path = self._tabs[self._active_tab_index]["path"]
            self._history = list(self._tabs[self._active_tab_index]["history"])
            self._history_idx = 0
        else:
            self._current_path = startup_raw
            self._history = [self._current_path]
            self._history_idx = 0
            self._tabs = [{
                "path": self._current_path,
                "title": self._tab_title_for_path(self._current_path),
                "history": [self._current_path],
                "history_idx": 0
            }]
            self._active_tab_index = 0
        self._grid_columns = self.config_mgr.get("grid_columns", 0)
        self._grid_style = self.config_mgr.get("grid_style", "floating")
        self._sidebar_mode = self.config_mgr.get("sidebar_mode", "auto")
        self._sort_by = self.config_mgr.get("sort_by", "modified")
        self._sort_ascending = self.config_mgr.get("sort_ascending", False)
        self._transparent_blur = self.config_mgr.get("transparent_blur", True)
        self._show_hidden = bool(self.config_mgr.get("show_hidden", False))
        self._swap_mouse_buttons = bool(self.config_mgr.get("swap_mouse_buttons", False))
        self._auto_play_hdr = bool(self.config_mgr.get("auto_play_hdr", True))
        self._mpv_auto_fullscreen = bool(self.config_mgr.get("mpv_auto_fullscreen", True))
        # Always reset Anonymous Mode to False on startup/shutdown (skip redundant fsync if already False)
        self._anonymous_mode = False
        if bool(self.config_mgr.get("anonymous_mode", False)):
            self.config_mgr.set("anonymous_mode", False)
        self._media_hub_sections = []
        self._is_loading_media_hub = False
        self._media_hub_build_in_flight = False
        self._media_hub_rebuild_pending = False
        self._bg_hub_sync_in_flight = False
        self._cache_sync_file = self.config_mgr.config_dir / "cache_sync_state.json"
        self._last_cache_sync_gen = 0.0
        if self._cache_sync_file.exists():
            try:
                with open(self._cache_sync_file, "r", encoding="utf-8") as f:
                    cs_data = json.load(f)
                    if isinstance(cs_data, dict):
                        self._last_cache_sync_gen = float(cs_data.get("generation", 0.0) or 0.0)
            except Exception:
                pass
        self._last_internal_progress_ts = 0.0
        self._available_seasons = []
        self._selected_season = -1
        self._all_loaded_entries = []
        self._all_loaded_context = ""
        self._is_loading_recent = False
        self._is_loading_directory = False
        self._show_subtitles_in_media = False
        self._active_hdr_pids = set()
        self._selected_item = {}
        self._selected_paths = []
        self._last_selected_row = -1
        self._search_results = []
        self._search_visible = False
        self._last_search_row = -1
        self._search_scope = "recursive"
        self._search_match_mode = "contains"
        self._search_target_type = "all"
        self._search_ext_filter = ""
        self._last_search_query = ""
        self._last_reload_reason = "navigate"
        self._pending_scroll_target_path = ""
        self._is_analyzing_storage = False
        self._analyzer_total_size_str = "0 B"
        self._analyzer_item_count = 0
        self._clipboard_cut = False
        self._clipboard_path = ""
        self._clipboard_paths = []
        self._pending_extract_archive = ""
        self._is_compressing = False
        self._compression_progress = 0.0
        self._compression_status = ""
        self._pending_highlight_paths = []
        self._recent_extracted_paths = []
        self._recent_extracted_dir = ""
        self._folder_size_cache = {}
        self._calculating_folders = set()
        self._folder_calc_token = 0
        self._selection_calc_token = ""
        self._cached_cache_size_str = "0 B"
        self._trash_total_size_str = "0 B"
        self._trash_item_count = 0
        self._mime_apps_cache = {}
        self._ext_default_app_icon_cache = {}
        self._system_icon_name_cache = {}
        self._desktop_Apps_list_cache = None
        self._mimeapps_default_map = None
        self._media_info_cache = {}
        self._ep_quick_details_cache = {}
        self._probing_ep_details = set()
        self._folder_summary_cache = {}
        self._folder_summary_ts = {}
        self._probing_folder_summaries = set()
        self._ffprobe_sem = threading.Semaphore(2)
        self._aether_roots_cache = set()
        self._aether_roots_mtimes = (0.0, 0.0)
        self._manga_first_chapter_to_work = {}

        self._cached_drives = []
        self._last_drives_ts = 0.0
        self._disk_usage_cache_file = self.config_mgr.config_dir / "disk_usage_cache.json"
        self._disk_usage_state = self._load_disk_usage_cache()
        self._undo_stack = []

        self.file_model = FileListModel(self)
        self.media_hub_model = MediaHubSectionModel(self)
        self.sys_bridge = SystemIntegrationBridge(self, self) if not self._launched_as_picker else None

        # Separate high-priority directory pool from heavy background size/transfer workers
        self.dir_pool = QThreadPool(self)
        self.dir_pool.setMaxThreadCount(4)
        self.thread_pool = QThreadPool(self)
        self.thread_pool.setMaxThreadCount(4)
        self._active_bg_tasks = set()

        self.signals = AsyncWorkerSignals()
        self.signals.directoryLoaded.connect(self._on_directory_loaded)
        self._raw_toast_emit = self.toastMessage.emit
        self.signals.directoryLoadError.connect(lambda _p, msg: self.emitToastFiltered(msg, "file_ops"))
        self.signals.folderSizeReady.connect(self._on_folder_size_calculated)
        self.signals.multiSelectionSizeReady.connect(self._on_multi_selection_size_ready)
        self.signals.trashSizeReady.connect(self._on_trash_size_ready)
        self.signals.recentEntriesReady.connect(self._on_recent_entries_ready)
        self.signals.favoritesEntriesReady.connect(self._on_favorites_entries_ready)
        self.signals.mediaInfoReady.connect(self._on_media_info_ready)
        self.signals.mpvProgressUpdated.connect(self._on_mpv_progress_updated)
        self.signals.mpvExternalSubDetected.connect(self._on_mpv_external_sub_detected)
        self.signals.mpvHdrSessionEnded.connect(self._on_mpv_hdr_session_ended)
        self.signals.hdrStatusDetected.connect(self._on_hdr_status_detected)
        self.signals.externalPickerFinished.connect(self._on_external_picker_finished)
        self.signals.iconGalleryReady.connect(self._on_icon_gallery_ready)
        self.signals.archiveProgress.connect(self._on_archive_progress)
        self.signals.archiveFinished.connect(self._on_archive_finished)
        self.signals.archivePasswordRequired.connect(self.archivePasswordRequired.emit)
        self.signals.archiveContentsReady.connect(self.archiveContentsReady.emit)
        self.signals.fileHashesReady.connect(self.fileHashesReady.emit)
        self.signals.mediaHubSectionsReady.connect(self._on_media_hub_sections_ready)
        self.signals.storageAnalyzerReady.connect(self._on_storage_analyzer_ready)
        self.signals.episodeQuickDetailsReady.connect(self._on_episode_quick_details_ready)
        self.signals.folderMediaSummaryReady.connect(self._on_folder_media_summary_ready)
        self.signals.cacheSizeCalculated.connect(self._on_cache_size_calculated)
        self.signals.textPreviewReady.connect(self._on_text_preview_ready)

        # Debounce timers for QFileSystemWatcher so rapid file downloads or daemon writes never thrash the UI
        self._dir_reload_debounce = QTimer(self)
        self._dir_reload_debounce.setSingleShot(True)
        self._dir_reload_debounce.setInterval(120)
        self._dir_reload_debounce.timeout.connect(self._on_watcher_refresh_timeout)
        self.driveMountedNavigate.connect(self.navigateTo, Qt.ConnectionType.QueuedConnection)
        self.signals.requestRefresh.connect(self._trigger_immediate_refresh, Qt.ConnectionType.QueuedConnection)
        self.requestRefreshSignal.connect(self._trigger_immediate_refresh, Qt.ConnectionType.QueuedConnection)

        self._progress_reload_debounce = QTimer(self)
        self._progress_reload_debounce.setSingleShot(True)
        self._progress_reload_debounce.setInterval(450)
        self._progress_reload_debounce.timeout.connect(self._apply_debounced_progress_reload)

        self._shared_cache_reload_debounce = QTimer(self)
        self._shared_cache_reload_debounce.setSingleShot(True)
        self._shared_cache_reload_debounce.setInterval(180)
        self._shared_cache_reload_debounce.timeout.connect(self._apply_shared_cache_invalidation)

        self._session_save_debounce = QTimer(self)
        self._session_save_debounce.setSingleShot(True)
        self._session_save_debounce.setInterval(800)
        self._session_save_debounce.timeout.connect(self._flush_session_state)

        self.watcher = QFileSystemWatcher(self)
        self.watcher.directoryChanged.connect(self._on_dir_changed_externally)

        self.mounts_watcher = QFileSystemWatcher(self)
        if not self._launched_as_picker and not self._launched_as_mediahub:
            if os.path.exists("/proc/mounts"):
                self.mounts_watcher.addPath("/proc/mounts")
            for media_root in ("/run/media", f"/run/media/{os.environ.get('USER', '')}", "/media", "/mnt", "/dev/disk/by-uuid", "/dev/disk/by-label"):
                if os.path.isdir(media_root):
                    self.mounts_watcher.addPath(media_root)
            self.mounts_watcher.fileChanged.connect(self._on_mounts_changed)
            self.mounts_watcher.directoryChanged.connect(self._on_mounts_changed)

        self._aetherview_tracker_file = Path.home() / ".local" / "share" / "aetherview" / "library_tracker.json"
        self._aetherview_tracker_mtime = 0.0
        self._last_progress_file_mtime = 0.0
        self._last_bg_hub_sync_ts = 0.0
        self._last_bg_hub_sig = None
        if self.config_mgr.progress_file.exists():
            try:
                self._last_progress_file_mtime = self.config_mgr.progress_file.stat().st_mtime
            except OSError:
                pass
        self.progress_watcher = QFileSystemWatcher(self)
        if not self._launched_as_picker:
            if not self._launched_as_mediahub or bool(self.config_mgr.get("show_manga_in_media_hub", True)):
                self._merge_aetherview_tracker_into_progress(force=True)
            if not self.config_mgr.progress_file.exists():
                self.config_mgr.save_progress()
            self.progress_watcher.addPath(str(self.config_mgr.progress_file))
            self.progress_watcher.addPath(str(self.config_mgr.config_dir))
            if self._aetherview_tracker_file.exists():
                self.progress_watcher.addPath(str(self._aetherview_tracker_file))
            if self._aetherview_tracker_file.parent.exists():
                self.progress_watcher.addPath(str(self._aetherview_tracker_file.parent))
            if self.jf_bridge.cache_file.exists():
                self.progress_watcher.addPath(str(self.jf_bridge.cache_file))
            if self._cache_sync_file.exists():
                self.progress_watcher.addPath(str(self._cache_sync_file))
            self.progress_watcher.fileChanged.connect(self._on_progress_file_changed_externally)
            self.progress_watcher.directoryChanged.connect(self._on_progress_dir_changed_externally)

            if bool(self.config_mgr.get("daemon_autostart", True)):
                QThreadPool.globalInstance().start(self._ensure_media_daemon_running)

            self._jf_poll_in_flight = False
            self._jf_bg_scan_cursor = 0
            self.jf_auto_sync_timer = QTimer(self)
            self.jf_auto_sync_timer.setInterval(60000)
            self.jf_auto_sync_timer.timeout.connect(self._on_auto_jellyfin_poll)
            self.jf_auto_sync_timer.start()
            if self._launched_as_mediahub:
                QTimer.singleShot(8000, self._on_auto_jellyfin_poll)

            self.airing_timer = QTimer(self)
            self.airing_timer.setInterval(60000)
            self.airing_timer.timeout.connect(self._on_airing_minute_tick)
            self.airing_timer.start()

            if not self._launched_as_mediahub:
                # Lightweight 10-second smart disk usage tracker
                self.disk_tracker_timer = QTimer(self)
                self.disk_tracker_timer.setInterval(10000)
                self.disk_tracker_timer.timeout.connect(self._trigger_smart_disk_usage_check)
                self.disk_tracker_timer.start()

        self.thumb_mgr = ThumbnailManager(self.config_mgr.cache_dir, self)
        self.thumb_mgr.thumbnailReady.connect(self._on_thumbnail_ready)
        self.thumb_mgr.folderPreviewReady.connect(self._on_folder_preview_ready)

        self.search_mgr = SearchManager(
            self.config_mgr.cache_dir,
            self,
            load_on_init=(not self._launched_as_picker and not self._launched_as_mediahub),
        )
        self.search_mgr.searchResultsReady.connect(self._on_search_results_ready)

        self.load_directory(self._current_path)

        if not self._launched_as_picker:
            self._refresh_cache_size_async()
        if not self._launched_as_picker and not self._launched_as_mediahub:
            QTimer.singleShot(8000, lambda: self._run_bg_task(self.config_mgr.clean_cache))
            QTimer.singleShot(5000, lambda: QThreadPool.globalInstance().start(lambda: self.search_mgr.build_incremental_index(self._get_indexable_roots())))

    @Property(float, notify=scaleFactorChanged)
    def uiScaleFactor(self) -> float:
        return float(self.config_mgr.get("scale_factor", 1.35) or 1.35)

    @Slot(float)
    def setUiScaleFactor(self, val: float):
        clamped = round(min(2.2, max(0.85, float(val))), 2)
        self.config_mgr.set("scale_factor", clamped)
        self.scaleFactorChanged.emit()

    @Property(float, notify=scrollSpeedChanged)
    def scrollSpeedMultiplier(self) -> float:
        return float(self.config_mgr.get("scroll_speed_multiplier", 1.25) or 1.25)

    @Slot(float)
    def setScrollSpeedMultiplier(self, val: float):
        clamped = round(min(4.0, max(0.3, float(val))), 2)
        self.config_mgr.set("scroll_speed_multiplier", clamped)
        self.scrollSpeedChanged.emit()

    @Property(bool, notify=sessionConfigChanged)
    def keepAliveInBackground(self) -> bool:
        return bool(self.config_mgr.get("keep_alive_in_background", True))

    @Slot(bool)
    def setKeepAliveInBackground(self, enabled: bool):
        self.config_mgr.set("keep_alive_in_background", bool(enabled))
        self.sessionConfigChanged.emit()

    def emitToastFiltered(self, msg: str, category: str = "general"):
        ncfg = self.airing_tracker.get_notification_config()
        if not ncfg.get("master_enabled", True) or not ncfg.get("in_app_toasts_enabled", True):
            return
        if category == "file_ops" and not ncfg.get("toast_file_ops", True):
            return
        if category == "archive" and not ncfg.get("toast_archive_ops", True):
            return
        if category == "jellyfin" and not ncfg.get("toast_jellyfin_sync", True):
            return
        if category == "clipboard" and not ncfg.get("toast_clipboard", True):
            return
        self.toastMessage.emit(msg)

    @Property(str, notify=mediaHubConfigChanged)
    def mediaHubTheme(self) -> str:
        return str(self.config_mgr.get("media_hub_theme", "obsidian") or "obsidian")

    @Slot(str)
    def setMediaHubTheme(self, theme_id: str):
        valid_themes = ("obsidian", "oled", "crimson", "violet", "emerald", "ocean", "match_app")
        clean_id = str(theme_id or "obsidian").strip().lower()
        if clean_id not in valid_themes:
            clean_id = "obsidian"
        if self.config_mgr.get("media_hub_theme") != clean_id:
            self.config_mgr.set("media_hub_theme", clean_id)
            self.mediaHubConfigChanged.emit()
            self.toastMessage.emit(f"🎨 Media Hub theme set to '{clean_id.replace('_', ' ').title()}'")

    @Property(float, notify=mediaHubConfigChanged)
    def mediaHubScaleFactor(self) -> float:
        return float(self.config_mgr.get("media_hub_scale_factor", 1.35) or 1.35)

    @Slot(float)
    def setMediaHubScaleFactor(self, val: float):
        clamped = round(min(2.2, max(0.80, float(val))), 2)
        if self.config_mgr.get("media_hub_scale_factor") != clamped:
            self.config_mgr.set("media_hub_scale_factor", clamped)
            self.mediaHubConfigChanged.emit()

    @Property(bool, notify=mediaHubConfigChanged)
    def mediaHubTransparentBlur(self) -> bool:
        return bool(self.config_mgr.get("media_hub_transparent_blur", False))

    @Slot(bool)
    def setMediaHubTransparentBlur(self, enabled: bool):
        if bool(self.config_mgr.get("media_hub_transparent_blur", False)) != bool(enabled):
            self.config_mgr.set("media_hub_transparent_blur", bool(enabled))
            self.mediaHubConfigChanged.emit()

    @Property(bool, notify=mediaHubConfigChanged)
    def mediaHub3dCards(self) -> bool:
        return bool(self.config_mgr.get("media_hub_3d_cards", True))

    @Slot(bool)
    def setMediaHub3dCards(self, enabled: bool):
        if bool(self.config_mgr.get("media_hub_3d_cards", True)) != bool(enabled):
            self.config_mgr.set("media_hub_3d_cards", bool(enabled))
            self.mediaHubConfigChanged.emit()

    @Property(bool, notify=mediaHubConfigChanged)
    def mediaHubHomeBackdrop(self) -> bool:
        return bool(self.config_mgr.get("media_hub_home_backdrop", True))

    @Slot(bool)
    def setMediaHubHomeBackdrop(self, enabled: bool):
        if bool(self.config_mgr.get("media_hub_home_backdrop", True)) != bool(enabled):
            self.config_mgr.set("media_hub_home_backdrop", bool(enabled))
            self.mediaHubConfigChanged.emit()

    @Property(bool, notify=mediaHubConfigChanged)
    def showMangaInMediaHub(self) -> bool:
        return bool(self.config_mgr.get("show_manga_in_media_hub", True))

    @Slot(bool)
    def setShowMangaInMediaHub(self, enabled: bool):
        if bool(self.config_mgr.get("show_manga_in_media_hub", True)) != bool(enabled):
            self.config_mgr.set("show_manga_in_media_hub", bool(enabled))
            self.mediaHubConfigChanged.emit()
            if str(self._current_path) == "mediahub://":
                self.refreshMediaHub(force_poster_sync=False)

    @Property(str, notify=mediaHubDataChanged)
    def lastWatchedBackdrop(self) -> str:
        best_path = ""
        best_ts = -1.0
        for fpath, pdata in list(self.config_mgr._progress.items()):
            if not isinstance(pdata, dict) or not os.path.exists(fpath):
                continue
            ts = float(pdata.get("updated_at", 0.0) or 0.0)
            if ts > best_ts and (float(pdata.get("position", 0.0) or 0.0) > 5.0 or pdata.get("watched", False)):
                best_ts = ts
                best_path = os.path.abspath(fpath)

        if not best_path and self._media_hub_sections:
            for sec in self._media_hub_sections:
                if sec.get("id") in ("continue_watching", "next_up", "recently_added") and sec.get("items"):
                    best_path = str(sec["items"][0].get("path") or "")
                    break

        if not best_path:
            return ""

        p_obj = Path(best_path)
        candidates = [best_path]
        if p_obj.is_file():
            candidates.append(str(p_obj.parent))
            if self.jf_bridge.is_season_folder_name(p_obj.parent.name):
                candidates.append(str(p_obj.parent.parent))

        for c_path in candidates:
            jf_meta = self.jf_bridge.get_cached_item(c_path) or {}
            bd = str(jf_meta.get("backdrop") or "")
            if bd and os.path.exists(bd):
                return bd
            if self.jf_bridge.is_enabled and jf_meta.get("item_id"):
                dl_bd = self.jf_bridge._ensure_backdrop_cached(
                    str(jf_meta["item_id"]),
                    fallback_series_id=str(jf_meta.get("SeriesId") or "")
                )
                if dl_bd and os.path.exists(dl_bd):
                    jf_meta["backdrop"] = dl_bd
                    self.jf_bridge._path_map[os.path.abspath(c_path)] = jf_meta
                    return dl_bd

        for c_path in candidates:
            jf_meta = self.jf_bridge.get_cached_item(c_path) or {}
            pst = str(jf_meta.get("poster") or "")
            if pst and os.path.exists(pst):
                return pst
            if os.path.isdir(c_path):
                cand_pst = self._resolve_folder_poster_candidate(c_path)
                if cand_pst and os.path.exists(cand_pst):
                    return cand_pst

        thumb = self.thumb_mgr.get_existing_thumbnail(best_path)
        if thumb and os.path.exists(thumb):
            return thumb
        return ""

    @Property(str, notify=themeColorChanged)
    def accentColor(self) -> str:
        return str(self.config_mgr.get("accent_color", "#0078d4") or "#0078d4")

    @Property(str, notify=themeColorChanged)
    def accentHoverColor(self) -> str:
        c = QColor(self.accentColor)
        if c.isValid():
            return c.lighter(118).name()
        return "#1a88e0"

    @Property(list, notify=themeColorChanged)
    def recentAccentColors(self) -> list:
        raw = self.config_mgr.get("recent_accent_colors", [])
        if not isinstance(raw, list) or not raw:
            return ["#0078d4", "#8b5cf6", "#10b981", "#f59e0b", "#ec4899"]
        return [str(x) for x in raw[:5] if str(x).startswith("#")]

    @Slot(str)
    def setAccentColor(self, hex_color: str):
        clean = str(hex_color or "").strip()
        if not clean.startswith("#"):
            clean = "#" + clean
        c = QColor(clean)
        if not c.isValid():
            self.toastMessage.emit("⚠️ Invalid color code")
            return
        norm_hex = c.name().lower()
        self.config_mgr.set("accent_color", norm_hex)

        recent = [x.lower() for x in self.recentAccentColors if x.lower() != norm_hex]
        recent.insert(0, norm_hex)
        self.config_mgr.set("recent_accent_colors", recent[:5])
        self.themeColorChanged.emit()

    @Slot(list, bool)
    def handleExternalIpcRequest(self, paths_list: list, select_mode: bool = False):
        # Always wake up, unhide, and focus the application window when a new launch request arrives!
        self.windowActivationRequested.emit()
        if not paths_list:
            return
        first_p = paths_list[0]
        if select_mode and os.path.exists(first_p):
            norm_first = os.path.abspath(first_p).rstrip(os.sep) or os.sep
            parent_d = os.path.dirname(norm_first) or os.sep
            if os.path.abspath(str(self._current_path)) == os.path.abspath(parent_d):
                self.selectMultiplePaths(paths_list)
            else:
                self.addTab(parent_d)
                self.selectMultiplePaths(paths_list)
            return
        for p in paths_list:
            if not p:
                continue
            if os.path.isdir(p) or p in ("recent://", "trash://", "favorites://", "mediahub://") or p.startswith("analyzer://"):
                self.addTab(p)
            elif os.path.exists(p):
                parent_d = os.path.dirname(p)
                self.addTab(parent_d)
                self.selectMultiplePaths([p])

    @Slot()
    def quitApplicationCompletely(self):
        self.shutdownCleanup()
        try:
            self.thread_pool.clear()
            self.dir_pool.clear()
        except Exception:
            pass
        QGuiApplication.quit()
        os._exit(0)

    def _on_mounts_changed(self, _path: str = ""):
        self._last_drives_ts = 0.0
        self.sidebarUpdated.emit()

    def _on_episode_quick_details_ready(self, file_path: str, dur_str: str, size_str: str, has_ar: bool):
        self._probing_ep_details.discard(file_path)
        self._ep_quick_details_cache[file_path] = {
            "duration_str": dur_str,
            "size_str": size_str,
            "has_arabic_sub": has_ar,
            "sub_tag": "ar" if has_ar else ""
        }
        self.file_model.update_episode_quick_details(file_path, dur_str, size_str, has_ar)
        if self._selected_item.get("path") == file_path and self._selected_item.get("is_manga"):
            updated = dict(self._selected_item)
            if dur_str:
                updated["manga_pages"] = dur_str
            if size_str and not updated.get("size"):
                updated["size"] = size_str
            self._selected_item = updated
            self.selectedItemChanged.emit()

    @Slot(str)
    def requestEpisodeDetailedInfoAsync(self, file_path_str: str):
        if not file_path_str or file_path_str in self._probing_ep_details:
            return
        if file_path_str in self._ep_quick_details_cache:
            c = self._ep_quick_details_cache[file_path_str]
            self.file_model.update_episode_quick_details(file_path_str, c["duration_str"], c["size_str"], c["has_arabic_sub"])
            return
        self._probing_ep_details.add(file_path_str)

        def _probe_worker():
            if not os.path.isfile(file_path_str):
                self.signals.episodeQuickDetailsReady.emit(file_path_str, "", "", False)
                return
            p_obj = Path(file_path_str)
            ext_low = p_obj.suffix.lower()
            p_info = self.config_mgr.get_media_progress(file_path_str)

            # Fast manga page-count path (never call ffprobe on CBZ/PDF)
            if ext_low in MANGA_EXTS:
                total_pages = int(p_info.get("total_pages") or p_info.get("duration") or 0)
                if total_pages <= 0:
                    if ext_low == ".cbz":
                        try:
                            import zipfile
                            with zipfile.ZipFile(file_path_str, "r") as zf:
                                total_pages = sum(
                                    1 for n in zf.namelist()
                                    if not n.endswith("/")
                                    and "__MACOSX" not in n
                                    and not os.path.basename(n).startswith(".")
                                    and os.path.splitext(n)[1].lower() in IMAGE_EXTS
                                )
                        except Exception:
                            total_pages = 0
                    elif ext_low == ".pdf" and shutil.which("pdfinfo"):
                        try:
                            with self._ffprobe_sem:
                                pr = subprocess.run(["pdfinfo", file_path_str], capture_output=True, text=True, timeout=1.5)
                            if pr.returncode == 0:
                                for ln in pr.stdout.splitlines():
                                    if ln.startswith("Pages:"):
                                        total_pages = int(ln.split(":", 1)[1].strip())
                                        break
                        except Exception:
                            total_pages = 0
                dur_str = f"{total_pages} pages" if total_pages > 0 else ("CBZ" if ext_low == ".cbz" else "PDF")
                size_str = ""
                try:
                    size_str = self._format_size(os.path.getsize(file_path_str))
                except OSError:
                    pass
                self.signals.episodeQuickDetailsReady.emit(file_path_str, dur_str, size_str, False)
                return

            dur = float(p_info.get("duration", 0.0) or 0.0)
            has_ar = False

            matching_exts = find_matching_external_subs_for_video(file_path_str)
            if matching_exts and any(any(k in Path(x).stem.lower() for k in (".ar", "_ar", "-ar", "arabic", "ara")) for x in matching_exts):
                has_ar = True

            if (dur <= 0 or not has_ar) and shutil.which("ffprobe"):
                try:
                    cmd = [
                        "ffprobe", "-v", "quiet",
                        "-show_entries", "format=duration:stream=codec_type:stream_tags=language,title",
                        "-of", "json", file_path_str
                    ]
                    with self._ffprobe_sem:
                        res = subprocess.run(cmd, capture_output=True, text=True, timeout=1.5)
                    if res.returncode == 0 and res.stdout:
                        data = json.loads(res.stdout)
                        if dur <= 0:
                            raw_d = (data.get("format") or {}).get("duration")
                            if raw_d:
                                dur = float(raw_d)
                                self._last_internal_progress_ts = time.time()
                                self.config_mgr.set_media_progress(file_path_str, float(p_info.get("position", 0.0) or 0.0), dur)
                        if not has_ar:
                            for st in data.get("streams", []):
                                if st.get("codec_type") == "subtitle":
                                    tags = st.get("tags") or {}
                                    lang = _normalize_short_lang(tags.get("language") or "", tags.get("title") or "")
                                    if lang == "ar":
                                        has_ar = True
                                        break
                except Exception:
                    pass

            mins, secs = divmod(int(dur), 60)
            hrs, mins = divmod(mins, 60)
            dur_str = f"{hrs}h {mins:02d}m" if hrs > 0 else (f"{mins}m {secs:02d}s" if mins > 0 else (f"{secs}s" if secs > 0 else ""))
            size_str = ""
            try:
                size_str = self._format_size(os.path.getsize(file_path_str))
            except OSError:
                pass
            self.signals.episodeQuickDetailsReady.emit(file_path_str, dur_str, size_str, has_ar)

        self._run_bg_task(_probe_worker)

    @Slot(str, result=dict)
    def getEpisodeDetailedInfo(self, file_path_str: str) -> dict:
        """Non-blocking instant return from cache; schedules background ffprobe if needed."""
        if not file_path_str:
            return {"duration_str": "", "size_str": "", "has_arabic_sub": False, "sub_tag": ""}
        if file_path_str in self._ep_quick_details_cache:
            return self._ep_quick_details_cache[file_path_str]
        self.requestEpisodeDetailedInfoAsync(file_path_str)
        return {"duration_str": "", "size_str": "", "has_arabic_sub": False, "sub_tag": ""}

    def _on_folder_media_summary_ready(self, folder_path: str, summary: dict):
        self._probing_folder_summaries.discard(folder_path)
        self._folder_summary_cache[folder_path] = summary
        self._folder_summary_ts[folder_path] = time.time()
        self.folderMediaSummaryChanged.emit(folder_path, summary)

    def _resolve_folder_poster_candidate(self, target_dir_abs: str) -> str:
        if self._get_media_library_mode(target_dir_abs) == "manga" or self.isMangaWorkFolder(target_dir_abs):
            mp = self._resolve_manga_poster_candidate(target_dir_abs)
            if mp:
                return mp

        jf_meta = self.jf_bridge.get_cached_item(target_dir_abs) or {}
        p_cand = jf_meta.get("poster", "")

        # Fallback 1: If current folder is Season subfolder, check parent series
        if not p_cand and self.jf_bridge.is_season_folder_name(Path(target_dir_abs).name):
            parent_dir = str(Path(target_dir_abs).parent)
            parent_meta = self.jf_bridge.get_cached_item(parent_dir) or {}
            p_cand = parent_meta.get("poster", "")

        # Fallback 2: Airing Tracker cached poster
        if not p_cand:
            links_map = dict(self.config_mgr.get("airing_links", {}) or {})
            for aid_str, l_path in links_map.items():
                if l_path:
                    abs_l = os.path.abspath(l_path)
                    if abs_l == target_dir_abs or target_dir_abs.startswith(abs_l.rstrip(os.sep) + os.sep) or abs_l.startswith(target_dir_abs.rstrip(os.sep) + os.sep):
                        p_air = self.airing_tracker.get_cached_poster_path(str(aid_str))
                        if p_air and os.path.exists(p_air):
                            p_cand = p_air
                            break

        # Fallback 3: Local artwork on disk (poster, cover, folder)
        if not p_cand and os.path.isdir(target_dir_abs):
            search_dirs = [target_dir_abs]
            if self.jf_bridge.is_season_folder_name(Path(target_dir_abs).name):
                search_dirs.append(str(Path(target_dir_abs).parent))
            for s_dir in search_dirs:
                for img_name in ("poster.jpg", "poster.png", "cover.jpg", "cover.png", "folder.jpg", "folder.png"):
                    fp = os.path.join(s_dir, img_name)
                    if os.path.isfile(fp):
                        p_cand = fp
                        break
                if p_cand:
                    break
        return p_cand

    @Slot(str, result=dict)
    def getMovieWorkSummary(self, movie_file_path: str) -> dict:
        """Builds rich metadata for the dedicated Movie Work Page in Media Hub (--mh)."""
        target = os.path.abspath(movie_file_path) if movie_file_path else ""
        if not target or not os.path.isfile(target):
            return {}
        p_obj = Path(target)
        jf_meta = self.jf_bridge.get_cached_item(target) or {}
        if not jf_meta and self.jf_bridge.is_enabled:
            try:
                self.jf_bridge.sync_directory_items_sync(
                    str(p_obj.parent),
                    [{"path": target, "name": p_obj.name, "is_dir": False, "is_movie_item": True}]
                )
                jf_meta = self.jf_bridge.get_cached_item(target) or {}
            except Exception:
                pass

        poster = jf_meta.get("poster", "")
        if not poster:
            poster = self._resolve_folder_poster_candidate(str(p_obj.parent))
        thumb = self.thumb_mgr.get_existing_thumbnail(target)
        if not thumb:
            self.thumb_mgr.request_thumbnail(target, is_high_priority=True)

        p_info = self.config_mgr.get_media_progress(target)
        pos = float(p_info.get("position", 0.0) or 0.0)
        dur = float(p_info.get("duration", 0.0) or 0.0)
        if dur <= 0 and jf_meta.get("duration", 0.0) > 0:
            dur = float(jf_meta["duration"])
        prog = float(p_info.get("progress", 0.0) or 0.0)
        watched = bool(p_info.get("watched", False))

        tot_mins = int(dur // 60)
        hrs, mins = divmod(tot_mins, 60)
        dur_str = f"{hrs}h {mins:02d}m" if hrs > 0 else (f"{mins}m" if mins > 0 else "Movie")

        res_mins, res_secs = divmod(int(pos), 60)
        res_hrs, res_mins = divmod(res_mins, 60)
        time_str = f"{res_hrs}:{res_mins:02d}:{res_secs:02d}" if res_hrs > 0 else f"{res_mins:02d}:{res_secs:02d}"

        size_str = "-"
        is_hdr = False
        try:
            st = p_obj.stat()
            size_str = self._format_size(st.st_size)
            c_hdr = self.config_mgr.get_cached_hdr(target, st.st_mtime)
            if c_hdr is not None:
                is_hdr = bool(c_hdr)
        except OSError:
            pass

        mi = self._media_info_cache.get(target, {})
        if not mi:
            task = MediaInfoTask(target, p_info.get("ext_sub", ""), self.signals)
            self.thread_pool.start(task)

        backdrop = jf_meta.get("backdrop", "")
        if not backdrop and self.jf_bridge.is_enabled:
            item_id = jf_meta.get("item_id", "")
            if item_id:
                backdrop = self.jf_bridge._ensure_backdrop_cached(item_id)
        if not backdrop:
            backdrop = poster

        if not backdrop and self.jf_bridge.is_enabled:
            item_id = jf_meta.get("item_id", "")
            if item_id:
                backdrop = self.jf_bridge._ensure_backdrop_cached(item_id)
        if not backdrop:
            backdrop = poster

        return {
            "title": jf_meta.get("title") or p_obj.stem,
            "filename": p_obj.name,
            "path": target,
            "parent_dir": str(p_obj.parent),
            "poster": poster,
            "backdrop": backdrop,
            "thumb": thumb,
            "year": str(jf_meta.get("year") or ""),
            "rating": str(jf_meta.get("rating") or ""),
            "overview": jf_meta.get("overview") or "Direct local movie file ready for playback in MPV.",
            "size": size_str,
            "duration_str": dur_str,
            "progress": round(prog, 4),
            "watched": watched,
            "is_resumable": pos > 10.0 and not watched,
            "resume_time_str": time_str if pos > 10.0 else "",
            "is_hdr": is_hdr,
            "resolution": mi.get("resolution", ""),
            "codec": mi.get("codec", ""),
            "bit_depth": mi.get("bit_depth", ""),
            "audio_codec": mi.get("audio_codec", ""),
            "audio_langs": mi.get("audio_langs", []),
            "sub_langs": mi.get("sub_langs", [])
        }

    @Slot(str, result=dict)
    def getFolderMediaSummary(self, folder_path_str: str) -> dict:
        """Returns cached/fast summary immediately on GUI thread and refines total duration asynchronously."""
        target_dir = os.path.abspath(folder_path_str) if folder_path_str else ""
        if not target_dir or not os.path.isdir(target_dir):
            return {}

        is_manga_dir = (self._get_media_library_mode(target_dir) == "manga" or self.isMangaWorkFolder(target_dir))
        if is_manga_dir:
            resolved_poster = self._resolve_manga_poster_candidate(target_dir)
            resume_ep_path = self._find_resume_episode_in_folder(target_dir)
            resume_info = {}
            if resume_ep_path and os.path.exists(resume_ep_path):
                p_inf = self.config_mgr.get_media_progress(resume_ep_path)
                pos = float(p_inf.get("position", 0.0) or 0.0)
                dur = float(p_inf.get("total_pages") or p_inf.get("duration") or 0.0)
                ratio = min(1.0, max(0.0, pos / dur)) if dur > 0 else 0.0
                ch_badge, _ = self._parse_chapter_info(Path(resume_ep_path).name)
                cur_pg = int(p_inf.get("page", max(0, int(pos) - 1))) + 1 if dur > 0 else int(pos)
                time_s = f"P.{cur_pg}/{int(dur)}" if (pos > 0 and dur > 0) else (f"P.{cur_pg}" if pos > 0 else "")
                resume_info = {
                    "path": resume_ep_path,
                    "name": Path(resume_ep_path).name,
                    "ep_num": ch_badge.replace("Ch ", "").replace("#", "") or "1",
                    "position": pos,
                    "duration": dur,
                    "time_str": time_s,
                    "ratio": ratio,
                    "is_resumable": pos > 0 and not p_inf.get("watched", False),
                }

            def _manga_summary_worker():
                try:
                    total_bytes = 0
                    chapter_count = 0
                    read_count = 0
                    try:
                        with os.scandir(target_dir) as it:
                            for e in it:
                                if e.is_file() and not e.name.startswith(".") and Path(e.name).suffix.lower() in MANGA_EXTS:
                                    chapter_count += 1
                                    try:
                                        total_bytes += e.stat().st_size
                                    except OSError:
                                        pass
                                    pi = self.config_mgr.get_media_progress(e.path)
                                    if bool(pi.get("watched", False)):
                                        read_count += 1
                    except OSError:
                        pass
                    poster_now = self._resolve_manga_poster_candidate(target_dir)
                    res_summary = {
                        "title": Path(target_dir).name,
                        "path": target_dir,
                        "episode_count": chapter_count,
                        "read_count": read_count,
                        "season_count": 0,
                        "has_seasons": False,
                        "total_size": self._format_size(total_bytes),
                        "total_duration": f"{read_count}/{chapter_count} read" if chapter_count > 0 else "0 read",
                        "year": "",
                        "rating": "",
                        "overview": "Local manga series — reading progress synced automatically with AetherView.",
                        "poster": poster_now,
                        "backdrop": poster_now,
                        "resume": resume_info,
                        "is_airing": False,
                        "is_manga": True,
                        "total_airing_eps": "",
                    }
                    self.signals.folderMediaSummaryReady.emit(target_dir, res_summary)
                finally:
                    self._probing_folder_summaries.discard(target_dir)

            cache_age = time.time() - self._folder_summary_ts.get(target_dir, 0.0)
            if target_dir in self._folder_summary_cache and cache_age < 15.0:
                cached = dict(self._folder_summary_cache[target_dir])
                cached["resume"] = resume_info
                cached["is_manga"] = True
                if resolved_poster:
                    cached["poster"] = resolved_poster
                    cached["backdrop"] = resolved_poster
                return cached

            if target_dir not in self._probing_folder_summaries:
                self._probing_folder_summaries.add(target_dir)
                self._run_bg_task(_manga_summary_worker)
            if target_dir in self._folder_summary_cache:
                cached = dict(self._folder_summary_cache[target_dir])
                cached["resume"] = resume_info
                cached["is_manga"] = True
                if resolved_poster:
                    cached["poster"] = resolved_poster
                    cached["backdrop"] = resolved_poster
                return cached
            return {
                "title": Path(target_dir).name,
                "path": target_dir,
                "episode_count": 0,
                "read_count": 0,
                "season_count": 0,
                "has_seasons": False,
                "total_size": "Calculating...",
                "total_duration": "…",
                "year": "",
                "rating": "",
                "overview": "Local manga series — reading progress synced automatically with AetherView.",
                "poster": resolved_poster,
                "backdrop": resolved_poster,
                "resume": resume_info,
                "is_airing": False,
                "is_manga": True,
                "total_airing_eps": "",
            }

        jf_meta = self.jf_bridge.get_cached_item(target_dir) or {}
        is_season = self.jf_bridge.is_season_folder_name(Path(target_dir).name)
        parent_meta = self.jf_bridge.get_cached_item(str(Path(target_dir).parent)) if is_season else {}

        resolved_poster = self._resolve_folder_poster_candidate(target_dir)
        resume_ep_path = self._find_resume_episode_in_folder(target_dir)
        resume_info = {}
        if resume_ep_path and os.path.exists(resume_ep_path):
            p_inf = self.config_mgr.get_media_progress(resume_ep_path)
            pos = float(p_inf.get("position", 0.0) or 0.0)
            dur = float(p_inf.get("duration", 0.0) or 0.0)
            ratio = min(1.0, max(0.0, pos / dur)) if dur > 0 else 0.0
            badge, ep_v = self._parse_episode_info(Path(resume_ep_path).name)
            mins, secs = divmod(int(pos), 60)
            resume_info = {
                "path": resume_ep_path,
                "name": Path(resume_ep_path).name,
                "ep_num": str(int(ep_v)) if (ep_v is not None and float(ep_v).is_integer()) else (badge or "1"),
                "position": pos,
                "duration": dur,
                "time_str": f"{mins:02d}:{secs:02d}" if pos > 5.0 else "",
                "ratio": ratio,
                "is_resumable": pos > 5.0 and not p_inf.get("watched", False)
            }

        def _summary_worker():
            total_bytes = 0
            total_duration = 0.0
            episode_count = 0
            season_count = 0
            has_seasons = False

            try:
                # Detect sub-season structure
                with os.scandir(target_dir) as top_it:
                    for te in top_it:
                        if te.is_dir() and not te.name.startswith("."):
                            if self.jf_bridge.is_season_folder_name(te.name):
                                season_count += 1
                                has_seasons = True

                for root_d, _, files in os.walk(target_dir):
                    for f in files:
                        if Path(f).suffix.lower() in VIDEO_EXTS and not f.startswith("."):
                            episode_count += 1
                            fp = os.path.join(root_d, f)
                            try:
                                total_bytes += os.path.getsize(fp)
                            except OSError:
                                pass
                            p_info = self.config_mgr.get_media_progress(fp)
                            dur = float(p_info.get("duration", 0.0) or 0.0)
                            total_duration += dur
            except Exception:
                pass

            tot_mins = int(total_duration // 60)
            tot_hrs, rem_mins = divmod(tot_mins, 60)
            dur_str = f"{tot_hrs}h {rem_mins}m" if tot_hrs > 0 else (f"{rem_mins}m" if rem_mins > 0 else "-")

            disp_title = jf_meta.get("title")
            if not disp_title:
                if is_season and parent_meta.get("title"):
                    disp_title = f"{parent_meta.get('title')} — {Path(target_dir).name}"
                else:
                    disp_title = Path(target_dir).name

            disp_overview = jf_meta.get("overview") or parent_meta.get("overview") or ""

            series_id = jf_meta.get("item_id", "") or parent_meta.get("item_id", "")
            backdrop = jf_meta.get("backdrop", "") or parent_meta.get("backdrop", "")
            if not backdrop and series_id and self.jf_bridge.is_enabled:
                backdrop = self.jf_bridge._ensure_backdrop_cached(series_id)
            if not backdrop:
                backdrop = resolved_poster

            is_airing_show = False
            total_airing_eps_str = ""
            airing_aid = self._find_airing_id_for_folder(target_dir)
            if airing_aid:
                schedules = self.airing_tracker._load_json(self.airing_tracker.schedules_file)
                sched = schedules.get(airing_aid, {})
                if isinstance(sched, dict) and sched.get("status") == "currently_airing":
                    is_airing_show = True
                    tot_ep_raw = sched.get("total_eps")
                    if not tot_ep_raw:
                        cache_u = self.airing_tracker._load_json(self.airing_tracker.cache_file).get(self.airing_tracker.mal_username, {})
                        tot_ep_raw = (cache_u.get(airing_aid) or {}).get("total_episodes")
                    total_airing_eps_str = str(int(tot_ep_raw)) if (tot_ep_raw and int(tot_ep_raw) > 0) else "Unknown"

            res_summary = {
                "title": disp_title,
                "path": target_dir,
                "episode_count": episode_count,
                "season_count": season_count,
                "has_seasons": has_seasons,
                "total_size": self._format_size(total_bytes),
                "total_duration": dur_str,
                "year": str(jf_meta.get("year", "")) if jf_meta.get("year") else (str(parent_meta.get("year", "")) if parent_meta.get("year") else ""),
                "rating": str(jf_meta.get("rating", "")) if jf_meta.get("rating") else (str(parent_meta.get("rating", "")) if parent_meta.get("rating") else ""),
                "overview": disp_overview,
                "poster": resolved_poster,
                "backdrop": backdrop,
                "resume": resume_info,
                "is_airing": is_airing_show,
                "total_airing_eps": total_airing_eps_str
            }
            self.signals.folderMediaSummaryReady.emit(target_dir, res_summary)

        def _summary_worker_guarded():
            try:
                _summary_worker()
            finally:
                self._probing_folder_summaries.discard(target_dir)

        cache_age = time.time() - self._folder_summary_ts.get(target_dir, 0.0)
        if target_dir in self._folder_summary_cache and cache_age < 15.0:
            cached = dict(self._folder_summary_cache[target_dir])
            cached["resume"] = resume_info
            if resolved_poster and not cached.get("poster"):
                cached["poster"] = resolved_poster
            return cached

        if target_dir not in self._probing_folder_summaries:
            self._probing_folder_summaries.add(target_dir)
            self._run_bg_task(_summary_worker_guarded)

        if target_dir in self._folder_summary_cache:
            cached = dict(self._folder_summary_cache[target_dir])
            cached["resume"] = resume_info
            if resolved_poster and not cached.get("poster"):
                cached["poster"] = resolved_poster
            return cached

        default_title = jf_meta.get("title")
        if not default_title:
            default_title = f"{parent_meta.get('title')} — {Path(target_dir).name}" if (is_season and parent_meta.get("title")) else Path(target_dir).name

        return {
            "title": default_title,
            "path": target_dir,
            "episode_count": 0,
            "season_count": 0,
            "has_seasons": False,
            "total_size": "Calculating...",
            "total_duration": "…",
            "year": str(jf_meta.get("year", "")) if jf_meta.get("year") else "",
            "rating": str(jf_meta.get("rating", "")) if jf_meta.get("rating") else "",
            "overview": jf_meta.get("overview") or parent_meta.get("overview") or "",
            "poster": resolved_poster,
            "resume": resume_info,
            "is_airing": False,
            "total_airing_eps": ""
        }

    @Slot(str, result=dict)
    def getItemProperties(self, file_path_str: str) -> dict:
        target = file_path_str.strip() if file_path_str else str(self._current_path)
        if target.startswith("analyzer://"):
            target = target[11:]
        if not target or target in ("recent://", "trash://", "favorites://", "mediahub://") or not os.path.exists(target):
            return {}
        try:
            p = Path(target)
            st = p.lstat()
            is_link = stat_mod.S_ISLNK(st.st_mode)
            real_st = p.stat() if p.exists() else st
            is_dir = stat_mod.S_ISDIR(real_st.st_mode)
            mode_bits = real_st.st_mode & 0o777
            try:
                owner_name = pwd.getpwuid(real_st.st_uid).pw_name
            except Exception:
                owner_name = str(real_st.st_uid)
            try:
                group_name = grp.getgrgid(real_st.st_gid).gr_name
            except Exception:
                group_name = str(real_st.st_gid)

            icon, ftype = self._determine_icon_and_type(p, is_dir)
            if is_dir:
                cached_sz = self._folder_size_cache.get(str(p))
                size_str = self._format_size(cached_sz) if cached_sz is not None else "Folder"
            else:
                size_str = self._format_size(max(0, int(real_st.st_size)))

            ctime = getattr(real_st, "st_birthtime", real_st.st_ctime)
            return {
                "name": p.name or str(p),
                "path": os.path.abspath(str(p)),
                "parent_dir": str(p.parent),
                "is_dir": is_dir,
                "is_symlink": is_link,
                "symlink_target": os.readlink(str(p)) if is_link else "",
                "icon": icon,
                "type": ftype,
                "size": size_str,
                "raw_size": int(real_st.st_size) if not is_dir else int(self._folder_size_cache.get(str(p), 0)),
                "modified": datetime.fromtimestamp(real_st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                "created": datetime.fromtimestamp(ctime).strftime("%Y-%m-%d %H:%M:%S"),
                "accessed": datetime.fromtimestamp(real_st.st_atime).strftime("%Y-%m-%d %H:%M:%S"),
                "owner": owner_name,
                "group": group_name,
                "octal": f"0{oct(mode_bits)[2:].zfill(3)}",
                "u_r": bool(mode_bits & stat_mod.S_IRUSR),
                "u_w": bool(mode_bits & stat_mod.S_IWUSR),
                "u_x": bool(mode_bits & stat_mod.S_IXUSR),
                "g_r": bool(mode_bits & stat_mod.S_IRGRP),
                "g_w": bool(mode_bits & stat_mod.S_IWGRP),
                "g_x": bool(mode_bits & stat_mod.S_IXGRP),
                "o_r": bool(mode_bits & stat_mod.S_IROTH),
                "o_w": bool(mode_bits & stat_mod.S_IWOTH),
                "o_x": bool(mode_bits & stat_mod.S_IXOTH),
            }
        except Exception:
            return {}

    @Slot(str)
    def calculateFileHashes(self, file_path_str: str):
        if not file_path_str or not os.path.isfile(file_path_str):
            return
        abs_p = os.path.abspath(file_path_str)

        def _hash_worker():
            try:
                if rust_bridge.HAS_RUST_CORE:
                    md5_hex, sha256_hex = rust_bridge.hash_file_md5_sha256(abs_p)
                    self.signals.fileHashesReady.emit(abs_p, {"md5": md5_hex, "sha256": sha256_hex})
                    return
                h_md5 = hashlib.md5()
                h_sha256 = hashlib.sha256()
                with open(abs_p, "rb") as f:
                    while True:
                        chunk = f.read(1024 * 1024)
                        if not chunk:
                            break
                        h_md5.update(chunk)
                        h_sha256.update(chunk)
                self.signals.fileHashesReady.emit(abs_p, {
                    "md5": h_md5.hexdigest(),
                    "sha256": h_sha256.hexdigest()
                })
            except Exception as e:
                self.signals.fileHashesReady.emit(abs_p, {
                    "md5": f"Error: {e}",
                    "sha256": ""
                })

        self._run_bg_task(_hash_worker)

    @staticmethod
    def _parse_anime_rename_metadata(filename: str) -> dict:
        stem = Path(filename).stem
        ext = Path(filename).suffix

        crc_match = re.search(r'\[([a-fA-F0-9]{8})\]', stem)
        crc = crc_match.group(1).upper() if crc_match else ""

        res_match = re.search(r'(?i)\b(2160p|1440p|1080p|720p|480p|360p|4k|8k|uhd|fhd|hd)\b', stem)
        resolution = res_match.group(1).upper() if res_match else ""

        src_match = re.search(r'(?i)\b(bluray|bdrip|bd|web-dl|webrip|web|hdtv|dvdrip|dvd)\b', stem)
        source = src_match.group(1).upper() if src_match else ""

        codec_match = re.search(r'(?i)\b(x265|x264|hevc|h\.?265|h\.?264|av1|vp9|10bit|8bit)\b', stem)
        codec = codec_match.group(1).upper() if codec_match else ""

        group_match = re.match(r'^\[([^\]]+)\]', stem)
        group = group_match.group(1).strip() if group_match else ""

        clean = stem
        if crc_match:
            clean = clean.replace(crc_match.group(0), "")
        clean = re.sub(r'(?i)\b(2160p|1080p|720p|480p|4k|x265|x264|hevc|av1|bluray|web-dl|webrip|10bit|dual\s?audio)\b', '', clean)

        ep_num = None
        m = re.search(r'(?i)(?:s\d{1,2})?[ex](\d{1,4})', clean)
        if m:
            ep_num = int(m.group(1))
        if ep_num is None:
            m = re.search(r'(?i)(?:episode|ep|حلقة)[\s_.-]*(\d{1,4})', clean)
            if m:
                ep_num = int(m.group(1))
        if ep_num is None:
            m = re.search(r'-\s*0*(\d{1,4})(?:v\d)?', clean)
            if m:
                ep_num = int(m.group(1))
        if ep_num is None:
            matches = re.findall(r'(?<!\d)0*(\d{1,4})(?!\d)', clean)
            if matches:
                ep_num = int(matches[-1])

        return {
            "ep": ep_num,
            "res": resolution,
            "source": source,
            "codec": codec,
            "crc": crc,
            "group": group,
            "stem": stem,
            "ext": ext
        }

    @Slot(list, str, str, int, bool, result=list)
    def previewBatchRename(self, paths_list: list, pattern: str, custom_title: str, season: int, strip_group: bool) -> list:
        valid_paths = [Path(p) for p in (paths_list or []) if p and os.path.exists(p)]
        if not valid_paths:
            return []

        def _nat_key(p_obj: Path):
            return [int(c) if c.isdigit() else c for c in re.split(r'(\d+)', p_obj.name.lower())]

        valid_paths.sort(key=_nat_key)
        pat = (pattern or "{title} S{season:02d}E{ep:02d}{ext}").strip()
        s_num = max(0, int(season))

        out = []
        for idx, p_obj in enumerate(valid_paths):
            raw_title = custom_title.strip() if custom_title and custom_title.strip() else p_obj.parent.name
            if strip_group:
                raw_title = re.sub(r'\[[^\]]*\]', '', raw_title).strip()
            meta = self._parse_anime_rename_metadata(p_obj.name)
            ep_val = meta["ep"] if meta["ep"] is not None else (idx + 1)
            ext = "" if p_obj.is_dir() else meta["ext"]

            mapping = {
                "{title}": str(raw_title),
                "{season}": str(s_num),
                "{season:02d}": f"{s_num:02d}",
                "{s}": str(s_num),
                "{s:02d}": f"{s_num:02d}",
                "{ep}": str(ep_val),
                "{ep:02d}": f"{ep_val:02d}",
                "{ep:03d}": f"{ep_val:03d}",
                "{resolution}": meta["res"],
                "{source}": meta["source"],
                "{codec}": meta["codec"],
                "{crc}": meta["crc"],
                "{orig}": meta["stem"],
                "{ext}": ext
            }
            new_name = pat
            for k, v in mapping.items():
                new_name = new_name.replace(k, str(v))
            new_name = re.sub(r'\s+', ' ', new_name).strip()
            new_name = new_name.replace(" [ ]", "").replace(" []", "").replace("()", "").strip()
            if ext and not new_name.endswith(ext):
                new_name += ext

            out.append({
                "orig_path": str(p_obj),
                "orig_name": p_obj.name,
                "new_name": new_name,
                "changed": new_name != p_obj.name
            })
        return out

    @Slot(list, result=int)
    def executeBatchRename(self, rename_items: list) -> int:
        success = 0
        new_paths = []
        for item in (rename_items or []):
            try:
                orig_p = Path(str(item.get("orig_path", "")))
                new_n = str(item.get("new_name", "")).strip()
                if not orig_p.exists() or not new_n or orig_p.name == new_n:
                    continue
                if "/" in new_n or "\\" in new_n or new_n in (".", ".."):
                    continue
                target_p = orig_p.with_name(new_n)
                if target_p.exists():
                    continue
                orig_p.rename(target_p)
                success += 1
                new_paths.append(os.path.abspath(str(target_p)))
            except Exception:
                pass
        if success > 0:
            self._pending_highlight_paths = new_paths
            self.toastMessage.emit(f"✔ Batch renamed {success} item(s)")
            self.refresh()
        return success

    @Slot(str, int, result=bool)
    def setItemPermissions(self, file_path_str: str, mode_int: int) -> bool:
        if not file_path_str or not os.path.exists(file_path_str):
            return False
        try:
            os.chmod(file_path_str, int(mode_int) & 0o777)
            self.toastMessage.emit(f"✔ Updated permissions to 0{oct(int(mode_int) & 0o777)[2:].zfill(3)}")
            self.refresh()
            return True
        except Exception as e:
            self.toastMessage.emit(f"⚠️ Failed to change permissions: {e}")
            return False

    @Property(QObject, constant=True)
    def picker(self):
        return self.picker_ctx

    @Property(str, notify=currentPathChanged)
    def currentPath(self):
        return str(self._current_path)

    @Property(str, constant=True)
    def trashPath(self):
        return "trash://"

    @Property(bool, notify=currentPathChanged)
    def isTrashView(self) -> bool:
        return str(self._current_path) == "trash://"

    @Property(bool, notify=currentPathChanged)
    def isStorageAnalyzerView(self) -> bool:
        return str(self._current_path).startswith("analyzer://")

    @Property(bool, notify=analyzerStateChanged)
    def isAnalyzingStorage(self) -> bool:
        return self._is_analyzing_storage

    @Property(str, notify=analyzerStateChanged)
    def analyzerTotalSize(self) -> str:
        return self._analyzer_total_size_str

    @Property(int, notify=analyzerStateChanged)
    def analyzerItemCount(self) -> int:
        return self._analyzer_item_count

    @Slot(str)
    def openStorageAnalyzer(self, target_dir: str = ""):
        raw = target_dir.strip() if target_dir else str(self._current_path)
        if raw.startswith("analyzer://"):
            raw = raw[11:]
        if not raw or raw in ("recent://", "trash://", "favorites://", "mediahub://"):
            raw = str(Path.home())
        norm = os.path.abspath(os.path.expanduser(raw))
        if not os.path.isdir(norm):
            norm = os.path.dirname(norm)
        self.addTab(f"analyzer://{norm}")

    @Property(str, notify=trashInfoChanged)
    def trashTotalSize(self) -> str:
        return self._trash_total_size_str

    @Property(int, notify=trashInfoChanged)
    def trashItemCount(self) -> int:
        return self._trash_item_count

    @Property(bool, notify=showHiddenChanged)
    def showHidden(self):
        return self._show_hidden

    @showHidden.setter
    def showHidden(self, val: bool):
        if self._show_hidden != val:
            self._show_hidden = bool(val)
            self.config_mgr.set("show_hidden", self._show_hidden)
            self.thumb_mgr.folder_cache.clear()
            self.thumb_mgr.requested_folders.clear()
            self.showHiddenChanged.emit()
            self.refresh()

    @Slot(bool)
    def setShowHidden(self, val: bool):
        self.showHidden = val

    @Property(bool, notify=swapMouseButtonsChanged)
    def swapMouseButtons(self):
        return self._swap_mouse_buttons

    @swapMouseButtons.setter
    def swapMouseButtons(self, val: bool):
        if self._swap_mouse_buttons != bool(val):
            self._swap_mouse_buttons = bool(val)
            self.config_mgr.set("swap_mouse_buttons", self._swap_mouse_buttons)
            self.swapMouseButtonsChanged.emit()

    @Slot(bool)
    def setSwapMouseButtons(self, val: bool):
        self.swapMouseButtons = val

    @Property(bool, notify=autoPlayHdrChanged)
    def autoPlayHdr(self):
        return self._auto_play_hdr

    @autoPlayHdr.setter
    def autoPlayHdr(self, val: bool):
        if self._auto_play_hdr != bool(val):
            self._auto_play_hdr = bool(val)
            self.config_mgr.set("auto_play_hdr", self._auto_play_hdr)
            self.autoPlayHdrChanged.emit()

    @Slot(bool)
    def setAutoPlayHdr(self, val: bool):
        self.autoPlayHdr = val

    @Property(bool, notify=mpvAutoFullscreenChanged)
    def mpvAutoFullscreen(self) -> bool:
        return self._mpv_auto_fullscreen

    @mpvAutoFullscreen.setter
    def mpvAutoFullscreen(self, val: bool):
        if self._mpv_auto_fullscreen != bool(val):
            self._mpv_auto_fullscreen = bool(val)
            self.config_mgr.set("mpv_auto_fullscreen", self._mpv_auto_fullscreen)
            self.mpvAutoFullscreenChanged.emit()

    @Slot(bool)
    def setMpvAutoFullscreen(self, val: bool):
        self.mpvAutoFullscreen = val

    @Property(bool, notify=isLoadingRecentChanged)
    def isLoadingRecent(self) -> bool:
        return self._is_loading_recent

    @Property(bool, notify=isLoadingDirectoryChanged)
    def isLoadingDirectory(self) -> bool:
        return self._is_loading_directory

    @Slot(result=list)
    def getRecentWatchedFolders(self) -> list:
        raw = self.config_mgr.get("recent_watched_folders", [])
        if not isinstance(raw, list):
            return []
        return [str(p) for p in raw if p and os.path.isdir(str(p))]

    @Slot(str)
    def addRecentWatchedFolder(self, folder_path: str):
        if not folder_path:
            return
        norm = os.path.abspath(os.path.expanduser(folder_path.strip()))
        if not os.path.isdir(norm):
            return
        current = self.getRecentWatchedFolders()
        if norm not in current:
            current.append(norm)
            self.config_mgr.set("recent_watched_folders", current)
            self.recentFoldersChanged.emit()
            if str(self._current_path) == "recent://":
                self.refresh()

    @Slot(str)
    def removeRecentWatchedFolder(self, folder_path: str):
        if not folder_path:
            return
        norm = os.path.abspath(os.path.expanduser(folder_path.strip()))
        current = [p for p in self.getRecentWatchedFolders() if os.path.abspath(p) != norm and p != folder_path]
        self.config_mgr.set("recent_watched_folders", current)
        self.recentFoldersChanged.emit()
        if str(self._current_path) == "recent://":
            self.refresh()

    @Slot()
    def clearRecentWatchedFolders(self):
        self.config_mgr.set("recent_watched_folders", [])
        self.recentFoldersChanged.emit()
        if str(self._current_path) == "recent://":
            self.refresh()

    @Slot()
    def shutdownCleanup(self):
        if self._anonymous_mode:
            self._anonymous_mode = False
        if bool(self.config_mgr.get("anonymous_mode", False)):
            self.config_mgr.set("anonymous_mode", False)
        rust_bridge.flush_thumb_manifest()
        PERF.stop_and_dump()

    # ==========================================================================
    # Media Library Background Daemon Manager (systemd --user + fallback process)
    # ==========================================================================

    def _get_daemon_service_path(self) -> Path:
        xdg_config = os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))
        return Path(xdg_config) / "systemd" / "user" / "find-media-daemon.service"

    def _get_daemon_script_path(self) -> Path:
        return Path(__file__).resolve().parent / "media_daemon.py"

    def _get_daemon_pid_file(self) -> Path:
        rt_pid = _get_secure_runtime_dir() / "find_media_daemon.pid"
        if rt_pid.exists():
            return rt_pid
        return Path("/tmp") / f"find_media_daemon_{os.getuid()}.pid"

    def _is_daemon_process_alive(self) -> bool:
        pid_file = self._get_daemon_pid_file()
        if pid_file.exists():
            try:
                pid = int(pid_file.read_text(encoding="utf-8").strip())
                os.kill(pid, 0)
                return True
            except Exception:
                pass
        try:
            res = subprocess.run(
                ["systemctl", "--user", "is-active", "find-media-daemon.service"],
                capture_output=True, text=True, timeout=1.5
            )
            if res.returncode == 0 and res.stdout.strip() == "active":
                return True
        except Exception:
            pass
        return False

    def _ensure_media_daemon_running(self):
        if self._is_daemon_process_alive():
            return
        srv_file = self._get_daemon_service_path()
        if srv_file.exists() and shutil.which("systemctl"):
            try:
                subprocess.run(["systemctl", "--user", "start", "find-media-daemon.service"], timeout=2.0)
                if self._is_daemon_process_alive():
                    self.daemonStateChanged.emit()
                    return
            except Exception:
                pass
        rust_bin = rust_bridge.get_rust_daemon_binary()
        if rust_bin is not None:
            cmd_daemon = [str(rust_bin)]
        else:
            cmd_daemon = [sys.executable, "--daemon"] if getattr(sys, "frozen", False) else [sys.executable, str(self._get_daemon_script_path())]
        if rust_bin is not None or getattr(sys, "frozen", False) or self._get_daemon_script_path().exists():
            try:
                subprocess.Popen(
                    cmd_daemon,
                    start_new_session=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL
                )
                time.sleep(0.15)
                self.daemonStateChanged.emit()
            except Exception:
                pass

    @Property(bool, notify=daemonStateChanged)
    def isDaemonRunning(self) -> bool:
        return self._is_daemon_process_alive()

    @Property(bool, notify=daemonStateChanged)
    def isDaemonInstalled(self) -> bool:
        return self._get_daemon_service_path().exists()

    @Property(bool, notify=daemonStateChanged)
    def daemonAutostart(self) -> bool:
        return bool(self.config_mgr.get("daemon_autostart", True))

    @Slot(bool)
    def setDaemonAutostart(self, enabled: bool):
        self.config_mgr.set("daemon_autostart", bool(enabled))
        if self._get_daemon_service_path().exists() and shutil.which("systemctl"):
            try:
                action = "enable" if enabled else "disable"
                subprocess.run(["systemctl", "--user", action, "find-media-daemon.service"], timeout=2.5)
            except Exception:
                pass
        if enabled:
            self._ensure_media_daemon_running()
        self.daemonStateChanged.emit()

    @Slot(result=str)
    def getDaemonServiceContent(self) -> str:
        srv = self._get_daemon_service_path()
        if srv.exists():
            try:
                return srv.read_text(encoding="utf-8")
            except Exception:
                pass
        rust_bin = rust_bridge.get_rust_daemon_binary()
        if rust_bin is not None:
            exec_line = f'"{rust_bin}"'
        else:
            script = self._get_daemon_script_path()
            exec_line = f'"{sys.executable}" --daemon' if getattr(sys, "frozen", False) else f'"{sys.executable}" "{script}"'
        return (
            "[Unit]\n"
            "Description=Find Media Library MPV Tracker & HDR Daemon\n"
            "After=graphical-session.target\n\n"
            "[Service]\n"
            "Type=simple\n"
            f"ExecStart={exec_line}\n"
            "Restart=on-failure\n"
            "RestartSec=2\n\n"
            "[Install]\n"
            "WantedBy=default.target\n"
        )

    @Slot(str)
    def installOrSaveDaemonService(self, custom_unit_content: str = ""):
        srv = self._get_daemon_service_path()
        srv.parent.mkdir(parents=True, exist_ok=True)
        content = custom_unit_content.strip() if custom_unit_content.strip() else self.getDaemonServiceContent()
        try:
            srv.write_text(content + "\n", encoding="utf-8")
            if shutil.which("systemctl"):
                subprocess.run(["systemctl", "--user", "daemon-reload"], timeout=2.5)
                if self.daemonAutostart:
                    subprocess.run(["systemctl", "--user", "enable", "--now", "find-media-daemon.service"], timeout=3.0)
                else:
                    subprocess.run(["systemctl", "--user", "restart", "find-media-daemon.service"], timeout=3.0)
            else:
                self.restartMediaDaemon()
        except Exception:
            pass
        self.daemonStateChanged.emit()

    @Slot()
    def startMediaDaemon(self):
        self._ensure_media_daemon_running()
        self.daemonStateChanged.emit()

    @Slot()
    def stopMediaDaemon(self):
        if self._get_daemon_service_path().exists() and shutil.which("systemctl"):
            try:
                subprocess.run(["systemctl", "--user", "stop", "find-media-daemon.service"], timeout=2.5)
            except Exception:
                pass
        pid_file = self._get_daemon_pid_file()
        if pid_file.exists():
            try:
                pid = int(pid_file.read_text(encoding="utf-8").strip())
                os.kill(pid, 15)
            except Exception:
                pass
            try:
                pid_file.unlink()
            except OSError:
                pass
        self.daemonStateChanged.emit()

    @Slot()
    def restartMediaDaemon(self):
        self.stopMediaDaemon()
        time.sleep(0.15)
        self._ensure_media_daemon_running()
        self.daemonStateChanged.emit()

    @Slot()
    def removeDaemonService(self):
        self.stopMediaDaemon()
        srv = self._get_daemon_service_path()
        if srv.exists():
            if shutil.which("systemctl"):
                try:
                    subprocess.run(["systemctl", "--user", "disable", "find-media-daemon.service"], timeout=2.5)
                except Exception:
                    pass
            try:
                srv.unlink()
            except OSError:
                pass
            if shutil.which("systemctl"):
                try:
                    subprocess.run(["systemctl", "--user", "daemon-reload"], timeout=2.5)
                except Exception:
                    pass
        self.daemonStateChanged.emit()

    def _broadcast_shared_cache_invalidation(self, cleared_paths: list = None, full_clear: bool = False):
        gen = round(time.time(), 4)
        self._last_cache_sync_gen = gen
        payload = {
            "generation": gen,
            "pid": os.getpid(),
            "full_clear": bool(full_clear),
            "cleared_paths": [os.path.abspath(p) for p in (cleared_paths or []) if p],
        }
        try:
            self.config_mgr._atomic_write_json(self._cache_sync_file, payload, indent=2)
        except Exception:
            pass

    def _apply_shared_cache_invalidation(self):
        data = {}
        if self._cache_sync_file.exists():
            try:
                with open(self._cache_sync_file, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    if isinstance(loaded, dict):
                        data = loaded
            except Exception:
                data = {}
        gen = float(data.get("generation", 0.0) or 0.0)
        src_pid = int(data.get("pid", 0) or 0)
        if gen <= self._last_cache_sync_gen or src_pid == os.getpid():
            # No genuinely new external invalidation — silently reload JF cache without wiping summaries
            self.jf_bridge.reload_cache_from_disk(force=False)
            return
        self._last_cache_sync_gen = gen
        is_full = bool(data.get("full_clear", False))
        cleared_paths = list(data.get("cleared_paths") or [])

        self.jf_bridge.reload_cache_from_disk(force=True)
        self.jf_bridge.clear_sync_cooldowns()

        if is_full:
            self.thumb_mgr.folder_cache.clear()
            self.thumb_mgr.requested.clear()
            self.thumb_mgr.requested_folders.clear()
            self._folder_summary_cache.clear()
            self._folder_summary_ts.clear()
            self._media_info_cache.clear()
            self._ep_quick_details_cache.clear()
            self.config_mgr._hdr_cache = self.config_mgr._load_hdr_cache()
        elif cleared_paths:
            for cp in cleared_paths:
                norm_p = os.path.abspath(cp)
                prefix = norm_p.rstrip(os.sep) + os.sep
                parent_norm = os.path.dirname(norm_p)
                for k in list(self.thumb_mgr.folder_cache.keys()):
                    if k == norm_p or k.startswith(prefix):
                        self.thumb_mgr.folder_cache.pop(k, None)
                for k in list(self.thumb_mgr.requested):
                    if k == norm_p or k.startswith(prefix):
                        self.thumb_mgr.requested.discard(k)
                for k in list(self.thumb_mgr.requested_folders):
                    if k == norm_p or k.startswith(prefix):
                        self.thumb_mgr.requested_folders.discard(k)
                for k in list(self.config_mgr._hdr_cache.keys()):
                    if k == norm_p or k.startswith(prefix):
                        self.config_mgr._hdr_cache.pop(k, None)
                for cache_dict in (self._folder_summary_cache, self._folder_summary_ts, self._media_info_cache, self._ep_quick_details_cache):
                    for k in list(cache_dict.keys()):
                        if k == norm_p or k.startswith(prefix) or k == parent_norm:
                            cache_dict.pop(k, None)

        self.cacheSizeChanged.emit()
        self.mediaLibraryStateChanged.emit()
        if str(self._current_path) == "mediahub://":
            self.refreshMediaHub(force_poster_sync=False)
        elif self.isMediaLibraryView:
            self.refresh()

    def _check_external_shared_cache_change(self):
        if self._cache_sync_file.exists():
            try:
                with open(self._cache_sync_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    gen = float(data.get("generation", 0.0) or 0.0)
                    src_pid = int(data.get("pid", 0) or 0)
                    if gen > self._last_cache_sync_gen and src_pid != os.getpid():
                        self._shared_cache_reload_debounce.start()
                        return
            except Exception:
                pass
        if (time.time() - float(getattr(self.jf_bridge, "_last_self_save_ts", 0.0) or 0.0)) < 2.5:
            return
        if self.jf_bridge._get_cache_file_mtime() != self.jf_bridge._cache_file_mtime:
            self.jf_bridge.reload_cache_from_disk(force=False)

    def _merge_aetherview_tracker_into_progress(self, force: bool = False) -> bool:
        """
        Merges reading progress from AetherView's library_tracker.json into Find's media_progress.json
        whenever AetherView's entry is newer or missing in Find. Uses an mtime guard for zero overhead.
        """
        tracker_path = getattr(self, "_aetherview_tracker_file", None)
        if tracker_path is None:
            tracker_path = Path.home() / ".local" / "share" / "aetherview" / "library_tracker.json"
            self._aetherview_tracker_file = tracker_path
        if not tracker_path.is_file():
            return False
        try:
            st_mtime = tracker_path.stat().st_mtime
        except OSError:
            return False
        if not force and st_mtime <= float(getattr(self, "_aetherview_tracker_mtime", 0.0) or 0.0):
            return False
        try:
            with open(tracker_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            return False
        self._aetherview_tracker_mtime = st_mtime
        folders = data.get("folders") if isinstance(data, dict) else None
        if not isinstance(folders, dict):
            return False

        changed = False
        for folder_info in folders.values():
            if not isinstance(folder_info, dict):
                continue
            folder_path = str(folder_info.get("folder_path", "") or "")
            if not folder_path:
                continue
            chapters = folder_info.get("chapters")
            if not isinstance(chapters, dict):
                continue
            for ch_key, ch_info in chapters.items():
                if not isinstance(ch_info, dict) or not ch_key:
                    continue
                full_path = os.path.abspath(os.path.join(folder_path, str(ch_key)))
                page = int(ch_info.get("page", 0) or 0)
                total_pages = int(ch_info.get("total_pages", 0) or 0)
                completed = bool(ch_info.get("completed", False))
                updated_at = float(ch_info.get("updated_at", 0) or 0)
                existing = self.config_mgr._progress.get(full_path)
                if not isinstance(existing, dict):
                    existing_ts = -1.0
                    existing_watched = False
                    ext_sub = ""
                else:
                    existing_ts = float(existing.get("updated_at", 0) or 0)
                    existing_watched = bool(existing.get("watched", False))
                    ext_sub = str(existing.get("ext_sub", "") or "")

                should_update = (
                    existing is None
                    or updated_at > existing_ts
                    or (updated_at >= existing_ts and completed and not existing_watched)
                )
                if not should_update:
                    continue

                if total_pages > 0:
                    pos = float(min(total_pages, page + 1))
                    dur = float(total_pages)
                    prog = 1.0 if completed else min(1.0, max(0.0, pos / dur))
                else:
                    pos = float(page + 1) if page > 0 else 0.0
                    dur = float(existing.get("duration", 0.0) or 0.0) if isinstance(existing, dict) else 0.0
                    prog = 1.0 if completed else (min(1.0, max(0.0, pos / dur)) if dur > 0 else 0.0)

                self.config_mgr._progress[full_path] = {
                    "position": round(pos, 2),
                    "duration": round(dur, 2),
                    "progress": round(prog, 4),
                    "watched": completed,
                    "page": page,
                    "total_pages": total_pages,
                    "ext_sub": ext_sub,
                    "updated_at": round(updated_at, 2),
                }
                changed = True

        if changed:
            self._last_internal_progress_ts = time.time()
            self.config_mgr.save_progress()
            try:
                self._last_progress_file_mtime = self.config_mgr.progress_file.stat().st_mtime
            except OSError:
                pass
        return changed

    def _on_progress_dir_changed_externally(self, dir_path: str):
        p_str = str(self.config_mgr.progress_file)
        if os.path.exists(p_str):
            if p_str not in self.progress_watcher.files():
                self.progress_watcher.addPath(p_str)
            try:
                cur_mt = os.path.getmtime(p_str)
            except OSError:
                cur_mt = 0.0
            if cur_mt != self._last_progress_file_mtime and (time.time() - getattr(self, "_last_internal_progress_ts", 0.0)) >= 1.8:
                self._on_progress_file_changed_externally(p_str)
        av_str = str(getattr(self, "_aetherview_tracker_file", ""))
        if av_str and os.path.exists(av_str):
            if av_str not in self.progress_watcher.files():
                self.progress_watcher.addPath(av_str)
            if dir_path and os.path.abspath(dir_path) == os.path.abspath(str(self._aetherview_tracker_file.parent)):
                try:
                    av_mt = os.path.getmtime(av_str)
                except OSError:
                    av_mt = 0.0
                if av_mt != self._aetherview_tracker_mtime:
                    self._progress_reload_debounce.start()
        jf_str = str(self.jf_bridge.cache_file)
        if os.path.exists(jf_str) and jf_str not in self.progress_watcher.files():
            self.progress_watcher.addPath(jf_str)
        cs_str = str(self._cache_sync_file)
        if os.path.exists(cs_str) and cs_str not in self.progress_watcher.files():
            self.progress_watcher.addPath(cs_str)
        self._check_external_shared_cache_change()

    def _on_progress_file_changed_externally(self, path_str: str):
        if os.path.exists(path_str) and path_str not in self.progress_watcher.files():
            self.progress_watcher.addPath(path_str)
        if path_str == str(self._cache_sync_file) or path_str == str(self.jf_bridge.cache_file):
            self._check_external_shared_cache_change()
            return
        if path_str == str(self.config_mgr.config_file):
            self.config_mgr._load()
            if str(self._current_path) == "favorites://":
                self._load_favorites_directory()
            elif str(self._current_path) == "mediahub://":
                self.refreshMediaHub()
            return
        if path_str == str(getattr(self, "_aetherview_tracker_file", "")):
            try:
                av_mt = os.path.getmtime(path_str)
            except OSError:
                return
            if av_mt != self._aetherview_tracker_mtime:
                self._progress_reload_debounce.start()
            return
        if (time.time() - getattr(self, "_last_internal_progress_ts", 0.0)) < 1.8:
            return
        try:
            cur_mt = os.path.getmtime(path_str)
        except OSError:
            return
        if cur_mt == self._last_progress_file_mtime:
            return
        self._progress_reload_debounce.start()

    def _apply_debounced_progress_reload(self):
        self.config_mgr.reload_progress_from_disk()
        try:
            self._last_progress_file_mtime = self.config_mgr.progress_file.stat().st_mtime
        except OSError:
            pass
        self._merge_aetherview_tracker_into_progress()
        if str(self._current_path) == "mediahub://":
            self.refreshMediaHub()
            return
        if self.isMediaLibraryView:
            total = self.file_model.rowCount()
            for r in range(total):
                ent = self.file_model.get_entry_at(r)
                if ent and not ent.get("is_dir", False):
                    p_info = self.config_mgr.get_media_progress(ent["path"])
                    self.file_model.update_media_progress(
                        ent["path"],
                        float(p_info.get("progress", 0.0)),
                        bool(p_info.get("watched", False))
                    )

    def _on_hdr_status_detected(self, file_path_str: str, is_hdr: bool):
        self.file_model.update_hdr_status(file_path_str, is_hdr)
        self.media_hub_model.update_hdr_in_place(file_path_str, is_hdr)
        if self._selected_item.get("path") == file_path_str:
            updated = dict(self._selected_item)
            updated["is_hdr"] = bool(is_hdr)
            self._selected_item = updated
            self.selectedItemChanged.emit()

    # ==========================================================================
    # Media Library & Movie Folder Management + MPV Integration
    # ==========================================================================

    def _get_media_library_mode(self, path_str: str) -> str:
        """Returns '', 'series', 'movies', or 'manga' for any path inside a registered media library."""
        if not path_str or path_str in ("mediahub://", "recent://", "trash://", "favorites://"):
            return ""
        try:
            norm_p = os.path.abspath(path_str)
        except Exception:
            return ""

        movie_dirs = set(self.config_mgr.get("movie_folders", []))
        for mf in movie_dirs:
            if norm_p == mf or norm_p.startswith(mf.rstrip(os.sep) + os.sep):
                return "movies"

        libs = self.config_mgr.get("media_libraries", [])
        for item in libs:
            lp = item.get("path", "") if isinstance(item, dict) else str(item)
            if not lp:
                continue
            lp_abs = os.path.abspath(lp)
            if norm_p == lp_abs or norm_p.startswith(lp_abs.rstrip(os.sep) + os.sep):
                mode = item.get("mode", "series") if isinstance(item, dict) else "series"
                return mode if mode in ("series", "movies", "manga") else "series"
        return ""

    def _check_path_in_media_library(self, path_str: str):
        """Returns (is_in_library: bool, is_movie_folder: bool)."""
        if path_str == "mediahub://":
            return True, False
        mode = self._get_media_library_mode(path_str)
        if not mode:
            return False, False
        return True, (mode == "movies")

    @Property(bool, notify=mediaLibraryStateChanged)
    def isMangaLibraryView(self) -> bool:
        return self._get_media_library_mode(str(self._current_path)) == "manga"

    def _get_aetherview_tracked_roots(self):
        """Returns (manga_roots: set[str], tracked_folders: set[str]) from AetherView config/tracker, cached by mtime."""
        cfg_path = Path.home() / ".config" / "aetherview" / "config.toml"
        trk_path = getattr(self, "_aetherview_tracker_file", Path.home() / ".local" / "share" / "aetherview" / "library_tracker.json")
        try:
            cm = cfg_path.stat().st_mtime if cfg_path.is_file() else 0.0
        except OSError:
            cm = 0.0
        try:
            tm = trk_path.stat().st_mtime if trk_path.is_file() else 0.0
        except OSError:
            tm = 0.0
        if (cm, tm) == getattr(self, "_aether_roots_mtimes", (None, None)) and hasattr(self, "_aether_tracked_folders_cache"):
            return self._aether_roots_cache, self._aether_tracked_folders_cache

        roots = set()
        tracked = set()
        if cm > 0.0:
            try:
                import tomllib
                with open(cfg_path, "rb") as f:
                    cfg_data = tomllib.load(f)
                for key in ("manga_root_folders", "novel_root_folders", "manga_work_folders", "novel_work_folders"):
                    for rp in cfg_data.get(key, []) or []:
                        if isinstance(rp, str) and rp:
                            roots.add(os.path.realpath(rp))
            except Exception:
                pass
        if tm > 0.0:
            try:
                with open(trk_path, "r", encoding="utf-8") as f:
                    trk_data = json.load(f)
                folders = trk_data.get("folders") if isinstance(trk_data, dict) else None
                if isinstance(folders, dict):
                    for fkey, finfo in folders.items():
                        if isinstance(finfo, dict) and finfo.get("tracked"):
                            fp = finfo.get("folder_path") or fkey
                            if isinstance(fp, str) and fp:
                                tracked.add(os.path.realpath(fp))
            except Exception:
                pass
        self._aether_roots_cache = roots
        self._aether_tracked_folders_cache = tracked
        self._aether_roots_mtimes = (cm, tm)
        return roots, tracked

    def _is_tracked_manga_path(self, path_str: str) -> bool:
        """Strictly True ONLY inside registered Find manga libraries, AetherView manga/novel roots, or AetherView tracked folders."""
        if not path_str or path_str.startswith(("recent://", "trash://", "favorites://", "mediahub://")):
            return False
        norm_p = os.path.realpath(path_str)
        # 1. Registered Find manga & novels libraries
        libs = self.config_mgr.get("media_libraries", [])
        for item in libs:
            if not isinstance(item, dict) or item.get("mode") not in ("manga", "novels"):
                continue
            lp = item.get("path", "")
            if not lp:
                continue
            lp_abs = os.path.realpath(lp)
            if norm_p == lp_abs or norm_p.startswith(lp_abs.rstrip(os.sep) + os.sep):
                return True
        # 2. AetherView registered roots & tracked folders
        av_roots, av_tracked = self._get_aetherview_tracked_roots()
        for r in av_roots:
            if norm_p == r or norm_p.startswith(r.rstrip(os.sep) + os.sep):
                return True
        for tf in av_tracked:
            if norm_p == tf or norm_p.startswith(tf.rstrip(os.sep) + os.sep):
                return True
        return False

    @Slot(str, result=bool)
    def isMangaFile(self, file_path_str: str) -> bool:
        if not file_path_str:
            return False
        return Path(file_path_str).suffix.lower() in MANGA_EXTS and self._is_tracked_manga_path(file_path_str)

    @Slot(str, result=bool)
    def isMangaWorkFolder(self, folder_path_str: str) -> bool:
        if not folder_path_str or not os.path.isdir(folder_path_str):
            return False
        norm_p = os.path.realpath(folder_path_str)
        libs = self.config_mgr.get("media_libraries", [])
        for item in libs:
            if not isinstance(item, dict) or item.get("mode") != "manga":
                continue
            lp = item.get("path", "")
            if not lp:
                continue
            lp_abs = os.path.realpath(lp)
            # Strictly inside a manga root folder (not the root itself)
            if norm_p != lp_abs and norm_p.startswith(lp_abs.rstrip(os.sep) + os.sep):
                return True
        av_roots, av_tracked = self._get_aetherview_tracked_roots()
        for r in av_roots:
            if norm_p != r and norm_p.startswith(r.rstrip(os.sep) + os.sep):
                return True
        if norm_p in av_tracked:
            return True
        return False

    @Slot(str, result=bool)
    def hasMangaCustomPoster(self, folder_path_str: str) -> bool:
        return bool(self.config_mgr.get_manga_custom_poster(folder_path_str))

    @Slot(str, str)
    def setMangaCustomPoster(self, folder_path_str: str, image_path_str: str):
        if not folder_path_str or not image_path_str:
            return
        if not os.path.isdir(folder_path_str) or not os.path.isfile(image_path_str):
            return
        norm_dir = os.path.abspath(folder_path_str)
        try:
            posters_dir = self.config_mgr.cache_dir / "manga_posters"
            posters_dir.mkdir(parents=True, exist_ok=True)
            key = hashlib.md5(norm_dir.encode("utf-8")).hexdigest()
            dst = posters_dir / f"{key}.jpg"
            from PIL import Image
            with Image.open(image_path_str) as im:
                rgb = im.convert("RGB")
                rgb.thumbnail((720, 1080), Image.Resampling.LANCZOS)
                rgb.save(str(dst), "JPEG", quality=92, optimize=True)
            self.config_mgr.set_manga_custom_poster(norm_dir, str(dst))
            self._folder_summary_cache.pop(norm_dir, None)
            self.file_model.update_jellyfin_metadata(norm_dir, "", "", poster_path=str(dst))
            self.media_hub_model.update_jellyfin_in_place(norm_dir, {"poster": str(dst)})
            self.mediaLibraryStateChanged.emit()
            self.toastMessage.emit(f"🖼️ Updated poster for '{Path(norm_dir).name}'")
            if str(self._current_path) == "mediahub://":
                self.refreshMediaHub()
            elif os.path.abspath(str(self._current_path)) == norm_dir:
                self.getFolderMediaSummary(norm_dir)
        except Exception as exc:
            self.toastMessage.emit(f"⚠️ Failed to set poster: {exc}")

    @Slot(str)
    def resetMangaCustomPoster(self, folder_path_str: str):
        if not folder_path_str:
            return
        norm_dir = os.path.abspath(folder_path_str)
        old_poster = self.config_mgr.clear_manga_custom_poster(norm_dir)
        if old_poster and os.path.isfile(old_poster) and "manga_posters" in old_poster:
            try:
                os.unlink(old_poster)
            except OSError:
                pass
        self._folder_summary_cache.pop(norm_dir, None)
        fallback = self._resolve_manga_poster_candidate(norm_dir)
        self.file_model.update_jellyfin_metadata(norm_dir, "", "", poster_path=fallback)
        self.media_hub_model.update_jellyfin_in_place(norm_dir, {"poster": fallback})
        self.mediaLibraryStateChanged.emit()
        self.toastMessage.emit(f"↺ Reset poster for '{Path(norm_dir).name}' to Chapter 1")
        if str(self._current_path) == "mediahub://":
            self.refreshMediaHub()
        elif os.path.abspath(str(self._current_path)) == norm_dir:
            self.getFolderMediaSummary(norm_dir)

    def _find_aetherview_binary(self) -> str:
        cands = [
            shutil.which("aetherview"),
            "/home/march/.local/bin/aetherview",
            str(Path.home() / ".local" / "bin" / "aetherview"),
        ]
        for c in cands:
            if c and os.path.isfile(c) and os.access(c, os.X_OK):
                return c
        return ""

    def _launch_in_aetherview(self, target_path: str):
        bin_p = self._find_aetherview_binary()
        if not bin_p:
            self.toastMessage.emit("⚠️ AetherView binary not found at ~/.local/bin/aetherview")
            return
        cmd = [bin_p]
        if self._anonymous_mode:
            cmd.append("--anonymous")
        cmd.append(os.path.abspath(target_path))
        try:
            subprocess.Popen(
                cmd,
                start_new_session=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception as exc:
            self.toastMessage.emit(f"⚠️ Failed to launch AetherView: {exc}")

    @Slot(str)
    def openInAetherView(self, path_str: str):
        if path_str and os.path.exists(path_str):
            self._launch_in_aetherview(path_str)

    def _sync_manga_progress_to_aetherview(self, chapter_path: str, page: int, total_pages: int, completed: bool, updated_at: float):
        """Atomically mirrors a manga chapter's read/unread state into AetherView's library_tracker.json."""
        try:
            xdg_data = os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share"))
            tracker_path = Path(xdg_data) / "aetherview" / "library_tracker.json"
            tracker_path.parent.mkdir(parents=True, exist_ok=True)
            lock_path = tracker_path.with_suffix(".json.lock")
            import fcntl
            with open(lock_path, "w", encoding="utf-8") as lf:
                fcntl.flock(lf, fcntl.LOCK_EX)
                try:
                    data = {"folders": {}}
                    if tracker_path.exists():
                        with open(tracker_path, "r", encoding="utf-8") as f:
                            loaded = json.load(f)
                            if isinstance(loaded, dict):
                                data = loaded
                    folders = data.setdefault("folders", {})
                    abs_ch = os.path.realpath(chapter_path)
                    folder_key = os.path.dirname(abs_ch)
                    ch_key = os.path.basename(abs_ch)
                    folder_entry = folders.get(folder_key)
                    if not isinstance(folder_entry, dict):
                        folder_entry = {
                            "folder_path": folder_key,
                            "display_name": os.path.basename(folder_key),
                            "tracked": True,
                            "pinned": False,
                            "last_chapter_key": ch_key,
                            "last_chapter_title": Path(ch_key).stem,
                            "last_page": int(page),
                            "last_total_pages": int(total_pages),
                            "cached_total_chapters": 0,
                            "saved_zoom": None,
                            "updated_at": int(round(updated_at)),
                            "chapters": {},
                        }
                        folders[folder_key] = folder_entry
                    chapters = folder_entry.setdefault("chapters", {})
                    prev_ch = chapters.get(ch_key) if isinstance(chapters.get(ch_key), dict) else {}
                    chapters[ch_key] = {
                        "page": int(page if page >= 0 else prev_ch.get("page", 0)),
                        "total_pages": int(total_pages if total_pages > 0 else prev_ch.get("total_pages", 0)),
                        "completed": bool(completed),
                        "updated_at": int(round(updated_at)),
                    }
                    folder_entry["tracked"] = True
                    folder_entry["updated_at"] = max(int(folder_entry.get("updated_at", 0) or 0), int(round(updated_at)))
                    tmp = tracker_path.with_suffix(".json.tmp")
                    with open(tmp, "w", encoding="utf-8") as wf:
                        json.dump(data, wf, indent=2, ensure_ascii=False)
                        wf.flush()
                        os.fsync(wf.fileno())
                    os.replace(tmp, tracker_path)
                finally:
                    fcntl.flock(lf, fcntl.LOCK_UN)
        except Exception:
            pass

    @Slot(str, str)
    def addMediaLibrary(self, folder_path: str, mode: str = "series"):
        if not folder_path:
            return
        norm_p = os.path.abspath(os.path.expanduser(folder_path))
        if not os.path.isdir(norm_p):
            return
        valid_mode = mode if mode in ("series", "movies", "manga", "novels") else "series"
        libs = self.getMediaLibraries()
        for entry in libs:
            if entry["path"] == norm_p:
                entry["mode"] = valid_mode
                self.config_mgr.set("media_libraries", libs)
                self.mediaLibraryStateChanged.emit()
                self.mediaHubConfigChanged.emit()
                self.refresh()
                return
        libs.append({
            "name": Path(norm_p).name or norm_p,
            "path": norm_p,
            "mode": valid_mode
        })
        self.config_mgr.set("media_libraries", libs)
        self.mediaLibraryStateChanged.emit()
        self.mediaHubConfigChanged.emit()
        self.refresh()

    @Slot(str, str)
    def setMediaLibraryMode(self, folder_path: str, mode: str):
        valid_mode = mode if mode in ("series", "movies", "manga", "novels") else "series"
        libs = self.getMediaLibraries()
        for entry in libs:
            if entry["path"] == folder_path:
                entry["mode"] = valid_mode
        self.config_mgr.set("media_libraries", libs)
        self.mediaLibraryStateChanged.emit()
        self.mediaHubConfigChanged.emit()
        self.refresh()

    @Slot(result="QVariantList")
    def getMigrationRoots(self):
        from core.progress_migration import discover_migration_roots
        return discover_migration_roots(self.config_mgr)

    @Slot(str, str, result="QVariantMap")
    def migrateMediaProgress(self, old_root: str, new_root: str):
        from core.progress_migration import migrate_media_progress
        res = migrate_media_progress(self.config_mgr, old_root, new_root)
        if res.get("ok"):
            self._aether_roots_mtimes = (None, None)
            self.mediaLibraryStateChanged.emit()
            self.mediaHubConfigChanged.emit()
            self.refresh()
        return res

    @Property(bool, notify=mediaLibraryStateChanged)
    def isMediaLibraryView(self):
        in_lib, _ = self._check_path_in_media_library(str(self._current_path))
        return in_lib

    @Property(bool, notify=currentPathChanged)
    def isMediaHubView(self) -> bool:
        return str(self._current_path) == "mediahub://"

    @Property(bool, notify=anonymousModeChanged)
    def anonymousMode(self) -> bool:
        return bool(self._anonymous_mode)

    @Slot(bool)
    def setAnonymousMode(self, enabled: bool):
        if self._anonymous_mode != bool(enabled):
            self._anonymous_mode = bool(enabled)
            self.config_mgr.set("anonymous_mode", self._anonymous_mode)
            self.anonymousModeChanged.emit()
            if self._anonymous_mode:
                self.toastMessage.emit("🕵️ Anonymous Mode ON — No watch progress saved locally or to Jellyfin")
            else:
                self.toastMessage.emit("🌐 Anonymous Mode OFF — Normal progress tracking active")

    @Slot()
    def toggleAnonymousMode(self):
        self.setAnonymousMode(not self._anonymous_mode)

    @Property(list, notify=mediaHubDataChanged)
    def mediaHubSections(self) -> list:
        return self._media_hub_sections

    @Property(QObject, constant=True)
    def mediaHubModel(self):
        return self.media_hub_model

    @Property(bool, notify=mediaHubDataChanged)
    def isLoadingMediaHub(self) -> bool:
        return self._is_loading_media_hub

    @Slot(result=list)
    def getMediaHubRowConfig(self) -> list:
        raw = self.config_mgr.get("media_hub_rows", [])
        defaults = [
            {"id": "continue_watching", "title": "Continue Watching", "visible": True},
            {"id": "recently_added", "title": "New Episodes", "visible": True},
            {"id": "next_up", "title": "Next Up", "visible": True},
            {"id": "airing", "title": "Airing Weekly Tracker", "visible": True},
        ]
        show_manga = bool(self.config_mgr.get("show_manga_in_media_hub", True))
        for lib in self.getMediaLibraries():
            if not show_manga and lib.get("mode") in ("manga", "novels"):
                continue
            lp = lib.get("path", "")
            if not lp:
                continue
            lib_name = lib.get("name") or Path(lp).name or "Library"
            rid = f"lib_recent_{hashlib.md5(os.path.abspath(lp).encode("utf-8")).hexdigest()[:8]}"
            defaults.append({
                "id": rid,
                "title": f"Recently Added — {lib_name}",
                "visible": True
            })

        valid_ids = {d["id"]: d["title"] for d in defaults}
        if not isinstance(raw, list) or not raw:
            return defaults
        seen = set()
        out = []
        for item in raw:
            if isinstance(item, dict) and item.get("id") in valid_ids:
                rid = item["id"]
                if rid not in seen:
                    seen.add(rid)
                    raw_t = str(item.get("title") or valid_ids[rid])
                    if rid == "recently_added" and raw_t == "Recently Added Episodes":
                        raw_t = "New Episodes"
                    elif rid.startswith("lib_recent_"):
                        raw_t = valid_ids[rid]
                    out.append({
                        "id": rid,
                        "title": raw_t,
                        "visible": bool(item.get("visible", True))
                    })
        for d in defaults:
            if d["id"] not in seen:
                out.append(d)
        return out

    @Slot(int, int)
    def moveMediaHubRow(self, from_idx: int, to_idx: int):
        rows = self.getMediaHubRowConfig()
        if not (0 <= from_idx < len(rows)) or not (0 <= to_idx < len(rows)) or from_idx == to_idx:
            return
        item = rows.pop(from_idx)
        rows.insert(to_idx, item)
        self.config_mgr.set("media_hub_rows", rows)
        self.mediaHubConfigChanged.emit()
        if str(self._current_path) == "mediahub://":
            self.refreshMediaHub()

    @Slot(str, bool)
    def setMediaHubRowVisible(self, row_id: str, visible: bool):
        rows = self.getMediaHubRowConfig()
        for r in rows:
            if r["id"] == row_id:
                r["visible"] = bool(visible)
        self.config_mgr.set("media_hub_rows", rows)
        self.mediaHubConfigChanged.emit()
        if str(self._current_path) == "mediahub://":
            self.refreshMediaHub()

    @Slot(str)
    def hideFromMediaHub(self, target_path_str: str):
        if not target_path_str:
            return
        norm = os.path.abspath(target_path_str)
        hidden = dict(self.config_mgr.get("media_hub_hidden", {}) or {})
        p_info = self.config_mgr.get_media_progress(norm)
        hidden[norm] = {
            "progress": float(p_info.get("progress", 0.0) or 0.0),
            "position": float(p_info.get("position", 0.0) or 0.0),
            "hidden_at": round(time.time(), 2)
        }
        self.config_mgr.set("media_hub_hidden", hidden)
        self.toastMessage.emit(f"👁️ Hidden '{Path(norm).name}' from Media Hub until watch progress changes")
        if str(self._current_path) == "mediahub://":
            self.refreshMediaHub()

    @Slot()
    def clearMediaHubHiddenItems(self):
        self.config_mgr.set("media_hub_hidden", {})
        self.mediaHubConfigChanged.emit()
        self.toastMessage.emit("✔ Restored all hidden Media Hub items")
        if str(self._current_path) == "mediahub://":
            self.refreshMediaHub()

    @Slot(result=int)
    def getMediaHubHiddenCount(self) -> int:
        hidden = self.config_mgr.get("media_hub_hidden", {})
        return len(hidden) if isinstance(hidden, dict) else 0

    def _trigger_background_mediahub_sync(self, force_poster_sync: bool = False):
        if getattr(self, "_bg_hub_sync_in_flight", False) or not self.jf_bridge.is_enabled or self._anonymous_mode:
            return
        now_t = time.time()
        if not force_poster_sync and (now_t - getattr(self, "_last_bg_hub_sync_ts", 0.0)) < 20.0:
            return
        self._last_bg_hub_sync_ts = now_t
        self._bg_hub_sync_in_flight = True

        def _make_baseline_sig():
            cw_sig = []
            nu_sig = []
            for sec in (self._media_hub_sections or []):
                sid = sec.get("id")
                if sid == "continue_watching":
                    for it in sec.get("items") or []:
                        p = os.path.abspath(str(it.get("path") or ""))
                        if p:
                            cw_sig.append((p, round(float(it.get("progress", 0.0) or 0.0), 3), bool(it.get("is_watched", False))))
                elif sid == "next_up":
                    for it in sec.get("items") or []:
                        p = os.path.abspath(str(it.get("path") or ""))
                        if p:
                            nu_sig.append(p)
            return (tuple(sorted(cw_sig)), tuple(sorted(nu_sig)))

        def _bg_sync():
            changed = False
            try:
                updated_posters = self.jf_bridge.refresh_all_posters_sync(force=force_poster_sync)
                if updated_posters:
                    changed = True
                    for loc_p, meta in updated_posters.items():
                        self.jf_signals.folderMetadataReady.emit(os.path.dirname(loc_p), {loc_p: meta})
                    self._broadcast_shared_cache_invalidation(cleared_paths=list(updated_posters.keys()), full_clear=False)

                self._last_internal_progress_ts = time.time()
                resume_items = self.jf_bridge.fetch_resume_items_sync()
                self._last_internal_progress_ts = time.time()
                try:
                    if self.config_mgr.progress_file.exists():
                        self._last_progress_file_mtime = self.config_mgr.progress_file.stat().st_mtime
                except OSError:
                    pass
                next_items = self.jf_bridge.fetch_next_up_items_sync()

                hidden_map = dict(self.config_mgr.get("media_hub_hidden", {}) or {})

                def _is_hidden_now(norm_p: str, cur_prog: float, cur_pos: float) -> bool:
                    rec = hidden_map.get(norm_p)
                    if not isinstance(rec, dict):
                        return False
                    saved_prog = float(rec.get("progress", 0.0) or 0.0)
                    saved_pos = float(rec.get("position", 0.0) or 0.0)
                    return abs(cur_prog - saved_prog) < 0.015 and abs(cur_pos - saved_pos) < 15.0

                cw_sig = []
                seen_cw = set()
                for p, m in (resume_items or []):
                    norm_p = os.path.abspath(str(p))
                    md = m or {}
                    prog = float(md.get("progress", 0.0) or 0.0)
                    pos = float(md.get("position", 0.0) or 0.0)
                    watched = bool(md.get("watched", False))
                    if watched or (prog <= 0.01 and pos <= 10.0) or prog >= 0.92:
                        continue
                    if _is_hidden_now(norm_p, prog, pos):
                        continue
                    seen_cw.add(norm_p)
                    cw_sig.append((norm_p, round(prog, 3), watched))

                nu_sig = []
                for p, m in (next_items or []):
                    norm_p = os.path.abspath(str(p))
                    if norm_p in seen_cw:
                        continue
                    md = m or {}
                    p_info = self.config_mgr.get_media_progress(norm_p)
                    cur_prog = float(p_info.get("progress", md.get("progress", 0.0)) or 0.0)
                    cur_pos = float(p_info.get("position", md.get("position", 0.0)) or 0.0)
                    if bool(md.get("watched", False) or p_info.get("watched", False) or cur_prog >= 0.90):
                        continue
                    if _is_hidden_now(norm_p, cur_prog, cur_pos):
                        continue
                    nu_sig.append(norm_p)

                sig = (tuple(sorted(cw_sig)), tuple(sorted(nu_sig)))
                prev_sig = getattr(self, "_last_bg_hub_sig", None)
                if prev_sig is None:
                    base_cw, base_nu = _make_baseline_sig()
                    # Compare only whether any visible Jellyfin resume/next-up item differs from the baseline
                    base_cw_map = {p: (pr, w) for p, pr, w in base_cw}
                    cw_diff = any(base_cw_map.get(p) != (pr, w) for p, pr, w in sig[0])
                    base_nu_set = set(base_nu)
                    nu_diff = any(p not in base_nu_set for p in sig[1])
                    if force_poster_sync or cw_diff or nu_diff:
                        changed = True
                elif force_poster_sync or (sig != prev_sig):
                    changed = True
                self._last_bg_hub_sig = sig
            except Exception:
                pass
            finally:
                self._bg_hub_sync_in_flight = False
                if changed and str(self._current_path) == "mediahub://":
                    task = MediaHubBuilderTask(self, self.signals, force_poster_sync=False, skip_network=True)
                    self.thread_pool.start(task)

        self._run_bg_task(_bg_sync)

    @Slot()
    @Slot(bool)
    def refreshMediaHub(self, force_poster_sync: bool = False):
        if not self._launched_as_mediahub or bool(self.config_mgr.get("show_manga_in_media_hub", True)):
            self._merge_aetherview_tracker_into_progress()
        is_initial_build = not bool(self._media_hub_sections)
        if self._media_hub_build_in_flight:
            self._media_hub_rebuild_pending = True
            return
        self._media_hub_build_in_flight = True
        self._media_hub_rebuild_pending = False
        # Do NOT emit mediaHubDataChanged before MediaHubBuilderTask finishes, to prevent QML full-window redraw flashing!
        if is_initial_build and not self._is_loading_media_hub:
            self._is_loading_media_hub = True
            self.mediaHubDataChanged.emit()
        # Always paint INSTANTLY from local cache first (< 0.1s), then sync Jellyfin asynchronously in background!
        task = MediaHubBuilderTask(self, self.signals, force_poster_sync=False, skip_network=True)
        self.thread_pool.start(task)
        if self.jf_bridge.is_enabled and not self._anonymous_mode:
            if is_initial_build and not force_poster_sync:
                QTimer.singleShot(
                    1800,
                    lambda: self._trigger_background_mediahub_sync(force_poster_sync=False)
                    if str(self._current_path) == "mediahub://" else None
                )
            else:
                self._trigger_background_mediahub_sync(force_poster_sync=force_poster_sync)

    def _on_media_hub_sections_ready(self, sections: list):
        self._media_hub_build_in_flight = False
        was_loading = self._is_loading_media_hub
        self._is_loading_media_hub = False
        if self._media_hub_rebuild_pending:
            self._media_hub_rebuild_pending = False
            QTimer.singleShot(150, self.refreshMediaHub)
        old_len = len(self._media_hub_sections)
        self._media_hub_sections = sections

        # Update persistent QAbstractListModels in-place (Zero delegate destruction, zero poster flashing!)
        self.media_hub_model.sync_sections(sections)

        if was_loading or old_len != len(sections):
            self.mediaHubDataChanged.emit()

        if str(self._current_path) == "mediahub://":
            flat_entries = []
            seen = set()
            for sec in sections:
                for itm in sec.get("items", []):
                    p = itm.get("path", "")
                    if p and p not in seen:
                        seen.add(p)
                        flat_entries.append(itm)
            self.file_model.set_entries(flat_entries, context_key="mediahub://")

    def _load_media_hub_directory(self):
        self._current_path = "mediahub://"
        self.currentPathChanged.emit()
        self.breadcrumbsChanged.emit()
        self.mediaLibraryStateChanged.emit()
        self._selected_item = {}
        self._selected_paths = []
        self._last_selected_row = -1
        self.selectedItemChanged.emit()
        self.selectedPathsChanged.emit()
        self.refreshMediaHub()

    @Property(bool, notify=mediaLibraryStateChanged)
    def isMovieFolderView(self):
        _, is_mov = self._check_path_in_media_library(str(self._current_path))
        return is_mov

    @Property(bool, notify=showSubtitlesChanged)
    def showSubtitlesInMedia(self):
        return self._show_subtitles_in_media

    @Slot()
    def toggleSubtitlesInMedia(self):
        self._show_subtitles_in_media = not self._show_subtitles_in_media
        self.showSubtitlesChanged.emit()
        if self.isMediaLibraryView:
            self.refresh()

    @Slot(result=list)
    def getMediaLibraries(self):
        raw = self.config_mgr.get("media_libraries", [])
        out = []
        for item in raw:
            if isinstance(item, dict):
                out.append({
                    "name": item.get("name", Path(item.get("path", "")).name or "Library"),
                    "path": item.get("path", ""),
                    "mode": item.get("mode", "series")
                })
            elif isinstance(item, str) and item:
                out.append({"name": Path(item).name or item, "path": item, "mode": "series"})
        return out

    @Slot(str)
    def removeMediaLibrary(self, folder_path: str):
        norm_p = os.path.abspath(os.path.expanduser(folder_path)) if folder_path else ""
        libs = [x for x in self.getMediaLibraries() if x["path"] != norm_p and x["path"] != folder_path]
        self.config_mgr.set("media_libraries", libs)
        self.mediaLibraryStateChanged.emit()
        self.mediaHubConfigChanged.emit()
        self.refresh()

    @Slot(str, result=bool)
    def isFolderMarkedAsMovie(self, folder_path: str) -> bool:
        if not folder_path:
            return False
        _, is_mov = self._check_path_in_media_library(folder_path)
        return is_mov

    @Slot(str)
    def toggleMovieFolderStatus(self, folder_path: str):
        if not folder_path:
            return
        norm_p = os.path.abspath(folder_path)
        movie_dirs = list(self.config_mgr.get("movie_folders", []))
        if norm_p in movie_dirs:
            movie_dirs.remove(norm_p)
        else:
            movie_dirs.append(norm_p)
            # Also ensure it's registered as a media library if not already inside one
            in_lib, _ = self._check_path_in_media_library(norm_p)
            if not in_lib:
                self.addMediaLibrary(norm_p, "movies")
        self.config_mgr.set("movie_folders", movie_dirs)
        self.mediaLibraryStateChanged.emit()
        self.refresh()

    @Slot(str, bool)
    def markMediaWatched(self, file_path_str: str, watched: bool):
        if not file_path_str:
            return
        targets = (
            list(self._selected_paths)
            if (file_path_str in self._selected_paths and len(self._selected_paths) > 1)
            else [file_path_str]
        )
        now_ts = time.time()
        for fp in targets:
            if not fp or not os.path.exists(fp) or os.path.isdir(fp):
                continue
            cur = self.config_mgr.get_media_progress(fp)
            is_manga = Path(fp).suffix.lower() in MANGA_EXTS
            dur = float(cur.get("total_pages") or cur.get("duration") or (1.0 if is_manga else 100.0))
            pos = dur if (is_manga and watched) else 0.0
            updated = self.config_mgr.set_media_progress(fp, pos, dur, watched=watched, updated_at=now_ts)
            if is_manga:
                if not self._anonymous_mode:
                    self._sync_manga_progress_to_aetherview(
                        fp,
                        int(cur.get("page", 0) or 0),
                        int(cur.get("total_pages", 0) or 0),
                        bool(watched),
                        now_ts,
                    )
            else:
                self.jf_bridge.update_local_cached_progress(fp, pos, dur, watched)
            self.file_model.update_media_progress(fp, updated["progress"], updated["watched"])
            if not is_manga and not self._anonymous_mode:
                self.jf_bridge.mark_watched_async(fp, watched, QThreadPool.globalInstance())

        for fp in targets:
            if fp and os.path.exists(fp) and not os.path.isdir(fp):
                p_info = self.config_mgr.get_media_progress(fp)
                self.media_hub_model.update_progress_in_place(fp, float(p_info.get("progress", 0.0)), bool(p_info.get("watched", False)))
        action_lbl = "Marked as Watched" if watched else "Reset watch progress"
        self.toastMessage.emit(f"✔ {action_lbl} ({len(targets)} item{'s' if len(targets) > 1 else ''})")
        if str(self._current_path) == "mediahub://":
            self.refreshMediaHub()

    def _on_auto_jellyfin_poll(self):
        """
        Periodically polls Jellyfin in the background with low CPU overhead:
        - On mediahub://, incrementally hydrates up to 8 works missing posters/metadata across libraries
          and updates cards in-place so standalone --mh never needs Find to be opened first.
        - Inside a media library folder, syncs the active directory's items.
        """
        if self._anonymous_mode or not self.jf_bridge.is_enabled or not self.isMediaLibraryView:
            return
        if getattr(self, "_jf_poll_in_flight", False):
            return

        cur_p = str(self._current_path)
        if cur_p == "mediahub://":
            self._jf_poll_in_flight = True

            def _lightweight_hub_poll():
                try:
                    missing_batches = {}
                    budget = 8
                    libs = self.getMediaLibraries()
                    for lib in libs:
                        if budget <= 0:
                            break
                        if lib.get("mode") in ("manga", "novels"):
                            continue
                        lp = lib.get("path", "")
                        is_mov = (lib.get("mode") == "movies")
                        if not lp or not os.path.isdir(lp):
                            continue
                        try:
                            with os.scandir(lp) as it:
                                for entry in it:
                                    if budget <= 0:
                                        break
                                    if entry.name.startswith("."):
                                        continue
                                    is_d = entry.is_dir(follow_symlinks=True)
                                    if not is_d and Path(entry.name).suffix.lower() not in VIDEO_EXTS:
                                        continue
                                    if self.jf_bridge.is_folder_in_sync_cooldown(lp, cooldown_sec=300.0):
                                        break
                                    abs_p = os.path.abspath(entry.path)
                                    cached = self.jf_bridge.get_cached_item(abs_p)
                                    needs_meta = (not cached) or (not cached.get("poster")) or (not cached.get("title"))
                                    if needs_meta:
                                        missing_batches.setdefault(lp, []).append({
                                            "path": abs_p,
                                            "name": entry.name,
                                            "is_dir": is_d,
                                            "is_movie_item": is_mov
                                        })
                                        budget -= 1
                        except OSError:
                            pass

                    any_hydrated = False
                    for folder_p, items_batch in missing_batches.items():
                        prev_snapshot = {
                            it["path"]: (
                                str((self.jf_bridge.get_cached_item(it["path"]) or {}).get("poster") or ""),
                                str((self.jf_bridge.get_cached_item(it["path"]) or {}).get("title") or ""),
                            )
                            for it in items_batch
                        }
                        res = self.jf_bridge.sync_directory_items_sync(folder_p, items_batch)
                        if res:
                            meaningful = {}
                            for p_k, meta_v in res.items():
                                if not isinstance(meta_v, dict):
                                    continue
                                old_p, old_t = prev_snapshot.get(p_k, ("", ""))
                                new_p = str(meta_v.get("poster") or "")
                                new_t = str(meta_v.get("title") or "")
                                if (new_p and new_p != old_p) or (new_t and new_t != old_t):
                                    meaningful[p_k] = meta_v
                            if meaningful:
                                any_hydrated = True
                                self.jf_signals.folderMetadataReady.emit(folder_p, meaningful)

                    if any_hydrated:
                        self.signals.requestRefresh.emit()
                except Exception:
                    pass
                finally:
                    self._jf_poll_in_flight = False

            self._run_bg_task(_lightweight_hub_poll)
            return

        if cur_p in ("recent://", "trash://", "favorites://") or not os.path.isdir(cur_p):
            return
        total = self.file_model.rowCount()
        if total <= 0:
            return
        entries_snapshot = []
        for r in range(total):
            ent = self.file_model.get_entry_at(r)
            if ent and not ent.get("is_missing_episode"):
                entries_snapshot.append(dict(ent))
        if entries_snapshot:
            self._jf_poll_in_flight = True

            def _folder_poll_worker():
                try:
                    results = self.jf_bridge.sync_directory_items_sync(cur_p, entries_snapshot)
                    if results:
                        self.jf_signals.folderMetadataReady.emit(cur_p, results)
                except Exception:
                    pass
                finally:
                    self._jf_poll_in_flight = False

            self._run_bg_task(_folder_poll_worker)

    @Slot()
    def syncJellyfinAndRefresh(self):
        """Fast shortcut (Ctrl+R) to force-sync Jellyfin and refresh Find immediately."""
        self.config_mgr.reload_progress_from_disk()
        self.jf_bridge.reload_cache_from_disk(force=True)
        self._folder_summary_cache.clear()
        if self.jf_bridge.is_enabled:
            self.jf_bridge._server_online = True
            self.jf_bridge._last_fail_ts = 0.0
            self.jf_bridge.clear_sync_cooldowns()
            self.toastMessage.emit("🔄 Syncing latest progress & metadata with Jellyfin...")
        else:
            self.toastMessage.emit("⟳ Refreshed folder")
        if str(self._current_path) == "mediahub://":
            self.refreshMediaHub(force_poster_sync=True)
        else:
            self.refresh()
            if self.isMediaLibraryView:
                self.mediaLibraryStateChanged.emit()

    # ==========================================================================
    # Jellyfin Server Settings & Metadata Sync
    # ==========================================================================

    @Property(bool, notify=jellyfinConfigChanged)
    def jellyfinEnabled(self) -> bool:
        return bool(self.config_mgr.get("jellyfin_enabled", True))

    @Property(str, notify=jellyfinConfigChanged)
    def jellyfinUrl(self) -> str:
        return str(self.config_mgr.get("jellyfin_url", "http://localhost:8096"))

    @Property(str, notify=jellyfinConfigChanged)
    def jellyfinToken(self) -> str:
        return str(self.config_mgr.get("jellyfin_token", ""))

    @Property(bool, notify=jellyfinConfigChanged)
    def jellyfinStreamMode(self) -> bool:
        return bool(self.config_mgr.get("jellyfin_stream_mode", False))

    @Property(bool, notify=jellyfinConfigChanged)
    def showSeriesPosters(self) -> bool:
        return bool(self.config_mgr.get("show_series_posters", True))

    @Slot(bool)
    def setShowSeriesPosters(self, enabled: bool):
        if bool(self.config_mgr.get("show_series_posters", True)) != bool(enabled):
            self.config_mgr.set("show_series_posters", bool(enabled))
            self.jellyfinConfigChanged.emit()

    @Property(bool, notify=mediaHubConfigChanged)
    def showMissingAiringEpisodes(self) -> bool:
        return bool(self.config_mgr.get("show_missing_airing_episodes", True))

    @Slot(bool)
    def setShowMissingAiringEpisodes(self, enabled: bool):
        if bool(self.config_mgr.get("show_missing_airing_episodes", True)) != bool(enabled):
            self.config_mgr.set("show_missing_airing_episodes", bool(enabled))
            self.mediaHubConfigChanged.emit()
            self.refresh()

    @Property(list, notify=seasonStateChanged)
    def availableSeasons(self) -> list:
        return self._available_seasons

    @Property(int, notify=seasonStateChanged)
    def selectedSeason(self) -> int:
        return self._selected_season

    @Slot(int)
    def setSelectedSeason(self, season_num: int):
        s_val = int(season_num)
        if self._selected_season == s_val:
            return
        self._selected_season = s_val
        self.seasonStateChanged.emit()
        if self._all_loaded_entries and self._all_loaded_context == str(self._current_path):
            filtered = self._filter_entries_by_season(self._all_loaded_entries, self._selected_season)
            self.file_model.set_entries(filtered, context_key=self._all_loaded_context, force_reset=True)

    def _filter_entries_by_season(self, entries: list, season_num: int) -> list:
        if season_num < 0 or not self._available_seasons:
            return list(entries)
        out = []
        for e in entries:
            if e.get("is_dir"):
                out.append(e)
            else:
                e_s = e.get("season_num", -1)
                if e_s == season_num or e_s == -1:
                    out.append(e)
        return out

    def _detect_season_number(self, filename: str, jf_meta: dict) -> int:
        if jf_meta and jf_meta.get("season_number") is not None:
            try:
                return int(jf_meta["season_number"])
            except Exception:
                pass
        return -1

    def _find_airing_id_for_folder(self, folder_path: str) -> str:
        norm_f = os.path.abspath(folder_path)
        links = dict(self.config_mgr.get("airing_links", {}) or {})
        for aid_str, l_path in links.items():
            if not l_path:
                continue
            norm_l = os.path.abspath(l_path)
            if norm_f == norm_l or norm_f.startswith(norm_l.rstrip(os.sep) + os.sep):
                return str(aid_str)
        return ""

    @Slot(bool, str, str, bool)
    def saveJellyfinConfig(self, enabled: bool, url: str, token: str, stream_mode: bool):
        self.config_mgr.set("jellyfin_enabled", bool(enabled))
        self.config_mgr.set("jellyfin_url", url.strip().rstrip("/"))
        self.config_mgr.set("jellyfin_token", token.strip())
        self.config_mgr.set("jellyfin_stream_mode", bool(stream_mode))
        self.jellyfinConfigChanged.emit()
        self.toastMessage.emit("✔ Saved Jellyfin settings")
        if self.isMediaLibraryView:
            self.refresh()

    @Slot(str, str, result=str)
    def testJellyfinConnection(self, url: str, token: str) -> str:
        ok, msg = self.jf_bridge.test_connection_sync(url, token)
        self.jellyfinConfigChanged.emit()
        self.toastMessage.emit(msg)
        if ok and self.isMediaLibraryView:
            self.refresh()
        return msg

    def _on_jellyfin_folder_metadata_ready(self, folder_path: str, meta_map: dict):
        for fpath, meta in meta_map.items():
            self.media_hub_model.update_jellyfin_in_place(fpath, meta)
        if str(self._current_path) != folder_path:
            return
        self.mediaLibraryStateChanged.emit()
        for fpath, meta in meta_map.items():
            self.file_model.update_jellyfin_metadata(
                fpath,
                meta.get("title", ""),
                meta.get("overview", ""),
                meta.get("progress"),
                meta.get("watched"),
                meta.get("rating"),
                meta.get("poster", "")
            )
            if self._selected_item.get("path") == fpath:
                updated = dict(self._selected_item)
                if meta.get("title"):
                    updated["episode_title"] = meta["title"]
                if meta.get("overview"):
                    updated["overview"] = meta["overview"]
                if meta.get("rating"):
                    updated["rating"] = str(meta["rating"])
                if meta.get("poster"):
                    updated["poster"] = meta["poster"]
                self._selected_item = updated
                self.selectedItemChanged.emit()

        # Re-evaluate seasons strictly from Jellyfin metadata once background sync finishes
        if self._all_loaded_context == folder_path and self._all_loaded_entries:
            in_lib, is_movie = self._check_path_in_media_library(folder_path)
            if in_lib and not is_movie:
                season_counts = {}
                for e in self._all_loaded_entries:
                    if e.get("is_dir"):
                        continue
                    p_str = e.get("path", "")
                    m_info = meta_map.get(p_str) or self.jf_bridge.get_cached_item(p_str)
                    sn = self._detect_season_number(e.get("name", ""), m_info)
                    e["season_num"] = sn
                    if sn >= 0:
                        season_counts[sn] = season_counts.get(sn, 0) + 1

                if len(season_counts) > 1:
                    new_seasons = [
                        {"season": sn, "label": ("Specials" if sn == 0 else f"Season {sn}"), "count": season_counts[sn]}
                        for sn in sorted(season_counts.keys())
                    ]
                    auto_season = self._selected_season if self._selected_season in season_counts else new_seasons[0]["season"]
                    if self._selected_season not in season_counts:
                        res_ep = self._find_resume_episode_in_folder(folder_path)
                        if res_ep:
                            for e in self._all_loaded_entries:
                                if e.get("path") == res_ep and int(e.get("season_num", -1)) in season_counts:
                                    auto_season = int(e["season_num"])
                                    break
                    self._available_seasons = new_seasons
                    self._selected_season = auto_season
                    self.seasonStateChanged.emit()
                    filtered = self._filter_entries_by_season(self._all_loaded_entries, self._selected_season)
                    self.file_model.set_entries(filtered, context_key=folder_path)
                elif self._available_seasons or self._selected_season != -1:
                    self._available_seasons = []
                    self._selected_season = -1
                    self.seasonStateChanged.emit()
                    self.file_model.set_entries(list(self._all_loaded_entries), context_key=folder_path)

    def _on_mpv_progress_updated(self, file_path_str: str, pos: float, duration: float, is_done: bool):
        if self._anonymous_mode:
            return
        updated = self.config_mgr.set_media_progress(file_path_str, pos, duration, watched=is_done)
        self.jf_bridge.update_local_cached_progress(file_path_str, pos, duration, updated["watched"])
        self.file_model.update_media_progress(file_path_str, updated["progress"], updated["watched"])
        self.media_hub_model.update_progress_in_place(file_path_str, updated["progress"], updated["watched"])

    def _on_mpv_external_sub_detected(self, file_path_str: str, sub_path_str: str):
        if self._anonymous_mode:
            return
        self.config_mgr.set_media_external_sub(file_path_str, sub_path_str)

    @Slot(str)
    def clearMediaEntryCache(self, target_path_str: str):
        if not target_path_str or not os.path.exists(target_path_str):
            return
        norm_p = os.path.abspath(target_path_str)
        self.thumb_mgr.remove_thumbnail_for_path(norm_p)
        prefix = norm_p.rstrip(os.sep) + os.sep
        for k in list(self.thumb_mgr.folder_cache.keys()):
            if k == norm_p or k.startswith(prefix):
                self.thumb_mgr.folder_cache.pop(k, None)
        for k in list(self.thumb_mgr.requested):
            if k == norm_p or k.startswith(prefix):
                self.thumb_mgr.requested.discard(k)
        for k in list(self.thumb_mgr.requested_folders):
            if k == norm_p or k.startswith(prefix):
                self.thumb_mgr.requested_folders.discard(k)
        for k in list(self.config_mgr._hdr_cache.keys()):
            if k == norm_p or k.startswith(prefix):
                self.config_mgr._hdr_cache.pop(k, None)
        self.config_mgr.save_hdr_cache()
        parent_norm = os.path.dirname(norm_p)
        for cache_dict in (self._folder_summary_cache, self._media_info_cache, self._ep_quick_details_cache):
            for k in list(cache_dict.keys()):
                if k == norm_p or k.startswith(prefix) or k == parent_norm:
                    cache_dict.pop(k, None)
        self.jf_bridge.clear_cache_for_path(norm_p)
        self.jf_bridge.clear_sync_cooldowns()
        self._broadcast_shared_cache_invalidation(cleared_paths=[norm_p], full_clear=False)
        self.cacheSizeChanged.emit()
        self.mediaLibraryStateChanged.emit()
        self.toastMessage.emit(f"🧹 Cleared local cache for '{Path(norm_p).name}' — Refreshing from server...")
        self.syncJellyfinAndRefresh()

    def _on_mpv_hdr_session_ended(self, pid: int):
        self._active_hdr_pids.discard(pid)
        if not self._active_hdr_pids:
            _run_toggle_hdr_script("--off")

    def _write_system_mpv_conf(self, hdr_mode: bool = False) -> str:
        """
        Completely replaces ~/.config/mpv/mpv.conf by merging:
        1) 'Both' (Shared Base & Subtitles)
        2) 'SDR' (when hdr_mode=False) OR 'HDR' (when hdr_mode=True)
        Any key redefined in SDR or HDR cleanly overrides the key from 'Both'!
        """
        shader_cache = self.config_mgr.cache_dir / "mpv_shaders"
        shader_cache.mkdir(parents=True, exist_ok=True)
        fonts_dir = str(Path.home() / ".local" / "share" / "fonts")

        def _format_vars(text: str) -> str:
            return text.replace("{shader_cache}", str(shader_cache)).replace("{fonts_dir}", fonts_dir)

        both_raw = _format_vars(self.getMpvBothConfig())
        mode_raw = _format_vars(self.getMpvHdrConfig() if hdr_mode else self.getMpvSdrConfig())

        def _normalize_key(k: str) -> str:
            return k.strip().replace("_", "-")

        mode_lines = []
        overridden_keys = set()
        in_named_profile = False
        for raw_ln in mode_raw.splitlines():
            ln = raw_ln.strip()
            if not ln or ln.startswith("#"):
                continue
            if ln.startswith("["):
                in_named_profile = True
            elif not in_named_profile and ln.lower().startswith(("profile-cond=", "profile_cond=")):
                # Bare profile-cond outside a named [profile] corrupts [default] in mpv 0.42!
                continue
            if "=" in ln and not ln.startswith("["):
                k = _normalize_key(ln.split("=", 1)[0])
                overridden_keys.add(k)
            mode_lines.append(ln)

        final_lines = []
        seen_both_keys = set()
        for raw_ln in both_raw.splitlines():
            ln = raw_ln.strip()
            if not ln or ln.startswith("#"):
                continue
            if ln in ("input-default-bindings=no", "input_default_bindings=no"):
                ln = "input-default-bindings=yes"
            elif ln in ("input-vo-keyboard=no", "input_vo_keyboard=no"):
                ln = "input-vo-keyboard=yes"

            if "=" in ln and not ln.startswith("["):
                k = _normalize_key(ln.split("=", 1)[0])
                seen_both_keys.add(k)
                if k in overridden_keys:
                    continue
            final_lines.append(ln)

        all_keys = seen_both_keys | overridden_keys
        if "input-default-bindings" not in all_keys:
            final_lines.append("input-default-bindings=yes")
        if "input-vo-keyboard" not in all_keys:
            final_lines.append("input-vo-keyboard=yes")
        if "save-position-on-quit" not in all_keys:
            final_lines.append("save-position-on-quit=yes")
        if "osd-on-seek" not in all_keys:
            final_lines.append("osd-on-seek=no")

        if mode_lines:
            final_lines.append("")
            final_lines.extend(mode_lines)

        find_mpv_conf = self.config_mgr.config_dir / "mpv_find.conf"
        try:
            with open(find_mpv_conf, "w", encoding="utf-8") as f:
                f.write("\n".join(final_lines) + "\n")
        except Exception:
            pass
        return str(find_mpv_conf)

    def _launch_in_mpv_with_tracking(self, file_path_str: str, hdr_mode: bool = None):
        ordered_videos = []
        abs_clicked = os.path.abspath(file_path_str)
        cur_p_str = str(self._current_path)
        if cur_p_str not in ("mediahub://", "favorites://", "recent://") and not cur_p_str.startswith("analyzer://"):
            total_rows = self.file_model.rowCount()
            for r in range(total_rows):
                ent = self.file_model.get_entry_at(r)
                if ent and not ent.get("is_dir") and Path(ent["name"]).suffix.lower() in VIDEO_EXTS:
                    ordered_videos.append(os.path.abspath(ent["path"]))

        def _worker():
            use_hdr = hdr_mode
            if use_hdr is None:
                use_hdr = False
                in_lib, _ = self._check_path_in_media_library(abs_clicked)
                if in_lib and self._auto_play_hdr:
                    try:
                        mtime = os.path.getmtime(abs_clicked)
                        cached_hdr = self.config_mgr.get_cached_hdr(abs_clicked, mtime)
                        if cached_hdr is None:
                            cached_hdr = detect_video_hdr_sync(abs_clicked)
                            self.config_mgr.set_cached_hdr(abs_clicked, mtime, cached_hdr)
                            self.signals.hdrStatusDetected.emit(abs_clicked, cached_hdr)
                        use_hdr = bool(cached_hdr)
                    except Exception:
                        use_hdr = False

            if use_hdr:
                _run_toggle_hdr_script("--on")

            rt_dir = _get_secure_runtime_dir()
            base_id = f"find_mpv_{os.getpid()}_{int(time.time() * 1000)}"
            sock_path = str(rt_dir / f"{base_id}.sock")
            meta_path = str(rt_dir / f"{base_id}.json")
            conf_file = self._write_system_mpv_conf(hdr_mode=bool(use_hdr))
            saved = dict(self.config_mgr.get_media_progress(abs_clicked))

            if saved.get("watched", False):
                try:
                    md5_hex = hashlib.md5(abs_clicked.encode("utf-8")).hexdigest().upper()
                    for wl_f in (
                        Path.home() / ".local" / "state" / "mpv" / "watch_later" / md5_hex,
                        Path.home() / ".config" / "mpv" / "watch_later" / md5_hex,
                    ):
                        if wl_f.exists():
                            wl_f.unlink()
                except Exception:
                    pass

            jf_session_meta = {}
            if self.jf_bridge.is_enabled and not self._anonymous_mode:
                jf_session_meta = self.jf_bridge.resolve_item_for_playback_sync(abs_clicked)
                if jf_session_meta:
                    local_pos = float(saved.get("position", 0.0) or 0.0)
                    srv_pos = float(jf_session_meta.get("position", 0.0) or 0.0)
                    if srv_pos > local_pos and not jf_session_meta.get("watched", False) and not saved.get("watched", False):
                        saved["position"] = srv_pos
            elif self._anonymous_mode:
                cached_local_jf = self.jf_bridge.get_cached_item(abs_clicked)
                if cached_local_jf and cached_local_jf.get("chapters"):
                    jf_session_meta = {"chapters": cached_local_jf.get("chapters", []), "title": cached_local_jf.get("title", "")}

            initial_pos = 0.0
            if not saved.get("watched", False) and saved.get("position", 0.0) > 5.0:
                initial_pos = float(saved["position"])

            cmd = [
                "mpv",
                f"--include={conf_file}",
                f"--input-ipc-server={sock_path}",
                "--no-resume-playback",
                "--script-opts-append=iosd-from_find=yes"
            ]
            if self._mpv_auto_fullscreen:
                cmd.append("--fs")
            if self._anonymous_mode:
                cmd.append("--no-save-position-on-quit")
            in_media_lib, is_movie_entity = self._check_path_in_media_library(abs_clicked)
            jf_cached_entity = self.jf_bridge.get_cached_item(abs_clicked) or {}
            is_media_library_item = bool(in_media_lib or jf_cached_entity.get("item_id"))
            is_standalone_playback = not is_media_library_item
            if is_standalone_playback:
                cmd.append("--script-opts-append=iosd-force_standalone=yes")
            parent_d_name = os.path.basename(os.path.dirname(abs_clicked)).lower()
            is_movie_by_folder = any(k in parent_d_name for k in ("movie", "movies", "film", "films", "أفلام", "افلام"))
            is_movie_playback = bool(is_movie_entity or is_movie_by_folder or jf_cached_entity.get("item_type") == "Movie")
            parent_d = os.path.dirname(abs_clicked)

            if is_movie_playback or is_standalone_playback:
                # Treat movies and non-media-library videos as independent standalone entities
                vids = [abs_clicked]
            else:
                # Always discover real video files directly from parent_d so MPV never inherits stale/Date-Modified UI order
                # or misses sibling episodes when launched from mediahub://!
                try:
                    vids = [
                        os.path.abspath(os.path.join(parent_d, fn))
                        for fn in os.listdir(parent_d)
                        if not fn.startswith(".")
                        and Path(fn).suffix.lower() in VIDEO_EXTS
                        and os.path.isfile(os.path.join(parent_d, fn))
                    ]
                    if abs_clicked not in vids:
                        vids.append(abs_clicked)
                except Exception:
                    vids = list(ordered_videos) if abs_clicked in ordered_videos else [abs_clicked]

                # If any episode in this folder is missing Jellyfin metadata, hydrate the entire folder in one fast call
                # before writing the M3U8 playlist so iOSD gets exact titles & chapters on frame 0!
                if self.jf_bridge.is_enabled and not self._anonymous_mode:
                    uncached_vids = [
                        {"path": vp, "name": os.path.basename(vp), "is_dir": False, "is_movie_item": False}
                        for vp in vids
                        if not self.jf_bridge.get_cached_item(vp)
                    ]
                    if uncached_vids:
                        try:
                            self.jf_bridge.sync_directory_items_sync(parent_d, uncached_vids)
                        except Exception:
                            pass

            # Fetch AniList/Jikan episode titles fallback if this folder is linked in Airing Tracker
            airing_ep_titles = {}
            if not is_movie_playback and not is_standalone_playback:
                airing_aid = self._find_airing_id_for_folder(parent_d)
                if airing_aid:
                    scheds = self.airing_tracker._load_json(self.airing_tracker.schedules_file)
                    if isinstance(scheds.get(airing_aid), dict):
                        airing_ep_titles = dict(scheds[airing_aid].get("episode_titles") or {})

            if is_standalone_playback:
                playlist_m3u_or_file, start_idx, stream_to_local, sorted_vids_for_thumbs = abs_clicked, 0, {}, [abs_clicked]
            else:
                playlist_m3u_or_file, start_idx, stream_to_local, sorted_vids_for_thumbs = self.jf_bridge.build_sorted_m3u8_playlist(
                    abs_clicked,
                    vids,
                    base_id=base_id,
                    airing_ep_titles=airing_ep_titles,
                    is_movie=is_movie_playback
                )
            thumbs_manifest = ""
            if not is_movie_playback and not is_standalone_playback and len(sorted_vids_for_thumbs) > 1:
                thumbs_manifest = self.jf_bridge.prepare_mpv_thumbs_manifest(
                    sorted_vids_for_thumbs,
                    self.thumb_mgr,
                    base_id,
                    airing_ep_titles=airing_ep_titles
                )
                if thumbs_manifest:
                    cmd.append(f"--script-opts-append=iosd-thumbs_manifest={thumbs_manifest}")

            # Shared temporary sync log between Find and MPV
            try:
                xdg_c = os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache"))
                sync_log_p = Path(xdg_c) / "find" / "find_mpv_sync.log"
                sync_log_p.parent.mkdir(parents=True, exist_ok=True)
                with open(sync_log_p, "w", encoding="utf-8") as slf:
                    slf.write(f"=== [{datetime.now().strftime('%H:%M:%S')}] [FIND] LAUNCH ===\n")
                    slf.write(f"[FIND] clicked={abs_clicked}\n")
                    slf.write(f"[FIND] is_movie={is_movie_playback} in_media_lib={in_media_lib} standalone={is_standalone_playback} start_idx={start_idx} playlist={playlist_m3u_or_file}\n")
                    slf.write(f"[FIND] thumbs_manifest={thumbs_manifest}\n")
                    if thumbs_manifest and os.path.exists(thumbs_manifest):
                        m_data = json.loads(Path(thumbs_manifest).read_text(encoding="utf-8"))
                        slf.write(f"[FIND] manifest.series_name={m_data.get('series_name')} count={len(m_data.get('episodes', []))}\n")
                        for ep_item in m_data.get("episodes", []):
                            slf.write(
                                f"  -> idx={ep_item.get('index')} ep_num={ep_item.get('ep_num')} "
                                f"header={ep_item.get('header')} | title={ep_item.get('title')} | path={os.path.basename(ep_item.get('path', ''))}\n"
                            )
            except Exception:
                pass

            if str(playlist_m3u_or_file).endswith(".m3u8"):
                # Never pass --sub-file globally on a playlist; media_daemon attaches per-episode subs via IPC!
                cmd.append(f"--playlist={playlist_m3u_or_file}")
                cmd.append(f"--playlist-start={start_idx}")
            else:
                loaded_initial_subs = set()
                ext_sub = saved.get("ext_sub", "")
                if ext_sub and os.path.exists(ext_sub):
                    cmd.append(f"--sub-file={ext_sub}")
                    loaded_initial_subs.add(os.path.abspath(ext_sub))
                for auto_sub in find_matching_external_subs_for_video(abs_clicked):
                    if auto_sub not in loaded_initial_subs:
                        cmd.append(f"--sub-file={auto_sub}")
                        loaded_initial_subs.add(auto_sub)
                if is_movie_playback:
                    clean_single_title = self.jf_bridge.format_iosd_media_title(
                        abs_clicked,
                        airing_ep_titles=airing_ep_titles,
                        is_movie=True
                    )
                    if clean_single_title:
                        cmd.append(f"--force-media-title={clean_single_title}")
                if initial_pos > 5.0:
                    cmd.append(f"--start={initial_pos:.2f}")
                cmd.append(playlist_m3u_or_file)

            self._ensure_media_daemon_running()

            try:
                with open(meta_path, "w", encoding="utf-8") as mf:
                    json.dump({
                        "file_path": abs_clicked,
                        "playlist_file": playlist_m3u_or_file if str(playlist_m3u_or_file).endswith(".m3u8") else "",
                        "hdr_mode": bool(use_hdr),
                        "initial_pos": initial_pos,
                        "initial_seek_done": False,
                        "anonymous_mode": bool(self._anonymous_mode),
                        "jellyfin": {} if self._anonymous_mode else jf_session_meta,
                        "stream_to_local": stream_to_local
                    }, mf)
                try:
                    os.chmod(meta_path, 0o600)
                except OSError:
                    pass
            except Exception:
                pass

            xdg_cache = os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache"))
            log_dir = Path(xdg_cache) / "find"
            log_dir.mkdir(parents=True, exist_ok=True)
            mpv_native_log = log_dir / "mpv_native.log"
            launch_log = log_dir / "mpv_launch.log"

            cmd_with_log = list(cmd)
            cmd_with_log.insert(1, f"--log-file={mpv_native_log}")

            try:
                with open(launch_log, "a", encoding="utf-8") as lf:
                    lf.write(f"\n=== [{datetime.now().isoformat()}] LAUNCH MPV ===\n")
                    lf.write(f"Target: {abs_clicked}\n")
                    lf.write(f"CMD: {' '.join(cmd_with_log)}\n")
                    if str(playlist_m3u_or_file).endswith(".m3u8") and os.path.exists(playlist_m3u_or_file):
                        lf.write("--- M3U8 CONTENT ---\n")
                        lf.write(Path(playlist_m3u_or_file).read_text(encoding="utf-8", errors="replace"))
                        lf.write("--------------------\n")
                    if thumbs_manifest and os.path.exists(thumbs_manifest):
                        lf.write(f"Thumbs Manifest: {thumbs_manifest}\n")
            except Exception:
                pass

            proc = subprocess.Popen(
                cmd_with_log,
                start_new_session=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )

            def _watch_early_exit(p=proc, lpath=launch_log, nlog=mpv_native_log):
                time.sleep(1.5)
                rc = p.poll()
                if rc is not None and rc != 0:
                    try:
                        with open(lpath, "a", encoding="utf-8") as lf:
                            lf.write(f"!!! MPV CRASHED / EXITED EARLY WITH CODE {rc} !!!\n")
                            if nlog.exists():
                                lines = nlog.read_text(encoding="utf-8", errors="replace").splitlines()[-40:]
                                lf.write("\n".join(lines) + "\n")
                    except Exception:
                        pass
                    self.toastMessage.emit(f"⚠️ MPV exited with code {rc} — check ~/.cache/find/mpv_native.log")

            self._run_bg_task(_watch_early_exit)

            # Avoid duplicate MPV tracking when background media daemon is alive; run in-app monitor only as fallback
            if not self._is_daemon_process_alive():
                if use_hdr:
                    self._active_hdr_pids.add(int(proc.pid))
                monitor = MpvSessionMonitorTask(
                    abs_clicked,
                    sock_path,
                    proc,
                    bool(use_hdr),
                    initial_pos,
                    self.config_mgr.get_media_progress,
                    self.signals,
                    jf_session_meta,
                    stream_to_local
                )
                QThreadPool.globalInstance().start(monitor)

        QThreadPool.globalInstance().start(_worker)

    def _tab_title_for_path(self, path_str: str) -> str:
        if path_str.startswith("analyzer://"):
            sub_p = path_str[11:] or "/"
            name = "Root /" if sub_p == "/" else (Path(sub_p).name or sub_p)
            return f"📊 {name}"
        if path_str == "mediahub://":
            return "Media Hub"
        if path_str == "favorites://":
            return "Favorites"
        if path_str == "recent://":
            return "Recently Added"
        if path_str == "trash://":
            return "Trash"
        if path_str == str(Path.home()):
            return "Home"
        if path_str == "/":
            return "Root /"
        name = Path(path_str).name
        return name if name else path_str

    def _save_session_state(self):
        if getattr(self, "_launched_as_picker", False) or getattr(self, "_launched_as_mediahub", False):
            return
        self._session_save_debounce.start()

    def _flush_session_state(self):
        if getattr(self, "_launched_as_picker", False) or getattr(self, "_launched_as_mediahub", False):
            return
        serialized_tabs = [
            {"path": t.get("path", str(Path.home())), "title": t.get("title", "Home")}
            for t in self._tabs
        ]
        snapshot = {"tabs": serialized_tabs, "active_index": self._active_tab_index}
        self._run_bg_task(lambda: self.config_mgr.set("last_session", snapshot))

    def _sync_current_tab_state(self):
        if 0 <= self._active_tab_index < len(self._tabs):
            tab = self._tabs[self._active_tab_index]
            tab["path"] = str(self._current_path)
            tab["title"] = self._tab_title_for_path(str(self._current_path))
            tab["history"] = list(self._history)
            tab["history_idx"] = self._history_idx
            self._save_session_state()
            self.tabsChanged.emit()

    @Property(list, notify=tabsChanged)
    def tabs(self):
        out = []
        for idx, t in enumerate(self._tabs):
            out.append({
                "index": idx,
                "title": t["title"],
                "path": t["path"],
                "active": idx == self._active_tab_index
            })
        return out

    @Property(int, notify=tabsChanged)
    def activeTabIndex(self):
        return self._active_tab_index

    @Slot()
    @Slot(str)
    def addTab(self, path_str: str = ""):
        raw_t = path_str if path_str else str(self._current_path)
        if raw_t.startswith("unmounted://"):
            self.mountDrive(raw_t, True)
            return
        if self._search_visible:
            self.hideSearchOverlay()
        target = raw_t
        if target not in ("recent://", "trash://", "favorites://", "mediahub://") and not target.startswith("analyzer://"):
            target = os.path.expanduser(os.path.expandvars(target))
            if target.startswith("file://"):
                target = QUrl(target).toLocalFile() or target[7:]
            target = os.path.abspath(target)
            if not os.path.exists(target) or not os.path.isdir(target):
                target = str(Path.home())

        self._sync_current_tab_state()
        new_tab = {
            "path": target,
            "title": self._tab_title_for_path(target),
            "history": [target],
            "history_idx": 0
        }
        self._tabs.append(new_tab)
        self._active_tab_index = len(self._tabs) - 1
        self._history = list(new_tab["history"])
        self._history_idx = 0
        self.load_directory(target)
        self._update_history_state()
        self.tabsChanged.emit()

    @Slot(int)
    def switchTab(self, index: int):
        if not (0 <= index < len(self._tabs)) or index == self._active_tab_index:
            return
        self._sync_current_tab_state()
        self._active_tab_index = index
        tab = self._tabs[index]
        self._history = list(tab["history"])
        self._history_idx = tab["history_idx"]
        self.load_directory(tab["path"])
        self._update_history_state()
        self.tabsChanged.emit()

    @Slot(int)
    def closeTab(self, index: int):
        if len(self._tabs) <= 1:
            self.navigateTo(str(Path.home()))
            return
        if not (0 <= index < len(self._tabs)):
            return
        self._tabs.pop(index)
        if self._active_tab_index >= len(self._tabs):
            self._active_tab_index = len(self._tabs) - 1
        elif index < self._active_tab_index:
            self._active_tab_index -= 1

        tab = self._tabs[self._active_tab_index]
        self._history = list(tab["history"])
        self._history_idx = tab["history_idx"]
        self.load_directory(tab["path"])
        self._update_history_state()
        self.tabsChanged.emit()

    @Slot()
    def nextTab(self):
        if len(self._tabs) > 1:
            self.switchTab((self._active_tab_index + 1) % len(self._tabs))

    @Slot(int, int)
    def moveTab(self, from_idx: int, to_idx: int):
        if not (0 <= from_idx < len(self._tabs)) or not (0 <= to_idx < len(self._tabs)):
            return
        if from_idx == to_idx:
            return
        self._sync_current_tab_state()
        item = self._tabs.pop(from_idx)
        self._tabs.insert(to_idx, item)
        if self._active_tab_index == from_idx:
            self._active_tab_index = to_idx
        elif from_idx < self._active_tab_index <= to_idx:
            self._active_tab_index -= 1
        elif to_idx <= self._active_tab_index < from_idx:
            self._active_tab_index += 1
        self.tabsChanged.emit()

    @Slot(int)
    def detachTabToNewWindow(self, index: int):
        if not (0 <= index < len(self._tabs)):
            return
        target_path = self._tabs[index].get("path", str(Path.home()))
        if target_path in ("recent://", "trash://"):
            target_path = str(Path.home())
        main_script = Path(__file__).resolve().parent.parent / "main.py"
        cmd_detach = [sys.executable, "--new-window", target_path] if getattr(sys, "frozen", False) else [sys.executable, str(main_script), "--new-window", target_path]
        try:
            subprocess.Popen(
                cmd_detach,
                start_new_session=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            if len(self._tabs) > 1:
                self.closeTab(index)
        except Exception:
            pass

    @Slot(str, str, str)
    def startSystemDrag(self, file_path_str: str, display_name: str = "", icon_glyph: str = "📄"):
        if getattr(self, "_drag_in_progress", False):
            return
        p = Path(file_path_str)
        if not p.exists():
            return
        targets = list(self._selected_paths) if (file_path_str in self._selected_paths and len(self._selected_paths) > 1) else [file_path_str]
        valid_paths = [Path(fp).resolve() for fp in targets if os.path.exists(fp)]
        if not valid_paths:
            return

        self._drag_in_progress = True

        def _exec_deferred_drag():
            try:
                app_inst = QGuiApplication.instance()
                dpr = app_inst.primaryScreen().devicePixelRatio() if (app_inst and app_inst.primaryScreen()) else 1.0
                drag_parent = app_inst.focusWindow() if (app_inst and app_inst.focusWindow()) else self
                drag = QDrag(drag_parent)
                mime = QMimeData()
                urls = [QUrl.fromLocalFile(str(vp)) for vp in valid_paths]
                mime.setUrls(urls)
                mime.setText("\n".join(str(vp) for vp in valid_paths))
                drag.setMimeData(mime)

                label = f"{len(valid_paths)} items selected" if len(valid_paths) > 1 else (display_name if display_name else p.name)
                if len(label) > 26:
                    label = label[:23] + "..."
                w_px, h_px = int(228 * dpr), int(40 * dpr)
                pm = QPixmap(w_px, h_px)
                pm.setDevicePixelRatio(dpr)
                pm.fill(Qt.GlobalColor.transparent)
                painter = QPainter(pm)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setBrush(QColor(30, 30, 36, 240))
                painter.setPen(QColor(self.accentColor))
                painter.drawRoundedRect(1, 1, 226, 38, 8, 8)
                painter.setPen(QColor(248, 250, 252))
                font = QFont()
                font.setPixelSize(13)
                font.setBold(True)
                painter.setFont(font)
                painter.drawText(12, 25, f"{icon_glyph}  {label}")
                painter.end()
                drag.setPixmap(pm)
                drag.setHotSpot(pm.rect().topLeft())

                drag.exec(Qt.DropAction.CopyAction | Qt.DropAction.MoveAction | Qt.DropAction.LinkAction)
            except Exception:
                pass
            finally:
                self._drag_in_progress = False

        QTimer.singleShot(0, _exec_deferred_drag)

    @Slot(str, str, result=bool)
    def isSameFilesystem(self, path_a: str, path_b: str) -> bool:
        try:
            if not path_a or not path_b:
                return False
            return os.stat(path_a).st_dev == os.stat(path_b).st_dev
        except OSError:
            return False

    @Slot(list, str, result=list)
    def filterValidDropSources(self, urls_list: list, dest_dir_str: str) -> list:
        """Filters out any source files that already reside directly inside dest_dir_str."""
        if not dest_dir_str or dest_dir_str == "recent://":
            return []
        if dest_dir_str == "trash://":
            valid_trash = []
            for raw_u in urls_list:
                u = str(raw_u).strip()
                if u.startswith("file://"):
                    u = QUrl(u).toLocalFile() or u[7:]
                if u and os.path.exists(u):
                    abs_u = os.path.abspath(u)
                    if abs_u not in PROTECTED_SYSTEM_PATHS and abs_u not in valid_trash:
                        valid_trash.append(abs_u)
            return valid_trash
        try:
            dest_resolved = os.path.abspath(dest_dir_str)
        except Exception:
            return []

        valid = []
        for raw_u in urls_list:
            u = str(raw_u).strip()
            if not u:
                continue
            if u.startswith("file://"):
                u = QUrl(u).toLocalFile() or u[7:]
            if not u or not os.path.exists(u):
                continue
            src_abs = os.path.abspath(u)
            src_parent = os.path.dirname(src_abs)
            # Ignore dropping an item into its own current parent directory or onto itself
            if src_abs == dest_resolved or src_parent == dest_resolved:
                continue
            # Ignore dropping a parent folder into its own subfolder
            if dest_resolved.startswith(src_abs.rstrip(os.sep) + os.sep):
                continue
            if src_abs not in valid:
                valid.append(src_abs)
        return valid

    @Property(bool, notify=transparentBlurChanged)
    def transparentBlur(self):
        return self._transparent_blur

    @transparentBlur.setter
    def transparentBlur(self, val: bool):
        if self._transparent_blur != val:
            self._transparent_blur = val
            self.config_mgr.set("transparent_blur", val)
            self.transparentBlurChanged.emit()

    @Property(list, notify=breadcrumbsChanged)
    def breadcrumbs(self):
        if str(self._current_path).startswith("analyzer://"):
            real_p = str(self._current_path)[11:] or "/"
            parts = []
            try:
                p = Path(real_p)
                full = list(reversed(p.parents)) + [p]
                for idx, item in enumerate(full):
                    nm = item.name if item.name else "/"
                    if idx == 0:
                        nm = "📊 Root" if nm == "/" else f"📊 {nm}"
                    parts.append({"name": nm, "path": f"analyzer://{str(item)}"})
            except Exception:
                parts = [{"name": f"📊 {real_p}", "path": str(self._current_path)}]
            return parts
        if str(self._current_path) == "mediahub://":
            return [{"name": "🎬 Media Hub", "path": "mediahub://"}]
        if str(self._current_path) == "favorites://":
            return [{"name": "⭐ Favorites", "path": "favorites://"}]
        if str(self._current_path) == "recent://":
            return [{"name": "Recently Added", "path": "recent://"}]
        if str(self._current_path) == "trash://":
            return [{"name": "Trash (All Drives)", "path": "trash://"}]

        parts = []
        try:
            p = Path(self._current_path)
            parents = list(reversed(p.parents))
            full = parents + [p]

            for item in full:
                name = item.name if item.name else "/"
                if str(item) == str(Path.home()):
                    name = "Home"
                elif str(item) == self.trashPath:
                    name = "Trash"
                parts.append({"name": name, "path": str(item)})
        except Exception:
            parts = [{"name": str(self._current_path), "path": str(self._current_path)}]
        return parts

    @Property(bool, notify=canGoBackChanged)
    def canGoBack(self):
        return self._history_idx > 0

    @Property(bool, notify=canGoForwardChanged)
    def canGoForward(self):
        return self._history_idx < len(self._history) - 1

    @Property(str, notify=viewModeChanged)
    def viewMode(self):
        return self._view_mode

    @viewMode.setter
    def viewMode(self, mode: str):
        if self._view_mode != mode and mode in ("details", "grid"):
            self._view_mode = mode
            self.config_mgr.set_folder_view(str(self._current_path), self._view_mode, self._sort_by, self._sort_ascending)
            self.viewModeChanged.emit()

    @Property(int, notify=gridColumnsChanged)
    def gridColumns(self):
        return self._grid_columns

    @gridColumns.setter
    def gridColumns(self, cols: int):
        if self._grid_columns != cols:
            self._grid_columns = cols
            self.config_mgr.set("grid_columns", cols)
            self.gridColumnsChanged.emit()

    @Property(str, notify=gridStyleChanged)
    def gridStyle(self):
        return self._grid_style

    @gridStyle.setter
    def gridStyle(self, style: str):
        if self._grid_style != style and style in ("floating", "cards"):
            self._grid_style = style
            self.config_mgr.set("grid_style", style)
            self.gridStyleChanged.emit()

    @Property(str, notify=sidebarModeChanged)
    def sidebarMode(self):
        return self._sidebar_mode

    @sidebarMode.setter
    def sidebarMode(self, mode: str):
        if self._sidebar_mode != mode and mode in ("auto", "full", "rail", "topbar"):
            self._sidebar_mode = mode
            self.config_mgr.set("sidebar_mode", mode)
            self.sidebarModeChanged.emit()

    @Property(str, notify=sortByChanged)
    def sortBy(self):
        return self._sort_by

    @Property(bool, notify=sortOrderChanged)
    def sortAscending(self):
        return self._sort_ascending

    @Property(dict, notify=selectedItemChanged)
    def selectedItem(self):
        return self._selected_item

    @Property(list, notify=selectedPathsChanged)
    def selectedPaths(self):
        return self._selected_paths

    @Property(list, notify=searchResultsChanged)
    def searchResults(self):
        return self._search_results

    @Property(bool, notify=searchStateChanged)
    def isSearchVisible(self) -> bool:
        return bool(self._search_visible)

    @Property(str, notify=searchStateChanged)
    def searchQuery(self) -> str:
        return str(self._last_search_query or "")

    @Property(bool, notify=searchStateChanged)
    def hasSavedSearch(self) -> bool:
        return bool(str(self._last_search_query or "").strip()) or len(self._search_results) > 0

    @Property(bool, notify=selectedPathsChanged)
    def hasPendingScrollTarget(self) -> bool:
        return bool(self._pending_scroll_target_path)

    @Slot(result=int)
    def consumePendingScrollRow(self) -> int:
        if not self._pending_scroll_target_path:
            return -1
        row_idx = self.file_model.get_row_for_path(self._pending_scroll_target_path)
        if row_idx >= 0:
            self._pending_scroll_target_path = ""
        return row_idx

    @Slot()
    def hideSearchOverlay(self):
        if self._search_visible:
            self._search_visible = False
            self.searchStateChanged.emit()

    @Slot()
    def showSearchOverlay(self):
        if not self._search_visible:
            self._search_visible = True
            self.searchStateChanged.emit()

    @Slot()
    def clearSearch(self):
        self._search_visible = False
        self._last_search_query = ""
        self._search_results = []
        self._last_search_row = -1
        self.search_mgr.query("")
        self.searchResultsChanged.emit()
        self.searchStateChanged.emit()

    @Slot(str, result=str)
    def getParentDir(self, path_str: str) -> str:
        if not path_str:
            return str(self._current_path)
        norm = os.path.abspath(path_str).rstrip(os.sep) or os.sep
        return os.path.dirname(norm) or os.sep

    def _prune_or_update_search_results(self, removed_paths: list = None, renamed_pair: tuple = None):
        if not self._search_results:
            return
        changed = False
        if removed_paths:
            rem_set = {os.path.abspath(p) for p in removed_paths if p}
            new_res = [r for r in self._search_results if os.path.abspath(r.get("path", "")) not in rem_set]
            if len(new_res) != len(self._search_results):
                self._search_results = new_res
                changed = True
        if renamed_pair:
            old_p, new_p = os.path.abspath(renamed_pair[0]), os.path.abspath(renamed_pair[1])
            new_name = os.path.basename(new_p)
            updated = []
            for r in self._search_results:
                rp = os.path.abspath(r.get("path", ""))
                if rp == old_p:
                    nr = dict(r)
                    nr["path"] = new_p
                    nr["name"] = new_name
                    updated.append(nr)
                    changed = True
                elif rp.startswith(old_p.rstrip(os.sep) + os.sep):
                    nr = dict(r)
                    nr["path"] = new_p + rp[len(old_p):]
                    updated.append(nr)
                    changed = True
                else:
                    updated.append(r)
            self._search_results = updated
        if changed:
            self.searchResultsChanged.emit()
            self.searchStateChanged.emit()

    @Slot(str, str, bool, str, str, str)
    @Slot(str, str, bool, str, str, str, int)
    def selectSearchItem(self, path: str, name: str, is_dir: bool, size: str, modified: str, file_type: str, modifiers: int = 0):
        row_idx = -1
        for i, itm in enumerate(self._search_results):
            if itm.get("path") == path:
                row_idx = i
                break

        ctrl_pressed = bool(modifiers & Qt.KeyboardModifier.ControlModifier.value)
        shift_pressed = bool(modifiers & Qt.KeyboardModifier.ShiftModifier.value)

        if shift_pressed and self._last_search_row >= 0 and row_idx >= 0:
            start_r = min(self._last_search_row, row_idx)
            end_r = max(self._last_search_row, row_idx)
            range_paths = [self._search_results[r]["path"] for r in range(start_r, end_r + 1) if self._search_results[r].get("path")]
            if ctrl_pressed:
                merged = list(self._selected_paths)
                for rp in range_paths:
                    if rp not in merged:
                        merged.append(rp)
                self._selected_paths = merged
            else:
                self._selected_paths = range_paths
        elif ctrl_pressed:
            cur_list = list(self._selected_paths)
            if path in cur_list:
                cur_list.remove(path)
            else:
                cur_list.append(path)
            self._selected_paths = cur_list
            self._last_search_row = row_idx
        else:
            self._selected_paths = [path] if path else []
            self._last_search_row = row_idx

        self.selectedPathsChanged.emit()

        if len(self._selected_paths) == 1:
            sel_p = self._selected_paths[0]
            ent = next((r for r in self._search_results if r.get("path") == sel_p), None)
            if ent:
                self._selected_item = dict(ent)
            else:
                self._selected_item = {
                    "path": path,
                    "name": name,
                    "is_dir": is_dir,
                    "size": size,
                    "modified": modified,
                    "type": file_type
                }
            self.selectedItemChanged.emit()
        elif len(self._selected_paths) > 1:
            self._selected_item = {
                "path": self._selected_paths[0],
                "name": f"{len(self._selected_paths)} Items Selected",
                "is_dir": False,
                "is_multi": True,
                "multi_count": len(self._selected_paths),
                "size": "Calculating total size...",
                "modified": "",
                "type": "Multiple Selection",
                "thumb": "",
                "folder_previews": []
            }
            self.selectedItemChanged.emit()
            token = f"sel_search_{time.time()}_{len(self._selected_paths)}"
            self._selection_calc_token = token
            ms_task = MultiSelectionSizeTask(self._selected_paths, token, self.signals)
            self.thread_pool.start(ms_task)
        else:
            self._selected_item = {}
            self.selectedItemChanged.emit()

    @Slot()
    def selectAllInSearch(self):
        all_paths = [r["path"] for r in self._search_results if r.get("path")]
        if not all_paths:
            return
        self._selected_paths = all_paths
        self._last_search_row = 0
        self.selectedPathsChanged.emit()
        if len(all_paths) == 1:
            r0 = self._search_results[0]
            self._selected_item = dict(r0)
            self.selectedItemChanged.emit()
        else:
            self._selected_item = {
                "path": all_paths[0],
                "name": f"{len(all_paths)} Items Selected",
                "is_dir": False,
                "is_multi": True,
                "multi_count": len(all_paths),
                "size": "Calculating total size...",
                "modified": "",
                "type": "Multiple Selection",
                "thumb": "",
                "folder_previews": []
            }
            self.selectedItemChanged.emit()
            token = f"sel_search_all_{time.time()}_{len(all_paths)}"
            self._selection_calc_token = token
            ms_task = MultiSelectionSizeTask(self._selected_paths, token, self.signals)
            self.thread_pool.start(ms_task)

    def _on_cache_size_calculated(self, size_str: str):
        if self._cached_cache_size_str != size_str:
            self._cached_cache_size_str = size_str
            self.cacheSizeChanged.emit()

    def _refresh_cache_size_async(self):
        def _calc():
            sz = self.config_mgr.get_cache_size_bytes()
            self.signals.cacheSizeCalculated.emit(self._format_size(sz))
        self._run_bg_task(_calc)

    @Slot()
    def refreshCacheSize(self):
        self._refresh_cache_size_async()

    @Property(str, notify=cacheSizeChanged)
    def currentCacheSize(self):
        return self._cached_cache_size_str

    @Property(int, notify=maxCacheMbChanged)
    def maxCacheMb(self):
        return self.config_mgr.get("max_cache_mb", 500)

    @Property(QObject, constant=True)
    def files(self):
        return self.file_model

    def _run_bg_task(self, fn):
        task = CallableTask(fn, on_done=lambda t: self._active_bg_tasks.discard(t))
        self._active_bg_tasks.add(task)
        self.thread_pool.start(task)

    def _execute_privileged_command(self, cmd_args: list) -> tuple:
        """Executes a command via pkexec (Polkit GUI auth dialog)."""
        pkexec_bin = shutil.which("pkexec")
        if not pkexec_bin:
            return False, "pkexec (Polkit) not installed on this system."
        full_cmd = [pkexec_bin] + cmd_args
        try:
            res = subprocess.run(full_cmd, capture_output=True, text=True, timeout=120)
            if res.returncode == 0:
                return True, res.stdout.strip()
            return False, res.stderr.strip() or "Authorization cancelled or failed."
        except Exception as e:
            return False, str(e)

    @Slot(str)
    def openAsAdmin(self, path_str: str):
        """Launches directory or file with root authorization via Polkit / Terminal."""
        target = os.path.abspath(path_str) if path_str else str(self._current_path)
        main_script = str(Path(__file__).resolve().parent.parent / "main.py")
        exec_args = [sys.executable, target] if getattr(sys, "frozen", False) else [sys.executable, main_script, target]
        def _launch():
            ok, msg = self._execute_privileged_command(exec_args)
            if not ok:
                self.toastMessage.emit(f"⚠️ Elevation failed: {msg}")
        self._run_bg_task(_launch)

    # ==========================================================================
    # Python Scripting & Automation Engine
    # ==========================================================================

    @Slot(result=str)
    def getAutomationsDirectory(self) -> str:
        s_dir = self.config_mgr.config_dir / "scripts"
        s_dir.mkdir(parents=True, exist_ok=True)
        return str(s_dir)

    @Slot(result=list)
    def getCustomAutomations(self) -> list:
        return list(self.config_mgr.get("custom_automations", []))

    @Slot(str, str, str, str, bool)
    def saveCustomAutomation(self, name: str, script_path: str, shortcut_key: str, description: str, run_in_term: bool):
        clean_name = name.strip()
        clean_path = script_path.strip()
        if not clean_name or not clean_path:
            return
        automations = list(self.config_mgr.get("custom_automations", []))
        rec = {
            "name": clean_name,
            "script_path": os.path.abspath(os.path.expanduser(clean_path)),
            "shortcut": shortcut_key.strip(),
            "description": description.strip(),
            "run_in_term": bool(run_in_term)
        }
        replaced = False
        for i, a in enumerate(automations):
            if a.get("name") == clean_name:
                automations[i] = rec
                replaced = True
                break
        if not replaced:
            automations.append(rec)
        self.config_mgr.set("custom_automations", automations)
        self.automationsChanged.emit()
        self.toastMessage.emit(f"✔ Automation '{clean_name}' saved")

    @Slot(str)
    def removeCustomAutomation(self, name: str):
        automations = [a for a in self.config_mgr.get("custom_automations", []) if a.get("name") != name]
        self.config_mgr.set("custom_automations", automations)
        self.automationsChanged.emit()
        self.toastMessage.emit(f"🗑️ Removed automation '{name}'")

    @Slot(str)
    def runAutomationByName(self, name: str):
        automations = self.config_mgr.get("custom_automations", [])
        matched = next((a for a in automations if a.get("name") == name), None)
        if not matched:
            return
        script_file = matched.get("script_path", "")
        if not os.path.isfile(script_file):
            self.toastMessage.emit(f"⚠️ Script file not found: {script_file}")
            return

        cur_dir = str(self._current_path)
        selected = list(self._selected_paths)
        env = dict(os.environ)
        env["FIND_CURRENT_PATH"] = cur_dir
        env["FIND_SELECTED_PATHS"] = "\n".join(selected)
        env["FIND_SELECTED_FILE"] = selected[0] if selected else ""
        env["FIND_ANONYMOUS_MODE"] = "1" if self._anonymous_mode else "0"

        args = [sys.executable, script_file] if script_file.endswith(".py") else [script_file]
        run_in_term = bool(matched.get("run_in_term", False))

        def _exec_script():
            try:
                if run_in_term:
                    term_bin = os.environ.get("TERMINAL") or "kitty"
                    cmd_term = [term_bin, "-e"] + args if shutil.which(term_bin) else args
                    subprocess.Popen(cmd_term, cwd=cur_dir, env=env, start_new_session=True)
                else:
                    res = subprocess.run(args, cwd=cur_dir, env=env, capture_output=True, text=True, timeout=180)
                    if res.returncode == 0:
                        out_msg = res.stdout.strip().splitlines()[-1] if res.stdout.strip() else f"✔ Automation '{name}' finished"
                        self.toastMessage.emit(out_msg[:120])
                        self.signals.requestRefresh.emit()
                    else:
                        err_msg = res.stderr.strip().splitlines()[-1] if res.stderr.strip() else f"Automation '{name}' failed"
                        self.toastMessage.emit(f"⚠️ {err_msg[:120]}")
            except Exception as e:
                self.toastMessage.emit(f"⚠️ Automation error: {e}")

        self._run_bg_task(_exec_script)
        task = CallableTask(fn, on_done=lambda t: self._active_bg_tasks.discard(t))
        self._active_bg_tasks.add(task)
        self.thread_pool.start(task)

    def _trigger_immediate_refresh(self):
        if str(self._current_path) == "mediahub://":
            self.refreshMediaHub()
        else:
            self.refresh()

    def _on_watcher_refresh_timeout(self):
        self._last_reload_reason = "watcher"
        self.refresh()

    def _on_dir_changed_externally(self, path):
        if path == str(self._current_path):
            self._dir_reload_debounce.start()

    def _on_thumbnail_ready(self, file_path, thumb_path):
        self.file_model.update_thumbnail(file_path, thumb_path)
        self.media_hub_model.update_thumbnail_in_place(file_path, thumb_path)
        if self._selected_item.get("path") == file_path:
            updated = dict(self._selected_item)
            updated["thumb"] = thumb_path
            self._selected_item = updated
            self.selectedItemChanged.emit()
        # Mirror Chapter 1 thumbnail as the manga work folder's poster when no custom poster is set
        work_dir = self._manga_first_chapter_to_work.pop(os.path.abspath(file_path), None) or self._manga_first_chapter_to_work.pop(file_path, None)
        if work_dir and not self.config_mgr.get_manga_custom_poster(work_dir):
            self.file_model.update_jellyfin_metadata(work_dir, "", "", poster_path=thumb_path)
            self.media_hub_model.update_jellyfin_in_place(work_dir, {"poster": thumb_path})
            self._folder_summary_cache.pop(os.path.abspath(work_dir), None)
            if os.path.abspath(str(self._current_path)) == os.path.abspath(work_dir):
                self.getFolderMediaSummary(work_dir)

    def _on_folder_preview_ready(self, folder_path, previews):
        self.file_model.update_folder_previews(folder_path, previews)
        self.media_hub_model.update_folder_previews_in_place(folder_path, previews)
        if self._selected_item.get("path") == folder_path:
            self._selected_item["folder_previews"] = previews
            self.selectedItemChanged.emit()

    def _on_search_results_ready(self, results):
        self._search_results = results
        self.searchResultsChanged.emit()
        self.searchStateChanged.emit()

    def _update_history_state(self):
        self.canGoBackChanged.emit()
        self.canGoForwardChanged.emit()

    def _resolve_system_icon_name(self, icon_name: str) -> str:
        if not icon_name:
            return ""
        clean = icon_name.strip()
        if clean in self._system_icon_name_cache:
            return self._system_icon_name_cache[clean]
        if os.path.isabs(clean) and os.path.exists(clean):
            self._system_icon_name_cache[clean] = clean
            return clean

        search_dirs = [
            Path.home() / ".local" / "share" / "icons" / "hicolor" / "scalable" / "apps",
            Path.home() / ".local" / "share" / "icons" / "hicolor" / "128x128" / "apps",
            Path.home() / ".local" / "share" / "icons" / "hicolor" / "64x64" / "apps",
            Path("/usr/share/icons/hicolor/scalable/apps"),
            Path("/usr/share/icons/hicolor/128x128/apps"),
            Path("/usr/share/icons/hicolor/64x64/apps"),
            Path("/usr/share/icons/hicolor/48x48/apps"),
            Path("/usr/share/pixmaps"),
            Path("/var/lib/flatpak/exports/share/icons/hicolor/scalable/apps"),
            Path("/var/lib/flatpak/exports/share/icons/hicolor/128x128/apps"),
            Path.home() / ".local" / "share" / "flatpak" / "exports" / "share" / "icons" / "hicolor" / "scalable" / "apps",
        ]
        for sdir in search_dirs:
            if not sdir.is_dir():
                continue
            for ext in (".svg", ".png", ".xpm"):
                cand = sdir / f"{clean}{ext}"
                if cand.is_file():
                    res_p = str(cand)
                    self._system_icon_name_cache[clean] = res_p
                    return res_p

        self._system_icon_name_cache[clean] = ""
        return ""

    def _load_mimeapps_defaults_fast(self) -> dict:
        if self._mimeapps_default_map is not None:
            return self._mimeapps_default_map
        mapping = {}
        xdg_cfg = os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))
        xdg_data = os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share"))
        candidates = [
            Path(xdg_cfg) / "mimeapps.list",
            Path(xdg_data) / "applications" / "mimeapps.list",
            Path("/usr/share/applications/mimeapps.list"),
            Path("/usr/share/applications/defaults.list"),
        ]
        for cf in candidates:
            if not cf.is_file():
                continue
            try:
                in_def = False
                with open(cf, "r", encoding="utf-8", errors="ignore") as f:
                    for ln in f:
                        s = ln.strip()
                        if s.startswith("["):
                            in_def = s in ("[Default Applications]", "[Added Associations]")
                            continue
                        if in_def and "=" in s and not s.startswith("#"):
                            mt, d_list = s.split("=", 1)
                            mt = mt.strip().lower()
                            first_d = d_list.split(";")[0].strip()
                            if mt and first_d and mt not in mapping:
                                mapping[mt] = first_d
            except Exception:
                pass
        self._mimeapps_default_map = mapping
        return mapping

    def _get_default_app_icon_for_ext(self, suffix: str) -> str:
        if not suffix or len(suffix) < 2 or not suffix.startswith("."):
            return ""
        # Never use app icon fallback for numeric/random suffixes like .0, .2, .bak, .old, .tmp
        if suffix[1:].isdigit() or any(ch.isdigit() for ch in suffix[1:] if len(suffix) <= 3):
            return ""
        if suffix in self._ext_default_app_icon_cache:
            return self._ext_default_app_icon_cache[suffix]

        desktop_dirs = [
            Path.home() / ".local" / "share" / "applications",
            Path("/var/lib/flatpak/exports/share/applications"),
            Path.home() / ".local" / "share" / "flatpak" / "exports" / "share" / "applications",
            Path("/usr/local/share/applications"),
            Path("/usr/share/applications"),
        ]

        # 1. Check if user assigned a custom app rule in Find Settings
        custom_cmd = self._get_custom_open_command_for_ext(suffix)
        if custom_cmd:
            cmd_bin = os.path.basename(custom_cmd.replace("TERM:", "").split()[0]).lower()
            direct_icon = self._resolve_system_icon_name(cmd_bin)
            if direct_icon:
                self._ext_default_app_icon_cache[suffix] = direct_icon
                return direct_icon

        # 2. Fast in-memory lookup from mimeapps.list (0ms, never blocks or spawns xdg-mime!)
        mime_type, _ = mimetypes.guess_type(f"dummy{suffix}")
        # Ignore generic text/plain or application/octet-stream so unknown files don't get subtitle/editor app icons
        if mime_type and mime_type.lower() not in ("text/plain", "application/octet-stream", "application/x-zerosize"):
            mime_map = self._load_mimeapps_defaults_fast()
            desktop_name = mime_map.get(mime_type.lower(), "")
            if desktop_name and desktop_name != "find.desktop":
                for ddir in desktop_dirs:
                    dp = ddir / desktop_name
                    if dp.is_file():
                        try:
                            with open(dp, "r", encoding="utf-8", errors="ignore") as f:
                                for ln in f:
                                    s = ln.strip()
                                    if s.startswith("Icon="):
                                        ic_val = s.split("=", 1)[1].strip()
                                        resolved_ic = self._resolve_system_icon_name(ic_val)
                                        if resolved_ic:
                                            self._ext_default_app_icon_cache[suffix] = resolved_ic
                                            return resolved_ic
                                        break
                        except Exception:
                            pass

        self._ext_default_app_icon_cache[suffix] = ""
        return ""

    def _determine_icon_and_type(self, path_obj: Path, is_dir: bool):
        defaults = self.config_mgr.get("default_type_icons", {})
        if path_obj.is_symlink():
            return "🔗", "Symbolic Link"

        # Keep Folders, Videos, and Images strictly as they are currently!
        if is_dir:
            return defaults.get("folder", "📁"), "Folder"

        name_low = path_obj.name.lower()
        suffix = path_obj.suffix.lower()

        if suffix in IMAGE_EXTS:
            return defaults.get("image", "🖼️"), "Image"
        if suffix in VIDEO_EXTS:
            return defaults.get("video", "🎬"), "Video"

        # 1. Check user custom extension icon overrides from Settings
        custom_ext_icons = self.config_mgr.get("custom_extension_icons", {}) or {}
        if suffix and suffix in custom_ext_icons:
            c_ic = custom_ext_icons[suffix]
            if c_ic and (not os.path.isabs(c_ic) or os.path.exists(c_ic)):
                _, desc = CURATED_EXT_ICONS.get(suffix, ("", f"{suffix.upper().lstrip('.')} File"))
                return c_ic, desc

        # 2. Check special exact filenames (e.g., CMakeLists.txt, Dockerfile, Cargo.toml)
        if name_low in SPECIAL_FILENAME_ICONS:
            svg_name, desc = SPECIAL_FILENAME_ICONS[name_low]
            svg_path = BUNDLED_ICONS_DIR / svg_name
            if svg_path.is_file():
                return str(svg_path), desc

        # 3. Check compound extensions like .d.ts or .tar.gz
        if name_low.endswith(".d.ts"):
            svg_path = BUNDLED_ICONS_DIR / "typescript-def.svg"
            if svg_path.is_file():
                return str(svg_path), "TypeScript Definitions"
        elif any(name_low.endswith(x) for x in (".tar.gz", ".tar.xz", ".tar.bz2", ".tar.zst")):
            svg_path = BUNDLED_ICONS_DIR / "zip.svg"
            if svg_path.is_file():
                return str(svg_path), "Compressed Tar Archive"

        # 4. Check Curated Bundled SVG/PNG Icons in Find/icons/
        if suffix in CURATED_EXT_ICONS:
            svg_name, desc = CURATED_EXT_ICONS[suffix]
            svg_path = BUNDLED_ICONS_DIR / svg_name
            if svg_path.is_file():
                return str(svg_path), desc
            if svg_name == "ass.png":
                alt_sub = BUNDLED_ICONS_DIR / "subtitles.svg"
                if alt_sub.is_file():
                    return str(alt_sub), desc

        # 5. Dotfiles without a known extension (e.g. .gtkrc-2.0, .steampid, .xprofile) -> settings/config icon
        if name_low.startswith("."):
            cfg_svg = BUNDLED_ICONS_DIR / "settings.svg"
            if cfg_svg.is_file():
                return str(cfg_svg), "Hidden Config File"

        # 6. Fallback to Primary Application Icon that opens this extension (only for real extensions)
        if suffix and not name_low.startswith(".") and bool(self.config_mgr.get("use_app_icon_fallback", True)):
            app_icon = self._get_default_app_icon_for_ext(suffix)
            if app_icon:
                return app_icon, f"{suffix.upper().lstrip('.')} File"

        # 7. Final fallback to clean document.svg (Never use file.png because file.png in icons/ has 'ASS' printed on it!)
        generic_doc = BUNDLED_ICONS_DIR / "document.svg"
        if generic_doc.is_file() and defaults.get("file", "📄") == "📄":
            return str(generic_doc), "File"

        return defaults.get("file", "📄"), "File"

    def _get_indexable_roots(self):
        roots = [str(Path.home())]
        for d in self.getDrives():
            if not d.get("mounted", True):
                continue
            mp = d.get("path", "")
            if mp and mp != "/" and not mp.startswith("unmounted://") and os.path.exists(mp) and mp not in roots:
                roots.append(mp)
        return roots

    def _get_all_trash_dirs(self):
        uid = os.getuid()
        xdg_data = os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share"))
        home_trash = os.path.join(xdg_data, "Trash", "files")
        os.makedirs(home_trash, exist_ok=True)
        trash_dirs = [str(Path(home_trash).resolve())]

        for d in self.getDrives():
            if not d.get("mounted", True):
                continue
            mp = d.get("path", "")
            if not mp or mp == "/" or mp.startswith("unmounted://"):
                continue
            candidates = [
                os.path.join(mp, f".Trash-{uid}", "files"),
                os.path.join(mp, ".Trash", str(uid), "files"),
            ]
            for c in candidates:
                if os.path.isdir(c):
                    rc = str(Path(c).resolve())
                    if rc not in trash_dirs:
                        trash_dirs.append(rc)
        return trash_dirs

    def _apply_saved_view_for_path(self, target_key: str, default_view_override: str = None):
        """Restores the exact saved viewMode, sortBy, and sortAscending for target_key without polluting other folders."""
        fv = self.config_mgr.get_folder_view(target_key)
        if not fv and target_key not in ("favorites://", "recent://", "trash://", "mediahub://") and not target_key.startswith("analyzer://"):
            cascades = self.config_mgr.get("subfolder_cascade_views", {}) or {}
            try:
                for ancestor in Path(os.path.abspath(target_key)).parents:
                    anc_str = str(ancestor)
                    if anc_str in cascades:
                        fv = cascades[anc_str]
                        break
            except Exception:
                pass

        fallback_vm = default_view_override if default_view_override else self._default_view_mode
        new_vm = fv.get("view_mode", fallback_vm) if fv else fallback_vm
        new_sb = fv.get("sort_by", self._default_sort_by) if fv else self._default_sort_by
        new_sa = fv.get("sort_ascending", self._default_sort_ascending) if fv else self._default_sort_ascending

        if self._view_mode != new_vm:
            self._view_mode = new_vm
            self.viewModeChanged.emit()
        if self._sort_by != new_sb:
            self._sort_by = new_sb
            self.sortByChanged.emit()
        if self._sort_ascending != new_sa:
            self._sort_ascending = new_sa
            self.sortOrderChanged.emit()

    def _load_trash_directory(self):
        self._current_path = "trash://"
        self.currentPathChanged.emit()
        self.breadcrumbsChanged.emit()
        self.mediaLibraryStateChanged.emit()
        self._apply_saved_view_for_path("trash://", default_view_override="details")

        entries = []
        seen_paths = set()
        for t_dir in self._get_all_trash_dirs():
            try:
                with os.scandir(t_dir) as it:
                    for entry in it:
                        if not self._show_hidden and entry.name.startswith("."):
                            continue
                        if entry.path in seen_paths:
                            continue
                        seen_paths.add(entry.path)
                        try:
                            is_dir = entry.is_dir(follow_symlinks=False)
                        except OSError:
                            is_dir = False

                        raw_size = 0
                        raw_mod = 0
                        raw_created = 0
                        size_str = "-"
                        mod_str = "-"
                        created_str = "-"
                        try:
                            st = entry.stat(follow_symlinks=False)
                            raw_mod = st.st_mtime
                            mod_str = datetime.fromtimestamp(raw_mod).strftime("%Y-%m-%d %H:%M")
                            raw_created = getattr(st, "st_birthtime", st.st_ctime)
                            created_str = datetime.fromtimestamp(raw_created).strftime("%Y-%m-%d %H:%M")
                            if not is_dir:
                                raw_size = max(0, int(st.st_size))
                                size_str = self._format_size(raw_size)
                        except OSError:
                            pass

                        icon, file_type = self._determine_icon_and_type(Path(entry.path), is_dir)
                        existing_thumb = self.thumb_mgr.get_existing_thumbnail(entry.path) if not is_dir else ""
                        folder_previews = self.thumb_mgr.get_cached_folder_preview(entry.path) if is_dir else []

                        entries.append({
                            "name": entry.name,
                            "path": entry.path,
                            "is_dir": is_dir,
                            "size": size_str,
                            "modified": mod_str,
                            "created": created_str,
                            "icon": icon,
                            "type": file_type,
                            "raw_size": raw_size,
                            "raw_mod": raw_mod,
                            "raw_created": raw_created,
                            "thumb": existing_thumb,
                            "folder_previews": folder_previews
                        })
            except OSError:
                pass

        self._sort_entries(entries)
        self.file_model.set_entries(entries, context_key="trash://")
        surviving = [p for p in self._selected_paths if self.file_model.get_row_for_path(p) >= 0]
        if surviving != self._selected_paths:
            self._selected_paths = surviving
            if not surviving:
                self._selected_item = {}
                self._last_selected_row = -1
            self.selectedItemChanged.emit()
            self.selectedPathsChanged.emit()

        self._trash_item_count = len(entries)
        self._trash_total_size_str = "Calculating..." if entries else "0 B"
        self.trashInfoChanged.emit()
        if entries:
            t_task = TrashSizeTask(self._get_all_trash_dirs(), self.signals)
            self.thread_pool.start(t_task)

    def _load_favorites_directory(self):
        self._current_path = "favorites://"
        self.currentPathChanged.emit()
        self.breadcrumbsChanged.emit()
        self.mediaLibraryStateChanged.emit()
        self._apply_saved_view_for_path("favorites://", default_view_override="details")
        try:
            self.config_mgr._load()
        except Exception:
            pass

        raw_favs = list(self.config_mgr.get("favorites", []) or [])

        def _fav_worker():
            entries = []
            for item in raw_favs:
                if not isinstance(item, dict):
                    continue
                p_str = item.get("path", "")
                if not p_str or not os.path.exists(p_str):
                    continue
                p_obj = Path(p_str)
                is_dir = p_obj.is_dir()
                raw_size = 0
                raw_mod = 0
                raw_created = 0
                size_str = "-"
                mod_str = "-"
                created_str = "-"
                try:
                    st = p_obj.stat()
                    raw_mod = st.st_mtime
                    mod_str = datetime.fromtimestamp(raw_mod).strftime("%Y-%m-%d %H:%M")
                    raw_created = getattr(st, "st_birthtime", st.st_ctime)
                    created_str = datetime.fromtimestamp(raw_created).strftime("%Y-%m-%d %H:%M")
                    if not is_dir:
                        raw_size = max(0, int(st.st_size))
                        size_str = self._format_size(raw_size)
                    else:
                        cached_sz = self._folder_size_cache.get(p_str)
                        if cached_sz is not None:
                            raw_size = cached_sz
                            size_str = self._format_size(cached_sz)
                except OSError:
                    pass

                icon, file_type = self._determine_icon_and_type(p_obj, is_dir)
                existing_thumb = self.thumb_mgr.get_existing_thumbnail(p_str) if not is_dir else ""
                folder_previews = self.thumb_mgr.get_cached_folder_preview(p_str) if is_dir else []

                entries.append({
                    "name": item.get("name", p_obj.name or p_str),
                    "path": p_str,
                    "is_dir": is_dir,
                    "size": size_str,
                    "modified": mod_str,
                    "created": created_str,
                    "icon": icon,
                    "type": file_type,
                    "raw_size": raw_size,
                    "raw_mod": raw_mod,
                    "raw_created": raw_created,
                    "thumb": existing_thumb,
                    "folder_previews": folder_previews,
                    "episode_num": "",
                    "progress": 0.0,
                    "is_watched": False,
                    "is_new": False,
                    "is_movie_item": False,
                    "is_hdr": False
                })
            self.signals.favoritesEntriesReady.emit(entries)

        self._run_bg_task(_fav_worker)

    def _on_favorites_entries_ready(self, entries: list):
        if str(self._current_path) != "favorites://":
            return
        self.file_model.set_entries(entries, context_key="favorites://")
        surviving = [p for p in self._selected_paths if self.file_model.get_row_for_path(p) >= 0]
        if surviving != self._selected_paths:
            self._selected_paths = surviving
            if not surviving:
                self._selected_item = {}
                self._last_selected_row = -1
            self.selectedItemChanged.emit()
            self.selectedPathsChanged.emit()

    def _load_storage_analyzer_directory(self, analyzer_uri: str):
        real_dir = analyzer_uri[11:].strip() if analyzer_uri.startswith("analyzer://") else analyzer_uri
        if not real_dir:
            real_dir = "/"
        real_dir = os.path.abspath(os.path.expanduser(real_dir))
        if not os.path.isdir(real_dir):
            return

        full_uri = f"analyzer://{real_dir}"
        self._current_path = full_uri
        self.currentPathChanged.emit()
        self.breadcrumbsChanged.emit()
        self.mediaLibraryStateChanged.emit()

        if self._view_mode != "details":
            self._view_mode = "details"
            self.viewModeChanged.emit()
        if self._sort_by != "size":
            self._sort_by = "size"
            self.sortByChanged.emit()
        if self._sort_ascending:
            self._sort_ascending = False
            self.sortOrderChanged.emit()

        self._selected_item = {}
        self._selected_paths = []
        self._last_selected_row = -1
        self.selectedItemChanged.emit()
        self.selectedPathsChanged.emit()

        self.file_model.set_entries([])
        self._is_analyzing_storage = True
        self._analyzer_total_size_str = "Calculating..."
        self._analyzer_item_count = 0
        self.analyzerStateChanged.emit()

        task = StorageAnalyzerTask(
            real_dir,
            self._show_hidden,
            self._format_size,
            self._determine_icon_and_type,
            self.thumb_mgr,
            self._folder_size_cache,
            self.signals
        )
        self.thread_pool.start(task)

    def _on_storage_analyzer_ready(self, target_dir: str, entries: list, total_bytes: object):
        if str(self._current_path) != f"analyzer://{target_dir}":
            return
        self._is_analyzing_storage = False
        self._analyzer_total_size_str = self._format_size(max(0, int(total_bytes)))
        self._analyzer_item_count = len(entries)
        self.analyzerStateChanged.emit()
        self.file_model.set_entries(entries, context_key=f"analyzer://{target_dir}")

    def load_directory(self, target_path_str: str):
        if target_path_str.startswith("analyzer://"):
            self._load_storage_analyzer_directory(target_path_str)
            return
        if target_path_str == "mediahub://":
            self._load_media_hub_directory()
            return
        if target_path_str == "favorites://":
            self._load_favorites_directory()
            return
        if target_path_str == "recent://":
            self._load_recent_directory()
            return
        if target_path_str == "trash://":
            self._load_trash_directory()
            return

        target_path = Path(os.path.abspath(target_path_str))
        if not target_path.exists() or not target_path.is_dir():
            return

        target_resolved = str(target_path)
        self.config_mgr.record_folder_visit(target_resolved)
        if self._current_path != target_resolved:
            if self._current_path == "mediahub://" or self._launched_as_mediahub:
                self.file_model.set_entries([], context_key=target_resolved, force_reset=True)
            self._current_path = target_resolved
            self.currentPathChanged.emit()
            self.breadcrumbsChanged.emit()

        watched = self.watcher.directories()
        if watched:
            self.watcher.removePaths(watched)
        self.watcher.addPath(target_resolved)

        in_lib, is_movie = self._check_path_in_media_library(target_resolved)
        self.mediaLibraryStateChanged.emit()
        self._apply_saved_view_for_path(target_resolved)

        if not self._is_loading_directory:
            self._is_loading_directory = True
            self.isLoadingDirectoryChanged.emit()

        lib_mode = self._get_media_library_mode(target_resolved)
        task = DirectoryLoaderTask(
            target_resolved,
            self._show_hidden,
            in_lib,
            is_movie,
            self._show_subtitles_in_media,
            self.picker_ctx,
            self._format_size,
            self._determine_icon_and_type,
            self.config_mgr.get_media_progress,
            self.config_mgr.get_cached_hdr,
            self.thumb_mgr,
            self._folder_size_cache,
            self.signals,
            mediahub_only_videos=self._launched_as_mediahub,
            lib_mode=lib_mode
        )
        self.dir_pool.start(task)

    def _parse_episode_info(self, filename: str):
        """
        Ultra-accurate torrent/anime/series episode parser handling S01E02, multi-season,
        fansub brackets, decimal episodes (12.5), and complex release strings.
        Returns (badge_str: str or None, sort_float: float or None).
        """
        if rust_bridge.HAS_RUST_CORE:
            try:
                return rust_bridge.parse_episode_info(filename)
            except Exception:
                pass
        stem = Path(filename).stem

        def _fmt(raw_num_str: str):
            val = float(raw_num_str)
            if "." in raw_num_str:
                parts = raw_num_str.split(".", 1)
                return f"{int(parts[0]):02d}.{parts[1]}", val
            return f"{int(val):02d}", val

        # 0. Direct fast-path on original stem for standard S01E02 / S01E02v2 / S1x02 patterns
        m_se = re.search(r'(?:^|[\s\._\-\[\(])[Ss](\d{1,2})[\s\._\-]*[Ee](\d{1,4}(?:\.\d)?)(?:v\d+)?(?:$|[\s\._\-\]\)]|\b)', stem)
        if m_se:
            return _fmt(m_se.group(2))

        m_x = re.search(r'(?:^|[\s\._\-\[\(])(\d{1,2})[xX](\d{1,3}(?:\.\d)?)(?:v\d+)?(?:$|[\s\._\-\]\)]|\b)', stem)
        if m_x and int(m_x.group(1)) < 50:
            return _fmt(m_x.group(2))

        # 1. Strip CRC32 hashes like [A1B2C3D4] or (0F8E9A12)
        s = re.sub(r'[\[\(][0-9A-Fa-f]{8}[\]\)]', ' ', stem)

        # 2. Extract any explicit episode inside brackets before stripping brackets e.g. [05] or [12.5] or [03v2]
        bracket_ep = None
        for bm in re.finditer(r'\[(\d{1,3}(?:\.\d)?)(?:v\d+)?\]', s, flags=re.I):
            val = float(bm.group(1))
            if 0 <= val < 1900 and int(val) not in (480, 576, 720, 1080, 264, 265):
                bracket_ep = bm.group(1)

        # 3. Strip all remaining [...] and (...) metadata blocks
        s = re.sub(r'\[[^\]]*\]|\([^\)]*\)', ' ', s)

        # 4. Replace dots and underscores with spaces (preserve decimal points only for .5 episodes)
        s = re.sub(r'(\d)\.5\b', r'\1_HALF_EP_', s)
        s = re.sub(r'[\._]+', ' ', s)
        s = s.replace('_HALF_EP_', '.5')

        # 5. Strip technical video/audio/release tokens & resolutions
        tech_noise = (
            r'\b(?:'
            r'\d{3,4}p|\d{3,4}x\d{3,4}|4K|8K|UHD|FHD|HD|SD|'
            r'[xh]\s*26[45]|HEVC|AVC|AV1|VP9|XviD|DivX|10\s*bit|8\s*bit|12\s*bit|Hi10P|Hi10|'
            r'HDR10\+?|HDR|DV|DoVi|Dolby\s*Vision|HLG|SDR|'
            r'WEB\s*DL|WEBRip|WEB|Blu\s*Ray|BDRip|BD|BRRip|DVDRip|HDTV|REMUX|'
            r'AAC\d*|FLAC|EAC3|AC3|DDP\d*|DD\d*|Opus|MP3|TrueHD|Atmos|DTS(?:\s*HD)?(?:\s*MA)?|'
            r'Dual\s*Audio|Multi\s*Subs?|Multiple\s*Subtitles?|Subbed|Dubbed|Uncensored|PROPER|REPACK|RERIP|'
            r'CH\d+|2CH|6CH|8CH|5\s*1|7\s*1|2\s*0|'
            r'(?:19|20)\d{2}'
            r')\b'
        )
        s = re.sub(tech_noise, ' ', s, flags=re.I)

        # Remove standalone season descriptors before further matching
        s_no_season = re.sub(
            r'\b(?:Season\s*\d{1,2}|S\d{1,2}|\d{1,2}(?:st|nd|rd|th)\s+Season|Part\s*\d{1,2}|Cour\s*\d{1,2})\b',
            ' ',
            s,
            flags=re.I
        )

        # Rule B: Explicit Episode keywords: EP05, Ep 05, Episode 05, E05, #05, 第05話
        m = re.search(r'(?:\b(?:Ep?(?:isode)?|Cap(?:itulo)?)|\#)\s*(\d{1,4}(?:\.\d)?)(?:v\d+)?\b', s_no_season, flags=re.I)
        if m:
            return _fmt(m.group(1))

        m = re.search(r'第\s*(\d{1,4}(?:\.\d)?)\s*[話话集]', s_no_season)
        if m:
            return _fmt(m.group(1))

        # Rule C: Anime/Torrent dash separator: "Title - 05", "Title - 05v2", "Title - 12.5 - EpTitle"
        dash_matches = list(re.finditer(r'-\s*(\d{1,4}(?:\.\d)?)(?:v\d+)?(?:\b|\s|-|$)', s_no_season, flags=re.I))
        if dash_matches:
            return _fmt(dash_matches[0].group(1))

        # Rule D: Bracketed episode number e.g. [05] found earlier
        if bracket_ep is not None:
            return _fmt(bracket_ep)

        # Rule E: Standalone number in cleaned title
        s_clean = re.sub(r'\s+', ' ', s_no_season).strip()
        tokens = list(re.finditer(r'\b(\d{1,4}(?:\.\d)?)(?:v\d+)?\b', s_clean, flags=re.I))
        if tokens:
            chosen = tokens[-1]
            if chosen.start() == 0 and len(tokens) == 1 and len(s_clean) > len(chosen.group(0)) + 2:
                return None, None
            val = float(chosen.group(1))
            if 0 <= val <= 1999:
                return _fmt(chosen.group(1))

        return None, None

    def _parse_chapter_info(self, filename: str):
        """
        Smart manga chapter parser supporting English & Arabic prefixes (`Ch`, `Chapter`, `الفصل`,
        `فصل`, `شابتر`, `Vol`, `المجلد`), Arabic-Indic/Persian digits, and fractional chapters (`10.5`).
        Returns (badge_str: str, sort_tuple: (vol_float, ch_float)).
        """
        if rust_bridge.HAS_RUST_CORE:
            try:
                return rust_bridge.parse_chapter_info(filename)
            except Exception:
                pass
        stem = Path(filename).stem
        # Normalize Arabic-Indic & Persian digits to ASCII
        trans = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
        norm = stem.translate(trans)

        vol_val = 0.0
        ch_val = None
        ch_str = ""

        vol_m = re.search(
            r'(?<![A-Za-z])(?:vol(?:ume)?|tome|book|v|المجلد|مجلد)[\s\._\-\#:]*(\d+(?:\.\d+)?)',
            norm,
            flags=re.I,
        )
        norm_for_ch = norm
        if vol_m:
            try:
                vol_val = float(vol_m.group(1))
                norm_for_ch = norm[:vol_m.start()] + " " + norm[vol_m.end():]
            except ValueError:
                vol_val = 0.0

        ch_m = re.search(
            r'(?<![A-Za-z])(?:ch(?:ap(?:ter)?)?|ep(?:isode)?|part|pt|c|الفصل|فصل|شابتر|\#)[\s\._\-]*(\d+(?:\.\d+)?)',
            norm_for_ch,
            flags=re.I,
        )
        if ch_m:
            ch_str = ch_m.group(1)
            try:
                ch_val = float(ch_str)
            except ValueError:
                ch_val = None
        else:
            # Strip technical years/tags in parentheses/brackets and grab remaining number
            cleaned = re.sub(r'\([^\)]*\)|\[[^\]]*\]', ' ', norm_for_ch)
            nums = re.findall(r'(\d+(?:\.\d+)?)', cleaned)
            if nums:
                ch_str = nums[-1]
                try:
                    ch_val = float(ch_str)
                except ValueError:
                    ch_val = None

        if ch_val is not None:
            fmt_ch = str(int(ch_val)) if float(ch_val).is_integer() else ch_str.lstrip("0") or ch_str
            if vol_val > 0:
                fmt_v = str(int(vol_val)) if float(vol_val).is_integer() else str(vol_val)
                return f"V{fmt_v} · {fmt_ch}", (vol_val, ch_val)
            return f"#{fmt_ch}", (0.0, ch_val)
        if vol_val > 0:
            fmt_v = str(int(vol_val)) if float(vol_val).is_integer() else str(vol_val)
            return f"Vol {fmt_v}", (vol_val, 0.0)
        return "CH", (999999.0, 999999.0)

    def _format_manga_display_title(self, filename: str, fallback_idx: int = 0) -> str:
        """
        Formats clean English display labels (e.g. `Chapter 1`, `Chapter 61.5`, `Vol 2 · Chapter 5`)
        after sorting while keeping the raw filename intact for disk operations & Details panel.
        """
        if rust_bridge.HAS_RUST_CORE:
            try:
                return rust_bridge.format_manga_display_title(filename, fallback_idx)
            except Exception:
                pass
        _, (vol_val, ch_val) = self._parse_chapter_info(filename)
        if ch_val < 999999.0:
            fmt_ch = str(int(ch_val)) if float(ch_val).is_integer() else str(ch_val)
            if 0 < vol_val < 999999.0:
                fmt_v = str(int(vol_val)) if float(vol_val).is_integer() else str(vol_val)
                if ch_val > 0:
                    return f"Vol {fmt_v} · Chapter {fmt_ch}"
                return f"Volume {fmt_v}"
            return f"Chapter {fmt_ch}"
        if 0 < vol_val < 999999.0:
            fmt_v = str(int(vol_val)) if float(vol_val).is_integer() else str(vol_val)
            return f"Volume {fmt_v}"
        if fallback_idx > 0:
            return f"Chapter {fallback_idx}"
        return Path(filename).stem

    def _is_predominantly_manga_folder(self, entries: list) -> bool:
        relevant_total = 0
        manga_count = 0
        for e in entries:
            if e.get("is_dir"):
                relevant_total += 1
            else:
                ext = Path(e.get("name", "")).suffix.lower()
                if ext in IMAGE_EXTS:
                    continue
                relevant_total += 1
                if ext in MANGA_EXTS:
                    manga_count += 1
        if relevant_total == 0 or manga_count == 0:
            return False
        return (manga_count / relevant_total) >= 0.80

    def _find_first_manga_chapter(self, folder_path: str) -> str:
        if not folder_path or not os.path.isdir(folder_path):
            return ""
        chapters = []
        try:
            with os.scandir(folder_path) as it:
                for entry in it:
                    if entry.is_file(follow_symlinks=True) and not entry.name.startswith("."):
                        if Path(entry.name).suffix.lower() in MANGA_EXTS:
                            _, sort_k = self._parse_chapter_info(entry.name)
                            chapters.append((sort_k, entry.name.lower(), entry.path))
        except OSError:
            return ""
        if not chapters:
            return ""
        chapters.sort(key=lambda x: (x[0], x[1]))
        return chapters[0][2]

    def _resolve_manga_poster_candidate(self, folder_path: str, request_if_missing: bool = True) -> str:
        if not folder_path or not os.path.isdir(folder_path):
            return ""
        norm_dir = os.path.abspath(folder_path)
        # 1. User-chosen custom poster
        custom = self.config_mgr.get_manga_custom_poster(norm_dir)
        if custom:
            return custom
        # 2. Local poster/cover/folder image inside the work directory
        for img_name in ("poster.jpg", "poster.png", "poster.webp", "cover.jpg", "cover.png", "cover.webp", "folder.jpg", "folder.png"):
            fp = os.path.join(norm_dir, img_name)
            if os.path.isfile(fp):
                return fp
        # 3. First page of the first chapter in the folder
        first_ch = self._find_first_manga_chapter(norm_dir)
        if first_ch:
            existing = self.thumb_mgr.get_existing_thumbnail(first_ch)
            if existing:
                return existing
            if request_if_missing:
                self._manga_first_chapter_to_work[os.path.abspath(first_ch)] = norm_dir
                self.thumb_mgr.request_thumbnail(first_ch, is_high_priority=True)
        return ""

    def _is_predominantly_video_folder(self, entries: list) -> bool:
        """
        Returns True ONLY if the current folder's items (ignoring subtitle & font files)
        consist of >= 90% video files (and at least 1 video file).
        """
        relevant_total = 0
        video_count = 0
        for e in entries:
            if e["is_dir"]:
                relevant_total += 1
            else:
                ext = Path(e["name"]).suffix.lower()
                if ext in SUBTITLE_EXTS or ext in FONT_EXTS:
                    continue
                relevant_total += 1
                if ext in VIDEO_EXTS:
                    video_count += 1
        if relevant_total == 0 or video_count == 0:
            return False
        return (video_count / relevant_total) >= 0.90

    def _on_directory_loaded(self, path_loaded, entries):
        if self._is_loading_directory:
            self._is_loading_directory = False
            self.isLoadingDirectoryChanged.emit()
        if str(self._current_path) in ("recent://", "trash://", "favorites://", "mediahub://") or path_loaded != str(self._current_path):
            return

        pinned_set = set(self.config_mgr.get_pinned_in_folder(path_loaded))
        for e in entries:
            e["is_pinned"] = os.path.abspath(e.get("path", "")) in pinned_set
            e["is_missing_episode"] = False
            e["season_num"] = -1

        in_lib, is_movie = self._check_path_in_media_library(path_loaded)
        lib_mode = self._get_media_library_mode(path_loaded)
        is_manga_lib = (lib_mode == "manga") or (not in_lib and self._is_tracked_manga_path(path_loaded))
        is_manga_chapter_folder = (is_manga_lib and self._is_predominantly_manga_folder(entries))
        is_episode_folder = (in_lib and not is_movie and not is_manga_lib and self._is_predominantly_video_folder(entries))

        # When inside a manga chapter folder, sort ascending by chapter number locally!
        if is_manga_chapter_folder or is_manga_lib:
            self._merge_aetherview_tracker_into_progress()
        if is_manga_chapter_folder:
            exact_fv = self.config_mgr.get_folder_view(path_loaded)
            if not exact_fv or exact_fv.get("cascade", False):
                if self._sort_by != "name":
                    self._sort_by = "name"
                    self.sortByChanged.emit()
                if not self._sort_ascending:
                    self._sort_ascending = True
                    self.sortOrderChanged.emit()
            for e in entries:
                if not e["is_dir"] and Path(e["name"]).suffix.lower() in MANGA_EXTS:
                    ch_badge, ch_sort = self._parse_chapter_info(e["name"])
                    e["episode_num"] = ch_badge
                    e["_ep_sort"] = ch_sort
                    e["is_manga_item"] = True
                    p_info = self.config_mgr.get_media_progress(e["path"])
                    e["progress"] = round(float(p_info.get("progress", 0.0) or 0.0), 4)
                    e["is_watched"] = bool(p_info.get("watched", False))
                elif e["is_dir"]:
                    e["is_manga_item"] = True
                    e["poster"] = self._resolve_manga_poster_candidate(e["path"])
            def _manga_nat_key(txt: str):
                return [int(c) if c.isdigit() else c.lower() for c in re.split(r'(\d+)', txt)]
            pinned_dirs = [e for e in entries if e["is_dir"] and e.get("is_pinned")]
            unpinned_dirs = [e for e in entries if e["is_dir"] and not e.get("is_pinned")]
            pinned_files = [e for e in entries if not e["is_dir"] and e.get("is_pinned")]
            unpinned_files = [e for e in entries if not e["is_dir"] and not e.get("is_pinned")]
            unpinned_files.sort(key=lambda x: (x.get("_ep_sort", (999999.0, 999999.0)), _manga_nat_key(x["name"])), reverse=(not self._sort_ascending))
            ordered_files = pinned_files + unpinned_files
            for idx_ch, e in enumerate(ordered_files, start=1):
                if not e["is_dir"] and Path(e["name"]).suffix.lower() in MANGA_EXTS:
                    e["episode_title"] = self._format_manga_display_title(e["name"], fallback_idx=idx_ch)
            entries[:] = pinned_dirs + pinned_files + unpinned_dirs + unpinned_files
            for e in entries:
                e.pop("_ep_sort", None)
        elif is_manga_lib:
            # Manga root folder: resolve each work folder's poster (custom or Ch. 1 page 1)
            for e in entries:
                if e["is_dir"]:
                    e["is_manga_item"] = True
                    e["poster"] = self._resolve_manga_poster_candidate(e["path"])
            self._sort_entries(entries)

        # When the current directory is an episode folder (>= 90% videos),
        # ignore inherited parent folder sort (like Date Modified on the root Anime folder)
        # and sort episodes strictly by their episode number in ascending order!
        if is_episode_folder:
            exact_fv = self.config_mgr.get_folder_view(path_loaded)
            # Only use a custom sort if the user explicitly clicked Sort inside THIS exact episode folder (not cascaded from parent)
            if not exact_fv or exact_fv.get("cascade", False):
                if self._sort_by != "name":
                    self._sort_by = "name"
                    self.sortByChanged.emit()
                if not self._sort_ascending:
                    self._sort_ascending = True
                    self.sortOrderChanged.emit()

        if in_lib and not is_manga_lib:
            unprobed_hdr = []
            for e in entries:
                if not e["is_dir"] and Path(e["name"]).suffix.lower() in VIDEO_EXTS:
                    if is_movie:
                        e["episode_num"] = ""
                        e["is_movie_item"] = True
                    else:
                        badge, ep_sort = self._parse_episode_info(e["name"])
                        e["_ep_sort"] = ep_sort
                        e["_ep_badge"] = badge
                        e["is_movie_item"] = False

                    if self.config_mgr.get_cached_hdr(e["path"], e["raw_mod"]) is None:
                        unprobed_hdr.append((e["path"], e["raw_mod"]))

            self._sort_entries(entries, is_series_lib=is_episode_folder)

            if not is_movie:
                ep_counter = 1
                for e in entries:
                    if not e["is_dir"] and Path(e["name"]).suffix.lower() in VIDEO_EXTS:
                        badge = e.pop("_ep_badge", None)
                        e.pop("_ep_sort", None)
                        e["episode_num"] = badge if badge is not None else f"{ep_counter:02d}"
                        ep_counter += 1

            # Apply any cached Jellyfin titles/overviews/posters immediately, then trigger async background sync
            for e in entries:
                if is_movie and e["is_dir"]:
                    e["is_movie_item"] = True
                cached_jf = self.jf_bridge.get_cached_item(e["path"])
                if cached_jf:
                    e["episode_title"] = cached_jf.get("title", "")
                    e["overview"] = cached_jf.get("overview", "")
                    e["rating"] = str(cached_jf.get("rating", "")) if cached_jf.get("rating") else ""
                    e["poster"] = cached_jf.get("poster", "")
                if not e["is_dir"] and not is_movie:
                    e["season_num"] = self._detect_season_number(e["name"], cached_jf)

            # Apply AniList/MAL episode titles fallback and inject missing (aired but not downloaded) episodes for linked Airing shows
            if is_episode_folder:
                airing_aid = self._find_airing_id_for_folder(path_loaded)
                if airing_aid:
                    schedules = self.airing_tracker._load_json(self.airing_tracker.schedules_file)
                    sched = schedules.get(airing_aid, {})
                    if isinstance(sched, dict):
                        ep_titles_map = sched.get("episode_titles") or {}
                        if ep_titles_map:
                            for e in entries:
                                if not e["is_dir"] and not e.get("episode_title"):
                                    _, ev = self._parse_episode_info(e["name"])
                                    if ev is not None:
                                        ek = str(int(ev)) if float(ev).is_integer() else str(ev)
                                        if ek in ep_titles_map:
                                            e["episode_title"] = ep_titles_map[ek]

                        if self.showMissingAiringEpisodes and sched.get("status") == "currently_airing":
                            next_ep = int(sched.get("next_ep", 0) or 0)
                            latest_aired = max(0, next_ep - 1)
                            if latest_aired > 0:
                                present_ep_ints = set()
                                max_season_seen = -1
                                for e in entries:
                                    if not e["is_dir"] and Path(e["name"]).suffix.lower() in VIDEO_EXTS:
                                        _, ev = self._parse_episode_info(e["name"])
                                        if ev is not None:
                                            present_ep_ints.add(int(ev))
                                        if e.get("season_num", -1) > max_season_seen:
                                            max_season_seen = int(e["season_num"])
                                for ep_i in range(1, latest_aired + 1):
                                    if ep_i not in present_ep_ints:
                                        ep_t_lbl = ep_titles_map.get(str(ep_i), "")
                                        disp_missing_title = (
                                            f"Episode {ep_i} — {ep_t_lbl} (Not Downloaded)"
                                            if ep_t_lbl else f"Episode {ep_i} — Not Downloaded Yet"
                                        )
                                        entries.append({
                                            "name": f"Episode {ep_i:02d} (Not Downloaded)",
                                            "path": f"missing://{airing_aid}/{ep_i}",
                                            "is_dir": False,
                                            "size": "Not Downloaded",
                                            "modified": "Aired",
                                            "created": "",
                                            "icon": "📡",
                                            "type": "Video",
                                            "raw_size": 0,
                                            "raw_mod": 0,
                                            "raw_created": 0,
                                            "thumb": "",
                                            "folder_previews": [],
                                            "episode_num": f"{ep_i:02d}",
                                            "progress": 0.0,
                                            "is_watched": False,
                                            "is_new": True,
                                            "is_movie_item": False,
                                            "is_hdr": False,
                                            "episode_title": disp_missing_title,
                                            "overview": "This episode has already aired but is not downloaded in your local folder yet.",
                                            "rating": "",
                                            "poster": "",
                                            "is_pinned": False,
                                            "is_missing_episode": True,
                                            "season_num": max_season_seen
                                        })
                                entries.sort(key=lambda x: (
                                    0 if x.get("is_pinned") else 1,
                                    0 if x.get("is_dir") else 1,
                                    float(x["episode_num"]) if (not x.get("is_dir") and x.get("episode_num") and x["episode_num"].replace(".", "", 1).isdigit()) else float("inf")
                                ))

            if unprobed_hdr:
                hdr_task = HdrBatchDetectorTask(unprobed_hdr, self.config_mgr, self.signals)
                self.thread_pool.start(hdr_task)

            if self.jf_bridge.is_enabled:
                jf_task = JellyfinFolderSyncTask(self.jf_bridge, path_loaded, [e for e in entries if not e.get("is_missing_episode")], self.jf_signals)
                self.thread_pool.start(jf_task)
        if is_manga_lib:
            pass
        elif not in_lib:
            self._sort_entries(entries)

        # Build Seasons list (only seasons that have >= 1 episode; show selector only if > 1 season exists)
        self._all_loaded_entries = list(entries)
        self._all_loaded_context = path_loaded
        season_counts = {}
        if in_lib and not is_movie:
            for e in entries:
                if not e.get("is_dir"):
                    sn = int(e.get("season_num", -1))
                    if sn >= 0:
                        season_counts[sn] = season_counts.get(sn, 0) + 1

        if len(season_counts) > 1:
            new_seasons = [
                {"season": sn, "label": ("Specials" if sn == 0 else f"Season {sn}"), "count": season_counts[sn]}
                for sn in sorted(season_counts.keys())
            ]
            # Auto-select the season containing the user's current resume/in-progress episode
            auto_season = new_seasons[0]["season"]
            if self._selected_season in season_counts and self.file_model._current_context_key == path_loaded:
                auto_season = self._selected_season
            else:
                res_ep = self._find_resume_episode_in_folder(path_loaded)
                if res_ep:
                    for e in entries:
                        if e.get("path") == res_ep and int(e.get("season_num", -1)) in season_counts:
                            auto_season = int(e["season_num"])
                            break
            self._available_seasons = new_seasons
            self._selected_season = auto_season
            self.seasonStateChanged.emit()
            display_entries = self._filter_entries_by_season(entries, self._selected_season)
        else:
            if self._available_seasons or self._selected_season != -1:
                self._available_seasons = []
                self._selected_season = -1
                self.seasonStateChanged.emit()
            display_entries = entries

        is_same_dir = (self.file_model._current_context_key == path_loaded)
        prev_paths = {e.get("path", "") for e in self.file_model._entries} if is_same_dir else set()
        reload_reason = self._last_reload_reason
        self._last_reload_reason = "navigate"

        self.file_model.set_entries(display_entries, context_key=path_loaded)

        if self._pending_highlight_paths:
            to_sel = [p for p in self._pending_highlight_paths if self.file_model.get_row_for_path(p) >= 0]
            self._pending_highlight_paths = []
            first_r = -1
            if to_sel:
                self._selected_paths = to_sel
                self.file_model.sync_selection_paths(self._selected_paths)
                first_r = self.file_model.get_row_for_path(to_sel[0])
                ent = self.file_model.get_entry_at(first_r)
                if ent:
                    self._last_selected_row = first_r
                    self._selected_item = dict(ent)
                self._pending_scroll_target_path = to_sel[0]
            self.selectedItemChanged.emit()
            self.selectedPathsChanged.emit()
            self.directoryModelLoaded.emit(path_loaded)
            if to_sel and first_r >= 0:
                self.scrollToRowRequested.emit(first_r, True)
                QTimer.singleShot(50, self.scrollToSelectionRequested.emit)
        elif is_same_dir and reload_reason in ("watcher", "transfer", "create") and prev_paths:
            partial_suffixes = (".part", ".crdownload", ".tmp", ".aria2", ".!qb")
            added_entries = [
                e for e in display_entries
                if e.get("path")
                and e.get("path") not in prev_paths
                and not e.get("is_missing_episode")
                and not str(e.get("name", "")).lower().endswith(partial_suffixes)
            ]
            if 0 < len(added_entries) <= 50:
                added_entries.sort(
                    key=lambda x: (
                        1 if x.get("is_dir") else 0,
                        max(float(x.get("raw_mod", 0) or 0), float(x.get("raw_created", 0) or 0))
                    ),
                    reverse=True
                )
                primary = added_entries[0]
                primary_path = primary.get("path", "")
                primary_row = self.file_model.get_row_for_path(primary_path)
                self._selected_paths = [e["path"] for e in added_entries]
                self.file_model.sync_selection_paths(self._selected_paths)
                self._last_selected_row = primary_row
                self._selected_item = dict(primary)
                self._pending_scroll_target_path = primary_path
                self.selectedItemChanged.emit()
                self.selectedPathsChanged.emit()
                self.directoryModelLoaded.emit(path_loaded)
                if primary_row >= 0:
                    self.scrollToRowRequested.emit(primary_row, True)
                    QTimer.singleShot(50, self.scrollToSelectionRequested.emit)
            else:
                self.directoryModelLoaded.emit(path_loaded)
                if self._selected_paths:
                    surviving = [p for p in self._selected_paths if self.file_model.get_row_for_path(p) >= 0]
                    if surviving != self._selected_paths:
                        self._selected_paths = surviving
                        self.file_model.sync_selection_paths(self._selected_paths)
                        if surviving:
                            first_r = self.file_model.get_row_for_path(surviving[0])
                            ent = self.file_model.get_entry_at(first_r)
                            self._last_selected_row = first_r
                            if ent and len(surviving) == 1:
                                self._selected_item = dict(ent)
                        else:
                            self._selected_item = {}
                            self._last_selected_row = -1
                        self.selectedItemChanged.emit()
                        self.selectedPathsChanged.emit()
        elif is_same_dir and self._selected_paths:
            self.directoryModelLoaded.emit(path_loaded)
            surviving = [p for p in self._selected_paths if self.file_model.get_row_for_path(p) >= 0]
            if surviving != self._selected_paths:
                self._selected_paths = surviving
                self.file_model.sync_selection_paths(self._selected_paths)
                if surviving:
                    first_r = self.file_model.get_row_for_path(surviving[0])
                    ent = self.file_model.get_entry_at(first_r)
                    self._last_selected_row = first_r
                    if ent and len(surviving) == 1:
                        self._selected_item = dict(ent)
                else:
                    self._selected_item = {}
                    self._last_selected_row = -1
                self.selectedItemChanged.emit()
                self.selectedPathsChanged.emit()
        elif not is_same_dir:
            self._selected_item = {}
            self._selected_paths = []
            self.file_model.sync_selection_paths([])
            self._last_selected_row = -1
            self.selectedItemChanged.emit()
            self.selectedPathsChanged.emit()
            self.directoryModelLoaded.emit(path_loaded)
        else:
            self.directoryModelLoaded.emit(path_loaded)

    def _load_recent_directory(self):
        self._current_path = "recent://"
        self.currentPathChanged.emit()
        self.breadcrumbsChanged.emit()
        self.mediaLibraryStateChanged.emit()
        self._apply_saved_view_for_path("recent://", default_view_override="details")

        self._selected_item = {}
        self._selected_paths = []
        self._last_selected_row = -1
        self.selectedItemChanged.emit()
        self.selectedPathsChanged.emit()

        # Clear previous folder entries immediately and show loading state so UX never lags
        self.file_model.set_entries([])
        self._is_loading_recent = True
        self.isLoadingRecentChanged.emit()

        custom_recent = self.getRecentWatchedFolders()
        scan_roots = []
        seen_r = set()

        if custom_recent:
            for cr in custom_recent:
                if cr and os.path.isdir(cr) and cr not in seen_r:
                    seen_r.add(cr)
                    scan_roots.append((cr, 6))
        else:
            hidden_mounts = set(self.config_mgr.get("hidden_sidebar_paths", []))
            priority_dirs = [
                str(Path.home() / "Downloads"),
                str(Path.home() / "Desktop"),
                str(Path.home() / "Documents"),
                str(Path.home() / "Videos"),
                str(Path.home() / "Pictures"),
                str(Path.home() / "Music"),
                str(Path.home()),
            ]
            for lib in self.getMediaLibraries():
                if lib.get("path"):
                    priority_dirs.insert(0, lib["path"])

            for pd in priority_dirs:
                if pd and os.path.isdir(pd) and pd not in seen_r and pd not in hidden_mounts:
                    seen_r.add(pd)
                    scan_roots.append((pd, 5 if pd != str(Path.home()) else 3))

            for drv in self.getDrives():
                if not drv.get("mounted", True):
                    continue
                mp = drv.get("path", "")
                if mp and mp != "/" and not mp.startswith("unmounted://") and os.path.isdir(mp) and mp not in seen_r and mp not in hidden_mounts:
                    seen_r.add(mp)
                    scan_roots.append((mp, 5))

        task = RecentScannerTask(
            scan_roots,
            self._show_hidden,
            self._format_size,
            self._determine_icon_and_type,
            self.thumb_mgr,
            self.signals
        )
        self.thread_pool.start(task)

    def _on_recent_entries_ready(self, entries: list):
        self._is_loading_recent = False
        self.isLoadingRecentChanged.emit()
        if str(self._current_path) != "recent://":
            return
        self.file_model.set_entries(entries, context_key="recent://")

    def _on_trash_size_ready(self, total_bytes: int, item_count: int):
        self._trash_total_size_str = self._format_size(max(0, int(total_bytes)))
        self._trash_item_count = int(item_count)
        self.trashInfoChanged.emit()

    def _sort_entries(self, entries, is_series_lib: bool = False):
        if rust_bridge.HAS_RUST_CORE and entries:
            try:
                exact_fv = self.config_mgr.get_folder_view(str(self._current_path)) if is_series_lib else None
                has_manual = bool(is_series_lib and exact_fv and not exact_fv.get("cascade", False) and self._sort_by != "name")
                ep_rev = bool(is_series_lib and not self._sort_ascending) if (exact_fv and not exact_fv.get("cascade", False)) else False
                order = rust_bridge.sort_entry_indices(
                    [e["name"] for e in entries],
                    [bool(e["is_dir"]) for e in entries],
                    [int(e.get("raw_size", 0) or 0) for e in entries],
                    [float(e.get("raw_mod", 0.0) or 0.0) for e in entries],
                    [float(e.get("raw_created", 0.0) or 0.0) for e in entries],
                    [bool(e.get("is_pinned", False)) for e in entries],
                    [e.get("_ep_sort") for e in entries],
                    self._sort_by,
                    bool(self._sort_ascending),
                    bool(is_series_lib),
                    has_manual,
                    ep_rev,
                )
                combined = [entries[i] for i in order]
                if self._recent_extracted_paths and str(self._current_path) == self._recent_extracted_dir:
                    ext_set = set(self._recent_extracted_paths)
                    normal_items = [e for e in combined if os.path.abspath(e.get("path", "")) not in ext_set]
                    bottom_items = [e for e in combined if os.path.abspath(e.get("path", "")) in ext_set]
                    combined = normal_items + bottom_items
                entries[:] = combined
                return
            except Exception:
                pass
        rev = not self._sort_ascending

        def natural_keys(text):
            return [int(c) if idx % 2 == 1 else c for idx, c in enumerate(re.split(r'(\d+)', text.lower()))]

        if self._sort_by == "size":
            base_key = lambda x: x["raw_size"]
        elif self._sort_by == "modified":
            base_key = lambda x: x["raw_mod"]
        elif self._sort_by == "created":
            base_key = lambda x: x["raw_created"]
        else:
            base_key = lambda x: natural_keys(x["name"])

        dirs = sorted([e for e in entries if e["is_dir"]], key=base_key, reverse=rev)

        if is_series_lib:
            # In a >=90% video episode folder, sort video files strictly by their extracted episode number!
            ep_key = lambda x: (
                0 if x.get("_ep_sort") is not None else 1,
                float(x["_ep_sort"]) if x.get("_ep_sort") is not None else float("inf"),
                natural_keys(x["name"])
            )
            exact_fv = self.config_mgr.get_folder_view(str(self._current_path))
            has_manual_override = bool(exact_fv and not exact_fv.get("cascade", False) and self._sort_by != "name")
            if has_manual_override:
                files = sorted([e for e in entries if not e["is_dir"]], key=base_key, reverse=rev)
            else:
                ep_rev = (not self._sort_ascending) if (exact_fv and not exact_fv.get("cascade", False)) else False
                files = sorted([e for e in entries if not e["is_dir"]], key=ep_key, reverse=ep_rev)
        else:
            files = sorted([e for e in entries if not e["is_dir"]], key=base_key, reverse=rev)

        pinned_dirs = [e for e in dirs if e.get("is_pinned", False)]
        unpinned_dirs = [e for e in dirs if not e.get("is_pinned", False)]
        pinned_files = [e for e in files if e.get("is_pinned", False)]
        unpinned_files = [e for e in files if not e.get("is_pinned", False)]
        combined = pinned_dirs + pinned_files + unpinned_dirs + unpinned_files

        # Windows Explorer style: Keep newly extracted items temporarily at the very bottom of the current folder!
        if self._recent_extracted_paths and str(self._current_path) == self._recent_extracted_dir:
            ext_set = set(self._recent_extracted_paths)
            normal_items = [e for e in combined if os.path.abspath(e.get("path", "")) not in ext_set]
            bottom_items = [e for e in combined if os.path.abspath(e.get("path", "")) in ext_set]
            combined = normal_items + bottom_items

        entries[:] = combined

    def _format_size(self, size):
        try:
            val = max(0.0, float(size))
        except (ValueError, TypeError):
            return "0 B"
        if val < 1024.0:
            return f"{int(val)} B"
        for unit in ['KB', 'MB', 'GB', 'TB']:
            val /= 1024.0
            if val < 1024.0:
                return f"{val:.1f} {unit}"
        return f"{val:.1f} PB"

    @Slot(str)
    @Slot(str, bool)
    def requestItemThumbnail(self, file_path_str: str, is_high_priority: bool = False):
        self.thumb_mgr.request_thumbnail(file_path_str, is_high_priority=is_high_priority)

    @Slot(list)
    def updateActiveVisibleWindow(self, visible_paths: list):
        if visible_paths:
            self.thumb_mgr.prune_stale_requests(set(visible_paths))

    @Slot(str)
    @Slot(str, bool)
    def requestFolderPreview(self, folder_path_str: str, is_high_priority: bool = False):
        self.thumb_mgr.request_folder_preview(folder_path_str, self._show_hidden, is_high_priority=is_high_priority)

    @Slot(int, int)
    @Slot(int, int, int, int)
    def ensureVisibleRangePreviews(self, screen_start: int, screen_end: int, buffer_start: int = -1, buffer_end: int = -1):
        """
        Smart Viewport Watchdog: inspects the exact visible rows and 1-page buffer directly in Python
        so QML never misses a single thumbnail or folder preview.
        """
        total = self.file_model.rowCount()
        if total <= 0:
            return

        s_start = max(0, min(total - 1, int(screen_start)))
        s_end = max(s_start, min(total - 1, int(screen_end)))
        b_start = max(0, min(total - 1, int(buffer_start if buffer_start >= 0 else s_start)))
        b_end = max(b_start, min(total - 1, int(buffer_end if buffer_end >= 0 else s_end)))

        active_window_paths = set()

        # Pass 1: Strictly visible on-screen items (High priority)
        for idx in range(s_start, s_end + 1):
            ent = self.file_model.get_entry_at(idx)
            if not ent:
                continue
            p = ent.get("path", "")
            if not p:
                continue
            active_window_paths.add(p)
            if ent.get("is_dir"):
                fps = ent.get("folder_previews")
                if not fps:
                    self.thumb_mgr.request_folder_preview(p, self._show_hidden, is_high_priority=True)
            elif self.thumb_mgr.is_supported_thumb_ext(p):
                th = ent.get("thumb", "")
                if not th:
                    self.thumb_mgr.request_thumbnail(p, is_high_priority=True)

        # Pass 2: 1-Page pre-fetch buffer above & below (Normal priority)
        for idx in range(b_start, b_end + 1):
            if s_start <= idx <= s_end:
                continue
            ent = self.file_model.get_entry_at(idx)
            if not ent:
                continue
            p = ent.get("path", "")
            if not p:
                continue
            active_window_paths.add(p)
            if ent.get("is_dir"):
                fps = ent.get("folder_previews")
                if not fps:
                    self.thumb_mgr.request_folder_preview(p, self._show_hidden, is_high_priority=False)
            elif self.thumb_mgr.is_supported_thumb_ext(p):
                th = ent.get("thumb", "")
                if not th:
                    self.thumb_mgr.request_thumbnail(p, is_high_priority=False)

        if active_window_paths:
            self.thumb_mgr.prune_stale_requests(active_window_paths)

    def _trigger_background_airing_sync(self, force: bool = False):
        if getattr(self.airing_tracker, "_sync_in_progress", False):
            return
        self.airing_tracker._sync_in_progress = True

        def _bg_worker():
            try:
                mal_changed = self.airing_tracker.sync_mal_cache_sync(force=force)
                ani_changed = self.airing_tracker.sync_anilist_schedules_sync(force=force)
                aired = self.airing_tracker.check_and_advance_airing_timers_sync(send_os_notification=True)
                if (mal_changed or ani_changed or aired or force) and str(self._current_path) == "mediahub://":
                    self.refreshMediaHub()
            except Exception:
                pass
            finally:
                self.airing_tracker._sync_in_progress = False

        QThreadPool.globalInstance().start(_bg_worker)

    def _on_airing_minute_tick(self):
        # Fast local timer check (only send OS notification from app if background daemon is not running, preventing duplicates!)
        try:
            daemon_alive = self._is_daemon_process_alive()
            aired = self.airing_tracker.check_and_advance_airing_timers_sync(send_os_notification=not daemon_alive)
            if str(self._current_path) == "mediahub://":
                self.refreshMediaHub()
            if not daemon_alive and self.airing_tracker.needs_background_sync():
                self._trigger_background_airing_sync(force=False)
        except Exception:
            pass

    def _get_highest_watched_ep_in_folder(self, folder_path: str) -> int:
        if not folder_path or not os.path.isdir(folder_path):
            return 0
        highest = 0
        stack = [(os.path.abspath(folder_path), 0)]
        visited = 0
        while stack and visited < 15:
            curr_d, depth = stack.pop(0)
            visited += 1
            try:
                with os.scandir(curr_d) as it:
                    for entry in it:
                        if entry.name.startswith("."):
                            continue
                        if entry.is_dir(follow_symlinks=True) and depth < 2:
                            stack.append((entry.path, depth + 1))
                        elif entry.is_file(follow_symlinks=True) and Path(entry.name).suffix.lower() in VIDEO_EXTS:
                            p_info = self.config_mgr.get_media_progress(entry.path)
                            if p_info.get("watched", False) or float(p_info.get("progress", 0.0) or 0.0) >= 0.90:
                                _, ep_val = self._parse_episode_info(entry.name)
                                if ep_val is not None and int(ep_val) > highest:
                                    highest = int(ep_val)
            except OSError:
                pass
        return highest

    def _build_airing_hub_items(self) -> list:
        """
        100% Local & Instant Builder:
        - Reads local anime_cache.json and schedules.json without any network requests.
        - Uses ONLY explicit user links (no false-positive auto-linking).
        - Calculates episode progress strictly from local watched episodes (linked folder + manual +/- counter), NOT from MAL watched count.
        - Automatically marks and removes anime from Airing once finished (just like the Discord bot).
        """
        cache = self.airing_tracker._load_json(self.airing_tracker.cache_file)
        schedules = self.airing_tracker._load_json(self.airing_tracker.schedules_file)
        user_items = cache.get(self.airing_tracker.mal_username, {})
        ignored_ids = set(str(x) for x in (self.config_mgr.get("airing_ignored_ids", []) or []))
        links_map = dict(self.config_mgr.get("airing_links", {}) or {})
        local_ep_map = dict(self.config_mgr.get("airing_local_eps", {}) or {})
        dirty_schedules = False

        items_out = []
        now_ts = time.time()

        # Combine MAL tracked anime + locally added custom AniList works
        combined_sources = []
        for aid, udata in user_items.items():
            combined_sources.append((str(aid), udata, False))

        custom_al_ids = [str(x).strip() for x in (self.config_mgr.get("airing_custom_ids", []) or []) if str(x).strip()]
        for cid in custom_al_ids:
            ckey = f"al_{cid}"
            c_sched = schedules.get(ckey, {})
            combined_sources.append((ckey, {
                "title": c_sched.get("title") or f"AniList #{cid}",
                "status": "watching",
                "airing_status": c_sched.get("status", "currently_airing"),
                "score": c_sched.get("score", 0),
                "total_episodes": c_sched.get("total_eps") or 0,
                "updated_at": c_sched.get("last_sync", "")
            }, True))

        for aid_str, udata, is_custom_al in combined_sources:
            if aid_str.startswith("manga_") or aid_str in ignored_ids:
                continue
            if not is_custom_al and udata.get("status") not in ("watching", "plan_to_watch"):
                continue

            sched = schedules.get(aid_str, {})
            if sched and sched.get("status") == "finished":
                continue
            if not is_custom_al and not sched and udata.get("airing_status", "currently_airing") != "currently_airing":
                continue

            title = str(sched.get("title") or udata.get("title") or f"Anime #{aid_str}")
            poster_local = self.airing_tracker.get_cached_poster_path(aid_str)

            # Strictly explicit manual link only — never auto-link!
            linked_path = str(links_map.get(aid_str, "") or "")
            if linked_path and not os.path.exists(linked_path):
                linked_path = ""

            folder_watched_eps = self._get_highest_watched_ep_in_folder(linked_path) if linked_path else 0
            if aid_str in local_ep_map:
                effective_watched = max(int(local_ep_map.get(aid_str, 0) or 0), folder_watched_eps)
            else:
                effective_watched = folder_watched_eps

            next_ep = int(sched.get("next_ep", 0) or 0)
            next_air_ts = float(sched.get("next_air_timestamp", 0) or 0)
            total_eps = int(sched.get("total_eps") or udata.get("total_episodes") or 0)
            latest_aired_ep = max(0, next_ep - 1) if next_ep > 0 else effective_watched

            # Auto-remove from Airing if the user completed all episodes of the show
            if total_eps > 0 and effective_watched >= total_eps:
                if aid_str in schedules and schedules[aid_str].get("status") != "finished":
                    schedules[aid_str]["status"] = "finished"
                    dirty_schedules = True
                continue

            behind_count = max(0, latest_aired_ep - effective_watched)
            if latest_aired_ep == 0:
                status_label = f"📡 Ep 1 Soon"
                is_going_tight = True
            elif behind_count == 0:
                status_label = f"Going tight!"
                is_going_tight = True
            elif behind_count == 1:
                status_label = f"1 episode behind..."
                is_going_tight = False
            else:
                status_label = f"{behind_count} episodes behind..."
                is_going_tight = False

            if next_air_ts > now_ts:
                rem_sec = int(next_air_ts - now_ts)
                days, rem = divmod(rem_sec, 86400)
                hours, rem = divmod(rem, 3600)
                mins = rem // 60
                if days > 0:
                    air_badge = f"EP {next_ep} in {days}d {hours}h"
                elif hours > 0:
                    air_badge = f"EP {next_ep} in {hours}h {mins}m"
                else:
                    air_badge = f"EP {next_ep} in {mins}m"
            elif next_ep > 0:
                air_badge = f"EP {next_ep} Airing"
            else:
                air_badge = f"Watched {effective_watched}"

            denom = total_eps if total_eps > 0 else max(1, latest_aired_ep)
            prog_ratio = min(1.0, max(0.0, float(effective_watched) / float(denom))) if denom > 0 else 0.0

            card_path = linked_path if linked_path else f"airing://{aid_str}"
            items_out.append({
                "name": title,
                "display_title": title,
                "subtitle": status_label,
                "badge": air_badge,
                "path": card_path,
                "is_dir": True if linked_path else False,
                "size": f"Local: Ep {effective_watched} / {total_eps if total_eps > 0 else '?'}",
                "modified": str(sched.get("last_sync") or udata.get("updated_at") or ""),
                "created": "",
                "icon": "📡",
                "type": "Airing Anime",
                "raw_size": 0,
                "raw_mod": next_air_ts if next_air_ts > 0 else 9999999999.0,
                "raw_created": 0,
                "thumb": poster_local,
                "folder_previews": [],
                "episode_num": str(latest_aired_ep) if latest_aired_ep > 0 else "",
                "progress": round(prog_ratio, 4),
                "is_watched": False,
                "is_new": behind_count > 0,
                "is_movie_item": True,
                "is_hdr": False,
                "episode_title": f"{title} ({status_label})",
                "overview": (
                    f"Tracking Status: {status_label}\n"
                    f"Local Watched Progress: {effective_watched} / {total_eps if total_eps > 0 else '?'} episodes\n"
                    f"Latest Aired Episode: EP {latest_aired_ep}\n"
                    f"Linked Media Hub Folder: {linked_path if linked_path else 'Not linked (Right-click -> Link with Media Hub Work)'}"
                ),
                "rating": str(udata.get("score", "")) if udata.get("score") else "",
                "poster": poster_local,
                "is_airing_card": True,
                "airing_id": aid_str,
                "linked_path": linked_path,
                "local_watched_eps": effective_watched,
                "behind_count": behind_count,
                "is_going_tight": is_going_tight
            })

        if dirty_schedules:
            self.airing_tracker._save_json(self.airing_tracker.schedules_file, schedules)

        items_out.sort(key=lambda x: (0 if x.get("raw_mod", 0) > now_ts else 1, x.get("raw_mod", 0)))
        return items_out

    @Property(str, notify=mediaHubConfigChanged)
    def malUsername(self) -> str:
        return self.airing_tracker.mal_username

    @Property(str, notify=mediaHubConfigChanged)
    def malClientId(self) -> str:
        return self.airing_tracker.mal_client_id

    @Property(str, notify=mediaHubConfigChanged)
    def malAccessToken(self) -> str:
        return self.airing_tracker.mal_access_token

    @Slot(str, str, str)
    def saveAiringConfig(self, username: str, client_id: str, access_token: str):
        self.config_mgr.set("mal_username", username.strip() or "CriticalweebR18")
        self.config_mgr.set("mal_client_id", client_id.strip())
        self.config_mgr.set("mal_access_token", access_token.strip())
        self.mediaHubConfigChanged.emit()
        self.toastMessage.emit("✔ Saved Airing Tracker settings — Syncing MAL & AniList...")
        self.forceSyncAiringNow()

    @Slot()
    def forceSyncAiringNow(self):
        self.toastMessage.emit("Syncing MAL & AniList Airing schedules in background...")
        self._trigger_background_airing_sync(force=True)

    @Slot(result=list)
    def getCustomAiringWorks(self) -> list:
        custom_ids = [str(x).strip() for x in (self.config_mgr.get("airing_custom_ids", []) or []) if str(x).strip()]
        schedules = self.airing_tracker._load_json(self.airing_tracker.schedules_file)
        links = dict(self.config_mgr.get("airing_links", {}) or {})
        out = []
        for cid in custom_ids:
            ckey = f"al_{cid}"
            sc = schedules.get(ckey, {}) if isinstance(schedules.get(ckey), dict) else {}
            out.append({
                "id": cid,
                "airing_id": ckey,
                "title": str(sc.get("title") or f"AniList #{cid}"),
                "poster": self.airing_tracker.get_cached_poster_path(ckey),
                "next_ep": int(sc.get("next_ep", 0) or 0),
                "status": str(sc.get("status") or "currently_airing"),
                "linked_path": str(links.get(ckey, "") or ""),
                "ep_titles_count": len(sc.get("episode_titles") or {})
            })
        return out

    @Slot(str)
    def addCustomAiringByAnilistId(self, raw_id_or_url: str):
        clean_raw = str(raw_id_or_url or "").strip()
        if not clean_raw:
            return
        self.toastMessage.emit("🔍 Fetching anime metadata & poster from AniList...")

        def _add_worker():
            try:
                ok, msg, _ = self.airing_tracker.add_custom_anilist_sync(clean_raw)
                self.toastMessage.emit(msg)
                if ok:
                    self.mediaHubConfigChanged.emit()
                    self.notificationSettingsChanged.emit()
                    self.signals.requestRefresh.emit()
            except Exception as e:
                self.toastMessage.emit(f"⚠️ AniList tracker error: {e}")

        self._run_bg_task(_add_worker)

    @Slot(str)
    def removeCustomAiringWork(self, airing_or_al_id: str):
        if not airing_or_al_id:
            return
        if self.airing_tracker.remove_custom_anilist(airing_or_al_id):
            self.mediaHubConfigChanged.emit()
            self.notificationSettingsChanged.emit()
            self.toastMessage.emit("🗑️ Removed custom AniList work from Airing Tracker")
            if str(self._current_path) == "mediahub://":
                self.refreshMediaHub()

    @Slot(str, int)
    def adjustAiringEpisode(self, airing_id: str, delta: int):
        clean_id = str(airing_id).replace("airing://", "").strip()
        if not clean_id:
            return
        local_ep_map = dict(self.config_mgr.get("airing_local_eps", {}) or {})
        links_map = dict(self.config_mgr.get("airing_links", {}) or {})
        linked_path = str(links_map.get(clean_id, "") or "")
        folder_eps = self._get_highest_watched_ep_in_folder(linked_path) if (linked_path and os.path.exists(linked_path)) else 0

        cur_val = int(local_ep_map.get(clean_id, folder_eps) or 0)
        new_val = max(0, cur_val + int(delta))

        schedules = self.airing_tracker._load_json(self.airing_tracker.schedules_file)
        cache = self.airing_tracker._load_json(self.airing_tracker.cache_file).get(self.airing_tracker.mal_username, {})
        sched = schedules.get(clean_id, {})
        udata = cache.get(clean_id, {})
        total_eps = int(sched.get("total_eps") or udata.get("total_episodes") or 0)
        if total_eps > 0:
            new_val = min(total_eps, new_val)

        local_ep_map[clean_id] = new_val
        self.config_mgr.set("airing_local_eps", local_ep_map)

        # Also mark/unmark matching episode inside linked local folder if present!
        if linked_path and os.path.isdir(linked_path):
            target_ep_to_toggle = new_val if delta > 0 else (cur_val if delta < 0 else -1)
            mark_watched_state = True if delta > 0 else False
            if target_ep_to_toggle > 0:
                try:
                    for root_d, _, files in os.walk(linked_path):
                        for fn in files:
                            if Path(fn).suffix.lower() in VIDEO_EXTS and not fn.startswith("."):
                                _, ep_v = self._parse_episode_info(fn)
                                if ep_v is not None and int(ep_v) == target_ep_to_toggle:
                                    fp = os.path.join(root_d, fn)
                                    cur_p = self.config_mgr.get_media_progress(fp)
                                    dur = cur_p.get("duration", 100.0) or 100.0
                                    self.config_mgr.set_media_progress(fp, 0.0, dur, watched=mark_watched_state)
                except Exception:
                    pass

        title = str(sched.get("title") or udata.get("title") or f"Anime #{clean_id}")
        if total_eps > 0 and new_val >= total_eps:
            if clean_id in schedules:
                schedules[clean_id]["status"] = "finished"
                self.airing_tracker._save_json(self.airing_tracker.schedules_file, schedules)
            self.toastMessage.emit(f"🏁 Completed '{title}' (Ep {new_val}/{total_eps}) — Removed from Airing!")
        else:
            self.toastMessage.emit(f"📺 {title}: Local Progress set to Episode {new_val}")

        if str(self._current_path) == "mediahub://":
            self.refreshMediaHub()

    @Slot()
    def clearAllAiringLinks(self):
        self.config_mgr.set("airing_links", {})
        self.mediaHubConfigChanged.emit()
        self.toastMessage.emit("⛓️‍💥 Cleared all Airing folder links")
        if str(self._current_path) == "mediahub://":
            self.refreshMediaHub()

    @Slot(str)
    def ignoreAiringItem(self, airing_id: str):
        clean_id = str(airing_id).replace("airing://", "").strip()
        if not clean_id:
            return
        ignored = list(self.config_mgr.get("airing_ignored_ids", []) or [])
        if clean_id not in ignored:
            ignored.append(clean_id)
            self.config_mgr.set("airing_ignored_ids", ignored)
            self.mediaHubConfigChanged.emit()
            self.toastMessage.emit("🚫 Ignored anime from Airing tab (Can be restored in Settings)")
            if str(self._current_path) == "mediahub://":
                self.refreshMediaHub()

    @Slot(str)
    def restoreIgnoredAiringItem(self, airing_id: str):
        clean_id = str(airing_id).strip()
        ignored = [str(x) for x in (self.config_mgr.get("airing_ignored_ids", []) or []) if str(x) != clean_id]
        self.config_mgr.set("airing_ignored_ids", ignored)
        self.mediaHubConfigChanged.emit()
        self.toastMessage.emit("✔ Restored anime to Airing tab")
        if str(self._current_path) == "mediahub://":
            self.refreshMediaHub()

    # ==========================================================================
    # Notification Center Full Configuration & Per-Work Controls
    # ==========================================================================

    @Slot(result=dict)
    def getNotificationSettings(self) -> dict:
        return self.airing_tracker.get_notification_config()

    @Slot(str, "QVariant")
    def updateNotificationSetting(self, key: str, value):
        cfg = self.airing_tracker.get_notification_config()
        cfg[key] = value
        self.config_mgr.set("notification_settings", cfg)
        self.notificationSettingsChanged.emit()

    @Slot(dict)
    def saveNotificationSettings(self, new_cfg: dict):
        cfg = self.airing_tracker.get_notification_config()
        if isinstance(new_cfg, dict):
            cfg.update(new_cfg)
        self.config_mgr.set("notification_settings", cfg)
        self.notificationSettingsChanged.emit()
        self.toastMessage.emit("🔔 Saved Notification Center settings")

    @Slot(result=list)
    def getTrackedWorksNotificationList(self) -> list:
        """
        Returns all tracked/airing works so the user can toggle notifications per anime.
        All works are ON by default unless explicitly in disabled_anime_ids.
        """
        ncfg = self.airing_tracker.get_notification_config()
        disabled_ids = {str(x) for x in (ncfg.get("disabled_anime_ids") or [])}
        ignored_ids = {str(x) for x in (self.config_mgr.get("airing_ignored_ids", []) or [])}
        cache = self.airing_tracker._load_json(self.airing_tracker.cache_file).get(self.airing_tracker.mal_username, {})
        schedules = self.airing_tracker._load_json(self.airing_tracker.schedules_file)
        local_ep_overrides = dict(self.config_mgr.get("airing_local_eps", {}) or {})
        links_map = dict(self.config_mgr.get("airing_links", {}) or {})

        works = []
        seen_ids = set()

        for aid, udata in cache.items():
            aid_str = str(aid)
            if aid_str.startswith("manga_") or aid_str in ignored_ids:
                continue
            if udata.get("status") not in ("watching", "plan_to_watch"):
                continue
            sched = schedules.get(aid_str, {})
            if sched and sched.get("status") == "finished":
                continue
            if not sched and udata.get("airing_status", "currently_airing") != "currently_airing":
                continue

            seen_ids.add(aid_str)
            title = str(sched.get("title") or udata.get("title") or f"Anime #{aid_str}")
            poster = self.airing_tracker.get_cached_poster_path(aid_str)
            next_ep = int(sched.get("next_ep", 1) or 1)
            next_ts = float(sched.get("next_air_timestamp", 0) or 0)
            watched_eps = self.airing_tracker._compute_local_watched_eps(aid_str, local_ep_overrides, links_map)
            works.append({
                "id": aid_str,
                "title": title,
                "poster": poster,
                "next_ep": next_ep,
                "next_ts": next_ts,
                "watched_eps": watched_eps,
                "enabled": aid_str not in disabled_ids
            })

        # Also include locally added custom AniList works in Notification Center
        custom_al_ids = [str(x).strip() for x in (self.config_mgr.get("airing_custom_ids", []) or []) if str(x).strip()]
        for cid in custom_al_ids:
            ckey = f"al_{cid}"
            if ckey in seen_ids or ckey in ignored_ids:
                continue
            sched = schedules.get(ckey, {})
            if not isinstance(sched, dict):
                continue
            seen_ids.add(ckey)
            title = str(sched.get("title") or f"AniList #{cid}")
            poster = self.airing_tracker.get_cached_poster_path(ckey)
            next_ep = int(sched.get("next_ep", 1) or 1)
            next_ts = float(sched.get("next_air_timestamp", 0) or 0)
            watched_eps = self.airing_tracker._compute_local_watched_eps(ckey, local_ep_overrides, links_map)
            works.append({
                "id": ckey,
                "title": f"{title} [AniList]",
                "poster": poster,
                "next_ep": next_ep,
                "next_ts": next_ts,
                "watched_eps": watched_eps,
                "enabled": ckey not in disabled_ids
            })

        works.sort(key=lambda w: w["title"].lower())
        return works

    @Slot(str, bool)
    def setWorkNotificationEnabled(self, anime_id: str, enabled: bool):
        clean_id = str(anime_id).strip()
        if not clean_id:
            return
        ncfg = self.airing_tracker.get_notification_config()
        disabled = [str(x) for x in (ncfg.get("disabled_anime_ids") or []) if str(x) != clean_id]
        if not enabled:
            disabled.append(clean_id)
        ncfg["disabled_anime_ids"] = disabled
        self.config_mgr.set("notification_settings", ncfg)
        self.notificationSettingsChanged.emit()

    @Slot(bool)
    def setAllWorksNotificationsEnabled(self, enabled: bool):
        ncfg = self.airing_tracker.get_notification_config()
        if enabled:
            ncfg["disabled_anime_ids"] = []
        else:
            all_works = self.getTrackedWorksNotificationList()
            ncfg["disabled_anime_ids"] = [w["id"] for w in all_works]
        self.config_mgr.set("notification_settings", ncfg)
        self.notificationSettingsChanged.emit()
        self.toastMessage.emit("🔔 Enabled notifications for all works" if enabled else "🔕 Muted notifications for all works")

    @Slot()
    def sendTestNotification(self):
        works = self.getTrackedWorksNotificationList()
        sample_title = works[0]["title"] if works else "The Eminence in Shadow"
        sample_poster = works[0]["poster"] if works else ""
        sample_ep = works[0]["next_ep"] if works else 15
        sample_watched = works[0]["watched_eps"] if works else 14
        self.airing_tracker.dispatch_formatted_notification(
            aid_str="test",
            title=sample_title,
            ep_num=sample_ep,
            watched_eps=sample_watched,
            poster_local=sample_poster,
            event_type="test",
            event_label="🔔 Test Notification from Find Notification Center!",
            force_send=True
        )
        self.toastMessage.emit("🔔 Sent test desktop notification")

    @Slot()
    def clearAllIgnoredAiringItems(self):
        self.config_mgr.set("airing_ignored_ids", [])
        self.mediaHubConfigChanged.emit()
        self.toastMessage.emit("✔ Restored all ignored Airing items")
        if str(self._current_path) == "mediahub://":
            self.refreshMediaHub()

    @Slot(result=list)
    def getIgnoredAiringItems(self) -> list:
        ignored = [str(x) for x in (self.config_mgr.get("airing_ignored_ids", []) or [])]
        if not ignored:
            return []
        cache = self.airing_tracker._load_json(self.airing_tracker.cache_file).get(self.airing_tracker.mal_username, {})
        schedules = self.airing_tracker._load_json(self.airing_tracker.schedules_file)
        out = []
        for aid in ignored:
            t = (schedules.get(aid) or {}).get("title") or (cache.get(aid) or {}).get("title") or f"Anime ID #{aid}"
            out.append({"id": aid, "title": t})
        return out

    @Slot(result=list)
    def getMediaHubLinkCandidates(self) -> list:
        candidates = []
        seen = set()
        show_manga = bool(self.config_mgr.get("show_manga_in_media_hub", True))
        for lib in self.getMediaLibraries():
            if not show_manga and lib.get("mode") in ("manga", "novels"):
                continue
            lp = lib.get("path", "")
            if not lp or not os.path.isdir(lp):
                continue
            try:
                with os.scandir(lp) as it:
                    for entry in it:
                        if entry.is_dir() and not entry.name.startswith("."):
                            ap = os.path.abspath(entry.path)
                            if ap not in seen:
                                seen.add(ap)
                                candidates.append({"name": entry.name, "path": ap, "lib_name": lib.get("name", "")})
            except OSError:
                pass
        candidates.sort(key=lambda x: x["name"].lower())
        return candidates

    @Slot(str, str)
    def linkAiringToMediaFolder(self, airing_id: str, folder_path: str):
        clean_id = str(airing_id).replace("airing://", "").strip()
        if not clean_id:
            return
        links = dict(self.config_mgr.get("airing_links", {}) or {})
        if not folder_path or not folder_path.strip():
            links.pop(clean_id, None)
            self.config_mgr.set("airing_links", links)
            self.toastMessage.emit("🔗 Unlinked local folder from Airing entry")
        else:
            norm_p = os.path.abspath(os.path.expanduser(folder_path.strip()))
            if os.path.exists(norm_p):
                links[clean_id] = norm_p
                self.config_mgr.set("airing_links", links)
                self.toastMessage.emit(f"🔗 Linked Airing anime to '{Path(norm_p).name}'")
        self.mediaHubConfigChanged.emit()
        if str(self._current_path) == "mediahub://":
            self.refreshMediaHub()

    @Slot(str)
    def openEntry(self, file_path_str: str):
        if file_path_str.startswith("unmounted://"):
            self.mountDrive(file_path_str, True)
            return
        if file_path_str.startswith("missing://"):
            self.toastMessage.emit("📥 This aired episode is not downloaded locally yet")
            return
        if file_path_str.startswith("airing://"):
            aid = file_path_str.replace("airing://", "").strip()
            links = dict(self.config_mgr.get("airing_links", {}) or {})
            linked_p = links.get(aid, "")
            if linked_p and os.path.exists(linked_p):
                if os.path.isdir(linked_p) and self.canResumeFolder(linked_p):
                    self.resumeMediaFolder(linked_p)
                else:
                    self.openEntry(linked_p)
            else:
                self.toastMessage.emit("🔗 Right-click this Airing card -> 'Link with Media Hub Work' to link its local folder")
            return
        if file_path_str in ("recent://", "trash://", "favorites://", "mediahub://") or file_path_str.startswith("analyzer://"):
            self.navigateTo(file_path_str)
            return

        path = Path(file_path_str)
        if path.is_dir():
            if str(self._current_path).startswith("analyzer://"):
                self.navigateTo(f"analyzer://{str(path)}")
            else:
                self.navigateTo(str(path))
        else:
            if self.picker_ctx.isActive:
                self.picker_ctx.setSelectedPath(str(path))
                self.confirmPickerSelection()
            else:
                custom_cmd = self._get_custom_open_command_for_ext(path.suffix.lower())
                if custom_cmd:
                    self.openWithApp(str(path), custom_cmd)
                elif path.suffix.lower() in VIDEO_EXTS and shutil.which("mpv"):
                    self._launch_in_mpv_with_tracking(str(path), hdr_mode=None)
                elif path.suffix.lower() in MANGA_EXTS and self._find_aetherview_binary():
                    self._launch_in_aetherview(str(path))
                elif self.isArchiveFile(str(path)):
                    self.inspectArchiveContents(str(path), "")
                elif self.isExecutableFile(str(path)):
                    self.runExecutable(str(path), in_terminal=False)
                else:
                    subprocess.Popen(["xdg-open", str(path)], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    @Slot(str, bool)
    def runExecutable(self, file_path_str: str, in_terminal: bool = False):
        if not file_path_str or not os.path.isfile(file_path_str):
            return
        try:
            abs_p = os.path.abspath(file_path_str)
            parent_d = os.path.dirname(abs_p)
            if not os.access(abs_p, os.X_OK):
                st = os.stat(abs_p)
                os.chmod(abs_p, st.st_mode | stat_mod.S_IXUSR)
            if in_terminal:
                term_env = os.environ.get("TERMINAL")
                terms = [[term_env, "-e", abs_p]] if term_env else []
                terms += [
                    ["xdg-terminal-exec", abs_p],
                    ["kitty", abs_p],
                    ["foot", abs_p],
                    ["wezterm", "start", "--", abs_p],
                    ["alacritty", "-e", abs_p],
                    ["ghostty", "-e", abs_p],
                    ["konsole", "-e", abs_p],
                    ["gnome-terminal", "--", abs_p],
                    ["xterm", "-e", abs_p],
                ]
                for t in terms:
                    if t[0] and shutil.which(t[0]):
                        subprocess.Popen(t, cwd=parent_d, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        return
            subprocess.Popen([abs_p], cwd=parent_d, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as e:
            self.toastMessage.emit(f"⚠️ Failed to run executable: {e}")

    @Slot(str, result=bool)
    def isVideoFile(self, file_path_str: str) -> bool:
        if not file_path_str:
            return False
        return Path(file_path_str).suffix.lower() in VIDEO_EXTS

    @Slot(result=str)
    def getMpvBothConfig(self) -> str:
        val = self.config_mgr.get("mpv_both_config")
        if not val:
            val = self.config_mgr.get("mpv_base_config", self.config_mgr.DEFAULT_CONFIG["mpv_both_config"])
        return val

    @Slot(result=str)
    def getMpvSdrConfig(self) -> str:
        return self.config_mgr.get("mpv_sdr_config", self.config_mgr.DEFAULT_CONFIG["mpv_sdr_config"])

    @Slot(result=str)
    def getMpvHdrConfig(self) -> str:
        return self.config_mgr.get("mpv_hdr_config", self.config_mgr.DEFAULT_CONFIG["mpv_hdr_config"])

    @Slot(str, str, str)
    def saveMpvConfigs(self, both_cfg: str, sdr_cfg: str, hdr_cfg: str):
        self.config_mgr.set("mpv_both_config", both_cfg.strip())
        self.config_mgr.set("mpv_sdr_config", sdr_cfg.strip())
        self.config_mgr.set("mpv_hdr_config", hdr_cfg.strip())
        self._write_system_mpv_conf(hdr_mode=False)

    @Slot()
    def resetMpvConfigsToDefault(self):
        self.config_mgr.set("mpv_both_config", self.config_mgr.DEFAULT_CONFIG["mpv_both_config"])
        self.config_mgr.set("mpv_sdr_config", self.config_mgr.DEFAULT_CONFIG["mpv_sdr_config"])
        self.config_mgr.set("mpv_hdr_config", self.config_mgr.DEFAULT_CONFIG["mpv_hdr_config"])
        self._write_system_mpv_conf(hdr_mode=False)

    @Slot(str, bool)
    def openInMpvCustom(self, file_path_str: str, hdr_mode: bool = False):
        if not file_path_str or not os.path.exists(file_path_str):
            return
        if shutil.which("mpv"):
            self._launch_in_mpv_with_tracking(file_path_str, hdr_mode=hdr_mode)

    # ==========================================================================
    # Syncplay Integration (Uses Stored Syncplay Config + Auto-HDR Pre-Enable)
    # ==========================================================================

    def _find_syncplay_binary(self) -> str:
        for cand in ("syncplay", "Syncplay", "Syncplay.exe"):
            found = shutil.which(cand)
            if found:
                return found
        if sys.platform.startswith("win"):
            for win_p in (
                r"C:\Program Files (x86)\Syncplay\Syncplay.exe",
                r"C:\Program Files\Syncplay\Syncplay.exe",
            ):
                if os.path.isfile(win_p):
                    return win_p
        return ""

    def _find_syncplay_config_path(self):
        candidates = []
        if sys.platform.startswith("win"):
            appdata = os.environ.get("APPDATA", "")
            if appdata:
                candidates.append(Path(appdata) / "syncplay.ini")
            candidates.append(Path.home() / ".syncplay")
        else:
            xdg_cfg = os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))
            candidates.extend([
                Path(xdg_cfg) / "syncplay.ini",
                Path.home() / ".config" / "syncplay.ini",
                Path.home() / ".syncplay",
            ])
        for c in candidates:
            if c.is_file():
                return c
        return None

    def _read_syncplay_config(self) -> dict:
        cfg_path = self._find_syncplay_config_path()
        out = {
            "config_path": str(cfg_path) if cfg_path else "",
            "host": "",
            "port": "",
            "password": "",
            "name": "",
            "room": "",
            "playerpath": "",
        }
        if not cfg_path:
            return out
        try:
            cp = configparser.ConfigParser(interpolation=None)
            cp.read(str(cfg_path), encoding="utf-8-sig")
            if cp.has_section("server_data"):
                out["host"] = cp.get("server_data", "host", fallback="").strip()
                out["port"] = cp.get("server_data", "port", fallback="").strip()
                pw = cp.get("server_data", "password", fallback="").strip()
                out["password"] = "" if pw.lower() in ("none", "") else pw
            if cp.has_section("client_settings"):
                out["name"] = cp.get("client_settings", "name", fallback="").strip()
                out["room"] = cp.get("client_settings", "room", fallback="").strip()
                out["playerpath"] = cp.get("client_settings", "playerpath", fallback="").strip()
        except Exception:
            pass
        return out

    @Slot(result=dict)
    def getSyncplayStatus(self) -> dict:
        bin_p = self._find_syncplay_binary()
        cfg = self._read_syncplay_config()
        configured = bool(cfg.get("host") and cfg.get("name") and cfg.get("room"))
        return {
            "available": bool(bin_p),
            "binary": bin_p,
            "host": cfg.get("host", ""),
            "port": cfg.get("port", ""),
            "room": cfg.get("room", ""),
            "name": cfg.get("name", ""),
            "playerpath": cfg.get("playerpath", ""),
            "configured": configured,
        }

    @Slot(str, result=list)
    def getSyncplayEpisodesForWork(self, work_path_str: str) -> list:
        if not work_path_str or not os.path.exists(work_path_str):
            return []
        abs_work = os.path.abspath(work_path_str)
        raw_files = []
        partial_suffixes = (".aria2", ".part", ".crdownload", ".tmp", ".!qb")
        if os.path.isfile(abs_work):
            if Path(abs_work).suffix.lower() in VIDEO_EXTS:
                raw_files.append(abs_work)
        elif os.path.isdir(abs_work):
            for root_d, dirs, files in os.walk(abs_work):
                dirs[:] = sorted([d for d in dirs if not d.startswith(".")])
                for fn in files:
                    if fn.startswith("."):
                        continue
                    if Path(fn).suffix.lower() not in VIDEO_EXTS:
                        continue
                    fp = os.path.abspath(os.path.join(root_d, fn))
                    if any(os.path.exists(fp + sfx) for sfx in partial_suffixes):
                        continue
                    raw_files.append(fp)

        if not raw_files:
            return []

        def _ep_sort_key(fp: str):
            c_meta = self.jf_bridge.get_cached_item(fp) or {}
            p_sn, p_ep_f, _ = self.jf_bridge.parse_season_episode(os.path.basename(fp))
            ep = c_meta.get("index_number")
            ep_val = float(ep) if ep is not None else (p_ep_f if p_ep_f is not None else float("inf"))
            sn = c_meta.get("season_number")
            sn_val = int(sn) if sn is not None else (p_sn if p_sn is not None else 1)
            nat = [int(c) if c.isdecimal() else c for c in re.split(r'(\d+)', os.path.basename(fp).lower())]
            return (0 if ep_val != float("inf") else 1, ep_val, sn_val, nat)

        raw_files.sort(key=_ep_sort_key)
        resume_ep = self._find_resume_episode_in_folder(abs_work) if os.path.isdir(abs_work) else abs_work

        out = []
        for idx, fp in enumerate(raw_files, 1):
            fn = os.path.basename(fp)
            c_meta = self.jf_bridge.get_cached_item(fp) or {}
            p_sn, p_ep_f, p_ep_s = self.jf_bridge.parse_season_episode(fn)
            jf_ep = c_meta.get("index_number")
            ep_str = str(int(jf_ep)) if jf_ep is not None else (p_ep_s or f"{idx:02d}")
            sn_val = c_meta.get("season_number") if c_meta.get("season_number") is not None else p_sn
            ep_title = str(c_meta.get("title") or "").strip()
            p_info = self.config_mgr.get_media_progress(fp)
            is_hdr = False
            try:
                c_hdr = self.config_mgr.get_cached_hdr(fp, os.path.getmtime(fp))
                if c_hdr is not None:
                    is_hdr = bool(c_hdr)
            except OSError:
                pass
            out.append({
                "path": fp,
                "name": fn,
                "ep_num": ep_str,
                "title": ep_title,
                "season_label": f"S{int(sn_val):02d}" if sn_val is not None else "",
                "is_hdr": is_hdr,
                "is_watched": bool(p_info.get("watched", False)),
                "progress": float(p_info.get("progress", 0.0) or 0.0),
                "is_resume_target": (fp == resume_ep),
            })
        return out

    @Slot(str)
    @Slot(str, int)
    def launchInSyncplay(self, file_path_str: str, hdr_override: int = -1):
        if not file_path_str or not os.path.isfile(file_path_str):
            self.toastMessage.emit("⚠️ Target video file not found for Syncplay")
            return
        syncplay_bin = self._find_syncplay_binary()
        if not syncplay_bin:
            self.toastMessage.emit("⚠️ Syncplay is not installed or not in PATH")
            return
        abs_p = os.path.abspath(file_path_str)

        def _syncplay_worker():
            try:
                self._ensure_media_daemon_running()

                # 1. Detect & pre-enable HDR if needed
                if hdr_override == 1:
                    use_hdr = True
                elif hdr_override == 0:
                    use_hdr = False
                else:
                    use_hdr = False
                    try:
                        mtime = os.path.getmtime(abs_p)
                        cached_hdr = self.config_mgr.get_cached_hdr(abs_p, mtime)
                        if cached_hdr is None:
                            cached_hdr = detect_video_hdr_sync(abs_p)
                            self.config_mgr.set_cached_hdr(abs_p, mtime, cached_hdr)
                            self.signals.hdrStatusDetected.emit(abs_p, cached_hdr)
                        use_hdr = bool(cached_hdr and self._auto_play_hdr)
                    except Exception:
                        use_hdr = False

                if use_hdr:
                    was_hdr_on = _is_hdr_currently_enabled()
                    _run_toggle_hdr_script("--on")
                    if not was_hdr_on:
                        # Give Hyprland time to complete the DP-1 10-bit HDR modeset before MPV creates its Wayland surface
                        time.sleep(1.2)

                # 2. Read stored Syncplay config & prepare auto-connect environment
                cfg = self._read_syncplay_config()
                conf_file = self._write_system_mpv_conf(hdr_mode=bool(use_hdr))
                launch_env = dict(os.environ)

                cfg_path_str = cfg.get("config_path", "")
                if (
                    not sys.platform.startswith("win")
                    and cfg_path_str
                    and os.path.isfile(cfg_path_str)
                    and cfg.get("host")
                    and cfg.get("name")
                    and cfg.get("room")
                ):
                    try:
                        rt_dir = _get_secure_runtime_dir()
                        sp_cfg_dir = rt_dir / "syncplay_cfg"
                        sp_cfg_dir.mkdir(parents=True, exist_ok=True)
                        cp = configparser.ConfigParser(interpolation=None)
                        cp.read(cfg_path_str, encoding="utf-8-sig")
                        if not cp.has_section("client_settings"):
                            cp.add_section("client_settings")
                        cp.set("client_settings", "forceguiprompt", "False")
                        if not cp.get("client_settings", "playerpath", fallback="").strip() and shutil.which("mpv"):
                            cp.set("client_settings", "playerpath", shutil.which("mpv"))
                        tmp_ini = sp_cfg_dir / "syncplay.ini"
                        with open(tmp_ini, "w", encoding="utf-8") as sf:
                            cp.write(sf)
                        launch_env["XDG_CONFIG_HOME"] = str(sp_cfg_dir)
                    except Exception:
                        pass

                # 3. Build Syncplay command using stored server/room/user config
                cmd = [syncplay_bin, "--no-store"]
                host = cfg.get("host", "")
                port = cfg.get("port", "")
                if host:
                    host_arg = f"{host}:{port}" if (port and ":" not in host) else host
                    cmd.extend(["-a", host_arg])
                if cfg.get("name"):
                    cmd.extend(["-n", cfg["name"]])
                if cfg.get("room"):
                    cmd.extend(["-r", cfg["room"]])
                if cfg.get("password"):
                    cmd.extend(["-p", cfg["password"]])

                player_path = cfg.get("playerpath", "") or (shutil.which("mpv") or "")
                if player_path:
                    cmd.extend(["--player-path", player_path])

                cmd.append(abs_p)

                is_mpv = (not player_path) or ("mpv" in os.path.basename(player_path).lower())
                if is_mpv:
                    mpv_args = []
                    # CRITICAL: Override Syncplay's default force-window=yes so MPV creates the Wayland Vulkan
                    # surface ONCE with the HDR video loaded (prevents wp_color_manager_v1: CM Surface already exists crash!)
                    mpv_args.append("--force-window=no")
                    mpv_args.append("--script-opts-append=iosd-from_find=yes")
                    # Keep user's real mpv config dir even if XDG_CONFIG_HOME points to syncplay_cfg
                    mpv_cfg_dir = str(Path.home() / ".config" / "mpv")
                    if os.path.isdir(mpv_cfg_dir):
                        mpv_args.append(f"--config-dir={mpv_cfg_dir}")
                    mpv_args.append(f"--include={conf_file}")
                    if self._mpv_auto_fullscreen:
                        mpv_args.append("--fs=yes")

                    saved = dict(self.config_mgr.get_media_progress(abs_p))
                    loaded_subs = set()
                    ext_sub = saved.get("ext_sub", "")
                    if ext_sub and os.path.exists(ext_sub):
                        mpv_args.append(f"--sub-file={ext_sub}")
                        loaded_subs.add(os.path.abspath(ext_sub))
                    for auto_sub in find_matching_external_subs_for_video(abs_p):
                        if auto_sub not in loaded_subs:
                            mpv_args.append(f"--sub-file={auto_sub}")
                            loaded_subs.add(auto_sub)

                    _, is_movie_entity = self._check_path_in_media_library(abs_p)
                    jf_cached = self.jf_bridge.get_cached_item(abs_p) or {}
                    parent_name_low = os.path.basename(os.path.dirname(abs_p)).lower()
                    is_mov = bool(
                        is_movie_entity
                        or jf_cached.get("item_type") == "Movie"
                        or any(k in parent_name_low for k in ("movie", "movies", "film", "films", "أفلام", "افلام"))
                    )
                    clean_title = self.jf_bridge.format_iosd_media_title(abs_p, is_movie=is_mov)
                    if clean_title:
                        mpv_args.append(f"--force-media-title={clean_title}")

                    cmd.append("--")
                    cmd.extend(mpv_args)

                sp_log = self.config_mgr.cache_dir / "syncplay_launch.log"
                try:
                    with open(sp_log, "a", encoding="utf-8") as lf:
                        lf.write(f"\n=== [{datetime.now().isoformat()}] LAUNCH SYNCPLAY (HDR={use_hdr}) ===\n")
                        lf.write(f"CMD: {' '.join(cmd)}\n")
                except Exception:
                    pass

                jf_session_meta = {}
                if self.jf_bridge.is_enabled and not self._anonymous_mode:
                    try:
                        jf_session_meta = self.jf_bridge.resolve_item_for_playback_sync(abs_p)
                    except Exception:
                        jf_session_meta = {}
                elif self._anonymous_mode:
                    cached_local_jf = self.jf_bridge.get_cached_item(abs_p)
                    if cached_local_jf and cached_local_jf.get("chapters"):
                        jf_session_meta = {
                            "chapters": cached_local_jf.get("chapters", []),
                            "title": cached_local_jf.get("title", ""),
                        }

                proc = subprocess.Popen(
                    cmd,
                    env=launch_env,
                    start_new_session=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE
                )

                # Write Syncplay manifest so media_daemon tracks progress read-only via Syncplay's child mpv IPC socket
                try:
                    rt_dir = _get_secure_runtime_dir()
                    sp_meta_path = rt_dir / f"find_syncplay_{int(proc.pid)}_{int(time.time() * 1000)}.json"
                    sp_meta_tmp = sp_meta_path.with_suffix(".tmp")
                    sp_meta = {
                        "is_syncplay": True,
                        "syncplay_pid": int(proc.pid),
                        "file_path": abs_p,
                        "hdr_mode": bool(use_hdr),
                        "anonymous_mode": bool(self._anonymous_mode),
                        "initial_seek_done": True,
                        "jellyfin": jf_session_meta,
                    }
                    with open(sp_meta_tmp, "w", encoding="utf-8") as smf:
                        json.dump(sp_meta, smf, indent=2)
                    os.replace(sp_meta_tmp, sp_meta_path)
                except Exception:
                    pass

                room_info = f" ({cfg['room']} @ {host})" if (host and cfg.get("room")) else ""
                hdr_info = " • HDR ON" if use_hdr else ""
                self.toastMessage.emit(f"🔄 Syncplay launched{room_info}{hdr_info}")

                def _watch_sp_early_exit(p=proc, lp=sp_log):
                    time.sleep(3.0)
                    rc = p.poll()
                    if rc is not None and rc != 0:
                        err_txt = ""
                        try:
                            raw_err = p.stderr.read() if p.stderr else b""
                            err_txt = raw_err.decode("utf-8", errors="replace").strip()
                            with open(lp, "a", encoding="utf-8") as lf:
                                lf.write(f"!!! SYNCPLAY EXITED EARLY (rc={rc}) !!!\n{err_txt}\n")
                        except Exception:
                            pass
                        self.toastMessage.emit(f"⚠️ Syncplay exited (code {rc}) — check ~/.cache/find/syncplay_launch.log")

                self._run_bg_task(_watch_sp_early_exit)

                if use_hdr:
                    self._active_hdr_pids.add(int(proc.pid))
                    def _wait_hdr_end(p=proc):
                        try:
                            p.wait()
                        except Exception:
                            pass
                        self.signals.mpvHdrSessionEnded.emit(int(p.pid))
                    self._run_bg_task(_wait_hdr_end)
            except Exception as e:
                self.toastMessage.emit(f"⚠️ Syncplay launch failed: {e}")

        QThreadPool.globalInstance().start(_syncplay_worker)

    @Slot(str, result=str)
    def getDefaultApp(self, file_path_str: str):
        try:
            res = subprocess.run(["xdg-mime", "query", "filetype", file_path_str], capture_output=True, text=True)
            if res.returncode == 0:
                mime = res.stdout.strip()
                res2 = subprocess.run(["xdg-mime", "query", "default", mime], capture_output=True, text=True)
                if res2.returncode == 0:
                    d = res2.stdout.strip().replace(".desktop", "")
                    return d.capitalize()
        except Exception:
            pass
        return "Default Application"

    def _clean_desktop_exec(self, raw_exec: str) -> str:
        cleaned = re.sub(r'@@u?|%[fFuUickdDnNickvm]', '', raw_exec).strip()
        return cleaned

    @Slot(str, str)
    def openWithApp(self, file_path_str: str, app_cmd: str):
        try:
            if not file_path_str or not app_cmd:
                return
            import shlex
            needs_term = False
            if app_cmd.startswith("TERM:"):
                needs_term = True
                app_cmd = app_cmd[5:]
            if app_cmd == "mpv" or app_cmd.endswith("/mpv"):
                if Path(file_path_str).suffix.lower() in VIDEO_EXTS:
                    self._launch_in_mpv_with_tracking(file_path_str, hdr_mode=False)
                    return
            parts = shlex.split(self._clean_desktop_exec(app_cmd))
            if not parts:
                return
            parts.append(file_path_str)
            if needs_term:
                for term_bin in ("kitty", "alacritty", "ghostty", "konsole", "xterm"):
                    if shutil.which(term_bin):
                        cmd_t = [term_bin, "-e"] + parts if term_bin != "kitty" else [term_bin] + parts
                        subprocess.Popen(cmd_t, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        return
            subprocess.Popen(parts, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as e:
            self.toastMessage.emit(f"⚠️ Failed to launch app: {e}")

    @Slot(str, result=list)
    def getAvailableApps(self, file_path_str: str):
        if not file_path_str or not os.path.exists(file_path_str):
            return []

        p = Path(file_path_str)
        is_dir = p.is_dir()
        mime_type = "inode/directory" if is_dir else ""

        if not mime_type:
            try:
                res = subprocess.run(["xdg-mime", "query", "filetype", file_path_str], capture_output=True, text=True, timeout=1.2)
                if res.returncode == 0 and res.stdout.strip():
                    mime_type = res.stdout.strip().lower()
            except Exception:
                pass
        if not mime_type:
            guessed, _ = mimetypes.guess_type(file_path_str)
            mime_type = (guessed or "application/octet-stream").lower()

        if mime_type in self._mime_apps_cache:
            return self._mime_apps_cache[mime_type]

        major_type = mime_type.split("/")[0] if "/" in mime_type else ""
        app_dirs = [
            Path.home() / ".local" / "share" / "applications",
            Path("/var/lib/flatpak/exports/share/applications"),
            Path.home() / ".local" / "share" / "flatpak" / "exports" / "share" / "applications",
            Path("/usr/local/share/applications"),
            Path("/usr/share/applications"),
        ]

        exact_matches = []
        wildcard_matches = []
        seen_names = set()

        for adir in app_dirs:
            if not adir.is_dir():
                continue
            try:
                for entry in os.scandir(str(adir)):
                    if not entry.name.endswith(".desktop"):
                        continue
                    try:
                        with open(entry.path, "r", encoding="utf-8", errors="ignore") as f:
                            content = f.read()
                        if "[Desktop Entry]" not in content:
                            continue
                        name_val = ""
                        exec_val = ""
                        mimes_val = ""
                        no_display = False
                        is_term_app = False
                        in_entry = False
                        for ln in content.splitlines():
                            s = ln.strip()
                            if s.startswith("["):
                                in_entry = (s == "[Desktop Entry]")
                                continue
                            if not in_entry or not s or s.startswith("#"):
                                continue
                            if s.startswith("NoDisplay=") and s.split("=", 1)[1].strip().lower() == "true":
                                no_display = True
                            elif s.startswith("Terminal=") and s.split("=", 1)[1].strip().lower() == "true":
                                is_term_app = True
                            elif s.startswith("Name=") and not name_val:
                                name_val = s.split("=", 1)[1].strip()
                            elif s.startswith("Exec=") and not exec_val:
                                exec_val = s.split("=", 1)[1].strip()
                            elif s.startswith("MimeType="):
                                mimes_val = s.split("=", 1)[1].strip().lower()

                        if no_display or not name_val or not exec_val or not mimes_val:
                            continue
                        if name_val.lower() in ("find",):
                            continue

                        import shlex
                        cleaned_exec = self._clean_desktop_exec(exec_val)
                        parts = shlex.split(cleaned_exec)
                        if not parts:
                            continue
                        bin_cmd = parts[0]
                        if not (os.path.isabs(bin_cmd) and os.access(bin_cmd, os.X_OK)) and not shutil.which(bin_cmd):
                            continue

                        mime_list = [m.strip() for m in mimes_val.split(";") if m.strip()]
                        is_exact = mime_type in mime_list
                        is_wild = (f"{major_type}/*" in mime_list) or (major_type == "text" and "text/plain" in mime_list)
                        if not is_exact and not is_wild:
                            continue

                        key_lower = name_val.lower()
                        if key_lower in seen_names:
                            continue
                        seen_names.add(key_lower)
                        item_obj = {"name": name_val, "cmd": ("TERM:" + cleaned_exec) if is_term_app else cleaned_exec}
                        if is_exact:
                            exact_matches.append(item_obj)
                        else:
                            wildcard_matches.append(item_obj)
                    except Exception:
                        pass
            except OSError:
                pass

        combined = exact_matches + wildcard_matches
        self._mime_apps_cache[mime_type] = combined[:20]
        return self._mime_apps_cache[mime_type]

    @Slot(str)
    def duplicateItem(self, file_path_str: str):
        targets = list(self._selected_paths) if (file_path_str in self._selected_paths and len(self._selected_paths) > 1) else [file_path_str]

        def _dup_worker():
            ok_cnt = 0
            for fp in targets:
                try:
                    p = Path(fp)
                    if not p.exists():
                        continue
                    target = self._get_unique_path(p.parent, f"{p.stem} (Copy)", p.suffix)
                    if p.is_dir():
                        shutil.copytree(p, target, symlinks=True)
                    else:
                        shutil.copy2(p, target)
                    ok_cnt += 1
                except Exception as e:
                    self.toastMessage.emit(f"⚠️ Duplicate failed: {e}")
            if ok_cnt > 0:
                self._last_reload_reason = "transfer"
                self.toastMessage.emit(f"✔ Duplicated {ok_cnt} item(s)")
                self.signals.requestRefresh.emit()

        self._run_bg_task(_dup_worker)

    @Slot(str, str)
    def renameItem(self, file_path_str: str, new_name: str):
        try:
            p = Path(file_path_str)
            clean_new = new_name.strip()
            if not p.exists() or not clean_new:
                return
            if "/" in clean_new or "\\" in clean_new or clean_new in (".", "..") or "\0" in clean_new:
                self.toastMessage.emit("⚠️ Invalid file name: slashes and relative '..' paths are not allowed")
                return
            target = p.parent / clean_new
            if os.path.abspath(str(p)) == os.path.abspath(str(target)):
                return
            if target.exists():
                self.renameConflictDetected.emit(str(p), clean_new, str(target))
                return
            old_abs = str(p)
            new_abs = str(target)
            p.rename(target)
            self._undo_stack.append({"type": "rename", "old_path": old_abs, "new_path": new_abs})
            self._prune_or_update_search_results(renamed_pair=(old_abs, new_abs))
            self.toastMessage.emit(f"✔ Renamed to '{clean_new}' (Ctrl+Z to Undo)")
            self.selectMultiplePaths([new_abs])
            self.refresh()
        except Exception as e:
            self.toastMessage.emit(f"⚠️ Rename failed: {e}")

    @Slot(str, result=bool)
    def isItemPinned(self, file_path_str: str) -> bool:
        if not file_path_str:
            return False
        return self.config_mgr.is_item_pinned(file_path_str)

    @Slot(str)
    def togglePinItem(self, file_path_str: str):
        if not file_path_str:
            return
        targets = (
            list(self._selected_paths)
            if (file_path_str in self._selected_paths and len(self._selected_paths) > 1)
            else [file_path_str]
        )
        pinned_cnt = 0
        unpinned_cnt = 0
        for tp in targets:
            if not tp or not os.path.exists(tp):
                continue
            if self.config_mgr.toggle_pin_item(tp):
                pinned_cnt += 1
            else:
                unpinned_cnt += 1
        if pinned_cnt and not unpinned_cnt:
            self.toastMessage.emit(f"📌 Pinned {pinned_cnt} item(s) to top")
        elif unpinned_cnt and not pinned_cnt:
            self.toastMessage.emit(f"📌 Unpinned {unpinned_cnt} item(s)")
        else:
            self.toastMessage.emit("📌 Updated pinned items")
        self.refresh()

    @Slot()
    def dismissProgressCard(self):
        self._is_compressing = False
        self._compression_progress = 0.0
        self._compression_status = ""
        self.compressionProgressChanged.emit()

    @Slot()
    def undoLastAction(self):
        if not self._undo_stack:
            self.toastMessage.emit("ℹ️ Nothing to undo")
            return
        act = self._undo_stack.pop()
        kind = act.get("type")
        try:
            if kind == "rename":
                np = Path(act["new_path"])
                op = Path(act["old_path"])
                if np.exists() and not op.exists():
                    np.rename(op)
                    self.toastMessage.emit(f"↩ Undid rename: restored '{op.name}'")
                    self.refresh()
            elif kind == "move":
                src = Path(act["src"])
                dst = Path(act["dst"])
                if dst.exists() and not src.exists():
                    shutil.move(str(dst), str(src))
                    self.toastMessage.emit(f"↩ Undid move: restored '{src.name}'")
                    self.refresh()
            elif kind == "trash":
                trashed_items = act.get("items") or []
                orig_paths = act.get("orig_paths") or []
                resolved_trash = [p for p in trashed_items if p and os.path.exists(p)]
                if not resolved_trash and orig_paths:
                    orig_set = {os.path.abspath(op) for op in orig_paths}
                    for t_dir in self._get_all_trash_dirs():
                        try:
                            with os.scandir(t_dir) as it:
                                for entry in it:
                                    op_found, _ = self._resolve_trashinfo_for_file(entry.path)
                                    if op_found and os.path.abspath(op_found) in orig_set:
                                        resolved_trash.append(entry.path)
                        except OSError:
                            pass
                if resolved_trash:
                    for t_path in resolved_trash:
                        if os.path.exists(t_path):
                            self.restoreFromTrash(t_path)
                else:
                    self.toastMessage.emit("⚠️ Trashed item(s) no longer found in Trash")
        except Exception as e:
            self.toastMessage.emit(f"⚠️ Undo failed: {e}")

    @Slot(str, str, str)
    def resolveRenameByRenamingConflict(self, original_path_str: str, desired_name: str, new_name_for_conflicting: str):
        try:
            src_p = Path(original_path_str)
            clean_desired = desired_name.strip()
            clean_conflict_new = new_name_for_conflicting.strip()
            if not src_p.exists() or not clean_desired or not clean_conflict_new:
                return
            conflict_p = src_p.parent / clean_desired
            conflict_dest = src_p.parent / clean_conflict_new
            if conflict_dest.exists():
                self.toastMessage.emit(f"⚠️ '{clean_conflict_new}' also already exists!")
                return
            if conflict_p.exists():
                conflict_p.rename(conflict_dest)
            src_p.rename(conflict_p)
            self.toastMessage.emit(f"✔ Renamed conflicting item to '{clean_conflict_new}' and applied '{clean_desired}'")
            self.refresh()
        except Exception as e:
            self.toastMessage.emit(f"⚠️ Rename failed: {e}")

    @Property(bool, notify=clipboardChanged)
    def hasClipboardItems(self) -> bool:
        return len(self.getClipboardPaths()) > 0

    @Slot(str, bool)
    def stageClipboard(self, file_path_str: str = "", is_cut: bool = False):
        raw_targets = []
        if file_path_str and file_path_str in self._selected_paths and len(self._selected_paths) > 1:
            raw_targets = list(self._selected_paths)
        elif file_path_str:
            raw_targets = [file_path_str]
        elif self._selected_paths:
            raw_targets = list(self._selected_paths)
        elif self._selected_item and self._selected_item.get("path"):
            raw_targets = [self._selected_item["path"]]

        valid_paths = [os.path.abspath(fp) for fp in raw_targets if fp and os.path.exists(fp)]
        if not valid_paths:
            return
        self._clipboard_path = valid_paths[0]
        self._clipboard_paths = valid_paths
        self._clipboard_cut = bool(is_cut)
        try:
            clipboard = QGuiApplication.clipboard()
            mime = QMimeData()
            urls = [QUrl.fromLocalFile(vp) for vp in valid_paths]
            mime.setUrls(urls)
            mime.setText("\n".join(valid_paths))
            op_word = "cut" if is_cut else "copy"
            gnome_payload = op_word + "\n" + "\n".join(u.toString() for u in urls)
            mime.setData("x-special/gnome-copied-files", gnome_payload.encode("utf-8"))
            clipboard.setMimeData(mime)
        except Exception:
            pass
        self.clipboardChanged.emit()
        action_str = "✂️ Cut" if is_cut else "📋 Copied"
        self.toastMessage.emit(f"{action_str} {len(valid_paths)} item{'s' if len(valid_paths) > 1 else ''}")

    @Slot(result=list)
    def getClipboardPaths(self) -> list:
        out = []
        try:
            clipboard = QGuiApplication.clipboard()
            mime = clipboard.mimeData()
            if mime is not None:
                if mime.hasFormat("x-special/gnome-copied-files"):
                    raw_gnome = bytes(mime.data("x-special/gnome-copied-files")).decode("utf-8", errors="ignore").splitlines()
                    if raw_gnome:
                        self._clipboard_cut = (raw_gnome[0].strip().lower() == "cut")
                        for ln in raw_gnome[1:]:
                            local = QUrl(ln.strip()).toLocalFile() or ln.strip()
                            if local and os.path.exists(local) and local not in out:
                                out.append(os.path.abspath(local))
                if not out and mime.hasUrls():
                    for u in mime.urls():
                        local = u.toLocalFile()
                        if local and os.path.exists(local) and local not in out:
                            out.append(os.path.abspath(local))
                if not out and mime.hasText():
                    for ln in mime.text().strip().splitlines():
                        s = ln.strip()
                        if s.startswith("file://"):
                            s = QUrl(s).toLocalFile() or s[7:]
                        if s and os.path.exists(s) and s not in out:
                            out.append(os.path.abspath(s))
        except Exception:
            pass
        if out:
            return out
        if self._clipboard_paths:
            return [p for p in self._clipboard_paths if os.path.exists(p)]
        return []

    @Slot(result=str)
    def getClipboardPath(self):
        paths = self.getClipboardPaths()
        return paths[0] if paths else ""

    @Slot(result=bool)
    def isClipboardCut(self):
        self.getClipboardPaths()
        return self._clipboard_cut

    @Slot()
    def clearClipboardStage(self):
        self._clipboard_path = ""
        self._clipboard_paths = []
        self._clipboard_cut = False
        self.clipboardChanged.emit()

    @Slot(str)
    def pasteToFolder(self, dest_folder_str: str):
        try:
            if not dest_folder_str or dest_folder_str in ("recent://", "trash://", "favorites://", "mediahub://"):
                return
            clip_paths = self.getClipboardPaths()
            if not clip_paths:
                self.toastMessage.emit("⚠️ Clipboard is empty")
                return
            op = "move" if self._clipboard_cut else "copy"
            count_ok = 0
            for cp in clip_paths:
                if os.path.exists(cp):
                    if self.executeDropTransfer(cp, dest_folder_str, op, "keep_both"):
                        count_ok += 1
            if count_ok > 0:
                if self._clipboard_cut:
                    self.clearClipboardStage()
                self.toastMessage.emit(f"✔ Pasted {count_ok} item{'s' if count_ok > 1 else ''}")
                self.refresh()
        except Exception as e:
            self.toastMessage.emit(f"⚠️ Paste failed: {e}")

    @Slot(str, str, result=bool)
    def checkTransferConflict(self, src_path_str: str, dest_dir_str: str) -> bool:
        try:
            if dest_dir_str == "recent://":
                return False
            src = Path(src_path_str)
            dest_dir = Path(dest_dir_str)
            target = dest_dir / src.name
            if target.exists() and os.path.abspath(str(src)) != os.path.abspath(str(target)):
                return True
        except Exception:
            pass
        return False

    @Slot(str, str, str, str, result=bool)
    def executeDropTransfer(self, src_path_str: str, dest_dir_str: str, operation: str, conflict_resolution: str) -> bool:
        try:
            if not dest_dir_str or dest_dir_str in ("recent://", "trash://", "favorites://", "mediahub://") or dest_dir_str.startswith("analyzer://"):
                return False
            src = Path(src_path_str)
            dest_dir = Path(dest_dir_str)
            if not src.exists() or not dest_dir.exists() or not dest_dir.is_dir():
                return False
            if operation == "move" and os.path.abspath(str(src)) in PROTECTED_SYSTEM_PATHS:
                self.toastMessage.emit(f"🛡️ Protected system folder cannot be moved: {src}")
                return False

            target = dest_dir / src.name
            same_file = os.path.abspath(str(src)) == os.path.abspath(str(target))

            if same_file:
                if operation == "move":
                    return True
                elif operation == "copy":
                    target = self._get_unique_path(dest_dir, f"{src.stem} (Copy)", src.suffix)
            elif target.exists():
                if conflict_resolution == "skip":
                    return False
                elif conflict_resolution == "keep_both":
                    target = self._get_unique_path(dest_dir, src.stem, src.suffix)

            def _transfer_worker():
                action_verb = "Moving" if operation == "move" else "Copying"
                start_ts = time.time()
                last_emit_ts = 0.0

                def _emit_prog(copied_b: int, total_b: int, cur_name: str):
                    nonlocal last_emit_ts
                    now_t = time.time()
                    if (now_t - last_emit_ts) < 0.08 and copied_b < total_b:
                        return
                    last_emit_ts = now_t
                    elapsed = max(0.05, now_t - start_ts)
                    speed_bps = copied_b / elapsed
                    ratio = min(0.99, max(0.01, copied_b / max(1, total_b)))
                    status_msg = (
                        f"{action_verb} {cur_name} • "
                        f"{self._format_size(copied_b)} / {self._format_size(total_b)} "
                        f"({self._format_size(speed_bps)}/s)"
                    )
                    self.signals.archiveProgress.emit(ratio, status_msg)

                def _calc_total_bytes(p_item: Path) -> int:
                    if p_item.is_symlink() or p_item.is_file():
                        try:
                            return max(0, int(p_item.stat().st_size))
                        except OSError:
                            return 0
                    tot = 0
                    for r_dir, _, f_names in os.walk(str(p_item), followlinks=False):
                        for fn in f_names:
                            fp = os.path.join(r_dir, fn)
                            if not os.path.islink(fp):
                                try:
                                    tot += max(0, int(os.path.getsize(fp)))
                                except OSError:
                                    pass
                    return tot

                def _copy_file_chunked(src_f: Path, dst_f: Path, copied_ref: list, total_b: int):
                    if src_f.is_symlink():
                        os.symlink(os.readlink(str(src_f)), str(dst_f))
                        return
                    buf_size = 1024 * 1024
                    with open(str(src_f), "rb") as rf, open(str(dst_f), "wb") as wf:
                        while True:
                            chunk = rf.read(buf_size)
                            if not chunk:
                                break
                            wf.write(chunk)
                            copied_ref[0] += len(chunk)
                            _emit_prog(copied_ref[0], total_b, src_f.name)
                    try:
                        shutil.copystat(str(src_f), str(dst_f))
                    except OSError:
                        pass

                def _copy_path_with_progress(src_p: Path, dst_p: Path):
                    if rust_bridge.HAS_RUST_CORE:
                        def _rust_cb(c_b, t_b, c_nm):
                            _emit_prog(int(c_b), int(t_b), str(c_nm))
                        rust_bridge.copy_path_with_progress(str(src_p), str(dst_p), _rust_cb)
                        return
                    total_b = _calc_total_bytes(src_p)
                    copied_ref = [0]
                    _emit_prog(0, total_b, src_p.name)
                    if src_p.is_symlink() or src_p.is_file():
                        _copy_file_chunked(src_p, dst_p, copied_ref, total_b)
                    elif src_p.is_dir():
                        dst_p.mkdir(parents=True, exist_ok=True)
                        for r_dir, d_names, f_names in os.walk(str(src_p), followlinks=False):
                            rel = os.path.relpath(r_dir, str(src_p))
                            cur_dst_dir = dst_p if rel == "." else (dst_p / rel)
                            cur_dst_dir.mkdir(parents=True, exist_ok=True)
                            for dn in d_names:
                                src_sub = Path(r_dir) / dn
                                dst_sub = cur_dst_dir / dn
                                if src_sub.is_symlink():
                                    os.symlink(os.readlink(str(src_sub)), str(dst_sub))
                                else:
                                    dst_sub.mkdir(parents=True, exist_ok=True)
                            for fn in f_names:
                                _copy_file_chunked(Path(r_dir) / fn, cur_dst_dir / fn, copied_ref, total_b)
                        try:
                            shutil.copystat(str(src_p), str(dst_p))
                        except OSError:
                            pass

                try:
                    same_dev = self.isSameFilesystem(str(src), str(dest_dir))
                    if target.exists() and conflict_resolution == "replace" and not same_file:
                        staging = self._get_unique_path(dest_dir, f".find_tmp_{src.stem}", src.suffix)
                        if operation == "move" and same_dev:
                            os.rename(str(src), str(staging))
                        else:
                            _copy_path_with_progress(src, staging)
                            if operation == "move":
                                if src.is_dir() and not src.is_symlink():
                                    shutil.rmtree(str(src))
                                else:
                                    src.unlink()
                        if target.is_dir() and not target.is_symlink():
                            shutil.rmtree(str(target))
                        else:
                            target.unlink()
                        os.replace(str(staging), str(target))
                    else:
                        if operation == "move":
                            if same_dev:
                                os.rename(str(src), str(target))
                            else:
                                _copy_path_with_progress(src, target)
                                if src.is_dir() and not src.is_symlink():
                                    shutil.rmtree(str(src))
                                else:
                                    src.unlink()
                            self._undo_stack.append({"type": "move", "src": str(src), "dst": str(target)})
                        elif operation == "copy":
                            _copy_path_with_progress(src, target)
                    self.signals.archiveFinished.emit(True, f"✔ {'Moved' if operation == 'move' else 'Copied'} {src.name}", [str(target)])
                    self._last_reload_reason = "transfer"
                    self.signals.requestRefresh.emit()
                except Exception as e:
                    self.signals.archiveFinished.emit(False, f"⚠️ Transfer failed ({src.name}): {e}", [])

            if operation == "move":
                self.file_model.remove_paths_in_place([str(src)])
            self._run_bg_task(_transfer_worker)
            return True
        except Exception as e:
            self.toastMessage.emit(f"⚠️ Transfer error: {e}")
            return False

    @Property(bool, notify=compressionProgressChanged)
    def isCompressing(self) -> bool:
        return self._is_compressing

    @Property(float, notify=compressionProgressChanged)
    def compressionProgress(self) -> float:
        return self._compression_progress

    @Property(str, notify=compressionProgressChanged)
    def compressionStatus(self) -> str:
        return self._compression_status

    def _on_archive_progress(self, progress: float, status_text: str):
        self._is_compressing = True
        self._compression_progress = round(min(1.0, max(0.0, float(progress))), 3)
        self._compression_status = status_text
        self.compressionProgressChanged.emit()

    def _on_archive_finished(self, success: bool, message: str, created_paths: list = None):
        self._is_compressing = False
        self._compression_progress = 0.0
        self._compression_status = ""
        self.compressionProgressChanged.emit()
        if message:
            self.toastMessage.emit(message)
        if success:
            if created_paths:
                norm_created = [os.path.abspath(p) for p in created_paths if p and os.path.exists(p)]
                if norm_created:
                    parent_d = os.path.dirname(norm_created[0])
                    if parent_d == os.path.abspath(str(self._current_path)):
                        self._recent_extracted_dir = parent_d
                        self._recent_extracted_paths = norm_created
                        self._pending_highlight_paths = norm_created
                        self._last_reload_reason = "transfer"
            self.refresh()

    @Slot(str, result=bool)
    def isArchiveFile(self, file_path_str: str) -> bool:
        if not file_path_str or os.path.isdir(file_path_str):
            return False
        nl = file_path_str.lower()
        return any(nl.endswith(ext) for ext in ARCHIVE_EXTS)

    @Slot(str, result=str)
    def getArchiveBaseName(self, file_path_str: str) -> str:
        if not file_path_str:
            return "Archive"
        name = Path(file_path_str).name
        for compound in (".tar.gz", ".tar.bz2", ".tar.xz", ".tgz", ".tbz2", ".txz"):
            if name.lower().endswith(compound):
                return name[:-len(compound)] or "Archive"
        return Path(file_path_str).stem or "Archive"

    @Slot(result=dict)
    def getArchiveCapabilities(self) -> dict:
        return {
            "has_7z": bool(shutil.which("7z")),
            "has_zip": bool(shutil.which("zip")),
            "has_unrar": bool(shutil.which("unrar"))
        }

    @Slot(str, str)
    @Slot(str, str, str)
    def compressItem(self, file_path_str: str, archive_format: str, custom_archive_name: str = ""):
        self.compressItemAdvanced(file_path_str, archive_format, custom_archive_name, 5, "", False)

    @Slot(str, str, str, int, str, bool)
    def compressItemAdvanced(
        self,
        file_path_str: str,
        archive_format: str,
        custom_archive_name: str = "",
        compression_level: int = 5,
        password: str = "",
        encrypt_names: bool = False
    ):
        if self._is_compressing:
            self.toastMessage.emit("⏳ Another archive task is already running...")
            return

        targets = (
            list(self._selected_paths)
            if (file_path_str in self._selected_paths and len(self._selected_paths) > 1)
            else ([file_path_str] if file_path_str else list(self._selected_paths))
        )
        valid_targets = [p for p in targets if p and os.path.exists(p)]
        if not valid_targets:
            return

        first_p = Path(valid_targets[0])
        parent_dir = first_p.parent
        fmt_map = {
            "zip": ".zip",
            "tar.gz": ".tar.gz",
            "tar.xz": ".tar.xz",
            "7z": ".7z"
        }
        ext = fmt_map.get(archive_format, ".zip")

        if custom_archive_name.strip():
            base_name = custom_archive_name.strip()
            for known_ext in (".zip", ".tar.gz", ".tar.xz", ".7z"):
                if base_name.lower().endswith(known_ext):
                    base_name = base_name[:-len(known_ext)]
                    break
        elif len(valid_targets) == 1:
            base_name = first_p.stem if first_p.is_file() else first_p.name
        else:
            base_name = parent_dir.name if parent_dir.name else "Archive"

        dest_archive = self._get_unique_path(parent_dir, base_name, ext)

        self._is_compressing = True
        self._compression_progress = 0.01
        self._compression_status = f"Preparing {len(valid_targets)} item(s)..."
        self.compressionProgressChanged.emit()

        task = ArchiveTask(
            valid_targets, dest_archive, archive_format, self.signals,
            compression_level=compression_level,
            password=password,
            encrypt_names=encrypt_names
        )
        QThreadPool.globalInstance().start(task)

    @Slot(str, str)
    @Slot(str, str, str)
    def extractArchive(self, archive_path_str: str, mode: str = "here", custom_dest_dir: str = ""):
        self.extractArchiveWithPassword(archive_path_str, mode, custom_dest_dir, "")

    @Slot(str, str, str, str)
    def extractArchiveWithPassword(self, archive_path_str: str, mode: str = "here", custom_dest_dir: str = "", password: str = ""):
        if self._is_compressing:
            self.toastMessage.emit("⏳ Another archive task is already running...")
            return
        if not archive_path_str or not os.path.isfile(archive_path_str):
            return

        if mode == "choose" and not custom_dest_dir:
            self._pending_extract_archive = os.path.abspath(archive_path_str)
            self.openInternalPicker("folder", "", f"Extract '{Path(archive_path_str).name}' To Folder")
            return

        arc_p = Path(os.path.abspath(archive_path_str))
        if custom_dest_dir:
            dest_dir = Path(os.path.abspath(custom_dest_dir))
        elif mode == "subfolder":
            sub_name = self.getArchiveBaseName(str(arc_p))
            dest_dir = self._get_unique_path(arc_p.parent, sub_name, "")
        else:
            dest_dir = arc_p.parent

        self._is_compressing = True
        self._compression_progress = 0.02
        self._compression_status = f"Extracting {arc_p.name}..."
        self.compressionProgressChanged.emit()

        task = ExtractTask(arc_p, dest_dir, self.signals, mode=mode, password=password)
        QThreadPool.globalInstance().start(task)

    @Slot(str)
    @Slot(str, str)
    def inspectArchiveContents(self, archive_path_str: str, password: str = ""):
        if not archive_path_str or not os.path.isfile(archive_path_str):
            return
        abs_arc = os.path.abspath(archive_path_str)

        def _peek_worker():
            import zipfile
            import tarfile
            entries = []
            total_uncompressed = 0
            total_compressed = 0
            is_encrypted = False
            needs_password = False
            err_msg = ""
            name_low = abs_arc.lower()

            try:
                if rust_bridge.HAS_RUST_CORE and (
                    name_low.endswith(".zip")
                    or any(name_low.endswith(x) for x in (".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz"))
                ):
                    r_info = rust_bridge.inspect_archive(abs_arc)
                    is_encrypted = bool(r_info.get("is_encrypted", False))
                    total_uncompressed = int(r_info.get("total_uncompressed", 0))
                    total_compressed = int(r_info.get("total_compressed", 0))
                    for re_ent in r_info.get("entries", []):
                        is_d = bool(re_ent["is_dir"])
                        sz = int(re_ent["raw_size"])
                        csz = int(re_ent["compressed_size"])
                        entries.append({
                            "name": re_ent["name"],
                            "rel_path": re_ent["rel_path"],
                            "is_dir": is_d,
                            "size": "Folder" if is_d else self._format_size(sz),
                            "compressed_size": "-" if (is_d or csz == 0) else self._format_size(csz),
                            "raw_size": sz,
                            "encrypted": bool(re_ent["encrypted"]),
                        })
                elif zipfile.is_zipfile(abs_arc):
                    try:
                        zf_ctx = zipfile.ZipFile(abs_arc, "r", metadata_encoding="cp1256")
                    except TypeError:
                        zf_ctx = zipfile.ZipFile(abs_arc, "r")
                    with zf_ctx as zf:
                        for m in zf.infolist():
                            is_d = m.is_dir() or m.filename.endswith("/")
                            enc = bool(m.flag_bits & 0x1)
                            if enc:
                                is_encrypted = True
                            sz = max(0, int(m.file_size))
                            csz = max(0, int(m.compress_size))
                            total_uncompressed += sz
                            total_compressed += csz
                            clean_n = m.filename.rstrip("/")
                            if not clean_n:
                                continue
                            entries.append({
                                "name": os.path.basename(clean_n),
                                "rel_path": clean_n,
                                "is_dir": is_d,
                                "size": "Folder" if is_d else self._format_size(sz),
                                "compressed_size": "-" if is_d else self._format_size(csz),
                                "raw_size": sz,
                                "encrypted": enc
                            })
                elif tarfile.is_tarfile(abs_arc) or any(name_low.endswith(x) for x in (".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz")):
                    with tarfile.open(abs_arc, "r:*") as tf:
                        for m in tf.getmembers():
                            is_d = m.isdir()
                            sz = max(0, int(m.size))
                            total_uncompressed += sz
                            clean_n = m.name.rstrip("/")
                            if not clean_n:
                                continue
                            entries.append({
                                "name": os.path.basename(clean_n),
                                "rel_path": clean_n,
                                "is_dir": is_d,
                                "size": "Folder" if is_d else self._format_size(sz),
                                "compressed_size": "-",
                                "raw_size": sz,
                                "encrypted": False
                            })
                elif shutil.which("7z"):
                    cmd = ["7z", "l", "-slt", f"-p{password}", abs_arc]
                    res = subprocess.run(cmd, capture_output=True, text=True, timeout=12)
                    combined_out = (res.stdout or "") + "\n" + (res.stderr or "")
                    if res.returncode != 0 and any(k in combined_out.lower() for k in ("wrong password", "encrypted", "enter password")):
                        needs_password = True
                        is_encrypted = True
                    elif res.returncode != 0:
                        err_msg = res.stderr.strip() or "Failed to read archive"
                    else:
                        blocks = (res.stdout or "").split("\n\n")
                        for blk in blocks:
                            kv = {}
                            for ln in blk.splitlines():
                                if " = " in ln:
                                    k, v = ln.split(" = ", 1)
                                    kv[k.strip()] = v.strip()
                            rel_p = kv.get("Path", "")
                            if not rel_p or os.path.abspath(rel_p) == abs_arc or "Size" not in kv:
                                continue
                            attrs = kv.get("Attributes", "")
                            folder_flag = kv.get("Folder", "")
                            is_d = (folder_flag == "+") or ("D" in attrs)
                            enc = (kv.get("Encrypted", "") == "+")
                            if enc:
                                is_encrypted = True
                            sz = int(kv.get("Size", "0") or 0) if kv.get("Size", "").isdigit() else 0
                            csz = int(kv.get("Packed Size", "0") or 0) if kv.get("Packed Size", "").isdigit() else 0
                            total_uncompressed += sz
                            total_compressed += csz
                            clean_n = rel_p.rstrip("/")
                            entries.append({
                                "name": os.path.basename(clean_n),
                                "rel_path": clean_n,
                                "is_dir": is_d,
                                "size": "Folder" if is_d else self._format_size(sz),
                                "compressed_size": "-" if is_d else self._format_size(csz),
                                "raw_size": sz,
                                "encrypted": enc
                            })
                else:
                    err_msg = "Install '7zip' (7z) to inspect .7z and .rar archives."
            except Exception as e:
                err_msg = str(e)

            entries.sort(key=lambda x: (0 if x["is_dir"] else 1, x["rel_path"].lower()))
            self.signals.archiveContentsReady.emit(abs_arc, {
                "archive_path": abs_arc,
                "archive_name": os.path.basename(abs_arc),
                "entries": entries,
                "item_count": len(entries),
                "total_size": self._format_size(total_uncompressed),
                "packed_size": self._format_size(total_compressed) if total_compressed > 0 else "-",
                "is_encrypted": is_encrypted,
                "needs_password": needs_password,
                "error": err_msg
            })

        self._run_bg_task(_peek_worker)

    @Slot(str)
    def moveToNewFolder(self, file_path_str: str):
        try:
            p = Path(file_path_str)
            if not p.exists():
                return
            new_dir = self._get_unique_path(p.parent, "New Folder")
            new_dir.mkdir(parents=True, exist_ok=True)
            shutil.move(str(p), str(new_dir / p.name))
            self.refresh()
        except Exception:
            pass

    @Slot(str)
    def shareItem(self, file_path_str: str):
        try:
            if shutil.which("kdeconnect-cli"):
                subprocess.Popen(["kdeconnect-handler", file_path_str])
            else:
                self.copyToClipboard(file_path_str)
        except Exception:
            pass

    @Slot(str)
    def openInFindInstance(self, target_path_str: str):
        """Spawns or sends the target directory to a standard Find window instance."""
        target = str(target_path_str or "").strip()
        if not target or target.startswith("airing://"):
            target = str(Path.home())
        elif target == "mediahub://":
            target = "mediahub://"
        elif not os.path.exists(target):
            target = str(Path.home())
        else:
            target = os.path.abspath(target)
            if os.path.isfile(target):
                parent_d = os.path.dirname(target)
                target = parent_d

        main_script = Path(__file__).resolve().parent.parent / "main.py"
        cmd_open = [sys.executable, target] if getattr(sys, "frozen", False) else [sys.executable, str(main_script), target]
        try:
            subprocess.Popen(
                cmd_open,
                start_new_session=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            self.toastMessage.emit(f"📂 Opened in Find: {Path(target).name or target}")
        except Exception as e:
            self.toastMessage.emit(f"⚠️ Failed to open in Find: {e}")

    @Slot(str)
    def goToParentFolder(self, file_path_str: str):
        p = Path(file_path_str)
        parent = p.parent
        if parent.exists() and parent.is_dir():
            if self._search_visible:
                self.hideSearchOverlay()
            self._pending_highlight_paths = [os.path.abspath(str(p))]
            self.navigateTo(str(parent))
            self.selectMultiplePaths([str(p)])

    @Slot()
    def goUp(self):
        if str(self._current_path).startswith("analyzer://"):
            real_cur = str(self._current_path)[11:] or "/"
            parent = Path(real_cur).parent
            if str(parent) != real_cur:
                self.navigateTo(f"analyzer://{str(parent)}")
            return
        if str(self._current_path) in ("recent://", "trash://", "favorites://", "mediahub://"):
            self.openEntry(str(Path.home()))
            return
        parent = Path(self._current_path).parent
        if parent != Path(self._current_path):
            self.openEntry(str(parent))

    @Slot()
    def goBack(self):
        if self._search_visible:
            self.hideSearchOverlay()
        if self._history_idx > 0:
            self._history_idx -= 1
            self.load_directory(self._history[self._history_idx])
            self._update_history_state()
            self._sync_current_tab_state()

    @Slot()
    def goForward(self):
        if self._search_visible:
            self.hideSearchOverlay()
        if self._history_idx < len(self._history) - 1:
            self._history_idx += 1
            self.load_directory(self._history[self._history_idx])
            self._update_history_state()
            self._sync_current_tab_state()

    @Slot()
    def refresh(self):
        self.load_directory(str(self._current_path))

    @Slot(str)
    def navigateTo(self, path_str: str):
        if not path_str:
            return
        if path_str.startswith("unmounted://"):
            self.mountDrive(path_str, True)
            return
        if self._search_visible:
            self.hideSearchOverlay()
        if path_str in ("recent://", "trash://", "favorites://", "mediahub://"):
            target = path_str
        elif path_str.startswith("trash:///") or path_str.startswith("trash:/"):
            target = "trash://"
        elif path_str.startswith("analyzer://"):
            real_sub = os.path.abspath(os.path.expanduser(path_str[11:].strip() or "/"))
            if not os.path.exists(real_sub):
                return
            target = f"analyzer://{real_sub}"
        elif "://" in path_str and not path_str.startswith("file://"):
            self.toastMessage.emit(f"🌐 Opening network/virtual URI via system handler: {path_str}")
            subprocess.Popen(["xdg-open", path_str], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        else:
            target = os.path.expanduser(os.path.expandvars(path_str))
            if target.startswith("file://"):
                target = QUrl(path_str).toLocalFile() or target[7:]
            target = os.path.abspath(target)
            if not os.path.exists(target):
                self.toastMessage.emit(f"⚠️ Path does not exist: {target}")
                return

        if target != self._recent_extracted_dir:
            self._recent_extracted_paths = []
            self._recent_extracted_dir = ""

        if self._history and self._history[self._history_idx] == target:
            self.load_directory(target)
            return

        if self._history_idx < len(self._history) - 1:
            self._history = self._history[:self._history_idx + 1]
        self._history.append(target)
        self._history_idx += 1
        self.load_directory(target)
        self._update_history_state()
        self._sync_current_tab_state()
        if self.picker_ctx.isActive and self.picker_ctx.mode == "folder" and target not in ("recent://", "trash://", "favorites://"):
            self.picker_ctx.setSelectedPath(target)

    @Slot(str)
    def setViewMode(self, mode: str):
        self.viewMode = mode

    @Slot(int)
    def setGridColumns(self, cols: int):
        self.gridColumns = cols

    @Slot(str)
    def setGridStyle(self, style: str):
        self.gridStyle = style

    @Slot(str)
    def setSidebarMode(self, mode: str):
        self.sidebarMode = mode

    @Slot(str)
    def setSort(self, sort_key: str):
        self._recent_extracted_paths = []
        if self._sort_by == sort_key:
            self._sort_ascending = not self._sort_ascending
        else:
            self._sort_by = sort_key
            self._sort_ascending = False if sort_key in ("modified", "created", "size") else True

        self.config_mgr.set_folder_view(str(self._current_path), self._view_mode, self._sort_by, self._sort_ascending)
        self.sortByChanged.emit()
        self.sortOrderChanged.emit()

        # Sort in-memory immediately without re-scanning the disk!
        if self.file_model._entries and str(self._current_path) not in ("mediahub://", "favorites://"):
            entries_copy = [dict(e) for e in self.file_model._entries]
            in_lib, is_movie = self._check_path_in_media_library(str(self._current_path))
            is_ep_folder = (in_lib and not is_movie and self._is_predominantly_video_folder(entries_copy))
            if is_ep_folder:
                for e in entries_copy:
                    if not e["is_dir"] and Path(e["name"]).suffix.lower() in VIDEO_EXTS:
                        _, ep_s = self._parse_episode_info(e["name"])
                        e["_ep_sort"] = ep_s
            self._sort_entries(entries_copy, is_series_lib=is_ep_folder)
            for e in entries_copy:
                e.pop("_ep_sort", None)
            self.file_model.set_entries(entries_copy, context_key=str(self._current_path), force_reset=True)
        else:
            self.refresh()

    @Slot()
    def applyCurrentLayoutToSubfolders(self):
        if str(self._current_path) != "recent://":
            self.config_mgr.apply_view_to_subfolders(str(self._current_path), self._view_mode, self._sort_by, self._sort_ascending)

    @Slot(str, str, bool, str, str, str)
    @Slot(str, str, bool, str, str, str, int)
    def selectItem(self, path: str, name: str, is_dir: bool, size: str, modified: str, file_type: str, modifiers: int = 0):
        row_idx = self.file_model.get_row_for_path(path)
        ctrl_pressed = bool(modifiers & Qt.KeyboardModifier.ControlModifier.value)
        shift_pressed = bool(modifiers & Qt.KeyboardModifier.ShiftModifier.value)

        if shift_pressed and self._last_selected_row >= 0 and row_idx >= 0:
            start_r = min(self._last_selected_row, row_idx)
            end_r = max(self._last_selected_row, row_idx)
            range_paths = []
            for r in range(start_r, end_r + 1):
                ent = self.file_model.get_entry_at(r)
                if ent:
                    range_paths.append(ent["path"])
            if ctrl_pressed:
                merged = list(self._selected_paths)
                for rp in range_paths:
                    if rp not in merged:
                        merged.append(rp)
                self._selected_paths = merged
            else:
                self._selected_paths = range_paths
            self.file_model.sync_selection_paths(self._selected_paths)
            self.selectedPathsChanged.emit()
        elif ctrl_pressed:
            updated_list = list(self._selected_paths)
            if path in updated_list:
                updated_list.remove(path)
            else:
                updated_list.append(path)
            self._selected_paths = updated_list
            if row_idx >= 0:
                self._last_selected_row = row_idx
            self.file_model.sync_selection_paths(self._selected_paths)
            self.selectedPathsChanged.emit()
            if not self._selected_paths:
                self._selected_item = {}
                self.selectedItemChanged.emit()
                return
            if path not in self._selected_paths:
                last_p = self._selected_paths[-1]
                last_r = self.file_model.get_row_for_path(last_p)
                ent = self.file_model.get_entry_at(last_r)
                if ent:
                    path, name, is_dir, size, modified, file_type = (
                        ent["path"], ent["name"], ent["is_dir"], ent["size"], ent["modified"], ent["type"]
                    )
        else:
            self._selected_paths = [path]
            if row_idx >= 0:
                self._last_selected_row = row_idx
            self.file_model.sync_selection_paths(self._selected_paths)
            self.selectedPathsChanged.emit()

        if self.picker_ctx.isActive:
            if self.picker_ctx.mode == "folder":
                if is_dir:
                    self.picker_ctx.setSelectedPaths([path])
            else:
                file_sels = [sp for sp in self._selected_paths if os.path.isfile(sp)]
                self.picker_ctx.setSelectedPaths(file_sels)

        preview_text = ""
        is_image = False
        is_video = False
        is_manga = False
        is_manga_work = False
        manga_series = ""
        manga_chapter = ""
        manga_pages = ""
        manga_format = ""
        manga_status = ""
        manga_chapters_str = ""
        manga_resume_str = ""
        manga_poster = ""
        item_progress = 0.0
        item_is_watched = False
        manga_ep_title = ""
        p = Path(path)
        thumb = ""
        folder_previews = []

        if not is_dir and p.exists():
            try:
                st = p.stat()
                if not size or size == "-":
                    size = self._format_size(max(0, int(st.st_size)))
                if stat_mod.S_ISREG(st.st_mode):
                    suffix = p.suffix.lower()
                    if suffix in IMAGE_EXTS:
                        is_image = True
                        thumb = self.thumb_mgr.get_existing_thumbnail(path)
                        if path not in self._media_info_cache:
                            img_task = ImageInfoTask(path, self.signals)
                            self.thread_pool.start(img_task)
                    elif suffix in VIDEO_EXTS:
                        is_video = True
                        thumb = self.thumb_mgr.get_existing_thumbnail(path)
                        if path not in self._media_info_cache:
                            saved_prog = self.config_mgr.get_media_progress(path)
                            task = MediaInfoTask(path, saved_prog.get("ext_sub", ""), self.signals)
                            self.thread_pool.start(task)
                    elif suffix in MANGA_EXTS and self._is_tracked_manga_path(path):
                        is_manga = True
                        manga_format = "CBZ Archive" if suffix == ".cbz" else "PDF Document"
                        manga_series = p.parent.name
                        row_ent = self.file_model.get_entry_at(row_idx) if row_idx >= 0 else None
                        manga_ep_title = (row_ent.get("episode_title") if row_ent else "") or self._format_manga_display_title(name)
                        ch_badge, _ = self._parse_chapter_info(name)
                        manga_chapter = manga_ep_title or ch_badge
                        thumb = self.thumb_mgr.get_existing_thumbnail(path)
                        if not thumb:
                            self.thumb_mgr.request_thumbnail(path, is_high_priority=True)
                        saved_prog = self.config_mgr.get_media_progress(path)
                        item_is_watched = bool(saved_prog.get("watched", False))
                        item_progress = float(saved_prog.get("progress", 0.0) or 0.0)
                        tot_pg = int(saved_prog.get("total_pages") or saved_prog.get("duration") or 0)
                        cur_pg = int(saved_prog.get("page", 0) or 0)
                        if tot_pg > 0:
                            manga_pages = f"{tot_pg} pages"
                        else:
                            qd_cached = self._ep_quick_details_cache.get(path)
                            if qd_cached and qd_cached.get("duration_str"):
                                manga_pages = str(qd_cached.get("duration_str"))
                            else:
                                manga_pages = "…"
                                self.requestEpisodeDetailedInfoAsync(path)
                        if item_is_watched:
                            manga_status = "Read"
                        elif item_progress > 0:
                            pct_i = int(round(item_progress * 100))
                            if tot_pg > 0:
                                manga_status = f"Reading · {pct_i}% (P.{min(tot_pg, cur_pg + 1)}/{tot_pg})"
                            else:
                                manga_status = f"Reading · {pct_i}%"
                        else:
                            manga_status = "Unread"
                    elif st.st_size <= 64 * 1024:
                        target_txt_p = str(p)
                        def _read_txt_async(tp=target_txt_p):
                            try:
                                with open(tp, "rb") as f:
                                    chunk = f.read(1500)
                                    if b"\0" not in chunk:
                                        self.signals.textPreviewReady.emit(tp, chunk.decode("utf-8", errors="ignore"))
                            except Exception:
                                pass
                        self._run_bg_task(_read_txt_async)
            except Exception:
                pass
        elif is_dir and p.exists():
            if self.isMangaWorkFolder(path):
                is_manga_work = True
                manga_series = name
                manga_ep_title = name
                manga_poster = self._resolve_manga_poster_candidate(path)
                total_ch = 0
                read_ch = 0
                try:
                    with os.scandir(path) as it:
                        for ent_d in it:
                            if ent_d.is_file() and not ent_d.name.startswith(".") and Path(ent_d.name).suffix.lower() in MANGA_EXTS:
                                total_ch += 1
                                pi = self.config_mgr.get_media_progress(ent_d.path)
                                if bool(pi.get("watched", False)):
                                    read_ch += 1
                except OSError:
                    pass
                manga_chapters_str = f"{read_ch} / {total_ch} read" if total_ch > 0 else "0 chapters"
                item_progress = (read_ch / total_ch) if total_ch > 0 else 0.0
                item_is_watched = (total_ch > 0 and read_ch >= total_ch)
                manga_status = "Completed" if item_is_watched else (f"In Progress ({int(round(item_progress * 100))}%)" if read_ch > 0 else "Not Started")
                res_info = self.getResumeFolderInfo(path)
                if res_info and res_info.get("has_resume"):
                    ep_lbl = res_info.get("ep_num", "")
                    t_lbl = res_info.get("time_str", "")
                    manga_resume_str = f"{ep_lbl} ({t_lbl})" if t_lbl else ep_lbl
            folder_previews = self.thumb_mgr.get_cached_folder_preview(str(p))
            if not folder_previews:
                self.thumb_mgr.request_folder_preview(str(p), self._show_hidden)

            cached_sz = self._folder_size_cache.get(str(p))
            if cached_sz is not None:
                size = self._format_size(cached_sz)
            else:
                size = "Calculating..."
                self._folder_calc_token += 1
                cur_tok = self._folder_calc_token
                self._calculating_folders.add(str(p))
                task = FolderSizeTask(str(p), cur_tok, lambda: self._folder_calc_token, self.signals)
                self.thread_pool.start(task)

        # Multi-selection combined count & recursive subfolder size calculation
        if len(self._selected_paths) > 1:
            token = f"sel_{time.time()}_{len(self._selected_paths)}"
            self._selection_calc_token = token
            self._selected_item = {
                "path": path,
                "name": f"{len(self._selected_paths)} Items Selected",
                "is_dir": is_dir,
                "is_multi": True,
                "multi_count": len(self._selected_paths),
                "size": "Calculating total size...",
                "modified": modified,
                "type": "Multiple Selection",
                "preview_text": "",
                "is_image": is_image,
                "is_video": is_video,
                "thumb": thumb,
                "folder_previews": folder_previews,
                "episode_title": "",
                "overview": "",
                "rating": "",
                "poster": "",
                "resolution": "",
                "codec": "",
                "bit_depth": "",
                "color_profile": "",
                "bitrate": "",
                "fps": "",
                "audio_codec": ""
            }
            self.selectedItemChanged.emit()
            ms_task = MultiSelectionSizeTask(self._selected_paths, token, self.signals)
            self.thread_pool.start(ms_task)
            return

        self._selection_calc_token = ""
        jf_cached = self.jf_bridge.get_cached_item(path)
        cached_mi = self._media_info_cache.get(path, {}) if (is_video or is_image) else {}
        placeholder = "…" if ((is_video or is_image) and not cached_mi) else ""

        self._selected_item = {
            "path": path,
            "name": name,
            "is_dir": is_dir,
            "is_multi": False,
            "multi_count": 1,
            "size": size,
            "modified": modified,
            "type": file_type,
            "preview_text": preview_text,
            "is_image": is_image,
            "is_video": is_video,
            "is_manga": is_manga,
            "is_manga_work": is_manga_work,
            "manga_series": manga_series,
            "manga_chapter": manga_chapter,
            "manga_pages": manga_pages,
            "manga_format": manga_format,
            "manga_status": manga_status,
            "manga_chapters_str": manga_chapters_str,
            "manga_resume_str": manga_resume_str,
            "progress": round(item_progress, 4),
            "is_watched": item_is_watched,
            "thumb": thumb,
            "folder_previews": folder_previews,
            "episode_title": manga_ep_title or jf_cached.get("title", ""),
            "overview": jf_cached.get("overview", ""),
            "rating": str(jf_cached.get("rating", "")) if jf_cached.get("rating") else "",
            "poster": manga_poster or jf_cached.get("poster", ""),
            "resolution": cached_mi.get("resolution", placeholder),
            "codec": cached_mi.get("codec", placeholder),
            "bit_depth": cached_mi.get("bit_depth", placeholder),
            "color_profile": cached_mi.get("color_profile", placeholder),
            "compression": cached_mi.get("compression", placeholder),
            "bitrate": cached_mi.get("bitrate", placeholder),
            "fps": cached_mi.get("fps", placeholder),
            "audio_codec": cached_mi.get("audio_codec", placeholder),
            "audio_langs": cached_mi.get("audio_langs", []),
            "sub_langs": cached_mi.get("sub_langs", [])
        }
        self.selectedItemChanged.emit()

    def _on_text_preview_ready(self, file_path_str: str, preview_txt: str):
        if self._selected_item.get("path") == file_path_str:
            updated = dict(self._selected_item)
            updated["preview_text"] = preview_txt
            self._selected_item = updated
            self.selectedItemChanged.emit()

    def _on_media_info_ready(self, file_path_str, info):
        if len(self._media_info_cache) > 500:
            self._media_info_cache.clear()
        self._media_info_cache[file_path_str] = dict(info)
        if self._selected_item.get("path") == file_path_str:
            updated = dict(self._selected_item)
            updated.update(info)
            self._selected_item = updated
            self.selectedItemChanged.emit()

    def _on_folder_size_calculated(self, dir_path, total_bytes):
        self._calculating_folders.discard(dir_path)
        clean_bytes = max(0, int(total_bytes))
        self._folder_size_cache[dir_path] = clean_bytes
        formatted = self._format_size(clean_bytes)
        self.file_model.update_entry_size(dir_path, formatted, clean_bytes)
        if self._selected_item.get("path") == dir_path:
            updated = dict(self._selected_item)
            updated["size"] = formatted
            self._selected_item = updated
            self.selectedItemChanged.emit()

    def _on_multi_selection_size_ready(self, token: str, total_bytes: object, file_count: int, dir_count: int):
        if token != self._selection_calc_token or len(self._selected_paths) <= 1:
            return
        updated = dict(self._selected_item)
        updated["size"] = self._format_size(max(0, int(total_bytes)))
        parts = []
        if dir_count > 0:
            parts.append(f"{dir_count} Folder{'s' if dir_count > 1 else ''}")
        if file_count > 0:
            parts.append(f"{file_count} File{'s' if file_count > 1 else ''}")
        updated["type"] = f"{len(self._selected_paths)} Items ({', '.join(parts)})" if parts else f"{len(self._selected_paths)} Items"
        self._selected_item = updated
        self.selectedItemChanged.emit()

    @Slot(int)
    def selectByIndex(self, row: int):
        entry = self.file_model.get_entry_at(row)
        if entry is not None:
            self.selectItem(
                entry["path"],
                entry["name"],
                entry["is_dir"],
                entry["size"],
                entry["modified"],
                entry["type"]
            )

    @Slot(int, int)
    def moveSelectionRelative(self, delta: int, columns: int = 1):
        total = self.file_model.rowCount()
        if total <= 0:
            return
        cur_path = self._selected_item.get("path", "")
        cur_idx = self.file_model.get_row_for_path(cur_path) if cur_path else -1
        if cur_idx < 0:
            target_idx = 0 if delta >= 0 else total - 1
        else:
            target_idx = max(0, min(total - 1, cur_idx + delta))
        self.selectByIndex(target_idx)

    @Slot(result=int)
    def getSelectedRowIndex(self) -> int:
        cur_path = self._selected_item.get("path", "")
        if not cur_path:
            return -1
        return self.file_model.get_row_for_path(cur_path)

    @Slot(list, bool)
    @Slot(list, bool, list)
    def setRubberBandSelection(self, row_indices: list, append_ctrl: bool = False, base_paths: list = None):
        paths = []
        last_ent = None
        for r in row_indices:
            ent = self.file_model.get_entry_at(int(r))
            if ent and ent.get("path"):
                paths.append(ent["path"])
                last_ent = ent
                self._last_selected_row = int(r)

        if append_ctrl:
            seed = list(base_paths) if base_paths is not None else list(self._selected_paths)
            for p in paths:
                if p not in seed:
                    seed.append(p)
            self._selected_paths = seed
        else:
            self._selected_paths = paths

        if self.file_model._selected_set == set(self._selected_paths):
            return

        self.file_model.sync_selection_paths(self._selected_paths)
        self.selectedPathsChanged.emit()
        if self.picker_ctx.isActive:
            file_sels = [sp for sp in self._selected_paths if os.path.isfile(sp)]
            self.picker_ctx.setSelectedPaths(file_sels)

        if not self._selected_paths:
            self._selected_item = {}
            self.selectedItemChanged.emit()
        elif len(self._selected_paths) == 1 and last_ent:
            self.selectItem(
                last_ent["path"], last_ent["name"], last_ent["is_dir"],
                last_ent["size"], last_ent["modified"], last_ent["type"], 0
            )
        elif len(self._selected_paths) > 1:
            token = f"rb_{time.time()}_{len(self._selected_paths)}"
            self._selection_calc_token = token
            self._selected_item = {
                "path": self._selected_paths[-1],
                "name": f"{len(self._selected_paths)} Items Selected",
                "is_dir": False,
                "is_multi": True,
                "multi_count": len(self._selected_paths),
                "size": "Calculating total size...",
                "modified": "",
                "type": "Multiple Selection",
                "preview_text": "",
                "is_image": False,
                "is_video": False,
                "thumb": "",
                "folder_previews": [],
                "episode_title": "",
                "overview": "",
                "rating": "",
                "poster": "",
                "resolution": "",
                "codec": "",
                "bit_depth": "",
                "color_profile": "",
                "bitrate": "",
                "fps": "",
                "audio_codec": ""
            }
            self.selectedItemChanged.emit()
            ms_task = MultiSelectionSizeTask(self._selected_paths, token, self.signals)
            self.thread_pool.start(ms_task)

    @Slot()
    def selectAll(self):
        total = self.file_model.rowCount()
        if total <= 0:
            return
        all_paths = []
        for r in range(total):
            ent = self.file_model.get_entry_at(r)
            if ent and ent.get("path"):
                all_paths.append(ent["path"])
        if not all_paths:
            return

        self._selected_paths = all_paths
        self._last_selected_row = 0
        self.file_model.sync_selection_paths(self._selected_paths)
        self.selectedPathsChanged.emit()

        if self.picker_ctx.isActive:
            file_sels = [sp for sp in self._selected_paths if os.path.isfile(sp)]
            self.picker_ctx.setSelectedPaths(file_sels)

        if len(all_paths) == 1:
            first = self.file_model.get_entry_at(0)
            if first:
                self.selectItem(first["path"], first["name"], first["is_dir"], first["size"], first["modified"], first["type"], 0)
        else:
            token = f"sel_all_{time.time()}_{len(self._selected_paths)}"
            self._selection_calc_token = token
            self._selected_item = {
                "path": self._selected_paths[0],
                "name": f"{len(self._selected_paths)} Items Selected",
                "is_dir": False,
                "is_multi": True,
                "multi_count": len(self._selected_paths),
                "size": "Calculating total size...",
                "modified": "",
                "type": "Multiple Selection",
                "preview_text": "",
                "is_image": False,
                "is_video": False,
                "thumb": "",
                "folder_previews": [],
                "episode_title": "",
                "overview": "",
                "rating": "",
                "poster": "",
                "resolution": "",
                "codec": "",
                "bit_depth": "",
                "color_profile": "",
                "bitrate": "",
                "fps": "",
                "audio_codec": ""
            }
            self.selectedItemChanged.emit()
            ms_task = MultiSelectionSizeTask(self._selected_paths, token, self.signals)
            self.thread_pool.start(ms_task)

    @Slot()
    def clearSelection(self):
        self._selected_item = {}
        self._selected_paths = []
        self.file_model.sync_selection_paths([])
        self._last_selected_row = -1
        self.selectedItemChanged.emit()
        self.selectedPathsChanged.emit()

    @Slot()
    def toggleShowHidden(self):
        self.showHidden = not self._show_hidden

    @Slot()
    def confirmPickerSelection(self):
        if self.picker_ctx.mode == "save":
            fname = self.picker_ctx.saveFilename.strip()
            if not fname:
                return
            cur_dir = str(self._current_path)
            if cur_dir in ("recent://", "trash://"):
                cur_dir = str(Path.home())
            chosen = [os.path.join(cur_dir, fname)]
        else:
            chosen = self.picker_ctx.selectedPaths
            if not chosen:
                if self.picker_ctx.mode == "folder":
                    chosen = [str(self._current_path)]
                else:
                    return

        for item_path in chosen:
            print(item_path)
        sys.stdout.flush()

        self.pickerCompleted.emit(chosen)
        if getattr(self, "_launched_as_picker", False):
            QGuiApplication.exit(0)

    @Slot()
    def cancelPicker(self):
        if getattr(self, "_launched_as_picker", False):
            QGuiApplication.exit(1)
            sys.exit(1)
        self.picker_ctx.deactivate()

    def _on_external_picker_finished(self, chosen_paths: list):
        if chosen_paths:
            if self._pending_extract_archive:
                arc_to_extract = self._pending_extract_archive
                self._pending_extract_archive = ""
                self.extractArchive(arc_to_extract, "custom", chosen_paths[0])
                return
            self.pickerCompleted.emit(chosen_paths)

    @Slot(str, str, str)
    @Slot(str, str, str, str)
    def openInternalPicker(self, mode: str, filter_str: str, title: str, save_filename: str = ""):
        """
        If called when launching with --picker CLI flag, activates the picker UI in this window.
        If called from inside a normal Find window (e.g. Settings Browse...), spawns an independent
        standalone Picker window process so the main window is never hijacked!
        """
        if getattr(self, "_launched_as_picker", False):
            self.picker_ctx.activate(mode, filter_str, title, save_filename)
            self.load_directory(str(self._current_path))
            return

        main_script = str(Path(__file__).resolve().parent.parent / "main.py")
        cmd = [sys.executable, "--picker"] if getattr(sys, "frozen", False) else [sys.executable, main_script, "--picker"]
        if mode == "folder":
            cmd.append("--folder")
        elif mode == "multi_file":
            cmd.append("--multiple")
        elif mode == "save":
            cmd.append("--save")
            if save_filename:
                cmd.extend(["--save-name", save_filename])
        if filter_str:
            cmd.extend(["--filter", filter_str])
        if title:
            cmd.extend(["--title", title])
        start_dir = str(self._current_path)
        if start_dir in ("recent://", "trash://", "favorites://"):
            start_dir = str(Path.home())
        cmd.append(start_dir)

        def _run_picker_proc():
            try:
                res = subprocess.run(cmd, capture_output=True, text=True)
                if res.returncode == 0 and res.stdout.strip():
                    lines = [ln.strip() for ln in res.stdout.strip().splitlines() if ln.strip()]
                    if lines:
                        self.signals.externalPickerFinished.emit(lines)
            except Exception:
                pass

        QThreadPool.globalInstance().start(_run_picker_proc)

    def selectMultiplePaths(self, paths_list: list):
        norm_list = [os.path.abspath(p) for p in paths_list if p]
        self._pending_highlight_paths = norm_list
        if norm_list:
            matched = [p for p in norm_list if self.file_model.get_row_for_path(p) >= 0]
            if matched:
                self._pending_highlight_paths = []
                self._selected_paths = matched
                self.file_model.sync_selection_paths(self._selected_paths)
                r = self.file_model.get_row_for_path(matched[0])
                ent = self.file_model.get_entry_at(r)
                if ent:
                    self._last_selected_row = r
                    self._selected_item = dict(ent)
                self._pending_scroll_target_path = matched[0]
                self.selectedItemChanged.emit()
                self.selectedPathsChanged.emit()
                self.scrollToRowRequested.emit(r, True)
                QTimer.singleShot(50, self.scrollToSelectionRequested.emit)

    def _get_unique_path(self, parent_dir: Path, base_name: str, ext: str = "") -> Path:
        target = parent_dir / f"{base_name}{ext}"
        counter = 2
        while target.exists():
            target = parent_dir / f"{base_name} ({counter}){ext}"
            counter += 1
        return target

    @Slot(str, str)
    def createItem(self, item_type: str, item_name: str):
        cur_s = str(self._current_path)
        if cur_s in ("recent://", "trash://", "favorites://", "mediahub://") or cur_s.startswith("analyzer://"):
            self.toastMessage.emit("⚠️ Cannot create new items inside a virtual view")
            return

        try:
            cur_dir = Path(self._current_path)
            clean_name = str(item_name or "").strip()
            if clean_name and ("/" in clean_name or "\\" in clean_name or clean_name in (".", "..") or "\0" in clean_name):
                self.toastMessage.emit("⚠️ Invalid name: slashes and '..' are not allowed")
                return

            if item_type == "folder":
                if clean_name:
                    target = cur_dir / clean_name
                    if target.exists():
                        target = self._get_unique_path(cur_dir, clean_name)
                else:
                    target = self._get_unique_path(cur_dir, "New Folder")
                target.mkdir(parents=True, exist_ok=True)
            elif item_type == "link":
                target = (cur_dir / clean_name) if clean_name else self._get_unique_path(cur_dir, "New Link")
                if target.exists():
                    target = self._get_unique_path(cur_dir, target.name)
                os.symlink(str(cur_dir), str(target))
            else:
                default_contents = {
                    "py": ("main", ".py", "#!/usr/bin/env python3\n\n"),
                    "rs": ("main", ".rs", "fn main() {\n    println!(\"Hello, world!\");\n}\n"),
                    "json": ("config", ".json", "{\n  \n}\n"),
                    "txt": ("New Text Document", ".txt", ""),
                    "empty": ("new_file", "", ""),
                }
                base, ext, content = default_contents.get(item_type, ("file", "", ""))
                if clean_name:
                    p_custom = Path(clean_name)
                    target = cur_dir / clean_name
                    if target.exists():
                        target = self._get_unique_path(cur_dir, p_custom.stem, p_custom.suffix)
                else:
                    target = self._get_unique_path(cur_dir, base, ext)
                with open(target, "w", encoding="utf-8") as f:
                    f.write(content)

            self._pending_highlight_paths = [os.path.abspath(str(target))]
            self._last_reload_reason = "create"
            self.refresh()
        except Exception as e:
            self.toastMessage.emit(f"⚠️ Failed to create item: {e}")

    @Slot(str)
    def copyToClipboard(self, path_or_text: str):
        """
        Copies plain text path(s) to the system clipboard.
        If multiple items are selected and path_or_text is one of them,
        copies every selected item's path on its own line as pure plaintext!
        """
        clipboard = QGuiApplication.clipboard()
        if path_or_text in self._selected_paths and len(self._selected_paths) > 1:
            plain_lines = "\n".join(str(p) for p in self._selected_paths if p)
            clipboard.setText(plain_lines)
            self.toastMessage.emit(f"📋 Copied {len(self._selected_paths)} paths to clipboard")
        else:
            clipboard.setText(str(path_or_text))
            self.toastMessage.emit("📋 Copied path to clipboard")

    @Slot(str)
    def openInTerminal(self, dir_path_str: str):
        if dir_path_str.startswith("analyzer://"):
            dir_path_str = dir_path_str[11:] or str(Path.home())
        elif dir_path_str in ("recent://", "trash://", "favorites://", "mediahub://"):
            dir_path_str = str(Path.home())
        path = Path(dir_path_str)
        if not path.is_dir():
            path = path.parent

        term_env = os.environ.get("TERMINAL")
        terminals = [[term_env]] if term_env else []
        terminals += [["kitty"], ["alacritty"], ["ghostty"], ["konsole"], ["gnome-terminal"], ["xterm"]]

        for t in terminals:
            if shutil.which(t[0]):
                subprocess.Popen(t, cwd=str(path), start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return

    @Slot(str)
    def moveToTrash(self, file_path_str: str):
        targets = list(self._selected_paths) if (file_path_str in self._selected_paths and len(self._selected_paths) > 1) else [file_path_str]
        valid_targets = []
        for fp in targets:
            if not fp or not os.path.exists(fp):
                continue
            abs_fp = os.path.abspath(fp)
            if abs_fp in PROTECTED_SYSTEM_PATHS:
                self.toastMessage.emit(f"🛡️ Protected system path cannot be trashed: {abs_fp}")
                continue
            valid_targets.append(abs_fp)

        if not valid_targets:
            return

        def _trash_worker():
            moved_count = 0
            trashed_dest_paths = []
            trashed_orig_paths = []
            from urllib.parse import quote
            for fp in valid_targets:
                try:
                    self.thumb_mgr.remove_thumbnail_for_path(fp)
                    if shutil.which("gio"):
                        res = subprocess.run(["gio", "trash", fp], capture_output=True, timeout=6.0)
                        if res.returncode == 0:
                            moved_count += 1
                            trashed_orig_paths.append(fp)
                            continue
                    if shutil.which("trash-put"):
                        res = subprocess.run(["trash-put", fp], capture_output=True, timeout=6.0)
                        if res.returncode == 0:
                            moved_count += 1
                            trashed_orig_paths.append(fp)
                            continue

                    xdg_data = os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share"))
                    t_root = Path(xdg_data) / "Trash"
                    t_files = t_root / "files"
                    t_info = t_root / "info"
                    t_files.mkdir(parents=True, exist_ok=True)
                    t_info.mkdir(parents=True, exist_ok=True)
                    src = Path(fp)
                    dest = self._get_unique_path(t_files, src.stem, src.suffix)
                    info_file = t_info / f"{dest.name}.trashinfo"
                    del_date = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
                    info_content = (
                        "[Trash Info]\n"
                        f"Path={quote(fp, safe='/')}\n"
                        f"DeletionDate={del_date}\n"
                    )
                    info_file.write_text(info_content, encoding="utf-8")
                    shutil.move(str(src), str(dest))
                    moved_count += 1
                    trashed_dest_paths.append(str(dest))
                    trashed_orig_paths.append(fp)
                except Exception as e:
                    self.toastMessage.emit(f"⚠️ Failed to trash '{Path(fp).name}': {e}")

            if moved_count > 0:
                self._undo_stack.append({
                    "type": "trash",
                    "items": trashed_dest_paths,
                    "orig_paths": trashed_orig_paths
                })
                self.config_mgr.clean_cache()
                self.cacheSizeChanged.emit()
                self.toastMessage.emit(f"🗑️ Moved {moved_count} item{'s' if moved_count > 1 else ''} to Trash (Ctrl+Z to Undo)")
                self.signals.requestRefresh.emit()

        self.file_model.remove_paths_in_place(valid_targets)
        self.media_hub_model.remove_paths_in_place(valid_targets)
        self._prune_or_update_search_results(removed_paths=valid_targets)
        if any(p in self._selected_paths or p == self._selected_item.get("path") for p in valid_targets):
            self.clearSelection()
        self._run_bg_task(_trash_worker)

    def _resolve_trashinfo_for_file(self, trashed_file_path: str):
        p = Path(trashed_file_path)
        trash_root = p.parent.parent
        info_file = trash_root / "info" / f"{p.name}.trashinfo"
        orig_path = ""
        if info_file.exists():
            try:
                with open(info_file, "r", encoding="utf-8", errors="ignore") as f:
                    for ln in f:
                        if ln.strip().startswith("Path="):
                            raw_p = unquote(ln.strip().split("=", 1)[1].strip())
                            if not os.path.isabs(raw_p):
                                raw_p = os.path.join(str(trash_root.parent), raw_p)
                            orig_path = os.path.abspath(raw_p)
                            break
            except Exception:
                pass
        return orig_path, info_file

    @Slot(str)
    def restoreFromTrash(self, file_path_str: str = ""):
        targets = (
            list(self._selected_paths)
            if (file_path_str in self._selected_paths and len(self._selected_paths) > 1)
            else ([file_path_str] if file_path_str else list(self._selected_paths))
        )

        def _restore_worker():
            restored_count = 0
            for fp in targets:
                if not fp or not os.path.exists(fp):
                    continue
                try:
                    orig_path, info_file = self._resolve_trashinfo_for_file(fp)
                    if not orig_path:
                        orig_path = str(Path.home() / Path(fp).name)
                    dest_p = Path(orig_path)
                    dest_p.parent.mkdir(parents=True, exist_ok=True)
                    if dest_p.exists():
                        dest_p = self._get_unique_path(dest_p.parent, f"{dest_p.stem} (Restored)", dest_p.suffix)
                    shutil.move(str(fp), str(dest_p))
                    if info_file.exists():
                        try:
                            info_file.unlink()
                        except OSError:
                            pass
                    restored_count += 1
                except Exception as e:
                    self.toastMessage.emit(f"⚠️ Restore error: {e}")
            if restored_count > 0:
                self.toastMessage.emit(f"↩ Restored {restored_count} item{'s' if restored_count > 1 else ''} to original location")
                self.signals.requestRefresh.emit()
            else:
                self.toastMessage.emit("⚠️ Could not restore selected item(s)")

        self.file_model.remove_paths_in_place([fp for fp in targets if fp])
        self.clearSelection()
        self._run_bg_task(_restore_worker)

    @Slot(str)
    def deletePermanently(self, file_path_str: str = ""):
        targets = (
            list(self._selected_paths)
            if (file_path_str in self._selected_paths and len(self._selected_paths) > 1)
            else ([file_path_str] if file_path_str else list(self._selected_paths))
        )

        def _del_worker():
            deleted_count = 0
            for fp in targets:
                if not fp or not os.path.exists(fp):
                    continue
                abs_fp = os.path.abspath(fp)
                if abs_fp in PROTECTED_SYSTEM_PATHS:
                    self.toastMessage.emit(f"🛡️ Protected system path cannot be deleted: {abs_fp}")
                    continue
                try:
                    self.thumb_mgr.remove_thumbnail_for_path(abs_fp)
                    _, info_file = self._resolve_trashinfo_for_file(abs_fp)
                    p = Path(abs_fp)
                    if p.is_dir() and not p.is_symlink():
                        shutil.rmtree(str(p))
                    else:
                        p.unlink()
                    if info_file.exists():
                        try:
                            info_file.unlink()
                        except OSError:
                            pass
                    deleted_count += 1
                except Exception as e:
                    self.toastMessage.emit(f"⚠️ Delete failed ({Path(abs_fp).name}): {e}")
            if deleted_count > 0:
                self.toastMessage.emit(f"🔥 Permanently deleted {deleted_count} item{'s' if deleted_count > 1 else ''}")
                self.signals.requestRefresh.emit()

        del_abs = [os.path.abspath(fp) for fp in targets if fp]
        self.file_model.remove_paths_in_place(del_abs)
        self.media_hub_model.remove_paths_in_place(del_abs)
        self._prune_or_update_search_results(removed_paths=del_abs)
        self.clearSelection()
        self._run_bg_task(_del_worker)

    @Slot()
    def emptyTrash(self):
        if str(self._current_path) == "trash://":
            self.file_model.set_entries([], context_key="trash://", force_reset=True)
            self._trash_item_count = 0
            self._trash_total_size_str = "0 B"
            self.trashInfoChanged.emit()
            self.clearSelection()

        def _empty_worker():
            deleted_count = 0
            for t_dir in self._get_all_trash_dirs():
                p_files = Path(t_dir)
                p_info = p_files.parent / "info"
                if p_files.is_dir():
                    for child in list(p_files.iterdir()):
                        try:
                            if child.is_dir() and not child.is_symlink():
                                shutil.rmtree(str(child))
                            else:
                                child.unlink()
                            deleted_count += 1
                        except Exception:
                            pass
                if p_info.is_dir():
                    for inf in list(p_info.iterdir()):
                        try:
                            inf.unlink()
                        except Exception:
                            pass
            self.toastMessage.emit(f"🧹 Emptied Trash ({deleted_count} items permanently removed)")
            self.signals.requestRefresh.emit()

        self._run_bg_task(_empty_worker)

    @Slot(int)
    def setMaxCacheMb(self, mb: int):
        self.config_mgr.set("max_cache_mb", mb)
        self.maxCacheMbChanged.emit()
        def _clean_async():
            self.config_mgr.clean_cache()
            self._refresh_cache_size_async()
        self._run_bg_task(_clean_async)

    @Slot()
    def clearCache(self):
        self.thumb_mgr.folder_cache.clear()
        self.thumb_mgr.requested.clear()
        self.thumb_mgr.requested_folders.clear()
        self._folder_summary_cache.clear()
        self._media_info_cache.clear()
        self._ep_quick_details_cache.clear()
        self.config_mgr._hdr_cache.clear()
        self.config_mgr.save_hdr_cache()
        self.jf_bridge.clear_all_cache()
        self._broadcast_shared_cache_invalidation(full_clear=True)
        self.mediaLibraryStateChanged.emit()
        self.toastMessage.emit("🧹 Cleared all caches & poster data — Refreshing...")

        def _clear_all_async():
            self.config_mgr.clean_cache(force_all=True)
            self._refresh_cache_size_async()
            if str(self._current_path) == "mediahub://":
                self.refreshMediaHub(force_poster_sync=True)
            else:
                self.signals.requestRefresh.emit()

        self._run_bg_task(_clear_all_async)

    @Slot(str, int, result=str)
    def getJellyfinSyncLog(self, filter_mode: str = "all", max_lines: int = 400) -> str:
        return self.jf_bridge.sync_logger.read_tail(filter_mode=filter_mode, max_lines=max_lines)

    @Slot(result=dict)
    def getJellyfinSyncLogStats(self) -> dict:
        return self.jf_bridge.sync_logger.get_stats()

    @Slot(str)
    def copyJellyfinSyncLog(self, filter_mode: str = "all"):
        text = self.jf_bridge.sync_logger.get_export_text(
            filter_mode=filter_mode,
            server_url=self.jf_bridge.api_url
        )
        cb = QGuiApplication.clipboard()
        if cb is not None:
            cb.setText(text)
            self.toastMessage.emit(f"📋 Copied Jellyfin diagnostic log ({filter_mode})")
        else:
            self.toastMessage.emit("⚠️ Clipboard unavailable")

    @Slot()
    def clearJellyfinSyncLog(self):
        self.jf_bridge.sync_logger.clear()
        self.jellyfinSyncLogChanged.emit()
        self.toastMessage.emit("🧹 Jellyfin sync diagnostic log cleared")

    @Slot()
    def openJellyfinSyncLogFile(self):
        log_p = self.jf_bridge.sync_logger.log_path
        if not log_p.exists():
            try:
                log_p.parent.mkdir(parents=True, exist_ok=True)
                log_p.write_text("", encoding="utf-8")
            except Exception:
                pass
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(log_p)))

    @Property(str, notify=searchScopeChanged)
    def searchScope(self) -> str:
        return self._search_scope

    @Property(str, notify=searchFiltersChanged)
    def searchMatchMode(self) -> str:
        return self._search_match_mode

    @Property(str, notify=searchFiltersChanged)
    def searchTargetType(self) -> str:
        return self._search_target_type

    @Property(str, notify=searchFiltersChanged)
    def searchExtFilter(self) -> str:
        return self._search_ext_filter

    @Property(int, notify=searchFiltersChanged)
    def activeSearchFilterCount(self) -> int:
        cnt = 0
        if self._search_scope != "recursive":
            cnt += 1
        if self._search_match_mode != "contains":
            cnt += 1
        if self._search_target_type != "all":
            cnt += 1
        if self._search_ext_filter.strip() != "":
            cnt += 1
        return cnt

    @Slot(str)
    def setSearchScope(self, scope: str):
        if scope in ("current_only", "recursive", "here", "everywhere") and self._search_scope != scope:
            self._search_scope = "recursive" if scope == "here" else scope
            self.searchScopeChanged.emit()
            self.searchFiltersChanged.emit()
            if self._last_search_query:
                self.searchFast(self._last_search_query)

    @Slot(str)
    def setSearchMatchMode(self, mode: str):
        if mode in ("contains", "starts_with", "ends_with", "exact", "regex") and self._search_match_mode != mode:
            self._search_match_mode = mode
            self.searchFiltersChanged.emit()
            if self._last_search_query:
                self.searchFast(self._last_search_query)

    @Slot(str)
    def setSearchTargetType(self, t_type: str):
        if t_type in ("all", "folders", "files") and self._search_target_type != t_type:
            self._search_target_type = t_type
            self.searchFiltersChanged.emit()
            if self._last_search_query:
                self.searchFast(self._last_search_query)

    @Slot(str)
    def setSearchExtFilter(self, ext_str: str):
        clean = ext_str.strip()
        if self._search_ext_filter != clean:
            self._search_ext_filter = clean
            self.searchFiltersChanged.emit()
            if self._last_search_query:
                self.searchFast(self._last_search_query)

    @Slot()
    def resetSearchFilters(self):
        self._search_scope = "recursive"
        self._search_match_mode = "contains"
        self._search_target_type = "all"
        self._search_ext_filter = ""
        self.searchScopeChanged.emit()
        self.searchFiltersChanged.emit()
        if self._last_search_query:
            self.searchFast(self._last_search_query)

    @Slot(str)
    def searchFast(self, query: str):
        self._last_search_query = query
        if query and query.strip():
            self._search_visible = True
        self.searchStateChanged.emit()
        self.search_mgr.query(
            query,
            scope=self._search_scope,
            current_dir=str(self._current_path),
            match_mode=self._search_match_mode,
            target_type=self._search_target_type,
            ext_filter=self._search_ext_filter,
            icon_resolver=self._determine_icon_and_type,
            thumb_resolver=self.thumb_mgr.get_existing_thumbnail,
            size_formatter=self._format_size
        )

    @Slot(result=dict)
    def getDefaultTypeIcons(self):
        return self.config_mgr.get("default_type_icons", {})

    @Slot(str, str)
    def setDefaultTypeIcon(self, type_key: str, icon_val: str):
        icons = dict(self.config_mgr.get("default_type_icons", {}))
        icons[type_key] = icon_val
        self.config_mgr.set("default_type_icons", icons)
        self.refresh()

    # ==========================================================================
    # Default Open Rules (Per-Extension & Per-Group) + Extension Icon Overrides
    # ==========================================================================

    def _get_custom_open_command_for_ext(self, suffix: str) -> str:
        if not suffix:
            return ""
        ext = suffix.lower() if suffix.startswith(".") else f".{suffix.lower()}"
        rules = self.config_mgr.get("custom_open_rules", {}) or {}
        ext_map = rules.get("extensions", {}) or {}
        if ext in ext_map and isinstance(ext_map[ext], dict):
            cmd = str(ext_map[ext].get("cmd") or "").strip()
            if cmd:
                return cmd

        group_map = rules.get("groups", {}) or {}
        for g_key, g_info in EXTENSION_GROUPS.items():
            if ext in g_info["extensions"] and g_key in group_map and isinstance(group_map[g_key], dict):
                cmd = str(group_map[g_key].get("cmd") or "").strip()
                if cmd:
                    return cmd
        return ""

    @Property(bool, notify=defaultOpenRulesChanged)
    def useAppIconFallback(self) -> bool:
        return bool(self.config_mgr.get("use_app_icon_fallback", True))

    @Slot(bool)
    def setUseAppIconFallback(self, enabled: bool):
        self.config_mgr.set("use_app_icon_fallback", bool(enabled))
        self._ext_default_app_icon_cache.clear()
        self.defaultOpenRulesChanged.emit()
        self.refresh()

    @Slot(result=list)
    def getAllInstalledDesktopApps(self) -> list:
        if self._desktop_Apps_list_cache is not None:
            return self._desktop_Apps_list_cache

        app_dirs = [
            Path.home() / ".local" / "share" / "applications",
            Path("/var/lib/flatpak/exports/share/applications"),
            Path.home() / ".local" / "share" / "flatpak" / "exports" / "share" / "applications",
            Path("/usr/local/share/applications"),
            Path("/usr/share/applications"),
        ]
        apps = []
        seen = set()
        import shlex
        for adir in app_dirs:
            if not adir.is_dir():
                continue
            try:
                for entry in os.scandir(str(adir)):
                    if not entry.name.endswith(".desktop"):
                        continue
                    try:
                        with open(entry.path, "r", encoding="utf-8", errors="ignore") as f:
                            content = f.read()
                        if "[Desktop Entry]" not in content:
                            continue
                        name_val = ""
                        exec_val = ""
                        icon_val = ""
                        no_display = False
                        is_term = False
                        in_entry = False
                        for ln in content.splitlines():
                            s = ln.strip()
                            if s.startswith("["):
                                in_entry = (s == "[Desktop Entry]")
                                continue
                            if not in_entry or not s or s.startswith("#"):
                                continue
                            if s.startswith("NoDisplay=") and s.split("=", 1)[1].strip().lower() == "true":
                                no_display = True
                            elif s.startswith("Terminal=") and s.split("=", 1)[1].strip().lower() == "true":
                                is_term = True
                            elif s.startswith("Name=") and not name_val:
                                name_val = s.split("=", 1)[1].strip()
                            elif s.startswith("Exec=") and not exec_val:
                                exec_val = s.split("=", 1)[1].strip()
                            elif s.startswith("Icon=") and not icon_val:
                                icon_val = s.split("=", 1)[1].strip()
                        if no_display or not name_val or not exec_val or name_val.lower() == "find":
                            continue
                        cleaned_exec = self._clean_desktop_exec(exec_val)
                        parts = shlex.split(cleaned_exec)
                        if not parts:
                            continue
                        bin_cmd = parts[0]
                        if not (os.path.isabs(bin_cmd) and os.access(bin_cmd, os.X_OK)) and not shutil.which(bin_cmd):
                            continue
                        key_l = name_val.lower()
                        if key_l in seen:
                            continue
                        seen.add(key_l)
                        apps.append({
                            "name": name_val,
                            "cmd": ("TERM:" + cleaned_exec) if is_term else cleaned_exec,
                            "icon": self._resolve_system_icon_name(icon_val)
                        })
                    except Exception:
                        pass
            except OSError:
                pass
        apps.sort(key=lambda x: x["name"].lower())
        self._desktop_Apps_list_cache = apps
        return apps

    @Slot(result=list)
    def getExtensionGroupRules(self) -> list:
        rules = self.config_mgr.get("custom_open_rules", {}) or {}
        group_map = rules.get("groups", {}) or {}
        out = []
        for g_key, g_info in EXTENSION_GROUPS.items():
            saved = group_map.get(g_key, {}) if isinstance(group_map.get(g_key), dict) else {}
            out.append({
                "key": g_key,
                "title": g_info["title"],
                "extensions_preview": ", ".join(sorted(list(g_info["extensions"]))[:8]) + "...",
                "app_name": str(saved.get("name") or "System Default"),
                "app_cmd": str(saved.get("cmd") or "")
            })
        return out

    @Slot(str, str, str)
    def setExtensionGroupRule(self, group_key: str, app_name: str, app_cmd: str):
        if group_key not in EXTENSION_GROUPS:
            return
        rules = dict(self.config_mgr.get("custom_open_rules", {}) or {})
        groups = dict(rules.get("groups", {}) or {})
        if not app_cmd.strip():
            groups.pop(group_key, None)
        else:
            groups[group_key] = {"name": app_name.strip() or app_cmd.strip(), "cmd": app_cmd.strip()}
        rules["groups"] = groups
        self.config_mgr.set("custom_open_rules", rules)
        self._ext_default_app_icon_cache.clear()
        self.defaultOpenRulesChanged.emit()
        self.toastMessage.emit(f"✔ Updated default opener for {EXTENSION_GROUPS[group_key]['title']}")
        self.refresh()

    @Slot(result=list)
    def getExtensionRulesAndIcons(self) -> list:
        rules = self.config_mgr.get("custom_open_rules", {}) or {}
        ext_rules = rules.get("extensions", {}) or {}
        custom_icons = self.config_mgr.get("custom_extension_icons", {}) or {}

        all_exts = sorted(set(CURATED_EXT_ICONS.keys()) | set(ext_rules.keys()) | set(custom_icons.keys()))
        out = []
        for ext in all_exts:
            svg_name, desc = CURATED_EXT_ICONS.get(ext, ("", f"{ext.upper().lstrip('.')} File"))
            bundled_p = str(BUNDLED_ICONS_DIR / svg_name) if (svg_name and (BUNDLED_ICONS_DIR / svg_name).is_file()) else ""
            if not bundled_p and svg_name == "ass.png" and (BUNDLED_ICONS_DIR / "subtitles.svg").is_file():
                bundled_p = str(BUNDLED_ICONS_DIR / "subtitles.svg")
            override_ic = str(custom_icons.get(ext) or "")
            active_icon = override_ic if (override_ic and os.path.exists(override_ic)) else bundled_p
            r_obj = ext_rules.get(ext, {}) if isinstance(ext_rules.get(ext), dict) else {}
            out.append({
                "ext": ext,
                "desc": desc,
                "icon": active_icon,
                "has_custom_icon": bool(override_ic),
                "app_name": str(r_obj.get("name") or "System / Group Default"),
                "app_cmd": str(r_obj.get("cmd") or "")
            })
        return out

    @Slot(str, str, str)
    def setSingleExtensionRule(self, ext_str: str, app_name: str, app_cmd: str):
        clean_ext = ext_str.strip().lower()
        if not clean_ext:
            return
        if not clean_ext.startswith("."):
            clean_ext = "." + clean_ext
        rules = dict(self.config_mgr.get("custom_open_rules", {}) or {})
        exts = dict(rules.get("extensions", {}) or {})
        if not app_cmd.strip():
            exts.pop(clean_ext, None)
        else:
            exts[clean_ext] = {"name": app_name.strip() or app_cmd.strip(), "cmd": app_cmd.strip()}
        rules["extensions"] = exts
        self.config_mgr.set("custom_open_rules", rules)
        self._ext_default_app_icon_cache.clear()
        self.defaultOpenRulesChanged.emit()
        self.toastMessage.emit(f"✔ Updated default opener for '{clean_ext}'")
        self.refresh()

    @Slot(str, str)
    def setCustomExtensionIcon(self, ext_str: str, icon_path: str):
        clean_ext = ext_str.strip().lower()
        if not clean_ext:
            return
        if not clean_ext.startswith("."):
            clean_ext = "." + clean_ext
        custom_icons = dict(self.config_mgr.get("custom_extension_icons", {}) or {})
        if not icon_path.strip():
            custom_icons.pop(clean_ext, None)
        else:
            custom_icons[clean_ext] = icon_path.strip()
        self.config_mgr.set("custom_extension_icons", custom_icons)
        self.defaultOpenRulesChanged.emit()
        self.refresh()

    @Slot(str)
    def hideSidebarItem(self, path_str: str):
        hidden = list(self.config_mgr.get("hidden_sidebar_paths", []))
        if path_str not in hidden:
            hidden.append(path_str)
            self.config_mgr.set("hidden_sidebar_paths", hidden)
            self.sidebarUpdated.emit()

    @Slot(str)
    def restoreSidebarItem(self, path_str: str):
        hidden = list(self.config_mgr.get("hidden_sidebar_paths", []))
        if path_str in hidden:
            hidden.remove(path_str)
            self.config_mgr.set("hidden_sidebar_paths", hidden)
            self.sidebarUpdated.emit()

    @Slot(result=list)
    def getHiddenSidebarItems(self):
        return self.config_mgr.get("hidden_sidebar_paths", [])

    def _ensure_unified_quick_access(self) -> list:
        raw = list(self.config_mgr.get("custom_quick_access", []) or [])
        virtual_defaults = [
            {"name": "Media Hub", "path": "mediahub://", "icon": "🎬", "visible": True},
            {"name": "Favorites", "path": "favorites://", "icon": "⭐", "visible": True},
            {"name": "Recently Added", "path": "recent://", "icon": "🕒", "visible": True},
        ]
        trash_default = {"name": "Trash", "path": "trash://", "icon": "🗑️", "visible": True}

        existing_paths = {str(x.get("path", "")) for x in raw if isinstance(x, dict)}
        changed = False
        for vd in reversed(virtual_defaults):
            if vd["path"] not in existing_paths:
                raw.insert(0, dict(vd))
                existing_paths.add(vd["path"])
                changed = True
        if trash_default["path"] not in existing_paths:
            raw.append(dict(trash_default))
            changed = True

        for item in raw:
            if isinstance(item, dict) and "visible" not in item:
                item["visible"] = True
                changed = True

        if changed:
            self.config_mgr.set("custom_quick_access", raw)
        return raw

    @Slot(result=list)
    def getQuickAccessLocations(self):
        hidden = set(self.config_mgr.get("hidden_sidebar_paths", []))
        configured = self._ensure_unified_quick_access()
        out = []
        for item in configured:
            if not isinstance(item, dict):
                continue
            p = str(item.get("path", ""))
            if not p or p in hidden or not item.get("visible", True):
                continue
            if p in ("mediahub://", "favorites://", "recent://", "trash://") or Path(p).exists():
                out.append(item)
        return out

    @Slot(result=list)
    def getAllCustomQuickAccess(self):
        return self._ensure_unified_quick_access()

    @Slot(list)
    def saveCustomQuickAccess(self, items: list):
        self.config_mgr.set("custom_quick_access", items)
        self.sidebarUpdated.emit()

    @Slot(int, bool)
    def setQuickAccessItemVisible(self, idx: int, visible: bool):
        items = self._ensure_unified_quick_access()
        if 0 <= idx < len(items):
            items[idx]["visible"] = bool(visible)
            self.config_mgr.set("custom_quick_access", items)
            self.sidebarUpdated.emit()

    @Slot(int, int)
    def moveQuickAccessItem(self, from_idx: int, to_idx: int):
        items = self._ensure_unified_quick_access()
        if not (0 <= from_idx < len(items)) or not (0 <= to_idx < len(items)) or from_idx == to_idx:
            return
        entry = items.pop(from_idx)
        items.insert(to_idx, entry)
        self.config_mgr.set("custom_quick_access", items)
        self.sidebarUpdated.emit()

    # ==========================================================================
    # 1. Favorites Manager (Files & Folders + Custom Ordering)
    # ==========================================================================

    @Slot(result=list)
    def getFavorites(self) -> list:
        raw = self.config_mgr.get("favorites", [])
        valid = []
        for item in raw:
            if isinstance(item, dict) and item.get("path") and os.path.exists(item["path"]):
                p = Path(item["path"])
                is_dir = p.is_dir()
                icon = item.get("icon") or ("⭐" if is_dir else "📄")
                valid.append({
                    "name": item.get("name", p.name or item["path"]),
                    "path": str(p),
                    "is_dir": is_dir,
                    "icon": icon
                })
        return valid

    @Slot(str, result=bool)
    def isPathFavorited(self, path_str: str) -> bool:
        if not path_str:
            return False
        norm = os.path.abspath(path_str)
        return any(os.path.abspath(x.get("path", "")) == norm for x in self.config_mgr.get("favorites", []))

    @Slot(str)
    def addToFavorites(self, path_str: str):
        targets = list(self._selected_paths) if (path_str in self._selected_paths and len(self._selected_paths) > 1) else [path_str]
        favs = list(self.config_mgr.get("favorites", []))
        existing_paths = {os.path.abspath(x.get("path", "")) for x in favs if isinstance(x, dict)}
        changed = False
        for tp in targets:
            if not tp or not os.path.exists(tp):
                continue
            norm = os.path.abspath(tp)
            if norm in existing_paths:
                continue
            p_obj = Path(norm)
            is_dir = p_obj.is_dir()
            icon, _ = self._determine_icon_and_type(p_obj, is_dir)
            favs.append({
                "name": p_obj.name or norm,
                "path": norm,
                "is_dir": is_dir,
                "icon": icon
            })
            existing_paths.add(norm)
            changed = True
        if changed:
            self.config_mgr.set("favorites", favs)
            self.favoritesUpdated.emit()
            self.sidebarUpdated.emit()

    @Slot(str)
    def removeFromFavorites(self, path_str: str):
        if not path_str:
            return
        norm = os.path.abspath(path_str)
        favs = [x for x in self.config_mgr.get("favorites", []) if os.path.abspath(x.get("path", "")) != norm]
        self.config_mgr.set("favorites", favs)
        self.favoritesUpdated.emit()
        self.sidebarUpdated.emit()

    @Slot(int, int)
    def moveFavoriteItem(self, from_idx: int, to_idx: int):
        favs = list(self.config_mgr.get("favorites", []))
        if not (0 <= from_idx < len(favs)) or not (0 <= to_idx < len(favs)) or from_idx == to_idx:
            return
        item = favs.pop(from_idx)
        favs.insert(to_idx, item)
        self.config_mgr.set("favorites", favs)
        self.favoritesUpdated.emit()
        self.sidebarUpdated.emit()
        if str(self._current_path) == "favorites://":
            self._load_favorites_directory()

    @Slot(list)
    def saveFavoritesList(self, items: list):
        self.config_mgr.set("favorites", items)
        self.favoritesUpdated.emit()
        self.sidebarUpdated.emit()

    # ==========================================================================
    # 2. Direct Anime / Series Folder Resume Engine
    # ==========================================================================

    def _find_resume_episode_in_folder(self, folder_path_str: str) -> str:
        """
        Finds the exact episode or manga chapter to resume inside a folder (or its Season subfolders).
        - If an item is partially watched/read, resumes it immediately.
        - Otherwise, picks the first unwatched/unread item right after the highest completed item.
        - If none are completed yet, picks the first item.
        """
        if not folder_path_str or not os.path.isdir(folder_path_str):
            return ""

        lib_mode = self._get_media_library_mode(folder_path_str)
        is_manga_folder = (lib_mode == "manga")

        if is_manga_folder:
            manga_entries = []
            try:
                with os.scandir(folder_path_str) as it:
                    for entry in it:
                        if entry.is_file(follow_symlinks=True) and not entry.name.startswith("."):
                            if Path(entry.name).suffix.lower() in MANGA_EXTS:
                                _, ch_k = self._parse_chapter_info(entry.name)
                                manga_entries.append((ch_k, entry.name.lower(), entry.path))
            except OSError:
                return ""
            if not manga_entries:
                return ""
            manga_entries.sort(key=lambda item: (item[0], item[1]))
            in_prog = []
            last_read_idx = -1
            for idx, (_, _, fpath) in enumerate(manga_entries):
                p_info = self.config_mgr.get_media_progress(fpath)
                watched = bool(p_info.get("watched", False))
                pos = float(p_info.get("position", 0.0) or 0.0)
                prog = float(p_info.get("progress", 0.0) or 0.0)
                ts = float(p_info.get("updated_at", 0.0) or 0.0)
                if watched:
                    last_read_idx = idx
                elif pos > 0.0 or prog > 0.005:
                    in_prog.append((ts, idx, fpath))
            if in_prog:
                in_prog.sort(key=lambda x: (x[0], x[1]), reverse=True)
                return in_prog[0][2]
            if last_read_idx >= 0 and last_read_idx + 1 < len(manga_entries):
                return manga_entries[last_read_idx + 1][2]
            return manga_entries[0][2]

        video_entries = []
        queue = [(os.path.abspath(folder_path_str), 0)]
        visited = 0
        while queue and visited < 15:
            curr_d, depth = queue.pop(0)
            visited += 1
            try:
                with os.scandir(curr_d) as it:
                    sub_dirs = []
                    for entry in it:
                        if entry.name.startswith("."):
                            continue
                        if entry.is_dir(follow_symlinks=True) and depth < 2:
                            sub_dirs.append((entry.path, depth + 1))
                        elif entry.is_file(follow_symlinks=True):
                            ext = Path(entry.name).suffix.lower()
                            if ext in VIDEO_EXTS:
                                _, ep_num = self._parse_episode_info(entry.name)
                                video_entries.append((entry.path, entry.name, ep_num))
                    if not video_entries and sub_dirs:
                        sub_dirs.sort(key=lambda x: x[0].lower())
                        queue.extend(sub_dirs)
            except OSError:
                pass
            if video_entries:
                break

        if not video_entries:
            return ""

        def _nat_key(text: str):
            return [int(c) if c.isdigit() else c for c in re.split(r'(\d+)', text.lower())]

        video_entries.sort(key=lambda item: (
            0 if item[2] is not None else 1,
            float(item[2]) if item[2] is not None else float("inf"),
            _nat_key(item[1])
        ))

        in_progress_candidates = []
        last_watched_idx = -1

        for idx, (fpath, fname, _) in enumerate(video_entries):
            p_info = self.config_mgr.get_media_progress(fpath)
            watched = bool(p_info.get("watched", False))
            pos = float(p_info.get("position", 0.0) or 0.0)
            prog = float(p_info.get("progress", 0.0) or 0.0)
            if watched:
                last_watched_idx = idx
            elif pos > 5.0 or prog > 0.01:
                in_progress_candidates.append((idx, pos, fpath))

        # Priority 1: Most recently/furthest in-progress unwatched episode
        if in_progress_candidates:
            in_progress_candidates.sort(key=lambda x: x[0], reverse=True)
            return in_progress_candidates[0][2]

        # Priority 2: Next unwatched episode immediately following the last watched episode
        if last_watched_idx >= 0:
            next_idx = last_watched_idx + 1
            if next_idx < len(video_entries):
                return video_entries[next_idx][0]
            return ""

        # Priority 3: First episode in folder
        return video_entries[0][0]

    @Slot(str, result=bool)
    def canResumeFolder(self, folder_path_str: str) -> bool:
        if not folder_path_str or folder_path_str in ("recent://", "trash://") or not os.path.isdir(folder_path_str):
            return False
        in_lib, is_movie = self._check_path_in_media_library(folder_path_str)
        if in_lib and not is_movie:
            return bool(self._find_resume_episode_in_folder(folder_path_str))
        # Also allow resume on any folder that directly contains video episodes or manga chapters
        try:
            with os.scandir(folder_path_str) as it:
                for entry in it:
                    if entry.is_file() and Path(entry.name).suffix.lower() in (VIDEO_EXTS | MANGA_EXTS):
                        return True
        except OSError:
            pass
        return False

    @Slot(str, result=dict)
    def getResumeFolderInfo(self, folder_path_str: str) -> dict:
        ep_path = self._find_resume_episode_in_folder(folder_path_str)
        if not ep_path:
            return {"has_resume": False, "episode_name": "", "episode_path": "", "ep_num": "", "time_str": ""}
        name = Path(ep_path).name
        p_info = self.config_mgr.get_media_progress(ep_path)
        if Path(ep_path).suffix.lower() in MANGA_EXTS:
            ch_badge, _ = self._parse_chapter_info(name)
            tot_pg = int(p_info.get("total_pages") or p_info.get("duration") or 0)
            pos = float(p_info.get("position", 0.0) or 0.0)
            cur_pg = int(p_info.get("page", max(0, int(pos) - 1))) + 1 if tot_pg > 0 else int(pos)
            time_str = f"P.{cur_pg}/{tot_pg}" if (pos > 0 and tot_pg > 0) else ""
            return {
                "has_resume": True,
                "episode_name": name,
                "episode_path": ep_path,
                "ep_num": ch_badge,
                "badge": ch_badge,
                "time_str": time_str,
            }
        badge, ep_val = self._parse_episode_info(name)
        if ep_val is not None:
            ep_clean = str(int(ep_val)) if float(ep_val).is_integer() else str(ep_val)
        elif badge:
            ep_clean = badge.lstrip("0") or "1"
        else:
            ep_clean = "1"

        p_info = self.config_mgr.get_media_progress(ep_path)
        pos = float(p_info.get("position", 0.0) or 0.0)
        mins, secs = divmod(int(pos), 60)
        time_str = f"{mins:02d}:{secs:02d}" if pos > 5.0 else ""
        return {
            "has_resume": True,
            "episode_name": name,
            "episode_path": ep_path,
            "ep_num": ep_clean,
            "badge": f"EP {ep_clean}",
            "time_str": time_str
        }

    @Slot(str)
    def resumeMediaFolder(self, folder_path_str: str):
        target_dir = folder_path_str if folder_path_str else str(self._current_path)
        ep_path = self._find_resume_episode_in_folder(target_dir)
        if ep_path and os.path.exists(ep_path):
            self.openEntry(ep_path)

    # ==========================================================================
    # 3. Automated .desktop Application Creator & History Registry
    # ==========================================================================

    @Slot(str, result=bool)
    def isExecutableFile(self, file_path_str: str) -> bool:
        """
        Strictly checks if a file is a genuine executable binary, AppImage, or executable script.
        Never returns True for ordinary media/documents on NTFS/exFAT mounts!
        """
        if not file_path_str or not os.path.isfile(file_path_str):
            return False
        p = Path(file_path_str)
        ext = p.suffix.lower()

        # Never treat known non-executable media, images, archives, fonts, or docs as executables
        non_exec_exts = (
            IMAGE_EXTS | VIDEO_EXTS | SUBTITLE_EXTS | FONT_EXTS |
            {".mp3", ".flac", ".wav", ".ogg", ".m4a", ".aac", ".zip", ".tar", ".gz", ".xz", ".7z", ".rar",
             ".pdf", ".txt", ".md", ".json", ".toml", ".yaml", ".yml", ".ini", ".cfg", ".conf", ".html", ".css", ".qml"}
        )
        if ext in non_exec_exts:
            return False

        if ext in {".appimage", ".run", ".bin", ".sh"}:
            return True

        try:
            with open(file_path_str, "rb") as f:
                header = f.read(4)
                # 1. Native Linux ELF Binary (\x7fELF)
                if header == b"\x7fELF":
                    return True
                # 2. Script with explicit #! Shebang header AND +x bit
                if header.startswith(b"#!") and os.access(file_path_str, os.X_OK):
                    return True
        except OSError:
            pass
        return False

    @Slot(result=list)
    def getSavedDesktopApps(self) -> list:
        return list(self.config_mgr.get("saved_desktop_apps", []))

    @Slot(str, result=dict)
    def getDesktopPresetForExec(self, file_path_str: str) -> dict:
        if not file_path_str:
            return {}
        norm = os.path.abspath(file_path_str)
        stem = Path(norm).stem
        for item in self.config_mgr.get("saved_desktop_apps", []):
            if item.get("exec_target") == norm or item.get("name", "").lower() == stem.lower():
                return dict(item)
        clean_title = re.sub(r'[-_\.]+', ' ', stem).strip().title()
        return {
            "name": clean_title or stem,
            "exec_cmd": f"\"{norm}\"",
            "exec_target": norm,
            "icon": "application-x-executable",
            "categories": "Utility;Application;",
            "terminal": False,
            "comment": f"Created by Find File Manager for {Path(norm).name}"
        }

    @Slot(str, str, str, str, bool, str, result=bool)
    def createAndSaveDesktopApp(
        self,
        source_file_path: str,
        app_name: str,
        exec_cmd: str,
        icon_path: str,
        terminal: bool = False,
        categories: str = "Utility;Application;"
    ) -> bool:
        if not app_name.strip() or not exec_cmd.strip():
            return False
        try:
            if source_file_path and os.path.isfile(source_file_path):
                try:
                    st = os.stat(source_file_path)
                    os.chmod(source_file_path, st.st_mode | stat_mod.S_IXUSR | stat_mod.S_IXGRP | stat_mod.S_IXOTH)
                except OSError:
                    pass

            xdg_data = os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share"))
            apps_dir = Path(xdg_data) / "applications"
            apps_dir.mkdir(parents=True, exist_ok=True)

            # Also keep a backup archive of generated .desktop files inside ~/.config/find/desktop_files/
            backup_dir = self.config_mgr.config_dir / "desktop_files"
            backup_dir.mkdir(parents=True, exist_ok=True)

            slug = re.sub(r'[^a-z0-9]+', '-', app_name.strip().lower()).strip('-') or "custom-app"
            desktop_filename = f"find-app-{slug}.desktop"
            desktop_path = apps_dir / desktop_filename
            backup_path = backup_dir / desktop_filename

            icon_val = icon_path.strip() if icon_path.strip() else "application-x-executable"
            cats_val = categories.strip() if categories.strip() else "Utility;Application;"
            if not cats_val.endswith(";"):
                cats_val += ";"

            def _s(v: str) -> str:
                return str(v or "").replace("\r", " ").replace("\n", " ").strip()

            clean_app_name = _s(app_name)
            clean_exec_cmd = _s(exec_cmd)
            icon_val = _s(icon_val)
            cats_val = _s(cats_val)

            desktop_content = (
                "[Desktop Entry]\n"
                "Version=1.0\n"
                "Type=Application\n"
                f"Name={clean_app_name}\n"
                f"Comment=Launched via Find Desktop Automation\n"
                f"Exec={clean_exec_cmd}\n"
                f"Icon={icon_val}\n"
                f"Terminal={'true' if terminal else 'false'}\n"
                "StartupNotify=true\n"
                f"Categories={cats_val}\n"
            )

            desktop_path.write_text(desktop_content, encoding="utf-8")
            backup_path.write_text(desktop_content, encoding="utf-8")
            try:
                os.chmod(desktop_path, 0o755)
            except OSError:
                pass

            if shutil.which("update-desktop-database"):
                subprocess.Popen(
                    ["update-desktop-database", str(apps_dir)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL
                )

            saved_list = list(self.config_mgr.get("saved_desktop_apps", []))
            record = {
                "name": app_name.strip(),
                "exec_cmd": exec_cmd.strip(),
                "exec_target": os.path.abspath(source_file_path) if source_file_path else "",
                "icon": icon_val,
                "terminal": bool(terminal),
                "categories": cats_val,
                "desktop_file": str(desktop_path),
                "backup_file": str(backup_path),
                "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M")
            }
            replaced = False
            for idx, existing in enumerate(saved_list):
                if existing.get("desktop_file") == str(desktop_path) or existing.get("name", "").lower() == app_name.strip().lower():
                    saved_list[idx] = record
                    replaced = True
                    break
            if not replaced:
                saved_list.insert(0, record)

            self.config_mgr.set("saved_desktop_apps", saved_list)
            self._desktop_Apps_list_cache = None
            self.desktopAppsUpdated.emit()
            self.toastMessage.emit(f"✔ Saved to ~/.local/share/applications/{desktop_filename}")
            return True
        except Exception:
            return False

    @Slot(str)
    def removeSavedDesktopApp(self, desktop_file_path: str):
        saved_list = [x for x in self.config_mgr.get("saved_desktop_apps", []) if x.get("desktop_file") != desktop_file_path]
        self.config_mgr.set("saved_desktop_apps", saved_list)
        if desktop_file_path and os.path.exists(desktop_file_path):
            try:
                os.unlink(desktop_file_path)
            except OSError:
                pass
        self.desktopAppsUpdated.emit()

    # ==========================================================================
    # 4. Font Installer / Downloader to Default or Custom Fonts Path
    # ==========================================================================

    @Property(str, notify=fontsDirChanged)
    def fontsInstallDir(self) -> str:
        return str(self.config_mgr.get("fonts_install_dir", str(Path.home() / ".local" / "share" / "fonts")))

    @Slot(str)
    def setFontsInstallDir(self, path_str: str):
        if not path_str or not path_str.strip():
            return
        norm = os.path.abspath(os.path.expanduser(path_str.strip()))
        self.config_mgr.set("fonts_install_dir", norm)
        self.fontsDirChanged.emit()

    @Slot(str, result=bool)
    def canInstallFontsFrom(self, target_path_str: str) -> bool:
        if not target_path_str or not os.path.exists(target_path_str):
            return False
        p = Path(target_path_str)
        if p.is_file():
            return p.suffix.lower() in FONT_EXTS
        if p.is_dir():
            try:
                with os.scandir(target_path_str) as it:
                    for entry in it:
                        if entry.is_file() and Path(entry.name).suffix.lower() in FONT_EXTS:
                            return True
            except OSError:
                pass
        return False

    def _probe_font_display_name(self, font_path: Path) -> str:
        if shutil.which("fc-query"):
            try:
                res = subprocess.run(
                    ["fc-query", "--format=%{family[0]}|%{style[0]}", str(font_path)],
                    capture_output=True,
                    text=True,
                    timeout=1.5
                )
                if res.returncode == 0 and res.stdout.strip():
                    parts = res.stdout.strip().split("|", 1)
                    fam = parts[0].strip()
                    sty = parts[1].strip() if len(parts) > 1 else ""
                    if fam:
                        return f"{fam} ({sty})" if (sty and sty.lower() != "regular") else fam
            except Exception:
                pass
        return font_path.stem

    def _scan_existing_font_locations(self, dest_dir: Path) -> tuple:
        user_by_name = {}
        sys_by_name = {}
        if sys.platform.startswith("win"):
            user_dirs = [
                dest_dir,
                Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts",
            ]
            sys_dirs = [Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"]
        else:
            user_dirs = [
                dest_dir,
                Path.home() / ".local" / "share" / "fonts",
                Path.home() / ".fonts",
            ]
            sys_dirs = [Path("/usr/local/share/fonts"), Path("/usr/share/fonts")]

        seen_udirs = set()
        for ud in user_dirs:
            try:
                ud_abs = os.path.abspath(str(ud))
                if ud_abs in seen_udirs or not ud.is_dir():
                    continue
                seen_udirs.add(ud_abs)
                for root_d, _, files in os.walk(ud_abs):
                    for fn in files:
                        if Path(fn).suffix.lower() in FONT_EXTS:
                            user_by_name.setdefault(fn.lower(), os.path.join(root_d, fn))
            except OSError:
                pass

        for sd in sys_dirs:
            try:
                if not sd.is_dir():
                    continue
                for root_d, _, files in os.walk(str(sd)):
                    for fn in files:
                        if Path(fn).suffix.lower() in FONT_EXTS:
                            sys_by_name.setdefault(fn.lower(), os.path.join(root_d, fn))
            except OSError:
                pass

        return user_by_name, sys_by_name

    def _collect_font_files(self, target_path_str: str) -> list:
        targets = (
            list(self._selected_paths)
            if (target_path_str in self._selected_paths and len(self._selected_paths) > 1)
            else [target_path_str]
        )
        font_files = []
        seen = set()
        for tp in targets:
            if not tp or not os.path.exists(tp):
                continue
            p = Path(tp)
            if p.is_file() and p.suffix.lower() in FONT_EXTS:
                ap = os.path.abspath(str(p))
                if ap not in seen:
                    seen.add(ap)
                    font_files.append(p)
            elif p.is_dir():
                for root_d, _, files in os.walk(str(p)):
                    for fn in files:
                        if Path(fn).suffix.lower() in FONT_EXTS:
                            fp = Path(root_d) / fn
                            ap = os.path.abspath(str(fp))
                            if ap not in seen:
                                seen.add(ap)
                                font_files.append(fp)
        return font_files

    @staticmethod
    def _sha256_file(path_obj: Path) -> str:
        h = hashlib.sha256()
        with open(str(path_obj), "rb") as f:
            while True:
                chunk = f.read(65536)
                if not chunk:
                    break
                h.update(chunk)
        return h.hexdigest()

    @Slot(str, str)
    def prepareFontInstall(self, target_path_str: str, custom_dest_dir: str = ""):
        dest_dir = Path(os.path.expanduser(custom_dest_dir.strip())) if custom_dest_dir.strip() else Path(self.fontsInstallDir)
        font_files = self._collect_font_files(target_path_str)
        if not font_files:
            self.toastMessage.emit("⚠️ No valid font files found to install")
            return

        def _analyze_worker():
            dest_dir.mkdir(parents=True, exist_ok=True)
            user_map, sys_map = self._scan_existing_font_locations(dest_dir)
            clean_files = []
            conflicts = []

            for fp in font_files:
                src_abs = os.path.abspath(str(fp))
                fn_low = fp.name.lower()
                dest_cand = dest_dir / fp.name
                existing_path = ""
                is_sys = False

                if dest_cand.exists() and os.path.abspath(str(dest_cand)) != src_abs:
                    existing_path = os.path.abspath(str(dest_cand))
                elif fn_low in user_map and os.path.abspath(user_map[fn_low]) != src_abs:
                    existing_path = os.path.abspath(user_map[fn_low])
                elif fn_low in sys_map:
                    existing_path = os.path.abspath(sys_map[fn_low])
                    is_sys = True

                if existing_path and os.path.isfile(existing_path):
                    identical = False
                    src_size_b = 0
                    ex_size_b = 0
                    try:
                        src_size_b = fp.stat().st_size
                        ex_size_b = Path(existing_path).stat().st_size
                        if src_size_b == ex_size_b:
                            identical = (self._sha256_file(fp) == self._sha256_file(Path(existing_path)))
                    except OSError:
                        pass
                    conflicts.append({
                        "src": src_abs,
                        "filename": fp.name,
                        "font_name": self._probe_font_display_name(fp),
                        "src_size": self._format_size(src_size_b),
                        "existing_path": existing_path,
                        "existing_size": self._format_size(ex_size_b),
                        "identical": identical,
                        "is_system_font": is_sys,
                    })
                else:
                    clean_files.append(src_abs)

            if not conflicts:
                plan = [{"src": p, "action": "install"} for p in clean_files]
                self._run_font_install_plan_sync(plan, dest_dir)
            else:
                self.fontInstallConflictPrompt.emit({
                    "dest_dir": str(dest_dir),
                    "clean_files": clean_files,
                    "conflicts": conflicts,
                    "total_count": len(font_files),
                })

        self._run_bg_task(_analyze_worker)

    def _register_windows_font(self, dest_path: Path):
        if not sys.platform.startswith("win"):
            return
        try:
            import winreg
            import ctypes
            key_path = r"Software\Microsoft\Windows NT\CurrentVersion\Fonts"
            label = f"{dest_path.stem} ({'OpenType' if dest_path.suffix.lower() == '.otf' else 'TrueType'})"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, label, 0, winreg.REG_SZ, str(dest_path))
            ctypes.windll.gdi32.AddFontResourceW(str(dest_path))
            ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001D, 0, 0, 0x0002, 1000, None)
        except Exception:
            pass

    def _run_font_install_plan_sync(self, plan_items: list, dest_dir: Path):
        dest_dir.mkdir(parents=True, exist_ok=True)
        cnt_new = 0
        cnt_rep = 0
        cnt_both = 0
        cnt_skip = 0
        cnt_err = 0

        for item in plan_items:
            if not isinstance(item, dict):
                continue
            src_s = str(item.get("src") or "")
            action = str(item.get("action") or "install")
            if action == "skip":
                cnt_skip += 1
                continue
            if not src_s or not os.path.isfile(src_s):
                continue
            fp = Path(src_s)
            try:
                if action == "keep_both":
                    target_dest = self._get_unique_path(dest_dir, fp.stem, fp.suffix)
                    shutil.copy2(str(fp), str(target_dest))
                    self._register_windows_font(target_dest)
                    cnt_both += 1
                else:
                    target_dest = dest_dir / fp.name
                    if os.path.abspath(str(fp)) != os.path.abspath(str(target_dest)):
                        shutil.copy2(str(fp), str(target_dest))
                    self._register_windows_font(target_dest)
                    if action == "replace":
                        cnt_rep += 1
                    else:
                        cnt_new += 1
            except Exception:
                cnt_err += 1

        total_installed = cnt_new + cnt_rep + cnt_both
        if total_installed > 0 and not sys.platform.startswith("win") and shutil.which("fc-cache"):
            try:
                subprocess.run(
                    ["fc-cache", "-f", str(dest_dir)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=30
                )
            except Exception:
                pass

        parts = []
        if cnt_new:
            parts.append(f"{cnt_new} new")
        if cnt_rep:
            parts.append(f"{cnt_rep} replaced")
        if cnt_both:
            parts.append(f"{cnt_both} kept as copy")
        if cnt_skip:
            parts.append(f"{cnt_skip} skipped")
        if cnt_err:
            parts.append(f"{cnt_err} failed")
        summary = ", ".join(parts) if parts else "No changes"
        self.toastMessage.emit(f"🔤 Fonts: {summary}")

    @Slot(list, str)
    def executeFontInstallPlan(self, plan_items: list, dest_dir_str: str):
        dest_dir = Path(os.path.expanduser(dest_dir_str.strip())) if dest_dir_str.strip() else Path(self.fontsInstallDir)
        self._run_bg_task(lambda: self._run_font_install_plan_sync(list(plan_items), dest_dir))

    @Slot(str, str, result=int)
    def installFontsToSystem(self, target_path_str: str, custom_dest_dir: str = "") -> int:
        self.prepareFontInstall(target_path_str, custom_dest_dir)
        return 0

    # ==========================================================================
    # 5. Default System File Manager Registration
    # ==========================================================================

    # ==========================================================================
    # 5. Session Persistence, Startup Location & Recursive Icon Gallery
    # ==========================================================================

    @Property(bool, notify=sessionConfigChanged)
    def restoreLastSession(self) -> bool:
        return bool(self.config_mgr.get("restore_last_session", True))

    @Slot(bool)
    def setRestoreLastSession(self, enabled: bool):
        self.config_mgr.set("restore_last_session", bool(enabled))
        if enabled:
            self._save_session_state()
        self.sessionConfigChanged.emit()

    @Property(str, notify=sessionConfigChanged)
    def startupPath(self) -> str:
        return str(self.config_mgr.get("startup_path", str(Path.home())))

    @Slot(str)
    def setStartupPath(self, path_str: str):
        if not path_str or not path_str.strip():
            return
        val = path_str.strip()
        if val not in ("favorites://", "recent://", "trash://", "mediahub://"):
            val = os.path.abspath(os.path.expanduser(val))
        self.config_mgr.set("startup_path", val)
        self.sessionConfigChanged.emit()

    @Property(list, notify=iconGalleryChanged)
    def iconGalleryItems(self) -> list:
        return self._icon_gallery_items

    def _on_icon_gallery_ready(self, items: list):
        self._icon_gallery_items = items
        self.iconGalleryChanged.emit()

    @Slot(result=list)
    def getIconSearchRoots(self) -> list:
        custom_dir = self.config_mgr.get("custom_icons_dir", "")
        candidates = []
        if BUNDLED_ICONS_DIR.is_dir():
            candidates.append(str(BUNDLED_ICONS_DIR))
        if custom_dir and os.path.isdir(custom_dir):
            candidates.append(custom_dir)
        candidates.extend([
            str(Path.home() / ".local" / "share" / "icons"),
            str(Path.home() / ".icons"),
            "/usr/share/pixmaps",
            "/usr/share/icons/hicolor",
            "/usr/share/icons",
        ])
        valid = []
        for c in candidates:
            if os.path.isdir(c) and c not in valid:
                valid.append(c)
        return valid

    @Slot(str, str)
    def scanIconsRecursively(self, root_dir: str = "", search_filter: str = ""):
        if root_dir and os.path.isdir(root_dir):
            self.config_mgr.set("custom_icons_dir", os.path.abspath(root_dir))
            roots = [os.path.abspath(root_dir)]
        else:
            roots = self.getIconSearchRoots()
        task = IconGalleryScannerTask(roots, search_filter, self.signals)
        self.thread_pool.start(task)

    @Property(bool, notify=defaultFmStateChanged)
    def isDefaultFileManager(self) -> bool:
        return is_default_file_manager()

    @Slot(result=bool)
    def setAsDefaultFileManager(self) -> bool:
        main_script = str(Path(__file__).resolve().parent.parent / "main.py")
        ok = install_desktop_and_set_default(main_script)
        self.defaultFmStateChanged.emit()
        if ok:
            self.toastMessage.emit("✔ Find is now registered as the Default File Manager")
        return ok

    def _lookup_dev_and_mount_in_proc(self, mount_or_dev: str) -> tuple:
        """Returns (device_path, mount_path) resolved from /proc/mounts."""
        target_s = str(mount_or_dev or "").strip()
        target_real = os.path.realpath(target_s) if target_s.startswith("/dev/") else ""
        try:
            with open("/proc/mounts", "r", encoding="utf-8") as f:
                for line in f:
                    parts = line.strip().split()
                    if len(parts) < 3:
                        continue
                    dev, raw_mount = parts[0], parts[1]
                    raw_bytes = re.sub(
                        rb'\\([0-7]{3})',
                        lambda m: bytes([int(m.group(1), 8)]),
                        raw_mount.encode("utf-8", errors="surrogateescape")
                    )
                    mp = raw_bytes.decode("utf-8", errors="replace")
                    if mp == target_s or dev == target_s:
                        return dev, mp
                    if target_real and dev.startswith("/dev/") and os.path.realpath(dev) == target_real:
                        return dev, mp
        except Exception:
            pass
        if target_s.startswith("/dev/"):
            return target_s, ""
        return "", target_s

    @Slot(str)
    @Slot(str, bool)
    def mountDrive(self, device_or_uri: str, open_after: bool = True):
        raw = str(device_or_uri or "").strip()
        if not raw:
            return
        target = raw[len("unmounted://"):] if raw.startswith("unmounted://") else raw

        def _mount_worker():
            mount_path = ""
            err_msg = ""
            try:
                if sys.platform.startswith("win"):
                    if target.startswith("win:"):
                        _, d_num, p_num = target.split(":", 2)
                        ps_cmd = (
                            f"Add-PartitionAccessPath -DiskNumber {int(d_num)} -PartitionNumber {int(p_num)} -AssignDriveLetter; "
                            f"(Get-Partition -DiskNumber {int(d_num)} -PartitionNumber {int(p_num)}).DriveLetter"
                        )
                        res = subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True, text=True, timeout=30.0)
                        if res.returncode == 0:
                            letter = res.stdout.strip().splitlines()[-1].strip().rstrip(":") if res.stdout.strip() else ""
                            if letter:
                                mount_path = f"{letter}:\\"
                        else:
                            err_msg = (res.stderr or res.stdout or "Windows mount failed").strip()
                else:
                    if not target.startswith("/dev/"):
                        self.toastMessage.emit(f"⚠️ Invalid device path: {target}")
                        return
                    if shutil.which("udisksctl"):
                        res = subprocess.run(
                            ["udisksctl", "mount", "-b", target],
                            capture_output=True,
                            text=True,
                            timeout=60.0
                        )
                        if res.returncode == 0:
                            m = re.search(r"Mounted\s+.+?\s+at\s+(.+?)\.?$", res.stdout.strip())
                            if m:
                                mount_path = m.group(1).strip()
                        else:
                            err_msg = (res.stderr or res.stdout or "").strip()
                    if not mount_path and shutil.which("gio") and "cancel" not in err_msg.lower() and "dismissed" not in err_msg.lower():
                        res = subprocess.run(
                            ["gio", "mount", "-d", target],
                            capture_output=True,
                            text=True,
                            timeout=60.0
                        )
                        if res.returncode == 0:
                            err_msg = ""
                        elif not err_msg:
                            err_msg = (res.stderr or res.stdout or "").strip()
                    if not mount_path:
                        _, resolved_mp = self._lookup_dev_and_mount_in_proc(target)
                        mount_path = resolved_mp
                    if not mount_path and "cancel" not in err_msg.lower() and "dismissed" not in err_msg.lower() and shutil.which("pkexec"):
                        safe_name = re.sub(r'[^a-zA-Z0-9._-]', '_', Path(target).name) or "drive"
                        fallback_mp = f"/mnt/{safe_name}"
                        res = subprocess.run(
                            ["pkexec", "sh", "-c", 'mkdir -p "$2" && mount "$1" "$2"', "--", target, fallback_mp],
                            capture_output=True,
                            text=True,
                            timeout=60.0
                        )
                        if res.returncode == 0:
                            mount_path = fallback_mp
                            err_msg = ""
                        elif not err_msg:
                            err_msg = (res.stderr or res.stdout or "Mount failed").strip()

                if mount_path and os.path.isdir(mount_path):
                    self._last_drives_ts = 0.0
                    self.sidebarUpdated.emit()
                    self.toastMessage.emit(f"💽 Mounted {Path(mount_path).name or mount_path}")
                    if open_after:
                        self.driveMountedNavigate.emit(mount_path)
                else:
                    self.toastMessage.emit(f"⚠️ Mount failed: {err_msg or 'Could not determine mount point'}")
            except Exception as e:
                self.toastMessage.emit(f"⚠️ Mount failed: {e}")

        QThreadPool.globalInstance().start(_mount_worker)

    @Slot(str)
    def unmountDrive(self, mount_or_dev: str):
        if not mount_or_dev or mount_or_dev == "/" or mount_or_dev.startswith("unmounted://"):
            return

        dev_path, mount_path = self._lookup_dev_and_mount_in_proc(mount_or_dev) if not sys.platform.startswith("win") else ("", mount_or_dev)
        if mount_path and mount_path != "/":
            cur_abs = os.path.abspath(str(self._current_path))
            mp_abs = os.path.abspath(mount_path)
            if cur_abs == mp_abs or cur_abs.startswith(mp_abs.rstrip(os.sep) + os.sep):
                self.driveMountedNavigate.emit(str(Path.home()))

        def _unmount_worker():
            try:
                if sys.platform.startswith("win"):
                    drive_letter = mount_or_dev.rstrip(":\\/").upper()
                    ps_cmd = f"(New-Object -ComObject Shell.Application).Namespace(17).ParseName('{drive_letter}:').InvokeVerb('Eject')"
                    res = subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True, text=True, timeout=15.0)
                else:
                    res = None
                    if dev_path and shutil.which("udisksctl"):
                        res = subprocess.run(["udisksctl", "unmount", "-b", dev_path], capture_output=True, text=True, timeout=15.0)
                    if (res is None or res.returncode != 0) and shutil.which("gio"):
                        gio_target = mount_path or dev_path or mount_or_dev
                        res = subprocess.run(["gio", "mount", "-u", gio_target], capture_output=True, text=True, timeout=15.0)
                    if (res is None or res.returncode != 0) and shutil.which("pkexec"):
                        um_target = mount_path or dev_path or mount_or_dev
                        res = subprocess.run(["pkexec", "umount", um_target], capture_output=True, text=True, timeout=30.0)
                    elif res is None:
                        um_target = mount_path or dev_path or mount_or_dev
                        res = subprocess.run(["umount", um_target], capture_output=True, text=True, timeout=10.0)

                if res.returncode == 0:
                    disp = Path(mount_path or dev_path or mount_or_dev).name or mount_or_dev
                    self.toastMessage.emit(f"⏏ Safely unmounted {disp}")
                    self._last_drives_ts = 0.0
                    self.sidebarUpdated.emit()
                else:
                    err = (res.stderr or res.stdout or "Unmount failed").strip()
                    self.toastMessage.emit(f"⚠️ Unmount error: {err}")
            except Exception as e:
                self.toastMessage.emit(f"⚠️ Unmount failed: {e}")

        QThreadPool.globalInstance().start(_unmount_worker)

    @Slot(result=list)
    def getDrives(self):
        now = time.time()
        if self._cached_drives and (now - self._last_drives_ts) < 5.0:
            hidden = set(self.config_mgr.get("hidden_sidebar_paths", []))
            return [d for d in self._cached_drives if d["path"] not in hidden and d.get("device", "") not in hidden]

        hidden = set(self.config_mgr.get("hidden_sidebar_paths", []))
        drives = []

        if sys.platform.startswith("win"):
            try:
                import ctypes
                bitmask = ctypes.windll.kernel32.GetLogicalDrives()
                for i in range(26):
                    if not (bitmask & (1 << i)):
                        continue
                    letter = chr(ord("A") + i)
                    root = f"{letter}:\\"
                    d_type = ctypes.windll.kernel32.GetDriveTypeW(root)
                    if d_type not in (2, 3, 4, 5):
                        continue
                    label_buf = ctypes.create_unicode_buffer(261)
                    ctypes.windll.kernel32.GetVolumeInformationW(root, label_buf, 261, None, None, None, None, 0)
                    label = label_buf.value.strip()
                    name = f"{label} ({letter}:)" if label else f"Local Disk ({letter}:)"
                    usage_text = ""
                    usage_ratio = 0.0
                    try:
                        usage = shutil.disk_usage(root)
                        if usage.total > 0:
                            usage_ratio = round(min(1.0, max(0.0, usage.used / usage.total)), 3)
                            usage_text = f"{self._format_size(usage.used).replace(' ', '')}/{self._format_size(usage.total).replace(' ', '')}"
                    except Exception:
                        pass
                    drives.append({
                        "name": name,
                        "path": root,
                        "device": f"{letter}:",
                        "mounted": True,
                        "removable": (d_type == 2),
                        "total": usage_text,
                        "usage_text": usage_text,
                        "usage_ratio": usage_ratio,
                        "icon": "🔌" if d_type == 2 else ("🌐" if d_type == 4 else "💽")
                    })
                ps_q = (
                    "Get-Partition | Where-Object { -not $_.DriveLetter -and $_.Size -gt 1073741824 -and $_.Type -eq 'Basic' } "
                    "| Select-Object DiskNumber,PartitionNumber,Size | ConvertTo-Json -Compress"
                )
                res = subprocess.run(["powershell", "-NoProfile", "-Command", ps_q], capture_output=True, text=True, timeout=3.0)
                if res.returncode == 0 and res.stdout.strip():
                    raw_j = json.loads(res.stdout.strip())
                    if isinstance(raw_j, dict):
                        raw_j = [raw_j]
                    for part in raw_j:
                        dn = part.get("DiskNumber")
                        pn = part.get("PartitionNumber")
                        sz = int(part.get("Size") or 0)
                        sz_s = self._format_size(sz).replace(" ", "")
                        drives.append({
                            "name": f"Disk {dn} Part {pn}",
                            "path": f"unmounted://win:{dn}:{pn}",
                            "device": f"win:{dn}:{pn}",
                            "mounted": False,
                            "removable": False,
                            "total": f"Unmounted • {sz_s}",
                            "usage_text": f"Unmounted • {sz_s}",
                            "usage_ratio": -1.0,
                            "icon": "💽"
                        })
            except Exception:
                pass
            self._cached_drives = drives
            self._last_drives_ts = now
            return [d for d in drives if d["path"] not in hidden and d.get("device", "") not in hidden]

        seen_mounts = set()
        mounted_dev_realpaths = {}
        ignored_fs = {
            "tmpfs", "devtmpfs", "squashfs", "overlay", "proc", "sysfs", "efivarfs",
            "securityfs", "cgroup", "cgroup2", "pstore", "bpf", "autofs", "ramfs",
            "debugfs", "tracefs", "configfs", "fusectl", "mqueue", "hugetlbfs", "nsfs"
        }

        try:
            with open("/proc/mounts", "r", encoding="utf-8") as f:
                for line in f:
                    parts = line.strip().split()
                    if len(parts) >= 3:
                        device, raw_mount, fstype = parts[0], parts[1], parts[2]
                        raw_bytes = re.sub(
                            rb'\\([0-7]{3})',
                            lambda m: bytes([int(m.group(1), 8)]),
                            raw_mount.encode("utf-8", errors="surrogateescape")
                        )
                        mount = raw_bytes.decode("utf-8", errors="replace")

                        if fstype in ignored_fs:
                            continue
                        if device.startswith("/dev/"):
                            mounted_dev_realpaths[os.path.realpath(device)] = mount
                        is_valid_dev = (
                            device.startswith("/dev/")
                            or fstype in ("cifs", "smb3", "nfs", "nfs4", "sshfs", "fuse.sshfs", "fuse.rclone", "jmtpfs", "simple-mtpfs")
                            or mount.startswith(("/run/media/", "/media/", "/mnt/"))
                        )
                        if not is_valid_dev or mount in seen_mounts:
                            continue

                        is_target = (
                            mount == "/" or
                            mount.startswith("/run/media") or
                            mount.startswith("/media") or
                            mount.startswith("/mnt") or
                            "/gvfs/" in mount
                        )

                        if is_target:
                            seen_mounts.add(mount)
                            name = "Root System" if mount == "/" else Path(mount).name
                            usage_text = ""
                            usage_ratio = 0.0
                            try:
                                usage = shutil.disk_usage(mount)
                                if usage.total > 0:
                                    usage_ratio = round(min(1.0, max(0.0, usage.used / usage.total)), 3)
                                    used_s = self._format_size(usage.used).replace(" ", "")
                                    tot_s = self._format_size(usage.total).replace(" ", "")
                                    usage_text = f"{used_s}/{tot_s}"
                            except Exception:
                                pass
                            drives.append({
                                "name": name,
                                "path": mount,
                                "device": device,
                                "fstype": fstype,
                                "mounted": True,
                                "removable": False,
                                "total": usage_text,
                                "usage_text": usage_text,
                                "usage_ratio": usage_ratio,
                                "icon": "🌐" if fstype in ("cifs", "smb3", "nfs", "nfs4", "sshfs", "fuse.sshfs") else ("💾" if "nvme" in device else "💽")
                            })
        except Exception:
            pass

        # Discover unmounted partitions & USB drives via lsblk (and enrich mounted drives)
        mountable_fs = {
            "ntfs", "ntfs3", "vfat", "exfat", "ext2", "ext3", "ext4",
            "btrfs", "xfs", "f2fs", "udf", "iso9660", "hfsplus", "apfs"
        }
        drives_by_dev = {
            os.path.realpath(d["device"]): d
            for d in drives
            if d.get("device", "").startswith("/dev/")
        }
        if shutil.which("lsblk"):
            try:
                res = subprocess.run(
                    ["lsblk", "-J", "-b", "-o", "NAME,KNAME,PATH,TYPE,FSTYPE,LABEL,PARTLABEL,SIZE,MOUNTPOINT,MOUNTPOINTS,RM,HOTPLUG,TRAN,MODEL,UUID"],
                    capture_output=True,
                    text=True,
                    timeout=2.0
                )
                if res.returncode == 0 and res.stdout.strip():
                    blk_data = json.loads(res.stdout)
                    seen_unmounted = set()

                    def _walk_blk(nodes: list, parent_rm: bool = False, parent_tran: str = "", parent_model: str = ""):
                        for node in (nodes or []):
                            n_type = str(node.get("type") or "").lower()
                            n_rm = bool(node.get("rm") or node.get("hotplug") or parent_rm)
                            n_tran = str(node.get("tran") or parent_tran or "").lower()
                            n_model = str(node.get("model") or parent_model or "").strip()
                            is_rem = bool(n_rm or n_tran == "usb")
                            children = node.get("children") or []
                            dev_path = str(node.get("path") or "")
                            fstype = str(node.get("fstype") or "").lower()
                            label = str(node.get("label") or "").strip()
                            partlabel = str(node.get("partlabel") or "").strip()
                            size_b = int(node.get("size") or 0) if node.get("size") is not None else 0

                            if dev_path and fstype in mountable_fs:
                                real_dev = os.path.realpath(dev_path)
                                mp_single = str(node.get("mountpoint") or "").strip()
                                mp_list = [str(m).strip() for m in (node.get("mountpoints") or []) if m]
                                is_mounted = bool(mp_single or mp_list or (real_dev in mounted_dev_realpaths))

                                if is_mounted:
                                    existing_d = drives_by_dev.get(real_dev)
                                    if existing_d is not None:
                                        existing_d["removable"] = is_rem
                                        existing_d["fstype"] = fstype
                                        if label:
                                            existing_d["label"] = label
                                        if is_rem and existing_d.get("icon") != "🌐":
                                            existing_d["icon"] = "🔌"
                                elif real_dev not in seen_unmounted and not (n_type == "disk" and children):
                                    # Hide internal EFI / MSR / tiny unnamed Windows recovery partitions
                                    pl_low = partlabel.lower()
                                    is_sys_clutter = (
                                        not is_rem
                                        and (
                                            any(k in pl_low for k in ("efi", "microsoft reserved", "recovery", "bios boot"))
                                            or (size_b < int(1.5 * 1024**3) and fstype in ("vfat", "ntfs") and not label)
                                        )
                                    )
                                    if not is_sys_clutter:
                                        seen_unmounted.add(real_dev)
                                        size_s = self._format_size(size_b).replace(" ", "") if size_b > 0 else ""
                                        if label:
                                            disp_name = label
                                        elif partlabel and pl_low != "basic data partition":
                                            disp_name = partlabel
                                        elif n_type == "disk" and n_model:
                                            disp_name = n_model
                                        else:
                                            disp_name = f"{size_s} {fstype.upper()}".strip() if size_s else Path(dev_path).name
                                        u_text = f"Unmounted • {size_s}" if size_s else "Unmounted"
                                        drives.append({
                                            "name": disp_name,
                                            "path": f"unmounted://{dev_path}",
                                            "device": dev_path,
                                            "fstype": fstype,
                                            "label": label,
                                            "mounted": False,
                                            "removable": is_rem,
                                            "total": u_text,
                                            "usage_text": u_text,
                                            "usage_ratio": -1.0,
                                            "icon": "🔌" if is_rem else "💽"
                                        })

                            if children:
                                _walk_blk(children, n_rm, n_tran, n_model)

                    _walk_blk(blk_data.get("blockdevices") or [])
            except Exception:
                pass

        self._cached_drives = drives
        self._last_drives_ts = now
        return [d for d in drives if d["path"] not in hidden and d.get("device", "") not in hidden]

    def _load_disk_usage_cache(self) -> dict:
        if hasattr(self, "_disk_usage_cache_file") and self._disk_usage_cache_file.exists():
            try:
                with open(self._disk_usage_cache_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        return data
            except Exception:
                pass
        return {}

    def _save_disk_usage_cache(self):
        if hasattr(self, "_disk_usage_cache_file"):
            self.config_mgr._atomic_write_json(self._disk_usage_cache_file, self._disk_usage_state, indent=2)

    def _trigger_smart_disk_usage_check(self):
        """
        Runs every 10 seconds in background:
        - Checks top-level directory mtimes on each mounted drive.
        - If a directory mtime changed, computes smart delta or refreshes usage;
        - Every 60 seconds, verifies exact numbers from the OS (shutil.disk_usage) and saves to disk_usage_cache.json.
        """
        def _smart_disk_worker():
            now_t = time.time()
            changed_any = False
            cache_dirty = False
            drives_snapshot = list(self._cached_drives) if self._cached_drives else []

            for d in drives_snapshot:
                if not d.get("mounted", True):
                    continue
                mount = d.get("path", "")
                if not mount or mount.startswith("unmounted://") or not os.path.isdir(mount):
                    continue
                rec = self._disk_usage_state.get(mount, {})
                last_sys_sync = float(rec.get("last_sys_sync", 0.0) or 0.0)
                saved_dir_mtimes = dict(rec.get("dir_mtimes", {}) or {})
                cur_dir_mtimes = {}
                changed_dirs = []

                try:
                    root_st = os.stat(mount)
                    cur_dir_mtimes["__root__"] = round(root_st.st_mtime, 2)
                    if saved_dir_mtimes.get("__root__") != cur_dir_mtimes["__root__"]:
                        changed_dirs.append(mount)
                    with os.scandir(mount) as it:
                        for entry in it:
                            if entry.is_dir(follow_symlinks=False) and not entry.name.startswith("."):
                                try:
                                    st = entry.stat(follow_symlinks=False)
                                    mt = round(st.st_mtime, 2)
                                    cur_dir_mtimes[entry.name] = mt
                                    if saved_dir_mtimes.get(entry.name) != mt:
                                        changed_dirs.append(entry.path)
                                except OSError:
                                    pass
                except OSError:
                    continue

                need_os_verify = (now_t - last_sys_sync) >= 60.0 or not rec.get("total_bytes")

                if changed_dirs or need_os_verify:
                    try:
                        usage = shutil.disk_usage(mount)
                        if usage.total > 0:
                            ratio = round(min(1.0, max(0.0, usage.used / usage.total)), 3)
                            used_s = self._format_size(usage.used).replace(" ", "")
                            tot_s = self._format_size(usage.total).replace(" ", "")
                            u_text = f"{used_s}/{tot_s}"

                            if d.get("usage_text") != u_text or d.get("usage_ratio") != ratio:
                                d["usage_text"] = u_text
                                d["total"] = u_text
                                d["usage_ratio"] = ratio
                                changed_any = True

                            self._disk_usage_state[mount] = {
                                "used_bytes": int(usage.used),
                                "total_bytes": int(usage.total),
                                "free_bytes": int(usage.free),
                                "usage_text": u_text,
                                "usage_ratio": ratio,
                                "dir_mtimes": cur_dir_mtimes,
                                "last_changed_dirs": [os.path.basename(p) for p in changed_dirs[:5]],
                                "last_sys_sync": round(now_t, 2),
                                "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                            }
                            cache_dirty = True
                    except Exception:
                        pass

            if cache_dirty:
                self._save_disk_usage_cache()
            if changed_any:
                self.sidebarUpdated.emit()

        self._run_bg_task(_smart_disk_worker)
