import os
import sys
import gc
import time
import shutil
import threading
import subprocess
import functools
from collections import deque
from datetime import datetime
from pathlib import Path
from PySide6.QtCore import QThreadPool


class DebugProfiler:
    def __init__(self):
        self.enabled = False
        self.mode = "find"
        self.backend = None
        self.log_path = None
        self._stop_evt = threading.Event()
        self._thread = None
        self._lock = threading.RLock()

        self._start_ts = 0.0
        self._clk_tck = os.sysconf(os.sysconf_names.get("SC_CLK_TCK", "SC_CLK_TCK")) if hasattr(os, "sysconf") else 100
        self._prev_cpu_ticks = 0
        self._prev_sample_ts = 0.0

        self._prev_rss_mb = 0.0
        self._prev_vram_mb = -1.0
        self._last_vram_poll_ts = 0.0
        self._cached_pid_vram_mb = -1.0
        self._cached_gpu_vram_mb = -1.0
        self._has_nvidia_smi = bool(shutil.which("nvidia-smi"))

        self._peak_cpu = 0.0
        self._peak_rss = 0.0
        self._peak_vram = 0.0
        self._samples = 0

        # Call statistics: name -> {count, total_ms, max_ms, rss_delta_mb}
        self._call_stats = {}
        self._recent_events = deque(maxlen=15)
        self._spikes = []
        self._dumped = False

    def enable(self, mode: str = "find"):
        if self.enabled:
            return
        self.enabled = True
        self.mode = mode
        self._start_ts = time.time()
        self._dumped = False

        xdg_cache = os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache"))
        log_dir = Path(xdg_cache) / "find"
        log_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = log_dir / "debug_perf.log"

        header = (
            f"========================================================================\n"
            f"FIND PERFORMANCE DEBUG SESSION ({datetime.now().strftime('%Y-%m-%d %H:%M:%S')})\n"
            f"Mode: {self.mode} | PID: {os.getpid()} | Python: {sys.version.split()[0]}\n"
            f"Log File: {self.log_path}\n"
            f"========================================================================\n"
        )
        try:
            self.log_path.write_text(header, encoding="utf-8")
        except Exception:
            pass
        sys.stderr.write(header)
        sys.stderr.flush()

        self._prev_cpu_ticks = self._read_proc_cpu_ticks()
        self._prev_sample_ts = time.monotonic()
        rss_mb, _, _ = self._read_proc_mem()
        self._prev_rss_mb = rss_mb

        self._stop_evt.clear()
        self._thread = threading.Thread(target=self._sampler_loop, name="FindDebugProfiler", daemon=True)
        self._thread.start()

    def _log(self, line: str, console: bool = False):
        if not self.enabled:
            return
        elapsed = time.time() - self._start_ts
        formatted = f"[{elapsed:7.2f}s] {line}\n"
        with self._lock:
            try:
                if self.log_path:
                    with open(self.log_path, "a", encoding="utf-8") as f:
                        f.write(formatted)
            except Exception:
                pass
        if console:
            sys.stderr.write(formatted)
            sys.stderr.flush()

    def _read_proc_cpu_ticks(self) -> int:
        try:
            with open("/proc/self/stat", "r", encoding="utf-8") as f:
                data = f.read()
            rparen = data.rfind(")")
            fields = data[rparen + 2:].split()
            utime = int(fields[11])
            stime = int(fields[12])
            return utime + stime
        except Exception:
            return 0

    def _read_proc_mem(self) -> tuple:
        rss_mb = 0.0
        vms_mb = 0.0
        threads = 0
        try:
            with open("/proc/self/status", "r", encoding="utf-8") as f:
                for ln in f:
                    if ln.startswith("VmRSS:"):
                        rss_mb = int(ln.split()[1]) / 1024.0
                    elif ln.startswith("VmSize:"):
                        vms_mb = int(ln.split()[1]) / 1024.0
                    elif ln.startswith("Threads:"):
                        threads = int(ln.split()[1])
        except Exception:
            pass
        return round(rss_mb, 2), round(vms_mb, 2), threads

    def _poll_vram_mb(self) -> tuple:
        now = time.monotonic()
        if (now - self._last_vram_poll_ts) < 2.0:
            return self._cached_pid_vram_mb, self._cached_gpu_vram_mb
        self._last_vram_poll_ts = now

        pid_vram = -1.0
        gpu_vram = -1.0
        my_pid = str(os.getpid())

        if self._has_nvidia_smi:
            try:
                res = subprocess.run(
                    ["nvidia-smi", "pmon", "-c", "1", "-s", "m"],
                    capture_output=True, text=True, timeout=1.2
                )
                if res.returncode == 0 and res.stdout:
                    total_pid_fb = 0.0
                    found_pid = False
                    for ln in res.stdout.splitlines():
                        s = ln.strip()
                        if not s or s.startswith("#"):
                            continue
                        parts = s.split()
                        # gpu pid type fb ccpm command
                        if len(parts) >= 4 and parts[1] == my_pid:
                            fb_str = parts[3]
                            if fb_str.isdigit():
                                total_pid_fb += float(fb_str)
                                found_pid = True
                    if found_pid:
                        pid_vram = round(total_pid_fb, 1)
            except Exception:
                pass

            try:
                res_tot = subprocess.run(
                    ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                    capture_output=True, text=True, timeout=1.0
                )
                if res_tot.returncode == 0 and res_tot.stdout.strip():
                    first_val = res_tot.stdout.strip().splitlines()[0].strip()
                    if first_val.replace(".", "", 1).isdigit():
                        gpu_vram = round(float(first_val), 1)
            except Exception:
                pass
        else:
            # AMD / DRM sysfs fallback
            try:
                for card_mem in Path("/sys/class/drm").glob("card*/device/mem_info_vram_used"):
                    raw = card_mem.read_text(encoding="utf-8").strip()
                    if raw.isdigit():
                        gpu_vram = round(int(raw) / (1024.0 * 1024.0), 1)
                        break
            except Exception:
                pass

        self._cached_pid_vram_mb = pid_vram
        self._cached_gpu_vram_mb = gpu_vram
        return pid_vram, gpu_vram

    def _get_backend_snapshot(self) -> str:
        b = self.backend
        if b is None:
            return ""
        try:
            cur_p = str(getattr(b, "_current_path", ""))
            vm = str(getattr(b, "_view_mode", ""))
            rows = b.file_model.rowCount() if hasattr(b, "file_model") else 0
            dp_act = b.dir_pool.activeThreadCount() if hasattr(b, "dir_pool") else 0
            tp_act = b.thread_pool.activeThreadCount() if hasattr(b, "thread_pool") else 0
            gp_act = QThreadPool.globalInstance().activeThreadCount()
            tm = getattr(b, "thumb_mgr", None)
            th_act = tm.thread_pool.activeThreadCount() if tm else 0
            th_q = len(tm.requested) if tm else 0
            th_f = len(tm.in_flight) if tm else 0
            fc_sz = len(tm.folder_cache) if tm else 0
            mi_sz = len(getattr(b, "_media_info_cache", {}))
            return (
                f"path={cur_p!r} view={vm} rows={rows} | "
                f"pools(dir={dp_act},bg={tp_act},glob={gp_act},thumb={th_act}) "
                f"thumbs(req={th_q},run={th_f},fcache={fc_sz}) mi_cache={mi_sz}"
            )
        except Exception:
            return ""

    def _sampler_loop(self):
        while not self._stop_evt.wait(1.0):
            now = time.monotonic()
            dt = max(0.05, now - self._prev_sample_ts)
            cur_ticks = self._read_proc_cpu_ticks()
            cpu_pct = ((cur_ticks - self._prev_cpu_ticks) / float(self._clk_tck)) / dt * 100.0
            cpu_pct = round(max(0.0, cpu_pct), 1)
            self._prev_cpu_ticks = cur_ticks
            self._prev_sample_ts = now

            rss_mb, vms_mb, threads = self._read_proc_mem()
            pid_vram, gpu_vram = self._poll_vram_mb()

            rss_delta = round(rss_mb - self._prev_rss_mb, 2)
            vram_delta = round(pid_vram - self._prev_vram_mb, 1) if (pid_vram >= 0 and self._prev_vram_mb >= 0) else 0.0

            self._samples += 1
            if cpu_pct > self._peak_cpu:
                self._peak_cpu = cpu_pct
            if rss_mb > self._peak_rss:
                self._peak_rss = rss_mb
            if pid_vram > self._peak_vram:
                self._peak_vram = pid_vram

            vram_str = f"{pid_vram:.1f}MB" if pid_vram >= 0 else "N/A"
            gpu_str = f"{gpu_vram:.0f}MB" if gpu_vram >= 0 else "N/A"
            snap = self._get_backend_snapshot()

            is_spike = (cpu_pct >= 25.0) or (rss_delta >= 5.0) or (vram_delta >= 15.0)
            tag = "SPIKE " if is_spike else "SAMPLE"
            line = (
                f"[{tag}] CPU={cpu_pct:5.1f}% | RAM={rss_mb:6.1f}MB (d{rss_delta:+.1f}) | "
                f"VRAM(pid={vram_str}, d{vram_delta:+.1f}, gpu={gpu_str}) | Thr={threads} | {snap}"
            )
            self._log(line, console=is_spike or (self._samples % 5 == 0))

            if is_spike:
                with self._lock:
                    recent = list(self._recent_events)[-5:]
                    self._spikes.append((time.time() - self._start_ts, cpu_pct, rss_mb, rss_delta, pid_vram, vram_delta, recent))
                if recent:
                    self._log("         ↳ Recent calls: " + " -> ".join(recent), console=True)

            self._prev_rss_mb = rss_mb
            if pid_vram >= 0:
                self._prev_vram_mb = pid_vram

    def record_event(self, label: str):
        if not self.enabled:
            return
        with self._lock:
            self._recent_events.append(label)

    def _wrap_method(self, obj, attr_name: str, label_prefix: str):
        orig = getattr(obj, attr_name, None)
        if not callable(orig) or getattr(orig, "_find_perf_wrapped", False):
            return

        full_name = f"{label_prefix}.{attr_name}"

        @functools.wraps(orig)
        def wrapper(*args, **kwargs):
            t0 = time.perf_counter()
            rss0, _, _ = self._read_proc_mem()
            try:
                return orig(*args, **kwargs)
            finally:
                dt_ms = (time.perf_counter() - t0) * 1000.0
                rss1, _, _ = self._read_proc_mem()
                d_rss = round(rss1 - rss0, 2)
                arg_hint = ""
                if args:
                    a0 = str(args[0])
                    if len(a0) > 48:
                        a0 = "..." + a0[-45:]
                    arg_hint = f"({a0})"

                with self._lock:
                    st = self._call_stats.get(full_name)
                    if st is None:
                        st = {"count": 0, "total_ms": 0.0, "max_ms": 0.0, "rss_delta_mb": 0.0}
                        self._call_stats[full_name] = st
                    st["count"] += 1
                    st["total_ms"] += dt_ms
                    if dt_ms > st["max_ms"]:
                        st["max_ms"] = dt_ms
                    if d_rss > 0:
                        st["rss_delta_mb"] += d_rss
                    self._recent_events.append(f"{full_name}{arg_hint}[{dt_ms:.1f}ms]")

                if dt_ms >= 15.0 or d_rss >= 2.0:
                    self._log(
                        f"[SLOW  ] {full_name}{arg_hint} took {dt_ms:.1f}ms | dRAM={d_rss:+.2f}MB | thread={threading.current_thread().name}",
                        console=(dt_ms >= 40.0 or d_rss >= 5.0)
                    )

        wrapper._find_perf_wrapped = True
        try:
            setattr(obj, attr_name, wrapper)
        except Exception:
            pass

    def attach_backend(self, backend):
        if not self.enabled or backend is None:
            return
        self.backend = backend

        backend_methods = [
            "load_directory", "navigateTo", "refresh", "refreshMediaHub",
            "_on_directory_loaded", "_on_media_hub_sections_ready",
            "_on_auto_jellyfin_poll", "_on_airing_minute_tick",
            "_trigger_smart_disk_usage_check", "ensureVisibleRangePreviews",
            "selectItem", "searchFast", "openEntry", "_launch_in_mpv_with_tracking",
            "getFolderMediaSummary", "getMovieWorkSummary", "getDrives",
            "getAvailableApps", "_on_thumbnail_ready", "_on_folder_preview_ready",
            "_apply_debounced_progress_reload", "syncJellyfinAndRefresh"
        ]
        for m in backend_methods:
            self._wrap_method(backend, m, "backend")

        if hasattr(backend, "thumb_mgr") and backend.thumb_mgr is not None:
            for m in ("request_thumbnail", "request_folder_preview", "prune_stale_requests", "get_existing_thumbnail"):
                self._wrap_method(backend.thumb_mgr, m, "thumb_mgr")

        if hasattr(backend, "jf_bridge") and backend.jf_bridge is not None:
            for m in ("sync_directory_items_sync", "fetch_resume_items_sync", "fetch_next_up_items_sync", "resolve_item_for_playback_sync"):
                self._wrap_method(backend.jf_bridge, m, "jf_bridge")

        if hasattr(backend, "airing_tracker") and backend.airing_tracker is not None:
            for m in ("sync_mal_cache_sync", "sync_anilist_schedules_sync", "check_and_advance_airing_timers_sync"):
                self._wrap_method(backend.airing_tracker, m, "airing")

        self._log("[INFO  ] Performance hooks attached to backend, thumb_mgr, jf_bridge, airing_tracker.", console=True)

    def stop_and_dump(self):
        if not self.enabled or self._dumped:
            return
        self._dumped = True
        self._stop_evt.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=0.5)

        final_rss, final_vms, final_thr = self._read_proc_mem()
        final_vram, final_gpu = self._poll_vram_mb()
        gc_counts = gc.get_count()

        lines = [
            "\n========================================================================",
            "FINAL PERFORMANCE SUMMARY",
            "========================================================================",
            f"Duration       : {time.time() - self._start_ts:.1f}s ({self._samples} samples)",
            f"Peak CPU       : {self._peak_cpu:.1f}%",
            f"Peak RAM (RSS) : {self._peak_rss:.1f} MB | Final RAM: {final_rss:.1f} MB (VMS: {final_vms:.1f} MB, Threads: {final_thr})",
            f"Peak PID VRAM  : {self._peak_vram:.1f} MB | Final PID VRAM: {final_vram:.1f} MB (GPU Total: {final_gpu:.0f} MB)",
            f"Python GC      : counts={gc_counts}",
            "",
            "--- TOP 15 CALLS BY TOTAL TIME ---",
            f"{'Function':<44} {'Count':>6} {'Total(ms)':>10} {'Max(ms)':>9} {'Avg(ms)':>8} {'+RAM(MB)':>9}",
        ]

        with self._lock:
            sorted_by_time = sorted(
                self._call_stats.items(),
                key=lambda kv: kv[1]["total_ms"],
                reverse=True
            )[:15]
            for name, st in sorted_by_time:
                avg_ms = st["total_ms"] / max(1, st["count"])
                lines.append(
                    f"{name:<44} {st['count']:>6} {st['total_ms']:>10.1f} {st['max_ms']:>9.1f} {avg_ms:>8.1f} {st['rss_delta_mb']:>9.2f}"
                )

            lines.append("")
            lines.append("--- TOP 10 CALLS BY MAX SINGLE-CALL LATENCY (UI STUTTER) ---")
            sorted_by_max = sorted(
                self._call_stats.items(),
                key=lambda kv: kv[1]["max_ms"],
                reverse=True
            )[:10]
            for name, st in sorted_by_max:
                lines.append(f"  {name:<44} max={st['max_ms']:7.1f}ms (count={st['count']})")

            if self._spikes:
                lines.append("")
                lines.append(f"--- DETECTED SPIKES ({len(self._spikes)} total, showing last 10) ---")
                for ts, cpu, rss, drss, vram, dvram, rec in self._spikes[-10:]:
                    lines.append(
                        f"  @{ts:6.1f}s | CPU={cpu:5.1f}% RAM={rss:6.1f}MB({drss:+.1f}) VRAM={vram:.1f}MB({dvram:+.1f}) | {' -> '.join(rec[-3:])}"
                    )

        lines.append("========================================================================\n")
        summary_text = "\n".join(lines)

        try:
            if self.log_path:
                with open(self.log_path, "a", encoding="utf-8") as f:
                    f.write(summary_text)
        except Exception:
            pass
        sys.stderr.write(summary_text)
        sys.stderr.flush()


PERF = DebugProfiler()
