#!/usr/bin/env python3
"""极简 QEMU ARM32 探针（Windows / TCP 版，stdlib only）。

来源：移植自 s5-emulator/probe/qemu_arm.py 的 Unix-socket 版，改成 127.0.0.1 上的
QMP + GDB RSP 双端口，便于在 MSYS/Git-Bash 下使用。

寄存器号：r0..r15 = 0..15，CPSR = 25。
"""
import json
import re
import socket
import subprocess
import time
from pathlib import Path


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _connect(port, process, timeout=10.0):
    deadline = time.monotonic() + timeout
    while True:
        try:
            sock = socket.create_connection(("127.0.0.1", port), timeout=1.0)
            return sock
        except OSError:
            if process.poll() is not None:
                raise RuntimeError("QEMU 启动期就退出了")
            if time.monotonic() >= deadline:
                raise TimeoutError("连接 127.0.0.1:%d 超时" % port)
            time.sleep(0.05)


class QMP:
    def __init__(self, sock, timeout=10.0):
        self.sock, self.timeout, self.buf, self.seq = sock, timeout, bytearray(), 0
        self.sock.settimeout(timeout)
        if "QMP" not in self._msg():
            raise RuntimeError("QMP greeting 异常")
        self.cmd("qmp_capabilities")

    def _msg(self):
        while b"\n" not in self.buf:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise RuntimeError("QMP 连接被关闭")
            self.buf.extend(chunk)
        line, _, rest = self.buf.partition(b"\n")
        self.buf = bytearray(rest)
        return json.loads(line)

    def cmd(self, name, args=None):
        self.seq += 1
        msg = {"execute": name, "id": self.seq}
        if args is not None:
            msg["arguments"] = args
        self.sock.sendall(json.dumps(msg).encode() + b"\n")
        while True:
            r = self._msg()
            if r.get("id") != self.seq:
                continue
            if "error" in r:
                raise RuntimeError("QMP error: %s" % r["error"])
            return r["return"]

    def hmp(self, line):
        return self.cmd("human-monitor-command", {"command-line": line})

    def close(self):
        self.sock.close()


class RSP:
    def __init__(self, sock, timeout=10.0):
        self.sock, self.timeout, self.buf = sock, timeout, bytearray()
        self.sock.settimeout(timeout)
        self.console = bytearray()
        # 实测：QEMU 9.2 的 gdbstub 收到每包后的 "+" 应答会额外引入约 42ms
        # 的主循环延迟（30 个 1KB 包：带 ACK 1.27s，不带 0.006s）。QEMU 不要求
        # 客户端回 ACK，因此默认关闭；需要时设 send_ack = True。
        self.send_ack = False
        feats = self.req("qSupported:xmlRegisters=arm")
        m = re.search(r"PacketSize=([0-9a-fA-F]+)", feats)
        self.packet_size = int(m.group(1), 16) if m else 4096
        self.req("Hg0")
        self.req("Hc0")
        self.req("?")

    def _byte(self):
        if not self.buf:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise RuntimeError("RSP 连接被关闭")
            self.buf.extend(chunk)
        b = self.buf[0]
        del self.buf[0]
        return b

    def _packet(self):
        while True:
            if self._byte() == ord("$"):
                break
        wire = bytearray()
        while True:
            b = self._byte()
            if b == ord("#"):
                break
            wire.append(b)
        chk = bytes((self._byte(), self._byte()))
        if sum(wire) % 256 != int(chk, 16):
            self.sock.sendall(b"-")
            raise RuntimeError("RSP 校验和错误")
        if self.send_ack:
            self.sock.sendall(b"+")
        out, i = bytearray(), 0
        while i < len(wire):
            b = wire[i]
            if b == ord("}"):
                i += 1
                out.append(wire[i] ^ 0x20)
            elif b == ord("*"):
                i += 1
                out.extend(bytes((out[-1],)) * (wire[i] - 29))
            else:
                out.append(b)
            i += 1
        return bytes(out)

    def req(self, command):
        # QEMU 9.2 的 gdbstub 只宣告 PacketSize=1000；超长 M 包会让它
        # 一直等后续字节（表现为 RSP 挂死）。按协商尺寸自动切分。
        if command.startswith("M") and len(command) > self.packet_size - 16:
            return self._mem_write(command)
        return self._req_raw(command)

    def _mem_write(self, command):
        head, _, hexdata = command.partition(":")
        addr_s, len_s = head[1:].split(",")
        addr, total = int(addr_s, 16), int(len_s, 16)
        step = max(64, (self.packet_size - 32) // 2)
        done = 0
        while done < total:
            n = min(step, total - done)
            chunk = hexdata[done * 2:(done + n) * 2]
            if len(chunk) < n * 2:
                chunk += "0" * (n * 2 - len(chunk))
            reply = self._req_raw("M%x,%x:%s" % (addr + done, n, chunk))
            if reply != "OK":
                raise RuntimeError("GDB RSP memory write failed: " + reply)
            done += n
        return "OK"

    def _req_raw(self, command):
        payload = command.encode("ascii")
        self.sock.sendall(b"$" + payload + b"#" + ("%02x" % (sum(payload) % 256)).encode())
        while True:
            reply = self._packet()
            if reply.startswith(b"O") and reply != b"OK":
                self.console.extend(bytes.fromhex(reply[1:].decode()))
                continue
            if re.fullmatch(rb"E[0-9a-fA-F]{2}.*", reply):
                raise RuntimeError("GDB RSP error: " + reply.decode())
            return reply.decode()

    def close(self):
        self.sock.close()


class QemuArm:
    REG = {"sp": 13, "lr": 14, "pc": 15, "cpsr": 25}

    def __init__(self, qemu, outdir, machine="none", ram="512M", smp=1, cpu="cortex-a7",
                 loads=(), extra=(), log_mask=None, serial=None):
        self.qemu = Path(qemu)
        self.outdir = Path(outdir)
        self.machine, self.ram, self.smp, self.cpu = machine, ram, smp, cpu
        self.loads = [(Path(p), a) for p, a in loads]
        self.extra, self.log_mask = list(extra), log_mask
        self.serial = serial
        self.proc = self.qmp = self.rsp = None

    def __enter__(self):
        self.outdir.mkdir(parents=True, exist_ok=True)
        qport, gport = _free_port(), _free_port()
        cmd = [str(self.qemu), "-M", self.machine, "-cpu", self.cpu, "-m", self.ram,
               "-S", "-accel", "tcg,thread=single", "-display", "none",
               "-monitor", "none", "-no-user-config", "-nodefaults",
               "-qmp", "tcp:127.0.0.1:%d,server=on,wait=off" % qport,
               "-gdb", "tcp:127.0.0.1:%d,server=on,wait=off" % gport]
        if self.smp != 1:
            cmd += ["-smp", str(self.smp)]
        if self.serial:
            cmd += ["-serial", str(self.serial)]
        else:
            cmd += ["-serial", "none"]
        if self.log_mask:
            cmd += ["-d", self.log_mask, "-D", str(self.outdir / "qemu-trace.log")]
        for path, addr in self.loads:
            cmd += ["-device", "loader,file=%s,addr=0x%x,force-raw=on" % (str(path), addr)]
        cmd += self.extra
        (self.outdir / "cmdline.txt").write_text(" ".join(cmd), encoding="utf-8")
        self.stderr = (self.outdir / "qemu-stderr.log").open("wb")
        self.proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, stderr=self.stderr)
        try:
            self.qmp = QMP(_connect(qport, self.proc))
            self.rsp = RSP(_connect(gport, self.proc))
        except BaseException:
            # __exit__ is not invoked when a context manager's __enter__ fails.
            self.__exit__()
            if self.proc and self.proc.poll() is None:
                self.proc.kill()
            if self.proc:
                self.proc.wait(timeout=5)
            raise
        return self

    def pause(self, timeout=1.0):
        """确保 guest 真正停下（QMP stop 是异步的，直接读内存会超时）。"""
        self.qmp.cmd("stop")
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                st = self.qmp.hmp("info status")
            except Exception:
                time.sleep(0.002); continue
            if "paused" in st.lower():
                return True
            time.sleep(0.002)
        return False

    def resume(self):
        self.qmp.cmd("cont")

    def __exit__(self, *exc):
        try:
            if self.qmp:
                try:
                    self.qmp.cmd("quit")
                except Exception:
                    pass
            if self.proc and self.proc.poll() is None:
                self.proc.kill()
            if self.rsp:
                (self.outdir / "gdb-console.log").write_bytes(bytes(self.rsp.console))
                self.rsp.close()
            if self.qmp:
                self.qmp.close()
            self.stderr.close()
        except Exception:
            pass

    def _regno(self, reg):
        if isinstance(reg, int):
            return reg
        if reg in self.REG:
            return self.REG[reg]
        if re.fullmatch(r"r\d{1,2}", reg):
            return int(reg[1:])
        raise ValueError("未知寄存器 " + str(reg))

    def read_reg(self, reg):
        v = bytes.fromhex(self.rsp.req("p%x" % self._regno(reg)))
        return int.from_bytes(v, "little")

    def write_reg(self, reg, value):
        ok = self.rsp.req("P%x=%s" % (self._regno(reg), value.to_bytes(4, "little").hex()))
        if ok != "OK":
            raise RuntimeError("寄存器写入被拒：" + ok)

    def write_mem(self, addr, data):
        for i in range(0, len(data), 256):
            chunk = data[i:i + 256]
            self.rsp.req("M%x,%x:%s" % (addr + i, len(chunk), chunk.hex()))

    def read_mem(self, addr, size):
        out = bytearray()
        while len(out) < size:
            n = min(256, size - len(out))
            out += bytes.fromhex(self.rsp.req("m%x,%x" % (addr + len(out), n)))
        return bytes(out)

    def bp(self, addr, kind=2):
        return self.rsp.req("Z0,%x,%x" % (addr, kind))

    def watch(self, addr, length=1, kind=2):
        """Z2: 写观察点(kind=2)；Z3: 读；Z4: 访问。"""
        return self.rsp.req("Z%d,%x,%x" % (kind, addr, length))

    def unwatch(self, addr, length=1, kind=2):
        return self.rsp.req("z%d,%x,%x" % (kind, addr, length))

    def select_thread(self, n=0):
        """选中某个 CPU。注意 QEMU 的线程号是 1-based：CPU0 -> Hg1, CPU1 -> Hg2 …

        直接用 Hg0 会被当成"任意线程"，读到的往往是 CPU0 的值，多核下必须显式指定。
        """
        return self.rsp.req("Hg%d" % (n + 1))

    def cont(self):
        return self.rsp.req("c")

    def cont_all(self, ncpu=4):
        """继续所有 vCPU（裸 `c` 只继续当前选中的核）。返回首个停止回应。"""
        spec = ";".join("c:%d" % (i + 1) for i in range(ncpu))
        return self.rsp.req("vCont;" + spec)

    def step(self):
        return self.rsp.req("s")

    def interrupt(self):
        self.rsp.sock.sendall(b"\x03")
        return self.rsp._packet().decode()

    def regs(self):
        return {k: self.read_reg(k) for k in
                ("r0", "r1", "r2", "r3", "r4", "r5", "r6", "r7", "r8", "r9", "r10",
                 "r11", "r12", "sp", "lr", "pc", "cpsr")}

    def hmp(self, line):
        return self.qmp.hmp(line)
