import json
import os
import time
import shutil
import threading
if os.name == "nt":
    import msvcrt
else:
    import fcntl
from pathlib import Path
from core import rust_bridge


class ConfigManager:
    DEFAULT_CONFIG = {
        "view_mode": "details",
        "grid_columns": 0,
        "grid_style": "floating",
        "sidebar_mode": "auto",
        "sort_by": "modified",
        "sort_ascending": False,
        "default_sort_migrated_v2": True,
        "max_cache_mb": 500,
        "scale_factor": 1.35,
        "scroll_speed_multiplier": 1.25,
        "keep_alive_in_background": True,
        "accent_color": "#0078d4",
        "recent_accent_colors": ["#0078d4", "#8b5cf6", "#10b981", "#f59e0b", "#ec4899"],
        "transparent_blur": False,
        "show_hidden": False,
        "swap_mouse_buttons": False,
        "auto_play_hdr": True,
        "mpv_auto_fullscreen": True,
        "recent_watched_folders": [],
        "daemon_autostart": True,
        "restore_last_session": True,
        "startup_path": str(Path.home()),
        "last_session": {
            "tabs": [],
            "active_index": 0
        },
        "custom_icons_dir": "",
        "jellyfin_enabled": True,
        "jellyfin_url": "http://localhost:8096",
        "jellyfin_token": "",
        "jellyfin_user_id": "",
        "jellyfin_stream_mode": False,
        "show_series_posters": True,
        "show_missing_airing_episodes": True,
        "media_hub_scale_factor": 1.35,
        "media_hub_transparent_blur": False,
        "media_hub_3d_cards": True,
        "media_hub_home_backdrop": True,
        "show_manga_in_media_hub": True,
        "anonymous_mode": False,
        "mal_username": "",
        "mal_client_id": "",
        "mal_access_token": "",
        "airing_links": {},
        "airing_local_eps": {},
        "airing_ignored_ids": [],
        "airing_custom_ids": [],
        "notification_settings": {
            "master_enabled": True,
            "os_notifications_enabled": True,
            "in_app_toasts_enabled": True,
            "toast_file_ops": True,
            "toast_archive_ops": True,
            "toast_jellyfin_sync": True,
            "toast_clipboard": True,
            "urgency": "normal",
            "display_timeout_ms": 6000,
            "airing_on_release": True,
            "airing_pre_reminder_enabled": False,
            "airing_pre_reminder_minutes": 30,
            "airing_unwatched_reminder_enabled": True,
            "airing_unwatched_reminder_hours": 12,
            "airing_content_show_poster": True,
            "airing_content_show_ep": True,
            "airing_content_show_progress": True,
            "airing_content_show_behind": True,
            "airing_title_template": "🎬 {title} — Episode {ep}",
            "airing_body_template": "{event_label}\nLocal Progress: {watched} eps ({status})",
            "disabled_anime_ids": []
        },
        "media_hub_rows": [
            {"id": "continue_watching", "title": "Continue Watching", "visible": True},
            {"id": "recently_added", "title": "New Episodes", "visible": True},
            {"id": "next_up", "title": "Next Up", "visible": True},
            {"id": "airing", "title": "Airing Weekly Tracker", "visible": True}
        ],
        "media_hub_hidden": {},
        "media_libraries": [],
        "movie_folders": [],
        "manga_custom_posters": {},
        "mpv_both_config": (
            "vo=gpu-next\n"
            "gpu-api=vulkan\n"
            "hwdec=nvdec-copy\n"
            "vd-lavc-threads=4\n"
            "swapchain-depth=2\n"
            "gpu-shader-cache-dir={shader_cache}\n"
            "volume-max=150\n"
            "profile=gpu-hq\n"
            "scale=ewa_lanczossharp\n"
            "cscale=ewa_lanczossharp\n"
            "sharpen=0.0\n"
            "cache=yes\n"
            "demuxer-max-bytes=150MiB\n"
            "demuxer-max-back-bytes=50MiB\n"
            "demuxer-readahead-secs=20\n"
            "osc=no\n"
            "osd-bar=no\n"
            "input-default-bindings=yes\n"
            "input-vo-keyboard=yes\n"
            "keep-open=yes\n"
            "save-position-on-quit=yes\n"
            "osd-on-seek=no\n"
            "slang=ar,ara,arabic\n"
            "alang=ja,jpn,jp,en,eng\n"
            "sub-auto=fuzzy\n"
            "sub-fonts-dir={fonts_dir}\n"
            "sub-font=Calibri\n"
            "sub-bold=yes\n"
            "sub-font-size=48\n"
            "sub-color=#FFFFFF\n"
            "sub-border-size=1.0\n"
            "sub-border-color=#000000\n"
            "sub-shadow-offset=1\n"
            "sub-shadow-color=#000000\n"
            "sub-margin-y=40\n"
            "stop-screensaver=no\n"
            "msg-level=all=error,osd/libass=v"
        ),
        "mpv_sdr_config": (
            "# SDR-only overrides (Any key placed here overrides 'Both')\n"
            "target-colorspace-hint=no"
        ),
        "mpv_hdr_config": (
            "gpu-api=vulkan\n"
            "hwdec=nvdec-copy\n"
            "hr-seek=no\n"
            "dither-depth=10\n"
            "dither=fruit\n"
            "temporal-dither=no\n"
            "target-colorspace-hint=yes\n"
            "target-colorspace-hint-mode=target\n"
            "target-peak=1000\n"
            "target-contrast=inf\n"
            "tone-mapping=clip\n"
            "hdr-compute-peak=no\n"
            "gamut-mapping-mode=clip\n"
            "inverse-tone-mapping=no\n"
            "allow-delayed-peak-detect=no\n"
            "\n"
            "#sub\n"
            "sub-color=0.68/0.68/0.68/1.0"
        ),
        "hidden_sidebar_paths": [],
        "folder_views": {},
        "subfolder_cascade_views": {},
        "folder_visit_counts": {},
        "pinned_items": {},
        "favorites": [],
        "saved_desktop_apps": [],
        "custom_automations": [],
        "custom_open_rules": {
            "groups": {},
            "extensions": {}
        },
        "custom_extension_icons": {},
        "use_app_icon_fallback": True,
        "fonts_install_dir": str(Path.home() / ".local" / "share" / "fonts"),
        "custom_quick_access": [
            {"name": "Media Hub", "path": "mediahub://", "icon": "🎬", "visible": True},
            {"name": "Favorites", "path": "favorites://", "icon": "⭐", "visible": True},
            {"name": "Recently Added", "path": "recent://", "icon": "🕒", "visible": True},
            {"name": "Home", "path": str(Path.home()), "icon": "🏠", "visible": True},
            {"name": "Desktop", "path": str(Path.home() / "Desktop"), "icon": "🖥️", "visible": True},
            {"name": "Documents", "path": str(Path.home() / "Documents"), "icon": "📄", "visible": True},
            {"name": "Downloads", "path": str(Path.home() / "Downloads"), "icon": "📥", "visible": True},
            {"name": "Pictures", "path": str(Path.home() / "Pictures"), "icon": "🖼️", "visible": True},
            {"name": "Videos", "path": str(Path.home() / "Videos"), "icon": "🎬", "visible": True},
            {"name": "Music", "path": str(Path.home() / "Music"), "icon": "🎵", "visible": True},
            {"name": "Trash", "path": "trash://", "icon": "🗑️", "visible": True},
        ],
        "default_type_icons": {
            "folder": "📁",
            "file": "📄",
            "py": "🐍",
            "rs": "🦀",
            "json": "📋",
            "image": "🖼️",
            "video": "🎬",
            "audio": "🎵",
            "archive": "📦"
        }
    }

    def __init__(self):
        xdg_config = os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))
        xdg_cache = os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache"))

        self.config_dir = Path(xdg_config) / "find"
        self.config_file = self.config_dir / "config.json"
        self.progress_file = self.config_dir / "media_progress.json"
        self.hdr_cache_file = self.config_dir / "hdr_cache.json"
        self.cache_dir = Path(xdg_cache) / "find"
        self._progress = self._load_progress()
        self._hdr_cache = self._load_hdr_cache()

        self._lock = threading.RLock()
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._config = self._load()
        if not self._config.get("default_sort_migrated_v2", False):
            if self._config.get("sort_by", "name") == "name" and self._config.get("sort_ascending", True) is True:
                self._config["sort_by"] = "modified"
                self._config["sort_ascending"] = False
            self._config["default_sort_migrated_v2"] = True
            self.save()
        if not self._config.get("mpv_vram_opt_v1", False):
            changed_mpv = False
            both_cfg = str(self._config.get("mpv_both_config", "") or "")
            if both_cfg:
                repls = [
                    ("demuxer-max-bytes=1024MiB", "demuxer-max-bytes=150MiB"),
                    ("demuxer-max-back-bytes=256MiB", "demuxer-max-back-bytes=50MiB"),
                    ("demuxer-readahead-secs=60", "demuxer-readahead-secs=20"),
                    ("swapchain-depth=3", "swapchain-depth=2"),
                    ("vd-lavc-threads=0", "vd-lavc-threads=4"),
                    ("hwdec=auto-safe", "hwdec=nvdec-copy"),
                ]
                new_both = both_cfg
                for old_s, new_s in repls:
                    new_both = new_both.replace(old_s, new_s)
                if new_both != both_cfg:
                    self._config["mpv_both_config"] = new_both
                    changed_mpv = True
            hdr_cfg = str(self._config.get("mpv_hdr_config", "") or "")
            if hdr_cfg:
                lines_out = []
                in_profile = False
                for ln in hdr_cfg.splitlines():
                    s = ln.strip()
                    if s.startswith("["):
                        in_profile = True
                    if not in_profile and s.startswith(("profile-cond=", "profile_cond=")):
                        changed_mpv = True
                        continue
                    lines_out.append(ln.replace("hwdec=auto-safe", "hwdec=nvdec-copy"))
                new_hdr = "\n".join(lines_out)
                if new_hdr != hdr_cfg:
                    self._config["mpv_hdr_config"] = new_hdr
                    changed_mpv = True
            self._config["mpv_vram_opt_v1"] = True
            self.save()

    def _atomic_write_json(self, target_file: Path, data_snapshot: dict, indent=2, secure_perms: bool = False):
        lock_path = target_file.with_suffix(target_file.suffix + ".lock")
        tmp_path = target_file.with_suffix(f".tmp.{os.getpid()}.{threading.get_ident()}")
        try:
            with open(lock_path, "w", encoding="utf-8") as lf:
                # القفل
                if os.name == "nt":
                    lf.seek(0)
                    msvcrt.locking(lf.fileno(), msvcrt.LK_LOCK, 1)
                else:
                    fcntl.flock(lf, fcntl.LOCK_EX)
                try:
                    with open(tmp_path, "w", encoding="utf-8") as f:
                        json.dump(data_snapshot, f, indent=indent)
                        f.flush()
                        os.fsync(f.fileno())
                    if secure_perms:
                        try:
                            os.chmod(tmp_path, 0o600)
                        except OSError:
                            pass
                    os.replace(tmp_path, target_file)
                finally:
                    if os.name == "nt":
                        try:
                            lf.seek(0)
                            msvcrt.locking(lf.fileno(), msvcrt.LK_UNLCK, 1)
                        except OSError:
                            pass
                    else:
                        fcntl.flock(lf, fcntl.LOCK_UN)
        except Exception:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

    def _load(self):
        if self.config_file.exists():
            try:
                with open(self.config_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        return {**self.DEFAULT_CONFIG, **data}
            except Exception:
                # Preserve corrupted config file as backup instead of silently overwriting it!
                try:
                    bak = self.config_file.with_suffix(f".corrupt.{int(time.time())}.bak")
                    shutil.copy2(self.config_file, bak)
                except Exception:
                    pass
        return dict(self.DEFAULT_CONFIG)

    def save(self):
        with self._lock:
            snapshot = dict(self._config)
        self._atomic_write_json(self.config_file, snapshot, indent=2, secure_perms=True)

    def get(self, key, default=None):
        with self._lock:
            return self._config.get(key, default)

    def set(self, key, value):
        lock_path = self.config_file.with_suffix(self.config_file.suffix + ".lock")
        with self._lock:
            try:
                with open(lock_path, "w", encoding="utf-8") as lf:
                    if os.name != "nt":
                        fcntl.flock(lf, fcntl.LOCK_EX)
                    try:
                        if self.config_file.exists():
                            try:
                                with open(self.config_file, "r", encoding="utf-8") as f:
                                    disk_data = json.load(f)
                                    if isinstance(disk_data, dict):
                                        self._config.update(disk_data)
                            except Exception:
                                pass
                        self._config[key] = value
                        snapshot = dict(self._config)
                        tmp_path = self.config_file.with_suffix(f".tmp.{os.getpid()}.{threading.get_ident()}")
                        with open(tmp_path, "w", encoding="utf-8") as wf:
                            json.dump(snapshot, wf, indent=2)
                            wf.flush()
                            os.fsync(wf.fileno())
                        try:
                            os.chmod(tmp_path, 0o600)
                        except OSError:
                            pass
                        os.replace(tmp_path, self.config_file)
                    finally:
                        if os.name != "nt":
                            fcntl.flock(lf, fcntl.LOCK_UN)
            except Exception:
                pass

    def _load_progress(self):
        if self.progress_file.exists():
            try:
                with open(self.progress_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        return data
            except Exception:
                pass
        return {}

    def save_progress(self):
        with self._lock:
            if self.progress_file.exists():
                try:
                    with open(self.progress_file, "r", encoding="utf-8") as f:
                        disk_prog = json.load(f)
                        if isinstance(disk_prog, dict):
                            for k, v in disk_prog.items():
                                if k not in self._progress or (
                                    isinstance(v, dict) and isinstance(self._progress.get(k), dict) and
                                    float(v.get("updated_at", 0.0)) > float(self._progress[k].get("updated_at", 0.0))
                                ):
                                    self._progress[k] = v
                except Exception:
                    pass
            snapshot = dict(self._progress)
        self._atomic_write_json(self.progress_file, snapshot, indent=2)

    def _load_hdr_cache(self):
        if hasattr(self, "hdr_cache_file") and self.hdr_cache_file.exists():
            try:
                with open(self.hdr_cache_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        return data
            except Exception:
                pass
        return {}

    def save_hdr_cache(self):
        with self._lock:
            snapshot = dict(self._hdr_cache)
        self._atomic_write_json(self.hdr_cache_file, snapshot, indent=None)

    def get_cached_hdr(self, file_path: str, mtime: float):
        with self._lock:
            entry = self._hdr_cache.get(file_path)
            if isinstance(entry, dict) and entry.get("mtime") == mtime:
                return entry.get("is_hdr")
        return None

    def set_cached_hdr(self, file_path: str, mtime: float, is_hdr: bool, flush: bool = True):
        with self._lock:
            self._hdr_cache[file_path] = {"mtime": mtime, "is_hdr": bool(is_hdr)}
        if flush:
            self.save_hdr_cache()

    def reload_progress_from_disk(self):
        self._progress = self._load_progress()

    def get_media_progress(self, file_path: str) -> dict:
        default_entry = {"position": 0.0, "duration": 0.0, "progress": 0.0, "watched": False, "ext_sub": "", "updated_at": 0.0}
        saved = self._progress.get(file_path)
        if isinstance(saved, dict):
            return {**default_entry, **saved}
        return default_entry

    def set_media_progress(self, file_path: str, position: float, duration: float, watched: bool = None, ext_sub: str = None, updated_at: float = None, save: bool = True):
        import time as _time
        prev = self.get_media_progress(file_path)
        prog = 0.0
        if duration > 0:
            prog = min(1.0, max(0.0, position / duration))
        if watched is None:
            watched = prog >= 0.90
        elif watched and prog < 0.90:
            prog = 1.0
        sub_to_save = ext_sub if ext_sub is not None else prev.get("ext_sub", "")
        ts_val = float(updated_at) if updated_at is not None else _time.time()
        self._progress[file_path] = {
            "position": round(float(position), 2),
            "duration": round(float(duration), 2),
            "progress": round(float(prog), 4),
            "watched": bool(watched),
            "ext_sub": str(sub_to_save or ""),
            "updated_at": round(ts_val, 2)
        }
        if save:
            self.save_progress()
        return self._progress[file_path]

    def set_media_external_sub(self, file_path: str, ext_sub_path: str):
        if not file_path:
            return
        prev = self.get_media_progress(file_path)
        if prev.get("ext_sub", "") != ext_sub_path:
            prev["ext_sub"] = str(ext_sub_path)
            self._progress[file_path] = prev
            self.save_progress()

    def get_manga_custom_poster(self, folder_path: str) -> str:
        if not folder_path:
            return ""
        norm = os.path.abspath(folder_path)
        posters = self.get("manga_custom_posters", {}) or {}
        cand = str(posters.get(norm) or posters.get(folder_path) or "")
        return cand if (cand and os.path.isfile(cand)) else ""

    def set_manga_custom_poster(self, folder_path: str, poster_path: str):
        if not folder_path:
            return
        norm = os.path.abspath(folder_path)
        posters = dict(self.get("manga_custom_posters", {}) or {})
        posters[norm] = os.path.abspath(poster_path) if poster_path else ""
        if not posters[norm]:
            posters.pop(norm, None)
        self.set("manga_custom_posters", posters)

    def clear_manga_custom_poster(self, folder_path: str) -> str:
        if not folder_path:
            return ""
        norm = os.path.abspath(folder_path)
        posters = dict(self.get("manga_custom_posters", {}) or {})
        old = posters.pop(norm, "")
        if folder_path != norm:
            old = old or posters.pop(folder_path, "")
        self.set("manga_custom_posters", posters)
        return str(old or "")

    def get_pinned_in_folder(self, folder_path: str) -> list:
        if not folder_path:
            return []
        norm_dir = os.path.abspath(folder_path)
        pinned_map = self.get("pinned_items", {}) or {}
        raw = pinned_map.get(norm_dir, [])
        return [os.path.abspath(p) for p in raw if p]

    def is_item_pinned(self, item_path: str) -> bool:
        if not item_path:
            return False
        norm_item = os.path.abspath(item_path)
        parent_dir = os.path.dirname(norm_item)
        return norm_item in self.get_pinned_in_folder(parent_dir)

    def toggle_pin_item(self, item_path: str) -> bool:
        if not item_path:
            return False
        norm_item = os.path.abspath(item_path)
        parent_dir = os.path.dirname(norm_item)
        pinned_map = dict(self.get("pinned_items", {}) or {})
        cur_list = [os.path.abspath(p) for p in (pinned_map.get(parent_dir, []) or []) if p]
        if norm_item in cur_list:
            cur_list = [p for p in cur_list if p != norm_item]
            is_now_pinned = False
        else:
            cur_list.append(norm_item)
            is_now_pinned = True
        if cur_list:
            pinned_map[parent_dir] = cur_list
        else:
            pinned_map.pop(parent_dir, None)
        self.set("pinned_items", pinned_map)
        return is_now_pinned

    def get_folder_view(self, path_str: str):
        views = self._config.get("folder_views", {})
        return views.get(path_str, None)

    def record_folder_visit(self, path_str: str):
        if not path_str or path_str in ("recent://", "trash://", "favorites://", "mediahub://") or path_str.startswith("analyzer://"):
            return
        norm = os.path.abspath(path_str)
        with self._lock:
            counts = dict(self._config.get("folder_visit_counts", {}) or {})
            counts[norm] = int(counts.get(norm, 0) or 0) + 1
            if len(counts) > 1500:
                top_items = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)[:1000]
                counts = dict(top_items)
            self._config["folder_visit_counts"] = counts

    def set_folder_view(self, path_str: str, view_mode: str, sort_by: str, sort_ascending: bool):
        views = dict(self._config.get("folder_views", {}))
        views[path_str] = {
            "view_mode": view_mode,
            "sort_by": sort_by,
            "sort_ascending": sort_ascending
        }
        self.set("folder_views", views)

    def apply_view_to_subfolders(self, root_path_str: str, view_mode: str, sort_by: str, sort_ascending: bool):
        norm_root = os.path.abspath(root_path_str)
        clean_root = norm_root.rstrip(os.sep) + os.sep

        # Remove explicit overrides strictly inside subfolders so they inherit this snapshot immediately
        views = dict(self._config.get("folder_views", {}) or {})
        views = {k: v for k, v in views.items() if not os.path.abspath(k).startswith(clean_root)}
        views[norm_root] = {
            "view_mode": view_mode,
            "sort_by": sort_by,
            "sort_ascending": sort_ascending
        }
        self.set("folder_views", views)

        # Store an independent cascade snapshot for all current & future subfolders under norm_root
        cascades = dict(self._config.get("subfolder_cascade_views", {}) or {})
        cascades = {k: v for k, v in cascades.items() if not os.path.abspath(k).startswith(clean_root)}
        cascades[norm_root] = {
            "view_mode": view_mode,
            "sort_by": sort_by,
            "sort_ascending": sort_ascending
        }
        self.set("subfolder_cascade_views", cascades)

    def _is_excluded_from_cache_budget(self, p: Path) -> bool:
        try:
            rel = p.relative_to(self.cache_dir)
        except ValueError:
            return False
        parts = rel.parts
        if not parts:
            return False
        if parts[0] == "mpv_shaders":
            return True
        if len(parts) > 1:
            return False
        name = parts[0]
        if name in (
            "index_cache.json",
            "index_cache.bin",
            "thumb_manifest.json",
            "thumb_manifest.json.lock",
            "folder_previews_cache.json",
        ):
            return True
        return name.endswith(".log") or ".log." in name or name.endswith(".conf")

    def get_cache_size_bytes(self):
        if rust_bridge.HAS_RUST_CORE:
            try:
                return rust_bridge.get_cache_size_bytes(str(self.cache_dir))
            except Exception:
                pass
        total = 0
        try:
            for p in self.cache_dir.rglob("*"):
                if p.is_file() and not self._is_excluded_from_cache_budget(p):
                    total += p.stat().st_size
        except Exception:
            pass
        return total

    def clean_cache(self, force_all=False):
        if rust_bridge.HAS_RUST_CORE:
            try:
                visit_counts = dict(self.get("folder_visit_counts", {}) or {})
                max_mb = float(self.get("max_cache_mb", 500) or 500)
                rust_bridge.clean_cache(str(self.cache_dir), max_mb, visit_counts, bool(force_all))
                return
            except Exception:
                pass
        thumbs_dir = self.cache_dir / "thumbs"
        manifest_path = self.cache_dir / "thumb_manifest.json"

        if force_all:
            for p in self.cache_dir.rglob("*"):
                try:
                    if p.is_file() and not self._is_excluded_from_cache_budget(p):
                        p.unlink()
                except Exception:
                    pass
            return

        manifest = {}
        if manifest_path.exists():
            try:
                with open(manifest_path, "r", encoding="utf-8") as f:
                    manifest = json.load(f)
            except Exception:
                manifest = {}

        # Step 1: Purge orphaned thumbnails (not in manifest / old hash keys) or deleted source files
        dirty_manifest = False
        now_ts = time.time()
        max_unseen_sec = 14 * 86400
        if thumbs_dir.exists():
            for thumb_file in list(thumbs_dir.iterdir()):
                if not thumb_file.is_file():
                    continue
                meta = manifest.get(thumb_file.name)
                if not meta:
                    try:
                        thumb_file.unlink()
                    except OSError:
                        pass
                    continue
                try:
                    last_seen = thumb_file.stat().st_mtime
                    if (now_ts - last_seen) > max_unseen_sec:
                        thumb_file.unlink()
                        manifest.pop(thumb_file.name, None)
                        dirty_manifest = True
                        continue
                except OSError:
                    pass
                src_path = meta.get("src", "")
                if not src_path or not os.path.exists(src_path):
                    try:
                        thumb_file.unlink()
                    except OSError:
                        pass
                    manifest.pop(thumb_file.name, None)
                    dirty_manifest = True

        # Step 2: Enforce Allocated Cache Limit across total cache size (excluding mpv_shaders & index_cache.json)
        max_bytes = int(self.get("max_cache_mb", 500) * 1024 * 1024)
        total_cache_size = self.get_cache_size_bytes()
        files = []
        visit_counts = dict(self.get("folder_visit_counts", {}) or {})

        if thumbs_dir.exists():
            for p in thumbs_dir.rglob("*"):
                if p.is_file():
                    try:
                        st = p.stat()
                        last_used = st.st_mtime
                        if (now_ts - last_used) < 600:
                            continue
                        meta = manifest.get(p.name, {})
                        src_path = str(meta.get("src") or "")
                        parent_dir = os.path.dirname(src_path) if src_path else ""
                        folder_visits = int(visit_counts.get(parent_dir, 0) or 0)
                        files.append((p, 0, folder_visits, last_used, st.st_size, True))
                    except OSError:
                        pass

        for extra_dir_name in ("jf_posters_v2", "jf_backdrops", "airing_posters"):
            extra_dir = self.cache_dir / extra_dir_name
            if extra_dir.exists():
                for p in extra_dir.rglob("*"):
                    if p.is_file():
                        try:
                            st = p.stat()
                            last_used = st.st_mtime
                            if (now_ts - last_used) < 3600:
                                continue
                            files.append((p, 1, 0, last_used, st.st_size, False))
                        except OSError:
                            pass

        if total_cache_size > max_bytes and files:
            files.sort(key=lambda x: (x[1], x[2], x[3]))
            target_bytes = int(max_bytes * 0.88)
            for p, _, _, _, sz, is_thumb in files:
                try:
                    p.unlink()
                    if is_thumb:
                        manifest.pop(p.name, None)
                        dirty_manifest = True
                    total_cache_size -= sz
                    if total_cache_size <= target_bytes:
                        break
                except Exception:
                    pass

        if dirty_manifest:
            try:
                with open(manifest_path, "w", encoding="utf-8") as f:
                    json.dump(manifest, f)
            except Exception:
                pass
