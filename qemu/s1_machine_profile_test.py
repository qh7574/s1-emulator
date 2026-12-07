#!/usr/bin/env python3
"""Actual-QEMU S1 native memory defaults and S5 compatibility probes.

No camera firmware, NAND or shared process is used. Each case owns one VM.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from qarm import QemuArm


APU_FIXTURE_REGIONS = (
    's1-apu.bootstrap-mailbox',
    's1-apu.bootstrap-controls',
    's1-apu.explicit-runtime-request',
)


def mapped_apu_fixtures(memory_tree):
    """Name the opt-in regions actually used by the APU fixture headers."""
    return [name for name in APU_FIXTURE_REGIONS if name in memory_tree]


def run_case(binary, root, name, machine, settings, split, highmem):
    case_dir = root / name
    case_dir.mkdir()
    code = case_dir / 'store.bin'
    code.write_bytes(bytes.fromhex('001080e5'))  # ARM str r1, [r0]
    sentinel = case_dir / 'sentinel.bin'
    sentinel.write_bytes(struct.pack('<I', 0xa1b2c3d4))
    loads = [(code, 0x10000)]
    if highmem:
        loads.extend([(sentinel, 0x1f0000000), (sentinel, 0x1f7fffffc)])
    row = {'name': name, 'machine': machine, 'environment': settings, 'passed': False, 'checks': []}
    inherited = dict(os.environ)
    for key in list(os.environ):
        if key.startswith('S1_'):
            del os.environ[key]
    os.environ.update(settings)
    def check(label, condition, detail=None):
        row['checks'].append({'name': label, 'passed': bool(condition), 'detail': detail})
        if not condition:
            raise AssertionError((label, detail))
    try:
        with QemuArm(binary, case_dir / 'vm', machine=machine, smp=4, ram='64M', loads=loads) as emu:
            row['owned_pid'] = emu.proc.pid
            cpus = emu.qmp.cmd('query-cpus-fast')
            check('four shared Cortex-A7 CPU instances', len(cpus) == 4, len(cpus))
            emu.select_thread(0)
            emu.rsp.req('Hc1')
            def store(address, value):
                for register, data in {'cpsr': 0x13, 'r0': address, 'r1': value, 'pc': 0x10000}.items():
                    emu.write_reg(register, data)
                stop = emu.rsp.req('vCont;s:1')
                check('explicit CPU0 ARM store completed', stop.startswith(('T', 'S')) and emu.read_reg('pc') == 0x10004, stop)
            def word(address):
                return int.from_bytes(emu.read_mem(address, 4), 'little')
            for low in (0x400000, 0x5b7618, 0x2008000):
                store(low, 0x11223344)
                store(low + 0x80000000, 0x55667788)
                got = [word(low), word(low + 0x80000000)]
                want = [0x11223344 if split else 0x55667788, 0x55667788]
                check(f'actual low/high backing at {low:#x}', got == want, {'got': got, 'want': want})
            tree = emu.qmp.hmp('info mtree')
            (case_dir / 'memory-tree.txt').write_text(tree)
            check('Linux highmem mapping presence', ('s1-rtos.linux-highmem' in tree) == highmem)
            if highmem:
                for address in (0x1f0000000, 0x1f7fffffc):
                    dump = case_dir / f'physical-{address:x}.bin'
                    reply = emu.qmp.hmp(f'pmemsave {address:#x} 4 "{dump}"')
                    check('physical highmem sentinel retained', dump.exists() and dump.read_bytes() == bytes.fromhex('d4c3b2a1'), {'address': hex(address), 'reply': reply})
            for prop in ('display-test-state-json', 'frame-test-state-json'):
                state = json.loads(emu.qmp.cmd('qom-get', {'path': '/machine', 'property': prop}))
                check(prop + ' default disabled', state['enabled'] is False, state)
            apu_regions = mapped_apu_fixtures(tree)
            check('APU bootstrap/runtime fixtures not mapped by machine selection', not apu_regions, apu_regions)
            for prop in ('s1-center-key-released', 's1-key-inputs-idle', 's1-aux-detect-released'):
                state = emu.qmp.cmd('qom-get', {'path': '/machine', 'property': prop})
                check(prop + ' not implicitly asserted', state is False, state)
            status = emu.qmp.cmd('qom-get', {'path': '/machine', 'property': 's1-pcie-phy-status'})
            check('PCIe synthetic status not implicitly asserted', status == 0, status)
            layout = json.loads(emu.qmp.cmd('qom-get', {'path': '/machine', 'property': 'ram-layout-json'}))
            row['reported_layout'] = layout
            check('reported physical capacity remains unverified', layout['physical_camera_capacity_verified'] is False)
            check('reported machine profile matches selection', layout['profile'] == machine, layout)
            check('reported high view matches actual backing', layout['high_alias']['aliases_low'] is (not split), layout)
            expected_highmem = {'enabled': highmem, 'base': 0x1f0000000,
                                'size': 128 * 1024 * 1024 if highmem else 0}
            check('reported highmem matches actual mapping', layout['linux_highmem'] == expected_highmem, layout)
            row['passed'] = True
    except Exception as error:
        row.update(error=repr(error), traceback=traceback.format_exc())
    finally:
        os.environ.clear()
        os.environ.update(inherited)
    (case_dir / 'report.json').write_text(json.dumps(row, indent=2) + '\n')
    print(name, 'PASS' if row['passed'] else 'FAIL', row.get('error', ''), flush=True)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--qemu', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    args.qemu = args.qemu.resolve()
    if not args.qemu.is_file():
        parser.error('QEMU binary does not exist')
    args.out.mkdir(parents=False)
    cases = [
        ('s5-default', 's5-rtos', {}, False, False),
        ('s5-explicit-s1-compat', 's5-rtos', {'S1_SPLIT_HIGH_RAM': '1', 'S1_LINUX_HIGHMEM': '1'}, True, True),
        ('s1-native', 's1-rtos', {}, True, True),
        ('s1-legacy-flags-zero', 's1-rtos', {'S1_SPLIT_HIGH_RAM': '0', 'S1_LINUX_HIGHMEM': '0'}, True, True),
    ]
    result = {'scope': 'synthetic actual ARM stores, native S1 defaults and legacy S5 compatibility', 'qemu': str(args.qemu.resolve()), 'runs': []}
    with args.qemu.open('rb') as stream:
        result['qemu_sha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    for case in cases:
        result['runs'].append(run_case(args.qemu, args.out, *case))
    result['passed'] = all(row['passed'] for row in result['runs'])
    result['checks_passed'] = sum(check['passed'] for row in result['runs'] for check in row['checks'])
    result['checks_total'] = sum(len(row['checks']) for row in result['runs'])
    (args.out / 'report.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({key: result[key] for key in ('passed', 'checks_passed', 'checks_total')}))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
