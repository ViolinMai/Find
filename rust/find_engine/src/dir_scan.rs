use std::collections::{HashMap, HashSet};
use std::fs;
use std::os::unix::fs::MetadataExt;
use std::path::{Path, PathBuf};
use std::sync::OnceLock;
use std::time::{SystemTime, UNIX_EPOCH};

use chrono::{DateTime, Local};
use regex::Regex;
use rustc_hash::FxHashSet;

use crate::format_size;
use crate::hashing::md5_hex;
use crate::natural_sort_cmp;

pub const IMAGE_EXTS: &[&str] = &[".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".ico"];
pub const VIDEO_EXTS: &[&str] = &[".mp4", ".mkv", ".webm", ".avi", ".mov", ".flv", ".m4v"];
pub const MANGA_EXTS: &[&str] = &[".cbz", ".pdf"];
pub const SUBTITLE_EXTS: &[&str] = &[".srt", ".ass", ".ssa", ".sub", ".vtt", ".idx", ".sup", ".smi"];

pub fn is_image_ext(ext: &str) -> bool {
    IMAGE_EXTS.contains(&ext)
}
pub fn is_video_ext(ext: &str) -> bool {
    VIDEO_EXTS.contains(&ext)
}
pub fn is_manga_ext(ext: &str) -> bool {
    MANGA_EXTS.contains(&ext)
}
pub fn is_subtitle_ext(ext: &str) -> bool {
    SUBTITLE_EXTS.contains(&ext)
}

pub fn curated_ext_icon(ext: &str) -> Option<(&'static str, &'static str)> {
    let pair = match ext {
        ".py" => ("python.svg", "Python Script"),
        ".pyc" => ("python-misc.svg", "Python Bytecode"),
        ".pyd" => ("python-misc.svg", "Python Extension"),
        ".ipynb" => ("jupyter.svg", "Jupyter Notebook"),
        ".rs" => ("rust.svg", "Rust Source"),
        ".c" => ("c.svg", "C Source"),
        ".h" => ("h.svg", "C Header"),
        ".cpp" | ".cc" | ".cxx" => ("cpp.svg", "C++ Source"),
        ".hpp" | ".hxx" => ("hpp.svg", "C++ Header"),
        ".cs" => ("csharp.svg", "C# Source"),
        ".go" => ("go.svg", "Go Source"),
        ".mod" => ("go-mod.svg", "Go Module"),
        ".java" => ("java.svg", "Java Source"),
        ".class" => ("javaclass.svg", "Java Class"),
        ".jar" => ("jar.svg", "Java Archive"),
        ".kt" => ("kotlin.svg", "Kotlin Source"),
        ".kts" => ("kotlin.svg", "Kotlin Script"),
        ".js" => ("javascript.svg", "JavaScript"),
        ".mjs" => ("javascript.svg", "JS Module"),
        ".cjs" => ("javascript.svg", "CommonJS"),
        ".jsx" => ("react.svg", "React JSX"),
        ".ts" => ("typescript.svg", "TypeScript"),
        ".tsx" => ("react_ts.svg", "React TSX"),
        ".d.ts" => ("typescript-def.svg", "TypeScript Definitions"),
        ".vue" => ("vue.svg", "Vue Component"),
        ".svelte" => ("svelte.svg", "Svelte Component"),
        ".astro" => ("astro.svg", "Astro Component"),
        ".html" | ".htm" => ("html.svg", "HTML Document"),
        ".css" => ("css.svg", "CSS Stylesheet"),
        ".scss" | ".sass" => ("sass.svg", "Sass Stylesheet"),
        ".less" => ("less.svg", "Less Stylesheet"),
        ".json" => ("json.svg", "JSON Document"),
        ".jsonc" => ("json.svg", "JSON with Comments"),
        ".toml" => ("toml.svg", "TOML Config"),
        ".yaml" | ".yml" => ("yaml.svg", "YAML Config"),
        ".xml" => ("xml.svg", "XML Document"),
        ".xaml" => ("xaml.svg", "XAML Document"),
        ".svg" => ("svg.svg", "SVG Vector Image"),
        ".md" => ("markdown.svg", "Markdown Document"),
        ".mdx" => ("mdx.svg", "MDX Document"),
        ".txt" => ("document.svg", "Text Document"),
        ".log" => ("log.svg", "Log File"),
        ".pdf" => ("pdf.svg", "PDF Document"),
        ".epub" => ("epub.svg", "EPUB Book"),
        ".doc" | ".docx" => ("word.svg", "Word Document"),
        ".ppt" | ".pptx" => ("powerpoint.svg", "PowerPoint Presentation"),
        ".xls" => ("table.svg", "Spreadsheet"),
        ".xlsx" => ("table.svg", "Excel Spreadsheet"),
        ".csv" => ("table.svg", "CSV Spreadsheet"),
        ".tsv" => ("table.svg", "TSV Spreadsheet"),
        ".sql" => ("database.svg", "SQL Database Script"),
        ".db" | ".sqlite" | ".sqlite3" => ("database.svg", "SQLite Database"),
        ".sh" => ("console.svg", "Shell Script"),
        ".bash" => ("console.svg", "Bash Script"),
        ".zsh" => ("console.svg", "Zsh Script"),
        ".fish" => ("console.svg", "Fish Script"),
        ".ps1" => ("powershell.svg", "PowerShell Script"),
        ".bat" => ("console.svg", "Batch Script"),
        ".cmd" => ("command.svg", "Command Script"),
        ".lua" => ("lua.svg", "Lua Script"),
        ".luau" => ("luau.svg", "Luau Script"),
        ".php" => ("php.svg", "PHP Script"),
        ".rb" => ("ruby.svg", "Ruby Script"),
        ".pl" => ("perl.svg", "Perl Script"),
        ".swift" => ("swift.svg", "Swift Source"),
        ".dart" => ("dart.svg", "Dart Source"),
        ".zig" => ("zig.svg", "Zig Source"),
        ".nim" => ("nim.svg", "Nim Source"),
        ".ex" => ("elixir.svg", "Elixir Source"),
        ".exs" => ("elixir.svg", "Elixir Script"),
        ".erl" => ("erlang.svg", "Erlang Source"),
        ".hs" => ("haskell.svg", "Haskell Source"),
        ".ml" => ("ocaml.svg", "OCaml Source"),
        ".r" => ("r.svg", "R Script"),
        ".jl" => ("julia.svg", "Julia Source"),
        ".scala" => ("scala.svg", "Scala Source"),
        ".groovy" => ("groovy.svg", "Groovy Source"),
        ".gradle" => ("gradle.svg", "Gradle Config"),
        ".cmake" => ("cmake.svg", "CMake Script"),
        ".makefile" | ".mk" => ("makefile.svg", "Makefile"),
        ".dockerfile" => ("docker.svg", "Dockerfile"),
        ".nix" => ("nix.svg", "Nix Expression"),
        ".qml" => ("slint.svg", "QML UI File"),
        ".slint" => ("slint.svg", "Slint UI File"),
        ".graphql" | ".gql" => ("graphql.svg", "GraphQL Query"),
        ".proto" => ("proto.svg", "Protocol Buffers"),
        ".wasm" => ("webassembly.svg", "WebAssembly Binary"),
        ".asm" | ".s" => ("assembly.svg", "Assembly Source"),
        ".vim" => ("vim.svg", "Vim Script"),
        ".ini" => ("settings.svg", "INI Config"),
        ".conf" | ".cfg" => ("settings.svg", "Configuration File"),
        ".env" => ("tune.svg", "Environment File"),
        ".service" => ("systemd.svg", "systemd Service"),
        ".lock" => ("lock.svg", "Lockfile"),
        ".key" | ".pub" => ("key.svg", "Security Key"),
        ".pem" => ("certificate.svg", "SSL Certificate"),
        ".crt" | ".cer" => ("certificate.svg", "Certificate"),
        ".zip" => ("zip.svg", "ZIP Archive"),
        ".tar" => ("zip.svg", "TAR Archive"),
        ".gz" => ("zip.svg", "GZip Archive"),
        ".tgz" => ("zip.svg", "TAR.GZ Archive"),
        ".bz2" => ("zip.svg", "BZip2 Archive"),
        ".xz" => ("zip.svg", "XZ Archive"),
        ".txz" => ("zip.svg", "TAR.XZ Archive"),
        ".7z" => ("zip.svg", "7-Zip Archive"),
        ".rar" => ("zip.svg", "RAR Archive"),
        ".zst" => ("zip.svg", "Zstandard Archive"),
        ".mp3" => ("audio.svg", "MP3 Audio"),
        ".flac" => ("audio.svg", "FLAC Audio"),
        ".wav" => ("audio.svg", "WAV Audio"),
        ".ogg" => ("audio.svg", "OGG Audio"),
        ".m4a" => ("audio.svg", "M4A Audio"),
        ".aac" => ("audio.svg", "AAC Audio"),
        ".opus" => ("audio.svg", "Opus Audio"),
        ".srt" => ("srt.png", "SubRip Subtitles"),
        ".ass" => ("ass.png", "ASS Subtitles"),
        ".ssa" => ("ass.png", "SSA Subtitles"),
        ".vtt" => ("subtitles.svg", "WebVTT Subtitles"),
        ".sub" => ("subtitles.svg", "Subtitle File"),
        ".ttf" => ("font.svg", "TrueType Font"),
        ".otf" => ("font.svg", "OpenType Font"),
        ".woff" => ("font.svg", "WOFF Font"),
        ".woff2" => ("font.svg", "WOFF2 Font"),
        ".ttc" => ("font.svg", "TrueType Collection Font"),
        ".exe" => ("exe.svg", "Executable Binary"),
        ".msi" => ("installation.svg", "Windows Installer"),
        ".dll" => ("dll.svg", "Dynamic Library"),
        ".so" => ("lib.svg", "Shared Object Library"),
        ".a" => ("lib.svg", "Static Library"),
        ".apk" => ("android.svg", "Android Package"),
        ".iso" => ("disc.svg", "Disc Image"),
        ".img" => ("disc.svg", "Disk Image"),
        ".blend" => ("blender.svg", "Blender 3D Project"),
        ".fbx" => ("3d.svg", "FBX 3D Model"),
        ".obj" => ("3d.svg", "OBJ 3D Model"),
        ".stl" => ("3d.svg", "STL 3D Model"),
        ".gltf" => ("3d.svg", "glTF 3D Model"),
        ".glb" => ("3d.svg", "GLB 3D Model"),
        ".psd" => ("adobe-photoshop.svg", "Photoshop Document"),
        ".ai" => ("adobe-illustrator.svg", "Illustrator Document"),
        ".fig" => ("figma.svg", "Figma Design"),
        ".drawio" => ("drawio.svg", "Draw.io Diagram"),
        ".excalidraw" => ("excalidraw.svg", "Excalidraw Board"),
        ".diff" => ("diff.svg", "Diff Patch"),
        ".patch" => ("diff.svg", "Patch File"),
        ".torrent" => ("url.svg", "BitTorrent File"),
        _ => return None,
    };
    Some(pair)
}

pub fn special_filename_icon(name_low: &str) -> Option<(&'static str, &'static str)> {
    let pair = match name_low {
        "cmakelists.txt" => ("cmake.svg", "CMakeLists"),
        "makefile" => ("makefile.svg", "Makefile"),
        "dockerfile" => ("docker.svg", "Dockerfile"),
        "docker-compose.yml" | "docker-compose.yaml" => ("docker.svg", "Docker Compose"),
        "cargo.toml" => ("rust.svg", "Cargo Manifest"),
        "cargo.lock" => ("lock.svg", "Cargo Lockfile"),
        "package.json" => ("nodejs.svg", "Node Package"),
        "package-lock.json" => ("npm.svg", "NPM Lockfile"),
        "tsconfig.json" => ("tsconfig.svg", "TypeScript Config"),
        "jsconfig.json" => ("jsconfig.svg", "JavaScript Config"),
        "pyproject.toml" => ("python.svg", "Python Project"),
        "requirements.txt" => ("python-misc.svg", "Python Requirements"),
        "readme.md" | "readme" => ("readme.svg", "README Document"),
        "license" | "license.md" | "license.txt" => ("license.svg", "License"),
        "changelog.md" => ("changelog.svg", "Changelog"),
        ".gitignore" => ("git.svg", "Git Ignore"),
        ".gitattributes" => ("git.svg", "Git Attributes"),
        ".gitmodules" => ("git.svg", "Git Submodules"),
        ".gitconfig" => ("git.svg", "Git Config"),
        ".viminfo" => ("vim.svg", "Vim Info"),
        ".vimrc" => ("vim.svg", "Vim Config"),
        ".bashrc" => ("console.svg", "Bash Config"),
        ".bash_profile" => ("console.svg", "Bash Profile"),
        ".bash_history" => ("console.svg", "Bash History"),
        ".zshrc" => ("console.svg", "Zsh Config"),
        ".zsh_history" => ("console.svg", "Zsh History"),
        ".profile" => ("console.svg", "Shell Profile"),
        ".gtkrc-2.0" => ("settings.svg", "GTK2 Config"),
        ".xinitrc" => ("settings.svg", "X11 Init Config"),
        ".xresources" => ("settings.svg", "X11 Resources"),
        ".steampid" => ("controller.svg", "Steam PID"),
        ".editorconfig" => ("editorconfig.svg", "EditorConfig"),
        ".env" => ("tune.svg", "Environment Config"),
        _ => return None,
    };
    Some(pair)
}

pub struct IconResolver {
    icons_dir: PathBuf,
    bundled: FxHashSet<String>,
}

impl IconResolver {
    pub fn new(icons_dir: PathBuf) -> Self {
        let mut bundled = FxHashSet::default();
        if let Ok(rd) = fs::read_dir(&icons_dir) {
            for ent in rd.flatten() {
                if ent.file_type().map(|t| t.is_file()).unwrap_or(false) {
                    bundled.insert(ent.file_name().to_string_lossy().into_owned());
                }
            }
        }
        Self { icons_dir, bundled }
    }

    pub fn resolve(
        &self,
        name: &str,
        is_dir: bool,
        is_symlink: bool,
        default_folder: &str,
        default_file: &str,
        default_image: &str,
        default_video: &str,
        custom_ext_icons: &HashMap<String, String>,
    ) -> (String, String, bool) {
        if is_symlink {
            return ("🔗".to_string(), "Symbolic Link".to_string(), false);
        }
        if is_dir {
            return (default_folder.to_string(), "Folder".to_string(), false);
        }
        let name_low = name.to_lowercase();
        let suffix = ext_of_lower(&name_low);

        if is_image_ext(suffix) {
            return (default_image.to_string(), "Image".to_string(), false);
        }
        if is_video_ext(suffix) {
            return (default_video.to_string(), "Video".to_string(), false);
        }

        if !suffix.is_empty() {
            if let Some(c_ic) = custom_ext_icons.get(suffix) {
                if !c_ic.is_empty() && (!c_ic.starts_with('/') || Path::new(c_ic).exists()) {
                    let desc = curated_ext_icon(suffix)
                        .map(|(_, d)| d.to_string())
                        .unwrap_or_else(|| format!("{} File", suffix[1..].to_uppercase()));
                    return (c_ic.clone(), desc, false);
                }
            }
        }

        if let Some((svg, desc)) = special_filename_icon(&name_low) {
            if self.bundled.contains(svg) {
                return (
                    self.icons_dir.join(svg).to_string_lossy().into_owned(),
                    desc.to_string(),
                    false,
                );
            }
        }

        if name_low.ends_with(".d.ts") && self.bundled.contains("typescript-def.svg") {
            return (
                self.icons_dir
                    .join("typescript-def.svg")
                    .to_string_lossy()
                    .into_owned(),
                "TypeScript Definitions".to_string(),
                false,
            );
        }
        if (name_low.ends_with(".tar.gz")
            || name_low.ends_with(".tar.xz")
            || name_low.ends_with(".tar.bz2")
            || name_low.ends_with(".tar.zst"))
            && self.bundled.contains("zip.svg")
        {
            return (
                self.icons_dir.join("zip.svg").to_string_lossy().into_owned(),
                "Compressed Tar Archive".to_string(),
                false,
            );
        }

        if let Some((svg, desc)) = curated_ext_icon(suffix) {
            if self.bundled.contains(svg) {
                return (
                    self.icons_dir.join(svg).to_string_lossy().into_owned(),
                    desc.to_string(),
                    false,
                );
            }
            if svg == "ass.png" && self.bundled.contains("subtitles.svg") {
                return (
                    self.icons_dir
                        .join("subtitles.svg")
                        .to_string_lossy()
                        .into_owned(),
                    desc.to_string(),
                    false,
                );
            }
        }

        if name_low.starts_with('.') && self.bundled.contains("settings.svg") {
            return (
                self.icons_dir
                    .join("settings.svg")
                    .to_string_lossy()
                    .into_owned(),
                "Hidden Config File".to_string(),
                false,
            );
        }

        // Needs fallback to app icon lookup in Python (when use_app_icon_fallback is True)
        if !suffix.is_empty() && !name_low.starts_with('.') {
            let doc = if self.bundled.contains("document.svg") && default_file == "📄" {
                self.icons_dir
                    .join("document.svg")
                    .to_string_lossy()
                    .into_owned()
            } else {
                default_file.to_string()
            };
            return (doc, "File".to_string(), true);
        }

        if self.bundled.contains("document.svg") && default_file == "📄" {
            return (
                self.icons_dir
                    .join("document.svg")
                    .to_string_lossy()
                    .into_owned(),
                "File".to_string(),
                false,
            );
        }
        (default_file.to_string(), "File".to_string(), false)
    }
}

#[inline]
pub fn ext_of_lower(name_low: &str) -> &str {
    match name_low.rfind('.') {
        Some(idx) if idx > 0 => &name_low[idx..],
        _ => "",
    }
}

#[inline]
pub fn stem_of(name: &str) -> &str {
    match name.rfind('.') {
        Some(idx) if idx > 0 => &name[..idx],
        _ => name,
    }
}

pub fn format_local_dt(ts: f64) -> String {
    if ts <= 0.0 {
        return "-".to_string();
    }
    let secs = ts as i64;
    let nanos = ((ts - secs as f64).max(0.0) * 1_000_000_000.0) as u32;
    let Some(utc) = DateTime::from_timestamp(secs, nanos.min(999_999_999)) else {
        return "-".to_string();
    };
    utc.with_timezone(&Local).format("%Y-%m-%d %H:%M").to_string()
}

pub fn compute_thumb_hash(file_path: &str, name: &str, ext_low: &str, size: u64, mtime: f64) -> String {
    let key = if is_video_ext(ext_low) {
        format!("{}_{}_v5_vid", name, size)
    } else if is_manga_ext(ext_low) {
        format!("{}_{}_{}_v5_manga", name, size, mtime as i64)
    } else {
        let abs = fs::canonicalize(file_path)
            .map(|p| p.to_string_lossy().into_owned())
            .unwrap_or_else(|_| file_path.to_string());
        // Preserve symlink path behavior like os.path.abspath (not realpath)
        let _ = abs;
        format!("{}_{}_{}_v5_img", file_path, size, mtime as i64)
    };
    md5_hex(key.as_bytes())
}

pub fn get_existing_thumbnail_path(
    file_path: &str,
    name: &str,
    ext_low: &str,
    size: u64,
    mtime: f64,
    thumbs_dir: &Path,
) -> String {
    if ext_low == ".svg" {
        return file_path.to_string();
    }
    if !is_image_ext(ext_low) && !is_video_ext(ext_low) && !is_manga_ext(ext_low) {
        return String::new();
    }
    let hash_base = compute_thumb_hash(file_path, name, ext_low, size, mtime);
    for cand_ext in [".png", ".jpg"] {
        let cand = thumbs_dir.join(format!("{}{}", hash_base, cand_ext));
        if let Ok(m) = fs::metadata(&cand) {
            if m.is_file() && m.len() > 0 {
                return cand.to_string_lossy().into_owned();
            }
        }
    }
    String::new()
}

// =========================================================================
// Episode & Manga Chapter Parsers (exact parity with backend.py)
// =========================================================================

fn fmt_ep(raw_num_str: &str) -> (String, f64) {
    let val = raw_num_str.parse::<f64>().unwrap_or(0.0);
    if let Some((a, b)) = raw_num_str.split_once('.') {
        let ai = a.parse::<i64>().unwrap_or(0);
        (format!("{:02}.{}", ai, b), val)
    } else {
        (format!("{:02}", val as i64), val)
    }
}

pub fn parse_episode_info(filename: &str) -> (Option<String>, Option<f64>) {
    static RE_SE: OnceLock<Regex> = OnceLock::new();
    static RE_X: OnceLock<Regex> = OnceLock::new();
    static RE_CRC: OnceLock<Regex> = OnceLock::new();
    static RE_BRACKET_NUM: OnceLock<Regex> = OnceLock::new();
    static RE_BRACKETS: OnceLock<Regex> = OnceLock::new();
    static RE_HALF: OnceLock<Regex> = OnceLock::new();
    static RE_DOTS: OnceLock<Regex> = OnceLock::new();
    static RE_TECH: OnceLock<Regex> = OnceLock::new();
    static RE_SEASON: OnceLock<Regex> = OnceLock::new();
    static RE_EP_KW: OnceLock<Regex> = OnceLock::new();
    static RE_CJK: OnceLock<Regex> = OnceLock::new();
    static RE_DASH: OnceLock<Regex> = OnceLock::new();
    static RE_SPACES: OnceLock<Regex> = OnceLock::new();
    static RE_NUM: OnceLock<Regex> = OnceLock::new();

    let stem = stem_of(filename);

    let re_se = RE_SE.get_or_init(|| {
        Regex::new(r"(?:^|[\s\._\-\[\(])[Ss](\d{1,2})[\s\._\-]*[Ee](\d{1,4}(?:\.\d)?)(?:[vV]\d+)?(?:$|[\s\._\-\]\)]|\b)").unwrap()
    });
    if let Some(c) = re_se.captures(stem) {
        let (b, v) = fmt_ep(c.get(2).unwrap().as_str());
        return (Some(b), Some(v));
    }

    let re_x = RE_X.get_or_init(|| {
        Regex::new(r"(?:^|[\s\._\-\[\(])(\d{1,2})[xX](\d{1,3}(?:\.\d)?)(?:[vV]\d+)?(?:$|[\s\._\-\]\)]|\b)").unwrap()
    });
    if let Some(c) = re_x.captures(stem) {
        if c.get(1).unwrap().as_str().parse::<i32>().unwrap_or(99) < 50 {
            let (b, v) = fmt_ep(c.get(2).unwrap().as_str());
            return (Some(b), Some(v));
        }
    }

    let re_crc = RE_CRC.get_or_init(|| Regex::new(r"[\[\(][0-9A-Fa-f]{8}[\]\)]").unwrap());
    let s1 = re_crc.replace_all(stem, " ");

    let re_bnum = RE_BRACKET_NUM.get_or_init(|| Regex::new(r"(?i)\[(\d{1,3}(?:\.\d)?)(?:v\d+)?\]").unwrap());
    let mut bracket_ep: Option<String> = None;
    for c in re_bnum.captures_iter(&s1) {
        let raw = c.get(1).unwrap().as_str();
        let val = raw.parse::<f64>().unwrap_or(-1.0);
        let iv = val as i64;
        if val >= 0.0 && val < 1900.0 && !matches!(iv, 480 | 576 | 720 | 1080 | 264 | 265) {
            bracket_ep = Some(raw.to_string());
        }
    }

    let re_brackets = RE_BRACKETS.get_or_init(|| Regex::new(r"\[[^\]]*\]|\([^\)]*\)").unwrap());
    let s2 = re_brackets.replace_all(&s1, " ");
    let re_half = RE_HALF.get_or_init(|| Regex::new(r"(\d)\.5\b").unwrap());
    let s3 = re_half.replace_all(&s2, "${1}\x01HALFEP\x01");
    let re_dots = RE_DOTS.get_or_init(|| Regex::new(r"[\._]+").unwrap());
    let s4 = re_dots.replace_all(&s3, " ").replace("\x01HALFEP\x01", ".5");

    let re_tech = RE_TECH.get_or_init(|| {
        Regex::new(concat!(
            r"(?i)\b(?:",
            r"\d{3,4}p|\d{3,4}x\d{3,4}|4K|8K|UHD|FHD|HD|SD|",
            r"[xh]\s*26[45]|HEVC|AVC|AV1|VP9|XviD|DivX|10\s*bit|8\s*bit|12\s*bit|Hi10P|Hi10|",
            r"HDR10\+?|HDR|DV|DoVi|Dolby\s*Vision|HLG|SDR|",
            r"WEB\s*DL|WEBRip|WEB|Blu\s*Ray|BDRip|BD|BRRip|DVDRip|HDTV|REMUX|",
            r"AAC\d*|FLAC|EAC3|AC3|DDP\d*|DD\d*|Opus|MP3|TrueHD|Atmos|DTS(?:\s*HD)?(?:\s*MA)?|",
            r"Dual\s*Audio|Multi\s*Subs?|Multiple\s*Subtitles?|Subbed|Dubbed|Uncensored|PROPER|REPACK|RERIP|",
            r"CH\d+|2CH|6CH|8CH|5\s*1|7\s*1|2\s*0|",
            r"(?:19|20)\d{2}",
            r")\b"
        ))
        .unwrap()
    });
    let s5 = re_tech.replace_all(&s4, " ");

    let re_season = RE_SEASON.get_or_init(|| {
        Regex::new(r"(?i)\b(?:Season\s*\d{1,2}|S\d{1,2}|\d{1,2}(?:st|nd|rd|th)\s+Season|Part\s*\d{1,2}|Cour\s*\d{1,2})\b").unwrap()
    });
    let s_no_season = re_season.replace_all(&s5, " ");

    let re_ep_kw = RE_EP_KW.get_or_init(|| {
        Regex::new(r"(?i)(?:\b(?:Ep?(?:isode)?|Cap(?:itulo)?)|\#)\s*(\d{1,4}(?:\.\d)?)(?:v\d+)?\b").unwrap()
    });
    if let Some(c) = re_ep_kw.captures(&s_no_season) {
        let (b, v) = fmt_ep(c.get(1).unwrap().as_str());
        return (Some(b), Some(v));
    }

    let re_cjk = RE_CJK.get_or_init(|| Regex::new(r"第\s*(\d{1,4}(?:\.\d)?)\s*[話话集]").unwrap());
    if let Some(c) = re_cjk.captures(&s_no_season) {
        let (b, v) = fmt_ep(c.get(1).unwrap().as_str());
        return (Some(b), Some(v));
    }

    let re_dash = RE_DASH.get_or_init(|| {
        Regex::new(r"(?i)-\s*(\d{1,4}(?:\.\d)?)(?:v\d+)?(?:\b|\s|-|$)").unwrap()
    });
    if let Some(c) = re_dash.captures(&s_no_season) {
        let (b, v) = fmt_ep(c.get(1).unwrap().as_str());
        return (Some(b), Some(v));
    }

    if let Some(raw) = bracket_ep {
        let (b, v) = fmt_ep(&raw);
        return (Some(b), Some(v));
    }

    let re_spaces = RE_SPACES.get_or_init(|| Regex::new(r"\s+").unwrap());
    let s_clean = re_spaces.replace_all(&s_no_season, " ").trim().to_string();
    let re_num = RE_NUM.get_or_init(|| Regex::new(r"(?i)\b(\d{1,4}(?:\.\d)?)(?:v\d+)?\b").unwrap());
    let matches: Vec<_> = re_num.captures_iter(&s_clean).collect();
    if let Some(chosen) = matches.last() {
        let m0 = chosen.get(0).unwrap();
        if m0.start() == 0 && matches.len() == 1 && s_clean.len() > m0.as_str().len() + 2 {
            return (None, None);
        }
        let raw = chosen.get(1).unwrap().as_str();
        if let Ok(val) = raw.parse::<f64>() {
            if (0.0..=1999.0).contains(&val) {
                let (b, v) = fmt_ep(raw);
                return (Some(b), Some(v));
            }
        }
    }

    (None, None)
}

fn normalize_arabic_digits(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    for ch in s.chars() {
        let mapped = match ch {
            '٠' | '۰' => '0',
            '١' | '۱' => '1',
            '٢' | '۲' => '2',
            '٣' | '۳' => '3',
            '٤' | '۴' => '4',
            '٥' | '۵' => '5',
            '٦' | '۶' => '6',
            '٧' | '۷' => '7',
            '٨' | '۸' => '8',
            '٩' | '۹' => '9',
            other => other,
        };
        out.push(mapped);
    }
    out
}

pub fn parse_chapter_info(filename: &str) -> (String, (f64, f64)) {
    static RE_VOL: OnceLock<Regex> = OnceLock::new();
    static RE_CH: OnceLock<Regex> = OnceLock::new();
    static RE_BR: OnceLock<Regex> = OnceLock::new();
    static RE_NUMS: OnceLock<Regex> = OnceLock::new();

    let norm = normalize_arabic_digits(stem_of(filename));
    let mut vol_val = 0.0f64;
    let mut ch_val: Option<f64> = None;
    let mut ch_str = String::new();

    // Note: Rust regex doesn't support lookbehind; emulate `(?<![A-Za-z])` with capture group.
    let re_vol = RE_VOL.get_or_init(|| {
        Regex::new(r"(?i)(?:^|[^A-Za-z])((?:vol(?:ume)?|tome|book|v|المجلد|مجلد)[\s\._\-\#:]*(\d+(?:\.\d+)?))").unwrap()
    });
    let norm_for_ch = if let Some(c) = re_vol.captures(&norm) {
        let full = c.get(1).unwrap();
        if let Ok(v) = c.get(2).unwrap().as_str().parse::<f64>() {
            vol_val = v;
        }
        format!("{} {}", &norm[..full.start()], &norm[full.end()..])
    } else {
        norm.clone()
    };

    let re_ch = RE_CH.get_or_init(|| {
        Regex::new(r"(?i)(?:^|[^A-Za-z])(?:ch(?:ap(?:ter)?)?|ep(?:isode)?|part|pt|c|الفصل|فصل|شابتر|\#)[\s\._\-]*(\d+(?:\.\d+)?)").unwrap()
    });
    if let Some(c) = re_ch.captures(&norm_for_ch) {
        let raw = c.get(1).unwrap().as_str();
        ch_str = raw.to_string();
        ch_val = raw.parse::<f64>().ok();
    } else {
        let re_br = RE_BR.get_or_init(|| Regex::new(r"\([^\)]*\)|\[[^\]]*\]").unwrap());
        let cleaned = re_br.replace_all(&norm_for_ch, " ");
        let re_nums = RE_NUMS.get_or_init(|| Regex::new(r"(\d+(?:\.\d+)?)").unwrap());
        if let Some(last) = re_nums.captures_iter(&cleaned).last() {
            let raw = last.get(1).unwrap().as_str();
            ch_str = raw.to_string();
            ch_val = raw.parse::<f64>().ok();
        }
    }

    if let Some(cv) = ch_val {
        let fmt_ch = if cv.fract() == 0.0 {
            format!("{}", cv as i64)
        } else {
            let t = ch_str.trim_start_matches('0');
            if t.is_empty() { ch_str } else { t.to_string() }
        };
        if vol_val > 0.0 {
            let fmt_v = if vol_val.fract() == 0.0 {
                format!("{}", vol_val as i64)
            } else {
                format!("{}", vol_val)
            };
            return (format!("V{} · {}", fmt_v, fmt_ch), (vol_val, cv));
        }
        return (format!("#{}", fmt_ch), (0.0, cv));
    }
    if vol_val > 0.0 {
        let fmt_v = if vol_val.fract() == 0.0 {
            format!("{}", vol_val as i64)
        } else {
            format!("{}", vol_val)
        };
        return (format!("Vol {}", fmt_v), (vol_val, 0.0));
    }
    ("CH".to_string(), (999999.0, 999999.0))
}

pub fn format_manga_display_title(filename: &str, fallback_idx: usize) -> String {
    let (_, (vol_val, ch_val)) = parse_chapter_info(filename);
    if ch_val < 999999.0 {
        let fmt_ch = if ch_val.fract() == 0.0 {
            format!("{}", ch_val as i64)
        } else {
            format!("{}", ch_val)
        };
        if vol_val > 0.0 && vol_val < 999999.0 {
            let fmt_v = if vol_val.fract() == 0.0 {
                format!("{}", vol_val as i64)
            } else {
                format!("{}", vol_val)
            };
            if ch_val > 0.0 {
                return format!("Vol {} · Chapter {}", fmt_v, fmt_ch);
            }
            return format!("Volume {}", fmt_v);
        }
        return format!("Chapter {}", fmt_ch);
    }
    if vol_val > 0.0 && vol_val < 999999.0 {
        let fmt_v = if vol_val.fract() == 0.0 {
            format!("{}", vol_val as i64)
        } else {
            format!("{}", vol_val)
        };
        return format!("Volume {}", fmt_v);
    }
    if fallback_idx > 0 {
        return format!("Chapter {}", fallback_idx);
    }
    stem_of(filename).to_string()
}

// =========================================================================
// Single-Pass Directory Scanner
// =========================================================================

pub struct ScanDirOptions {
    pub target_path: String,
    pub show_hidden: bool,
    pub is_media_lib: bool,
    pub is_movie_mode: bool,
    pub show_subtitles: bool,
    pub mediahub_only_videos: bool,
    pub lib_mode: String,
    pub picker_active: bool,
    pub picker_mode: String,
    pub picker_patterns: Vec<String>,
    pub thumbs_dir: PathBuf,
    pub folder_size_cache: HashMap<String, u64>,
    pub custom_ext_icons: HashMap<String, String>,
    pub default_folder_icon: String,
    pub default_file_icon: String,
    pub default_image_icon: String,
    pub default_video_icon: String,
}

#[derive(Clone, Debug)]
pub struct RawDirEntry {
    pub name: String,
    pub path: String,
    pub is_dir: bool,
    pub size: String,
    pub modified: String,
    pub created: String,
    pub icon: String,
    pub file_type: String,
    pub raw_size: u64,
    pub raw_mod: f64,
    pub raw_created: f64,
    pub thumb: String,
    pub needs_app_icon_fallback: bool,
    pub is_movie_item: bool,
    pub is_manga_item: bool,
    pub ext_low: String,
}

fn glob_match_simple(pattern: &str, text: &str) -> bool {
    let p = pattern.as_bytes();
    let t = text.as_bytes();
    let (mut pi, mut ti) = (0usize, 0usize);
    let mut star_pi: Option<usize> = None;
    let mut star_ti = 0usize;
    while ti < t.len() {
        if pi < p.len() && (p[pi] == b'?' || p[pi] == t[ti]) {
            pi += 1;
            ti += 1;
        } else if pi < p.len() && p[pi] == b'*' {
            star_pi = Some(pi);
            pi += 1;
            star_ti = ti;
        } else if let Some(sp) = star_pi {
            pi = sp + 1;
            star_ti += 1;
            ti = star_ti;
        } else {
            return false;
        }
    }
    while pi < p.len() && p[pi] == b'*' {
        pi += 1;
    }
    pi == p.len()
}

pub fn scan_directory(opts: &ScanDirOptions, icon_resolver: &IconResolver) -> Result<Vec<RawDirEntry>, String> {
    let target = Path::new(&opts.target_path);
    let rd = fs::read_dir(target).map_err(|e| match e.kind() {
        std::io::ErrorKind::PermissionDenied => {
            format!("🔒 Permission denied: {} (Use 'Open as Admin')", opts.target_path)
        }
        _ => format!("⚠️ Failed to read folder: {}", e),
    })?;

    let mut out = Vec::with_capacity(64);
    for ent in rd.flatten() {
        let name = ent.file_name().to_string_lossy().into_owned();
        if !opts.show_hidden && name.starts_with('.') {
            continue;
        }
        let path_buf = ent.path();
        let path_str = path_buf.to_string_lossy().into_owned();

        let lmeta = fs::symlink_metadata(&path_buf).ok();
        let is_symlink = lmeta.as_ref().map(|m| m.file_type().is_symlink()).unwrap_or(false);
        let follow_meta = if is_symlink {
            fs::metadata(&path_buf).ok()
        } else {
            lmeta
        };
        let is_dir = follow_meta.as_ref().map(|m| m.is_dir()).unwrap_or(false);

        let name_low = name.to_lowercase();
        let ext_low = if !is_dir {
            ext_of_lower(&name_low).to_string()
        } else {
            String::new()
        };

        if opts.mediahub_only_videos && !is_dir {
            if opts.lib_mode == "manga" {
                if !is_manga_ext(&ext_low) {
                    continue;
                }
            } else if !is_video_ext(&ext_low) {
                continue;
            }
        }

        if opts.is_media_lib && !is_dir && !opts.show_subtitles && is_subtitle_ext(&ext_low) {
            continue;
        }

        if opts.picker_active {
            if opts.picker_mode == "folder" && !is_dir {
                continue;
            }
            if !is_dir && !opts.picker_patterns.is_empty() && !opts.picker_patterns.iter().any(|p| p == "*") {
                if !opts.picker_patterns.iter().any(|p| glob_match_simple(p, &name_low)) {
                    continue;
                }
            }
        }

        let (raw_size, raw_mod, raw_created, size_str, mod_str, created_str) = match &follow_meta {
            Some(m) => {
                let rm = m
                    .modified()
                    .ok()
                    .and_then(|t| t.duration_since(UNIX_EPOCH).ok())
                    .map(|d| d.as_secs_f64())
                    .unwrap_or(0.0);
                let rc = m
                    .created()
                    .ok()
                    .and_then(|t| t.duration_since(UNIX_EPOCH).ok())
                    .map(|d| d.as_secs_f64())
                    .unwrap_or_else(|| m.ctime() as f64);
                let mod_s = format_local_dt(rm);
                let cr_s = format_local_dt(rc);
                if !is_dir {
                    let rs = m.len();
                    (rs, rm, rc, format_size(rs), mod_s, cr_s)
                } else if let Some(&cached_sz) = opts.folder_size_cache.get(&path_str) {
                    (cached_sz, rm, rc, format_size(cached_sz), mod_s, cr_s)
                } else {
                    (0u64, rm, rc, String::new(), mod_s, cr_s)
                }
            }
            None => (0u64, 0.0, 0.0, "-".to_string(), "-".to_string(), "-".to_string()),
        };

        let (icon, file_type, needs_fallback) = icon_resolver.resolve(
            &name,
            is_dir,
            is_symlink,
            &opts.default_folder_icon,
            &opts.default_file_icon,
            &opts.default_image_icon,
            &opts.default_video_icon,
            &opts.custom_ext_icons,
        );

        let thumb = if !is_dir {
            get_existing_thumbnail_path(&path_str, &name, &ext_low, raw_size, raw_mod, &opts.thumbs_dir)
        } else {
            String::new()
        };

        let is_movie_item = opts.is_media_lib && opts.is_movie_mode && !is_dir && is_video_ext(&ext_low);
        let is_manga_item = opts.lib_mode == "manga" && (is_dir || is_manga_ext(&ext_low));

        out.push(RawDirEntry {
            name,
            path: path_str,
            is_dir,
            size: size_str,
            modified: mod_str,
            created: created_str,
            icon,
            file_type,
            raw_size,
            raw_mod,
            raw_created,
            thumb,
            needs_app_icon_fallback: needs_fallback,
            is_movie_item,
            is_manga_item,
            ext_low,
        });
    }

    // Silence unused import warning on SystemTime
    let _ = SystemTime::now();
    let _ = HashSet::<u8>::new();
    Ok(out)
}

pub fn sort_entry_indices(
    names: &[String],
    is_dirs: &[bool],
    raw_sizes: &[u64],
    raw_mods: &[f64],
    raw_createds: &[f64],
    is_pinned: &[bool],
    ep_sorts: &[Option<f64>],
    sort_by: &str,
    sort_ascending: bool,
    is_series_lib: bool,
    has_manual_override: bool,
    ep_rev: bool,
) -> Vec<usize> {
    let n = names.len();
    let mut dirs: Vec<usize> = (0..n).filter(|&i| is_dirs[i]).collect();
    let mut files: Vec<usize> = (0..n).filter(|&i| !is_dirs[i]).collect();

    let cmp_base = |&a: &usize, &b: &usize| -> std::cmp::Ordering {
        let ord = match sort_by {
            "size" => raw_sizes[a].cmp(&raw_sizes[b]),
            "modified" => raw_mods[a]
                .partial_cmp(&raw_mods[b])
                .unwrap_or(std::cmp::Ordering::Equal),
            "created" => raw_createds[a]
                .partial_cmp(&raw_createds[b])
                .unwrap_or(std::cmp::Ordering::Equal),
            _ => natural_sort_cmp(&names[a], &names[b]),
        };
        if sort_ascending {
            ord
        } else {
            ord.reverse()
        }
    };

    dirs.sort_by(cmp_base);

    if is_series_lib && !has_manual_override {
        files.sort_by(|&a, &b| {
            let ea = ep_sorts.get(a).copied().flatten();
            let eb = ep_sorts.get(b).copied().flatten();
            let ka = (if ea.is_some() { 0u8 } else { 1u8 }, ea.unwrap_or(f64::INFINITY));
            let kb = (if eb.is_some() { 0u8 } else { 1u8 }, eb.unwrap_or(f64::INFINITY));
            let ord = ka
                .0
                .cmp(&kb.0)
                .then_with(|| ka.1.partial_cmp(&kb.1).unwrap_or(std::cmp::Ordering::Equal))
                .then_with(|| natural_sort_cmp(&names[a], &names[b]));
            if ep_rev { ord.reverse() } else { ord }
        });
    } else {
        files.sort_by(cmp_base);
    }

    let mut out = Vec::with_capacity(n);
    out.extend(dirs.iter().copied().filter(|&i| is_pinned[i]));
    out.extend(files.iter().copied().filter(|&i| is_pinned[i]));
    out.extend(dirs.iter().copied().filter(|&i| !is_pinned[i]));
    out.extend(files.iter().copied().filter(|&i| !is_pinned[i]));
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_parse_episode_info_variants() {
        assert_eq!(
            parse_episode_info("[SubsPlease] Blue Box - 01 (1080p) [DEADBEEF].mkv"),
            (Some("01".to_string()), Some(1.0))
        );
        assert_eq!(
            parse_episode_info("Show.Name.S02E12v2.1080p.WEB-DL.mkv"),
            (Some("12".to_string()), Some(12.0))
        );
        assert_eq!(
            parse_episode_info("Anime 1x05.mkv"),
            (Some("05".to_string()), Some(5.0))
        );
        assert_eq!(
            parse_episode_info("Title - 12.5 - Recap.mkv"),
            (Some("12.5".to_string()), Some(12.5))
        );
        assert_eq!(
            parse_episode_info("Title [07].mkv"),
            (Some("07".to_string()), Some(7.0))
        );
        assert_eq!(
            parse_episode_info("Some Movie 2026 1080p HDR.mkv"),
            (None, None)
        );
    }

    #[test]
    fn test_parse_chapter_info_arabic_and_english() {
        assert_eq!(parse_chapter_info("Chapter 12.5.cbz"), ("#12.5".to_string(), (0.0, 12.5)));
        assert_eq!(parse_chapter_info("الفصل ١٢.٥.cbz"), ("#12.5".to_string(), (0.0, 12.5)));
        assert_eq!(parse_chapter_info("المجلد 2 الفصل 14.pdf"), ("V2 · 14".to_string(), (2.0, 14.0)));
        assert_eq!(parse_chapter_info("Vol 3 Ch 07.cbz"), ("V3 · 7".to_string(), (3.0, 7.0)));
        assert_eq!(format_manga_display_title("الفصل ١٢.٥.cbz", 0), "Chapter 12.5");
        assert_eq!(format_manga_display_title("Vol 2 Ch 5.cbz", 0), "Vol 2 · Chapter 5");
    }
}
