"""Install read-only RPC and checked-VA observers in an owned paused S1 VM.

Explicit debugger observation only. Stops preserve original instructions and
status values; only original guest stores are stepped through write watches.
"""
import hashlib
import json
import re
import time
from pathlib import Path

from s1_boot_evidence import StartupEvidence, decode_gpa


class ProducerCaptured(RuntimeError):
    pass


class StartupTrace:
    POINTS = {0x48ec62, 0x48e850, 0x48ec92, 0x2772b8, 0x4bc8cc, 0x556806}

    def __init__(self, ns):
        self.ns = ns
        self.emu = ns['emu']
        self.output = ns['out']
        self.ledger = StartupEvidence()
        self.endpoint_hit = False
        self.guest_error = None
        self.events = []
        self.watches = set()
        self.producer = None
        self.source_pa = None
        # The sealed launcher's generic run_until inserts/removes breakpoints,
        # consumes actual stop packets and returns all four cores. Bypass its
        # exploratory wrappers so an unknown watch cannot be silently swallowed.
        self.base_run = ns['untraced_run_until']
        assert self.emu.unwatch(ns['status_address'], 4, 2) == 'OK'
        # Keep only identity digests; original instruction bytes stay external.
        for address, size, expected_sha256 in [(4778060, 8, '827feaaf6410077f8ca6d10b3122b46c7ce3ff49ff15db9de2a0c5b509847133'), (4782076, 4, '3975e48c9953111e1833b77d771433e0bb89e19999773035efaf7e5dd9418d88')]:
            assert hashlib.sha256(self.emu.read_mem(address, size)).hexdigest() == expected_sha256, hex(address)
        self.save()

    def save(self):
        result = self.ledger.outcome(endpoint_hit=self.endpoint_hit, guest_error=self.guest_error)
        result.update(trace_events=self.events, producer=self.producer,
                      write_watch_vas=[hex(x) for x in sorted(self.watches)])
        (self.output / 'startup-evidence.json').write_text(json.dumps(result, indent=2))
        return result

    def translate(self, cpu, address):
        raw = self.emu.qmp.cmd('human-monitor-command',
                               {'command-line': f'gva2gpa {address:#x}', 'cpu-index': cpu})
        return dict(cpu=cpu, va=address, pa=decode_gpa(raw), monitor=raw)

    def map_source(self, cpu, address, value):
        mapping = self.translate(cpu, address)
        event = dict(kind='mapping', source=mapping, loaded_status=value, aliases=[])
        pa = mapping['pa']
        if pa is not None:
            self.source_pa = pa
            dump = self.output / f'physical-source-{len(self.events):04d}.bin'
            self.emu.qmp.hmp(f'pmemsave {pa:#x} 2 "{dump}"')
            event['physical_bytes'] = dump.read_bytes().hex()
            self.emu.select_thread(cpu)
            event['virtual_bytes'] = self.emu.read_mem(address, 2).hex()
            if event['physical_bytes'] != event['virtual_bytes']:
                self.events.append(event)
                self.save()
                raise RuntimeError('physical/virtual source values disagree; inspect translation attributes')
            # This is a checked candidate, not an assumed Linux linear mapping.
            candidates = {address}
            if 0x80000000 <= pa < 0xc0000000:
                candidates.add(0xc0000000 + pa - 0x80000000)
            for target_cpu in range(4):
                for alias in sorted(candidates):
                    observation = self.translate(target_cpu, alias)
                    event['aliases'].append(observation)
                    if observation['pa'] == pa and alias not in self.watches:
                        assert self.emu.watch(alias, 2, 2) == 'OK'
                        self.watches.add(alias)
            self.emu.select_thread(0)
        self.events.append(event)
        print('SOURCE_MAPPING', cpu, hex(address), mapping['monitor'].strip(),
              [hex(x) for x in sorted(self.watches)], flush=True)

    def capture_response(self, cpu, registers):
        self.emu.select_thread(cpu)
        source = registers['r5'] + 0xb8
        packet = registers['r4'] - 0x10
        envelope = self.emu.read_mem(registers['r5'] - 0x18, 0xd8)
        client = self.emu.read_mem(packet, 0xc2)
        group = int.from_bytes(client[0:4], 'little')
        command = int.from_bytes(client[0x20:0x24], 'little')
        context = tuple(int.from_bytes(client[o:o+4], 'little') for o in (0x18, 0x1c))
        server_group = int.from_bytes(envelope[:4], 'little')
        server_command = int.from_bytes(envelope[0x1c:0x20], 'little')
        event = dict(kind='response_copy', cpu=cpu, registers=registers, source_va=source,
                     packet=packet, client=client.hex(), envelope=envelope.hex(),
                     group=group, command=command, server_group=server_group,
                     server_command=server_command, status=registers['r0'])
        event['matched'] = (server_group == group and server_command == command
                            and self.ledger.respond(packet=packet, group=group,
                                                    command=command, context=context,
                                                    status=registers['r0']))
        self.events.append(event)
        if not any(row['kind'] == 'mapping' for row in self.events):
            self.map_source(cpu, source, registers['r0'])
        print('PAIRED_RESPONSE', hex(packet), hex(command), hex(registers['r0']), event['matched'], flush=True)

    def run_until(self, pcs, timeout=40):
        deadline = time.monotonic() + timeout
        for _ in range(2048):
            rows = self.base_run(sorted(set(pcs) | self.POINTS), max(.1, deadline-time.monotonic()))
            stop = self.ns['runner'].last_stop or ''
            match = re.search(r'watch:([0-9a-f]+);', stop)
            if match and int(match[1], 16) in self.watches:
                address = int(match[1], 16)
                thread = re.search(r'thread:([0-9a-f]+);', stop)
                assert thread, stop
                cpu = int(thread[1], 16) - 1
                registers = rows[cpu]
                self.emu.select_thread(cpu)
                event = dict(kind='native_write', cpu=cpu, va=address, registers=registers,
                             before=self.emu.read_mem(address, 2).hex(),
                             code_address=registers['pc']-16,
                             code=self.emu.read_mem(registers['pc']-16, 64).hex(),
                             stack=self.emu.read_mem(registers['sp'], 160).hex(),
                             mapping=self.translate(cpu, address))
                assert self.emu.unwatch(address, 2, 2) == 'OK'
                self.emu.step()
                event['after'] = self.emu.read_mem(address, 2).hex()
                assert self.emu.watch(address, 2, 2) == 'OK'
                self.events.append(event)
                self.emu.select_thread(0)
                if (event['after'] == '01c2' and event['before'] != '01c2'
                        and event['mapping']['pa'] == self.source_pa):
                    self.producer = event
                    self.save()
                    raise ProducerCaptured('native C201 store captured; inspect mapping and original writer')
                self.save()
                continue
            hits = [(cpu, r) for cpu, r in enumerate(rows) if r['pc'] in self.POINTS]
            for cpu, registers in hits:
                self.emu.select_thread(cpu)
                pc = registers['pc']
                observer = getattr(self, 'extra_observers', {}).get(pc)
                if observer:
                    observer(cpu, registers)
                if pc == 0x48ec62:
                    packet = registers['r6']
                    data = self.emu.read_mem(packet, 0xc2)
                    group = int.from_bytes(data[:4], 'little')
                    command = int.from_bytes(data[0x20:0x24], 'little')
                    context = tuple(int.from_bytes(data[o:o+4], 'little') for o in (0x18, 0x1c))
                    self.ledger.begin(packet=packet, group=group, command=command, context=context)
                    self.events.append(dict(kind='request', cpu=cpu, packet=packet, data=data.hex()))
                elif pc == 0x48e850:
                    self.capture_response(cpu, registers)
                elif pc == 0x2772b8:
                    self.guest_error = registers['r0']
                    self.events.append(dict(kind='guest_error', cpu=cpu, registers=registers))
                    self.save()
                    raise RuntimeError('original guest error report; preserve VM')
                elif pc in (0x4bc8cc, 0x556806):
                    self.endpoint_hit = True
                    self.events.append(dict(kind='endpoint', cpu=cpu, registers=registers))
            self.emu.select_thread(0)
            self.save()
            if any(r['pc'] in pcs for r in rows) or not hits:
                return rows
            for cpu, _ in hits:
                self.emu.select_thread(cpu)
                self.emu.step()
                self.emu.select_thread(0)
            if time.monotonic() >= deadline:
                return self.ns['cores']()
        raise RuntimeError('startup observation event bound exceeded')
