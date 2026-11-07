"""Minimal GDB remote-protocol client for Eden's gdbstub (no gdb install needed).

Eden: Configure > General > Debug > Enable GDB stub (port 6543). With it on, a booted game
waits for a debugger; connect, then continue.

Library use:
    g = Gdb(); g.connect()
    print(g.monitor('get info'))          # process + module bases
    g.cont(); ...; g.interrupt()
    regs = g.regs(); data = g.read(addr, n); g.write(addr, b'..')
    g.break_at(addr); stop = g.cont_wait(timeout)

CLI:
    py edengdb.py info                    # connect, print monitor info, leave the game running
    py edengdb.py read <addr> <len>       # interrupt, read, continue
    py edengdb.py hit <addr> [timeout]    # break once at addr, print registers, continue
"""
import binascii, re, socket, struct, sys, time


class Gdb:
    def __init__(self, host='127.0.0.1', port=6543):
        self.host, self.port, self.sock, self.ack = host, port, None, True
        self.buf = b''

    # ---- transport ----
    def connect(self, timeout=30):
        end = time.time() + timeout
        while True:
            try:
                self.sock = socket.create_connection((self.host, self.port), timeout=5)
                break
            except OSError:
                if time.time() > end:
                    raise
                time.sleep(0.5)
        self.sock.settimeout(10)
        self.cmd('qSupported:multiprocess+;swbreak+;hwbreak+;vContSupported+')
        if self.cmd('QStartNoAckMode') == 'OK':
            self.ack = False
        return self.cmd('?')

    def close(self):
        if self.sock:
            self.sock.close()
            self.sock = None

    def _recv(self, timeout=None):
        if timeout is not None:
            self.sock.settimeout(timeout)
        chunk = self.sock.recv(65536)
        if not chunk:
            raise ConnectionError('gdbstub closed the connection')
        self.buf += chunk

    def _packet(self, timeout=None):
        """Read one $...#xx packet, skipping acks; returns the decoded payload."""
        while True:
            self.buf = self.buf.lstrip(b'+-')
            m = re.match(rb'\$(.*?)#([0-9a-fA-F]{2})', self.buf, re.S)
            if m:
                self.buf = self.buf[m.end():]
                if self.ack:
                    self.sock.sendall(b'+')
                return self._unescape(m.group(1)).decode('latin-1')
            self._recv(timeout)

    @staticmethod
    def _unescape(data):
        out, i = bytearray(), 0
        while i < len(data):
            c = data[i]
            if c == 0x7D:
                out.append(data[i + 1] ^ 0x20)
                i += 2
            elif c == 0x2A and out:            # run-length: X*N
                n = data[i + 1] - 29
                out += bytes([out[-1]]) * n
                i += 2
            else:
                out.append(c)
                i += 1
        return bytes(out)

    def send(self, payload):
        body = payload.encode('latin-1')
        pkt = b'$' + body + b'#' + b'%02x' % (sum(body) & 0xFF)
        self.sock.sendall(pkt)

    def cmd(self, payload, timeout=10):
        self.send(payload)
        return self._packet(timeout)

    # ---- queries ----
    def monitor(self, text):
        self.send('qRcmd,' + binascii.hexlify(text.encode()).decode())
        out = []
        while True:
            r = self._packet(10)
            if r.startswith('O') and r != 'OK':
                out.append(binascii.unhexlify(r[1:]).decode('utf-8', 'replace'))
                continue
            if r not in ('OK', ''):
                try:
                    out.append(binascii.unhexlify(r).decode('utf-8', 'replace'))
                except (binascii.Error, ValueError):
                    out.append(r)
            return ''.join(out)

    def modules(self):
        """Parse 'get info' into {name: base}."""
        text = self.monitor('get info')
        mods = {}
        for line in text.splitlines():
            m = re.search(r'(0x[0-9a-fA-F]+)\s*-\s*0x[0-9a-fA-F]+\s+(\S+)', line)
            if m:
                mods[m.group(2)] = int(m.group(1), 16)
        return mods, text

    def regs(self):
        raw = binascii.unhexlify(self.cmd('g'))
        x = list(struct.unpack_from('<31Q', raw, 0))
        sp, pc = struct.unpack_from('<QQ', raw, 31 * 8)
        cpsr = struct.unpack_from('<I', raw, 33 * 8)[0]
        r = {f'x{i}': v for i, v in enumerate(x)}
        r.update(sp=sp, pc=pc, cpsr=cpsr)
        vbase = 33 * 8 + 4
        for i in range(32):
            if vbase + (i + 1) * 16 <= len(raw):
                r[f'v{i}'] = raw[vbase + i * 16: vbase + (i + 1) * 16]
        return r

    def read(self, addr, n):
        out = b''
        while n:
            k = min(n, 0x800)
            r = self.cmd(f'm{addr:x},{k:x}')
            if r.startswith('E'):
                raise IOError(f'read {addr:#x}: {r}')
            out += binascii.unhexlify(r)
            addr, n = addr + k, n - k
        return out

    def write(self, addr, data):
        r = self.cmd(f'M{addr:x},{len(data):x}:{binascii.hexlify(data).decode()}')
        if r != 'OK':
            raise IOError(f'write {addr:#x}: {r}')

    def break_at(self, addr):
        r = self.cmd(f'Z0,{addr:x},4')
        if r != 'OK':
            raise IOError(f'breakpoint {addr:#x}: {r}')

    def clear(self, addr):
        self.cmd(f'z0,{addr:x},4')

    # ---- execution ----
    def cont(self):
        self.send('vCont;c')

    def detach(self):
        """Leave the game running without a debugger. Always end a session with this."""
        try:
            return self.cmd('D', 5)
        finally:
            self.close()

    def cont_wait(self, timeout=60):
        """Continue and wait for a stop reply; returns it, or None on timeout (game left running)."""
        self.send('vCont;c')
        try:
            return self._packet(timeout)
        except socket.timeout:
            return None

    def interrupt(self, timeout=10):
        self.sock.sendall(b'\x03')
        return self._packet(timeout)

    def step(self):
        return self.cmd('s', 10)


def fmt_regs(r, names=('pc', 'sp', 'x0', 'x1', 'x2', 'x8', 'x19', 'x20', 'x21', 'x22', 'x30')):
    return '  '.join(f'{k}={r[k]:#x}' for k in names)


if __name__ == '__main__':
    g = Gdb()
    print('stop reason:', g.connect())
    act = sys.argv[1] if len(sys.argv) > 1 else 'info'
    if act == 'info':
        mods, text = g.modules()
        print(text)
        g.cont()
    elif act == 'read':
        addr, n = int(sys.argv[2], 0), int(sys.argv[3], 0)
        print(g.read(addr, n).hex())
        g.cont()
    elif act == 'hit':
        addr = int(sys.argv[2], 0)
        g.break_at(addr)
        stop = g.cont_wait(float(sys.argv[3]) if len(sys.argv) > 3 else 60)
        if stop is None:
            print('no hit before timeout')
            g.interrupt()
        else:
            print('stop:', stop)
            print(fmt_regs(g.regs()))
        g.clear(addr)
        g.cont()
    g.close()
