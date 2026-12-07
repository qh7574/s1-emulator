"""Actual ARM NVMe Identify DMA and MSI or MSI-X→DesignWare→GIC probe.

Uses a fresh synthetic64MiB medium. No camera firmware/NAND or real flash.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct

from s1_pcie_test import QemuArm, StopRunner, compile_probe, program, store, sample


def msi_cap_program():
    # Standard single-vector 64-bit MSI capability, discovered by the guest.
    return ''' ldr r5, =0xc0000000
 ldrb r6, [r5, #0x34]
 mov r7, #32
msi_cap_loop:
 cmp r6, #0
 beq no_msi
 add r0, r5, r6
 ldrb r1, [r0]
 cmp r1, #5
 beq msi_found
 ldrb r6, [r0, #1]
 subs r7, r7, #1
 bne msi_cap_loop
 b no_msi
msi_found:
 str r6, [r4, #0x64]
 ldr r1, =0x30000
 str r1, [r0, #4]
 mov r1, #0
 str r1, [r0, #8]
 strh r1, [r0, #12]
 ldrh r1, [r0, #2]
 orr r1, r1, #1
 strh r1, [r0, #2]
 str r1, [r4, #0x50]
no_msi:
'''


def admin_program(interrupt='msix', mask_then_unmask=False):
    s=''
    for address,value in [(0x7c1c0020,0x10001000),(0x7c1c0004,6),
                          (0xc0000010,0x10000000),(0xc0000014,0),
                          (0xc0000020,0x10004000),(0xc0000024,0),(0xc0000004,6)]:
        s+=store(address,value)
    for offset,value in [(0x900,1),(0x904,0),(0x90c,0x00400000),(0x910,4),
                         (0x914,0x0040ffff),(0x918,0x10000000),(0x91c,0),(0x908,0x80000000)]:
        s+=store(0x7c1c0000+offset,value)
    s+=sample(0xc0400000,0x40)
    # Discover the actual capability; never assume its config offset.
    s += msi_cap_program() if interrupt == 'msi' else ''' ldr r5, =0xc0000000
 ldrb r6, [r5, #0x34]
 mov r7, #32
cap_loop:
 cmp r6, #0
 beq no_msix
 add r0, r5, r6
 ldrb r1, [r0]
 cmp r1, #0x11
 beq msix_found
 ldrb r6, [r0, #1]
 subs r7, r7, #1
 bne cap_loop
 b no_msix
msix_found:
 str r6, [r4, #0x64]
 ldr r1, [r0, #4]
 str r1, [r4, #0x50]
 bic r8, r1, #7
 ldr r2, =0xc0400000
 add r8, r8, r2
 ldr r1, =0x30000
 str r1, [r8]
 mov r1, #0
 str r1, [r8, #4]
 str r1, [r8, #8]
 str r1, [r8, #12]
 ldrh r1, [r0, #2]
 orr r1, r1, #0x8000
 strh r1, [r0, #2]
no_msix:
'''
    # Original DTB MSI interrupt0 is SPI320/GIC352.
    for address,value in [(0x7c1c0820,0x30000),(0x7c1c0824,0),
                          (0x7c1c0828,1),(0x7c1c082c,0),
                          (0x70001960,0x01010101),(0x7000112c,1),(0x70001000,1),
                          (0x70002004,0xff),(0x70002000,1),
                          (0xc0400024,0x000f000f),(0xc0400028,0x20000),
                          (0xc040002c,0),(0xc0400030,0x21000),(0xc0400034,0),
                          (0xc0400014,0x00460001)]:
        s+=store(address,value)
    s+=''' ldr r0, =0xc040001c
 ldr r2, =0x100000
ready_loop:
 ldr r1, [r0]
 tst r1, #1
 bne ready_end
 subs r2, r2, #1
 bne ready_loop
ready_end:
 str r1, [r4, #0x44]
'''
    if mask_then_unmask:
        s += store(0xc040000c, 1)
    s+=store(0xc0401000,1)
    s+=''' ldr r0, =0x2100c
 ldr r2, =0x100000
completion_loop:
 ldr r1, [r0]
 tst r1, #0x10000
 bne completion_end
 subs r2, r2, #1
 bne completion_loop
completion_end:
 str r1, [r4, #0x48]
'''
    if mask_then_unmask:
        # The DMA completion is visible, but NVMe INTMS must suppress MSI.
        s += sample(0x7c1c0830, 0x68) + store(0xc0400010, 1)
    # Wait for the actual MSI write before clearing its status.
    s+=store(0xc0401004,1)
    s+=''' ldr r0, =0x7c1c0830
 ldr r2, =0x100000
msi_status_loop:
 ldr r1, [r0]
 tst r1, #1
 bne msi_status_end
 subs r2, r2, #1
 bne msi_status_loop
msi_status_end:
 str r1, [r4, #0x58]
'''
    s+=sample(0x7000122c,0x54)
    # GICC_IAR/EOIR: acknowledge before EOI.
    s+=sample(0x7000200c,0x4c)
    s+=''' ldr r0, =0x70002010
 ldr r1, [r4, #0x4c]
 str r1, [r0]
'''
    s+=store(0x7c1c0830,1)
    s+=sample(0x7c1c0830,0x5c)+sample(0x7000122c,0x60)
    return program(s)


def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--qemu',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--interrupt', choices=('msix', 'msi'), default='msix')
    p.add_argument('--enable-msi', action='store_true', help='explicitly enable experimental x-msi device property')
    p.add_argument('--expect-no-msi', action='store_true', help='negative control: absent capability and no DW MSI')
    p.add_argument('--mask-then-unmask', action='store_true')
    args=p.parse_args()
    if args.mask_then_unmask and args.interrupt != 'msi':
        p.error('INTMS mask test requires --interrupt msi')
    if args.expect_no_msi and (args.enable_msi or args.interrupt != 'msi' or args.mask_then_unmask):
        p.error('absent MSI control requires plain --interrupt msi')
    args.qemu=args.qemu.resolve();out=args.out.resolve();out.mkdir(exist_ok=False)
    for key in list(os.environ):
        if key.startswith('S1_'):del os.environ[key]
    os.environ['S1_PCIE']='1'
    binary,tables,vectors,symbols=compile_probe(out,admin_program(args.interrupt, args.mask_then_unmask))
    disk=out/'synthetic-nvme.raw'
    with disk.open('xb') as f:f.truncate(64*1024*1024)
    before=sha(disk)
    command=bytearray(64);struct.pack_into('<I',command,0,0x12340006)
    struct.pack_into('<Q',command,24,0x22000);struct.pack_into('<I',command,40,1)
    sq=out/'submission.bin';sq.write_bytes(command)
    identify=out/'identify-initial.bin';identify.write_bytes(b'\xcc'*4096)
    guard=out/'guard.bin';guard.write_bytes(b'\xa5'*32)
    report=dict(scope='actual ARM NVMe Identify DMA and MSI/MSI-X→DW→GIC; synthetic media',
                passed=False,physical_flash_safety_verified=False,qemu_sha256=sha(args.qemu),
                interrupt=args.interrupt, enable_msi=args.enable_msi, mask_then_unmask=args.mask_then_unmask,
                test_sha256=sha(Path(__file__)),helper_sha256=sha(Path(__file__).with_name('s1_pcie_test.py')))
    def save():(out/'report.json').write_text(json.dumps(report,indent=2))
    save()
    device='nvme,drive=s1test,serial=s1-synthetic-test,bus=dw-pcie,addr=0'
    if args.enable_msi:
        device += ',x-msi=on'
    extra=['-drive',f'file={disk},format=raw,if=none,id=s1test','-device',device]
    with QemuArm(str(args.qemu),out/'vm',machine='s1-rtos',smp=1,extra=extra,
                 loads=[(binary,0),(tables,0x10000),(vectors,0x19000),(sq,0x20000),
                        (identify,0x22000),(guard,0x21fe0),(guard,0x23000)]) as emu:
        assert emu.bp(symbols['done'],4)=='OK'
        runner=StopRunner(emu);report['stop']=runner.run('vCont;c:1',30)
        report['registers']=emu.regs()
        result=emu.read_mem(0x18000,0x6c)
        (out/'arm-results.bin').write_bytes(result)
        report['results']={hex(o):hex(struct.unpack_from('<I',result,o)[0]) for o in range(0,len(result),4)}
        cq=emu.read_mem(0x21000,16);report['completion']=cq.hex()
        data=b''.join(emu.read_mem(0x22000+o,512) for o in range(0,4096,512))
        (out/'identify-controller.bin').write_bytes(data)
        report['serial']=data[4:24].decode('ascii',errors='replace').rstrip()
        report['vendor_id']=hex(struct.unpack_from('<H',data)[0])
        report['guards_unchanged']=all(emu.read_mem(a,32)==b'\xa5'*32 for a in [0x21fe0,0x23000])
        save()
        word=lambda offset:struct.unpack_from('<I',result,offset)[0]
        assert emu.regs()['pc']==symbols['done'],report
        assert word(0x40) not in (0,0xffffffff) and word(0x44)&1,report
        if args.expect_no_msi:
            assert word(0x64)==0,report
        else:
            assert word(0x64), 'requested interrupt capability missing: ' + repr(report)
            if args.interrupt == 'msi':
                assert word(0x50) == 0x81,report  # Enabled, 64-bit, single message, no PCI masking.
            else:
                # Default MSI-X table is in BAR0, independently discovered above.
                assert word(0x50)&7==0,report
        assert word(0x48)&0xffff==0x1234 and word(0x48)>>17==0 and word(0x48)&0x10000,report
        assert report['serial']=='s1-synthetic-test' and report['vendor_id']=='0x1b36',report
        assert report['guards_unchanged'],report
        if args.mask_then_unmask:
            assert word(0x68)==0, 'NVMe INTMS did not suppress MSI: ' + repr(report)
        if args.expect_no_msi:
            assert word(0x58)==0 and word(0x4c)&0x3ff!=352,report
        else:
            assert word(0x54)&1 and word(0x58)==1 and word(0x4c)&0x3ff==352,report
            assert word(0x5c)==0 and word(0x60)&1==0,report
        assert word(36)==1 and word(40)==symbols['outside_store'],report
    report['medium_unchanged']=sha(disk)==before
    assert report['medium_unchanged']
    report['passed']=True;save();print(json.dumps(report))


if __name__=='__main__':main()
