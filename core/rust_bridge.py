"""
Single import boundary between Find's Python/PySide6 layer and the Rust engine (`find_core`).

Honors `FIND_DISABLE_RUST=1` so the pure-Python fallback can always run for A/B
benchmarking, parity checks, and debugging.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parent.parent
BUNDLED_ICONS_DIR = str(_REPO_ROOT / "icons")
_DISABLE_RUST = os.environ.get("FIND_DISABLE_RUST", "").strip() == "1"

_fc: Any = None
HAS_RUST_CORE = False

if not _DISABLE_RUST:
    try:
        from core import find_core as _fc  # type: ignore

        HAS_RUST_CORE = True
        try:
            _fc.init_icon_resolver(BUNDLED_ICONS_DIR)
        except Exception:
            pass
    except Exception:
        _fc = None
        HAS_RUST_CORE = False


def get_rust_version() -> str:
    if not HAS_RUST_CORE:
        return ""
    try:
        return str(_fc.version())
    except Exception:
        return ""


def get_rust_daemon_binary() -> Path | None:
    """Returns the native Rust `find-media-daemon` binary path when enabled & executable."""
    if _DISABLE_RUST:
        return None
    candidates = [
        Path(__file__).resolve().parent / "find-media-daemon",
    ]
    if getattr(os.sys, "frozen", False):
        exe_dir = Path(os.sys.executable).resolve().parent
        candidates.insert(0, exe_dir / "find-media-daemon")
        candidates.insert(1, exe_dir / "core" / "find-media-daemon")
    for cand in candidates:
        if cand.is_file() and os.access(cand, os.X_OK):
            return cand
    return None


# --- P1: Compact Search Index ---
def create_search_index(cache_dir: str):
    if not HAS_RUST_CORE:
        return None
    return _fc.PySearchIndex(str(cache_dir))


# --- P2: Directory Scan, Parsers, Sorting & Disk Analyzers ---
def scan_directory(**kwargs) -> list[dict[str, Any]]:
    return _fc.scan_directory(**kwargs)


def parse_episode_info(filename: str) -> tuple[str | None, float | None]:
    return _fc.parse_episode_info(filename)


def parse_chapter_info(filename: str) -> tuple[str, tuple[float, float]]:
    return _fc.parse_chapter_info(filename)


def format_manga_display_title(filename: str, fallback_idx: int = 0) -> str:
    return _fc.format_manga_display_title(filename, int(fallback_idx))


def sort_entry_indices(
    names: list[str],
    is_dirs: list[bool],
    raw_sizes: list[int],
    raw_mods: list[float],
    raw_createds: list[float],
    is_pinned: list[bool],
    ep_sorts: list[float | None],
    sort_by: str,
    sort_ascending: bool,
    is_series_lib: bool = False,
    has_manual_override: bool = False,
    ep_rev: bool = False,
) -> list[int]:
    return _fc.sort_entry_indices(
        names,
        is_dirs,
        [int(max(0, x)) for x in raw_sizes],
        [float(x) for x in raw_mods],
        [float(x) for x in raw_createds],
        [bool(x) for x in is_pinned],
        [None if x is None else float(x) for x in ep_sorts],
        str(sort_by),
        bool(sort_ascending),
        bool(is_series_lib),
        bool(has_manual_override),
        bool(ep_rev),
    )


def set_folder_size_token(token: int) -> None:
    if HAS_RUST_CORE:
        _fc.set_folder_size_token(int(token))


def calc_folder_size(dir_path: str, token: int = 0, deadline_ms: int = 2500, max_files: int = 60000) -> int | None:
    return _fc.calc_folder_size(str(dir_path), int(token), int(deadline_ms), int(max_files))


def calc_multi_selection_size(paths: list[str]) -> tuple[int, int, int]:
    return _fc.calc_multi_selection_size([str(p) for p in paths])


def calc_trash_size(trash_dirs: list[str]) -> tuple[int, int]:
    return _fc.calc_trash_size([str(d) for d in trash_dirs])


def analyze_storage(
    target_dir: str,
    show_hidden: bool,
    thumbs_dir: str,
    custom_ext_icons: dict[str, str],
    cached_folder_sizes: dict[str, int],
) -> tuple[list[dict[str, Any]], int, list[tuple[str, int]]]:
    return _fc.analyze_storage(
        str(target_dir),
        bool(show_hidden),
        BUNDLED_ICONS_DIR,
        str(thumbs_dir),
        {str(k): str(v) for k, v in (custom_ext_icons or {}).items()},
        {str(k): int(max(0, v)) for k, v in (cached_folder_sizes or {}).items()},
    )


def scan_recent_files(roots_with_depth: list[tuple[str, int]], show_hidden: bool, max_keep: int = 200) -> list[dict[str, Any]]:
    return _fc.scan_recent_files([(str(p), int(d)) for p, d in roots_with_depth], bool(show_hidden), int(max_keep))


def scan_icon_gallery(root_dirs: list[str], search_filter: str = "", max_icons: int = 600) -> list[dict[str, Any]]:
    return _fc.scan_icon_gallery([str(r) for r in root_dirs if r], str(search_filter or ""), int(max_icons))


# --- P3: Thumbnails, Rounded Posters, Folder Previews & Cache GC ---
def generate_single_thumbnail(file_path: str, cache_dir: str, save_to_cache: bool = True) -> str:
    return _fc.generate_single_thumbnail(str(file_path), str(cache_dir), bool(save_to_cache))


def get_existing_thumbnail(file_path: str, thumbs_dir: str) -> str:
    return _fc.get_existing_thumbnail(str(file_path), str(thumbs_dir))


def flush_thumb_manifest() -> None:
    if HAS_RUST_CORE:
        _fc.flush_thumb_manifest()


def save_rounded_poster(raw_bytes: bytes, dest_png: str, zoom_crop_pct: float = 0.035) -> None:
    _fc.save_rounded_poster(raw_bytes, str(dest_png), float(zoom_crop_pct))


def write_rounded_bgra_thumb(src_img_path: str, dest_bgra: str, target_w: int = 120, target_h: int = 68) -> bool:
    return bool(_fc.write_rounded_bgra_thumb(str(src_img_path), str(dest_bgra), int(target_w), int(target_h)))


def scan_folder_preview(folder_path: str, cache_dir: str, show_hidden: bool) -> list[dict[str, Any]]:
    return _fc.scan_folder_preview(str(folder_path), str(cache_dir), bool(show_hidden))


def get_cache_size_bytes(cache_dir: str) -> int:
    return int(_fc.get_cache_size_bytes(str(cache_dir)))


def clean_cache(cache_dir: str, max_cache_mb: float, visit_counts: dict[str, int], force_all: bool = False) -> tuple[int, int]:
    return _fc.clean_cache(
        str(cache_dir),
        float(max_cache_mb),
        {str(k): int(v) for k, v in (visit_counts or {}).items()},
        bool(force_all),
    )


# --- P5: Zero-Copy Transfer, Hashing, Native Archives & Media Match ---
def copy_path_with_progress(src: str, dst: str, progress_cb=None) -> int:
    return int(_fc.copy_path_with_progress(str(src), str(dst), progress_cb))


def hash_file_md5_sha256(path: str) -> tuple[str, str]:
    return _fc.hash_file_md5_sha256(str(path))


def create_archive(target_paths: list[str], dest_path: str, archive_format: str, level: int = 5) -> None:
    _fc.create_archive([str(p) for p in target_paths], str(dest_path), str(archive_format), int(level))


def extract_archive(archive_path: str, dest_dir: str) -> None:
    _fc.extract_archive(str(archive_path), str(dest_dir))


def inspect_archive(archive_path: str) -> dict[str, Any]:
    return _fc.inspect_archive(str(archive_path))


def parse_season_episode(filename: str) -> tuple[int | None, float | None, str]:
    return _fc.parse_season_episode(filename)


def trim_log_file_if_needed(log_path: str, max_bytes: int, trim_target_bytes: int) -> bool:
    return bool(_fc.trim_log_file_if_needed(str(log_path), int(max_bytes), int(trim_target_bytes)))


def scan_mediahub_recent_files(libs: list[tuple[str, str]], window_sec: float) -> list[dict[str, Any]]:
    return _fc.scan_mediahub_recent_files([(str(p), str(m)) for p, m in libs], float(window_sec))
