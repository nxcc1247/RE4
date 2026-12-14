"""Offline checks for P4R3 on the real RE4 1.0.2 modules (Eden NSO dumps).

1. Patch structure against DS4 and the original game.
2. The new code in a simulator. The native matrix function 0x279A30 runs from the game dump;
   the aim gate 0x5A1B28 and the ray cast 0x10940 are stubs; walls are analytic planes.
3. The native camera x smoothing that runs after the hook (0x19CE0..0x19D48) is modelled
   to check what the player finally sees.
This does not prove the behaviour in real rooms.

Usage: test_p4r3.py <DS4 dir> <P4R3 dir>
"""
import json, math, struct, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'tools'))
import a64sim
import patchdiff as pd

base_dir, new_dir = Path(sys.argv[1]), Path(sys.argv[2])
meta = json.loads((new_dir / 'p4r3-build.json').read_text(encoding='utf-8'))
fails = []


def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  {detail}' if detail and not ok else ''))
    if not ok:
        fails.append(name)


origs = {m: pd.flat(m) for m in pd.MODULES}
bases = {m: pd.apply(m, base_dir) for m in pd.MODULES}
imgs = {m: pd.apply(m, new_dir) for m in pd.MODULES}

# ---- 1. structure ----
hook = int(meta['hook']['flat'], 16)
for m in pd.MODULES:
    allowed = set()
    if m in meta['caves']:
        at = int(meta['caves'][m]['at'], 16)
        allowed |= set(range(at, at + meta['caves'][m]['added_bytes']))
    if m == 'main':
        allowed |= set(range(hook, hook + 4))
    changed = {i for s, e in pd.diff_ranges(bases[m], imgs[m], gap=0) for i in range(s, e)}
    check(f'{m}: only planned bytes differ from DS4', changed <= allowed, str(sorted(changed - allowed)[:6]))
    check(f'{m}: new bytes sit on game padding', all(origs[m][i] == 0 for i in changed))
    raw = (new_dir / f'{pd.MODULES[m]}.ips').read_bytes()
    check(f'{m}: valid IPS32', raw[:5] == b'IPS32' and raw[-4:] == b'EEOF' and pd.records(new_dir / f'{pd.MODULES[m]}.ips') is not None)

MAINB, SUBB, SDKB = 0x100000000, 0x200000000, 0x300000000
BASES = {'main': MAINB, 'subsdk0': SUBB, 'sdk': SDKB, 'rtld': 0x400000000}
NATIVE = {'main': [(0x279A30, 0x279AA4)]}   # real game code run in the simulator


def words():
    code = {}
    for m in pd.MODULES:
        img = imgs[m]
        spans = [(s & ~3, (e + 3) & ~3) for s, e in pd.diff_ranges(origs[m], img, gap=3)] + NATIVE.get(m, [])
        for s, e in spans:
            for a in range(s, e, 4):
                code[BASES[m] + a] = int.from_bytes(img[a:a + 4], 'little')
    return code


CODE = words()
P_OBJ, F = 0x700000000, 0x7F0001000
CAM = MAINB + int(meta['camera_global'], 16)
EYE, CLOSE, TARGET = (-583.0, 1889.0, -835.0), (-260.0, 1630.0, -130.0), (-65.0, 1340.0, 1480.0)
HALF_WIDTH = 40.0
SMOOTH_NEW, SMOOTH_OLD = struct.unpack('<2f', bytes(origs['main'][0x6E8A2C:0x6E8A34]))


def sext(v, bits):
    return v - (1 << bits) if v >> (bits - 1) else v


class Sim(a64sim.Sim):
    def page_delta(self, pc):
        w = self.code[pc]
        return sext(((w >> 29) & 3) | (((w >> 5) & 0x7FFFF) << 2), 21) << 12


def machine(m, planes, gate=True, sub_ptr=True):
    s = Sim()
    s.code = dict(CODE)
    s.sp = F
    s.x[20] = P_OBJ
    for r in (19, 21, 22, 23, 24, 25, 26, 27, 28, 29):
        s.x[r] = 0xCAFE0000 + r
    s.x[30] = MAINB + 0x19CE4
    s.wr(MAINB + 0xB2C7A0, (SDKB + 0x4E7960).to_bytes(8, 'little'))
    s.wr(MAINB + 0xB2C7A8, ((SUBB + 0x3418CC) if sub_ptr else 0).to_bytes(8, 'little'))
    for i, row in enumerate(m):
        s.wrf(F + 0x58 + i * 16, *row)

    def gate_stub(sim):
        sim.x[0] = P_OBJ if gate else 0
        sim.x[17] = 0xDEAD
        for r in (1, 2, 3, 4, 8, 9, 10, 16):
            sim.x[r] = 0xBAD0 + r

    def ray(sim):
        fr = [sim.lane(i, 0) for i in range(3)]
        to = [sim.lane(i, 0) for i in range(3, 6)]
        sim.calls.append('ray')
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

    s.stubs = {MAINB + 0x5A1B28: gate_stub, MAINB + 0x10940: ray}
    s.calls = []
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
    """Native collision, returned in local units: the eye is pulled along close->eye and stops
    a frustum half-width short of the wall. The cast itself happens in world space."""
    fr, to = xf(m, CLOSE), xf(m, EYE)
    inset = [(axis, value + (1 if fr[axis] > value else -1) * HALF_WIDTH) for axis, value in planes]
    t = first_hit(fr, to, inset)
    if t is None:
        return EYE
    return tuple(CLOSE[i] + (EYE[i] - CLOSE[i]) * t for i in range(3))


REST = [[1, 0, 0, 5000], [0, 1, 0, 100], [0, 0, 1, -3000]]
SENT_E, SENT_T = 111.0, 222.0


def p4r1_target(out):
    """P4R1 moves the target with the collided eye before the slide runs."""
    return tuple(out[i] + TARGET[i] - EYE[i] for i in range(3)) if out != EYE else TARGET


def scene(planes, m=None, gate=True, sub_ptr=True, stored=None):
    """Run the shared post-collision exit. Stack vectors are local to the player base matrix
    (native code transforms them by sp+0x58 only after the smoothing)."""
    m = m or REST
    s = machine(m, planes, gate, sub_ptr)
    want_e, want_t = EYE, TARGET
    out = native_eye(m, planes)
    s.wrf(F + 0x28, *EYE)
    s.wrf(F + 0x34, *CLOSE)
    s.wrf(F + 0x40, *TARGET)
    s.wrf(F + 0x08, *out)
    s.wrf(F + 0x14, *p4r1_target(out))
    pre = stored if stored is not None else (SENT_E, SENT_T)
    s.wrf(CAM, pre[0])
    s.wrf(CAM + 0xC, pre[1])
    before, sp0 = list(s.x), s.sp
    s.run(MAINB + 0x290B18, MAINB + 0x19CE4)
    e = struct.unpack('<3f', s.rd(F + 0x08, 12))
    t = struct.unpack('<3f', s.rd(F + 0x14, 12))
    cam = (s.rdf(CAM), s.rdf(CAM + 0xC))
    regs_ok = all(s.x[i] == before[i] for i in range(19, 31)) and s.sp == sp0
    # Native code after the hook: x of eye and target is smoothed against the stored values.
    final_ex = e[0] * SMOOTH_NEW + cam[0] * SMOOTH_OLD
    final_tx = t[0] * SMOOTH_NEW + cam[1] * SMOOTH_OLD
    return dict(eye=e, target=t, native=out, want_e=want_e, want_t=want_t, cam=cam, regs_ok=regs_ok,
                s=s, s1=s.lane(1, 0), final_ex=final_ex, final_tx=final_tx)


def close(a, b, eps=0.05):
    return all(abs(p - q) < eps for p, q in zip(a, b))


def view(e, t):
    return tuple(t[i] - e[i] for i in range(3))


print(f'native x smoothing from the game: {SMOOTH_NEW:.2f} new + {SMOOTH_OLD:.2f} stored')
check('smoothing constants read as 0.4 / 0.6', abs(SMOOTH_NEW - 0.4) < 1e-6 and abs(SMOOTH_OLD - 0.6) < 1e-6)

# ---- 2. wall slide ----
WX = lambda lx: 5000 + lx
WZ = lambda lz: -3000 + lz
r = scene([])
check('no collision: eye and target untouched', close(r['eye'], r['want_e']) and close(r['target'], r['want_t']))
check('no collision: camera store untouched', r['cam'] == (SENT_E, SENT_T))
check('no collision: registers, stack and s1', r['regs_ok'] and abs(r['s1'] - r['want_e'][0]) < 0.05)
check('no collision: no extra ray', 'ray' not in r['s'].calls)

r = scene([(0, WX(-400))])
check('right wall: depth and height kept', abs(r['eye'][1] - EYE[1]) < 0.05 and abs(r['eye'][2] - EYE[2]) < 0.05, str(r['eye']))
check('right wall: slides to the collided x', abs(r['eye'][0] - r['native'][0]) < 0.05, str(r['eye']))
check('right wall: view direction unchanged', close(view(r['eye'], r['target']), view(EYE, TARGET), 0.1))
check('right wall: camera store holds the final eye and target x', abs(r['cam'][0] - r['eye'][0]) < 0.01 and abs(r['cam'][1] - r['target'][0]) < 0.01, str(r['cam']))
check('right wall: s1, registers and stack', abs(r['s1'] - r['eye'][0]) < 0.05 and r['regs_ok'])

r = scene([(2, WZ(-500))])
check('back wall: in front of the wall and pulled in', -500.05 < r['eye'][2] and r['eye'][2] > EYE[2] + 100, str(r['eye']))
check('back wall: view direction unchanged', close(view(r['eye'], r['target']), view(EYE, TARGET), 0.1))

r = scene([(0, WX(-400)), (2, WZ(-500))])
check('corner: inside both walls', r['eye'][2] > -500.05 and r['eye'][0] > -400.05, str(r['eye']))
check('corner: farther from the player than native', r['eye'][2] < r['native'][2] - 50, f"{r['eye']} {r['native']}")

r = scene([(0, WX(-400))], gate=False)
check('not aiming: native result and camera store left alone', close(r['eye'], r['native']) and r['cam'] == (SENT_E, SENT_T))
check('not aiming: registers intact', r['regs_ok'])
r = scene([(0, WX(-400))], sub_ptr=False)
check('helper module missing: native result left alone', close(r['eye'], r['native']) and r['cam'] == (SENT_E, SENT_T))

# Native smoothing blends local x with what P4R1 stored before the slide. A side wall leaves
# local x at the collided value, so only a wall behind (eye pulled in) moves it.
for label, planes in (('side wall', [(0, WX(-400))]), ('back wall', [(2, WZ(-500))]),
                      ('corner', [(0, WX(-400)), (2, WZ(-500))])):
    nat = native_eye(REST, planes)
    r = scene(planes, stored=(nat[0], p4r1_target(nat)[0]))
    moved = abs(r['eye'][0] - nat[0])
    lost = abs(r['eye'][0] * SMOOTH_NEW + nat[0] * SMOOTH_OLD - r['eye'][0])   # P4R2: store not refreshed
    print(f'  {label}: slide moves local x by {moved:.0f}; without the refresh {lost:.0f} of it is undone')
    check(f'{label}: after native smoothing the eye is exactly the slid eye', abs(r['final_ex'] - r['eye'][0]) < 0.01, f"{r['final_ex']} {r['eye'][0]}")
    check(f'{label}: after native smoothing the target follows the eye', abs(r['final_tx'] - r['target'][0]) < 0.01)
    if label != 'side wall':
        check(f'{label}: the refresh matters (P4R2 undid 60% of the x move)', moved > 20 and abs(lost - 0.6 * moved) < 0.5, f'{moved} {lost}')

YAW = math.radians(37)
ROT = [[math.cos(YAW), 0, math.sin(YAW), 900], [0, 1, 0, 50], [-math.sin(YAW), 0, math.cos(YAW), 700]]
r = scene([(2, xf(ROT, (-400, 1700, -500))[2])], m=ROT)
check('rotated 37 deg: view direction unchanged', close(view(r['eye'], r['target']), view(r['want_e'], r['want_t']), 0.2))
check('rotated 37 deg: camera store synced', abs(r['cam'][0] - r['eye'][0]) < 0.01 and abs(r['cam'][1] - r['target'][0]) < 0.01)

print('\nEye as a right wall closes in (local units)')
print('wall x   native eye x,z      P4R3 eye x,z')
jump_old = jump_new = 0
prev = None
for wx in (-650, -600, -560, -520, -480, -440, -400, -360, -320):
    r = scene([(0, WX(wx))])
    n, e = r['native'], r['eye']
    print(f'{wx:6}  {n[0]:7.0f} {n[2]:7.0f}   {e[0]:7.0f} {e[2]:7.0f}')
    if prev:
        jump_old, jump_new = max(jump_old, abs(n[2] - prev[0])), max(jump_new, abs(e[2] - prev[1]))
    prev = (n[2], e[2])
check('depth no longer swings as the wall nears', jump_new < 0.1 and jump_old > 50, f'{jump_old} {jump_new}')


# ---- 3. fire frame (inherited from DS4, re-run on the final image) ----
def fire(flag):
    s = Sim()
    s.code = dict(CODE)
    s.sp = F
    s.x[19] = P_OBJ
    s.x[30] = MAINB + 0x530568
    state, log = MAINB + 0xB2CD20, []

    def solver(sim):
        log.append('solver')
        for r in (0, 1, 2, 3, 8, 9):
            sim.x[r] = 0xBAD0 + r
        sim.wr(state + 0x6C, flag.to_bytes(4, 'little'))

    s.stubs = {MAINB + 0x54FF34: solver, MAINB + 0x4FC914: lambda sim: log.append(('apply', sim.x[0], sim.x[1]))}
    sp0 = s.sp
    s.run(MAINB + 0x530564, MAINB + 0x530568)
    return log, s.sp == sp0


log, ok = fire(0)
check('fire: solver gave up, held correction applied', log == ['solver', ('apply', P_OBJ, MAINB + 0xB2CD20)] and ok, str(log))
log, ok = fire(1)
check('fire: solver succeeded, nothing extra', log == ['solver'] and ok, str(log))

# ---- 4. inherited P4R2 edits are in place ----
main = imgs['main']
get = lambda a: pd.dis(main, a, 1)[0].split(': ', 1)[1]
for e in meta['inherited_from_p4r2']:
    a = int(e['flat'], 16)
    check(f'inherited {e["flat"]}: {e["why"]}', get(a).replace('#', '') == e['instruction'].replace('#', ''), get(a))

# ---- 5. the real native matrix function matches the layout the wall code assumes ----
s = machine(REST, [])
mtx = [[0.8, -0.1, 0.59, 12.5], [0.05, 0.99, 0.1, -7.0], [-0.6, 0.0, 0.8, 300.0]]
for i, row in enumerate(mtx):
    s.wrf(0x7F0100000 + i * 16, *row)
s.wrf(0x7F0100100, 3.0, -4.0, 5.0)
s.x[0], s.x[1], s.x[2], s.x[30] = 0x7F0100000, 0x7F0100100, 0x7F0100200, 0xF00D
s.run(MAINB + 0x279A30, 0xF00D)
got = struct.unpack('<3f', s.rd(0x7F0100200, 12))
check('native 0x279A30 is a row-major 3x4 multiply (translation in column 3)', close(got, xf(mtx, (3.0, -4.0, 5.0)), 1e-3), str(got))

print('RESULT', 'FAIL ' + str(fails) if fails else 'ALL PASS')
sys.exit(1 if fails else 0)
