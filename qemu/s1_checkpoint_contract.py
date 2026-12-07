"""Semantic gates for observed original S1 setup transitions, not UI injection."""
import struct

_ENDPOINTS = {
    'rtc-release': (None, 0),
    'region-confirm': (0x70db, 0x0e),
    'clock-editor': (2, 0),
    'clock-save-ack': (2, 0x9c),
    'clock-saved': (0x1001, 0),
}


def require_scene(stage: str, state: bytes) -> None:
    """Require a 12-byte snapshot at 0x026c6a8c to match an observed stage.

    Word 1 contains selector bookkeeping, not the active modal in word 2.
    A new EGL swap does not relax these scene/modal requirements.
    """
    if stage not in _ENDPOINTS:
        raise ValueError(f'Unknown S1 checkpoint stage: {stage}')
    if not isinstance(state, bytes) or len(state) != 12:
        raise ValueError('Expected exactly 12 bytes of S1 scene/selector state')
    scene, _, modal = struct.unpack('<3I', state)
    expected_scene, expected_modal = _ENDPOINTS[stage]
    if modal != expected_modal or (expected_scene is not None and scene != expected_scene):
        raise RuntimeError(f'{stage}: scene={scene:#x}, modal={modal:#x}; '
                           f'expected scene={expected_scene}, modal={expected_modal:#x}')


def require_center_released(samples) -> None:
    """Gate physical CENTER on two consecutive, distinct firmware scan ticks.

    Each observation is made after a completed original scan, with tick read
    from 0x026d6e2c, GPIO from 0x7f082814, raw keys from 0x02a6ab50 and
    logical held keys from 0x028e8f74. This validates evidence only; it does
    not advance the guest, release CLI keys, or mutate any guest state.
    """
    if len(samples) < 2:
        raise RuntimeError('CENTER release needs two completed scans')
    previous, current = samples[-2:]
    if previous['tick'] == current['tick']:
        raise RuntimeError('CENTER release needs distinct firmware scan ticks')
    for sample in (previous, current):
        if not sample['gpio'] & 0x10 or (sample['raw'] | sample['logical']) & 0x10:
            raise RuntimeError(f'CENTER still held at release boundary: {sample}')


ROUTE_INDEX_WORD = 0x026C6ABC
ROUTE_TABLE_BASE = 0x007C9C9C
ROUTE_TABLE_ENTRIES = 0xFA
ROUTE_ENTRY_BYTES = 12


def require_key_route_ready(index: int, handler: int) -> None:
    """Gate a scripted key on the original UI having installed its handler.

    The original dispatcher at 0x49b8c2 indexes a 12-byte route table at
    0x7c9c9c with the halfword counter at 0x26c6abc and calls the handler word
    at +4. When that word is still zero the key is dropped silently. A key
    delivered before the page installs its handler therefore has no effect,
    which is what made region confirmation intermittent. This is a readiness
    check on original state only; it writes nothing.
    """
    if not 0 <= index < ROUTE_TABLE_ENTRIES:
        raise RuntimeError(f'UI key route index outside table: {index:#x}')
    if handler == 0:
        raise RuntimeError('UI key route has no installed handler; key would be dropped')
