#!/usr/bin/env python3
import os
import sys
import time
import json
import socket
import shutil
import hashlib
import subprocess
import threading
import fcntl
import requests
from pathlib import Path
from urllib.parse import unquote, urlparse

HTTP_SESSION = requests.Session()


def _append_jf_daemon_log(level: str, category: str, msg: str):
    """Best-effort rotating error logger writing to the shared ~/.cache/find/jellyfin_sync.log."""
    try:
        xdg_c = os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache"))
        log_p = Path(xdg_c) / "find" / "jellyfin_sync.log"
        log_p.parent.mkdir(parents=True, exist_ok=True)
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{ts}] [{level}] [{category}] {msg}\n"
        # Simple safeguard so daemon never pushes file far above 10 MB
        if log_p.exists() and log_p.stat().st_size > 10 * 1024 * 1024:
            raw = log_p.read_bytes()
            keep = raw[-(8 * 1024 * 1024):]
            nl = keep.find(b"\n")
            if nl >= 0:
                keep = keep[nl + 1:]
            log_p.write_bytes(keep)
        with open(log_p, "a", encoding="utf-8") as lf:
            lf.write(line)
    except Exception:
        pass


def _dispatch_jellyfin_sync_worker(jf_meta: dict, action: str, pos_sec: float, dur_sec: float, is_paused: bool = False, force_played: bool = None):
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
    play_session_id = str(jf_meta.get("play_session_id") or "find_session")
    headers = {
        "Authorization": f'MediaBrowser Client="Find", Device="Linux PC", DeviceId="Find-Linux-PC", Version="2.0.0", Token="{token}"',
        "X-Emby-Token": token
    }
    payload = {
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
    def _check_resp(resp, ep_label: str):
        if resp is not None and not (200 <= resp.status_code < 300):
            _append_jf_daemon_log(
                "HTTP",
                "DAEMON_SYNC",
                f"{action} {ep_label} HTTP {resp.status_code} | item_id={item_id} pos={pos_sec:.1f}s/{dur_sec:.1f}s"
            )

    try:
        if action == "start":
            _check_resp(HTTP_SESSION.post(f"{api_url}/Sessions/Playing", json=payload, headers=headers, timeout=2.5), "/Sessions/Playing")
        elif action == "progress":
            _check_resp(HTTP_SESSION.post(f"{api_url}/Sessions/Playing/Progress", json=payload, headers=headers, timeout=2.5), "/Sessions/Playing/Progress")
            if user_id:
                _check_resp(HTTP_SESSION.post(
                    f"{api_url}/Users/{user_id}/PlayingItems/{item_id}/Progress",
                    params={"PositionTicks": ticks},
                    headers=headers,
                    timeout=2.5
                ), "/PlayingItems/Progress")
                played_now = bool(force_played) if force_played is not None else bool(dur_sec > 0 and (pos_sec / dur_sec) >= 0.90)
                _check_resp(HTTP_SESSION.post(
                    f"{api_url}/Users/{user_id}/Items/{item_id}/UserData",
                    json={"PlaybackPositionTicks": 0 if played_now else ticks, "Played": played_now},
                    headers=headers,
                    timeout=2.5
                ), "/UserData")
        elif action == "stop":
            payload["EventName"] = "PlaybackStopped"
            _check_resp(HTTP_SESSION.post(f"{api_url}/Sessions/Playing/Stopped", json=payload, headers=headers, timeout=2.5), "/Sessions/Playing/Stopped")
            if user_id:
                played = bool(force_played) if force_played is not None else bool(dur_sec > 0 and (pos_sec / dur_sec) >= 0.90)
                final_ticks = 0 if played else ticks
                _check_resp(HTTP_SESSION.post(
                    f"{api_url}/Users/{user_id}/Items/{item_id}/UserData",
                    json={"PlaybackPositionTicks": final_ticks, "Played": played},
                    headers=headers,
                    timeout=2.5
                ), "/UserData")
    except Exception as exc:
        _append_jf_daemon_log("ERR", "DAEMON_SYNC", f"{action} failed for item_id={item_id}: {exc}")


def post_jellyfin_playback_event(jf_meta: dict, action: str, pos_sec: float, dur_sec: float, is_paused: bool = False, force_played: bool = None):
    """Non-blocking async sender so MPV local tracking is NEVER delayed by HTTP calls."""
    if not jf_meta or not isinstance(jf_meta, dict) or not jf_meta.get("item_id"):
        return
    t = threading.Thread(
        target=_dispatch_jellyfin_sync_worker,
        args=(dict(jf_meta), action, float(pos_sec), float(dur_sec), bool(is_paused), force_played),
        daemon=True
    )
    t.start()


def get_runtime_dir() -> Path:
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


def get_paths():
    xdg_config = os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))
    config_dir = Path(xdg_config) / "find"
    config_dir.mkdir(parents=True, exist_ok=True)
    rt_dir = get_runtime_dir()
    return {
        "config_dir": config_dir,
        "config_file": config_dir / "config.json",
        "progress_file": config_dir / "media_progress.json",
        "runtime_dir": rt_dir,
        "pid_file": rt_dir / "find_media_daemon.pid",
    }


def run_toggle_hdr(arg: str):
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


def load_json_safe(path: Path) -> dict:
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception:
            pass
    return {}


def save_json_atomic(path: Path, data: dict):
    lock_path = path.with_suffix(path.suffix + ".lock")
    tmp = path.with_suffix(f".tmp.{os.getpid()}.{threading.get_ident()}")
    snapshot = dict(data)
    try:
        with open(lock_path, "w", encoding="utf-8") as lf:
            fcntl.flock(lf, fcntl.LOCK_EX)
            try:
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(snapshot, f, indent=2)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp, path)
            finally:
                fcntl.flock(lf, fcntl.LOCK_UN)
    except Exception:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


SUBTITLE_EXTS = {".srt", ".ass", ".ssa", ".sub", ".vtt", ".idx", ".sup", ".smi"}


def find_matching_external_subs(video_file_path: str) -> list:
    """
    Finds all external subtitle files on disk matching the local video file's exact stem
    (or stem.lang.ass / stem_ar.srt, plus Subs/Subtitles subfolders), ensuring external subs
    always load even when Jellyfin integration or M3U8 playlists are active.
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


def resolve_mpv_path(raw_path: str, fallback_dir: str) -> str:
    if not raw_path:
        return ""
    p = str(raw_path).strip()
    if p.startswith("file://"):
        parsed = urlparse(p)
        p = unquote(parsed.path) or p[7:]
    if not os.path.isabs(p):
        p = os.path.abspath(os.path.join(fallback_dir, p))
    else:
        p = os.path.abspath(p)
    return p


def query_ipc(sock: socket.socket, prop: str, req_id: int):
    cmd = json.dumps({"command": ["get_property", prop], "request_id": req_id}) + "\n"
    sock.sendall(cmd.encode("utf-8"))
    buf = b""
    deadline = time.time() + 0.45
    while time.time() < deadline:
        try:
            chunk = sock.recv(8192)
            if not chunk:
                raise ConnectionResetError("EOF on persistent IPC socket")
            buf += chunk
            lines = buf.split(b"\n")
            buf = lines[-1]
            for raw_line in lines[:-1]:
                if not raw_line:
                    continue
                try:
                    msg = json.loads(raw_line.decode("utf-8", errors="ignore"))
                    if msg.get("request_id") == req_id:
                        if msg.get("error") == "success":
                            return msg.get("data")
                        return None
                except Exception:
                    pass
        except socket.timeout:
            break
    return None


def get_or_connect_ipc(st: dict, sock_path: str):
    sock = st.get("sock")
    if sock is not None:
        return sock
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(0.6)
    s.connect(sock_path)
    st["sock"] = s
    return s


def close_ipc_sock(st: dict):
    s = st.pop("sock", None)
    if s is not None:
        try:
            s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            s.close()
        except OSError:
            pass


def send_ipc_cmd(sock: socket.socket, cmd_list: list, req_id: int = 99):
    """Sends an IPC command and drains its ack reply so the persistent socket buffer stays clean."""
    try:
        payload = json.dumps({"command": cmd_list, "request_id": req_id}) + "\n"
        sock.sendall(payload.encode("utf-8"))
        sock.settimeout(0.25)
        buf = b""
        deadline = time.time() + 0.25
        while time.time() < deadline:
            try:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                buf += chunk
                if b'"request_id":' in buf or b'"request_id": ' in buf:
                    if str(req_id).encode() in buf:
                        break
            except socket.timeout:
                break
        sock.settimeout(0.6)
    except Exception:
        pass


def remove_all_external_subs(sock: socket.socket):
    tracks = query_ipc(sock, "track-list", 7)
    if not isinstance(tracks, list):
        return
    for tr in tracks:
        if isinstance(tr, dict) and tr.get("type") == "sub" and tr.get("external") is True and tr.get("id") is not None:
            send_ipc_cmd(sock, ["sub-remove", int(tr["id"])], 8)


def get_loaded_external_subs(sock: socket.socket, fallback_dir: str) -> set:
    loaded = set()
    tracks = query_ipc(sock, "track-list", 6)
    if not isinstance(tracks, list):
        return loaded
    for tr in tracks:
        if isinstance(tr, dict) and tr.get("type") == "sub" and tr.get("external") is True:
            ext_fn = tr.get("external-filename", "")
            if ext_fn:
                resolved = resolve_mpv_path(ext_fn, fallback_dir)
                if resolved:
                    loaded.add(resolved)
    return loaded


def detect_external_sub(sock: socket.socket, fallback_dir: str) -> str:
    tracks = query_ipc(sock, "track-list", 5)
    if not isinstance(tracks, list):
        return ""
    for tr in tracks:
        if isinstance(tr, dict) and tr.get("type") == "sub" and tr.get("selected") is True and tr.get("external") is True:
            ext_fn = tr.get("external-filename", "")
            if ext_fn:
                resolved = resolve_mpv_path(ext_fn, fallback_dir)
                if resolved and os.path.exists(resolved):
                    return resolved
    return ""


def update_progress_entry(progress_file: Path, file_path: str, pos: float, dur: float, is_done: bool = None, ext_sub: str = None, auto_marked_on_next: bool = None):
    if not file_path:
        return
    data = load_json_safe(progress_file)
    prev = data.get(file_path, {"position": 0.0, "duration": 0.0, "progress": 0.0, "watched": False, "ext_sub": "", "auto_marked_on_next": False})
    if not isinstance(prev, dict):
        prev = {"position": 0.0, "duration": 0.0, "progress": 0.0, "watched": False, "ext_sub": "", "auto_marked_on_next": False}

    raw_prog = 0.0
    if dur > 0:
        raw_prog = min(1.0, max(0.0, pos / dur))
    else:
        raw_prog = float(prev.get("progress", 0.0) or 0.0)

    watched = bool(prev.get("watched", False))
    if is_done is not None:
        watched = bool(is_done)
    elif raw_prog >= 0.90:
        watched = True

    if watched:
        prog = 1.0 if raw_prog < 0.90 else raw_prog
    else:
        # When explicitly unmarked / reverted, always expose the real progress ratio
        prog = raw_prog

    if auto_marked_on_next is not None:
        auto_flag = bool(auto_marked_on_next) and watched
    elif is_done is False:
        auto_flag = False
    elif raw_prog >= 0.90:
        auto_flag = False
    else:
        auto_flag = bool(prev.get("auto_marked_on_next", False)) and watched

    sub_val = ext_sub if ext_sub is not None else prev.get("ext_sub", "")
    new_entry = {
        "position": round(float(pos), 2),
        "duration": round(float(dur), 2),
        "progress": round(float(prog), 4),
        "watched": bool(watched),
        "ext_sub": str(sub_val or ""),
        "auto_marked_on_next": bool(auto_flag),
    }
    now_ts = round(time.time(), 2)
    old_cmp = {k: v for k, v in data.get(file_path, {}).items() if k != "updated_at"}
    if old_cmp != new_entry:
        new_entry_with_ts = {**new_entry, "updated_at": now_ts}
        data[file_path] = new_entry_with_ts
        save_json_atomic(progress_file, data)
        # Also keep jellyfin_map.json in sync on disk so reopening the file never reads stale 0.0 progress
        jf_map_file = progress_file.parent / "jellyfin_map.json"
        if jf_map_file.exists():
            jf_map = load_json_safe(jf_map_file)
            if file_path in jf_map and isinstance(jf_map[file_path], dict):
                jf_map[file_path]["position"] = new_entry["position"]
                jf_map[file_path]["duration"] = new_entry["duration"]
                jf_map[file_path]["progress"] = new_entry["progress"]
                jf_map[file_path]["watched"] = new_entry["watched"]
                jf_map[file_path]["server_updated_at"] = now_ts
                save_json_atomic(jf_map_file, jf_map)


def is_pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    return os.path.exists(f"/proc/{pid}")


def find_syncplay_mpv_socket(syncplay_pid: int) -> str:
    """
    Walks /proc descendants of syncplay_pid to find the child mpv process and extract its
    --input-ipc-server socket path so we can attach as a read-only progress monitor without
    interfering with Syncplay's own IPC connection or room sync.
    """
    if not is_pid_alive(syncplay_pid):
        return ""
    children_map = {}
    try:
        for entry in os.scandir("/proc"):
            if not entry.name.isdigit():
                continue
            pid = int(entry.name)
            try:
                raw = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="ignore")
                rp = raw.rfind(")")
                if rp < 0:
                    continue
                fields = raw[rp + 2:].split()
                if len(fields) < 2:
                    continue
                ppid = int(fields[1])
                children_map.setdefault(ppid, []).append(pid)
            except Exception:
                continue
    except Exception:
        return ""

    # BFS up to depth 5 starting from syncplay_pid
    queue = [(syncplay_pid, 0)]
    visited = {syncplay_pid}
    while queue:
        cur_pid, depth = queue.pop(0)
        if depth > 5:
            continue
        if cur_pid != syncplay_pid:
            try:
                raw_cmd = Path(f"/proc/{cur_pid}/cmdline").read_bytes()
                args = [a.decode("utf-8", errors="ignore") for a in raw_cmd.split(b"\x00") if a]
                if args and "mpv" in os.path.basename(args[0]).lower():
                    for idx, arg in enumerate(args):
                        ipc_path = ""
                        if arg.startswith("--input-ipc-server="):
                            ipc_path = arg.split("=", 1)[1].strip()
                        elif arg == "--input-ipc-server" and idx + 1 < len(args):
                            ipc_path = args[idx + 1].strip()
                        if ipc_path and os.path.exists(ipc_path):
                            return ipc_path
            except Exception:
                pass
        for child_pid in children_map.get(cur_pid, []):
            if child_pid not in visited:
                visited.add(child_pid)
                queue.append((child_pid, depth + 1))
    return ""


def run_daemon_loop():
    paths = get_paths()
    pid_file = paths["pid_file"]
    progress_file = paths["progress_file"]

    try:
        with open(pid_file, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
    except Exception:
        pass

    sessions = {}
    syncplay_pending = {}
    active_hdr_sockets = set()
    last_airing_daemon_check_ts = 0.0

    # Import ConfigManager & AiringTracker so the background daemon sends OS notifications even when Find is closed!
    airing_tracker_instance = None
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        from core.config import ConfigManager
        from core.airing_tracker import AiringTracker
        airing_tracker_instance = AiringTracker(ConfigManager())
    except Exception:
        airing_tracker_instance = None

    rt_dir = paths["runtime_dir"]
    try:
        while True:
            now_loop_ts = time.time()
            if airing_tracker_instance is not None and (now_loop_ts - last_airing_daemon_check_ts) >= 60.0:
                last_airing_daemon_check_ts = now_loop_ts
                def _bg_airing_check(tracker=airing_tracker_instance):
                    try:
                        tracker.config_mgr._config = tracker.config_mgr._load()
                        tracker.sync_mal_cache_sync(force=False)
                        tracker.sync_anilist_schedules_sync(force=False)
                        tracker.check_and_advance_airing_timers_sync(send_os_notification=True)
                    except Exception:
                        pass
                threading.Thread(target=_bg_airing_check, daemon=True).start()
            # Discover active find_mpv_*.json files in $XDG_RUNTIME_DIR/find (and /tmp fallback)
            meta_files = list(rt_dir.glob("find_mpv_*.json")) + list(Path("/tmp").glob("find_mpv_*.json"))
            for mf in meta_files:
                sock_name = mf.stem + ".sock"
                sock_path = str(mf.parent / sock_name)
                if sock_path not in sessions:
                    meta = load_json_safe(mf)
                    if meta:
                        init_file = os.path.abspath(meta.get("file_path", ""))
                        hdr_mode = bool(meta.get("hdr_mode", False))
                        init_pos = float(meta.get("initial_pos", 0.0) or 0.0)
                        anon_mode = bool(meta.get("anonymous_mode", False))
                        seek_already_done = bool(meta.get("initial_seek_done", False))
                        jf_meta = {} if anon_mode else (meta.get("jellyfin") if isinstance(meta.get("jellyfin"), dict) else {})
                        stream_map = meta.get("stream_to_local") if isinstance(meta.get("stream_to_local"), dict) else {}
                        sessions[sock_path] = {
                            "meta_file": str(mf),
                            "playlist_file": str(meta.get("playlist_file") or ""),
                            "active_file": init_file,
                            "base_dir": os.path.dirname(init_file) if init_file else "",
                            "hdr_mode": hdr_mode,
                            "initial_pos": init_pos,
                            "anonymous_mode": anon_mode,
                            "initial_seek_done": seek_already_done,
                            "chapters_injected": False,
                            "jellyfin": jf_meta,
                            "stream_to_local": stream_map,
                            "last_jf_sync_ts": 0.0,
                            "jf_started": False,
                            "last_pos": 0.0,
                            "duration": 0.0,
                            "eof_reached": False,
                            "last_sub": "",
                            "last_pl_pos": None,
                            "switch_ts": 0.0,
                            "prev_final_pos": -1.0,
                            "created_ts": time.time(),
                            "connected_once": False,
                            "sock": None,
                        }
                        if hdr_mode:
                            active_hdr_sockets.add(sock_path)

            # Discover active find_syncplay_*.json manifests and attach read-only to Syncplay's child mpv socket
            sp_meta_files = list(rt_dir.glob("find_syncplay_*.json"))
            active_meta_files = {s.get("meta_file") for s in sessions.values()}
            for mf in sp_meta_files:
                mf_str = str(mf)
                if mf_str in syncplay_pending or mf_str in active_meta_files:
                    continue
                meta = load_json_safe(mf)
                if meta:
                    syncplay_pending[mf_str] = {
                        "meta": meta,
                        "created_ts": time.time(),
                    }

            for mf_str, pinfo in list(syncplay_pending.items()):
                meta = pinfo["meta"]
                sp_pid = int(meta.get("syncplay_pid") or 0)
                hdr_mode = bool(meta.get("hdr_mode", False))
                sp_sock = find_syncplay_mpv_socket(sp_pid)
                if sp_sock and sp_sock not in sessions:
                    init_file = os.path.abspath(meta.get("file_path", "")) if meta.get("file_path") else ""
                    anon_mode = bool(meta.get("anonymous_mode", False))
                    jf_meta = {} if anon_mode else (meta.get("jellyfin") if isinstance(meta.get("jellyfin"), dict) else {})
                    sessions[sp_sock] = {
                        "meta_file": mf_str,
                        "playlist_file": "",
                        "is_syncplay": True,
                        "syncplay_pid": sp_pid,
                        "active_file": init_file,
                        "base_dir": os.path.dirname(init_file) if init_file else "",
                        "hdr_mode": hdr_mode,
                        "initial_pos": 0.0,
                        "anonymous_mode": anon_mode,
                        "initial_seek_done": True,
                        "chapters_injected": False,
                        "jellyfin": jf_meta,
                        "stream_to_local": {},
                        "last_jf_sync_ts": 0.0,
                        "jf_started": False,
                        "last_pos": 0.0,
                        "duration": 0.0,
                        "eof_reached": False,
                        "last_sub": "",
                        "last_pl_pos": None,
                        "switch_ts": 0.0,
                        "prev_final_pos": -1.0,
                        "created_ts": time.time(),
                        "connected_once": False,
                        "sock": None,
                    }
                    if hdr_mode:
                        active_hdr_sockets.add(sp_sock)
                    syncplay_pending.pop(mf_str, None)
                else:
                    alive = is_pid_alive(sp_pid)
                    age = time.time() - pinfo["created_ts"]
                    if (not alive and age > 3.0) or (not alive and age > 60.0) or (not os.path.exists(mf_str)):
                        syncplay_pending.pop(mf_str, None)
                        if os.path.exists(mf_str):
                            try:
                                os.unlink(mf_str)
                            except OSError:
                                pass
                        if hdr_mode and not active_hdr_sockets:
                            run_toggle_hdr("--off")

            dead_sockets = []
            for sock_path, st in list(sessions.items()):
                is_sp = bool(st.get("is_syncplay"))
                if not os.path.exists(sock_path):
                    if st["connected_once"] or (time.time() - st["created_ts"] > 4.0):
                        dead_sockets.append(sock_path)
                    continue

                try:
                    s = get_or_connect_ipc(st, sock_path)
                    st["connected_once"] = True

                    cur_mpv_path = str(query_ipc(s, "path", 4) or "").strip()
                    is_http_stream = cur_mpv_path.startswith(("http://", "https://"))
                    if is_http_stream:
                        resolved = st.get("stream_to_local", {}).get(cur_mpv_path, st["active_file"])
                    else:
                        resolved = resolve_mpv_path(cur_mpv_path, st["base_dir"])

                    if resolved and os.path.exists(resolved) and resolved != st["active_file"]:
                        nav_ev = query_ipc(s, "user-data/find-nav-event", 20)
                        cur_pl_pos = query_ipc(s, "playlist-pos", 19)
                        prev_pl_pos = st.get("last_pl_pos")
                        ev_fresh = (
                            isinstance(nav_ev, dict)
                            and (time.time() - float(nav_ev.get("ts") or 0.0)) < 15.0
                        )
                        is_next_nav = False
                        is_prev_nav = False
                        if ev_fresh:
                            ev_dir = str(nav_ev.get("dir") or "").lower()
                            is_next_nav = (ev_dir == "next")
                            is_prev_nav = (ev_dir == "prev")
                        if not is_next_nav and not is_prev_nav and isinstance(cur_pl_pos, int) and isinstance(prev_pl_pos, int):
                            is_next_nav = (cur_pl_pos > prev_pl_pos)
                            is_prev_nav = (cur_pl_pos < prev_pl_pos)

                        depart_pos = float(st["last_pos"] or 0.0)
                        depart_dur = float(st["duration"] or 0.0)
                        if ev_fresh:
                            ev_from = str(nav_ev.get("from_path") or "")
                            if not ev_from or resolve_mpv_path(ev_from, st["base_dir"]) == st["active_file"]:
                                ev_pos = float(nav_ev.get("pos") or 0.0)
                                ev_dur = float(nav_ev.get("dur") or 0.0)
                                if ev_pos > depart_pos:
                                    depart_pos = ev_pos
                                if ev_dur > 0 and depart_dur <= 0:
                                    depart_dur = ev_dur

                        if not st.get("anonymous_mode") and depart_dur > 0 and depart_pos > 0:
                            ratio = depart_pos / depart_dur
                            reached_real_end = bool(st["eof_reached"] or ratio >= 0.88)
                            marked_via_next_70 = bool((not reached_real_end) and is_next_nav and ratio >= 0.70)
                            prev_done = reached_real_end or marked_via_next_70
                            update_progress_entry(
                                progress_file,
                                st["active_file"],
                                depart_pos,
                                depart_dur,
                                prev_done,
                                auto_marked_on_next=marked_via_next_70
                            )
                            if st.get("jellyfin"):
                                post_jellyfin_playback_event(
                                    st["jellyfin"],
                                    "stop",
                                    depart_pos,
                                    depart_dur,
                                    force_played=(True if marked_via_next_70 else None)
                                )
                        st["prev_final_pos"] = depart_pos
                        st["active_file"] = resolved
                        st["base_dir"] = os.path.dirname(resolved)
                        st["last_pos"] = 0.0
                        st["duration"] = 0.0
                        st["eof_reached"] = False
                        st["last_sub"] = ""
                        st["switch_ts"] = time.time()
                        if isinstance(cur_pl_pos, int):
                            st["last_pl_pos"] = cur_pl_pos
                        # Load Jellyfin metadata & chapters for the newly switched episode from jellyfin_map.json
                        jf_map_file = paths["config_dir"] / "jellyfin_map.json"
                        jf_map = load_json_safe(jf_map_file)
                        cfg_data = load_json_safe(paths["config_file"])
                        next_jf = jf_map.get(resolved, {})
                        if not st.get("anonymous_mode") and next_jf and cfg_data.get("jellyfin_enabled", True) and cfg_data.get("jellyfin_token"):
                            st["jellyfin"] = {
                                **next_jf,
                                "api_url": cfg_data.get("jellyfin_url", ""),
                                "api_token": cfg_data.get("jellyfin_token", ""),
                                "user_id": cfg_data.get("jellyfin_user_id", ""),
                                "play_session_id": f"find_{int(time.time())}"
                            }
                            st["chapters_injected"] = False
                            st["jf_started"] = False
                        else:
                            st["jellyfin"] = {}

                        all_prog = load_json_safe(progress_file)
                        saved_next = all_prog.get(resolved, {})
                        saved_pos = float(saved_next.get("position", 0.0) or 0.0) if isinstance(saved_next, dict) else 0.0
                        saved_dur = float(saved_next.get("duration", 0.0) or 0.0) if isinstance(saved_next, dict) else 0.0
                        saved_watched = bool(saved_next.get("watched", False)) if isinstance(saved_next, dict) else False
                        was_auto_marked = bool(saved_next.get("auto_marked_on_next", False)) if isinstance(saved_next, dict) else False
                        should_revert_unwatched = bool(
                            was_auto_marked
                            or (is_prev_nav and saved_watched and saved_pos > 5.0 and (saved_dur <= 0 or saved_pos < saved_dur * 0.88))
                        )
                        if should_revert_unwatched and not st.get("anonymous_mode"):
                            update_progress_entry(
                                progress_file,
                                resolved,
                                saved_pos,
                                saved_dur,
                                is_done=False,
                                auto_marked_on_next=False
                            )
                            saved_watched = False
                            if st.get("jellyfin"):
                                post_jellyfin_playback_event(
                                    st["jellyfin"],
                                    "progress",
                                    saved_pos,
                                    saved_dur,
                                    force_played=False
                                )

                        if not is_sp:
                            # Clear external subtitles from the previous episode so they never bleed into the next episode
                            remove_all_external_subs(s)
                            loaded_subs = get_loaded_external_subs(s, st["base_dir"])
                            if isinstance(saved_next, dict):
                                next_sub = saved_next.get("ext_sub", "")
                                if next_sub and os.path.exists(next_sub):
                                    abs_next_sub = os.path.abspath(next_sub)
                                    if abs_next_sub not in loaded_subs:
                                        send_ipc_cmd(s, ["sub-add", abs_next_sub, "select"], 10)
                                        loaded_subs.add(abs_next_sub)
                                    st["last_sub"] = abs_next_sub
                            # Auto-attach any local external subtitle matching the switched episode's real filename (deduplicated)
                            for auto_sub in find_matching_external_subs(resolved):
                                if auto_sub not in loaded_subs:
                                    sel_mode = "select" if not loaded_subs else "auto"
                                    send_ipc_cmd(s, ["sub-add", auto_sub, sel_mode], 10)
                                    loaded_subs.add(auto_sub)

                            if (should_revert_unwatched or not saved_watched) and saved_pos > 5.0:
                                send_ipc_cmd(s, ["set_property", "time-pos", saved_pos], 11)
                                st["expected_seek_pos"] = saved_pos
                            else:
                                send_ipc_cmd(s, ["set_property", "time-pos", 0.0], 11)
                                st["expected_seek_pos"] = 0.0
                        continue

                    cur_pl_pos_poll = query_ipc(s, "playlist-pos", 19)
                    if isinstance(cur_pl_pos_poll, int):
                        st["last_pl_pos"] = cur_pl_pos_poll

                    dur_val = query_ipc(s, "duration", 2)
                    pos_val = query_ipc(s, "time-pos", 1)
                    eof_val = query_ipc(s, "eof-reached", 3)

                    if isinstance(dur_val, (int, float)) and dur_val > 0:
                        st["duration"] = float(dur_val)
                        # Inject Jellyfin chapters into MPV so built-in MPV Skipper scripts work seamlessly!
                        if not st.get("chapters_injected"):
                            st["chapters_injected"] = True
                            jf_chapters = (st.get("jellyfin") or {}).get("chapters") or []
                            if jf_chapters:
                                existing_ch = query_ipc(s, "chapter-list", 14)
                                if not existing_ch:
                                    send_ipc_cmd(s, ["set_property", "chapter-list", jf_chapters], 15)
                            if not is_sp:
                                # Attach saved ext_sub and matching local external subtitles for the initial episode via IPC
                                already_subs = get_loaded_external_subs(s, st["base_dir"])
                                init_prog = load_json_safe(progress_file).get(st["active_file"], {})
                                init_saved_sub = init_prog.get("ext_sub", "") if isinstance(init_prog, dict) else ""
                                if init_saved_sub and os.path.exists(init_saved_sub):
                                    abs_init_sub = os.path.abspath(init_saved_sub)
                                    if abs_init_sub not in already_subs:
                                        send_ipc_cmd(s, ["sub-add", abs_init_sub, "select"], 18)
                                        already_subs.add(abs_init_sub)
                                    st["last_sub"] = abs_init_sub
                                for auto_sub in find_matching_external_subs(st["active_file"]):
                                    if auto_sub not in already_subs:
                                        send_ipc_cmd(s, ["sub-add", auto_sub, "select" if not already_subs else "auto"], 18)
                                        already_subs.add(auto_sub)

                        if not st["initial_seek_done"] and not is_sp:
                            st["initial_seek_done"] = True
                            # Persist initial_seek_done to meta file so daemon restarts NEVER re-seek an active mpv session!
                            mf_p = Path(st.get("meta_file", ""))
                            if mf_p.exists():
                                m_obj = load_json_safe(mf_p)
                                if m_obj:
                                    m_obj["initial_seek_done"] = True
                                    save_json_atomic(mf_p, m_obj)
                            if st["initial_pos"] > 5.0 and st["initial_pos"] < st["duration"] * 0.95:
                                send_ipc_cmd(s, ["set_property", "time-pos", st["initial_pos"]], 12)
                                pos_val = st["initial_pos"]

                    if isinstance(pos_val, (int, float)) and pos_val >= 0:
                        f_pos = float(pos_val)
                        # Prevent stale time-pos from previous episode bleeding into newly switched episode!
                        if st["switch_ts"] > 0:
                            elapsed_sw = time.time() - st["switch_ts"]
                            if elapsed_sw < 4.5 and st["prev_final_pos"] > 15.0 and abs(f_pos - st["prev_final_pos"]) < 12.0:
                                continue
                            exp_pos = float(st.get("expected_seek_pos", 0.0) or 0.0)
                            if elapsed_sw < 2.5 and exp_pos == 0.0 and f_pos > 30.0:
                                continue
                        st["last_pos"] = f_pos

                    if eof_val is True:
                        st["eof_reached"] = True

                    ext_sub = detect_external_sub(s, st["base_dir"])
                    can_record_sub = (st["switch_ts"] == 0.0) or ((time.time() - st["switch_ts"]) >= 2.0)
                    if can_record_sub and not st.get("anonymous_mode") and ext_sub and ext_sub != st["last_sub"]:
                        st["last_sub"] = ext_sub
                        update_progress_entry(
                            progress_file,
                            st["active_file"],
                            st["last_pos"],
                            st["duration"],
                            None,
                            ext_sub=ext_sub
                        )

                    if not st.get("anonymous_mode") and st["duration"] > 0 and st["last_pos"] > 0:
                        is_done = st["eof_reached"] or (st["last_pos"] / st["duration"] >= 0.90)
                        update_progress_entry(progress_file, st["active_file"], st["last_pos"], st["duration"], is_done)
                        if st.get("jellyfin"):
                            now_t = time.time()
                            if not st.get("jf_started"):
                                st["jf_started"] = True
                                st["last_jf_sync_ts"] = now_t
                                post_jellyfin_playback_event(st["jellyfin"], "start", st["last_pos"], st["duration"])
                            elif (now_t - st.get("last_jf_sync_ts", 0.0)) >= 2.5:
                                st["last_jf_sync_ts"] = now_t
                                paused_val = bool(query_ipc(s, "pause", 17))
                                post_jellyfin_playback_event(st["jellyfin"], "progress", st["last_pos"], st["duration"], paused_val)

                except (ConnectionRefusedError, FileNotFoundError, ConnectionResetError, BrokenPipeError, OSError):
                    close_ipc_sock(st)
                    if st["connected_once"] or (time.time() - st["created_ts"] > 4.0):
                        dead_sockets.append(sock_path)
                except Exception:
                    close_ipc_sock(st)

            for sp in dead_sockets:
                st = sessions.pop(sp, None)
                if not st:
                    continue
                close_ipc_sock(st)
                if not st.get("anonymous_mode") and st["duration"] > 0 and st["last_pos"] > 0:
                    is_done = st["eof_reached"] or (st["last_pos"] / st["duration"] >= 0.90)
                    update_progress_entry(progress_file, st["active_file"], st["last_pos"], st["duration"], is_done)
                    if st.get("jellyfin"):
                        post_jellyfin_playback_event(st["jellyfin"], "stop", st["last_pos"], st["duration"])
                if not st.get("is_syncplay"):
                    try:
                        if os.path.exists(sp):
                            os.unlink(sp)
                    except OSError:
                        pass
                mf_path = st.get("meta_file", "")
                if mf_path and os.path.exists(mf_path):
                    try:
                        os.unlink(mf_path)
                    except OSError:
                        pass
                pl_path = st.get("playlist_file", "")
                if pl_path and os.path.exists(pl_path):
                    try:
                        os.unlink(pl_path)
                    except OSError:
                        pass
                if sp in active_hdr_sockets:
                    active_hdr_sockets.discard(sp)
                    if not active_hdr_sockets:
                        run_toggle_hdr("--off")

            time.sleep(0.5 if (sessions or syncplay_pending) else 1.0)
    finally:
        try:
            if pid_file.exists():
                pid_file.unlink()
        except OSError:
            pass


if __name__ == "__main__":
    run_daemon_loop()
