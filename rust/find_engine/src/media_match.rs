use std::fs::{self, File};
use std::io::{self, Read, Seek, SeekFrom, Write};
use std::os::unix::fs::MetadataExt;
use std::path::Path;
use std::sync::OnceLock;
use std::time::{SystemTime, UNIX_EPOCH};

use regex::Regex;

use crate::dir_scan::{ext_of_lower, is_manga_ext, is_video_ext, stem_of};

pub fn parse_season_episode(filename: &str) -> (Option<i32>, Option<f64>, String) {
    static RE_SE: OnceLock<Regex> = OnceLock::new();
    static RE_X: OnceLock<Regex> = OnceLock::new();
    static RE_SN: OnceLock<Regex> = OnceLock::new();
    static RE_CRC: OnceLock<Regex> = OnceLock::new();
    static RE_BNUM: OnceLock<Regex> = OnceLock::new();
    static RE_BR: OnceLock<Regex> = OnceLock::new();
    static RE_HALF: OnceLock<Regex> = OnceLock::new();
    static RE_DOTS: OnceLock<Regex> = OnceLock::new();
    static RE_TECH: OnceLock<Regex> = OnceLock::new();
    static RE_SEASON: OnceLock<Regex> = OnceLock::new();
    static RE_KW: OnceLock<Regex> = OnceLock::new();
    static RE_DASH: OnceLock<Regex> = OnceLock::new();
    static RE_SP: OnceLock<Regex> = OnceLock::new();
    static RE_NUM: OnceLock<Regex> = OnceLock::new();

    let fmt_ep = |raw_s: &str| -> (f64, String) {
        let val = raw_s.parse::<f64>().unwrap_or(0.0);
        let clean = if val.fract() == 0.0 {
            format!("{}", val as i64)
        } else {
            format!("{}", val)
        };
        (val, clean)
    };

    let stem = stem_of(filename);
    let re_se = RE_SE.get_or_init(|| {
        Regex::new(r"(?:^|[\s\._\-\[\(])[Ss](\d{1,2})[\s\._\-]*[Ee](\d{1,4}(?:\.\d)?)(?:[vV]\d+)?(?:$|[\s\._\-\]\)]|\b)").unwrap()
    });
    if let Some(c) = re_se.captures(stem) {
        let (ep_f, ep_s) = fmt_ep(c.get(2).unwrap().as_str());
        return (c.get(1).unwrap().as_str().parse::<i32>().ok(), Some(ep_f), ep_s);
    }

    let re_x = RE_X.get_or_init(|| {
        Regex::new(r"(?:^|[\s\._\-\[\(])(\d{1,2})[xX](\d{1,3}(?:\.\d)?)(?:[vV]\d+)?(?:$|[\s\._\-\]\)]|\b)").unwrap()
    });
    if let Some(c) = re_x.captures(stem) {
        let sn = c.get(1).unwrap().as_str().parse::<i32>().unwrap_or(99);
        if sn < 50 {
            let (ep_f, ep_s) = fmt_ep(c.get(2).unwrap().as_str());
            return (Some(sn), Some(ep_f), ep_s);
        }
    }

    let re_sn = RE_SN.get_or_init(|| Regex::new(r"(?i)\b(?:Season\s*(\d{1,2})|S(\d{1,2}))\b").unwrap());
    let season_num = re_sn
        .captures(stem)
        .and_then(|c| c.get(1).or_else(|| c.get(2)))
        .and_then(|m| m.as_str().parse::<i32>().ok());

    let re_crc = RE_CRC.get_or_init(|| Regex::new(r"[\[\(][0-9A-Fa-f]{8}[\]\)]").unwrap());
    let s1 = re_crc.replace_all(stem, " ");

    let re_bnum = RE_BNUM.get_or_init(|| Regex::new(r"(?i)\[(\d{1,3}(?:\.\d)?)(?:v\d+)?\]").unwrap());
    let mut bracket_ep: Option<String> = None;
    for c in re_bnum.captures_iter(&s1) {
        let raw = c.get(1).unwrap().as_str();
        let v = raw.parse::<f64>().unwrap_or(-1.0);
        let iv = v as i64;
        if v >= 0.0 && v < 1900.0 && !matches!(iv, 480 | 576 | 720 | 1080 | 264 | 265) {
            bracket_ep = Some(raw.to_string());
        }
    }

    let re_br = RE_BR.get_or_init(|| Regex::new(r"\[[^\]]*\]|\([^\)]*\)").unwrap());
    let s2 = re_br.replace_all(&s1, " ");
    let re_half = RE_HALF.get_or_init(|| Regex::new(r"(\d)\.5\b").unwrap());
    let s3 = re_half.replace_all(&s2, "${1}\x01HALFEP\x01");
    let re_dots = RE_DOTS.get_or_init(|| Regex::new(r"[\._]+").unwrap());
    let s4 = re_dots.replace_all(&s3, " ").replace("\x01HALFEP\x01", ".5");

    let re_tech = RE_TECH.get_or_init(|| {
        Regex::new(concat!(
            r"(?i)\b(?:\d{3,4}p|\d{3,4}x\d{3,4}|4K|8K|UHD|FHD|HD|SD|",
            r"[xh]\s*26[45]|HEVC|AVC|AV1|VP9|10\s*bit|8\s*bit|12\s*bit|Hi10P?|",
            r"HDR10\+?|HDR|DV|DoVi|HLG|SDR|WEB\s*DL|WEBRip|WEB|Blu\s*Ray|BDRip|BD|REMUX|",
            r"AAC\d*|FLAC|EAC3|AC3|DDP\d*|Opus|MP3|TrueHD|Atmos|DTS|Dual\s*Audio|",
            r"(?:19|20)\d{2})\b"
        ))
        .unwrap()
    });
    let s5 = re_tech.replace_all(&s4, " ");
    let re_season = RE_SEASON.get_or_init(|| {
        Regex::new(r"(?i)\b(?:Season\s*\d{1,2}|S\d{1,2}|Part\s*\d{1,2}|Cour\s*\d{1,2})\b").unwrap()
    });
    let s_no_season = re_season.replace_all(&s5, " ");

    let re_kw = RE_KW.get_or_init(|| {
        Regex::new(r"(?i)(?:\b(?:Ep?(?:isode)?|Cap(?:itulo)?)|\#)\s*(\d{1,4}(?:\.\d)?)(?:v\d+)?\b").unwrap()
    });
    if let Some(c) = re_kw.captures(&s_no_season) {
        let (ep_f, ep_s) = fmt_ep(c.get(1).unwrap().as_str());
        return (season_num, Some(ep_f), ep_s);
    }

    let re_dash = RE_DASH.get_or_init(|| {
        Regex::new(r"(?i)-\s*(\d{1,4}(?:\.\d)?)(?:v\d+)?(?:\b|\s|-|$)").unwrap()
    });
    if let Some(c) = re_dash.captures(&s_no_season) {
        let (ep_f, ep_s) = fmt_ep(c.get(1).unwrap().as_str());
        return (season_num, Some(ep_f), ep_s);
    }

    if let Some(raw) = bracket_ep {
        let (ep_f, ep_s) = fmt_ep(&raw);
        return (season_num, Some(ep_f), ep_s);
    }

    let re_sp = RE_SP.get_or_init(|| Regex::new(r"\s+").unwrap());
    let s_clean = re_sp.replace_all(&s_no_season, " ").trim().to_string();
    let re_num = RE_NUM.get_or_init(|| Regex::new(r"(?i)\b(\d{1,4}(?:\.\d)?)(?:v\d+)?\b").unwrap());
    let matches: Vec<_> = re_num.captures_iter(&s_clean).collect();
    if let Some(chosen) = matches.last() {
        let m0 = chosen.get(0).unwrap();
        if !(m0.start() == 0 && matches.len() == 1 && s_clean.len() > m0.as_str().len() + 2) {
            let raw = chosen.get(1).unwrap().as_str();
            if let Ok(v) = raw.parse::<f64>() {
                if (0.0..=1999.0).contains(&v) {
                    let (ep_f, ep_s) = fmt_ep(raw);
                    return (season_num, Some(ep_f), ep_s);
                }
            }
        }
    }

    (season_num, None, String::new())
}

pub fn trim_log_file_if_needed(log_path: &Path, max_bytes: u64, trim_target_bytes: u64) -> io::Result<bool> {
    let Ok(meta) = fs::metadata(log_path) else {
        return Ok(false);
    };
    let sz = meta.len();
    if sz <= max_bytes {
        return Ok(false);
    }
    let mut f = File::open(log_path)?;
    let start = sz.saturating_sub(trim_target_bytes);
    f.seek(SeekFrom::Start(start))?;
    let mut tail = Vec::new();
    f.read_to_end(&mut tail)?;
    let slice = match memchr::memchr(b'\n', &tail) {
        Some(idx) => &tail[idx + 1..],
        None => &tail[..],
    };
    let tmp = log_path.with_extension("tmp");
    {
        let mut wf = File::create(&tmp)?;
        wf.write_all(slice)?;
        wf.flush()?;
    }
    fs::rename(&tmp, log_path)?;
    Ok(true)
}

#[derive(Clone, Debug)]
pub struct RecentMediaFile {
    pub ts: f64,
    pub is_movie: bool,
    pub is_manga: bool,
    pub show_path: String,
    pub show_name: String,
    pub file_path: String,
    pub file_name: String,
}

pub fn scan_mediahub_recent_files(libs: &[(String, String)], window_sec: f64) -> Vec<RecentMediaFile> {
    let now_ts = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs_f64())
        .unwrap_or(0.0);
    let mut out = Vec::new();

    for (lp, mode) in libs {
        if lp.is_empty() || !Path::new(lp).is_dir() {
            continue;
        }
        let is_movie_lib = mode == "movies";
        let is_manga_lib = mode == "manga";
        let Ok(rd) = fs::read_dir(lp) else { continue };
        for ent in rd.flatten() {
            let sname = ent.file_name().to_string_lossy().into_owned();
            if sname.starts_with('.') {
                continue;
            }
            let sp = ent.path();
            let sp_str = sp.to_string_lossy().into_owned();
            let Ok(m) = fs::metadata(&sp) else { continue };

            if is_movie_lib && m.is_file() {
                let sl = sname.to_lowercase();
                if is_video_ext(ext_of_lower(&sl)) {
                    let mt = m.modified().ok().and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map(|d| d.as_secs_f64()).unwrap_or(0.0);
                    let ct = m.created().ok().and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map(|d| d.as_secs_f64()).unwrap_or_else(|| m.ctime() as f64);
                    let ts = mt.max(ct);
                    if (now_ts - ts) <= window_sec {
                        out.push(RecentMediaFile {
                            ts,
                            is_movie: true,
                            is_manga: false,
                            show_path: sp_str.clone(),
                            show_name: stem_of(&sname).to_string(),
                            file_path: sp_str,
                            file_name: sname,
                        });
                    }
                }
                continue;
            }
            if !m.is_dir() {
                continue;
            }
            let Ok(sub_rd) = fs::read_dir(&sp) else { continue };
            for sub_e in sub_rd.flatten() {
                let fnm = sub_e.file_name().to_string_lossy().into_owned();
                if fnm.starts_with('.') {
                    continue;
                }
                let fp = sub_e.path();
                let Ok(sm) = fs::metadata(&fp) else { continue };
                if !sm.is_file() {
                    continue;
                }
                let fl = fnm.to_lowercase();
                let ext = ext_of_lower(&fl);
                let ok_ext = if is_manga_lib { is_manga_ext(ext) } else { is_video_ext(ext) };
                if !ok_ext {
                    continue;
                }
                let mt = sm.modified().ok().and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map(|d| d.as_secs_f64()).unwrap_or(0.0);
                let ct = sm.created().ok().and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map(|d| d.as_secs_f64()).unwrap_or_else(|| sm.ctime() as f64);
                let ts = mt.max(ct);
                if (now_ts - ts) <= window_sec {
                    out.push(RecentMediaFile {
                        ts,
                        is_movie: is_movie_lib,
                        is_manga: is_manga_lib,
                        show_path: sp_str.clone(),
                        show_name: sname.clone(),
                        file_path: fp.to_string_lossy().into_owned(),
                        file_name: fnm,
                    });
                }
            }
        }
    }
    out
}
