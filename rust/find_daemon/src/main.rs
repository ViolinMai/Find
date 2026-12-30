use std::collections::{HashMap, HashSet};
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::os::unix::fs::PermissionsExt;
use std::os::unix::net::UnixStream;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::mpsc;
use std::thread;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use chrono::Local;
use notify::{Config, Event, EventKind, RecommendedWatcher, RecursiveMode, Watcher};
use serde_json::{json, Value};

use find_engine::json_store::{atomic_update_json_object, atomic_write_json, load_json_value};
use find_engine::media_match::trim_log_file_if_needed;
use find_engine::mpv_ipc::{
    find_matching_external_subs, find_syncplay_mpv_socket, is_pid_alive, query_ipc,
    resolve_mpv_path, send_ipc_cmd,
};

struct DaemonPaths {
    #[allow(dead_code)]
    config_dir: PathBuf,
    config_file: PathBuf,
    progress_file: PathBuf,
    jf_map_file: PathBuf,
    runtime_dir: PathBuf,
    pid_file: PathBuf,
    cache_dir: PathBuf,
    jf_log_file: PathBuf,
    schedules_file: PathBuf,
    anime_cache_file: PathBuf,
    airing_state_file: PathBuf,
}

fn now_ts() -> f64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs_f64())
        .unwrap_or(0.0)
}

fn get_paths() -> DaemonPaths {
    let home = std::env::var("HOME").unwrap_or_else(|_| "/tmp".to_string());
    let xdg_cfg = std::env::var("XDG_CONFIG_HOME").unwrap_or_else(|_| format!("{}/.config", home));
    let xdg_cache = std::env::var("XDG_CACHE_HOME").unwrap_or_else(|_| format!("{}/.cache", home));
    let xdg_run = std::env::var("XDG_RUNTIME_DIR").unwrap_or_default();

    let config_dir = PathBuf::from(xdg_cfg).join("find");
    let cache_dir = PathBuf::from(xdg_cache).join("find");
    let runtime_dir = if !xdg_run.is_empty() && Path::new(&xdg_run).is_dir() {
        PathBuf::from(xdg_run).join("find")
    } else {
        let uid = unsafe { libc::getuid() };
        PathBuf::from(format!("/tmp/find_runtime_{}", uid))
    };

    let _ = fs::create_dir_all(&config_dir);
    let _ = fs::create_dir_all(&cache_dir);
    let _ = fs::create_dir_all(&runtime_dir);
    let _ = fs::set_permissions(&runtime_dir, fs::Permissions::from_mode(0o700));

    DaemonPaths {
        config_file: config_dir.join("config.json"),
        progress_file: config_dir.join("media_progress.json"),
        jf_map_file: config_dir.join("jellyfin_map.json"),
        pid_file: runtime_dir.join("find_media_daemon.pid"),
        jf_log_file: cache_dir.join("jellyfin_sync.log"),
        schedules_file: config_dir.join("schedules.json"),
        anime_cache_file: config_dir.join("anime_cache.json"),
        airing_state_file: config_dir.join("airing_sync_state.json"),
        config_dir,
        runtime_dir,
        cache_dir,
    }
}

fn append_jf_log(log_file: &Path, level: &str, category: &str, msg: &str) {
    let _ = trim_log_file_if_needed(log_file, 10 * 1024 * 1024, 8 * 1024 * 1024);
    let ts = Local::now().format("%Y-%m-%d %H:%M:%S");
    let line = format!("[{}] [{}] [{}] {}\n", ts, level, category, msg);
    if let Ok(mut f) = OpenOptions::new().create(true).append(true).open(log_file) {
        let _ = f.write_all(line.as_bytes());
    }
}

fn post_jellyfin_event_async(
    jf_meta: Value,
    action: &'static str,
    pos_sec: f64,
    dur_sec: f64,
    is_paused: bool,
    force_played: Option<bool>,
    log_file: PathBuf,
) {
    let item_id = jf_meta
        .get("item_id")
        .and_then(|v| v.as_str())
        .unwrap_or("")
        .trim()
        .to_string();
    if item_id.is_empty() {
        return;
    }
    thread::spawn(move || {
        let api_url = jf_meta
            .get("api_url")
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .trim_end_matches('/')
            .to_string();
        let token = jf_meta
            .get("api_token")
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .trim()
            .to_string();
        let user_id = jf_meta
            .get("user_id")
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .trim()
            .to_string();
        if api_url.is_empty() || token.is_empty() {
            return;
        }
        let ticks = (pos_sec.max(0.0) * 10_000_000.0) as i64;
        let media_source_id = jf_meta
            .get("media_source_id")
            .and_then(|v| v.as_str())
            .unwrap_or(&item_id);
        let play_session_id = jf_meta
            .get("play_session_id")
            .and_then(|v| v.as_str())
            .unwrap_or("find_session");
        let auth_hdr = format!(
            "MediaBrowser Client=\"Find\", Device=\"Linux PC\", DeviceId=\"Find-Linux-PC\", Version=\"2.0.0\", Token=\"{}\"",
            token
        );
        let mut payload = json!({
            "ItemId": item_id,
            "MediaSourceId": media_source_id,
            "PlaySessionId": play_session_id,
            "PositionTicks": ticks,
            "IsPaused": is_paused,
            "IsMuted": false,
            "VolumeLevel": 100,
            "PlayMethod": "DirectPlay",
            "RepeatMode": "RepeatNone",
            "EventName": if action == "stop" { "PlaybackStopped" } else { "TimeUpdate" }
        });

        let agent = ureq::Agent::config_builder()
            .timeout_global(Some(Duration::from_millis(2500)))
            .build()
            .new_agent();

        let post_json = |url: &str, body: &Value, label: &str| {
            match agent
                .post(url)
                .header("Authorization", &auth_hdr)
                .header("X-Emby-Token", &token)
                .send_json(body)
            {
                Ok(resp) => {
                    let code = resp.status().as_u16();
                    if !(200..300).contains(&code) {
                        append_jf_log(
                            &log_file,
                            "HTTP",
                            "DAEMON_SYNC",
                            &format!("{} {} HTTP {} | item_id={}", action, label, code, item_id),
                        );
                    }
                }
                Err(e) => {
                    append_jf_log(
                        &log_file,
                        "ERR",
                        "DAEMON_SYNC",
                        &format!("{} failed for item_id={}: {}", action, item_id, e),
                    );
                }
            }
        };

        match action {
            "start" => {
                post_json(&format!("{}/Sessions/Playing", api_url), &payload, "/Sessions/Playing");
            }
            "progress" => {
                post_json(&format!("{}/Sessions/Playing/Progress", api_url), &payload, "/Sessions/Playing/Progress");
                if !user_id.is_empty() {
                    let _ = agent
                        .post(&format!("{}/Users/{}/PlayingItems/{}/Progress?PositionTicks={}", api_url, user_id, item_id, ticks))
                        .header("Authorization", &auth_hdr)
                        .header("X-Emby-Token", &token)
                        .send_empty();
                    let played_now = force_played.unwrap_or(dur_sec > 0.0 && (pos_sec / dur_sec) >= 0.90);
                    let ud = json!({
                        "PlaybackPositionTicks": if played_now { 0 } else { ticks },
                        "Played": played_now
                    });
                    post_json(&format!("{}/Users/{}/Items/{}/UserData", api_url, user_id, item_id), &ud, "/UserData");
                }
            }
            "stop" => {
                payload["EventName"] = json!("PlaybackStopped");
                post_json(&format!("{}/Sessions/Playing/Stopped", api_url), &payload, "/Sessions/Playing/Stopped");
                if !user_id.is_empty() {
                    let played = force_played.unwrap_or(dur_sec > 0.0 && (pos_sec / dur_sec) >= 0.90);
                    let ud = json!({
                        "PlaybackPositionTicks": if played { 0 } else { ticks },
                        "Played": played
                    });
                    post_json(&format!("{}/Users/{}/Items/{}/UserData", api_url, user_id, item_id), &ud, "/UserData");
                }
            }
            _ => {}
        }
    });
}

fn run_toggle_hdr(arg: &str) {
    let home = std::env::var("HOME").unwrap_or_default();
    let local_cand = PathBuf::from(&home).join(".local/bin/toggle-hdr.sh");
    let script = if local_cand.exists() {
        Some(local_cand)
    } else {
        std::env::var("PATH")
            .ok()
            .and_then(|pv| std::env::split_paths(&pv).map(|d| d.join("toggle-hdr.sh")).find(|p| p.exists()))
    };
    if let Some(sp) = script {
        let _ = Command::new(sp)
            .arg(arg)
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .status();
    }
}

fn update_progress_entry(
    paths: &DaemonPaths,
    file_path: &str,
    pos: f64,
    dur: f64,
    is_done: Option<bool>,
    ext_sub: Option<&str>,
    auto_marked_on_next: Option<bool>,
) {
    if file_path.is_empty() {
        return;
    }
    let mut updated_entry: Option<Value> = None;
    let now = (now_ts() * 100.0).round() / 100.0;

    let _ = atomic_update_json_object(&paths.progress_file, true, false, |map| {
        let prev = map.get(file_path).and_then(|v| v.as_object());
        let prev_prog = prev.and_then(|p| p.get("progress")).and_then(|v| v.as_f64()).unwrap_or(0.0);
        let prev_watched = prev.and_then(|p| p.get("watched")).and_then(|v| v.as_bool()).unwrap_or(false);
        let prev_auto = prev.and_then(|p| p.get("auto_marked_on_next")).and_then(|v| v.as_bool()).unwrap_or(false);
        let prev_sub = prev.and_then(|p| p.get("ext_sub")).and_then(|v| v.as_str()).unwrap_or("").to_string();

        let raw_prog = if dur > 0.0 { (pos / dur).clamp(0.0, 1.0) } else { prev_prog };
        let watched = match is_done {
            Some(b) => b,
            None => prev_watched || raw_prog >= 0.90,
        };
        let prog = if watched && raw_prog < 0.90 { 1.0 } else { raw_prog };
        let auto_flag = match auto_marked_on_next {
            Some(b) => b && watched,
            None if is_done == Some(false) => false,
            None if raw_prog >= 0.90 => false,
            None => prev_auto && watched,
        };
        let sub_val = ext_sub.unwrap_or(&prev_sub);
        let pos_r = (pos * 100.0).round() / 100.0;
        let dur_r = (dur * 100.0).round() / 100.0;
        let prog_r = (prog * 10000.0).round() / 10000.0;

        let changed = match prev {
            Some(p) => {
                p.get("position").and_then(|v| v.as_f64()) != Some(pos_r)
                    || p.get("duration").and_then(|v| v.as_f64()) != Some(dur_r)
                    || p.get("progress").and_then(|v| v.as_f64()) != Some(prog_r)
                    || p.get("watched").and_then(|v| v.as_bool()) != Some(watched)
                    || p.get("ext_sub").and_then(|v| v.as_str()) != Some(sub_val)
                    || p.get("auto_marked_on_next").and_then(|v| v.as_bool()) != Some(auto_flag)
            }
            None => true,
        };
        if !changed {
            return false;
        }
        let ent = json!({
            "position": pos_r,
            "duration": dur_r,
            "progress": prog_r,
            "watched": watched,
            "ext_sub": sub_val,
            "auto_marked_on_next": auto_flag,
            "updated_at": now,
        });
        updated_entry = Some(ent.clone());
        map.insert(file_path.to_string(), ent);
        true
    });

    if let Some(ent) = updated_entry {
        if paths.jf_map_file.exists() {
            let _ = atomic_update_json_object(&paths.jf_map_file, true, false, |map| {
                if let Some(Value::Object(jf)) = map.get_mut(file_path) {
                    jf.insert("position".into(), ent["position"].clone());
                    jf.insert("duration".into(), ent["duration"].clone());
                    jf.insert("progress".into(), ent["progress"].clone());
                    jf.insert("watched".into(), ent["watched"].clone());
                    jf.insert("server_updated_at".into(), json!(now));
                    return true;
                }
                false
            });
        }
    }
}

fn check_airing_timers_once(paths: &DaemonPaths) {
    let schedules_val = load_json_value(&paths.schedules_file);
    let Some(mut schedules) = schedules_val.as_object().cloned() else {
        return;
    };
    if schedules.is_empty() {
        return;
    }
    let cfg = load_json_value(&paths.config_file);
    let ncfg = cfg.get("notification_settings").and_then(|v| v.as_object());
    let master_on = ncfg.and_then(|m| m.get("master_enabled")).and_then(|v| v.as_bool()).unwrap_or(true);
    let os_on = ncfg.and_then(|m| m.get("os_notifications_enabled")).and_then(|v| v.as_bool()).unwrap_or(true);
    if !master_on || !os_on {
        return;
    }
    let on_release = ncfg.and_then(|m| m.get("airing_on_release")).and_then(|v| v.as_bool()).unwrap_or(true);
    let ignored: HashSet<String> = cfg
        .get("airing_ignored_ids")
        .and_then(|v| v.as_array())
        .map(|a| a.iter().filter_map(|x| x.as_str().map(|s| s.to_string())).collect())
        .unwrap_or_default();
    let disabled_ids: HashSet<String> = ncfg
        .and_then(|m| m.get("disabled_anime_ids"))
        .and_then(|v| v.as_array())
        .map(|a| a.iter().filter_map(|x| x.as_str().map(|s| s.to_string())).collect())
        .unwrap_or_default();

    let state_val = load_json_value(&paths.airing_state_file);
    let mut state = state_val.as_object().cloned().unwrap_or_default();
    let mut notif_hist = state
        .get("notif_history")
        .and_then(|v| v.as_object())
        .cloned()
        .unwrap_or_default();

    let now = now_ts();
    let mut updated_sched = false;
    let mut updated_state = false;

    for (aid, data) in schedules.iter_mut() {
        let Some(obj) = data.as_object_mut() else { continue };
        if obj.get("status").and_then(|v| v.as_str()) != Some("currently_airing") {
            continue;
        }
        if ignored.contains(aid) || disabled_ids.contains(aid) {
            continue;
        }
        let next_ts = obj.get("next_air_timestamp").and_then(|v| v.as_f64()).unwrap_or(0.0);
        if next_ts <= 0.0 || now < next_ts {
            continue;
        }
        let mut cur_ep = obj.get("next_ep").and_then(|v| v.as_i64()).unwrap_or(1);
        let aired_ep = cur_ep;
        let total_eps = obj.get("total_eps").and_then(|v| v.as_i64());
        let mut cur_ts = next_ts;
        while now >= cur_ts {
            if let Some(tot) = total_eps {
                if cur_ep >= tot {
                    obj.insert("status".into(), json!("finished"));
                    break;
                }
            }
            cur_ts += 604800.0;
            cur_ep += 1;
        }
        obj.insert("next_air_timestamp".into(), json!(cur_ts as i64));
        obj.insert("next_ep".into(), json!(cur_ep));
        obj.insert("last_aired_ep".into(), json!(aired_ep));
        obj.insert("last_aired_timestamp".into(), json!(next_ts));
        updated_sched = true;

        let rel_key = format!("rel_{}_{}", aid, aired_ep);
        if on_release && !notif_hist.contains_key(&rel_key) {
            notif_hist.insert(rel_key, json!((now * 10.0).round() / 10.0));
            updated_state = true;
            let title = obj.get("title").and_then(|v| v.as_str()).unwrap_or("Anime");
            let poster = paths.cache_dir.join("airing_posters").join(format!("mal_{}_rounded.png", aid));
            let mut cmd = Command::new("notify-send");
            cmd.args(["-a", "Find Media Hub", "-u", "normal", "-t", "6000"]);
            if poster.is_file() {
                cmd.arg("-i").arg(poster);
            }
            cmd.arg(format!("🎬 {} — Episode {}", title, aired_ep));
            cmd.arg(format!("📡 Episode {} Has Just Aired!", aired_ep));
            let _ = cmd.stdout(Stdio::null()).stderr(Stdio::null()).spawn();
        }
    }

    if updated_sched {
        let _ = atomic_write_json(&paths.schedules_file, &Value::Object(schedules), true, false);
    }
    if updated_state {
        state.insert("notif_history".into(), Value::Object(notif_hist));
        let _ = atomic_write_json(&paths.airing_state_file, &Value::Object(state), true, false);
    }
    let _ = &paths.anime_cache_file;
}

struct SessionState {
    meta_file: String,
    playlist_file: String,
    is_syncplay: bool,
    active_file: String,
    base_dir: String,
    #[allow(dead_code)]
    hdr_mode: bool,
    initial_pos: f64,
    anonymous_mode: bool,
    initial_seek_done: bool,
    chapters_injected: bool,
    jellyfin: Value,
    stream_to_local: HashMap<String, String>,
    last_jf_sync_ts: f64,
    jf_started: bool,
    last_pos: f64,
    duration: f64,
    eof_reached: bool,
    last_sub: String,
    last_pl_pos: Option<i64>,
    switch_ts: f64,
    prev_final_pos: f64,
    expected_seek_pos: f64,
    created_ts: f64,
    connected_once: bool,
    sock: Option<UnixStream>,
}

fn discover_meta_files(dir: &Path, prefix: &str) -> Vec<PathBuf> {
    let mut out = Vec::new();
    if let Ok(rd) = fs::read_dir(dir) {
        for ent in rd.flatten() {
            let nm = ent.file_name().to_string_lossy().into_owned();
            if nm.starts_with(prefix) && nm.ends_with(".json") {
                out.push(ent.path());
            }
        }
    }
    out
}

fn get_loaded_external_subs(sock: &mut UnixStream, fallback_dir: &str) -> HashSet<String> {
    let mut set = HashSet::new();
    if let Ok(Some(Value::Array(tracks))) = query_ipc(sock, "track-list", 6) {
        for tr in tracks {
            if tr.get("type").and_then(|v| v.as_str()) == Some("sub")
                && tr.get("external").and_then(|v| v.as_bool()) == Some(true)
            {
                if let Some(ext_fn) = tr.get("external-filename").and_then(|v| v.as_str()) {
                    let res = resolve_mpv_path(ext_fn, fallback_dir);
                    if !res.is_empty() {
                        set.insert(res);
                    }
                }
            }
        }
    }
    set
}

fn detect_selected_external_sub(sock: &mut UnixStream, fallback_dir: &str) -> String {
    if let Ok(Some(Value::Array(tracks))) = query_ipc(sock, "track-list", 5) {
        for tr in tracks {
            if tr.get("type").and_then(|v| v.as_str()) == Some("sub")
                && tr.get("selected").and_then(|v| v.as_bool()) == Some(true)
                && tr.get("external").and_then(|v| v.as_bool()) == Some(true)
            {
                if let Some(ext_fn) = tr.get("external-filename").and_then(|v| v.as_str()) {
                    let res = resolve_mpv_path(ext_fn, fallback_dir);
                    if !res.is_empty() && Path::new(&res).exists() {
                        return res;
                    }
                }
            }
        }
    }
    String::new()
}

fn main() {
    let paths = get_paths();
    let _ = fs::write(&paths.pid_file, std::process::id().to_string());

    // Zero-polling idle wakeup using Linux inotify on runtime_dir!
    // Filter strictly to Create/Modify/Remove on find_mpv_* / find_syncplay_* manifests so
    // read_dir() Access events never cause a busy loop.
    let (tx, rx) = mpsc::channel();
    let mut watcher: Option<RecommendedWatcher> = RecommendedWatcher::new(
        move |res: Result<Event, notify::Error>| {
            if let Ok(ev) = res {
                let relevant_kind = matches!(
                    ev.kind,
                    EventKind::Create(_) | EventKind::Modify(_) | EventKind::Remove(_)
                );
                if relevant_kind {
                    let relevant_path = ev.paths.iter().any(|p| {
                        p.file_name()
                            .and_then(|n| n.to_str())
                            .map(|s| s.starts_with("find_mpv_") || s.starts_with("find_syncplay_"))
                            .unwrap_or(false)
                    });
                    if relevant_path {
                        let _ = tx.send(());
                    }
                }
            }
        },
        Config::default(),
    )
    .ok();
    if let Some(ref mut w) = watcher {
        let _ = w.watch(&paths.runtime_dir, RecursiveMode::NonRecursive);
    }

    let mut sessions: HashMap<String, SessionState> = HashMap::new();
    let mut syncplay_pending: HashMap<String, (Value, f64)> = HashMap::new();
    let mut active_hdr_sockets: HashSet<String> = HashSet::new();
    let mut last_airing_check = Instant::now() - Duration::from_secs(60);

    loop {
        if last_airing_check.elapsed() >= Duration::from_secs(60) {
            last_airing_check = Instant::now();
            check_airing_timers_once(&paths);
        }

        // Discover find_mpv_*.json manifests
        let mut meta_files = discover_meta_files(&paths.runtime_dir, "find_mpv_");
        meta_files.extend(discover_meta_files(Path::new("/tmp"), "find_mpv_"));
        for mf in meta_files {
            let Some(stem) = mf.file_stem().and_then(|s| s.to_str()) else { continue };
            let sock_path = mf
                .parent()
                .unwrap_or(&paths.runtime_dir)
                .join(format!("{}.sock", stem))
                .to_string_lossy()
                .into_owned();
            if sessions.contains_key(&sock_path) {
                continue;
            }
            let meta = load_json_value(&mf);
            if !meta.as_object().map(|m| !m.is_empty()).unwrap_or(false) {
                continue;
            }
            let raw_fp = meta.get("file_path").and_then(|v| v.as_str()).unwrap_or("");
            let init_file = resolve_mpv_path(raw_fp, "/");
            let base_dir = Path::new(&init_file)
                .parent()
                .map(|p| p.to_string_lossy().into_owned())
                .unwrap_or_default();
            let hdr_mode = meta.get("hdr_mode").and_then(|v| v.as_bool()).unwrap_or(false);
            let anon = meta.get("anonymous_mode").and_then(|v| v.as_bool()).unwrap_or(false);
            let jf = if anon {
                json!({})
            } else {
                meta.get("jellyfin").cloned().unwrap_or_else(|| json!({}))
            };
            let stream_map: HashMap<String, String> = meta
                .get("stream_to_local")
                .and_then(|v| v.as_object())
                .map(|m| {
                    m.iter()
                        .filter_map(|(k, v)| v.as_str().map(|s| (k.clone(), s.to_string())))
                        .collect()
                })
                .unwrap_or_default();

            sessions.insert(
                sock_path.clone(),
                SessionState {
                    meta_file: mf.to_string_lossy().into_owned(),
                    playlist_file: meta.get("playlist_file").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                    is_syncplay: false,
                    active_file: init_file,
                    base_dir,
                    hdr_mode,
                    initial_pos: meta.get("initial_pos").and_then(|v| v.as_f64()).unwrap_or(0.0),
                    anonymous_mode: anon,
                    initial_seek_done: meta.get("initial_seek_done").and_then(|v| v.as_bool()).unwrap_or(false),
                    chapters_injected: false,
                    jellyfin: jf,
                    stream_to_local: stream_map,
                    last_jf_sync_ts: 0.0,
                    jf_started: false,
                    last_pos: 0.0,
                    duration: 0.0,
                    eof_reached: false,
                    last_sub: String::new(),
                    last_pl_pos: None,
                    switch_ts: 0.0,
                    prev_final_pos: -1.0,
                    expected_seek_pos: 0.0,
                    created_ts: now_ts(),
                    connected_once: false,
                    sock: None,
                },
            );
            if hdr_mode {
                active_hdr_sockets.insert(sock_path);
            }
        }

        // Discover Syncplay manifests
        let sp_files = discover_meta_files(&paths.runtime_dir, "find_syncplay_");
        let active_metas: HashSet<String> = sessions.values().map(|s| s.meta_file.clone()).collect();
        for mf in sp_files {
            let mf_str = mf.to_string_lossy().into_owned();
            if syncplay_pending.contains_key(&mf_str) || active_metas.contains(&mf_str) {
                continue;
            }
            let meta = load_json_value(&mf);
            if meta.as_object().map(|m| !m.is_empty()).unwrap_or(false) {
                syncplay_pending.insert(mf_str, (meta, now_ts()));
            }
        }

        let sp_keys: Vec<String> = syncplay_pending.keys().cloned().collect();
        for mf_str in sp_keys {
            let Some((meta, created_ts)) = syncplay_pending.get(&mf_str).cloned() else { continue };
            let sp_pid = meta.get("syncplay_pid").and_then(|v| v.as_i64()).unwrap_or(0) as i32;
            let hdr_mode = meta.get("hdr_mode").and_then(|v| v.as_bool()).unwrap_or(false);
            let sp_sock = find_syncplay_mpv_socket(sp_pid);
            if !sp_sock.is_empty() && !sessions.contains_key(&sp_sock) {
                let raw_fp = meta.get("file_path").and_then(|v| v.as_str()).unwrap_or("");
                let init_file = if raw_fp.is_empty() { String::new() } else { resolve_mpv_path(raw_fp, "/") };
                let base_dir = Path::new(&init_file).parent().map(|p| p.to_string_lossy().into_owned()).unwrap_or_default();
                let anon = meta.get("anonymous_mode").and_then(|v| v.as_bool()).unwrap_or(false);
                let jf = if anon { json!({}) } else { meta.get("jellyfin").cloned().unwrap_or_else(|| json!({})) };
                sessions.insert(
                    sp_sock.clone(),
                    SessionState {
                        meta_file: mf_str.clone(),
                        playlist_file: String::new(),
                        is_syncplay: true,
                        active_file: init_file,
                        base_dir,
                        hdr_mode,
                        initial_pos: 0.0,
                        anonymous_mode: anon,
                        initial_seek_done: true,
                        chapters_injected: false,
                        jellyfin: jf,
                        stream_to_local: HashMap::new(),
                        last_jf_sync_ts: 0.0,
                        jf_started: false,
                        last_pos: 0.0,
                        duration: 0.0,
                        eof_reached: false,
                        last_sub: String::new(),
                        last_pl_pos: None,
                        switch_ts: 0.0,
                        prev_final_pos: -1.0,
                        expected_seek_pos: 0.0,
                        created_ts: now_ts(),
                        connected_once: false,
                        sock: None,
                    },
                );
                if hdr_mode {
                    active_hdr_sockets.insert(sp_sock);
                }
                syncplay_pending.remove(&mf_str);
            } else {
                let alive = is_pid_alive(sp_pid);
                let age = now_ts() - created_ts;
                if (!alive && age > 3.0) || !Path::new(&mf_str).exists() {
                    syncplay_pending.remove(&mf_str);
                    let _ = fs::remove_file(&mf_str);
                    if hdr_mode && active_hdr_sockets.is_empty() {
                        run_toggle_hdr("--off");
                    }
                }
            }
        }

        // Poll active sessions
        let mut dead_sockets = Vec::new();
        let keys: Vec<String> = sessions.keys().cloned().collect();
        for sock_path in keys {
            let Some(st) = sessions.get_mut(&sock_path) else { continue };
            if !Path::new(&sock_path).exists() {
                if st.connected_once || (now_ts() - st.created_ts > 4.0) {
                    dead_sockets.push(sock_path);
                }
                continue;
            }
            if st.sock.is_none() {
                match UnixStream::connect(&sock_path) {
                    Ok(s) => {
                        let _ = s.set_read_timeout(Some(Duration::from_millis(600)));
                        let _ = s.set_write_timeout(Some(Duration::from_millis(600)));
                        st.sock = Some(s);
                        st.connected_once = true;
                    }
                    Err(_) => {
                        if st.connected_once || (now_ts() - st.created_ts > 4.0) {
                            dead_sockets.push(sock_path);
                        }
                        continue;
                    }
                }
            }

            let Some(ref mut s) = st.sock else { continue };
            let poll_res = (|| -> std::io::Result<()> {
                let cur_mpv_path = query_ipc(s, "path", 4)?
                    .and_then(|v| v.as_str().map(|x| x.to_string()))
                    .unwrap_or_default();
                let resolved = if cur_mpv_path.starts_with("http://") || cur_mpv_path.starts_with("https://") {
                    st.stream_to_local
                        .get(&cur_mpv_path)
                        .cloned()
                        .unwrap_or_else(|| st.active_file.clone())
                } else {
                    resolve_mpv_path(&cur_mpv_path, &st.base_dir)
                };

                if !resolved.is_empty() && Path::new(&resolved).exists() && resolved != st.active_file {
                    let nav_ev = query_ipc(s, "user-data/find-nav-event", 20)?;
                    let cur_pl_pos = query_ipc(s, "playlist-pos", 19)?.and_then(|v| v.as_i64());
                    let ev_fresh = nav_ev
                        .as_ref()
                        .and_then(|v| v.get("ts"))
                        .and_then(|v| v.as_f64())
                        .map(|ts| (now_ts() - ts) < 15.0)
                        .unwrap_or(false);
                    let mut is_next = false;
                    let mut is_prev = false;
                    if ev_fresh {
                        if let Some(dir) = nav_ev.as_ref().and_then(|v| v.get("dir")).and_then(|v| v.as_str()) {
                            is_next = dir.eq_ignore_ascii_case("next");
                            is_prev = dir.eq_ignore_ascii_case("prev");
                        }
                    }
                    if !is_next && !is_prev {
                        if let (Some(cp), Some(pp)) = (cur_pl_pos, st.last_pl_pos) {
                            is_next = cp > pp;
                            is_prev = cp < pp;
                        }
                    }
                    let mut depart_pos = st.last_pos;
                    let mut depart_dur = st.duration;
                    if ev_fresh {
                        if let Some(ev) = nav_ev.as_ref() {
                            if let Some(ep) = ev.get("pos").and_then(|v| v.as_f64()) {
                                if ep > depart_pos { depart_pos = ep; }
                            }
                            if let Some(ed) = ev.get("dur").and_then(|v| v.as_f64()) {
                                if ed > 0.0 && depart_dur <= 0.0 { depart_dur = ed; }
                            }
                        }
                    }
                    if !st.anonymous_mode && depart_dur > 0.0 && depart_pos > 0.0 {
                        let ratio = depart_pos / depart_dur;
                        let real_end = st.eof_reached || ratio >= 0.88;
                        let next_70 = !real_end && is_next && ratio >= 0.70;
                        let prev_done = real_end || next_70;
                        update_progress_entry(&paths, &st.active_file, depart_pos, depart_dur, Some(prev_done), None, Some(next_70));
                        if st.jellyfin.get("item_id").is_some() {
                            post_jellyfin_event_async(st.jellyfin.clone(), "stop", depart_pos, depart_dur, false, if next_70 { Some(true) } else { None }, paths.jf_log_file.clone());
                        }
                    }
                    st.prev_final_pos = depart_pos;
                    st.active_file = resolved.clone();
                    st.base_dir = Path::new(&resolved).parent().map(|p| p.to_string_lossy().into_owned()).unwrap_or_default();
                    st.last_pos = 0.0;
                    st.duration = 0.0;
                    st.eof_reached = false;
                    st.last_sub.clear();
                    st.switch_ts = now_ts();
                    if cur_pl_pos.is_some() { st.last_pl_pos = cur_pl_pos; }

                    let jf_map = load_json_value(&paths.jf_map_file);
                    let cfg = load_json_value(&paths.config_file);
                    let jf_enabled = cfg.get("jellyfin_enabled").and_then(|v| v.as_bool()).unwrap_or(true);
                    let jf_token = cfg.get("jellyfin_token").and_then(|v| v.as_str()).unwrap_or("");
                    if !st.anonymous_mode && jf_enabled && !jf_token.is_empty() {
                        if let Some(Value::Object(mut nm)) = jf_map.get(&resolved).cloned() {
                            nm.insert("api_url".into(), cfg.get("jellyfin_url").cloned().unwrap_or_else(|| json!("")));
                            nm.insert("api_token".into(), json!(jf_token));
                            nm.insert("user_id".into(), cfg.get("jellyfin_user_id").cloned().unwrap_or_else(|| json!("")));
                            nm.insert("play_session_id".into(), json!(format!("find_{}", now_ts() as i64)));
                            st.jellyfin = Value::Object(nm);
                            st.chapters_injected = false;
                            st.jf_started = false;
                        } else {
                            st.jellyfin = json!({});
                        }
                    } else {
                        st.jellyfin = json!({});
                    }

                    let all_prog = load_json_value(&paths.progress_file);
                    let saved = all_prog.get(&resolved).and_then(|v| v.as_object());
                    let saved_pos = saved.and_then(|m| m.get("position")).and_then(|v| v.as_f64()).unwrap_or(0.0);
                    let saved_dur = saved.and_then(|m| m.get("duration")).and_then(|v| v.as_f64()).unwrap_or(0.0);
                    let mut saved_watched = saved.and_then(|m| m.get("watched")).and_then(|v| v.as_bool()).unwrap_or(false);
                    let was_auto = saved.and_then(|m| m.get("auto_marked_on_next")).and_then(|v| v.as_bool()).unwrap_or(false);
                    let revert = was_auto || (is_prev && saved_watched && saved_pos > 5.0 && (saved_dur <= 0.0 || saved_pos < saved_dur * 0.88));
                    if revert && !st.anonymous_mode {
                        update_progress_entry(&paths, &resolved, saved_pos, saved_dur, Some(false), None, Some(false));
                        saved_watched = false;
                    }
                    if !st.is_syncplay {
                        if let Ok(Some(Value::Array(tracks))) = query_ipc(s, "track-list", 7) {
                            for tr in tracks {
                                if tr.get("type").and_then(|v| v.as_str()) == Some("sub")
                                    && tr.get("external").and_then(|v| v.as_bool()) == Some(true)
                                {
                                    if let Some(id) = tr.get("id").and_then(|v| v.as_i64()) {
                                        send_ipc_cmd(s, json!(["sub-remove", id]), 8);
                                    }
                                }
                            }
                        }
                        let mut loaded = get_loaded_external_subs(s, &st.base_dir);
                        if let Some(ns) = saved.and_then(|m| m.get("ext_sub")).and_then(|v| v.as_str()) {
                            if !ns.is_empty() && Path::new(ns).exists() {
                                let abs_ns = resolve_mpv_path(ns, &st.base_dir);
                                if loaded.insert(abs_ns.clone()) {
                                    send_ipc_cmd(s, json!(["sub-add", abs_ns, "select"]), 10);
                                }
                                st.last_sub = abs_ns;
                            }
                        }
                        for auto_sub in find_matching_external_subs(&resolved) {
                            if loaded.insert(auto_sub.clone()) {
                                let mode = if loaded.len() == 1 { "select" } else { "auto" };
                                send_ipc_cmd(s, json!(["sub-add", auto_sub, mode]), 10);
                            }
                        }
                        if (revert || !saved_watched) && saved_pos > 5.0 {
                            send_ipc_cmd(s, json!(["set_property", "time-pos", saved_pos]), 11);
                            st.expected_seek_pos = saved_pos;
                        } else {
                            send_ipc_cmd(s, json!(["set_property", "time-pos", 0.0]), 11);
                            st.expected_seek_pos = 0.0;
                        }
                    }
                    return Ok(());
                }

                if let Some(cp) = query_ipc(s, "playlist-pos", 19)?.and_then(|v| v.as_i64()) {
                    st.last_pl_pos = Some(cp);
                }
                let dur_val = query_ipc(s, "duration", 2)?.and_then(|v| v.as_f64());
                let mut pos_val = query_ipc(s, "time-pos", 1)?.and_then(|v| v.as_f64());
                let eof_val = query_ipc(s, "eof-reached", 3)?.and_then(|v| v.as_bool()).unwrap_or(false);

                if let Some(dv) = dur_val {
                    if dv > 0.0 {
                        st.duration = dv;
                        if !st.chapters_injected {
                            st.chapters_injected = true;
                            if let Some(chapters) = st.jellyfin.get("chapters").cloned() {
                                if chapters.as_array().map(|a| !a.is_empty()).unwrap_or(false) {
                                    let existing = query_ipc(s, "chapter-list", 14)?;
                                    let is_empty = existing.as_ref().and_then(|v| v.as_array()).map(|a| a.is_empty()).unwrap_or(true);
                                    if is_empty {
                                        send_ipc_cmd(s, json!(["set_property", "chapter-list", chapters]), 15);
                                    }
                                }
                            }
                            if !st.is_syncplay {
                                let mut already = get_loaded_external_subs(s, &st.base_dir);
                                let prog_val = load_json_value(&paths.progress_file);
                                if let Some(saved_sub) = prog_val.get(&st.active_file).and_then(|v| v.get("ext_sub")).and_then(|v| v.as_str()) {
                                    if !saved_sub.is_empty() && Path::new(saved_sub).exists() {
                                        let abs_s = resolve_mpv_path(saved_sub, &st.base_dir);
                                        if already.insert(abs_s.clone()) {
                                            send_ipc_cmd(s, json!(["sub-add", abs_s, "select"]), 18);
                                        }
                                        st.last_sub = abs_s;
                                    }
                                }
                                for auto_sub in find_matching_external_subs(&st.active_file) {
                                    if already.insert(auto_sub.clone()) {
                                        let mode = if already.len() == 1 { "select" } else { "auto" };
                                        send_ipc_cmd(s, json!(["sub-add", auto_sub, mode]), 18);
                                    }
                                }
                            }
                        }
                        if !st.initial_seek_done && !st.is_syncplay {
                            st.initial_seek_done = true;
                            let mp = PathBuf::from(&st.meta_file);
                            if mp.exists() {
                                let _ = atomic_update_json_object(&mp, true, false, |m| {
                                    m.insert("initial_seek_done".into(), json!(true));
                                    true
                                });
                            }
                            if st.initial_pos > 5.0 && st.initial_pos < st.duration * 0.95 {
                                send_ipc_cmd(s, json!(["set_property", "time-pos", st.initial_pos]), 12);
                                pos_val = Some(st.initial_pos);
                            }
                        }
                    }
                }

                if let Some(fp) = pos_val {
                    if fp >= 0.0 {
                        if st.switch_ts > 0.0 {
                            let elapsed = now_ts() - st.switch_ts;
                            if elapsed < 4.5 && st.prev_final_pos > 15.0 && (fp - st.prev_final_pos).abs() < 12.0 {
                                return Ok(());
                            }
                            if elapsed < 2.5 && st.expected_seek_pos == 0.0 && fp > 30.0 {
                                return Ok(());
                            }
                        }
                        st.last_pos = fp;
                    }
                }
                if eof_val {
                    st.eof_reached = true;
                }

                let ext_sub = detect_selected_external_sub(s, &st.base_dir);
                let can_record_sub = st.switch_ts == 0.0 || (now_ts() - st.switch_ts) >= 2.0;
                if can_record_sub && !st.anonymous_mode && !ext_sub.is_empty() && ext_sub != st.last_sub {
                    st.last_sub = ext_sub.clone();
                    update_progress_entry(&paths, &st.active_file, st.last_pos, st.duration, None, Some(&ext_sub), None);
                }

                if !st.anonymous_mode && st.duration > 0.0 && st.last_pos > 0.0 {
                    let is_done = st.eof_reached || (st.last_pos / st.duration) >= 0.90;
                    update_progress_entry(&paths, &st.active_file, st.last_pos, st.duration, Some(is_done), None, None);
                    if st.jellyfin.get("item_id").is_some() {
                        let nt = now_ts();
                        if !st.jf_started {
                            st.jf_started = true;
                            st.last_jf_sync_ts = nt;
                            post_jellyfin_event_async(st.jellyfin.clone(), "start", st.last_pos, st.duration, false, None, paths.jf_log_file.clone());
                        } else if (nt - st.last_jf_sync_ts) >= 2.5 {
                            st.last_jf_sync_ts = nt;
                            let paused = query_ipc(s, "pause", 17)?.and_then(|v| v.as_bool()).unwrap_or(false);
                            post_jellyfin_event_async(st.jellyfin.clone(), "progress", st.last_pos, st.duration, paused, None, paths.jf_log_file.clone());
                        }
                    }
                }
                Ok(())
            })();

            if poll_res.is_err() {
                st.sock = None;
                if st.connected_once || (now_ts() - st.created_ts > 4.0) {
                    dead_sockets.push(sock_path);
                }
            }
        }

        for sp in dead_sockets {
            if let Some(st) = sessions.remove(&sp) {
                if !st.anonymous_mode && st.duration > 0.0 && st.last_pos > 0.0 {
                    let is_done = st.eof_reached || (st.last_pos / st.duration) >= 0.90;
                    update_progress_entry(&paths, &st.active_file, st.last_pos, st.duration, Some(is_done), None, None);
                    if st.jellyfin.get("item_id").is_some() {
                        post_jellyfin_event_async(st.jellyfin.clone(), "stop", st.last_pos, st.duration, false, None, paths.jf_log_file.clone());
                    }
                }
                if !st.is_syncplay {
                    let _ = fs::remove_file(&sp);
                }
                if !st.meta_file.is_empty() {
                    let _ = fs::remove_file(&st.meta_file);
                }
                if !st.playlist_file.is_empty() {
                    let _ = fs::remove_file(&st.playlist_file);
                }
                if active_hdr_sockets.remove(&sp) && active_hdr_sockets.is_empty() {
                    run_toggle_hdr("--off");
                }
            }
        }

        // Active playback polls every 500ms; idle sleeps via inotify up to 60s (0% CPU!)
        let wait_dur = if !sessions.is_empty() || !syncplay_pending.is_empty() {
            Duration::from_millis(500)
        } else {
            Duration::from_secs(60)
        };
        let _ = rx.recv_timeout(wait_dur);
    }
}
