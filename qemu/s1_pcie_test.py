"""Actual ARM PCIe bus/config probe; no camera firmware or NAND loaded."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent)]
from qarm import QemuArm
from s1_rsp_semantics_diag import StopRunner

SETUP='''.syntax unified
.cpu cortex-a7
.arm
.text
.global _start, done
_start:
 ldr r0, =0x19000
 mcr p15, 0, r0, c12, c0, 0
 ldr r0, =0x10000
 mov r1, #0
 mcrr p15, 0, r0, r1, c2
 mov r0, #0xff
 mcr p15, 0, r0, c10, c2, 0
 ldr r0, =0x80000000
 mcr p15, 0, r0, c2, c0, 2
 dsb sy
 mrc p15, 0, r0, c1, c0, 0
 orr r0, r0, #1
 mcr p15, 0, r0, c1, c0, 0
 isb sy
 ldr r4, =0x18000
'''


def store(address,value):
    return f' ldr r0, ={address:#x}\n ldr r1, ={value:#x}\n str r1, [r0]\n'


def sample(address,offset):
    return f' ldr r0, ={address:#x}\n ldr r1, [r0]\n str r1, [r4, #{offset}]\n'


def program(before_linkoff=''):
    s=SETUP
    # Root DBI is original PA7c1c0000; configure bus0→bus1.
    s+=sample(0x7c1c0000,0)+sample(0x7c30c464,16)+store(0x7c1c0018,0x00010100)
    s+=store(0x7c30c47c,0x41)
    s+=' ldr r2, =0x10000\n1:\n subs r2, r2, #1\n bne 1b\n'
    # A CFG0 iATU window above4GiB. LPAE VA c0000000 maps PA400000000.
    for offset,value in [(0x900,0),(0x904,4),(0x90c,0),(0x910,4),
                         (0x914,0xffff),(0x918,0x01000000),(0x91c,0),(0x908,0x80000000)]:
        s+=store(0x7c1c0000+offset,value)
    s+=sample(0xc0000000,4)+sample(0xc0000008,8)
    # Existing native high RAM is outside CFG. An ARM RAM store must not
    # become a PCI command write through an oversized outbound viewport.
    s+=store(0xe0000004,0xa5a50006)+sample(0xe0000004,32)
    s+=sample(0xc0000004,24)
    s+=' ldr r0, =0xc0020004\n mov r1, #6\n.global outside_store\noutside_store:\n str r1, [r0]\n'
    s+=sample(0xc0000004,28)
    s+=before_linkoff
    s+=sample(0x7c30c464,12)+store(0x7c30c47c,0x40)+sample(0x7c30c464,20)
    s+='''done:
 b done
.global abort_handler
abort_handler:
 ldr r0, =0x18000
 mov r1, #1
 str r1, [r0, #36]
 sub r1, lr, #8
 str r1, [r0, #40]
 subs pc, lr, #4
'''
    return s


def page_tables():
    root=bytearray(0x1000)
    tables=bytearray(4*0x1000)
    for group in range(4):
        struct.pack_into('<Q',root,group*8,0x11000+group*0x1000+3)
        for n in range(512):
            pa=(group*512+n)*0x200000
            attributes=0x401
            if 0x70000000<=pa<0x80000000:attributes|=4
            if group==3 and n<16:
                pa=0x400000000+n*0x200000
                attributes|=4
            if group==3 and n==256:
                pa=0x1f0000000
            struct.pack_into('<Q',tables,(group*512+n)*8,pa|attributes)
    return root+tables


def compile_probe(out, assembly):
    source=out/'probe.S';obj=out/'probe.o';binary=out/'probe.bin';tables=out/'tables.bin'
    source.write_text(assembly);tables.write_bytes(page_tables())
    subprocess.run(['arm-none-eabi-as','-o',str(obj),str(source)],check=True)
    subprocess.run(['arm-none-eabi-objcopy','-O','binary',str(obj),str(binary)],check=True)
    syms=subprocess.check_output(['arm-none-eabi-nm','-n',str(obj)],text=True)
    symbols={l.split()[-1]:int(l.split()[0],16) for l in syms.splitlines() if len(l.split())==3}
    vectors=bytearray(64)
    struct.pack_into('<I',vectors,16,0xe59ff018)
    struct.pack_into('<I',vectors,48,symbols['abort_handler'])
    vector_file=out/'abort-vectors.bin';vector_file.write_bytes(vectors)
    return binary,tables,vector_file,symbols


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--qemu',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args();args.qemu=args.qemu.resolve();out=args.out.resolve();out.mkdir(exist_ok=False)
    for key in list(os.environ):
        if key.startswith('S1_'):del os.environ[key]
    os.environ['S1_PCIE']='1'
    binary,tables,vector_file,symbols=compile_probe(out,program())
    done=symbols['done']
    report=dict(scope='synthetic actual ARM PCIe config, no original firmware/media',
                qemu_sha256=hashlib.sha256(args.qemu.read_bytes()).hexdigest(),passed=False,
                test_source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                physical_flash_safety_verified=False,cases=[])
    def save():(out/'report.json').write_text(json.dumps(report,indent=2))
    save()
    for endpoint in [False,True]:
        case=dict(endpoint_present=endpoint,passed=False);report['cases'].append(case);save()
        extra=[]
        if endpoint:
            disk=out/'synthetic-nvme.raw'
            with disk.open('xb') as f:f.truncate(64*1024*1024)
            extra=['-drive',f'file={disk},format=raw,if=none,id=s1test',
                   '-device','nvme,drive=s1test,serial=s1-synthetic-test,bus=dw-pcie,addr=0']
        with QemuArm(str(args.qemu),out/f'vm-{int(endpoint)}',machine='s1-rtos',smp=1,
                     loads=[(binary,0),(tables,0x10000),(vector_file,0x19000)],extra=extra) as emu:
            case['pci_topology']=emu.qmp.cmd('query-pci');save()
            assert case['pci_topology'], 'S1_PCIE requested but actual PCI host is absent'
            assert emu.bp(done,4)=='OK'
            runner=StopRunner(emu);runner.run('vCont;c:1',10)
            assert emu.regs()['pc']==done,emu.regs()
            data=emu.read_mem(0x18000,44)
            root_id,endpoint_id,endpoint_class,link,initial,disabled,before,after,ram,aborted,fault=struct.unpack('<11I',data)
            case.update(root_id=hex(root_id),endpoint_id=hex(endpoint_id),endpoint_class=hex(endpoint_class),
                        link_status=hex(link),initial_link_status=hex(initial),disabled_link_status=hex(disabled),
                        endpoint_command_before=hex(before),endpoint_command_after_oob=hex(after),
                        unrelated_high_ram_store_readback=hex(ram),outside_access_aborted=aborted,
                        fault_instruction=hex(fault))
            save()
            assert initial&0x100==0 and disabled&0x100==0,case
            assert bool(link&0x100)==endpoint,case
            assert root_id&0xffff==0x16c3,case
            if endpoint:
                assert endpoint_id!=0xffffffff and endpoint_class>>8==0x010802,case
                assert before==after, 'out-of-window ARM store aliased PCI config: '+repr(case)
            else:assert endpoint_id==0xffffffff,case
            assert ram==0xa5a50006, 'PCI window swallowed unrelated high RAM store: '+repr(case)
            assert aborted in (0,1) and (not aborted or fault==symbols['outside_store']),case
            case['passed']=True;save()
    report['passed']=True;save();print(json.dumps(report))


if __name__=='__main__':main()
