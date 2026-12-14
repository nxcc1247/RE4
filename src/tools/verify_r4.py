"""Offline checks for an R4 build. Needs no game file and proves nothing about
how the game behaves: it checks the patch structure and runs the real sprint
machine code in a small interpreter against a table of input scenarios.

Usage: verify_r4.py <R3 dir> <R3 build dir> <R4 build dir>
"""
import json, math, re, struct, sys
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
import crm_build as cb

r3, b3, b4 = map(Path, sys.argv[1:4])
fails = []


def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  {detail}' if detail else ''))
    if not ok:
        fails.append(name)


def syms(build, mod):
    return json.loads((build / f'{mod}-symbols.json').read_text(encoding='utf-8'))


def code(build, mod):
    return (build / f'{mod}-code.bin').read_bytes()


md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
mods = cb.load_r3(r3)

# --- 1. patch structure ---
for name, m in mods.items():
    cave = cb.CAVES[name]
    new = cb.parse_ips(b4 / m['patch_file'])
    cave_new, rest_new = cb.split_cave(new, cave)
    _, rest_old = cb.split_cave(cb.parse_ips(r3 / m['patch_file']), cave)
    built = code(b4, name)
    check(f'{name}: IPS cave equals built code', cave_new[:len(built)] == built and not any(cave_new[len(built):]))
    check(f'{name}: records outside the cave identical to R3', sorted(rest_new) == sorted(rest_old), f'{len(rest_new)} records')
    check(f'{name}: fits in the cave', len(built) <= cave[1] - cave[0], f'{cave[1] - cave[0] - len(built)} bytes left')

old_main, new_main = syms(b3, 'main'), syms(b4, 'main')
moved = {k: (hex(v), hex(new_main.get(k, -1))) for k, v in old_main.items() if new_main.get(k) != v
         and k not in ('pitch_sdk_delta', 'rtld_resolver_sdk_delta', 'follow_bridge_rtld_delta')}
check('main: no R3 symbol moved, so hooks and islands stay valid', not moved, str(moved) if moved else '')


def word_diff(mod):
    a, b = code(b3, mod), code(b4, mod)
    return [(cb.CAVES[mod][0] + i) for i in range(0, min(len(a), len(b)), 4) if a[i:i + 4] != b[i:i + 4]]


diff_main = word_diff('main')
print('main changed words inside the R3 range:', [hex(x) for x in diff_main])
for x in diff_main:
    i = x - cb.MAIN
    for label, data in (('R3', code(b3, 'main')), ('R4', code(b4, 'main'))):
        for ins in md.disasm(data[i:i + 4], x):
            print(f'   {label} {x:#x}: {ins.mnemonic} {ins.op_str}')
check('main: only SDK delta immediates differ in the R3 range', len(diff_main) <= 4, str(len(diff_main)))
diff_rtld = word_diff('rtld')
print('rtld changed words:', [hex(x) for x in diff_rtld])
check('rtld: only the follow delta differs', len(diff_rtld) <= 2 and len(code(b3, 'rtld')) == len(code(b4, 'rtld')))

sub = code(b4, 'subsdk0')
us = syms(b4, 'subsdk0')
text = [f'{i.mnemonic} {i.op_str}' for i in md.disasm(sub[us['moving_speed_ready'] - cb.SUB - 12:us['moving_speed_ready'] - cb.SUB + 8], 0)]
print('moving_aim bonus:', text)
check('moving_aim: bonus reads the word after the stick pair', text[0].startswith('ldr w8, [x2, #8]') and text[2].startswith('fadd s3, s3, s3') and text[3].startswith('fmov s6'))
sdk = code(b4, 'sdk')
ss = syms(b4, 'sdk')
check('sdk: sdk_input entry unchanged', ss['sdk_input'] == cb.SDK + 516)
lits = {k: struct.unpack_from('<f', sdk, ss[k] - cb.SDK)[0] for k in ('input_turn_rate', 'input_forward_limit', 'input_mag2')}
print('sdk constants:', {k: round(v, 4) for k, v in lits.items()})
check('sdk: new turn constants', abs(lits['input_turn_rate'] - .35) < 1e-5 and abs(lits['input_forward_limit'] - 1.92) < 1e-5 and lits['input_mag2'] == 900)
call_at = [i for i in md.disasm(sdk[ss['sdk_input'] - cb.SDK:ss['sdk_input'] - cb.SDK + 0x70], ss['sdk_input'])]
blr = [i.address for i in call_at if i.mnemonic == 'blr']
check('sdk: helper call formed from x25 to sprint_r4', any(
    call_at[k].mnemonic == 'add' and call_at[k + 1].mnemonic == 'add' and call_at[k + 2].mnemonic == 'blr'
    and (int(call_at[k].op_str.split('#')[1].split(',')[0], 0) << 12) + int(call_at[k + 1].op_str.split('#')[1], 0) == new_main['sprint_r4']
    for k in range(len(call_at) - 2) if call_at[k].op_str.startswith('x16, x25, #')))


# --- 2. run the real sprint_r4 bytes ---
class Interp:
    PLAYER_PTR = 0x113B398
    STATE = 0xB2C740
    PAD = 0x900000
    PLAYER = 0x800000

    def __init__(self):
        self.mem = {}
        self.code = code(b4, 'main')
        self.entry = new_main['sprint_r4']
        self.keys = 0

    def w(self, addr, size, value):
        for i in range(size):
            self.mem[addr + i] = (value >> (8 * i)) & 0xFF

    def r(self, addr, size):
        return sum(self.mem.get(addr + i, 0) << (8 * i) for i in range(size))

    def frame(self, gate_ok, stick, l3_prev=False, l3_now=False, state=None, player=True):
        P = self.PLAYER if player else 0
        self.w(self.PLAYER_PTR, 8, P)
        if state is not None:
            self.w(self.PLAYER + 0x115, 3, state)  # move, phase, sub
        self.w(self.PAD, 4, stick[0] & 0xFFFFFFFF)
        self.w(self.PAD + 4, 4, stick[1] & 0xFFFFFFFF)
        self.w(self.PAD + 0x10, 4, 0x8000 if l3_prev else 0)
        self.w(self.PAD + 0x14, 4, 0x8000 if l3_now else 0)
        reg = {f'x{i}': 0xA5A50000 + i for i in range(31)}
        reg.update(x19=self.PAD, x20=P if gate_ok else 0, x22=self.STATE, x28=0x40000)  # B bit left set
        keep = {k: v for k, v in reg.items() if k not in ('x8', 'x9', 'x10', 'x28')}
        pc, n, z, c, v = self.entry, 0, 0, 0, 0
        for _ in range(64):
            ins = next(md.disasm(self.code[pc - cb.MAIN:pc - cb.MAIN + 4], pc))
            op, s = ins.mnemonic, ins.op_str
            a = [x.strip() for x in re.split(r',\s*(?![^\[]*\])', s)]
            get = lambda t: 0 if t in ('wzr', 'xzr') else (reg['x' + t[1:]] & (0xFFFFFFFF if t[0] == 'w' else (1 << 64) - 1))

            def put(t, val):
                if t in ('wzr', 'xzr'):
                    return
                reg['x' + t[1:]] = val & (0xFFFFFFFF if t[0] == 'w' else (1 << 64) - 1)
            imm = lambda t: int(t.lstrip('#'), 0)

            def ea(t):
                m = re.fullmatch(r'\[(\w+)(?:, #(-?\w+))?\]', t)
                return get(m.group(1)) + (int(m.group(2), 0) if m.group(2) else 0)
            nxt = pc + 4
            if op == 'ret':
                break
            elif op == 'ldr':
                put(a[0], self.r(ea(a[1]), 4 if a[0][0] == 'w' else 8))
            elif op == 'ubfx':
                put(a[0], (get(a[1]) >> imm(a[2])) & ((1 << imm(a[3])) - 1))
            elif op == 'ldp':
                base = ea(a[2])
                put(a[0], self.r(base, 4))
                put(a[1], self.r(base + 4, 4))
            elif op == 'str':
                self.w(ea(a[1]), 4 if a[0][0] == 'w' else 8, get(a[0]))
            elif op == 'bic':
                put(a[0], get(a[1]) & ~get(a[2]))
            elif op == 'mul':
                put(a[0], get(a[1]) * get(a[2]))
            elif op == 'madd':
                put(a[0], get(a[1]) * get(a[2]) + get(a[3]))
            elif op == 'sub':
                put(a[0], get(a[1]) - imm(a[2]))
            elif op == 'mov':
                put(a[0], imm(a[1]))
            elif op == 'orr':
                put(a[0], get(a[1]) | imm(a[2]))
            elif op == 'adrp':
                put(a[0], imm(a[1]))
            elif op == 'cmp':
                x, y = get(a[0]), imm(a[1])
                sx = x - (1 << 32) if x >> 31 else x
                r = sx - y
                n, z, v = int(r < 0), int(r == 0), 0
            elif op == 'cbz':
                if get(a[0]) == 0:
                    nxt = imm(a[1])
            elif op == 'tbz':
                if not (get(a[0]) >> imm(a[1])) & 1:
                    nxt = imm(a[2])
            elif op == 'b':
                nxt = imm(a[0])
            elif op == 'b.le':
                if z or n != v:
                    nxt = imm(a[0])
            elif op == 'b.eq':
                if z:
                    nxt = imm(a[0])
            else:
                raise RuntimeError(f'unhandled {op} {s}')
            pc = nxt
        else:
            raise RuntimeError('did not return')
        changed = [k for k, val in keep.items() if reg[k] != val]
        assert not changed, changed
        assert reg['x28'] & 0x40000, 'B bit must be preserved'
        return bool(reg['x28'] & 0x40)

    @property
    def want(self):
        return self.r(self.STATE + 0xB8, 4)


PUSH, CENTER, SMALL = (0, 63), (0, 0), (10, 10)
RELOAD, WALK = 0x0406, 0x0000


def scenario(name, steps, expect):
    it = Interp()
    got = []
    for st in steps:
        got.append(it.frame(**st))
    check('sprint: ' + name, got == expect, '' if got == expect else f'got {got}')
    return it


f = lambda stick=PUSH, l3=False, prev=False, gate=True, state=WALK, player=True: dict(
    gate_ok=gate, stick=stick, l3_now=l3, l3_prev=prev, state=state, player=player)
L3 = [f(l3=True), f(l3=True, prev=True)]

scenario('idle stays off', [f(CENTER)] * 3, [False] * 3)
scenario('pushing without L3 does not sprint', [f()] * 3, [False] * 3)
scenario('L3 while pushed starts and latches', L3 + [f()] * 40, [True] * 42)
scenario('holding L3 does not re-arm after sprint ended',
         L3 + [f(CENTER, l3=True, prev=True)] * 9 + [f(l3=True, prev=True)] * 2, [True] * 2 + [False] * 11)
scenario('B / refused reload leaves sprint on (B bit set every frame, state normal)', L3 + [f()] * 5, [True] * 7)
scenario('real reload: off during it, resumes after without L3',
         L3 + [f(gate=False, state=RELOAD)] * 45 + [f()] * 3, [True] * 2 + [False] * 45 + [True] * 3)
scenario('reload substates 1..3 also keep intent',
         L3 + [f(gate=False, state=RELOAD | (s << 16)) for s in (1, 2, 3)] + [f()], [True] * 2 + [False] * 3 + [True])
it = Interp()
for st in L3 + [f(gate=False, state=RELOAD)]:
    it.frame(**st)
check('sprint: intent word is non-zero during reload, which enables the speed bonus', it.want == 8, str(it.want))
scenario('flick through center for 7 frames keeps sprint', L3 + [f(CENTER)] * 7 + [f()], [True] * 2 + [False] * 7 + [True])
scenario('center for 8 frames ends sprint', L3 + [f(CENTER)] * 8 + [f()], [True] * 2 + [False] * 9)
scenario('below deadzone counts as center', L3 + [f(SMALL)] * 8 + [f()], [True] * 2 + [False] * 9)
scenario('L3 first, stick within 7 frames', [f(CENTER, l3=True)] + [f(CENTER, l3=True, prev=True)] * 6 + [f()], [False] * 7 + [True])
scenario('L3 first, stick too late', [f(CENTER, l3=True)] + [f(CENTER, l3=True, prev=True)] * 8 + [f()], [False] * 10)
scenario('aim cancels and does not resume', L3 + [f(gate=False, state=0x0106)] * 5 + [f()] * 2, [True] * 2 + [False] * 7)
scenario('menu or event cancels', L3 + [f(gate=False, state=0x0000)] + [f()] * 2, [True] * 2 + [False] * 3)
scenario('null player cancels', L3 + [f(gate=False, player=False)] + [f()] * 2, [True] * 2 + [False] * 3)
scenario('L3 during reload is ignored', [f(gate=False, state=RELOAD, l3=True)] + [f()] * 2, [False] * 3)


# --- 3. turn feel, same maths as input-sdk.S, 30 fps assumed (dt = 1) ---
def turn(start, k, rate, limit):
    yaw, target, still, aligned = 0.0, start, 0, None
    for frame in range(1, 120):
        diff = math.atan2(math.sin(target - yaw), math.cos(target - yaw))
        step = max(-rate, min(rate, diff * k))
        forward = abs(diff - step) < limit
        if not forward:
            still = frame
        yaw += step
        if aligned is None and abs(math.atan2(math.sin(target - yaw), math.cos(target - yaw))) < math.radians(5):
            aligned = frame
    return still, aligned


print('turn model (frames at 30 fps): angle, R3 standstill/aligned -> R4 standstill/aligned')
for deg in (45, 90, 135, 179):
    a, b = turn(math.radians(deg), .25, .2, 1.22), turn(math.radians(deg), .375, .35, 1.92)
    print(f'  {deg:3} deg  {a[0]:2}/{a[1]:2}  ->  {b[0]:2}/{b[1]:2}')

print('\nRESULT', 'FAIL ' + str(fails) if fails else 'ALL PASS')
sys.exit(1 if fails else 0)
