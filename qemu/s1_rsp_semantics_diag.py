"""Generic bounded RSP stop-packet reader for owned synthetic test VMs.

Extracted from the research diagnostic; its local main/paths are not published.
"""
import select
import time

class StopRunner:
    """Resume via RSP and consume its actual stop packet; never query '?'."""
    def __init__(self, emu, pump=lambda: None, record=lambda event: None):
        self.emu, self.pump, self.record = emu, pump, record
        self.last_stop = None

    def run(self, command='vCont;c', timeout=5):
        rsp = self.emu.rsp
        payload = command.encode('ascii')
        rsp.sock.sendall(b'$' + payload + b'#' + f'{sum(payload)%256:02x}'.encode())
        self.record({'sent': command})
        end = time.monotonic() + timeout
        timed_out = False
        while True:
            self.pump()
            remaining = end - time.monotonic()
            if remaining <= 0 and not timed_out:
                timed_out = True
                self.emu.qmp.cmd('stop')
                end = time.monotonic() + 2
                continue
            if remaining <= 0:
                raise TimeoutError(f'No RSP stop after {command}; QMP stop also silent')
            start = rsp.buf.find(b'$')
            finish = rsp.buf.find(b'#', start+1) if start >= 0 else -1
            if start < 0 or finish < 0 or len(rsp.buf) < finish+3:
                if start < 0:
                    rsp.buf.clear()  # A bare ACK is not a complete stop packet.
                if select.select([rsp.sock], [], [], min(.01, remaining))[0]:
                    chunk = rsp.sock.recv(65536)
                    if not chunk:
                        raise RuntimeError('RSP closed during execution')
                    rsp.buf.extend(chunk)
                continue
            reply = rsp._packet().decode('ascii')
            self.record({'received': reply})
            if reply.startswith('O') and reply != 'OK':
                rsp.console.extend(bytes.fromhex(reply[1:]))
                continue
            if reply.startswith(('T', 'S', 'W', 'X')):
                self.last_stop = reply
                if timed_out:
                    raise TimeoutError(f'{command} timed out; stopped with {reply}')
                return reply
            raise RuntimeError(f'Unexpected RSP execution reply: {reply!r}')

