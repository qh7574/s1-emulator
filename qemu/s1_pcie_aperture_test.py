"""Actual ARM regression for the opt-in S1 AXI-relative PCIe aperture.

Catches config-only routing, read-as-write, ignored iATU targets and ranges,
and rejection of the stock allocator's zero PCI bus BAR address. Uses synthetic
NVMe media, no original camera firmware or NAND. The stock viewport values are
independent driver observations, not model-derived values.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from s1_pcie_test import SETUP, store, sample

BASE = 0x80000000
SCRATCH = BASE + 0x18000
WINDOW = 0xc0000000
BAR = 0x01000000  # Inside stock MEM [0, 0x01fffffe], not 0x10000000.
COUNT = 0x80
FAULTS = 0x100
NAMES = ['cfg_vendor', 'cfg_class', 'command', 'bar0', 'mem_cap', 'mem_csts',
         'intms_initial', 'intms_set', 'intms_second_read', 'intms_cleared',
         'cfg_vendor_after', 'command_after', 'bar_after', 'cfg1_vendor',
         'translated_cap', 'translated_intms', 'link_status', 'low_ram_cfg', 'low_ram_mem',
         'root_command_before_status', 'root_command_after_status', 'root_command_after_id', 'root_status_cap']


def setup():
    text = SETUP
    for old in (0x19000, 0x10000, 0x18000):
        needle = '=0x%x' % old
        assert text.count(needle) == 1, needle
        text = text.replace(needle, '=0x%x' % (BASE + old))
    return text


def window_tables():
    root, tables = bytearray(0x1000), bytearray(0x4000)
    for group in range(4):
        struct.pack_into('<Q', root, group * 8, BASE + 0x11000 + group * 0x1000 + 3)
        for n in range(512):
            pa, attributes = (group * 512 + n) * 0x200000, 0x401
            if 0x70000000 <= pa < 0x80000000:
                attributes |= 4
            if group == 3:
                pa, attributes = 0x400000000 + n * 0x200000, attributes | 4
            struct.pack_into('<Q', tables, (group * 512 + n) * 8, pa | attributes)
    return root + tables


def viewport(select=0, kind=4, base=0, limit=0x0fffffff,
             target=0x01000000, enabled=True):
    registers = [(0x900, select), (0x90c, base), (0x910, 0), (0x914, limit),
                 (0x918, target), (0x91c, 0), (0x904, kind),
                 (0x908, 0x80000000 if enabled else 0)]
    return ''.join(store(0x7c1c0000 + offset, value) for offset, value in registers)


def program(bar=BAR):
    # PCI bridge base/limit use 1 MiB granularity; both tested BARs fit one window.
    bridge_base = (bar & 0xfff00000) >> 16
    s = (setup() + store(0x7c1c0018, 0x00010100)
         + store(0x7c1c0020, bridge_base | (bridge_base << 16))
         + store(0x7c1c0004, 6) + store(0x7c30c47c, 0x41))
    s += ' ldr r2, =0x10000\n1:\n subs r2, r2, #1\n bne 1b\n'
    def take(address, name):
        return sample(address, NAMES.index(name) * 4)
    def bad(address, label):
        return (' ldr r0, =%#x\n ldr r1, =0x5a5a0006\n.global %s\n%s:\n'
                ' str r1, [r0]\n') % (address, label, label)
    s += viewport()
    s += store(0x02010000, 0xa5a55a5a) + take(0x02010000, 'low_ram_cfg')
    s += take(WINDOW, 'cfg_vendor') + take(WINDOW + 8, 'cfg_class')
    s += store(WINDOW + 0x10, bar) + store(WINDOW + 0x14, 0) + store(WINDOW + 4, 6)
    s += take(WINDOW + 4, 'command') + take(WINDOW + 0x10, 'bar0')
    s += viewport(kind=0, limit=0x01fffffe, target=0)
    s += store(0x01800080, 0x5a5aa5a5) + take(0x01800080, 'low_ram_mem')
    s += take(WINDOW + bar, 'mem_cap') + take(WINDOW + bar + 0x1c, 'mem_csts')
    s += take(WINDOW + bar + 0x0c, 'intms_initial')
    s += store(WINDOW + bar + 0x0c, 0x5a)
    s += take(WINDOW + bar + 0x0c, 'intms_set')
    s += take(WINDOW + bar + 0x0c, 'intms_second_read')
    s += store(WINDOW + bar + 0x10, 0x12)
    s += take(WINDOW + bar + 0x0c, 'intms_cleared')
    s += bad(WINDOW + 0x0180000c, 'unmapped_store')
    s += (' ldr r0, =%#x\n.global unmapped_load\nunmapped_load:\n'
          ' ldr r1, [r0]\n') % (WINDOW + 0x0180000c)
    s += store(0x7c1c0004, 0)  # With bridge decoding off, BAR0 must not hit RAM.
    s += bad(WINDOW + bar + 0x0c, 'bridge_disabled_store')
    s += store(0x7c1c0004, 6)
    s += bad(WINDOW + 0x02000000, 'outside_store')
    s += bad(WINDOW + 0x01fffffc, 'crossing_store')
    s += viewport(kind=2, limit=0x01fffffe, target=0)
    s += bad(WINDOW, 'unsupported_store')
    s += viewport(kind=0, limit=0x01fffffe, target=0, enabled=False)
    s += bad(WINDOW, 'disabled_store')
    s += viewport(kind=0, base=0x00800000, limit=0x00803fff, target=bar)
    s += take(WINDOW + 0x00800000, 'translated_cap')
    s += take(WINDOW + 0x0080000c, 'translated_intms')
    s += viewport()
    s += take(WINDOW, 'cfg_vendor_after') + take(WINDOW + 4, 'command_after')
    s += take(WINDOW + 0x10, 'bar_after')
    s += viewport(select=1, kind=5, base=0x10000000, limit=0x1fffffff, target=0)
    s += take(WINDOW + 0x10000000, 'cfg1_vendor')
    s += take(0x7c30c464, 'link_status')
    # A 16-bit PCI_STATUS W1C must preserve the adjacent 16-bit COMMAND.
    s += take(0x7c1c0004, 'root_command_before_status')
    s += ' ldr r0, =0x7c1c0006\n ldr r1, =0xffff\n strh r1, [r0]\n'
    s += take(0x7c1c0004, 'root_command_after_status')
    # Stock link reinitialization rewrites Device ID with a halfword store.
    # Device ID is read-only; this must not extend into COMMAND at offset 4.
    s += ' ldr r0, =0x7c1c0002\n ldr r1, =0xabcd\n strh r1, [r0]\n'
    s += take(0x7c1c0004, 'root_command_after_id')
    s += viewport(kind=0, limit=0x01fffffe, target=0)
    s += take(WINDOW + bar, 'root_status_cap')
    # Remove the raw CPU-low viewport aliases before physical RAM snapshots.
    s += viewport(enabled=False)
    s += '''done:
 b done
.global abort_handler
abort_handler:
 ldr r0, [r4, #%d]
 add r2, r4, #%d
 sub r1, lr, #8
 str r1, [r2, r0, lsl #2]
 add r0, r0, #1
 str r0, [r4, #%d]
 subs pc, lr, #4
''' % (COUNT, FAULTS, COUNT)
    return s


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def run(qemu, out, control, bar=BAR):
    from qarm import QemuArm
    from s1_rsp_semantics_diag import StopRunner
    source, obj, binary = out / 'probe.S', out / 'probe.o', out / 'probe.bin'
    source.write_text(program(bar))
    subprocess.run(['arm-none-eabi-as', '-o', str(obj), str(source)], check=True)
    subprocess.run(['arm-none-eabi-objcopy', '-O', 'binary', str(obj), str(binary)], check=True)
    syms = subprocess.check_output(['arm-none-eabi-nm', '-n', str(obj)], text=True)
    symbols = {line.split()[-1]: BASE + int(line.split()[0], 16)
               for line in syms.splitlines() if len(line.split()) == 3}
    vectors = bytearray(64)
    struct.pack_into('<I', vectors, 16, 0xe59ff018)
    struct.pack_into('<I', vectors, 48, symbols['abort_handler'])
    (out / 'abort-vectors.bin').write_bytes(vectors)
    (out / 'tables.bin').write_bytes(window_tables())
    disk = out / 'synthetic-nvme.raw'
    with disk.open('xb') as stream:
        stream.truncate(64 * 1024 * 1024)
    report = dict(scope='actual ARM AXI-relative PCIe; synthetic NVMe; no camera firmware',
                  passed=False, control=control, bar=hex(bar), physical_flash_safety_verified=False,
                  qemu_sha256=sha(qemu), test_sha256=sha(__file__),
                  medium_before_sha256=sha(disk))
    def save():
        (out / 'report.json').write_text(json.dumps(report, indent=2))
    save()
    for key in list(os.environ):
        if key.startswith('S1_'):
            del os.environ[key]
    os.environ['S1_PCIE'] = '1'
    if not control:
        os.environ['S1_PCIE_CFG_WINDOW'] = '1'
    extra = ['-drive', f'file={disk},format=raw,if=none,id=s1test', '-device',
             'nvme,drive=s1test,serial=s1-aperture-test,bus=dw-pcie,addr=0']
    try:
        with QemuArm(str(qemu), out / 'vm', machine='s1-rtos', smp=1,
                     loads=[(binary, BASE), (out / 'tables.bin', BASE + 0x10000),
                            (out / 'abort-vectors.bin', BASE + 0x19000)], extra=extra) as emu:
            def ram_guards(phase):
                values = {}
                for pa in (bar, 0x01800000):
                    dump = out / f'ram-{pa:x}-{phase}.bin'
                    emu.qmp.hmp(f'pmemsave {pa:#x} 32 "{dump}"')
                    values[hex(pa)] = dump.read_bytes().hex()
                return values
            report['ram_before'] = ram_guards('before')
            report['pci_topology'] = emu.qmp.cmd('query-pci')
            assert report['pci_topology'], 'actual PCI host absent'
            assert emu.bp(symbols['done'], 4) == 'OK'
            emu.write_reg('pc', BASE)
            StopRunner(emu).run('vCont;c:1', 10)
            assert emu.regs()['pc'] == symbols['done'], emu.regs()
            values = struct.unpack('<%dI' % len(NAMES), emu.read_mem(SCRATCH, 4 * len(NAMES)))
            got = dict(zip(NAMES, values))
            count = struct.unpack('<I', emu.read_mem(SCRATCH + COUNT, 4))[0]
            faults = struct.unpack('<%dI' % min(count, 32),
                                   emu.read_mem(SCRATCH + FAULTS, 4 * min(count, 32)))
            report.update(values={key: hex(value) for key, value in got.items()},
                          abort_count=count, faults=[hex(value) for value in faults],
                          ram_after=ram_guards('after'))
            save()
            assert report['ram_after'] == report['ram_before'], 'outbound PCI access changed CPU RAM: ' + repr(report)
            assert got['link_status'] & 0x100, report
            if control:
                assert got['cfg_vendor'] != 0x00101b36 and count > 7, report
            else:
                assert got['root_command_before_status'] & 0xffff == got['root_command_after_status'] & 0xffff == got['root_command_after_id'] & 0xffff == 6, report
                assert got['root_status_cap'] == got['mem_cap'], report
                assert got['cfg_vendor'] == got['cfg_vendor_after'] == 0x00101b36, report
                assert got['low_ram_cfg'] == 0xa5a55a5a and got['low_ram_mem'] == 0x5a5aa5a5, report
                assert got['cfg_class'] >> 8 == 0x010802, report
                assert got['command'] & 0xffff == got['command_after'] & 0xffff == 6, report
                assert got['bar0'] == got['bar_after'] == (bar | 4), report  # 64-bit memory BAR flags.
                assert got['mem_cap'] & 0xffff == 0x7ff and got['mem_cap'] & 0x10000, report
                assert got['mem_csts'] == 0, report  # CC.EN was never set.
                assert [got[name] for name in ('intms_initial', 'intms_set',
                        'intms_second_read', 'intms_cleared')] == [0, 0x5a, 0x5a, 0x48], report
                assert got['translated_cap'] == got['mem_cap'] and got['translated_intms'] == 0x48, report
                assert got['cfg1_vendor'] == 0xabcd16c3, report
                expected = [symbols[name] for name in ('unmapped_store', 'unmapped_load',
                             'bridge_disabled_store', 'outside_store', 'crossing_store',
                             'unsupported_store', 'disabled_store')]
                assert count == 7 and list(faults) == expected, report
        report['medium_after_sha256'] = sha(disk)
        assert report['medium_after_sha256'] == report['medium_before_sha256'], report
        report['passed'] = True
        return report
    except Exception as exc:
        report['error'] = repr(exc)
        raise
    finally:
        save()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--qemu', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--control', action='store_true')
    parser.add_argument('--bar', type=lambda value: int(value, 0), choices=(0, BAR), default=BAR)
    args = parser.parse_args()
    qemu, out = args.qemu.resolve(strict=True), args.out.resolve()
    out.mkdir(exist_ok=False)
    print(json.dumps(run(qemu, out, args.control, args.bar)))


if __name__ == '__main__':
    main()
