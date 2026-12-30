use std::collections::{HashMap, HashSet, VecDeque};
use std::fs;
use std::io::{self, Read, Write};
use std::os::unix::net::UnixStream;
use std::path::{Path, PathBuf};
use std::time::{Duration, Instant};

use serde_json::Value;

use crate::dir_scan::{ext_of_lower, is_subtitle_ext, stem_of};

pub fn resolve_mpv_path(raw_path: &str, fallback_dir: &str) -> String {
    let mut p = raw_path.trim().to_string();
    if p.is_empty() {
        return String::new();
    }
    if let Some(rest) = p.strip_prefix("file://") {
        let stripped = match rest.find('/') {
            Some(i) => &rest[i..],
            None => rest,
        };
        p = percent_decode(stripped);
    }
    let path = Path::new(&p);
    let abs = if path.is_absolute() {
        path.to_path_buf()
    } else {
        Path::new(fallback_dir).join(path)
    };
    normalize_path(&abs)
}

fn percent_decode(s: &str) -> String {
    let bytes = s.as_bytes();
    let mut out = Vec::with_capacity(bytes.len());
    let mut i = 0;
    while i < bytes.len() {
        if bytes[i] == b'%' && i + 2 < bytes.len() {
            if let Ok(hex_str) = std::str::from_utf8(&bytes[i + 1..i + 3]) {
                if let Ok(b) = u8::from_str_radix(hex_str, 16) {
                    out.push(b);
                    i += 3;
                    continue;
                }
            }
        }
        out.push(bytes[i]);
        i += 1;
    }
    String::from_utf8_lossy(&out).into_owned()
}

fn normalize_path(p: &Path) -> String {
    let mut comps = Vec::new();
    for c in p.components() {
        match c {
            std::path::Component::ParentDir => {
                comps.pop();
            }
            std::path::Component::CurDir => {}
            other => comps.push(other),
        }
    }
    let mut out = PathBuf::new();
    for c in comps {
        out.push(c);
    }
    out.to_string_lossy().into_owned()
}

pub fn find_matching_external_subs(video_file_path: &str) -> Vec<String> {
    let vp = Path::new(video_file_path);
    if !vp.is_file() {
        return Vec::new();
    }
    let Some(parent) = vp.parent() else {
        return Vec::new();
    };
    let stem = vp.file_stem().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default();
    let stem_low = stem.to_lowercase();
    let mut search_dirs = vec![parent.to_path_buf()];
    for sd_name in ["Subs", "subs", "Subtitles", "subtitles", stem.as_str()] {
        let sd = parent.join(sd_name);
        if sd.is_dir() {
            search_dirs.push(sd);
        }
    }

    let mut matched = Vec::new();
    let mut seen = HashSet::new();
    for sdir in search_dirs {
        let Ok(rd) = fs::read_dir(&sdir) else { continue };
        for ent in rd.flatten() {
            let p = ent.path();
            if !p.is_file() {
                continue;
            }
            let name = ent.file_name().to_string_lossy().into_owned();
            let nl = name.to_lowercase();
            let ext = ext_of_lower(&nl);
            if !is_subtitle_ext(ext) {
                continue;
            }
            let sub_stem_low = stem_of(&nl);
            let is_match = sub_stem_low == stem_low
                || sub_stem_low.starts_with(&format!("{}.", stem_low))
                || sub_stem_low.starts_with(&format!("{}_", stem_low))
                || sub_stem_low.starts_with(&format!("{}-", stem_low))
                || sub_stem_low.starts_with(&format!("{} ", stem_low));
            if is_match {
                let abs = normalize_path(&p);
                if seen.insert(abs.clone()) {
                    matched.push(abs);
                }
            }
        }
    }

    matched.sort_by(|a, b| {
        let key = |ps: &str| {
            let nl = Path::new(ps)
                .file_stem()
                .map(|s| s.to_string_lossy().to_lowercase())
                .unwrap_or_default();
            let is_ar = [".ar", "_ar", "-ar", "arabic", "ara"].iter().any(|k| nl.contains(k));
            let pl = ps.to_lowercase();
            let is_ass = pl.ends_with(".ass") || pl.ends_with(".ssa");
            (if is_ar { 0u8 } else { 1u8 }, if is_ass { 0u8 } else { 1u8 }, ps.to_string())
        };
        key(a).cmp(&key(b))
    });
    matched
}

pub fn query_ipc(sock: &mut UnixStream, prop: &str, req_id: u64) -> io::Result<Option<Value>> {
    let cmd = serde_json::json!({
        "command": ["get_property", prop],
        "request_id": req_id
    })
    .to_string()
        + "\n";
    sock.write_all(cmd.as_bytes())?;
    sock.set_read_timeout(Some(Duration::from_millis(450)))?;
    let mut buf = Vec::with_capacity(2048);
    let mut chunk = [0u8; 4096];
    let deadline = Instant::now() + Duration::from_millis(450);

    while Instant::now() < deadline {
        match sock.read(&mut chunk) {
            Ok(0) => {
                return Err(io::Error::new(io::ErrorKind::ConnectionReset, "EOF on IPC socket"));
            }
            Ok(n) => {
                buf.extend_from_slice(&chunk[..n]);
                while let Some(pos) = memchr::memchr(b'\n', &buf) {
                    let line: Vec<u8> = buf.drain(..=pos).collect();
                    if let Ok(val) = serde_json::from_slice::<Value>(&line[..line.len() - 1]) {
                        if val.get("request_id").and_then(|v| v.as_u64()) == Some(req_id) {
                            if val.get("error").and_then(|v| v.as_str()) == Some("success") {
                                return Ok(val.get("data").cloned());
                            }
                            return Ok(None);
                        }
                    }
                }
            }
            Err(e) if e.kind() == io::ErrorKind::WouldBlock || e.kind() == io::ErrorKind::TimedOut => {
                break;
            }
            Err(e) => return Err(e),
        }
    }
    Ok(None)
}

pub fn send_ipc_cmd(sock: &mut UnixStream, cmd_list: Value, req_id: u64) {
    let payload = serde_json::json!({
        "command": cmd_list,
        "request_id": req_id
    })
    .to_string()
        + "\n";
    if sock.write_all(payload.as_bytes()).is_err() {
        return;
    }
    let _ = sock.set_read_timeout(Some(Duration::from_millis(250)));
    let mut chunk = [0u8; 2048];
    let mut buf = Vec::new();
    let deadline = Instant::now() + Duration::from_millis(250);
    while Instant::now() < deadline {
        match sock.read(&mut chunk) {
            Ok(0) | Err(_) => break,
            Ok(n) => {
                buf.extend_from_slice(&chunk[..n]);
                let needle = req_id.to_string();
                let s = String::from_utf8_lossy(&buf);
                if s.contains("\"request_id\"") && s.contains(&needle) {
                    break;
                }
            }
        }
    }
}

pub fn is_pid_alive(pid: i32) -> bool {
    pid > 0 && Path::new(&format!("/proc/{}", pid)).exists()
}

pub fn find_syncplay_mpv_socket(syncplay_pid: i32) -> String {
    if !is_pid_alive(syncplay_pid) {
        return String::new();
    }
    let mut children_map: HashMap<i32, Vec<i32>> = HashMap::new();
    let Ok(rd) = fs::read_dir("/proc") else {
        return String::new();
    };
    for ent in rd.flatten() {
        let nm = ent.file_name().to_string_lossy().into_owned();
        let Ok(pid) = nm.parse::<i32>() else { continue };
        let Ok(stat) = fs::read_to_string(format!("/proc/{}/stat", pid)) else { continue };
        let Some(rp) = stat.rfind(')') else { continue };
        let mut fields = stat[rp + 2..].split_whitespace();
        let _state = fields.next();
        if let Some(ppid_s) = fields.next() {
            if let Ok(ppid) = ppid_s.parse::<i32>() {
                children_map.entry(ppid).or_default().push(pid);
            }
        }
    }

    let mut queue = VecDeque::new();
    let mut visited = HashSet::new();
    queue.push_back((syncplay_pid, 0usize));
    visited.insert(syncplay_pid);

    while let Some((cur, depth)) = queue.pop_front() {
        if depth > 5 {
            continue;
        }
        if cur != syncplay_pid {
            if let Ok(cmd) = fs::read(format!("/proc/{}/cmdline", cur)) {
                let args: Vec<String> = cmd
                    .split(|&b| b == 0)
                    .filter(|s| !s.is_empty())
                    .map(|s| String::from_utf8_lossy(s).into_owned())
                    .collect();
                if let Some(first) = args.first() {
                    let bn = Path::new(first)
                        .file_name()
                        .map(|s| s.to_string_lossy().to_lowercase())
                        .unwrap_or_default();
                    if bn.contains("mpv") {
                        for (idx, arg) in args.iter().enumerate() {
                            let ipc = if let Some(v) = arg.strip_prefix("--input-ipc-server=") {
                                v.trim().to_string()
                            } else if arg == "--input-ipc-server" && idx + 1 < args.len() {
                                args[idx + 1].trim().to_string()
                            } else {
                                String::new()
                            };
                            if !ipc.is_empty() && Path::new(&ipc).exists() {
                                return ipc;
                            }
                        }
                    }
                }
            }
        }
        if let Some(kids) = children_map.get(&cur) {
            for &kid in kids {
                if visited.insert(kid) {
                    queue.push_back((kid, depth + 1));
                }
            }
        }
    }
    String::new()
}
