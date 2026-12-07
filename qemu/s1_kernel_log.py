"""Read the pinned stock kernel log through checked CPU-specific physical mapping."""
import hashlib
from pathlib import Path

from s1_boot_evidence import decode_gpa


def capture_kernel_log(emu, out, *, cpu=3, size=16384):
    """Record an unmapped VA explicitly; never substitute a guessed physical base."""
    va = 0xc04fd984  # __log_buf from the pinned stock kernel symbols.
    raw = emu.qmp.cmd('human-monitor-command',
        {'command-line': f'gva2gpa {va:#x}', 'cpu-index': cpu})
    pa = decode_gpa(raw)
    result = dict(cpu=cpu, va=va, pa=pa, translation=raw)
    if pa is None:
        return result
    out = Path(out)
    index = 0
    while (out / f'kernel-log-{index:03d}.bin').exists():
        index += 1
    target = out / f'kernel-log-{index:03d}.bin'
    reply = emu.qmp.cmd('human-monitor-command',
        {'command-line': f'pmemsave {pa:#x} {size} "{target}"'})
    if not target.is_file() or target.stat().st_size != size:
        raise RuntimeError(f'physical kernel log read failed: {reply!r}')
    data = target.read_bytes()
    result.update(file=str(target), bytes=size,
                  sha256=hashlib.sha256(data).hexdigest(),
                  text=data.decode('utf-8', errors='replace'))
    return result
