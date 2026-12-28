"""Safe manual progress migration ("نقل Progress") across Find and AetherView.

Never modifies or removes missing folders automatically. Only runs when the user
explicitly picks a moved parent folder's new location in Settings.
"""

from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path
from typing import Any


def _norm(path_str: str) -> str:
    s = str(path_str or "").replace("\\", "/").rstrip("/")
    return s if s else "/"


def _is_same_or_under(path_str: str, root_str: str) -> bool:
    p = _norm(path_str)
    r = _norm(root_str)
    return p == r or p.startswith(r + "/")


def _strip_prefix(path_str: str, root_str: str) -> str | None:
    p = _norm(path_str)
    r = _norm(root_str)
    if p == r:
        return ""
    if p.startswith(r + "/"):
        return p[len(r) + 1 :]
    return None


def _backup_file(path: Path, ts: int) -> str | None:
    if not path.is_file():
        return None
    bak = path.with_name(f"{path.name}.pre_migrate_{ts}.bak")
    try:
        shutil.copy2(path, bak)
        return str(bak)
    except OSError:
        return None


def _build_target_index(new_root: str, max_depth: int = 6) -> dict[str, Any]:
    root = os.path.realpath(new_root)
    dir_rel: dict[str, str] = {"": root}
    dir_by_parent: dict[tuple[str, str], list[str]] = {}
    dir_by_name: dict[str, list[str]] = {}
    file_rel: dict[str, str] = {}
    file_by_parent: dict[tuple[str, str], list[str]] = {}
    file_by_name: dict[str, list[str]] = {}

    def walk(cur: str, depth: int) -> None:
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    if entry.name.startswith("."):
                        continue
                    full = entry.path
                    try:
                        rel = os.path.relpath(full, root).replace("\\", "/")
                    except ValueError:
                        continue
                    name_lc = entry.name.lower()
                    parent_lc = os.path.basename(cur).lower()
                    if entry.is_dir(follow_symlinks=False):
                        dir_rel[rel] = full
                        dir_by_parent.setdefault((parent_lc, name_lc), []).append(full)
                        dir_by_name.setdefault(name_lc, []).append(full)
                        if depth > 0:
                            walk(full, depth - 1)
                    elif entry.is_file(follow_symlinks=False):
                        file_rel[rel] = full
                        file_by_parent.setdefault((parent_lc, name_lc), []).append(full)
                        file_by_name.setdefault(name_lc, []).append(full)
        except OSError:
            pass

    walk(root, max_depth)
    return {
        "root": root,
        "dir_rel": dir_rel,
        "dir_by_parent": dir_by_parent,
        "dir_by_name": dir_by_name,
        "file_rel": file_rel,
        "file_by_parent": file_by_parent,
        "file_by_name": file_by_name,
    }


def _resolve_target(idx: dict[str, Any], old_path: str, old_root: str, is_dir: bool = False) -> str | None:
    rel = _strip_prefix(old_path, old_root)
    if rel is None:
        return None
    if rel == "":
        return idx["root"]

    rel_map = idx["dir_rel"] if is_dir else idx["file_rel"]
    other_rel = idx["file_rel"] if is_dir else idx["dir_rel"]
    if rel in rel_map:
        return rel_map[rel]
    if rel in other_rel:
        return other_rel[rel]

    name_lc = os.path.basename(_norm(old_path)).lower()
    parent_lc = os.path.basename(os.path.dirname(_norm(old_path))).lower()

    by_parent = idx["dir_by_parent"] if is_dir else idx["file_by_parent"]
    by_name = idx["dir_by_name"] if is_dir else idx["file_by_name"]

    cands = by_parent.get((parent_lc, name_lc), [])
    if len(cands) == 1:
        return cands[0]
    cands = by_name.get(name_lc, [])
    if len(cands) == 1:
        return cands[0]

    # Try opposite type as fallback
    opp_parent = idx["file_by_parent"] if is_dir else idx["dir_by_parent"]
    opp_name = idx["file_by_name"] if is_dir else idx["dir_by_name"]
    cands = opp_parent.get((parent_lc, name_lc), [])
    if len(cands) == 1:
        return cands[0]
    cands = opp_name.get(name_lc, [])
    if len(cands) == 1:
        return cands[0]
    return None


def discover_migration_roots(config_mgr) -> list[dict[str, Any]]:
    """Lists all registered media libraries and orphaned progress roots for manual relocation."""
    seen: set[str] = set()
    results: list[dict[str, Any]] = []
    progress_keys = list(getattr(config_mgr, "_progress", {}).keys())

    def count_under(root_path: str) -> int:
        return sum(1 for k in progress_keys if _is_same_or_under(k, root_path))

    def add_entry(path_str: str, mode: str) -> None:
        norm = _norm(path_str)
        if norm == "/" or norm in seen:
            return
        seen.add(norm)
        results.append({
            "path": norm,
            "name": os.path.basename(norm) or norm,
            "mode": mode,
            "exists": os.path.isdir(norm),
            "entry_count": count_under(norm),
        })

    for lib in (config_mgr.get("media_libraries", []) or []):
        if isinstance(lib, dict) and lib.get("path"):
            add_entry(str(lib["path"]), str(lib.get("mode", "series")))

    for mp in (config_mgr.get("movie_folders", []) or []):
        if isinstance(mp, str) and mp:
            add_entry(mp, "movies")

    # Group orphaned progress paths whose parent doesn't exist under any active library
    orphan_parents: dict[str, int] = {}
    for pk in progress_keys:
        if any(_is_same_or_under(pk, s) for s in seen):
            continue
        if not os.path.exists(pk):
            parent = os.path.dirname(_norm(pk))
            grand = os.path.dirname(parent) if parent else ""
            target_root = grand if (grand and grand != "/") else parent
            if target_root and target_root != "/":
                orphan_parents[target_root] = orphan_parents.get(target_root, 0) + 1

    for op_path in sorted(orphan_parents.keys()):
        add_entry(op_path, "orphaned")

    results.sort(key=lambda d: (d["exists"], -d["entry_count"], d["path"]))
    return results


def _remap_aetherview_files(
    old_root: str,
    new_root: str,
    idx: dict[str, Any],
    ts: int,
    av_tracker_path: Path | None = None,
    av_config_path: Path | None = None,
) -> int:
    remapped = 0
    if av_tracker_path is None:
        av_tracker_path = Path.home() / ".local" / "share" / "aetherview" / "library_tracker.json"
    if av_config_path is None:
        av_config_path = Path.home() / ".config" / "aetherview" / "config.toml"

    if av_tracker_path.is_file():
        _backup_file(av_tracker_path, ts)
        try:
            with open(av_tracker_path, "r", encoding="utf-8") as f:
                trk = json.load(f)
            changed = False
            folders = trk.get("folders")
            if isinstance(folders, dict):
                new_folders: dict[str, Any] = {}
                for fk, fv in folders.items():
                    if not isinstance(fv, dict):
                        new_folders[fk] = fv
                        continue
                    fp = str(fv.get("folder_path") or fk)
                    if _is_same_or_under(fk, old_root) or _is_same_or_under(fp, old_root):
                        resolved = _resolve_target(idx, fp, old_root, is_dir=True)
                        if resolved is None:
                            rel = _strip_prefix(fp, old_root) or ""
                            resolved = os.path.join(idx["root"], rel) if rel else idx["root"]
                        new_key = _norm(resolved)
                        if new_key != _norm(fk):
                            fv["folder_path"] = new_key
                            remapped += 1
                            changed = True
                        if new_key in new_folders:
                            old_ts = float(fv.get("updated_at", 0) or 0)
                            cur_ts = float(new_folders[new_key].get("updated_at", 0) or 0)
                            merged_ch = dict(new_folders[new_key].get("chapters") or {})
                            for ck, cv in (fv.get("chapters") or {}).items():
                                if ck not in merged_ch:
                                    merged_ch[ck] = cv
                                else:
                                    merged_ch[ck]["completed"] = bool(merged_ch[ck].get("completed") or cv.get("completed"))
                                    if float(cv.get("updated_at", 0) or 0) > float(merged_ch[ck].get("updated_at", 0) or 0):
                                        merged_ch[ck] = cv
                            if old_ts > cur_ts:
                                new_folders[new_key] = fv
                            new_folders[new_key]["chapters"] = merged_ch
                        else:
                            new_folders[new_key] = fv
                    else:
                        new_folders[fk] = fv
                trk["folders"] = new_folders

            hist = trk.get("history")
            if isinstance(hist, list):
                for h in hist:
                    if not isinstance(h, dict):
                        continue
                    hfk = str(h.get("folder_key") or "")
                    hcp = str(h.get("chapter_path") or "")
                    if _is_same_or_under(hfk, old_root):
                        rdir = _resolve_target(idx, hfk, old_root, is_dir=True)
                        if rdir:
                            h["folder_key"] = rdir
                            changed = True
                    if _is_same_or_under(hcp, old_root):
                        rfile = _resolve_target(idx, hcp, old_root, is_dir=False)
                        if rfile:
                            h["chapter_path"] = rfile
                            changed = True

            if changed:
                tmp = av_tracker_path.with_suffix(".json.migtmp")
                with open(tmp, "w", encoding="utf-8") as wf:
                    json.dump(trk, wf, indent=2)
                os.replace(tmp, av_tracker_path)
        except Exception:
            pass

    if av_config_path.is_file():
        _backup_file(av_config_path, ts)
        try:
            raw_txt = av_config_path.read_text(encoding="utf-8")
            old_n = _norm(old_root)
            new_n = _norm(idx["root"])
            if old_n in raw_txt:
                updated_txt = raw_txt.replace(old_n, new_n)
                tmp = av_config_path.with_suffix(".toml.migtmp")
                tmp.write_text(updated_txt, encoding="utf-8")
                os.replace(tmp, av_config_path)
                remapped += 1
        except Exception:
            pass

    return remapped


def migrate_media_progress(
    config_mgr,
    old_root: str,
    new_root: str,
    av_tracker_path: Path | None = None,
    av_config_path: Path | None = None,
) -> dict[str, Any]:
    """Safely relocates progress, config paths, and AetherView tracker entries from old_root to new_root."""
    old_n = _norm(old_root)
    if not new_root or not os.path.isdir(new_root):
        return {"ok": False, "message": "Selected destination folder does not exist."}
    new_real = _norm(os.path.realpath(new_root))
    if old_n == new_real:
        return {"ok": False, "message": "Old and new folder paths are identical."}

    ts = int(time.time())
    _backup_file(config_mgr.progress_file, ts)
    _backup_file(config_mgr.config_file, ts)

    idx = _build_target_index(new_real, max_depth=6)

    def remap_str(s: str, is_dir: bool = False) -> tuple[str, bool]:
        if not s or not _is_same_or_under(s, old_n):
            return s, False
        resolved = _resolve_target(idx, s, old_n, is_dir=is_dir)
        if resolved is None:
            rel = _strip_prefix(s, old_n) or ""
            resolved = os.path.join(new_real, rel) if rel else new_real
        resolved = _norm(resolved)
        return resolved, (resolved != _norm(s))

    # 1. Remap media_progress.json safely
    remapped_progress = 0
    with config_mgr._lock:
        old_prog = dict(config_mgr._progress)
        new_prog: dict[str, Any] = {}
        for k, v in old_prog.items():
            nk, changed = remap_str(k, is_dir=False)
            if changed:
                remapped_progress += 1
            if nk in new_prog and isinstance(v, dict) and isinstance(new_prog[nk], dict):
                old_ts = float(v.get("updated_at", 0) or 0)
                ex_ts = float(new_prog[nk].get("updated_at", 0) or 0)
                if old_ts >= ex_ts:
                    new_prog[nk] = v
            else:
                new_prog[nk] = v
        config_mgr._progress = new_prog
    config_mgr.save_progress()

    # 2. Remap config.json path collections
    remapped_config = 0
    libs = list(config_mgr.get("media_libraries", []) or [])
    libs_changed = False
    for lib in libs:
        if isinstance(lib, dict) and lib.get("path"):
            np, ch = remap_str(str(lib["path"]), is_dir=True)
            if ch:
                lib["path"] = np
                remapped_config += 1
                libs_changed = True
    if libs_changed:
        config_mgr.set("media_libraries", libs)

    m_folders = list(config_mgr.get("movie_folders", []) or [])
    new_mf = []
    mf_changed = False
    for mp in m_folders:
        np, ch = remap_str(str(mp), is_dir=True)
        if ch:
            remapped_config += 1
            mf_changed = True
        if np not in new_mf:
            new_mf.append(np)
    if mf_changed:
        config_mgr.set("movie_folders", new_mf)

    favs = list(config_mgr.get("favorites", []) or [])
    fav_changed = False
    for fv in favs:
        if isinstance(fv, dict) and fv.get("path"):
            np, ch = remap_str(str(fv["path"]), is_dir=False)
            if ch:
                fv["path"] = np
                remapped_config += 1
                fav_changed = True
    if fav_changed:
        config_mgr.set("favorites", favs)

    for map_key in ("manga_custom_posters", "media_hub_hidden", "airing_links", "pinned_items", "folder_views"):
        raw_map = dict(config_mgr.get(map_key, {}) or {})
        if not raw_map:
            continue
        new_map: dict[str, Any] = {}
        map_changed = False
        for k, v in raw_map.items():
            nk, ch = remap_str(str(k), is_dir=(map_key in ("pinned_items", "folder_views", "manga_custom_posters")))
            if ch:
                remapped_config += 1
                map_changed = True
            nv = v
            if isinstance(v, str) and v.startswith("/"):
                nvs, ch2 = remap_str(v, is_dir=False)
                if ch2:
                    nv = nvs
                    remapped_config += 1
                    map_changed = True
            elif isinstance(v, list):
                new_list = []
                for item in v:
                    if isinstance(item, str) and item.startswith("/"):
                        ni, ch3 = remap_str(item, is_dir=False)
                        if ch3:
                            remapped_config += 1
                            map_changed = True
                        new_list.append(ni)
                    else:
                        new_list.append(item)
                nv = new_list
            new_map[nk] = nv
        if map_changed:
            config_mgr.set(map_key, new_map)

    # 3. Sync matching entries in AetherView if present
    remapped_av = _remap_aetherview_files(
        old_n,
        new_real,
        idx,
        ts,
        av_tracker_path=av_tracker_path,
        av_config_path=av_config_path,
    )

    msg = f"Migrated {remapped_progress} progress item(s), {remapped_config} config path(s), and {remapped_av} AetherView entry(s). Backups saved."
    return {
        "ok": True,
        "remapped_progress": remapped_progress,
        "remapped_config": remapped_config,
        "remapped_aetherview": remapped_av,
        "message": msg,
    }
