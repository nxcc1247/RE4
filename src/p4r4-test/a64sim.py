"""A small AArch64 interpreter for testing patch code without the game.

It runs real machine code and stops on any instruction it does not model, so a
pass means every executed instruction was actually simulated. Native game
functions are replaced by Python stubs. It proves logic and register discipline,
not how the game behaves.
"""
import re, struct
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
M64 = (1 << 64) - 1
NAN_BOX = struct.Struct('<f')


def f2b(x):
    return NAN_BOX.pack(x)


def b2f(b):
    return NAN_BOX.unpack(b)[0]


class Sim:
    def __init__(self):
        self.x = [0] * 31
        self.sp = 0
        self.v = [bytearray(16) for _ in range(32)]
        self.mem = {}
        self.code = {}
        self.stubs = {}
        self.nzcv = (0, 0, 0, 0)
        self.executed = 0
        self.modelled = set()

    # memory
    def rd(self, a, n):
        return bytes(self.mem.get(a + i, 0) for i in range(n))

    def wr(self, a, data):
        for i, b in enumerate(data):
            self.mem[a + i] = b

    def rdf(self, a):
        return b2f(self.rd(a, 4))

    def wrf(self, a, *vals):
        for i, v in enumerate(vals):
            self.wr(a + i * 4, f2b(v))

    # registers
    def g(self, r):
        if r in ('xzr', 'wzr'):
            return 0
        if r == 'sp':
            return self.sp
        if r == 'x29' or r == 'x30' or r[0] == 'x':
            return self.x[int(r[1:])]
        if r[0] == 'w':
            return self.x[int(r[1:])] & 0xFFFFFFFF
        raise KeyError(r)

    def p(self, r, val):
        if r in ('xzr', 'wzr'):
            return
        if r == 'sp':
            self.sp = val & M64
        elif r[0] == 'x':
            self.x[int(r[1:])] = val & M64
        elif r[0] == 'w':
            self.x[int(r[1:])] = val & 0xFFFFFFFF
        else:
            raise KeyError(r)

    def cond(self, c):
        n, z, cc, v = self.nzcv
        return {'eq': z, 'ne': not z, 'lo': not cc, 'hs': cc, 'hi': cc and not z, 'ls': not cc or z,
                'lt': n != v, 'ge': n == v, 'gt': not z and n == v, 'le': z or n != v, 'al': True}[c]

    def cmp(self, a, b, bits):
        mask = (1 << bits) - 1
        r = (a - b) & mask
        sa, sb, sr = a >> (bits - 1) & 1, b >> (bits - 1) & 1, r >> (bits - 1) & 1
        self.nzcv = (sr, int(r == 0), int((a & mask) >= (b & mask)), int(sa != sb and sr != sa))

    @staticmethod
    def imm(t):
        return int(t.strip().lstrip('#'), 0)

    def addr(self, t):
        m = re.fullmatch(r'\[(\w+)(?:, #(-?\w+))?\](!?)', t)
        base, off, wb = m.group(1), int(m.group(2), 0) if m.group(2) else 0, m.group(3)
        a = self.g(base) + off
        return a, base if wb else None

    SIZE = {'x': 8, 'w': 4, 's': 4, 'd': 8, 'q': 16}

    def load(self, r, a):
        n = self.SIZE[r[0]]
        data = self.rd(a, n)
        if r[0] in 'xw':
            self.p(r, int.from_bytes(data, 'little'))
        else:
            self.v[int(r[1:])][:] = data.ljust(16, b'\0')

    def store(self, r, a):
        n = self.SIZE[r[0]]
        if r in ('xzr', 'wzr'):
            self.wr(a, bytes(n))
        elif r[0] in 'xw':
            self.wr(a, self.g(r).to_bytes(n, 'little'))
        else:
            self.wr(a, bytes(self.v[int(r[1:])][:n]))

    def lane(self, r, i):
        return b2f(bytes(self.v[r][i * 4:i * 4 + 4]))

    def setlane(self, r, i, val):
        self.v[r][i * 4:i * 4 + 4] = f2b(val)

    def run(self, pc, stop, limit=20000):
        """Run until pc == stop."""
        for _ in range(limit):
            if pc == stop:
                return
            if pc in self.stubs:
                self.stubs[pc](self)
                pc = self.x[30]
                continue
            if pc not in self.code:
                raise RuntimeError(f'jump to unmapped {pc:#x}')
            w = self.code[pc]
            ins = next(md.disasm(struct.pack('<I', w), pc), None)
            if ins is None:
                raise RuntimeError(f'undecodable {w:#x} at {pc:#x}')
            pc = self.step(ins.mnemonic, ins.op_str, pc)
            self.executed += 1
        raise RuntimeError('step limit')

    def step(self, op, s, pc):
        a = [x.strip() for x in re.split(r',\s*(?![^\[]*\])', s)] if s else []
        nxt = pc + 4
        self.modelled.add(op)
        if op in ('ldr', 'ldur', 'str', 'stur'):
            ad, wb = self.addr(a[1])
            post = self.imm(a[2]) if len(a) > 2 else 0
            (self.load if op[0] == 'l' else self.store)(a[0], ad)
            if wb:
                self.p(wb, ad)
            if post:
                self.sp += post
        elif op in ('ldp', 'stp'):
            ad, wb = self.addr(a[2])
            n = self.SIZE[a[0][0]]
            fn = self.load if op == 'ldp' else self.store
            fn(a[0], ad)
            fn(a[1], ad + n)
            if wb:
                self.p(wb, ad)
            if len(a) > 3:
                self.sp += self.imm(a[3])
        elif op in ('add', 'sub'):
            val = self.imm(a[2])
            if len(a) > 3:
                assert a[3] == 'lsl #12', a
                val <<= 12
            self.p(a[0], self.g(a[1]) + (val if op == 'add' else -val))
        elif op == 'and' and len(a) == 3 and a[2].startswith('#'):
            mask = 0xFFFFFFFFFFFFFFFF if a[0][0] == 'x' else 0xFFFFFFFF
            self.p(a[0], self.g(a[1]) & self.imm(a[2]) & mask)
        elif op == 'adrp':
            # adrp is relative: the code image holds module-relative words.
            self.p(a[0], (pc & ~0xFFF) + self.page_delta(pc))
        elif op == 'cmp':
            bits = 64 if a[0][0] == 'x' else 32
            rhs = self.g(a[1]) if a[1][0] in 'xw' else self.imm(a[1])
            if len(a) > 2:
                assert a[2] == 'lsl #12', a
                rhs <<= 12
            self.cmp(self.g(a[0]), rhs, bits)
        elif op in ('cbz', 'cbnz'):
            if (self.g(a[0]) == 0) == (op == 'cbz'):
                nxt = self.imm(a[1])
        elif op in ('tbz', 'tbnz'):
            if ((self.g(a[0]) >> self.imm(a[1])) & 1 == 0) == (op == 'tbz'):
                nxt = self.imm(a[2])
        elif op == 'b':
            nxt = self.imm(a[0])
        elif op == 'bl':
            self.x[30] = pc + 4
            nxt = self.imm(a[0])
        elif op == 'blr':
            self.x[30] = pc + 4
            nxt = self.g(a[0])
        elif op == 'br':
            nxt = self.g(a[0])
        elif op == 'ret':
            nxt = self.x[30]
        elif op.startswith('b.'):
            if self.cond(op[2:]):
                nxt = self.imm(a[0])
        elif op == 'mov':
            m = re.fullmatch(r'v(\d+)\.s\[(\d)\]', a[0])
            if m and a[1] == 'wzr':
                self.v[int(m.group(1))][int(m.group(2)) * 4:int(m.group(2)) * 4 + 4] = bytes(4)
            elif a[0][0] == 's':
                m = re.fullmatch(r'v(\d+)\.s\[(\d)\]', a[1])
                self.v[int(a[0][1:])][:] = bytes(self.v[int(m.group(1))][int(m.group(2)) * 4:int(m.group(2)) * 4 + 4]).ljust(16, b'\0')
            elif a[1][0] == '#':
                self.p(a[0], self.imm(a[1]))
            else:
                self.p(a[0], self.g(a[1]))
        elif op == 'fmov':
            self.v[int(a[0][1:])][:] = f2b(float(a[1].lstrip('#'))).ljust(16, b'\0')
        elif op in ('fadd', 'fsub', 'fmul', 'fdiv'):
            fn = {'fadd': lambda p, q: p + q, 'fsub': lambda p, q: p - q, 'fmul': lambda p, q: p * q,
                  'fdiv': lambda p, q: (p / q if q else float('nan'))}[op]
            if a[0].endswith('.4s'):
                d, n, m = (int(t[1:t.index('.')]) for t in a)
                out = [fn(self.lane(n, i), self.lane(m, i)) for i in range(4)]
                for i in range(4):
                    self.setlane(d, i, out[i])
            else:
                d, n, m = (int(t[1:]) for t in a)
                val = fn(self.lane(n, 0), self.lane(m, 0))
                self.v[d][:] = f2b(val).ljust(16, b'\0')
        elif op == 'fnmsub':
            d, n, m, ad = (int(t[1:]) for t in a)
            self.v[d][:] = f2b(self.lane(n, 0) * self.lane(m, 0) - self.lane(ad, 0)).ljust(16, b'\0')
        elif op == 'fmla':
            d, n = int(a[0][1:a[0].index('.')]), int(a[1][1:a[1].index('.')])
            m = re.fullmatch(r'v(\d+)\.s\[(\d)\]', a[2])
            e = self.lane(int(m.group(1)), int(m.group(2)))
            for i in range(4):
                self.setlane(d, i, self.lane(d, i) + self.lane(n, i) * e)
        elif op == 'faddp':
            if a[0].endswith('.4s'):
                d, n, m = (int(t[1:t.index('.')]) for t in a)
                p = [self.lane(n, 0) + self.lane(n, 1), self.lane(n, 2) + self.lane(n, 3),
                     self.lane(m, 0) + self.lane(m, 1), self.lane(m, 2) + self.lane(m, 3)]
                for i in range(4):
                    self.setlane(d, i, p[i])
            else:
                d, n = int(a[0][1:]), int(a[1][1:a[1].index('.')])
                self.v[d][:] = f2b(self.lane(n, 0) + self.lane(n, 1)).ljust(16, b'\0')
        else:
            raise RuntimeError(f'unmodelled instruction at {pc:#x}: {op} {s}')
        return nxt

    def page_delta(self, pc):
        raise RuntimeError('adrp needs a loader')
