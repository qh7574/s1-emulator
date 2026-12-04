#!/usr/bin/env python3
"""Fetch and hash-check pinned source inputs into this repository only."""
import hashlib
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
LOCK = json.loads((ROOT / 'deps.lock.json').read_text(encoding='utf-8'))
TMP = ROOT / '_scratch' / 'tmp'


def fetch(url, destination, expected):
    if destination.exists():
        if hashlib.file_digest(destination.open('rb'), 'sha256').hexdigest() != expected:
            raise SystemExit(f'Hash mismatch; refusing existing file: {destination}')
        print(f'Verified {destination.relative_to(ROOT)}', flush=True)
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=TMP, delete=False) as temporary:
        temporary_path = Path(temporary.name)
    try:
        subprocess.run(['curl', '--fail', '--location', '--retry', '2', '--output', str(temporary_path), url], check=True)
        if hashlib.file_digest(temporary_path.open('rb'), 'sha256').hexdigest() != expected:
            raise SystemExit(f'Download hash mismatch: {url}')
        temporary_path.replace(destination)
        print(f'Fetched {destination.relative_to(ROOT)}', flush=True)
    finally:
        temporary_path.unlink(missing_ok=True)


def main():
    TMP.mkdir(parents=True, exist_ok=True)
    s5 = LOCK['s5']
    for name, digest in s5['files'].items():
        fetch(f"https://raw.githubusercontent.com/LumiMod/s5-emulator/{s5['commit']}/qemu/{name}", ROOT / '_deps/s5-qemu' / name, digest)
    qemu = LOCK['qemu']
    archive = ROOT / '_deps' / f"qemu-{qemu['version']}.tar.gz"
    fetch(qemu['url'], archive, qemu['sha256'])
    source = ROOT / '_scratch' / f"qemu-{qemu['version']}"
    marker = source / '.s1-archive-sha256'
    if source.exists():
        if not marker.is_file() or marker.read_text().strip() != qemu['sha256']:
            raise SystemExit(f'Refusing existing source without matching extraction marker: {source}')
        print('Existing extracted QEMU source retained; use a fresh checkout for a clean rebuild.')
        return
    with tarfile.open(archive, 'r:gz') as bundle:
        bundle.extractall(ROOT / '_scratch', filter='data')
    if not (source / 'configure').is_file():
        raise SystemExit('Unexpected QEMU archive layout')
    marker.write_text(qemu['sha256'] + '\n')
    print('Pinned source inputs ready.', flush=True)


if __name__ == '__main__':
    main()
