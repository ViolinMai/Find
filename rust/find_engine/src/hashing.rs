use std::fs::File;
use std::io::{self, Read};
use std::path::Path;

use md5::Md5;
use sha2::{Digest, Sha256};

const BUF_SIZE: usize = 1024 * 1024;

pub fn hash_file_md5_sha256(path: &Path) -> io::Result<(String, String)> {
    let mut f = File::open(path)?;
    let mut md5 = Md5::new();
    let mut sha = Sha256::new();
    let mut buf = vec![0u8; BUF_SIZE];
    loop {
        let n = f.read(&mut buf)?;
        if n == 0 {
            break;
        }
        let slice = &buf[..n];
        md5.update(slice);
        sha.update(slice);
    }
    Ok((hex::encode(md5.finalize()), hex::encode(sha.finalize())))
}

pub fn md5_hex(data: &[u8]) -> String {
    let mut hasher = Md5::new();
    hasher.update(data);
    hex::encode(hasher.finalize())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_md5_hex() {
        assert_eq!(md5_hex(b"hello"), "5d41402abc4b2a76b9719d911017c592");
    }

    #[test]
    fn test_hash_file_md5_sha256() {
        let p = std::env::temp_dir().join(format!("find_hash_test_{}.bin", std::process::id()));
        std::fs::write(&p, b"find-rust-test-data").unwrap();
        let (m, s) = hash_file_md5_sha256(&p).unwrap();
        let _ = std::fs::remove_file(&p);
        assert_eq!(m.len(), 32);
        assert_eq!(s.len(), 64);
        assert_eq!(m, md5_hex(b"find-rust-test-data"));
    }
}
