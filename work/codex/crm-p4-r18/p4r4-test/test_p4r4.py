"""Offline checks for P4R4 on the real 1.0.2 modules: the wall path now runs
main hook exit -> subsdk1 entry (real machine code) -> subsdk0 -> sdk -> native.

The module's C telemetry function is a stub that checks its arguments; the aim gate and
the ray cast are stubs; the native matrix function runs from the game dump.
Usage: test_p4r4.py <P4R3 dir> <P4R4 dir> <module elf>
"""
import json, struct, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'tools'))
import a64sim
import elf2nso
import patchdiff as pd

base_dir, new_dir, elf_path = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
meta = json.loads(next(new_dir.glob('p4r*-build.json')).read_text(encoding='utf-8'))
BUILD_ID = sys.argv[4].encode() if len(sys.argv) > 4 else b'CRM-SUBSDK1-V1'
fails = []


def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  {detail}' if detail and not ok else ''))
    if not ok:
        fails.append(name)


origs = {m: pd.flat(m) for m in pd.MODULES}
bases = {m: pd.apply(m, base_dir) for m in pd.MODULES}
imgs = {m: pd.apply(m, new_dir) for m in pd.MODULES}

# ---- 1. structure ----
TAIL = int(meta['main_tail']['at'], 16)
for m in pd.MODULES:
    changed = {i for s, e in pd.diff_ranges(bases[m], imgs[m], gap=0) for i in range(s, e)}
    allowed = set(range(TAIL, TAIL + meta['main_tail']['bytes'])) if m == 'main' else set()
    if m == 'main' and 'display_hook' in meta:
        for at in meta['display_hook']['at']:
            allowed |= set(range(int(at, 16), int(at, 16) + 4))
    check(f'{m}: only the hook exits differ from P4R3', changed <= allowed, str(sorted(changed - allowed)[:6]))
elf = elf_path.read_bytes()
loads, _ = elf2nso.load_segments(elf)
mod_text = loads[0][2]
check('packaged subsdk1 is the built module', (new_dir / 'subsdk1').read_bytes() == elf2nso.pack(elf_path, BUILD_ID))
check('module magic at +0x30', struct.unpack_from('<I', mod_text, 0x30)[0] == int(meta['magic']['value'], 16))


def symbols(b):
    shoff, = struct.unpack_from('<Q', b, 0x28)
    shentsize, shnum = struct.unpack_from('<HH', b, 0x3A)
    secs = [struct.unpack_from('<IIQQQQIIQQ', b, shoff + i * shentsize) for i in range(shnum)]
    out = {}
    for s in secs:
        if s[1] == 2:
            strs = secs[s[6]]
            for k in range(s[5] // 24):
                n, info, oth, shn, val, sz = struct.unpack_from('<IBBHQQ', b, s[4] + k * 24)
                out[b[strs[4] + n: b.index(b'\0', strs[4] + n)].decode()] = val
    return out


SYM = symbols(elf)
HOOK_FN = 'crm_camera_hook' if 'crm_camera_hook' in SYM else 'crm_wall_probe'

MAINB, SUBB, SDKB = 0x100000000, 0x200000000, 0x300000000
MODB = MAINB + int(meta['module_delta'], 16)
BASES = {'main': MAINB, 'subsdk0': SUBB, 'sdk': SDKB, 'rtld': 0x400000000}
NATIVE = {'main': [(0x279A30, 0x279AA4)]}


def words():
    code = {}
    for m in pd.MODULES:
        img = imgs[m]
        spans = [(s & ~3, (e + 3) & ~3) for s, e in pd.diff_ranges(origs[m], img, gap=3)] + NATIVE.get(m, [])
        for s, e in spans:
            for a in range(s, e, 4):
                code[BASES[m] + a] = int.from_bytes(img[a:a + 4], 'little')
    for a in range(0, len(mod_text), 4):
        code[MODB + a] = int.from_bytes(mod_text[a:a + 4], 'little')
    return code


CODE = words()
P_OBJ, F = 0x700000000, 0x7F0001000
CAM = MAINB + 0x1132A30
EYE, CLOSE, TARGET = (-583.0, 1889.0, -835.0), (-260.0, 1630.0, -130.0), (-65.0, 1340.0, 1480.0)
HALF_WIDTH = 40.0
SMOOTH_NEW, SMOOTH_OLD = struct.unpack('<2f', bytes(origs['main'][0x6E8A2C:0x6E8A34]))


def sext(v, bits):
    return v - (1 << bits) if v >> (bits - 1) else v


class Sim(a64sim.Sim):
    def page_delta(self, pc):
        w = self.code[pc]
        return sext(((w >> 29) & 3) | (((w >> 5) & 0x7FFFF) << 2), 21) << 12


def machine(m, planes, gate=True, sub_ptr=True, module=True, handled=0):
    s = Sim()
    s.code = dict(CODE)
    s.sp = F
    s.x[20] = P_OBJ
    for r in (19, 21, 22, 23, 24, 25, 26, 27, 28, 29):
        s.x[r] = 0xCAFE0000 + r
    s.x[30] = MAINB + 0x19CE4
    s.wr(MAINB + 0xB2C7A0, (SDKB + 0x4E7960).to_bytes(8, 'little'))
    s.wr(MAINB + 0xB2C7A8, ((SUBB + 0x3418CC) if sub_ptr else 0).to_bytes(8, 'little'))
    s.wr(MODB, bytes(mod_text[:0x40]) if module else bytes(origs['sdk'][:0x40]))
    for i, row in enumerate(m):
        s.wrf(F + 0x58 + i * 16, *row)
    s.probe = []

    def gate_stub(sim):
        sim.x[0] = P_OBJ if gate else 0
        sim.x[17] = 0xDEAD
        for r in (1, 2, 3, 4, 8, 9, 10, 16):
            sim.x[r] = 0xBAD0 + r

    def ray(sim):
        fr = [sim.lane(i, 0) for i in range(3)]
        to = [sim.lane(i, 0) for i in range(3, 6)]
        t = first_hit(fr, to, planes)
        if t is None:
            sim.x[0] = 0
        else:
            sim.wr(sim.x[0], struct.pack('<3f', *[fr[i] + (to[i] - fr[i]) * t for i in range(3)]))
            sim.x[0] = 1
        for r in (1, 2, 3, 8, 9, 16):
            sim.x[r] = 0xBAD0 + r
        for i in range(8):
            sim.v[i][:] = b'\xAA' * 16

    def probe(sim):
        sim.probe.append((sim.x[0], sim.x[1], sim.x[2]))
        if handled:                           # stands in for the C camera: writes a recognisable eye
            sim.wrf(sim.x[0] + 0x08, 1.0, 2.0, 3.0)
        for r in list(range(0, 19)):          # a C function may clobber every caller-saved register
            sim.x[r] = 0xC10B0000 + r
        for i in list(range(0, 8)) + list(range(16, 32)):
            sim.v[i][:] = b'\x55' * 16
        sim.x[0] = handled

    s.calls = []
    s.stubs = {MAINB + 0x5A1B28: gate_stub, MAINB + 0x10940: ray, MODB + SYM[HOOK_FN]: probe}
    return s


def first_hit(fr, to, planes):
    best = None
    for axis, value in planes:
        d = to[axis] - fr[axis]
        if d == 0:
            continue
        t = (value - fr[axis]) / d
        if 0 <= t <= 1 and (best is None or t < best):
            best = t
    return best


def xf(m, v):
    return [m[r][0] * v[0] + m[r][1] * v[1] + m[r][2] * v[2] + m[r][3] for r in range(3)]


def native_eye(m, planes):
    fr, to = xf(m, CLOSE), xf(m, EYE)
    inset = [(axis, value + (1 if fr[axis] > value else -1) * HALF_WIDTH) for axis, value in planes]
    t = first_hit(fr, to, inset)
    if t is None:
        return EYE
    return tuple(CLOSE[i] + (EYE[i] - CLOSE[i]) * t for i in range(3))


def p4r1_target(out):
    return tuple(out[i] + TARGET[i] - EYE[i] for i in range(3)) if out != EYE else TARGET


REST = [[1, 0, 0, 5000], [0, 1, 0, 100], [0, 0, 1, -3000]]
SENT = (111.0, 222.0)


def scene(planes, gate=True, sub_ptr=True, module=True, handled=0):
    s = machine(REST, planes, gate, sub_ptr, module, handled)
    out = native_eye(REST, planes)
    s.wrf(F + 0x28, *EYE)
    s.wrf(F + 0x34, *CLOSE)
    s.wrf(F + 0x40, *TARGET)
    s.wrf(F + 0x08, *out)
    s.wrf(F + 0x14, *p4r1_target(out))
    s.wrf(CAM, SENT[0])
    s.wrf(CAM + 0xC, SENT[1])
    before, sp0 = list(s.x), s.sp
    s.run(MAINB + 0x290B18, MAINB + 0x19CE4)
    e = struct.unpack('<3f', s.rd(F + 0x08, 12))
    t = struct.unpack('<3f', s.rd(F + 0x14, 12))
    keep = all(s.x[i] == before[i] for i in range(19, 31)) and s.sp == sp0
    return dict(eye=e, target=t, native=out, cam=(s.rdf(CAM), s.rdf(CAM + 0xC)), regs_ok=keep, s1=s.lane(1, 0), probe=s.probe)


def close(a, b, eps=0.05):
    return all(abs(p - q) < eps for p, q in zip(a, b))


view = lambda e, t: tuple(t[i] - e[i] for i in range(3))
WX = lambda lx: 5000 + lx
WZ = lambda lz: -3000 + lz

# ---- 2. through the module ----
r = scene([])
check('no collision: untouched, probe saw the native frame', close(r['eye'], EYE) and r['probe'] == [(F, P_OBJ, MAINB)], str(r['probe']))
check('no collision: registers, stack and s1 intact after the C call', r['regs_ok'] and abs(r['s1'] - EYE[0]) < 0.05)

r = scene([(0, WX(-400))])
check('right wall via module: depth and height kept, slid to collided x',
      abs(r['eye'][1] - EYE[1]) < 0.05 and abs(r['eye'][2] - EYE[2]) < 0.05 and abs(r['eye'][0] - r['native'][0]) < 0.05, str(r['eye']))
check('right wall via module: view direction unchanged', close(view(r['eye'], r['target']), view(EYE, TARGET), 0.1))
check('right wall via module: camera store synced', abs(r['cam'][0] - r['eye'][0]) < 0.01 and abs(r['cam'][1] - r['target'][0]) < 0.01)
check('right wall via module: registers, stack, s1', r['regs_ok'] and abs(r['s1'] - r['eye'][0]) < 0.05)

r = scene([(0, WX(-400)), (2, WZ(-500))])
check('corner via module: inside both walls', r['eye'][2] > -500.05 and r['eye'][0] > -400.05, str(r['eye']))

r = scene([(0, WX(-400))], gate=False)
check('not aiming via module: native result kept', close(r['eye'], r['native']) and r['cam'] == SENT and r['regs_ok'])
r = scene([(0, WX(-400))], sub_ptr=False)
check('subsdk0 pointer missing: module returns to native with s1', close(r['eye'], r['native']) and r['regs_ok'] and abs(r['s1'] - r['native'][0]) < 0.05)

# ---- 2b. the module handles the frame itself (new camera) ----
if HOOK_FN == 'crm_camera_hook':
    r = scene([(0, WX(-400))], handled=1)
    check('handled: module result kept, no subsdk0 slide ran', close(r['eye'], (1.0, 2.0, 3.0)) and r['cam'] == SENT, str(r['eye']))
    check('handled: back at native with s1 from the frame, registers and stack intact', r['regs_ok'] and abs(r['s1'] - 1.0) < 1e-6)
    check('handled: hook saw the native frame, owner and main base', r['probe'] == [(F, P_OBJ, MAINB)], str(r['probe']))

# ---- 3. module absent: main must not jump into sdk code ----
r = scene([(0, WX(-400))], module=False)
check('module absent: native result, no probe, registers intact', close(r['eye'], r['native']) and not r['probe'] and r['regs_ok'], str(r['probe']))
check('module absent: s1 still the collided eye x', abs(r['s1'] - r['native'][0]) < 0.05)

# ---- 4. display copy (main+1209C): memcpy(G+0xA8, CAMERA, 0xF8), then the module's view hook ----
if 'display_hook' in meta:
    DST, SRC = 0x7A0000000, 0x7B0000000
    CAMBYTES = bytes((i * 7 + 3) & 0xFF for i in range(0xF8))

    def display(module=True, DSP=0xFE20):
        s = machine(REST, [], module=module)
        s.code[MAINB + DSP] = int.from_bytes(imgs['main'][DSP:DSP + 4], 'little')
        s.wr(SRC, CAMBYTES)
        s.wr(DST, bytes(0xF8))
        s.x[0], s.x[1], s.x[2] = DST, SRC, 0xF8
        s.x[30] = 0xDEADBEEF
        seen = []

        def view_hook(sim):
            seen.append((sim.x[0], sim.x[1], sim.x[2], sim.rd(sim.x[0], 0xF8)))
            for r in range(0, 19):
                sim.x[r] = 0xC10B0000 + r
            for i in list(range(0, 8)) + list(range(16, 32)):
                sim.v[i][:] = b'\x55' * 16

        def native_memcpy(sim):
            sim.wr(sim.x[0], sim.rd(sim.x[1], sim.x[2]))
            seen.append('native memcpy')

        def module_memcpy(sim):                   # C code: copies, may clobber caller-saved state
            sim.wr(sim.x[0], sim.rd(sim.x[1], sim.x[2]))
            for r in range(1, 19):
                sim.x[r] = 0xC20B0000 + r
            for i in list(range(0, 8)) + list(range(16, 32)):
                sim.v[i][:] = b'\x66' * 16

        s.stubs[MODB + SYM['crm_display_hook']] = view_hook
        s.stubs[MODB + SYM['memcpy']] = module_memcpy
        s.stubs[MAINB + 0x653C90] = native_memcpy
        before, sp0 = list(s.x), s.sp
        s.run(MAINB + DSP, MAINB + DSP + 4)
        keep = all(s.x[i] == before[i] for i in range(19, 30)) and s.sp == sp0
        return dict(copied=s.rd(DST, 0xF8) == CAMBYTES, seen=seen, regs_ok=keep, x0=s.x[0])

    for at in meta['display_hook']['at']:
        site = int(at, 16)
        r = display(DSP=site)
        check(f'display {at}: module copies the CAMERA into G, then its hook sees (G, CAMERA, 0xF8)',
              r['copied'] and len(r['seen']) == 1 and r['seen'][0][:3] == (DST, SRC, 0xF8) and r['seen'][0][3] == CAMBYTES, str(r['seen'])[:200])
        check(f'display {at}: back after the bl with registers, stack and x0 intact', r['regs_ok'] and r['x0'] == DST)
        r = display(module=False, DSP=site)
        check(f'display {at}, module absent: the native memcpy runs, nothing else', r['copied'] and r['seen'] == ['native memcpy'] and r['regs_ok'], str(r['seen'])[:200])

print('RESULT', 'FAIL ' + str(fails) if fails else 'ALL PASS')
sys.exit(1 if fails else 0)
