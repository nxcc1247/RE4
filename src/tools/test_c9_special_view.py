"""C9 special display/body prepress wrapper test.

Real base + module under Unicorn.  It exercises the actual display copy and the
real 318F50 call boundary wrapper, not a fixture that sets g_shown_valid:
- unheld normal display records the prepress shown ray,
- real pad tick with HELD_NOW bit4/state0x600 starts the session,
- the wrapper body/C8 seed uses that shown ray even when postpress native G is
  deliberately different,
- the display copy composes the anchored target from the same session,
- scope/owner/room/generation/controller and failed-begin lifetimes.
"""
import math
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, r'D:\CodexWork\RE4-v1.1\pydeps')
sys.path.insert(0, r'D:\CodexWork\ns版生化危机4现代操作\work\codex\pydeps')
import test_c6_special as C6
import test_c7_clear as C7
from test_c6_special import M, MAIN, P, G, GRENADE, RIFLE, STOP
RIFLE_B = 0x333DF0
from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import *

MOD = MAIN + C6.MODDELTA
RAY = MAIN + 0x10940
VIEW = MAIN + 0x19F60
FAILS = []
CRM_SV_OFF = 0
CRM_SV_RELATIVE = 2
CRM_SV_SCOPE = 3


def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  {detail}' if detail and not ok else ''))
    if not ok:
        FAILS.append(name)


def near(a, b, e):
    return abs(a - b) <= e


def r2d(r):
    return r * 57.2957795


def d2r(d):
    return d * 3.14159265 / 180.0


class C9(M):
    def __init__(self, base, module):
        super().__init__(base, module)
        self.ray_result = 0
        self.hit = [0.0, 0.0, 1000.0]
        self.ray_calls = 0
        self.view_calls = 0
        self.view_nan = False
        self.uc.hook_add(UC_HOOK_CODE, self._hook, begin=RAY, end=RAY)
        self.uc.hook_add(UC_HOOK_CODE, self._hook, begin=VIEW, end=VIEW)
        # Telemetry builds emit exactly one known diagnostic instruction,
        # svc #0x27 (svcOutputDebugString).  Unicorn has no Eden output service;
        # NOP only that exact instruction in the test's in-memory module copy.
        data = bytearray(self.uc.mem_read(MOD, 0x20000))
        self.svc_nop = 0
        for off in range(0, len(data), 4):
            w = struct.unpack_from('<I', data, off)[0]
            if w == 0xD40004E1:
                struct.pack_into('<I', data, off, 0xD503201F)
                self.svc_nop += 1
        self.uc.mem_write(MOD, bytes(data))
        # Current patched classifier prerequisites, distinct from the old
        # mismatch: generation B2CC4C, room token G+5020, P+544 bit1.
        self.wq(MAIN + 0xB1AE08, G)
        self.ww(MAIN + 0xB2CC4C, 7)
        self.ww(MAIN + 0xB2C7E0, 1234)
        self.ww(G + 0x28, 3)
        self.wq(G + 0x544, 0)
        self.ww(G + 0x1A8, 0)
        self.ww(G + 0x5090, 0)
        self.ww(G + 0x5094, 0)
        self.ww(G + 0x5098, 0)
        self.ww(G + 0x509C, 0)
        self.ww(G + 0x5020, 0x12345678)
        self.ww(P + 0x544, 0)
        self.wq(P + 0x668, 0)
        # The special anchor reads the real right stick through the shipped
        # right_camera_vector (main+0x2B5A68), whose data pointers are
        # main+B25DD0 (layout) and main+B25DA8 (PAD).  This fixture leaves no
        # mapping, so the module must skip the helper and rely on its other
        # anchor exits; the anchor-takeover test installs a real PAD instead.
        self.wq(MAIN + 0xB25DD0, 0)
        self.wq(MAIN + 0xB25DA8, 0)
        self.ww(P + 0x114, 0)
        self.ww(P + 0x116, 0)
        self.ww(P + 0x117, 0)
        self.ww(P + 0x115, 6)

    def _hook(self, uc, address, size, user):
        if address == RAY:
            self.ray_calls += 1
            if self.ray_result & 1:
                uc.mem_write(uc.reg_read(UC_ARM64_REG_X0),
                             struct.pack('<fff', *self.hit))
            uc.reg_write(UC_ARM64_REG_X0, self.ray_result)
            uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))
        elif address == VIEW:
            self.view_calls += 1
            if self.view_nan:
                uc.mem_write(uc.reg_read(UC_ARM64_REG_X0), struct.pack('<f', float('nan')))
            uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    def set_aim(self, on, phase=0, sub=0, mode=10):
        self.wq(MAIN + 0x124EC50, 0x10 if on else 0)
        # P114..117 are actual byte fields; use a byte-width store.
        self.w(P + 0x114, bytes([0, 6 if on else 0, phase, sub]))
        self.ww(MAIN + 0x113176C, mode)

    def set_ctrl(self, ctl):
        self.wq(MAIN + 0x1265A28, MAIN + ctl)

    def active(self):
        u = self.uc
        u.reg_write(UC_ARM64_REG_X30, STOP)
        u.emu_start(MOD + self.sym['crm_sv_active'], STOP, count=2000)
        return u.reg_read(UC_ARM64_REG_X0) & 1

    def phase(self):
        u = self.uc
        u.reg_write(UC_ARM64_REG_X30, STOP)
        u.emu_start(MOD + self.sym['crm_sv_report'], STOP, count=2000)
        rp = u.reg_read(UC_ARM64_REG_X0)
        if not rp:
            return CRM_SV_OFF
        return struct.unpack('<i', u.mem_read(rp, 4))[0]

    def set_g(self, yaw, pitch, r=1000.0):
        self.set_view(yaw, pitch, r)

    def camera(self, yaw, pitch, r=1000.0, base=None):
        b = bytearray(0xF8)
        if base is not None:
            b[:] = base
        for k, v in ((0xA4, 0.0), (0xA8, 0.0), (0xAC, 0.0)):
            struct.pack_into('<f', b, k, v)
        struct.pack_into('<f', b, 0xC0, 45.0)
        cp = math.cos(pitch)
        struct.pack_into('<fff', b, 0xB0,
                         math.sin(yaw) * cp * r, math.sin(pitch) * r,
                         math.cos(yaw) * cp * r)
        return bytes(b)

    def display(self, state, yaw, pitch, base=None):
        src = self.camera(yaw, pitch)
        dst = bytearray(base if base is not None else src)
        self.ww(MOD + self.sym['g_disp_state'], state)
        self.ww(MOD + self.sym['g_disp_count'], 100)
        self.ww(MOD + self.sym['g_disp_set'], 99)
        # The special session overrides g_disp_eye/tgt in the tested paths.
        self.uc.mem_write(P + 0x1000, bytes(dst))
        self.uc.mem_write(P + 0x2000, src)
        u = self.uc
        u.reg_write(UC_ARM64_REG_X0, P + 0x1000)
        u.reg_write(UC_ARM64_REG_X1, P + 0x2000)
        u.reg_write(UC_ARM64_REG_X2, 0xF8)
        u.reg_write(UC_ARM64_REG_X3, 0xE24)
        u.reg_write(UC_ARM64_REG_X30, STOP)
        u.emu_start(MOD + self.sym['crm_display_hook'], STOP, count=200000)
        if u.reg_read(UC_ARM64_REG_PC) != STOP:
            raise AssertionError(hex(u.reg_read(UC_ARM64_REG_PC)))
        b = bytes(u.mem_read(P + 0x1000, 0xF8))
        e = struct.unpack_from('<fff', b, 0xA4)
        t = struct.unpack_from('<fff', b, 0xB0)
        y = math.atan2(t[0] - e[0], t[2] - e[2])
        p = math.atan2(t[1] - e[1], math.hypot(t[0] - e[0], t[2] - e[2]))
        return r2d(y), r2d(p), b

    def tick(self):
        u = self.uc
        u.reg_write(UC_ARM64_REG_X0, P + 0x1000)
        u.reg_write(UC_ARM64_REG_X1, P + 0x2000)
        u.reg_write(UC_ARM64_REG_X2, 0)
        u.reg_write(UC_ARM64_REG_X3, 0x25FB74)
        u.reg_write(UC_ARM64_REG_X30, STOP)
        u.emu_start(MOD + self.sym['crm_display_hook'], STOP, count=200000)
        if u.reg_read(UC_ARM64_REG_PC) != STOP:
            raise AssertionError(hex(u.reg_read(UC_ARM64_REG_PC)))

    def call(self, site=0x31BFD4):
        u = self.uc
        const = __import__('unicorn.arm64_const', fromlist=['x'])
        for i in list(range(19)) + list(range(20, 30)):
            u.reg_write(getattr(const, f'UC_ARM64_REG_X{i}'), 0x11110000 + i)
        u.reg_write(UC_ARM64_REG_X19, P)
        u.reg_write(UC_ARM64_REG_X20, 0x22223333)
        u.reg_write(UC_ARM64_REG_X0, 0x1000); u.reg_write(UC_ARM64_REG_X1, P)
        u.reg_write(UC_ARM64_REG_X2, 0x2000); u.reg_write(UC_ARM64_REG_X3, 0x3000)
        u.reg_write(UC_ARM64_REG_X4, 0x4000); u.reg_write(UC_ARM64_REG_X5, 0)
        u.reg_write(UC_ARM64_REG_X6, 3); u.reg_write(UC_ARM64_REG_X7, 0)
        u.reg_write(UC_ARM64_REG_X8, 0x8888)
        u.reg_write(UC_ARM64_REG_X30, MAIN + site + 4)
        u.emu_start(MAIN + site, MAIN + site + 4, count=200000)
        if u.reg_read(UC_ARM64_REG_PC) != MAIN + site + 4:
            raise AssertionError(hex(u.reg_read(UC_ARM64_REG_PC)))
        if u.reg_read(UC_ARM64_REG_SP) != C6.STACK + 0x80000:
            return 'SP'
        return ''


def main():
    base = Path(sys.argv[1]).resolve()
    module = Path(sys.argv[2]).resolve()
    if '--negative' in sys.argv[3:]:
        C6.FAILS.clear()
        C6.check('controlled C9 negative sample', False)
        return 1 if C6.FAILS else 0

    m = C9(base, module)
    # 1. Unheld normal display records the prepress shown ray (21.4/17.4).
    m.set_aim(False)
    m.set_g(0.0, 0.0)
    shown_yaw, shown_pitch = d2r(21.4), d2r(17.4)
    y, p, _ = m.display(1, shown_yaw, shown_pitch)
    check('unheld display records prepress ray', near(y, 21.4, 0.05) and near(p, 17.4, 0.05),
          f'{y:.3f}/{p:.3f}')
    # 2. Real press timing: at the pad copy HELD_NOW already has bit4 but the
#    player state is still 0x000; 0x600 only appears later in the frame.
    m.set_aim(False)
    m.wq(MAIN + 0x124EC50, 0x10)
    m.w(P + 0x114, bytes([0, 0, 0, 0]))
    m.wf(MAIN + 0x1265A08, 0.11); m.wf(MAIN + 0x12661C4, 0.11)
    m.wf(P + 0xB4, 1.0); m.wf(P + 0x524, 2.0)
    m.tick()
    check('press pad tick defers while state is 0x000', not m.active())
    check('press pad tick records pending deferral',
          int.from_bytes(m.uc.mem_read(MOD + m.sym['g_sv_press_pending'], 4), 'little') == 1)
    # State becomes 0x600 after the pad copy; the real 318F50 wrapper is the
    # first boundary where the full held identity is legal.
    m.set_aim(True, phase=0, sub=1)
    m.set_g(d2r(40.0), d2r(-10.0))
    m.ray_result = 0   # camera collision ABI: no bit0 -> far point
    m.call(0x31BFD4)
    check('wrapper starts the deferred prepress session', m.active())
    check('body seed uses shown yaw, not postpress G',
          near(r2d(m.rf(P + 0xB4)), 21.4, 0.2),
          f'body={r2d(m.rf(P + 0xB4)):.3f} natG=40')
    # Exact C8 seed from the prepress far target to the torso, not just nonzero.
    cp = math.cos(shown_pitch)
    far = (math.sin(shown_yaw) * cp * 50000.0, math.sin(shown_pitch) * 50000.0,
           math.cos(shown_yaw) * cp * 50000.0)
    h = math.hypot(far[0], far[2])
    want_ctl = max(-math.pi / 2, min(math.pi / 2,
                  1.34 * math.atan2(far[1] - 1450.0, h)))
    check('native control exact prepress target atan2*1.34',
          near(m.rf(P + 0x8000 + 0x28), want_ctl, 2e-5),
          f'{m.rf(P + 0x8000 + 0x28):.7f} want {want_ctl:.7f}')
    check('AIM exact C8 seed *2/pi',
          near(m.rf(MAIN + 0x1265A08), want_ctl * 0.63661977, 2e-5),
          f'{m.rf(MAIN + 0x1265A08):.7f} want {want_ctl * 0.63661977:.7f}')
    # Real C7 clear path on the same prepress-seeded session.
    ctl_now = m.rf(P + 0x8000 + 0x28)
    seed_now = m.rf(MAIN + 0x1265A08)
    m.wf(MAIN + 0x1265A08, 0.3); m.wf(MAIN + 0x1265A0C, 0.3)
    m.wf(MAIN + 0x1265A10, 0.7)
    C7.run(m, 0x31BFE4, 0x31BFEC)
    check('C9 grenade C7 clear restores prepress AIM seed',
          near(m.rf(MAIN + 0x1265A08), seed_now, 2e-5) and
          near(m.rf(MAIN + 0x1265A0C), seed_now, 2e-5) and
          m.rf(MAIN + 0x1265A10) == 0.0)
    check('C9 grenade C7 clear keeps +28 control', near(m.rf(P + 0x8000 + 0x28), ctl_now, 1e-6))
    # 3. Display after the wrapper: postpress native camera 36/-0.5, shown stays
    #    anchored to the prepress target.
    m.ww(G + 0x28, 3)
    m.set_aim(True, phase=0, sub=1)
    y, p, _ = m.display(2, d2r(36.0), d2r(-0.5))
    check('display anchors to prepress shown while native is 36/-0.5',
          near(y, 21.4, 0.25) and near(p, 17.4, 0.25), f'{y:.3f}/{p:.3f}')
    m.view_nan = True
    native = m.camera(d2r(36.0), d2r(-0.5))
    _, _, displayed = m.display(2, d2r(36.0), d2r(-0.5))
    check('discard a non-finite display override while preserving native frame',
          displayed == native)
    m.view_nan = False
    # 4. Scope handoff: mode 0x11 does not add the third-person offset.
    m.set_aim(True, phase=1, sub=1, mode=0x11)
    m.tick()
    src = m.camera(d2r(50.0), d2r(10.0))
    y, p, b = m.display(1, d2r(50.0), d2r(10.0), base=src)
    check('scope display untouched', near(y, 50.0, 0.05) and near(p, 10.0, 0.05),
          f'{y:.3f}/{p:.3f}')
    m.set_aim(True, phase=1, sub=1, mode=0xA)
    m.tick()
    y, p, b = m.display(1, d2r(50.0), d2r(10.0), base=src)
    check('chase after scope stays hands-off until release', near(y, 50.0, 0.05))
    # 5. Release clears; a new prepress ray and press get a new epoch.
    m.set_aim(False)
    m.tick()
    check('release clears display session', not m.active())
    m.display(1, d2r(-7.0), d2r(12.0))
    m.set_aim(True, phase=0, sub=0)
    m.tick()
    m.set_g(d2r(44.0), d2r(20.0))
    m.call(0x31BFD4)
    check('new press body uses new shown yaw', near(r2d(m.rf(P + 0xB4)), -7.0, 0.2),
          f'{r2d(m.rf(P + 0xB4)):.3f}')

    # 6. Both rifle controllers through their real call sites, with exact seed
    #    and native-later-value preservation in the same held session.
    for ctl, site, label in ((RIFLE, 0x3331EC, 'rifle-A 0x3331EC'),
                             (RIFLE_B, 0x33448C, 'rifle-B 0x33448C')):
        mr = C9(base, module)
        mr.set_ctrl(ctl)
        mr.set_aim(False)
        mr.set_g(0.0, 0.0)
        sy, spp = d2r(10.0), d2r(5.0)
        mr.display(1, sy, spp)
        mr.wq(MAIN + 0x124EC50, 0x10)
        mr.w(P + 0x114, bytes([0, 0, 0, 0]))
        mr.tick()
        mr.set_aim(True, phase=0, sub=1)
        mr.set_ctrl(ctl)
        mr.set_g(d2r(33.0), d2r(-6.0))
        mr.ray_result = 0
        mr.call(site)
        cp2 = math.cos(spp)
        far2 = (math.sin(sy) * cp2 * 50000.0, math.sin(spp) * 50000.0,
                math.cos(sy) * cp2 * 50000.0)
        want2 = max(-math.pi / 2, min(math.pi / 2,
                  1.34 * math.atan2(far2[1] - 1450.0, math.hypot(far2[0], far2[2]))))
        check(label + ' body shown yaw', near(r2d(mr.rf(P + 0xB4)), 10.0, 0.2),
              f'{r2d(mr.rf(P + 0xB4)):.3f}')
        check(label + ' exact control', near(mr.rf(P + 0x8000 + 0x28), want2, 2e-5),
              f'{mr.rf(P + 0x8000 + 0x28):.7f} want {want2:.7f}')
        check(label + ' exact AIM', near(mr.rf(MAIN + 0x1265A08), want2 * 0.63661977, 2e-5))
        if site == 0x33448C:   # the only rifle wrapper whose caller sets the C7 token
            ctl_r = mr.rf(P + 0x8000 + 0x28)
            seed_r = mr.rf(MAIN + 0x1265A08)
            mr.wf(MAIN + 0x1265A08, 0.3); mr.wf(MAIN + 0x1265A0C, 0.3)
            mr.wf(MAIN + 0x1265A10, 0.7)
            C7.run(mr, 0x33449C, 0x3344A4)
            check(label + ' C7 clear restores prepress AIM seed',
                  near(mr.rf(MAIN + 0x1265A08), seed_r, 2e-5) and
                  near(mr.rf(MAIN + 0x1265A0C), seed_r, 2e-5) and
                  mr.rf(MAIN + 0x1265A10) == 0.0)
            check(label + ' C7 clear keeps +28 control',
                  near(mr.rf(P + 0x8000 + 0x28), ctl_r, 1e-6))
        mr.wf(P + 0x8000 + 0x28, 0.777)
        mr.wf(MAIN + 0x1265A08, -0.55)
        mr.wf(MAIN + 0x12661C4, -0.55)
        mr.call(site)
        check(label + ' native later values preserved',
              near(mr.rf(P + 0x8000 + 0x28), 0.777, 1e-6) and
              near(mr.rf(MAIN + 0x1265A08), -0.55, 1e-6))

    # 6. Failed begin (no prepress record) leaves no stale session and no body seed.
    m2 = C9(base, module)
    m2.set_aim(True, phase=0, sub=0)
    m2.wf(P + 0xB4, 9.0)
    m2.wf(MAIN + 0x1265A08, -0.77)
    m2.tick()  # no prior unheld display record -> begin fails
    check('failed begin leaves session inactive', not m2.active())
    m2.set_g(d2r(40.0), d2r(-10.0))
    m2.call(0x31BFD4)
    check('failed begin publishes no body/C8 seed',
          near(m2.rf(P + 0xB4), 9.0, 1e-5) and near(m2.rf(MAIN + 0x1265A08), -0.77, 1e-6))

    # 7. Identity/scene negative: live room token change after press cancels.
    m3 = C9(base, module)
    m3.set_aim(False)
    m3.display(1, d2r(21.4), d2r(17.4))
    m3.set_aim(True, phase=0, sub=0)
    m3.tick()
    m3.ww(G + 0x5020, 0x87654321)
    m3.tick()
    check('room token change clears', not m3.active())
    m4 = C9(base, module)
    m4.set_aim(False)
    m4.display(1, d2r(21.4), d2r(17.4))
    m4.set_aim(True, phase=0, sub=0)
    m4.tick()
    m4.ww(MAIN + 0xB2CC4C, 8)
    m4.tick()
    check('generation change clears', not m4.active())
    m5 = C9(base, module)
    m5.set_aim(False)
    m5.display(1, d2r(21.4), d2r(17.4))
    m5.set_aim(True, phase=0, sub=0)
    m5.ww(G + 0x1A8, 0x80000000)
    m5.tick()
    check('scene event bit31 rejects begin', not m5.active())
    m6 = C9(base, module)
    m6.set_aim(False)
    m6.display(1, d2r(21.4), d2r(17.4))
    m6.set_aim(True, phase=3, sub=0)
    m6.tick()
    check('unknown phase rejects begin', not m6.active())
    m7 = C9(base, module)
    m7.set_aim(False)
    m7.display(1, d2r(21.4), d2r(17.4))
    m7.wq(MAIN + 0x1265A28, MAIN + 0x31CC60)
    m7.set_aim(True, phase=0, sub=0)
    m7.tick()
    check('handgun controller rejected', not m7.active())
    m8 = C9(base, module)
    m8.set_aim(False)
    m8.display(1, d2r(21.4), d2r(17.4))
    m8.wq(P + 0x544, 2)
    m8.set_aim(True, phase=0, sub=0)
    m8.tick()
    check('P544 bit1 rejects begin', not m8.active())

    # 8. More full-identity negatives at the deferred first boundary.
    def broken(label, change):
        mx = C9(base, module)
        mx.set_ctrl(GRENADE)
        mx.set_aim(False)
        mx.set_g(0.0, 0.0)
        mx.display(1, d2r(21.4), d2r(17.4))
        mx.wq(MAIN + 0x124EC50, 0x10)
        mx.w(P + 0x114, bytes([0, 0, 0, 0]))
        mx.tick()
        mx.set_aim(True, phase=0, sub=1)
        change(mx)
        mx.tick()
        check(label + ' fails closed', not mx.active())

    broken('owner change', lambda x: x.wq(MAIN + 0x113B398, P + 8))
    broken('wstate change', lambda x: x.wq(P + 0x938, 0))
    broken('heap gun change', lambda x: x.wq(P + 0x8000 + 0x38, 0))
    broken('controller CODE change', lambda x: x.set_ctrl(0x31CC60))
    def scene(mx):
        mx.wq(P + 0x668, P + 0x1200)
        mx.wq(MAIN + 0xB25DA0, P + 0x1300)
        mx.wq(P + 0x1300, P + 0x1400)
        mx.w(P + 0x1403, bytes([0x20]))
    broken('extra scene bit5', scene)

    print('RESULT', 'FAIL ' + str(FAILS) if FAILS else 'ALL PASS')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
