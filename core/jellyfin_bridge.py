import os
import re
import time
import json
import uuid
import threading
import requests
from io import BytesIO
if os.name == "nt":
    import msvcrt
else:
    import fcntl
from pathlib import Path
from PIL import Image, ImageDraw, ImageOps
from PySide6.QtCore import QObject, Signal, QRunnable
from core import rust_bridge


class JellyfinSignals(QObject):
    folderMetadataReady = Signal(str, dict)
    itemDetailsReady = Signal(str, dict)
    connectionTested = Signal(bool, str)
    mediaHubDataReady = Signal(list)


FIELDS = (
    "Overview,PrimaryImageAspectRatio,ProductionYear,OriginalTitle,UserData,ParentId,"
    "SeriesId,SeasonId,Path,MediaSources,DateCreated,Chapters,ProviderIds,"
    "CommunityRating,ImageTags"
)


def _save_smooth_rounded_poster(raw_bytes: bytes, dest_png: Path, zoom_crop_pct: float = 0.035):
    if rust_bridge.HAS_RUST_CORE:
        try:
            rust_bridge.save_rounded_poster(raw_bytes, str(dest_png), float(zoom_crop_pct))
            return
        except Exception:
            pass
    with Image.open(BytesIO(raw_bytes)) as im:
        im_rgba = im.convert("RGBA")
        w, h = im_rgba.size
        if zoom_crop_pct > 0 and w > 40 and h > 40:
            dx = int(w * zoom_crop_pct)
            dy = int(h * zoom_crop_pct)
            im_rgba = im_rgba.crop((dx, dy, w - dx, h - dy))
        target_w, target_h = 360, 520
        im_fitted = ImageOps.fit(im_rgba, (target_w, target_h), method=Image.Resampling.LANCZOS)
        scale = 2
        mask = Image.new("L", (target_w * scale, target_h * scale), 0)
        draw = ImageDraw.Draw(mask)
        radius = int(min(target_w, target_h) * 0.085) * scale
        draw.rounded_rectangle(
            (0, 0, target_w * scale - 1, target_h * scale - 1),
            radius=radius,
            fill=255
        )
        mask = mask.resize((target_w, target_h), Image.Resampling.LANCZOS)
        im_fitted.putalpha(mask)
        im_fitted.save(str(dest_png), "PNG", optimize=True)


def post_jellyfin_playback_event(jf_meta: dict, action: str, pos_sec: float, dur_sec: float, is_paused: bool = False):
    if not jf_meta or not isinstance(jf_meta, dict):
        return
    api_url = str(jf_meta.get("api_url") or "").rstrip("/")
    token = str(jf_meta.get("api_token") or "").strip()
    user_id = str(jf_meta.get("user_id") or "").strip()
    item_id = str(jf_meta.get("item_id") or "").strip()
    if not api_url or not token or not item_id:
        return

    ticks = int(max(0.0, float(pos_sec)) * 10_000_000)
    media_source_id = str(jf_meta.get("media_source_id") or item_id)
    play_session_id = str(jf_meta.get("play_session_id") or "")
    headers = {
        "Authorization": f'MediaBrowser Client="Find", Device="Linux PC", DeviceId="Find-Linux-PC", Version="2.0.0", Token="{token}"',
        "X-Emby-Token": token
    }

    try:
        if action == "start" or not play_session_id:
            if user_id:
                try:
                    pb_res = requests.post(
                        f"{api_url}/Items/{item_id}/PlaybackInfo?UserId={user_id}",
                        headers=headers,
                        json={"UserId": user_id, "MediaSourceId": media_source_id},
                        timeout=2.5
                    )
                    if pb_res.status_code == 200:
                        pb_json = pb_res.json()
                        if pb_json.get("PlaySessionId"):
                            play_session_id = str(pb_json["PlaySessionId"])
                            jf_meta["play_session_id"] = play_session_id
                        sources = pb_json.get("MediaSources") or []
                        if sources and sources[0] and sources[0].get("Id"):
                            media_source_id = str(sources[0]["Id"])
                            jf_meta["media_source_id"] = media_source_id
                except Exception:
                    pass
            if not play_session_id:
                play_session_id = uuid.uuid4().hex
                jf_meta["play_session_id"] = play_session_id

        session_payload = {
            "ItemId": item_id,
            "MediaSourceId": media_source_id,
            "PlaySessionId": play_session_id,
            "PositionTicks": ticks,
            "IsPaused": bool(is_paused),
            "IsMuted": False,
            "VolumeLevel": 100,
            "PlayMethod": "DirectPlay",
            "RepeatMode": "RepeatNone",
            "EventName": "TimeUpdate"
        }

        if action == "start":
            requests.post(f"{api_url}/Sessions/Playing", json=session_payload, headers=headers, timeout=2.5)
        elif action == "progress":
            requests.post(f"{api_url}/Sessions/Playing/Progress", json=session_payload, headers=headers, timeout=2.5)
            if user_id:
                requests.post(
                    f"{api_url}/Users/{user_id}/PlayingItems/{item_id}/Progress",
                    params={"PositionTicks": ticks},
                    headers=headers,
                    timeout=2.5
                )
                played_now = bool(dur_sec > 0 and (pos_sec / dur_sec) >= 0.90)
                requests.post(
                    f"{api_url}/Users/{user_id}/Items/{item_id}/UserData",
                    json={
                        "PlaybackPositionTicks": 0 if played_now else ticks,
                        "Played": played_now
                    },
                    headers=headers,
                    timeout=2.5
                )
        elif action == "stop":
            session_payload["EventName"] = "PlaybackStopped"
            requests.post(f"{api_url}/Sessions/Playing/Stopped", json=session_payload, headers=headers, timeout=2.5)
            if user_id:
                played = bool(dur_sec > 0 and (pos_sec / dur_sec) >= 0.90)
                final_ticks = 0 if played else ticks
                requests.post(
                    f"{api_url}/Users/{user_id}/Items/{item_id}/UserData",
                    json={"PlaybackPositionTicks": final_ticks, "Played": played},
                    headers=headers,
                    timeout=2.5
                )
    except Exception:
        pass


class JellyfinSyncLogger:
    """Thread-safe 10 MB rotating diagnostic logger with smart spam/duplicate collapsing."""

    MAX_BYTES = 10 * 1024 * 1024
    TRIM_TARGET_BYTES = 8 * 1024 * 1024
    SPAM_WINDOW_SEC = 60.0
    SPAM_EMIT_EVERY = 5
    SPAM_EMIT_SEC = 30.0
    _TOKEN_RE = re.compile(r'((?:Token|X-Emby-Token|api_key)\s*[=:]\s*"?)[^"\s&,}]+', re.I)

    def __init__(self, log_path: Path, max_bytes: int = None, trim_target_bytes: int = None):
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.max_bytes = int(max_bytes) if max_bytes else self.MAX_BYTES
        self.trim_target_bytes = int(trim_target_bytes) if trim_target_bytes else min(self.TRIM_TARGET_BYTES, max(1024, int(self.max_bytes * 0.8)))
        self._lock = threading.Lock()
        self._spam_state = {}

    @classmethod
    def _redact(cls, text: str) -> str:
        return cls._TOKEN_RE.sub(r'\1[REDACTED]', str(text or ""))

    def _trim_if_needed_locked(self):
        if rust_bridge.HAS_RUST_CORE:
            try:
                rust_bridge.trim_log_file_if_needed(str(self.log_path), self.max_bytes, self.trim_target_bytes)
                return
            except Exception:
                pass
        try:
            if not self.log_path.exists():
                return
            sz = self.log_path.stat().st_size
            if sz <= self.max_bytes:
                return
            with open(self.log_path, "rb") as f:
                f.seek(max(0, sz - self.trim_target_bytes))
                tail = f.read()
            nl = tail.find(b"\n")
            if nl >= 0:
                tail = tail[nl + 1:]
            tmp = self.log_path.with_suffix(".tmp")
            with open(tmp, "wb") as tf:
                tf.write(tail)
                tf.flush()
            os.replace(tmp, self.log_path)
        except Exception:
            pass

    def _write_raw_locked(self, level: str, category: str, message: str):
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        clean_msg = self._redact(message).replace("\r", " ").replace("\n", " | ")
        line = f"[{ts}] [{level}] [{category}] {clean_msg}\n"
        try:
            self._trim_if_needed_locked()
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(line)
        except Exception:
            pass

    def log(self, level: str, category: str, message: str, *, sig: str = ""):
        lvl = str(level or "INFO").upper()
        cat = str(category or "SYNC").upper()
        now = time.time()
        with self._lock:
            eff_sig = sig
            if not eff_sig and lvl in ("WARN", "ERR", "UNMATCHED", "HTTP"):
                eff_sig = f"{lvl}:{cat}:{str(message or '')[:120]}"
            if eff_sig:
                # Prune stale signatures occasionally
                if len(self._spam_state) > 256:
                    cutoff = now - self.SPAM_WINDOW_SEC * 2
                    self._spam_state = {k: v for k, v in self._spam_state.items() if v["last_ts"] >= cutoff}
                rec = self._spam_state.get(eff_sig)
                if rec is None or (now - rec["first_ts"]) > self.SPAM_WINDOW_SEC:
                    self._spam_state[eff_sig] = {
                        "count": 1,
                        "first_ts": now,
                        "last_ts": now,
                        "last_emit_ts": now,
                        "last_emit_count": 1,
                    }
                    self._write_raw_locked(lvl, cat, message)
                else:
                    rec["count"] += 1
                    rec["last_ts"] = now
                    cnt = rec["count"]
                    if cnt <= 3:
                        self._write_raw_locked(lvl, cat, message)
                        rec["last_emit_ts"] = now
                        rec["last_emit_count"] = cnt
                    elif (cnt - rec["last_emit_count"]) >= self.SPAM_EMIT_EVERY or (now - rec["last_emit_ts"]) >= self.SPAM_EMIT_SEC:
                        elapsed = max(0.1, now - rec["first_ts"])
                        self._write_raw_locked(
                            "SPAM",
                            cat,
                            f"Repeated x{cnt} in {elapsed:.1f}s ({lvl}) | {self._redact(message)}"
                        )
                        rec["last_emit_ts"] = now
                        rec["last_emit_count"] = cnt
            else:
                self._write_raw_locked(lvl, cat, message)

    @staticmethod
    def _matches_filter(line: str, filter_mode: str) -> bool:
        fm = str(filter_mode or "all").lower()
        if fm in ("all", ""):
            return True
        if fm == "errors":
            return any(tag in line for tag in ("[ERR]", "[HTTP]", "[WARN]"))
        if fm == "unmatched":
            return "[UNMATCHED]" in line
        if fm == "spam":
            return "[SPAM]" in line
        return True

    def read_tail(self, filter_mode: str = "all", max_lines: int = 400) -> str:
        max_l = max(1, min(int(max_lines or 400), 5000))
        with self._lock:
            if not self.log_path.exists():
                return ""
            try:
                sz = self.log_path.stat().st_size
                if sz == 0:
                    return ""
                chunk_size = 64 * 1024
                collected = []
                buf = b""
                with open(self.log_path, "rb") as f:
                    pos = sz
                    while pos > 0 and len(collected) < max_l:
                        read_len = min(chunk_size, pos)
                        pos -= read_len
                        f.seek(pos)
                        chunk = f.read(read_len)
                        buf = chunk + buf
                        parts = buf.split(b"\n")
                        buf = parts[0]
                        for raw_line in reversed(parts[1:]):
                            if not raw_line:
                                continue
                            line = raw_line.decode("utf-8", errors="replace")
                            if self._matches_filter(line, filter_mode):
                                collected.append(line)
                                if len(collected) >= max_l:
                                    break
                    if pos == 0 and buf and len(collected) < max_l:
                        line = buf.decode("utf-8", errors="replace")
                        if self._matches_filter(line, filter_mode):
                            collected.append(line)
                collected.reverse()
                return "\n".join(collected)
            except Exception as exc:
                return f"[ERR] Failed to read log: {exc}"

    @staticmethod
    def _format_size(num_bytes: int) -> str:
        if num_bytes < 1024:
            return f"{num_bytes} B"
        if num_bytes < 1024 * 1024:
            return f"{num_bytes / 1024.0:.1f} KB"
        return f"{num_bytes / (1024.0 * 1024.0):.2f} MB"

    def get_stats(self) -> dict:
        with self._lock:
            size_bytes = 0
            total_lines = 0
            error_count = 0
            unmatched_count = 0
            spam_count = 0
            if self.log_path.exists():
                try:
                    size_bytes = self.log_path.stat().st_size
                    with open(self.log_path, "r", encoding="utf-8", errors="replace") as f:
                        for line in f:
                            total_lines += 1
                            if "[ERR]" in line or "[HTTP]" in line or "[WARN]" in line:
                                error_count += 1
                            if "[UNMATCHED]" in line:
                                unmatched_count += 1
                            if "[SPAM]" in line:
                                spam_count += 1
                except Exception:
                    pass
            return {
                "size_bytes": size_bytes,
                "size_text": self._format_size(size_bytes),
                "max_bytes": self.max_bytes,
                "max_text": self._format_size(self.max_bytes),
                "total_lines": total_lines,
                "error_count": error_count,
                "unmatched_count": unmatched_count,
                "spam_count": spam_count,
                "log_path": str(self.log_path),
            }

    def get_export_text(self, filter_mode: str = "all", server_url: str = "", max_bytes: int = 2 * 1024 * 1024) -> str:
        stats = self.get_stats()
        header = (
            f"=== Find Jellyfin Sync Diagnostic Log ===\n"
            f"Exported: {time.strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"Server: {self._redact(server_url) or '(not configured)'}\n"
            f"Filter: {filter_mode} | Size: {stats['size_text']} / {stats['max_text']} | "
            f"Lines: {stats['total_lines']} | Errors: {stats['error_count']} | "
            f"Unmatched: {stats['unmatched_count']} | Spam: {stats['spam_count']}\n"
            f"=========================================\n"
        )
        body = self.read_tail(filter_mode=filter_mode, max_lines=5000)
        encoded = body.encode("utf-8", errors="replace")
        if len(encoded) > max_bytes:
            tail = encoded[-max_bytes:]
            nl = tail.find(b"\n")
            if nl >= 0:
                tail = tail[nl + 1:]
            body = "... [truncated older lines for clipboard] ...\n" + tail.decode("utf-8", errors="replace")
        return header + body

    def clear(self):
        with self._lock:
            self._spam_state.clear()
            try:
                with open(self.log_path, "w", encoding="utf-8") as f:
                    f.write("")
            except Exception:
                pass


class JellyfinBridge:
    def __init__(self, config_mgr):
        self.config_mgr = config_mgr
        self.session = requests.Session()
        adapter = requests.adapters.HTTPAdapter(pool_connections=20, pool_maxsize=20)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)

        self.cache_file = self.config_mgr.config_dir / "jellyfin_map.json"
        self.posters_dir = self.config_mgr.cache_dir / "jf_posters_v2"
        self.posters_dir.mkdir(parents=True, exist_ok=True)
        self.backdrops_dir = self.config_mgr.cache_dir / "jf_backdrops"
        self.backdrops_dir.mkdir(parents=True, exist_ok=True)
        self.sync_logger = JellyfinSyncLogger(self.config_mgr.cache_dir / "jellyfin_sync.log")
        self._path_map = self._load_cache()
        self._cache_file_mtime = self._get_cache_file_mtime()
        self._last_self_save_ts = 0.0
        self._removed_keys = set()
        self._server_online = True
        self._last_fail_ts = 0.0
        self._last_poster_refresh_ts = 0.0
        self._sync_cooldown_map = {}

    def _get_cache_file_mtime(self) -> float:
        try:
            return self.cache_file.stat().st_mtime if self.cache_file.exists() else 0.0
        except OSError:
            return 0.0

    def reload_cache_from_disk(self, force: bool = False):
        cur_mtime = self._get_cache_file_mtime()
        if cur_mtime == 0.0:
            if self._cache_file_mtime != 0.0 or force:
                self._path_map = {}
                self._cache_file_mtime = 0.0
                self._removed_keys.clear()
            return
        if force or cur_mtime != self._cache_file_mtime:
            self._path_map = self._load_cache()
            self._cache_file_mtime = cur_mtime
            self._removed_keys.clear()

    def _acquire_lock(self, lf):
        if os.name == "nt":
            lf.seek(0)
            msvcrt.locking(lf.fileno(), msvcrt.LK_LOCK, 1)
        else:
            fcntl.flock(lf, fcntl.LOCK_EX)

    def _release_lock(self, lf):
        if os.name == "nt":
            try:
                lf.seek(0)
                msvcrt.locking(lf.fileno(), msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
        else:
            fcntl.flock(lf, fcntl.LOCK_UN)

    def _load_cache(self) -> dict:
        if self.cache_file.exists():
            lock_path = self.cache_file.with_suffix(".json.lock")
            try:
                with open(lock_path, "w", encoding="utf-8") as lf:
                    if os.name != "nt":
                        fcntl.flock(lf, fcntl.LOCK_SH)
                    try:
                        with open(self.cache_file, "r", encoding="utf-8") as f:
                            data = json.load(f)
                            if isinstance(data, dict):
                                return data
                    finally:
                        if os.name != "nt":
                            fcntl.flock(lf, fcntl.LOCK_UN)
            except Exception:
                pass
        return {}

    def save_cache(self):
        lock_path = self.cache_file.with_suffix(".json.lock")
        tmp = self.cache_file.with_suffix(f".tmp.{os.getpid()}")
        try:
            with open(lock_path, "w", encoding="utf-8") as lf:
                self._acquire_lock(lf)
                try:
                    # Merge with newer disk changes from other instances (Find <-> --mh) while respecting explicit deletions
                    disk_mtime = self._get_cache_file_mtime()
                    if disk_mtime > 0.0 and disk_mtime != self._cache_file_mtime:
                        disk_data = {}
                        try:
                            with open(self.cache_file, "r", encoding="utf-8") as df:
                                dd = json.load(df)
                                if isinstance(dd, dict):
                                    disk_data = dd
                        except Exception:
                            disk_data = {}
                        merged = {}
                        for k, v in disk_data.items():
                            if k not in self._removed_keys:
                                merged[k] = v
                        for k, v in self._path_map.items():
                            if k not in self._removed_keys:
                                local_u = float(v.get("updated_ts", 0.0) or 0.0) if isinstance(v, dict) else 0.0
                                disk_u = float(merged[k].get("updated_ts", 0.0) or 0.0) if isinstance(merged.get(k), dict) else 0.0
                                if k not in merged or local_u >= disk_u:
                                    merged[k] = v
                        self._path_map = merged
                    self._removed_keys.clear()
                    with open(tmp, "w", encoding="utf-8") as f:
                        json.dump(self._path_map, f, indent=2)
                        f.flush()
                        os.fsync(f.fileno())
                    self._last_self_save_ts = time.time()
                    os.replace(tmp, self.cache_file)
                    self._cache_file_mtime = self._get_cache_file_mtime()
                    self._last_self_save_ts = time.time()
                finally:
                    self._release_lock(lf)
        except Exception:
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass

    @property
    def api_url(self) -> str:
        return str(self.config_mgr.get("jellyfin_url", "") or "").strip().rstrip("/")

    @property
    def api_token(self) -> str:
        return str(self.config_mgr.get("jellyfin_token", "") or "").strip()

    @property
    def user_id(self) -> str:
        return str(self.config_mgr.get("jellyfin_user_id", "") or "").strip()

    @property
    def is_enabled(self) -> bool:
        return bool(self.config_mgr.get("jellyfin_enabled", True)) and bool(self.api_url) and bool(self.api_token)

    @property
    def stream_via_server(self) -> bool:
        return bool(self.config_mgr.get("jellyfin_stream_mode", False))

    def _update_headers(self):
        device_id = self.config_mgr.get("jellyfin_device_id", "Find-Linux-FileManager")
        auth_header = (
            f'MediaBrowser Client="Find", Device="Linux Wayland", '
            f'DeviceId="{device_id}", Version="2.0.0", Token="{self.api_token}"'
        )
        self.session.headers.update({
            "Authorization": auth_header,
            "X-Emby-Token": self.api_token
        })

    def _can_attempt_network(self) -> bool:
        if not self.is_enabled:
            return False
        if not self._server_online and (time.time() - self._last_fail_ts) < 15.0:
            return False
        return True

    def ensure_user_id(self) -> str:
        if self.user_id:
            return self.user_id
        if not self._can_attempt_network():
            return ""
        try:
            self._update_headers()
            res = self.session.get(f"{self.api_url}/Users", timeout=2.5)
            if res.status_code == 200:
                users = res.json()
                if isinstance(users, list) and users:
                    uid = str(users[0].get("Id", ""))
                    if uid:
                        self.config_mgr.set("jellyfin_user_id", uid)
                        self._server_online = True
                        return uid
            else:
                self.sync_logger.log("HTTP", "AUTH", f"GET /Users returned HTTP {res.status_code}", sig=f"auth_http_{res.status_code}")
        except Exception as exc:
            self._server_online = False
            self._last_fail_ts = time.time()
            self.sync_logger.log("ERR", "AUTH", f"ensure_user_id failed: {exc}", sig="auth_exc")
        return ""

    def test_connection_sync(self, url: str, token: str) -> tuple:
        clean_url = url.strip().rstrip("/")
        clean_tok = token.strip()
        if not clean_url or not clean_tok:
            return False, "Server URL and API Token are required."
        try:
            headers = {
                "Authorization": f'MediaBrowser Client="Find", Device="Linux Wayland", DeviceId="Find-Linux", Version="2.0.0", Token="{clean_tok}"',
                "X-Emby-Token": clean_tok
            }
            res = self.session.get(f"{clean_url}/Users", headers=headers, timeout=3.5)
            res.raise_for_status()
            users = res.json()
            if isinstance(users, list) and users:
                first_user = users[0]
                uid = str(first_user.get("Id", ""))
                uname = str(first_user.get("Name", "User"))
                self.config_mgr.set("jellyfin_url", clean_url)
                self.config_mgr.set("jellyfin_token", clean_tok)
                self.config_mgr.set("jellyfin_user_id", uid)
                self._server_online = True
                return True, f"✔ Connected to Jellyfin as '{uname}'"
            return False, "Connected, but no users found on server."
        except Exception as e:
            return False, f"⚠️ Connection failed: {e}"

    def get_cached_item(self, file_path: str) -> dict:
        norm = os.path.abspath(file_path) if file_path else ""
        entry = self._path_map.get(norm, {})
        if entry and entry.get("poster") and not os.path.exists(entry["poster"]):
            entry["poster"] = ""
        return entry

    def _cleanup_old_item_images(
        self,
        item_id: str,
        keep_poster: Path = None,
        keep_backdrop: Path = None,
        delete_all: bool = False
    ):
        if not item_id:
            return
        if delete_all or keep_poster is not None:
            keep_p_str = os.path.abspath(str(keep_poster)) if keep_poster else ""
            try:
                for p in list(self.posters_dir.glob(f"{item_id}_*rounded.png")):
                    if delete_all or os.path.abspath(str(p)) != keep_p_str:
                        try:
                            p.unlink()
                        except OSError:
                            pass
            except Exception:
                pass
        if delete_all or keep_backdrop is not None:
            keep_b_str = os.path.abspath(str(keep_backdrop)) if keep_backdrop else ""
            try:
                for b in list(self.backdrops_dir.glob(f"{item_id}_*backdrop.jpg")):
                    if delete_all or os.path.abspath(str(b)) != keep_b_str:
                        try:
                            b.unlink()
                        except OSError:
                            pass
            except Exception:
                pass

    def clear_cache_for_path(self, target_path: str) -> int:
        if not target_path:
            return 0
        self.reload_cache_from_disk()
        norm = os.path.abspath(target_path)
        prefix = norm.rstrip(os.sep) + os.sep
        keys_to_remove = [
            k for k in list(self._path_map.keys())
            if k == norm or k.startswith(prefix)
        ]
        removed = 0
        for k in keys_to_remove:
            meta = self._path_map.pop(k, None)
            self._removed_keys.add(k)
            removed += 1
            if isinstance(meta, dict):
                poster_p = meta.get("poster", "")
                if poster_p and os.path.exists(poster_p):
                    try:
                        os.unlink(poster_p)
                    except OSError:
                        pass
                bd_p = meta.get("backdrop", "")
                if bd_p and os.path.exists(bd_p):
                    try:
                        os.unlink(bd_p)
                    except OSError:
                        pass
                iid = meta.get("item_id", "")
                if iid:
                    self._cleanup_old_item_images(iid, delete_all=True)
        # Clear sync cooldowns for this path and its parent so immediate re-sync always runs
        parent_norm = os.path.dirname(norm)
        for ck in list(self._sync_cooldown_map.keys()):
            if ck == norm or ck.startswith(prefix) or ck == parent_norm:
                self._sync_cooldown_map.pop(ck, None)
        self._last_poster_refresh_ts = 0.0
        if removed > 0:
            self.save_cache()
        return removed

    def clear_all_cache(self):
        self._path_map.clear()
        self._removed_keys.clear()
        self._sync_cooldown_map.clear()
        self._last_poster_refresh_ts = 0.0
        try:
            if self.cache_file.exists():
                self.cache_file.unlink()
        except OSError:
            pass
        for folder in (self.posters_dir, self.backdrops_dir):
            try:
                for p in list(folder.iterdir()):
                    if p.is_file():
                        try:
                            p.unlink()
                        except OSError:
                            pass
            except OSError:
                pass
        self._cache_file_mtime = 0.0

    def update_local_cached_progress(self, file_path: str, pos_sec: float, dur_sec: float, watched: bool):
        norm = os.path.abspath(file_path) if file_path else ""
        if norm and norm in self._path_map:
            entry = self._path_map[norm]
            entry["position"] = round(float(pos_sec), 2)
            if dur_sec > 0:
                entry["duration"] = round(float(dur_sec), 2)
                entry["progress"] = 1.0 if watched else round(min(1.0, max(0.0, pos_sec / dur_sec)), 4)
            entry["watched"] = bool(watched)
            entry["server_updated_at"] = round(time.time(), 2)
            self.save_cache()

    @staticmethod
    def _parse_iso_timestamp(iso_str: str) -> float:
        if not iso_str:
            return 0.0
        try:
            import datetime
            s = str(iso_str).strip().replace("Z", "+00:00")
            if "." in s and "+" in s:
                main_p, tz_p = s.split("+", 1)
                sec_p, frac_p = main_p.split(".", 1)
                s = f"{sec_p}.{frac_p[:6]}+{tz_p}"
            return datetime.datetime.fromisoformat(s).timestamp()
        except Exception:
            return 0.0

    @staticmethod
    def is_season_folder_name(name: str) -> bool:
        n_lower = name.lower().strip()
        season_patterns = [
            r'^season\s*\d+', r'^s\s*\d+', r'^part\s*\d+', r'^cour\s*\d+',
            r'^\d+(?:st|nd|rd|th)\s+season', r'^specials?', r'^ova', r'^movies?'
        ]
        return any(re.search(pat, n_lower) for pat in season_patterns)

    @staticmethod
    def parse_season_episode(filename: str) -> tuple:
        """
        Accurate season/episode extractor immune to resolutions (1080p, 720p),
        codecs (x264, x265, 10bit), years (2024), and CRC32 hashes.
        Returns (season_int_or_None, ep_float_or_None, ep_clean_str).
        """
        if rust_bridge.HAS_RUST_CORE:
            try:
                return rust_bridge.parse_season_episode(filename)
            except Exception:
                pass
        stem = Path(filename).stem
        season_num = None

        def _fmt_ep(raw_s: str):
            val = float(raw_s)
            clean_s = str(int(val)) if val.is_integer() else str(val)
            return val, clean_s

        # 1. Explicit S01E05 / S1E5.5 / 1x05
        m_se = re.search(r'(?:^|[\s\._\-\[\(])[Ss](\d{1,2})[\s\._\-]*[Ee](\d{1,4}(?:\.\d)?)(?:v\d+)?(?:$|[\s\._\-\]\)]|\b)', stem)
        if m_se:
            ep_f, ep_s = _fmt_ep(m_se.group(2))
            return int(m_se.group(1)), ep_f, ep_s

        m_x = re.search(r'(?:^|[\s\._\-\[\(])(\d{1,2})[xX](\d{1,3}(?:\.\d)?)(?:v\d+)?(?:$|[\s\._\-\]\)]|\b)', stem)
        if m_x and int(m_x.group(1)) < 50:
            ep_f, ep_s = _fmt_ep(m_x.group(2))
            return int(m_x.group(1)), ep_f, ep_s

        # Detect season hint if present separately
        m_sn = re.search(r'\b(?:Season\s*(\d{1,2})|S(\d{1,2}))\b', stem, flags=re.I)
        if m_sn:
            season_num = int(m_sn.group(1) or m_sn.group(2))

        # 2. Strip CRC32 hashes & save valid numeric bracketed episode like [05] or [12.5]
        s = re.sub(r'[\[\(][0-9A-Fa-f]{8}[\]\)]', ' ', stem)
        bracket_ep = None
        for bm in re.finditer(r'\[(\d{1,3}(?:\.\d)?)(?:v\d+)?\]', s, flags=re.I):
            v = float(bm.group(1))
            if 0 <= v < 1900 and int(v) not in (480, 576, 720, 1080, 264, 265):
                bracket_ep = bm.group(1)

        # Strip remaining [...] and (...) blocks
        s = re.sub(r'\[[^\]]*\]|\([^\)]*\)', ' ', s)
        s = re.sub(r'(\d)\.5\b', r'\1_HALF_EP_', s)
        s = re.sub(r'[\._]+', ' ', s).replace('_HALF_EP_', '.5')

        # Strip technical tokens & years
        tech_noise = (
            r'\b(?:\d{3,4}p|\d{3,4}x\d{3,4}|4K|8K|UHD|FHD|HD|SD|'
            r'[xh]\s*26[45]|HEVC|AVC|AV1|VP9|10\s*bit|8\s*bit|12\s*bit|Hi10P?|'
            r'HDR10\+?|HDR|DV|DoVi|HLG|SDR|WEB\s*DL|WEBRip|WEB|Blu\s*Ray|BDRip|BD|REMUX|'
            r'AAC\d*|FLAC|EAC3|AC3|DDP\d*|Opus|MP3|TrueHD|Atmos|DTS|Dual\s*Audio|'
            r'(?:19|20)\d{2})\b'
        )
        s = re.sub(tech_noise, ' ', s, flags=re.I)
        s_no_season = re.sub(r'\b(?:Season\s*\d{1,2}|S\d{1,2}|Part\s*\d{1,2}|Cour\s*\d{1,2})\b', ' ', s, flags=re.I)

        # 3. Explicit Episode keyword
        m_kw = re.search(r'(?:\b(?:Ep?(?:isode)?|Cap(?:itulo)?)|\#)\s*(\d{1,4}(?:\.\d)?)(?:v\d+)?\b', s_no_season, flags=re.I)
        if m_kw:
            ep_f, ep_s = _fmt_ep(m_kw.group(1))
            return season_num, ep_f, ep_s

        # 4. Dash separator: "Show - 05"
        m_dash = re.search(r'-\s*(\d{1,4}(?:\.\d)?)(?:v\d+)?(?:\b|\s|-|$)', s_no_season, flags=re.I)
        if m_dash:
            ep_f, ep_s = _fmt_ep(m_dash.group(1))
            return season_num, ep_f, ep_s

        # 5. Bracketed episode [05]
        if bracket_ep is not None:
            ep_f, ep_s = _fmt_ep(bracket_ep)
            return season_num, ep_f, ep_s

        # 6. Trailing standalone number
        s_clean = re.sub(r'\s+', ' ', s_no_season).strip()
        tokens = list(re.finditer(r'\b(\d{1,4}(?:\.\d)?)(?:v\d+)?\b', s_clean, flags=re.I))
        if tokens:
            chosen = tokens[-1]
            if not (chosen.start() == 0 and len(tokens) == 1 and len(s_clean) > len(chosen.group(0)) + 2):
                v = float(chosen.group(1))
                if 0 <= v <= 1999:
                    ep_f, ep_s = _fmt_ep(chosen.group(1))
                    return season_num, ep_f, ep_s

        return season_num, None, ""

    def _ensure_backdrop_cached(
        self,
        item_id: str,
        fallback_series_id: str = "",
        backdrop_tag: str = "",
        force_redownload: bool = False
    ) -> str:
        if not item_id:
            return ""
        tag_part = re.sub(r'[^a-zA-Z0-9]', '', str(backdrop_tag or ""))[:12]
        fname = f"{item_id}_{tag_part}_backdrop.jpg" if tag_part else f"{item_id}_backdrop.jpg"
        dest_file = self.backdrops_dir / fname
        if not force_redownload and dest_file.exists() and dest_file.stat().st_size > 500:
            return str(dest_file)
        if not self._can_attempt_network():
            return str(dest_file) if dest_file.exists() else ""

        candidate_ids = [item_id]
        if fallback_series_id and fallback_series_id != item_id:
            candidate_ids.append(fallback_series_id)

        for cid in candidate_ids:
            try:
                tag_q = f"&tag={tag_part}" if (tag_part and cid == item_id) else ""
                url = f"{self.api_url}/Items/{cid}/Images/Backdrop/0?maxWidth=1920&quality=85{tag_q}"
                res = self.session.get(url, timeout=3.5)
                if res.status_code == 200 and len(res.content) > 500:
                    self._cleanup_old_item_images(item_id, keep_backdrop=dest_file)
                    tmp_f = dest_file.with_suffix(".tmp")
                    with open(tmp_f, "wb") as f:
                        f.write(res.content)
                    os.replace(tmp_f, dest_file)
                    return str(dest_file)
            except Exception:
                pass
        return str(dest_file) if dest_file.exists() else ""

    def _ensure_poster_cached(
        self,
        item_id: str,
        fallback_series_id: str = "",
        is_poster_target: bool = True,
        poster_tag: str = "",
        force_redownload: bool = False
    ) -> str:
        if not item_id or not is_poster_target:
            return ""
        tag_part = re.sub(r'[^a-zA-Z0-9]', '', str(poster_tag or ""))[:12]
        fname = f"{item_id}_{tag_part}_rounded.png" if tag_part else f"{item_id}_rounded.png"
        dest_file = self.posters_dir / fname
        if not force_redownload and dest_file.exists() and dest_file.stat().st_size > 200:
            return str(dest_file)
        if not self._can_attempt_network():
            return str(dest_file) if dest_file.exists() else ""

        candidate_ids = [item_id]
        if fallback_series_id and fallback_series_id != item_id:
            candidate_ids.append(fallback_series_id)

        for cid in candidate_ids:
            try:
                tag_q = f"&tag={tag_part}" if (tag_part and cid == item_id) else ""
                url = f"{self.api_url}/Items/{cid}/Images/Primary?maxWidth=560&quality=92{tag_q}"
                res = self.session.get(url, timeout=2.5)
                if res.status_code == 200 and len(res.content) > 200:
                    self._cleanup_old_item_images(item_id, keep_poster=dest_file)
                    tmp_f = dest_file.with_suffix(".tmp")
                    _save_smooth_rounded_poster(res.content, tmp_f)
                    if tmp_f.exists():
                        os.replace(tmp_f, dest_file)
                        return str(dest_file)
            except Exception:
                pass
        return str(dest_file) if dest_file.exists() else ""

    def _extract_item_metadata(self, itm: dict, fetch_poster: bool = True) -> dict:
        iid = str(itm.get("Id", ""))
        item_type = str(itm.get("Type") or "")
        ud = itm.get("UserData") or {}
        ticks = int(ud.get("PlaybackPositionTicks", 0) or 0)
        last_played_ts = self._parse_iso_timestamp(str(ud.get("LastPlayedDate") or ""))

        rt_ticks = int(itm.get("RunTimeTicks", 0) or 0)
        if rt_ticks <= 0 and itm.get("MediaSources"):
            rt_ticks = int(itm["MediaSources"][0].get("RunTimeTicks", 0) or 0)

        pos_sec = round(ticks / 10_000_000.0, 2) if ticks > 0 else 0.0
        dur_sec = round(rt_ticks / 10_000_000.0, 2) if rt_ticks > 0 else 0.0
        played = bool(ud.get("Played", False))
        pct = float(ud.get("PlayedPercentage", 0.0) or 0.0) / 100.0
        if dur_sec > 0 and pos_sec > 0 and pct <= 0.0:
            pct = min(1.0, pos_sec / dur_sec)
        if played:
            pct = 1.0

        raw_chapters = itm.get("Chapters") or []
        chapters = []
        for idx, ch in enumerate(raw_chapters):
            if isinstance(ch, dict):
                st_ticks = int(ch.get("StartPositionTicks", 0) or 0)
                chapters.append({
                    "title": str(ch.get("Name") or f"Chapter {idx + 1}"),
                    "time": round(st_ticks / 10_000_000.0, 3)
                })

        media_source_id = iid
        if itm.get("MediaSources") and isinstance(itm["MediaSources"], list):
            media_source_id = str(itm["MediaSources"][0].get("Id") or iid)

        year_val = itm.get("ProductionYear")
        raw_title = str(itm.get("Name") or "")
        if item_type == "Movie" and year_val and str(year_val) not in raw_title:
            display_title = f"{raw_title} ({year_val})"
        else:
            display_title = raw_title

        should_download_poster = fetch_poster and item_type in ("Movie", "Series", "Season", "BoxSet")
        series_id = str(itm.get("SeriesId") or itm.get("ParentId") or "")
        img_tags = itm.get("ImageTags") or {}
        poster_tag = str(img_tags.get("Primary") or "")
        bd_tags = itm.get("BackdropImageTags") or itm.get("ParentBackdropImageTags") or []
        backdrop_tag = str(bd_tags[0] or "") if bd_tags else ""
        poster_path = self._ensure_poster_cached(
            iid,
            fallback_series_id=series_id,
            is_poster_target=should_download_poster,
            poster_tag=poster_tag
        )
        backdrop_path = ""
        if should_download_poster and bd_tags:
            backdrop_path = self._ensure_backdrop_cached(
                iid,
                fallback_series_id=series_id,
                backdrop_tag=backdrop_tag
            )

        return {
            "item_id": iid,
            "item_type": item_type,
            "series_id": str(itm.get("SeriesId") or ""),
            "season_id": str(itm.get("SeasonId") or ""),
            "media_source_id": media_source_id,
            "title": display_title,
            "raw_title": raw_title,
            "original_title": str(itm.get("OriginalTitle") or ""),
            "year": year_val,
            "series_name": str(itm.get("SeriesName") or ""),
            "overview": str(itm.get("Overview") or ""),
            "rating": round(float(itm["CommunityRating"]), 1) if itm.get("CommunityRating") else None,
            "poster": poster_path,
            "poster_tag": poster_tag,
            "backdrop": backdrop_path,
            "backdrop_tag": backdrop_tag,
            "index_number": itm.get("IndexNumber"),
            "season_number": itm.get("ParentIndexNumber"),
            "position": pos_sec,
            "duration": dur_sec,
            "progress": round(pct, 4),
            "watched": played,
            "server_updated_at": round(last_played_ts, 2),
            "chapters": chapters,
            "updated_ts": time.time()
        }

    def _match_subfolder_to_show(self, sub_abs: str, sub_name: str, all_shows: list, shows_by_path: dict, shows_by_key: dict, uid: str):
        # Guard: If this is explicitly a season folder (e.g. "Season 1", "S2"), do not search as a separate anime show
        if self.is_season_folder_name(sub_name):
            parent_dir = os.path.dirname(sub_abs)
            return self._match_subfolder_to_show(parent_dir, Path(parent_dir).name, all_shows, shows_by_path, shows_by_key, uid)

        if sub_abs in shows_by_path:
            return shows_by_path[sub_abs]

        sub_norm_slash = sub_abs.rstrip("/") + "/"
        sub_basename_lower = Path(sub_abs).name.lower()
        for sp, sh in shows_by_path.items():
            if sp.startswith(sub_norm_slash) or sub_abs.startswith(sp.rstrip("/") + "/"):
                return sh
            if Path(sp).name.lower() == sub_basename_lower:
                return sh

        full_key = self._normalize_match_key(sub_name, strip_season=False)
        base_key = self._normalize_match_key(sub_name, strip_season=True)

        if full_key and full_key in shows_by_key:
            return shows_by_key[full_key]
        if base_key and base_key in shows_by_key:
            return shows_by_key[base_key]

        best_match = None
        best_score = 0.0
        query_tokens = set(base_key.split()) if base_key else set()

        for cand_key, sh in shows_by_key.items():
            if not cand_key:
                continue
            if len(base_key) >= 4 and (base_key in cand_key or cand_key in base_key):
                score = min(len(base_key), len(cand_key)) / max(len(base_key), len(cand_key))
                if score > best_score and score >= 0.40:
                    best_score = score
                    best_match = sh
            if query_tokens:
                cand_tokens = set(cand_key.split())
                if cand_tokens:
                    inter = len(query_tokens & cand_tokens)
                    union = len(query_tokens | cand_tokens)
                    t_score = inter / union
                    if t_score > best_score and t_score >= 0.45:
                        best_score = t_score
                        best_match = sh

        if best_match is not None:
            return best_match

        for search_q in (self._clean_search_title(sub_name, strip_season=True), self._clean_search_title(sub_name, strip_season=False)):
            if not search_q or len(search_q) < 2:
                continue
            try:
                res = self.session.get(
                    f"{self.api_url}/Users/{uid}/Items",
                    params={
                        "SearchTerm": search_q,
                        "IncludeItemTypes": "Series,Movie",
                        "Recursive": "true",
                        "Fields": FIELDS,
                        "Limit": 5
                    },
                    timeout=2.0
                )
                if res.status_code == 200:
                    items = res.json().get("Items", [])
                    if items:
                        return items[0]
            except Exception:
                pass

        return None

    def is_folder_in_sync_cooldown(self, folder_path: str, cooldown_sec: float = 300.0) -> bool:
        if not folder_path:
            return False
        norm = os.path.abspath(folder_path)
        last_ts = self._sync_cooldown_map.get(norm, 0.0)
        return (time.time() - last_ts) < cooldown_sec

    def clear_sync_cooldowns(self):
        self._sync_cooldown_map.clear()

    def refresh_all_posters_sync(self, force: bool = False) -> dict:
        """
        Lightweight single-request check of Jellyfin ImageTags/BackdropImageTags for all Series, Movies & Seasons.
        Re-downloads only posters/backdrops whose tag changed on the server (or all if force=True).
        Supports cross-mount path matching (Docker /media/... vs host /mnt/storage/...) and Season poster fallback.
        """
        self.reload_cache_from_disk()
        if not self._can_attempt_network():
            return {}
        now_t = time.time()
        if not force and (now_t - self._last_poster_refresh_ts) < 120.0:
            return {}
        uid = self.ensure_user_id()
        if not uid:
            return {}
        self._update_headers()
        updated = {}
        try:
            res = self.session.get(
                f"{self.api_url}/Users/{uid}/Items",
                params={
                    "IncludeItemTypes": "Series,Movie,Season",
                    "Recursive": "true",
                    "Fields": "ImageTags,BackdropImageTags,ParentBackdropImageTags,Path,Name,OriginalTitle,SeriesId",
                    "Limit": 2500
                },
                timeout=6.0
            )
            if res.status_code != 200:
                self.sync_logger.log("HTTP", "POSTER_REFRESH", f"GET /Users/{{uid}}/Items returned HTTP {res.status_code}", sig=f"poster_refresh_http_{res.status_code}")
                return {}
            items = res.json().get("Items", [])
            by_id = {}
            by_path = {}
            by_name_key = {}
            season_primary_by_series = {}

            def _put_name_key(key: str, item_obj: dict):
                if not key:
                    return
                prev = by_name_key.get(key)
                if prev is None:
                    by_name_key[key] = item_obj
                    return
                prev_has_img = bool((prev.get("ImageTags") or {}).get("Primary"))
                cur_has_img = bool((item_obj.get("ImageTags") or {}).get("Primary"))
                prev_is_series = (str(prev.get("Type") or "") == "Series")
                cur_is_series = (str(item_obj.get("Type") or "") == "Series")
                # Prefer items that have a Primary image, then prefer Series over Movie
                if (cur_has_img and not prev_has_img) or (cur_has_img == prev_has_img and cur_is_series and not prev_is_series):
                    by_name_key[key] = item_obj

            for itm in items:
                itype = str(itm.get("Type") or "")
                iid = str(itm.get("Id") or "")
                img_tags = itm.get("ImageTags") or {}
                if itype == "Season":
                    sid = str(itm.get("SeriesId") or "")
                    p_tag = str(img_tags.get("Primary") or "")
                    if sid and iid and p_tag and sid not in season_primary_by_series:
                        season_primary_by_series[sid] = (iid, p_tag)
                    continue
                if itype not in ("Series", "Movie"):
                    continue
                if iid:
                    by_id[iid] = itm
                sp = str(itm.get("Path") or "").strip()
                if sp:
                    by_path[os.path.abspath(sp)] = itm
                    sp_base = Path(sp).name
                    _put_name_key(self._normalize_match_key(sp_base, strip_season=False), itm)
                    _put_name_key(self._normalize_match_key(sp_base, strip_season=True), itm)
                for raw_field in (itm.get("Name"), itm.get("OriginalTitle")):
                    if raw_field:
                        _put_name_key(self._normalize_match_key(str(raw_field), strip_season=False), itm)
                        _put_name_key(self._normalize_match_key(str(raw_field), strip_season=True), itm)

            changed_any = False
            for loc_p, meta in list(self._path_map.items()):
                if not isinstance(meta, dict):
                    continue
                iid = str(meta.get("item_id") or "")
                itm = by_id.get(iid) or by_path.get(os.path.abspath(loc_p))
                if not itm:
                    meta_type = str(meta.get("item_type") or "")
                    if meta_type in ("Series", "Movie") or os.path.isdir(loc_p):
                        loc_base = Path(loc_p).name
                        k_full = self._normalize_match_key(loc_base, strip_season=False)
                        k_base = self._normalize_match_key(loc_base, strip_season=True)
                        itm = by_name_key.get(k_full) or by_name_key.get(k_base)
                if not itm:
                    continue
                if str(itm.get("Type") or "") not in ("Series", "Movie"):
                    continue
                srv_id = str(itm.get("Id") or iid)
                if srv_id and srv_id != iid:
                    meta["item_id"] = srv_id
                    changed_any = True
                img_tags = itm.get("ImageTags") or {}
                srv_p_tag = str(img_tags.get("Primary") or "")
                poster_fetch_id = srv_id
                poster_fetch_tag = srv_p_tag
                if not poster_fetch_tag and srv_id in season_primary_by_series:
                    poster_fetch_id, poster_fetch_tag = season_primary_by_series[srv_id]
                bd_tags = itm.get("BackdropImageTags") or itm.get("ParentBackdropImageTags") or []
                srv_b_tag = str(bd_tags[0] or "") if bd_tags else ""

                old_p = str(meta.get("poster") or "")
                old_p_tag = str(meta.get("poster_tag") or "")
                poster_exists = bool(old_p and os.path.exists(old_p))
                if not force and poster_exists and old_p_tag == "" and poster_fetch_tag:
                    # Legacy entry already has a valid poster on disk — backfill tag without re-downloading!
                    meta["poster_tag"] = poster_fetch_tag
                    changed_any = True
                    need_poster = False
                else:
                    need_poster = bool(poster_fetch_tag) and (
                        force or (not poster_exists) or (old_p_tag != "" and old_p_tag != poster_fetch_tag)
                    )

                old_b = str(meta.get("backdrop") or "")
                old_b_tag = str(meta.get("backdrop_tag") or "")
                bd_exists = bool(old_b and os.path.exists(old_b))
                if not force and bd_exists and old_b_tag == "" and srv_b_tag:
                    meta["backdrop_tag"] = srv_b_tag
                    changed_any = True
                    need_bd = False
                else:
                    need_bd = bool(bd_tags) and (force or (not bd_exists) or (old_b_tag != "" and old_b_tag != srv_b_tag))

                if need_poster:
                    new_p = self._ensure_poster_cached(
                        poster_fetch_id,
                        fallback_series_id=srv_id,
                        is_poster_target=True,
                        poster_tag=poster_fetch_tag,
                        force_redownload=force
                    )
                    if new_p and os.path.exists(new_p):
                        meta["poster"] = new_p
                        meta["poster_tag"] = poster_fetch_tag
                        meta["updated_ts"] = now_t
                        updated[loc_p] = meta
                        changed_any = True
                if need_bd:
                    new_b = self._ensure_backdrop_cached(
                        srv_id,
                        backdrop_tag=srv_b_tag,
                        force_redownload=force
                    )
                    if new_b and os.path.exists(new_b):
                        meta["backdrop"] = new_b
                        meta["backdrop_tag"] = srv_b_tag
                        meta["updated_ts"] = now_t
                        updated[loc_p] = meta
                        changed_any = True

            self._last_poster_refresh_ts = now_t
            if changed_any:
                self.save_cache()
        except Exception as exc:
            self.sync_logger.log("ERR", "POSTER_REFRESH", f"refresh_cached_posters_sync failed: {exc}", sig="poster_refresh_exc")
        return updated

    @staticmethod
    def _parse_folder_season_hint(folder_name: str):
        s = str(folder_name or "")
        m = re.search(r'(?:season|s)\s*0*(\d{1,2})\b', s, flags=re.I)
        if m:
            return int(m.group(1))
        m_ord = re.search(r'\b0*(\d{1,2})(?:st|nd|rd|th)\s+season\b', s, flags=re.I)
        if m_ord:
            return int(m_ord.group(1))
        m_roman = re.search(r'\bseason\s+(ii|iii|iv|v|vi|i)\b', s, flags=re.I)
        if m_roman:
            rmap = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6}
            return rmap.get(m_roman.group(1).lower())
        m_part = re.search(r'\b(?:part|cour)\s*0*(\d{1,2})\b', s, flags=re.I)
        if m_part:
            return int(m_part.group(1))
        return None

    def _fetch_episodes_for_show(self, uid: str, series_id: str, season_id: str = "", source_label: str = "") -> list:
        if not uid or not series_id:
            return []
        params = {"UserId": uid, "Fields": FIELDS}
        if season_id:
            params["SeasonId"] = season_id
        ep_res = self.session.get(
            f"{self.api_url}/Shows/{series_id}/Episodes",
            params=params,
            timeout=4.5
        )
        if ep_res.status_code != 200:
            self.sync_logger.log(
                "HTTP",
                "EPISODE_FETCH",
                f"{source_label} GET /Shows/{series_id}/Episodes returned HTTP {ep_res.status_code}",
                sig=f"ep_fetch_http_{series_id}_{ep_res.status_code}"
            )
            return []
        items = ep_res.json().get("Items", []) or []
        if not items and season_id:
            # Retry without SeasonId filter (Jellyfin anime folders often flatten or mis-assign SeasonId)
            ep_res2 = self.session.get(
                f"{self.api_url}/Shows/{series_id}/Episodes",
                params={"UserId": uid, "Fields": FIELDS},
                timeout=4.5
            )
            if ep_res2.status_code == 200:
                items = ep_res2.json().get("Items", []) or []
                self.sync_logger.log(
                    "INFO",
                    "EPISODE_FETCH",
                    f"{source_label} SeasonId={season_id} returned 0; retry all-seasons for series={series_id} returned {len(items)}"
                )
                return items
        self.sync_logger.log(
            "INFO",
            "EPISODE_FETCH",
            f"{source_label} series={series_id} season={season_id or '*'} -> {len(items)} episodes"
        )
        return items

    def _build_episode_indexes(self, server_items: list) -> tuple:
        by_exact_path = {}
        by_filename = {}
        by_season_ep = {}
        by_ep_number = {}
        by_clean_title = {}
        for itm in server_items:
            srv_p = str(itm.get("Path") or "").strip()
            if srv_p:
                norm_srv = os.path.abspath(srv_p)
                by_exact_path[norm_srv] = itm
                by_filename[Path(norm_srv).name] = itm
            ep_idx = itm.get("IndexNumber")
            sn_idx = itm.get("ParentIndexNumber")
            if ep_idx is not None and str(itm.get("Type") or "") == "Episode":
                try:
                    e_i = int(ep_idx)
                    if sn_idx is not None:
                        by_season_ep.setdefault((int(sn_idx), e_i), itm)
                    by_ep_number.setdefault(e_i, itm)
                except Exception:
                    pass
            for t_field in (itm.get("Name"), itm.get("OriginalTitle")):
                if t_field:
                    ck = self._normalize_match_key(str(t_field), strip_season=True)
                    if ck:
                        by_clean_title[ck] = itm
        return by_exact_path, by_filename, by_season_ep, by_ep_number, by_clean_title

    def _match_local_videos_against_items(
        self,
        local_video_files: dict,
        server_items: list,
        is_movie_folder: bool,
        folder_season_hint
    ) -> tuple:
        by_exact_path, by_filename, by_season_ep, by_ep_number, by_clean_title = self._build_episode_indexes(server_items)
        hits = {}
        misses = []
        for loc_abs, loc_name in local_video_files.items():
            matched_itm = by_exact_path.get(loc_abs) or by_filename.get(loc_name)
            match_how = "path" if matched_itm else ""
            loc_sn, loc_ep_f, loc_ep_s = self.parse_season_episode(loc_name)
            eff_sn = loc_sn if loc_sn is not None else folder_season_hint
            if not matched_itm and not is_movie_folder:
                if loc_ep_f is not None and float(loc_ep_f).is_integer():
                    ep_int = int(loc_ep_f)
                    if eff_sn is not None:
                        matched_itm = by_season_ep.get((eff_sn, ep_int))
                        if matched_itm:
                            match_how = f"S{eff_sn}E{ep_int}"
                    if not matched_itm:
                        matched_itm = by_ep_number.get(ep_int)
                        if matched_itm:
                            match_how = f"E{ep_int}"
            if not matched_itm and is_movie_folder:
                stem_key = self._normalize_match_key(Path(loc_name).stem, strip_season=True)
                matched_itm = by_clean_title.get(stem_key)
                if matched_itm:
                    match_how = "title"
            if matched_itm:
                hits[loc_abs] = (matched_itm, match_how)
            else:
                if not server_items:
                    reason = "no_server_items"
                elif not is_movie_folder and loc_ep_f is None:
                    reason = "parse_failed"
                elif is_movie_folder:
                    reason = "movie_title_mismatch"
                else:
                    reason = "episode_number_not_found"
                misses.append({
                    "path": loc_abs,
                    "name": loc_name,
                    "parsed_s": loc_sn,
                    "eff_s": eff_sn,
                    "parsed_e": loc_ep_f,
                    "ep_str": loc_ep_s,
                    "reason": reason,
                })
        return hits, misses

    def _fetch_all_shows_for_fallback(self, uid: str) -> tuple:
        sr_res = self.session.get(
            f"{self.api_url}/Users/{uid}/Items",
            params={
                "IncludeItemTypes": "Series,Season,Movie",
                "Recursive": "true",
                "Fields": FIELDS,
                "Limit": 2000
            },
            timeout=5.0
        )
        if sr_res.status_code != 200:
            self.sync_logger.log(
                "HTTP",
                "SHOWS_LIST",
                f"GET /Users/{{uid}}/Items (Series,Season,Movie) returned HTTP {sr_res.status_code}",
                sig=f"shows_list_http_{sr_res.status_code}"
            )
            return [], {}, {}
        all_shows = sr_res.json().get("Items", []) or []
        shows_by_path = {}
        shows_by_key = {}
        for sh in all_shows:
            sp = str(sh.get("Path") or "").strip()
            if sp:
                shows_by_path[os.path.abspath(sp)] = sh
            for raw_field in (sh.get("Name"), sh.get("OriginalTitle")):
                if not raw_field:
                    continue
                k_full = self._normalize_match_key(str(raw_field), strip_season=False)
                k_base = self._normalize_match_key(str(raw_field), strip_season=True)
                if k_full and (k_full not in shows_by_key or sh.get("Type") == "Series"):
                    shows_by_key[k_full] = sh
                if k_base and (k_base not in shows_by_key or sh.get("Type") == "Series"):
                    shows_by_key[k_base] = sh
        return all_shows, shows_by_path, shows_by_key

    def sync_directory_items_sync(self, folder_path: str, local_entries: list, force: bool = False) -> dict:
        self.reload_cache_from_disk()
        folder_abs = os.path.abspath(folder_path)
        folder_name = Path(folder_abs).name
        if not self._can_attempt_network():
            self.sync_logger.log(
                "WARN",
                "FOLDER_SYNC",
                f"Skipped '{folder_name}' (enabled={self.is_enabled}, online={self._server_online})",
                sig="sync_skip_offline"
            )
            return {}
        if not force and self.is_folder_in_sync_cooldown(folder_abs, cooldown_sec=180.0):
            return {}
        self._sync_cooldown_map[folder_abs] = time.time()

        uid = self.ensure_user_id()
        if not uid:
            self.sync_logger.log("ERR", "FOLDER_SYNC", f"No user_id available while syncing '{folder_name}'", sig="sync_no_uid")
            return {}
        local_video_files = {
            os.path.abspath(e["path"]): e["name"]
            for e in local_entries
            if not e.get("is_dir")
        }
        local_subfolders = {
            os.path.abspath(e["path"]): e["name"]
            for e in local_entries
            if e.get("is_dir")
        }
        if not local_video_files and not local_subfolders:
            return {}

        self.sync_logger.log(
            "INFO",
            "FOLDER_SYNC",
            f"Syncing '{folder_name}' | dirs={len(local_subfolders)} files={len(local_video_files)} force={force}"
        )

        self._update_headers()
        matched_results = {}
        all_shows_cache = None

        try:
            if local_subfolders:
                all_shows, shows_by_path, shows_by_key = self._fetch_all_shows_for_fallback(uid)
                all_shows_cache = (all_shows, shows_by_path, shows_by_key)
                if all_shows:
                    for sub_abs, sub_name in local_subfolders.items():
                        cached_existing = self.get_cached_item(sub_abs)
                        matched_sh = self._match_subfolder_to_show(
                            sub_abs, sub_name, all_shows, shows_by_path, shows_by_key, uid
                        )
                        if matched_sh:
                            srv_p_tag = str((matched_sh.get("ImageTags") or {}).get("Primary") or "")
                            srv_bd_tags = matched_sh.get("BackdropImageTags") or matched_sh.get("ParentBackdropImageTags") or []
                            srv_b_tag = str(srv_bd_tags[0] or "") if srv_bd_tags else ""
                            poster_ok = bool(cached_existing and cached_existing.get("poster") and os.path.exists(cached_existing["poster"]))
                            tags_match = bool(
                                cached_existing
                                and cached_existing.get("poster_tag", "") == srv_p_tag
                                and cached_existing.get("backdrop_tag", "") == srv_b_tag
                            )
                            if not force and poster_ok and tags_match:
                                matched_results[sub_abs] = cached_existing
                                continue
                            sub_meta = self._extract_item_metadata(matched_sh, fetch_poster=True)
                            if cached_existing:
                                if not sub_meta.get("poster"):
                                    old_p = str(cached_existing.get("poster") or "")
                                    if old_p and os.path.exists(old_p):
                                        sub_meta["poster"] = old_p
                                        sub_meta["poster_tag"] = str(cached_existing.get("poster_tag") or "")
                                if not sub_meta.get("backdrop"):
                                    old_b = str(cached_existing.get("backdrop") or "")
                                    if old_b and os.path.exists(old_b):
                                        sub_meta["backdrop"] = old_b
                                        sub_meta["backdrop_tag"] = str(cached_existing.get("backdrop_tag") or "")
                            self._path_map[sub_abs] = sub_meta
                            matched_results[sub_abs] = sub_meta
                        else:
                            self.sync_logger.log(
                                "UNMATCHED",
                                "SUBFOLDER",
                                f"local='{sub_name}' norm_key='{self._normalize_match_key(sub_name, strip_season=True)}' total_server_shows={len(all_shows)}",
                                sig=f"unmatched_sub:{sub_abs}"
                            )
                            if cached_existing and cached_existing.get("poster") and os.path.exists(cached_existing["poster"]):
                                matched_results[sub_abs] = cached_existing

            if local_video_files:
                is_movie_folder = any(e.get("is_movie_item") for e in local_entries if not e.get("is_dir"))
                server_items = []
                folder_season_hint = self._parse_folder_season_hint(folder_name)

                if is_movie_folder:
                    m_res = self.session.get(
                        f"{self.api_url}/Users/{uid}/Items",
                        params={
                            "IncludeItemTypes": "Movie",
                            "Recursive": "true",
                            "Fields": FIELDS,
                            "Limit": 1500
                        },
                        timeout=5.0
                    )
                    if m_res.status_code == 200:
                        server_items.extend(m_res.json().get("Items", []))
                        self.sync_logger.log("INFO", "MOVIE_FETCH", f"Fetched {len(server_items)} movies for '{folder_name}'")
                    else:
                        self.sync_logger.log("HTTP", "MOVIE_FETCH", f"GET Movies returned HTTP {m_res.status_code}", sig=f"movie_http_{m_res.status_code}")
                else:
                    # Tier 1: Reuse already-cached folder/parent item_id (fastest & fixes poster-synced-but-no-episodes!)
                    cached_folder = self.get_cached_item(folder_abs)
                    parent_abs = os.path.dirname(folder_abs)
                    cached_parent = self.get_cached_item(parent_abs) if parent_abs and parent_abs != folder_abs else {}
                    if cached_folder and cached_folder.get("item_id"):
                        cf_type = str(cached_folder.get("item_type") or "")
                        if cf_type == "Series":
                            server_items.extend(self._fetch_episodes_for_show(uid, cached_folder["item_id"], source_label="Tier1(cached_folder_series)"))
                        elif cf_type == "Season" and cached_folder.get("series_id"):
                            server_items.extend(self._fetch_episodes_for_show(uid, cached_folder["series_id"], season_id=cached_folder["item_id"], source_label="Tier1(cached_folder_season)"))
                    if not server_items and cached_parent and cached_parent.get("item_id"):
                        cp_type = str(cached_parent.get("item_type") or "")
                        if cp_type == "Series":
                            server_items.extend(self._fetch_episodes_for_show(uid, cached_parent["item_id"], source_label="Tier1(cached_parent_series)"))

                    # Tier 2: SearchTerm lookup
                    if not server_items:
                        search_terms = [
                            self._clean_search_title(folder_name, strip_season=True),
                            self._clean_search_title(folder_name, strip_season=False)
                        ]
                        parent_name = Path(folder_abs).parent.name
                        if folder_name.lower().startswith(("season", "s0", "s1", "s2", "specials", "ova", "part", "cour")) and parent_name:
                            search_terms.insert(0, self._clean_search_title(parent_name, strip_season=True))

                        seen_terms = set()
                        for clean_term in search_terms:
                            if not clean_term or clean_term in seen_terms:
                                continue
                            seen_terms.add(clean_term)
                            s_res = self.session.get(
                                f"{self.api_url}/Users/{uid}/Items",
                                params={
                                    "SearchTerm": clean_term,
                                    "IncludeItemTypes": "Series,Movie",
                                    "Recursive": "true",
                                    "Fields": FIELDS,
                                    "Limit": 20
                                },
                                timeout=3.5
                            )
                            if s_res.status_code != 200:
                                self.sync_logger.log(
                                    "HTTP",
                                    "SEARCH",
                                    f"SearchTerm='{clean_term}' for '{folder_name}' returned HTTP {s_res.status_code}",
                                    sig=f"search_http_{s_res.status_code}"
                                )
                                continue
                            candidates = s_res.json().get("Items", []) or []
                            cand_summary = ", ".join(f"{c.get('Type')}:{c.get('Name')}" for c in candidates[:5])
                            self.sync_logger.log(
                                "INFO",
                                "SEARCH",
                                f"folder='{folder_name}' term='{clean_term}' -> {len(candidates)} candidate(s) [{cand_summary}]"
                            )
                            for cand in candidates:
                                c_path = str(cand.get("Path") or "")
                                c_type = cand.get("Type")
                                if c_path and os.path.abspath(c_path) == folder_abs:
                                    folder_meta = self._extract_item_metadata(cand, fetch_poster=True)
                                    self._path_map[folder_abs] = folder_meta
                                    matched_results[folder_abs] = folder_meta

                                if c_type == "Series":
                                    server_items.extend(self._fetch_episodes_for_show(uid, cand["Id"], source_label=f"Tier2(search='{clean_term}')"))
                                elif c_type == "Movie":
                                    server_items.append(cand)
                            if server_items:
                                break

                        if not server_items and search_terms:
                            res = self.session.get(
                                f"{self.api_url}/Users/{uid}/Items",
                                params={
                                    "SearchTerm": search_terms[0],
                                    "IncludeItemTypes": "Episode,Movie",
                                    "Recursive": "true",
                                    "Fields": FIELDS,
                                    "Limit": 150
                                },
                                timeout=3.5
                            )
                            if res.status_code == 200:
                                extra_items = res.json().get("Items", []) or []
                                server_items.extend(extra_items)
                                self.sync_logger.log(
                                    "INFO",
                                    "SEARCH_FALLBACK",
                                    f"Direct Episode/Movie search term='{search_terms[0]}' -> {len(extra_items)} items"
                                )
                            else:
                                self.sync_logger.log(
                                    "HTTP",
                                    "SEARCH_FALLBACK",
                                    f"Direct Episode/Movie search term='{search_terms[0]}' returned HTTP {res.status_code}",
                                    sig=f"search_fb_http_{res.status_code}"
                                )

                hits, misses = self._match_local_videos_against_items(
                    local_video_files, server_items, is_movie_folder, folder_season_hint
                )

                # Tier 3: Full all-shows path/title/OriginalTitle fallback if 0 episodes matched!
                if not is_movie_folder and not hits:
                    self.sync_logger.log(
                        "WARN",
                        "EPISODE_FALLBACK",
                        f"0/{len(local_video_files)} matched for '{folder_name}' (initial server_items={len(server_items)}); trying Tier3 all-shows match",
                        sig=f"tier3_fb:{folder_abs}"
                    )
                    if all_shows_cache is None:
                        all_shows_cache = self._fetch_all_shows_for_fallback(uid)
                    all_shows, shows_by_path, shows_by_key = all_shows_cache
                    if all_shows:
                        fb_show = self._match_subfolder_to_show(
                            folder_abs, folder_name, all_shows, shows_by_path, shows_by_key, uid
                        )
                        if not fb_show:
                            parent_abs = os.path.dirname(folder_abs)
                            parent_name = Path(parent_abs).name
                            if parent_abs and parent_abs != folder_abs and parent_name:
                                fb_show = self._match_subfolder_to_show(
                                    parent_abs, parent_name, all_shows, shows_by_path, shows_by_key, uid
                                )
                        if fb_show:
                            fb_type = str(fb_show.get("Type") or "")
                            fb_id = str(fb_show.get("Id") or "")
                            fb_series_id = str(fb_show.get("SeriesId") or "") if fb_type == "Season" else fb_id
                            fb_season_id = fb_id if fb_type == "Season" else ""
                            fb_meta = self._extract_item_metadata(fb_show, fetch_poster=True)
                            self._path_map[folder_abs] = fb_meta
                            matched_results[folder_abs] = fb_meta
                            fb_eps = self._fetch_episodes_for_show(uid, fb_series_id, season_id=fb_season_id, source_label=f"Tier3('{fb_show.get('Name')}')")
                            if fb_eps:
                                server_items = fb_eps
                                hits, misses = self._match_local_videos_against_items(
                                    local_video_files, server_items, is_movie_folder, folder_season_hint
                                )
                                self.sync_logger.log(
                                    "INFO",
                                    "EPISODE_FALLBACK",
                                    f"Tier3 recovered {len(hits)}/{len(local_video_files)} episodes for '{folder_name}' via '{fb_show.get('Name')}'"
                                )

                # Emit detailed diagnostic entries for every episode that remained unmatched
                if misses:
                    sample_eps = []
                    for s_itm in server_items[:5]:
                        sample_eps.append(
                            f"S{s_itm.get('ParentIndexNumber')}E{s_itm.get('IndexNumber')}='{s_itm.get('Name')}'({Path(str(s_itm.get('Path') or '')).name})"
                        )
                    sample_str = "; ".join(sample_eps) if sample_eps else "none"
                    for miss in misses[:25]:
                        self.sync_logger.log(
                            "UNMATCHED",
                            "EPISODE",
                            f"folder='{folder_name}' file='{miss['name']}' reason={miss['reason']} "
                            f"parsed=(S={miss['parsed_s']},effS={miss['eff_s']},E={miss['parsed_e']}) "
                            f"folder_hint=S{folder_season_hint} srv_count={len(server_items)} sample=[{sample_str}]",
                            sig=f"unmatched_ep:{miss['path']}:{miss['reason']}"
                        )
                    if len(misses) > 25:
                        self.sync_logger.log(
                            "WARN",
                            "EPISODE",
                            f"folder='{folder_name}' had {len(misses) - 25} additional unmatched files suppressed",
                            sig=f"unmatched_overflow:{folder_abs}"
                        )

                for loc_abs, (matched_itm, _match_how) in hits.items():
                    if matched_itm:
                        want_poster = is_movie_folder or (str(matched_itm.get("Type") or "") == "Movie")
                        meta = self._extract_item_metadata(matched_itm, fetch_poster=want_poster)
                        local_prog = self.config_mgr.get_media_progress(loc_abs)
                        local_pos = float(local_prog.get("position", 0.0) or 0.0)
                        local_dur = float(local_prog.get("duration", 0.0) or 0.0)
                        local_watched = bool(local_prog.get("watched", False))
                        local_ts = float(local_prog.get("updated_at", 0.0) or 0.0)
                        srv_ts = float(meta.get("server_updated_at", 0.0) or 0.0)
                        has_local_record = (local_ts > 0.0 or local_pos > 0.0 or local_watched)

                        # Newest-Wins bidirectional safety reconciliation
                        if has_local_record and local_ts > (srv_ts + 2.0):
                            eff_dur = local_dur if local_dur > 0 else (meta["duration"] if meta["duration"] > 0 else 100.0)
                            meta["position"] = local_pos
                            meta["duration"] = eff_dur
                            meta["watched"] = local_watched
                            meta["progress"] = 1.0 if local_watched else round(min(1.0, max(0.0, local_pos / eff_dur)), 4)
                            self._push_local_state_to_server_sync(uid, meta["item_id"], local_pos, eff_dur, local_watched)
                        elif srv_ts > (local_ts + 2.0):
                            eff_dur = meta["duration"] if meta["duration"] > 0 else (local_dur if local_dur > 0 else 100.0)
                            self.config_mgr.set_media_progress(
                                loc_abs,
                                meta["position"],
                                eff_dur,
                                watched=meta["watched"],
                                updated_at=srv_ts
                            )
                        else:
                            if local_watched != meta["watched"]:
                                if local_ts >= srv_ts and local_ts > 0:
                                    meta["watched"] = local_watched
                                    meta["progress"] = 1.0 if local_watched else 0.0
                                else:
                                    self.config_mgr.set_media_progress(
                                        loc_abs,
                                        meta["position"],
                                        meta["duration"] if meta["duration"] > 0 else 100.0,
                                        watched=meta["watched"],
                                        updated_at=srv_ts if srv_ts > 0 else time.time()
                                    )
                            elif not meta["watched"] and abs(local_pos - meta["position"]) > 3.0:
                                if local_pos > meta["position"]:
                                    eff_dur = local_dur if local_dur > 0 else (meta["duration"] if meta["duration"] > 0 else 100.0)
                                    meta["position"] = local_pos
                                    meta["duration"] = eff_dur
                                    meta["progress"] = round(min(1.0, local_pos / eff_dur), 4)
                                    self._push_local_state_to_server_sync(uid, meta["item_id"], local_pos, eff_dur, False)
                                else:
                                    eff_dur = meta["duration"] if meta["duration"] > 0 else (local_dur if local_dur > 0 else 100.0)
                                    self.config_mgr.set_media_progress(
                                        loc_abs,
                                        meta["position"],
                                        eff_dur,
                                        watched=False,
                                        updated_at=srv_ts if srv_ts > 0 else time.time()
                                    )

                        self._path_map[loc_abs] = meta
                        matched_results[loc_abs] = meta

            if matched_results:
                self.save_cache()
            self._server_online = True
        except Exception as exc:
            self._server_online = False
            self._last_fail_ts = time.time()
            self.sync_logger.log("ERR", "FOLDER_SYNC", f"Exception syncing '{folder_name}': {exc}", sig=f"sync_exc:{folder_abs}")

        return matched_results

    def resolve_item_for_playback_sync(self, file_path: str) -> dict:
        norm_p = os.path.abspath(file_path)
        cached = self._path_map.get(norm_p, {})

        if self._can_attempt_network():
            uid = self.ensure_user_id()
            if uid:
                self._update_headers()
                try:
                    item_id = cached.get("item_id", "")
                    if item_id:
                        res = self.session.get(
                            f"{self.api_url}/Users/{uid}/Items/{item_id}",
                            params={"Fields": FIELDS},
                            timeout=2.0
                        )
                        if res.status_code == 200:
                            rj = res.json()
                            is_mov = (str(rj.get("Type") or "") == "Movie")
                            cached = self._extract_item_metadata(rj, fetch_poster=is_mov)
                            self._path_map[norm_p] = cached
                            self.save_cache()
                        else:
                            self.sync_logger.log(
                                "HTTP",
                                "PLAYBACK_RESOLVE",
                                f"GET /Items/{item_id} for '{Path(norm_p).name}' returned HTTP {res.status_code}",
                                sig=f"pb_resolve_http_{res.status_code}"
                            )
                    else:
                        parent_dir = os.path.dirname(norm_p)
                        self.sync_directory_items_sync(parent_dir, [{"path": norm_p, "name": Path(norm_p).name, "is_dir": False}])
                        cached = self._path_map.get(norm_p, {})
                except Exception as exc:
                    self._server_online = False
                    self._last_fail_ts = time.time()
                    self.sync_logger.log(
                        "ERR",
                        "PLAYBACK_RESOLVE",
                        f"resolve_item_for_playback_sync failed for '{Path(norm_p).name}': {exc}",
                        sig=f"pb_resolve_exc:{norm_p}"
                    )

        if not cached or not cached.get("item_id"):
            return {}

        item_id = cached["item_id"]
        media_source_id = str(cached.get("media_source_id") or item_id)
        play_session_id = ""

        if self._can_attempt_network() and self.user_id:
            try:
                self._update_headers()
                pb_res = self.session.post(
                    f"{self.api_url}/Items/{item_id}/PlaybackInfo?UserId={self.user_id}",
                    json={"UserId": self.user_id, "MediaSourceId": media_source_id},
                    timeout=2.5
                )
                if pb_res.status_code == 200:
                    pb_json = pb_res.json()
                    play_session_id = str(pb_json.get("PlaySessionId") or "")
                    sources = pb_json.get("MediaSources") or []
                    if sources and sources[0] and sources[0].get("Id"):
                        media_source_id = str(sources[0]["Id"])
            except Exception:
                pass

        if not play_session_id:
            play_session_id = uuid.uuid4().hex

        stream_url = ""
        if self.is_enabled and self.stream_via_server and self._server_online:
            stream_url = (
                f"{self.api_url}/Videos/{item_id}/stream"
                f"?static=true&MediaSourceId={media_source_id}"
                f"&PlaySessionId={play_session_id}&api_key={self.api_token}"
            )

        return {
            **cached,
            "media_source_id": media_source_id,
            "stream_url": stream_url,
            "api_url": self.api_url,
            "api_token": self.api_token,
            "user_id": self.user_id,
            "play_session_id": play_session_id
        }

    def _push_local_state_to_server_sync(self, uid: str, item_id: str, pos_sec: float, dur_sec: float, watched: bool):
        if not uid or not item_id or not self._can_attempt_network():
            return
        try:
            self._update_headers()
            ticks = 0 if watched else int(max(0.0, float(pos_sec)) * 10_000_000)
            self.session.post(
                f"{self.api_url}/Users/{uid}/Items/{item_id}/UserData",
                json={"PlaybackPositionTicks": ticks, "Played": bool(watched)},
                timeout=2.5
            )
        except Exception:
            pass

    def mark_watched_async(self, file_path: str, watched: bool, thread_pool):
        if not self.is_enabled:
            return
        norm_p = os.path.abspath(file_path)

        def _worker():
            try:
                uid = self.ensure_user_id()
                if not uid:
                    return
                meta = self.get_cached_item(norm_p)
                if not meta or not meta.get("item_id"):
                    parent_dir = os.path.dirname(norm_p)
                    self.sync_directory_items_sync(parent_dir, [{"path": norm_p, "name": Path(norm_p).name, "is_dir": False}])
                    meta = self.get_cached_item(norm_p)
                item_id = (meta or {}).get("item_id", "")
                if not item_id:
                    return

                self._update_headers()
                played_url = f"{self.api_url}/Users/{uid}/PlayedItems/{item_id}"
                userdata_url = f"{self.api_url}/Users/{uid}/Items/{item_id}/UserData"

                if watched:
                    self.session.post(played_url, timeout=3.0)
                    self.session.post(
                        userdata_url,
                        json={"PlaybackPositionTicks": 0, "Played": True},
                        timeout=3.0
                    )
                else:
                    self.session.delete(played_url, timeout=3.0)
                    self.session.post(
                        userdata_url,
                        json={"PlaybackPositionTicks": 0, "Played": False},
                        timeout=3.0
                    )
                    self.session.delete(
                        f"{self.api_url}/Users/{uid}/PlayingItems/{item_id}/Progress",
                        timeout=2.5
                    )

                now_ts = time.time()
                if norm_p in self._path_map:
                    self._path_map[norm_p]["watched"] = bool(watched)
                    self._path_map[norm_p]["position"] = 0.0
                    self._path_map[norm_p]["progress"] = 1.0 if watched else 0.0
                    self._path_map[norm_p]["server_updated_at"] = round(now_ts, 2)
                    self.save_cache()
            except Exception:
                pass

        thread_pool.start(_worker)

    @staticmethod
    def _is_file_actively_downloading(file_path: str) -> bool:
        """Returns True if aria2/DMAN/browser has an active partial-download sidecar next to this file."""
        for suffix in (".aria2", ".part", ".crdownload", ".tmp", ".!qb"):
            if os.path.exists(file_path + suffix):
                return True
        return False

    def format_iosd_media_title(self, file_path: str, airing_ep_titles: dict = None, is_movie: bool = False) -> str:
        """
        Formats the exact canonical title string consumed by mpv's iosd/lib/utils.lua:
        - Episodes: "Series Name • EP X • Clean Episode Title" (or "Series Name • EP X")
        - Movies:   "Movie Title (Year)"
        """
        lp = os.path.abspath(file_path)
        p_obj = Path(lp)
        c_meta = self._path_map.get(lp, {})
        is_mov = bool(is_movie or c_meta.get("item_type") == "Movie")

        if is_mov:
            mov_t = str(c_meta.get("title") or "").strip()
            if not mov_t:
                mov_t = self._clean_search_title(p_obj.stem, strip_season=False) or p_obj.stem
            return mov_t.replace("\n", " ").replace("\r", " ").strip()

        parent_meta = self._path_map.get(str(p_obj.parent), {})
        if not parent_meta and self.is_season_folder_name(p_obj.parent.name):
            parent_meta = self._path_map.get(str(p_obj.parent.parent), {})

        series_name = str(c_meta.get("series_name") or parent_meta.get("title") or "").strip()
        if not series_name:
            raw_dir = p_obj.parent.parent.name if self.is_season_folder_name(p_obj.parent.name) else p_obj.parent.name
            series_name = self._clean_search_title(raw_dir, strip_season=True) or raw_dir

        _, parsed_ep_f, parsed_ep_s = self.parse_season_episode(p_obj.name)
        jf_ep_idx = c_meta.get("index_number")
        if jf_ep_idx is not None:
            ep_str = str(int(jf_ep_idx))
        elif parsed_ep_s:
            ep_str = parsed_ep_s
        else:
            ep_str = ""

        ep_title = str(c_meta.get("title") or "").strip()
        if not ep_title and airing_ep_titles and ep_str:
            ep_title = str(airing_ep_titles.get(ep_str) or "").strip()

        # Sanitize redundant "Series Name - " or "EP X - " prefixes from episode title so iOSD never duplicates them
        if ep_title:
            if series_name and ep_title.lower().startswith(series_name.lower()):
                ep_title = re.sub(r'^[\s\-\:•\.]+', '', ep_title[len(series_name):]).strip()
            ep_title = re.sub(
                r'^(?:[Ss]\d{1,2}[\s\._\-]*[Ee]\d+(?:\.\d)?|[Ee][Pp]?(?:isode)?\s*\d+(?:\.\d)?|#?\d+(?:\.\d)?)\s*[\-\:•\.]+\s*',
                '',
                ep_title,
                flags=re.I
            ).strip()
            if ep_title.lower() == series_name.lower() or re.fullmatch(r'(?:ep(?:isode)?\s*)?\d+(?:\.\d)?', ep_title, flags=re.I):
                ep_title = ""

        parts = []
        if series_name:
            parts.append(series_name)
        if ep_str:
            parts.append(f"EP {ep_str}")
        if ep_title:
            parts.append(ep_title)

        return " • ".join(parts).replace("\n", " ").replace("\r", " ").strip()

    def build_playlist_for_folder(
        self,
        clicked_file: str,
        ordered_local_files: list,
        base_id: str = "",
        airing_ep_titles: dict = None,
        is_movie: bool = False
    ) -> tuple:
        clicked_abs = os.path.abspath(clicked_file)
        if not ordered_local_files:
            ordered_local_files = [clicked_abs]

        # Deduplicate & skip actively downloading partial files (unless explicitly clicked by user)
        deduped = []
        seen = set()
        for f in ordered_local_files:
            ap = os.path.abspath(f)
            if ap in seen or not os.path.isfile(ap):
                continue
            if ap != clicked_abs and self._is_file_actively_downloading(ap):
                continue
            seen.add(ap)
            deduped.append(ap)
        if clicked_abs not in seen and os.path.isfile(clicked_abs):
            deduped.append(clicked_abs)

        # Sort episodes primarily by Episode Number inside the same folder so mixed fansub season tags
        # (e.g. S01E05 alongside S06E09 in the same folder) stay in exact episode order!
        if not is_movie and len(deduped) > 1:
            def _ep_sort_key(fp: str):
                c_meta = self._path_map.get(fp, {})
                p_sn, p_ep_f, _ = self.parse_season_episode(os.path.basename(fp))
                ep = c_meta.get("index_number")
                ep_val = float(ep) if ep is not None else (p_ep_f if p_ep_f is not None else float("inf"))
                sn = c_meta.get("season_number")
                sn_val = int(sn) if sn is not None else (p_sn if p_sn is not None else 1)
                nat = [int(c) if c.isdecimal() else c for c in re.split(r'(\d+)', os.path.basename(fp).lower())]
                return (0 if ep_val != float("inf") else 1, ep_val, sn_val, nat)
            deduped.sort(key=_ep_sort_key)

        try:
            start_idx = deduped.index(clicked_abs)
        except ValueError:
            deduped.insert(0, clicked_abs)
            start_idx = 0

        stream_to_local = {}
        m3u_lines = ["#EXTM3U"]
        use_http_stream = bool(self.is_enabled and self.stream_via_server and self._server_online)

        for lp in deduped:
            c_meta = self._path_map.get(lp, {})
            iid = c_meta.get("item_id", "")

            clean_extinf = self.format_iosd_media_title(lp, airing_ep_titles=airing_ep_titles, is_movie=is_movie)
            if clean_extinf:
                m3u_lines.append(f"#EXTINF:-1,{clean_extinf}")

            if use_http_stream and iid:
                ms_id = c_meta.get("media_source_id", iid)
                s_url = (
                    f"{self.api_url}/Videos/{iid}/stream"
                    f"?static=true&MediaSourceId={ms_id}&api_key={self.api_token}"
                )
                m3u_lines.append(s_url)
                stream_to_local[s_url] = lp
            else:
                m3u_lines.append(lp)

        xdg_run = os.environ.get("XDG_RUNTIME_DIR", "")
        if xdg_run and os.path.isdir(xdg_run):
            rt_dir = Path(xdg_run) / "find"
        else:
            rt_dir = Path("/tmp") / f"find_runtime_{os.getuid()}"
        rt_dir.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(rt_dir, 0o700)
        except OSError:
            pass

            # Keep raw local absolute paths in M3U8 (all start with '/' so never treated as '#' comments)
            # so mpv & iosd get exact local paths without URL-encoding mismatches.
            m3u_name = f"{base_id or ('find_pl_' + str(int(time.time())))}.m3u8"
            m3u_path = str(rt_dir / m3u_name)
            try:
                with open(m3u_path, "w", encoding="utf-8") as f:
                    f.write("\n".join(m3u_lines) + "\n")
                try:
                    os.chmod(m3u_path, 0o600)
                except OSError:
                    pass
                return m3u_path, start_idx, stream_to_local, deduped
            except Exception:
                return clicked_abs, 0, stream_to_local, deduped


    @staticmethod
    def _write_rounded_bgra_thumb(src_img_path: str, dest_bgra: Path, target_w: int = 120, target_h: int = 68) -> bool:
        if rust_bridge.HAS_RUST_CORE:
            try:
                return rust_bridge.write_rounded_bgra_thumb(src_img_path, str(dest_bgra), target_w, target_h)
            except Exception:
                pass
        try:
            with Image.open(src_img_path) as im:
                im_rgba = ImageOps.fit(im.convert("RGBA"), (target_w, target_h), method=Image.Resampling.LANCZOS)
                scale = 2
                mask = Image.new("L", (target_w * scale, target_h * scale), 0)
                draw = ImageDraw.Draw(mask)
                radius = max(8, int(min(target_w, target_h) * 0.14)) * scale
                draw.rounded_rectangle((0, 0, target_w * scale - 1, target_h * scale - 1), radius=radius, fill=255)
                mask = mask.resize((target_w, target_h), Image.Resampling.LANCZOS)
                im_rgba.putalpha(mask)
                r, g, b, a = im_rgba.split()
                bgra_bytes = Image.merge("RGBA", (b, g, r, a)).tobytes()
                tmp = dest_bgra.with_suffix(".tmp")
                with open(tmp, "wb") as f:
                    f.write(bgra_bytes)
                os.replace(tmp, dest_bgra)
                return True
        except Exception:
            return False

    def build_sorted_m3u8_playlist(
        self,
        clicked_file: str,
        raw_local_files: list,
        base_id: str = "",
        airing_ep_titles: dict = None,
        is_movie: bool = False
    ) -> tuple:
        """
        Clean, guaranteed-return playlist builder:
        - Filters out actively downloading files (.aria2/.part/.tmp).
        - Sorts episodes strictly by (Episode Number, Season Number, Natural Filename).
        - Writes UTF-8 M3U8 with exact local paths and clean #EXTINF titles.
        Returns (m3u_path_or_file, start_idx, stream_to_local, sorted_files).
        """
        clicked_abs = os.path.abspath(clicked_file)
        deduped = []
        seen = set()
        for f in (raw_local_files or [clicked_abs]):
            ap = os.path.abspath(f)
            if ap in seen or not os.path.isfile(ap):
                continue
            if ap != clicked_abs and self._is_file_actively_downloading(ap):
                continue
            seen.add(ap)
            deduped.append(ap)
        if clicked_abs not in seen and os.path.isfile(clicked_abs):
            deduped.append(clicked_abs)

        if not is_movie and len(deduped) > 1:
            def _ep_sort_key(fp: str):
                c_meta = self._path_map.get(fp, {})
                p_sn, p_ep_f, _ = self.parse_season_episode(os.path.basename(fp))
                ep = c_meta.get("index_number")
                ep_val = float(ep) if ep is not None else (p_ep_f if p_ep_f is not None else float("inf"))
                sn = c_meta.get("season_number")
                sn_val = int(sn) if sn is not None else (p_sn if p_sn is not None else 1)
                nat = [int(c) if c.isdecimal() else c for c in re.split(r'(\d+)', os.path.basename(fp).lower())]
                return (0 if ep_val != float("inf") else 1, ep_val, sn_val, nat)
            deduped.sort(key=_ep_sort_key)

        try:
            start_idx = deduped.index(clicked_abs)
        except ValueError:
            deduped.insert(0, clicked_abs)
            start_idx = 0

        if is_movie or len(deduped) <= 1:
            return clicked_abs, 0, {}, deduped

        stream_to_local = {}
        m3u_lines = ["#EXTM3U"]
        use_http_stream = bool(self.is_enabled and self.stream_via_server and self._server_online)

        for lp in deduped:
            c_meta = self._path_map.get(lp, {})
            iid = c_meta.get("item_id", "")
            clean_extinf = self.format_iosd_media_title(lp, airing_ep_titles=airing_ep_titles, is_movie=False)
            if clean_extinf:
                m3u_lines.append(f"#EXTINF:-1,{clean_extinf}")
            if use_http_stream and iid:
                ms_id = c_meta.get("media_source_id", iid)
                s_url = (
                    f"{self.api_url}/Videos/{iid}/stream"
                    f"?static=true&MediaSourceId={ms_id}&api_key={self.api_token}"
                )
                m3u_lines.append(s_url)
                stream_to_local[s_url] = lp
            else:
                m3u_lines.append(lp)

        xdg_run = os.environ.get("XDG_RUNTIME_DIR", "")
        rt_dir = (Path(xdg_run) / "find") if (xdg_run and os.path.isdir(xdg_run)) else (Path("/tmp") / f"find_runtime_{os.getuid()}")
        rt_dir.mkdir(parents=True, exist_ok=True)
        m3u_path = str(rt_dir / f"{base_id or ('find_pl_' + str(int(time.time())))}.m3u8")
        try:
            with open(m3u_path, "w", encoding="utf-8") as f:
                f.write("\n".join(m3u_lines) + "\n")
            try:
                os.chmod(m3u_path, 0o600)
            except OSError:
                pass
            return m3u_path, start_idx, stream_to_local, deduped
        except Exception:
            return clicked_abs, 0, stream_to_local, deduped

    @staticmethod
    def _sanitize_episode_title(raw_title: str, series_name: str = "") -> str:
        t = str(raw_title or "").strip()
        if not t:
            return ""
        # Drop pure release-group tags like "[DKB Team]" or "(SubsPlease)"
        if re.fullmatch(r'[\[\(][^\]\)]+[\]\)]', t):
            return ""
        # Handle raw scene-style dot names like "JoJos.Bizarre.Adventure.S06E07.Tusk.Part.1"
        m_scene = re.search(r'[Ss]\d{1,2}[Ee]\d+(?:\.\d)?[\s\._\-]*(.*)$', t)
        if m_scene:
            tail = re.sub(r'[\._]+', ' ', m_scene.group(1)).strip(" -•:")
            tail = re.sub(r'\b(?:\d{3,4}p|4K|WEB[\s\-]?DL|WEBRip|BluRay|x26[45]|HEVC|AV1|10bit|AAC.*|MULTi.*)\b', '', tail, flags=re.I).strip(" -•:")
            t = tail
        if not t:
            return ""
        if series_name and t.lower().startswith(series_name.lower()):
            t = re.sub(r'^[\s\-\:•\.]+', '', t[len(series_name):]).strip()
        t = re.sub(
            r'^(?:[Ss]\d{1,2}[\s\._\-]*[Ee]\d+(?:\.\d)?|[Ee][Pp]?(?:isode)?\s*\d+(?:\.\d)?|#?\d+(?:\.\d)?)\s*[\-\:•\.]+\s*',
            '',
            t,
            flags=re.I
        ).strip()
        if t.lower() == series_name.lower() or re.fullmatch(r'(?:ep(?:isode)?\s*)?\d+(?:\.\d)?', t, flags=re.I):
            return ""
        return t

    def prepare_mpv_thumbs_manifest(
        self,
        ordered_local_files: list,
        thumb_mgr,
        base_id: str,
        airing_ep_titles: dict = None
    ) -> str:
        """
        Exports Find's exact episode order, series name, clean episode titles, and rounded BGRA thumbnails
        into a single JSON manifest so MPV's iosd inherits everything directly from Find with 0ms lag.
        """
        if not ordered_local_files:
            return ""
        import hashlib
        xdg_run = os.environ.get("XDG_RUNTIME_DIR", "")
        rt_dir = (Path(xdg_run) / "find") if (xdg_run and os.path.isdir(xdg_run)) else (Path("/tmp") / f"find_runtime_{os.getuid()}")
        thumbs_dir = rt_dir / "mpv_thumbs"
        thumbs_dir.mkdir(parents=True, exist_ok=True)

        manifest = {
            "w": 120,
            "h": 68,
            "series_name": "",
            "episodes": [],
            "by_path": {},
            "by_index": {},
        }

        for idx, lp in enumerate(ordered_local_files, 1):
            abs_p = os.path.abspath(lp)
            p_obj = Path(abs_p)
            c_meta = self._path_map.get(abs_p, {})

            # Resolve Series Name, Episode Number, and Clean Episode Title from Find's metadata
            parent_meta = self._path_map.get(str(p_obj.parent), {})
            if not parent_meta and self.is_season_folder_name(p_obj.parent.name):
                parent_meta = self._path_map.get(str(p_obj.parent.parent), {})

            series_name = str(c_meta.get("series_name") or parent_meta.get("title") or "").strip()
            if not series_name:
                raw_dir = p_obj.parent.parent.name if self.is_season_folder_name(p_obj.parent.name) else p_obj.parent.name
                series_name = self._clean_search_title(raw_dir, strip_season=True) or raw_dir
            if series_name and not manifest["series_name"]:
                manifest["series_name"] = series_name

            _, _, parsed_ep_s = self.parse_season_episode(p_obj.name)
            jf_ep_idx = c_meta.get("index_number")
            ep_str = str(int(jf_ep_idx)) if jf_ep_idx is not None else (parsed_ep_s or str(idx))

            ep_title = str(c_meta.get("title") or "").strip()
            if not ep_title and airing_ep_titles and ep_str:
                ep_title = str(airing_ep_titles.get(ep_str) or "").strip()

            ep_title = self._sanitize_episode_title(ep_title, series_name)

            clean_title = ep_title if ep_title else f"Episode {ep_str}"
            header_line = f"{series_name} • EP {ep_str}" if series_name else f"EP {ep_str}"

            bgra_str = ""
            if thumb_mgr is not None:
                src_thumb = thumb_mgr.get_existing_thumbnail(abs_p)
                if not src_thumb or not os.path.isfile(src_thumb):
                    src_thumb = str(c_meta.get("poster") or "")
                if src_thumb and os.path.isfile(src_thumb):
                    h_key = hashlib.md5(f"{src_thumb}_120x68_r1".encode("utf-8")).hexdigest()
                    bgra_path = thumbs_dir / f"{h_key}.bgra"
                    if not (bgra_path.exists() and bgra_path.stat().st_size == 120 * 68 * 4):
                        if self._write_rounded_bgra_thumb(src_thumb, bgra_path, 120, 68):
                            bgra_str = str(bgra_path)
                    else:
                        bgra_str = str(bgra_path)

            if bgra_str:
                manifest["by_path"][abs_p] = bgra_str
                manifest["by_index"][str(idx)] = bgra_str

            manifest["episodes"].append({
                "index": idx,
                "path": abs_p,
                "ep_num": ep_str,
                "title": clean_title,
                "header": header_line,
                "thumb": bgra_str,
            })

        manifest_path = rt_dir / f"{base_id}_thumbs.json"
        try:
            with open(manifest_path, "w", encoding="utf-8") as f:
                json.dump(manifest, f, ensure_ascii=False)
            return str(manifest_path)
        except Exception:
            return ""

    @staticmethod
    def _clean_search_title(raw_name: str, strip_season: bool = True) -> str:
        s = re.sub(r'\[[^\]]*\]|\([^\)]*\)', ' ', raw_name)
        s = re.sub(r'[\._\-]+', ' ', s)
        s = re.sub(
            r'\b(?:1080p|720p|2160p|4K|BD|BDRip|WEB|WEBRip|FLAC|AAC|HEVC|AVC|x265|x264|10bit|Dual\s*Audio)\b',
            ' ',
            s,
            flags=re.I
        )
        if strip_season:
            s = re.sub(
                r'\b(?:Season\s*\d+|S\d+|Part\s*\d+|Cour\s*\d+|\d+(?:st|nd|rd|th)\s+Season)\b',
                ' ',
                s,
                flags=re.I
            )
            s = re.sub(r'\s+\d{1,2}$', '', s.strip())
        return re.sub(r'\s+', ' ', s).strip()

    @classmethod
    def _normalize_match_key(cls, raw_name: str, strip_season: bool = True) -> str:
        cleaned = cls._clean_search_title(raw_name, strip_season=strip_season).lower()
        cleaned = re.sub(r'[^a-z0-9\u0600-\u06ff\u3040-\u30ff\u4e00-\u9fff\s]', ' ', cleaned)
        return re.sub(r'\s+', ' ', cleaned).strip()


    def resolve_server_item_to_local_path(self, itm: dict) -> str:
        srv_p = str(itm.get("Path") or "").strip()
        if srv_p and os.path.exists(srv_p):
            return os.path.abspath(srv_p)

        iid = str(itm.get("Id") or "")
        for loc_p, meta in list(self._path_map.items()):
            if isinstance(meta, dict) and meta.get("item_id") == iid and os.path.exists(loc_p):
                return loc_p

        if srv_p:
            fname = Path(srv_p).name
            parent_name = Path(srv_p).parent.name.lower()
            libs = self.config_mgr.get("media_libraries", [])
            for lib in libs:
                lp = lib.get("path", "") if isinstance(lib, dict) else str(lib)
                if not lp or not os.path.isdir(lp):
                    continue
                for root_d, _, files in os.walk(lp):
                    if fname in files:
                        cand = os.path.join(root_d, fname)
                        if Path(root_d).name.lower() == parent_name or os.path.exists(cand):
                            return os.path.abspath(cand)
        return ""

    def fetch_resume_items_sync(self) -> list:
        if not self._can_attempt_network():
            return []
        uid = self.ensure_user_id()
        if not uid:
            return []
        self._update_headers()
        out = []
        try:
            res = self.session.get(
                f"{self.api_url}/Users/{uid}/Items/Resume",
                params={
                    "Recursive": "true",
                    "Fields": FIELDS,
                    "MediaTypes": "Video",
                    "Limit": 30
                },
                timeout=4.0
            )
            if res.status_code == 200:
                progress_dirty = False
                for itm in res.json().get("Items", []):
                    loc_path = self.resolve_server_item_to_local_path(itm)
                    if not loc_path or not os.path.exists(loc_path):
                        continue
                    meta = self._extract_item_metadata(itm, fetch_poster=True)
                    self._path_map[loc_path] = meta
                    raw_srv_ts = float(meta.get("server_updated_at", 0.0) or 0.0)
                    local_prog = self.config_mgr.get_media_progress(loc_path)
                    local_ts = float(local_prog.get("updated_at", 0.0) or 0.0)
                    local_pos = float(local_prog.get("position", 0.0) or 0.0)
                    local_watched = bool(local_prog.get("watched", False))
                    srv_pos = float(meta.get("position", 0.0) or 0.0)
                    srv_watched = bool(meta.get("watched", False))
                    pos_diff = abs(local_pos - srv_pos) >= 5.0
                    watched_diff = (local_watched != srv_watched)
                    should_update = (
                        (raw_srv_ts > 0.0 and raw_srv_ts > local_ts + 2.0)
                        or (raw_srv_ts == 0.0 and (pos_diff or watched_diff))
                    )
                    if should_update:
                        effective_ts = raw_srv_ts if raw_srv_ts > 0.0 else time.time()
                        self.config_mgr.set_media_progress(
                            loc_path,
                            meta["position"],
                            meta["duration"] if meta["duration"] > 0 else 100.0,
                            watched=meta["watched"],
                            updated_at=effective_ts,
                            save=False,
                        )
                        progress_dirty = True
                    out.append((loc_path, meta))
                if progress_dirty:
                    self.config_mgr.save_progress()
                if out:
                    self.save_cache()
        except Exception:
            pass
        return out

    def fetch_next_up_items_sync(self) -> list:
        if not self._can_attempt_network():
            return []
        uid = self.ensure_user_id()
        if not uid:
            return []
        self._update_headers()
        out = []
        try:
            res = self.session.get(
                f"{self.api_url}/Shows/NextUp",
                params={
                    "UserId": uid,
                    "Fields": FIELDS,
                    "Limit": 30
                },
                timeout=4.0
            )
            if res.status_code == 200:
                for itm in res.json().get("Items", []):
                    loc_path = self.resolve_server_item_to_local_path(itm)
                    if not loc_path or not os.path.exists(loc_path):
                        continue
                    meta = self._extract_item_metadata(itm, fetch_poster=True)
                    self._path_map[loc_path] = meta
                    out.append((loc_path, meta))
                if out:
                    self.save_cache()
        except Exception:
            pass
        return out


class JellyfinFolderSyncTask(QRunnable):
    def __init__(self, bridge: JellyfinBridge, folder_path: str, entries: list, signals: JellyfinSignals):
        super().__init__()
        self.bridge = bridge
        self.folder_path = folder_path
        self.entries = entries
        self.signals = signals

    def run(self):
        results = self.bridge.sync_directory_items_sync(self.folder_path, self.entries)
        if results:
            self.signals.folderMetadataReady.emit(self.folder_path, results)
