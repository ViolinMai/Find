#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
EXT_SUFFIX="$(python3 -c "import sysconfig; print(sysconfig.get_config_var('EXT_SUFFIX'))")"

echo "[build] Building Rust workspace (release)..."
cargo build --release --workspace --manifest-path "$SCRIPT_DIR/Cargo.toml"

LIB_SRC="$SCRIPT_DIR/target/release/libfind_core.so"
LIB_DST="$REPO_ROOT/core/find_core${EXT_SUFFIX}"
cp -f "$LIB_SRC" "$LIB_DST"
echo "[build] Installed $LIB_DST ($(du -h "$LIB_DST" | cut -f1))"

DAEMON_SRC="$SCRIPT_DIR/target/release/find-media-daemon"
DAEMON_DST="$REPO_ROOT/core/find-media-daemon"
cp -f "$DAEMON_SRC" "$DAEMON_DST"
chmod 755 "$DAEMON_DST"
echo "[build] Installed $DAEMON_DST ($(du -h "$DAEMON_DST" | cut -f1))"
