"""Semantic gates for observed original S1 setup transitions, not UI injection."""
import struct

_ENDPOINTS = {
    'rtc-release': (None, 0),
    'region-confirm': (0x70db, 0x0e),
    'clock-editor': (2, 0),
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
