"""Read the original S1 UI key route slot before delivering a scripted key.

The stock dispatcher (0x49b8c2) indexes a 12-byte route entry at 0x7c9c9c with
the counter at 0x26c6abc and calls the word at +4. A zero handler means the
event is dropped without effect, so a key sent before the page installs its
handler is silently lost. This module only reads guest state; the decision rule
lives in s1_checkpoint_contract.require_key_route_ready.
"""
import struct

from s1_checkpoint_contract import (ROUTE_ENTRY_BYTES, ROUTE_INDEX_WORD,
                                    ROUTE_TABLE_BASE, ROUTE_TABLE_ENTRIES,
                                    require_key_route_ready)


def route_state(emu):
    """Return (index, handler) as the original dispatcher would resolve them."""
    index = struct.unpack('<I', emu.read_mem(ROUTE_INDEX_WORD, 4))[0]
    if index >= ROUTE_TABLE_ENTRIES:
        # 0x49b886..8c resets the counter to zero before indexing.
        index = 0
    handler = struct.unpack(
        '<I', emu.read_mem(ROUTE_TABLE_BASE + index * ROUTE_ENTRY_BYTES + 4, 4))[0]
    return index, handler


def require_route_ready(emu):
    index, handler = route_state(emu)
    require_key_route_ready(index, handler)
    return index, handler


def wait_for_route(emu, advance, attempts=16, record=None):
    """Advance original scans until the page handler is installed, then verify.

    `advance` must progress the guest by original execution only; no guest
    state is written here. Returns (index, handler, samples).
    """
    samples = []
    for _ in range(attempts):
        index, handler = route_state(emu)
        samples.append((index, handler))
        if record is not None:
            record(samples)
        if handler:
            require_key_route_ready(index, handler)
            return index, handler, samples
        advance()
    index, handler = route_state(emu)
    samples.append((index, handler))
    require_key_route_ready(index, handler)
    return index, handler, samples
