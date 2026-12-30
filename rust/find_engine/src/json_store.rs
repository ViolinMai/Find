use std::fs::{self, File, OpenOptions};
use std::io::{self, Write};
use std::os::unix::fs::PermissionsExt;
use std::os::unix::io::AsRawFd;
use std::path::{Path, PathBuf};

use serde::de::DeserializeOwned;
use serde::Serialize;

struct FlockGuard {
    _file: File,
}

impl FlockGuard {
    fn lock_exclusive(lock_path: &Path) -> io::Result<Self> {
        if let Some(parent) = lock_path.parent() {
            let _ = fs::create_dir_all(parent);
        }
        let file = OpenOptions::new()
            .create(true)
            .read(true)
            .write(true)
            .truncate(false)
            .open(lock_path)?;
        let rc = unsafe { libc::flock(file.as_raw_fd(), libc::LOCK_EX) };
        if rc != 0 {
            return Err(io::Error::last_os_error());
        }
        Ok(Self { _file: file })
    }
}

impl Drop for FlockGuard {
    fn drop(&mut self) {
        unsafe {
            libc::flock(self._file.as_raw_fd(), libc::LOCK_UN);
        }
    }
}

fn lock_path_for(target: &Path) -> PathBuf {
    let mut s = target.as_os_str().to_os_string();
    s.push(".lock");
    PathBuf::from(s)
}

fn tmp_path_for(target: &Path) -> PathBuf {
    let pid = std::process::id();
    let tid = format!("{:?}", std::thread::current().id())
        .chars()
        .filter(|c| c.is_ascii_alphanumeric())
        .collect::<String>();
    let mut s = target.as_os_str().to_os_string();
    s.push(format!(".tmp.{}.{}", pid, tid));
    PathBuf::from(s)
}

pub fn load_json_or_default<T: DeserializeOwned + Default>(path: &Path) -> T {
    match fs::read(path) {
        Ok(bytes) => serde_json::from_slice(&bytes).unwrap_or_default(),
        Err(_) => T::default(),
    }
}

pub fn load_json_value(path: &Path) -> serde_json::Value {
    match fs::read(path) {
        Ok(bytes) => match serde_json::from_slice::<serde_json::Value>(&bytes) {
            Ok(v) if v.is_object() => v,
            _ => serde_json::json!({}),
        },
        Err(_) => serde_json::json!({}),
    }
}

pub fn atomic_write_bytes(target: &Path, bytes: &[u8], secure_perms: bool) -> io::Result<()> {
    if let Some(parent) = target.parent() {
        fs::create_dir_all(parent)?;
    }
    let lock_p = lock_path_for(target);
    let _guard = FlockGuard::lock_exclusive(&lock_p)?;
    let tmp_p = tmp_path_for(target);

    let write_res = (|| -> io::Result<()> {
        let mut f = File::create(&tmp_p)?;
        f.write_all(bytes)?;
        f.sync_all()?;
        if secure_perms {
            let _ = fs::set_permissions(&tmp_p, fs::Permissions::from_mode(0o600));
        }
        drop(f);
        fs::rename(&tmp_p, target)?;
        Ok(())
    })();

    if write_res.is_err() {
        let _ = fs::remove_file(&tmp_p);
    }
    write_res
}

pub fn atomic_write_json<T: Serialize>(
    target: &Path,
    value: &T,
    pretty: bool,
    secure_perms: bool,
) -> io::Result<()> {
    let bytes = if pretty {
        serde_json::to_vec_pretty(value)
    } else {
        serde_json::to_vec(value)
    }
    .map_err(|e| io::Error::new(io::ErrorKind::InvalidData, e))?;
    atomic_write_bytes(target, &bytes, secure_perms)
}

/// Atomically updates a JSON object file while holding flock(LOCK_EX) across read+modify+write.
pub fn atomic_update_json_object<F>(target: &Path, pretty: bool, secure_perms: bool, mut f: F) -> io::Result<()>
where
    F: FnMut(&mut serde_json::Map<String, serde_json::Value>) -> bool,
{
    if let Some(parent) = target.parent() {
        fs::create_dir_all(parent)?;
    }
    let lock_p = lock_path_for(target);
    let _guard = FlockGuard::lock_exclusive(&lock_p)?;

    let mut map = match fs::read(target) {
        Ok(bytes) => match serde_json::from_slice::<serde_json::Value>(&bytes) {
            Ok(serde_json::Value::Object(m)) => m,
            _ => serde_json::Map::new(),
        },
        Err(_) => serde_json::Map::new(),
    };

    if !f(&mut map) {
        return Ok(());
    }

    let tmp_p = tmp_path_for(target);
    let bytes = if pretty {
        serde_json::to_vec_pretty(&serde_json::Value::Object(map))
    } else {
        serde_json::to_vec(&serde_json::Value::Object(map))
    }
    .map_err(|e| io::Error::new(io::ErrorKind::InvalidData, e))?;

    let write_res = (|| -> io::Result<()> {
        let mut wf = File::create(&tmp_p)?;
        wf.write_all(&bytes)?;
        wf.sync_all()?;
        if secure_perms {
            let _ = fs::set_permissions(&tmp_p, fs::Permissions::from_mode(0o600));
        }
        drop(wf);
        fs::rename(&tmp_p, target)?;
        Ok(())
    })();

    if write_res.is_err() {
        let _ = fs::remove_file(&tmp_p);
    }
    write_res
}
