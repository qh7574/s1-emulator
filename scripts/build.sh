#!/usr/bin/env bash
# Build only in this checkout; downloaded/build files stay under _scratch.
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
SRC="$ROOT/_scratch/qemu-9.2.4"
UP="$ROOT/_deps/s5-qemu"
JOBS=${S1_BUILD_JOBS:-$(nproc)}
export PYTHONDONTWRITEBYTECODE=1
unset S1_MINIMAL_PATCHES S1_SKIP_MARKERS
export TMPDIR="$ROOT/_scratch/tmp"
export XDG_CACHE_HOME="$ROOT/_scratch/cache"
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME"
if [[ ! -f "$SRC/configure" ]]; then
    echo 'Run python3 scripts/fetch-deps.py first.' >&2
    exit 2
fi
# Recheck every locked downloaded file before applying source patches.
python3 - "$ROOT" <<'PY'
import hashlib
import json
from pathlib import Path
import sys
root = Path(sys.argv[1])
lock = json.loads((root / 'deps.lock.json').read_text())
for name, expected in lock['s5']['files'].items():
    path = root / '_deps/s5-qemu' / name
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise SystemExit(f'Missing or changed pinned dependency: {path}')
marker = root / '_scratch/qemu-9.2.4/.s1-archive-sha256'
if not marker.is_file() or marker.read_text().strip() != lock['qemu']['sha256']:
    raise SystemExit('QEMU extraction marker is missing or mismatched')
PY
python3 -B "$UP/apply_qemu_patches.py" "$SRC"
python3 -B "$ROOT/qemu/patch_qemu.py" "$SRC" --upstream "$UP"
cd "$SRC"
if [[ ! -f build/build.ninja ]]; then
    ./configure --target-list=arm-softmmu --without-default-features \
        --disable-werror --disable-docs --disable-tools --disable-guest-agent \
        --disable-slirp --disable-vhost-user --disable-tcg-interpreter
fi
ninja -C build -j"$JOBS" qemu-system-arm
./build/qemu-system-arm --version
./build/qemu-system-arm -machine help
