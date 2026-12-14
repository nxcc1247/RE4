"""C8 one-shot native weapon+0x28 control test.

Real object chain, deliberately keeping the two identities distinct:
  P+0x938 -> wstate (heap state object)
  wstate+0x38 -> gun (heap gun object)
  gun+0x3F8 -> P
The controller code function is main+0x1265A28 (for example main+0x31B9F0)
and is NOT the heap gun pointer.

Exercises the real 318F50 call sites -> C6 wrapper -> C8 prepare/apply path:
- one seed publishes weapon+0x28 radians and the same angle * 2/pi to AIM;
- both clamp limits;
- one-shot within a held session, release/re-aim reseeds;
- null/owner/controller/object-change/before-after mismatch fail closed;
- grenade and every known rifle call site;
- C7 clear still restores AIM and leaves +0x28 intact.

Usage: test_c8_control.py <candidate-8/base> <module/subsdk1>
"""
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_c6_special as C6
import test_c7_clear as C7
from test_c6_special import M, MAIN, P, G, GRENADE, HANDGUN, RIFLE, check

AIM = MAIN + 0x1265A08
WSTATE = P + 0x8000
GUN = P + 0x10000
CONTROL = WSTATE + 0x28
GRENADE_SITES = [0x31BFD4]
RIFLE_SITES = [0x3331EC, 0x333260, 0x3336FC, 0x333958,
               0x33448C, 0x3347D4, 0x334C64, 0x334E8C]
RIFLE_B = 0x333DF0
NORM = 0.63661977


def wire(m, ctl=GRENADE):
    """Create the real native chain, with heap gun distinct from the code gc."""
    m.wq(P + 0x938, WSTATE)
    m.wq(WSTATE + 0x38, GUN)
    m.wq(GUN + 0x3F8, P)
    m.wq(WSTATE + 0x28, 0.0)
    m.wq(MAIN + 0x1265A28, MAIN + ctl)


def expected_control(m):
    t = [m.rf(G + 0x158 + 4 * i) for i in range(3)]
    p = [m.rf(P + 0xA4 + 4 * i) for i in range(3)]
    dx, dz = t[0] - p[0], t[2] - p[2]
    h = math.hypot(dx, dz)
    angle = math.atan2(t[1] - (p[1] + 1450.0), h)
    return max(-math.pi / 2, min(math.pi / 2, angle * 1.34))


def set_origin(m, y):
    m.wf(P + 0xA4, 0.0)
    m.wf(P + 0xA8, y)
    m.wf(P + 0xAC, 0.0)


def near(a, b, eps=2e-5):
    return abs(a - b) < eps


def readq(m, a):
    return int.from_bytes(m.uc.mem_read(a, 8), 'little')


def pending(m, name):
    return m.uc.mem_read(MAIN + C6.MODDELTA + m.sym[name], 1)[0]


def one_site(base, module, site, ctl, label):
    m = M(base, module)
    wire(m, ctl)
    m.wf(CONTROL, 0.375)
    m.call(site)
    want = expected_control(m)
    got = m.rf(CONTROL)
    check(f'{label} {site:#x} +28 control seed', near(got, want),
          f'got {got:.7f} want {want:.7f}')
    check(f'{label} {site:#x} AIM uses the same seed angle', near(m.rf(AIM), want * NORM),
          f'aim {m.rf(AIM):.7f} want {want * NORM:.7f}')
    return m


def main():
    base = Path(sys.argv[1]).resolve()
    module = Path(sys.argv[2]).resolve()
    if '--negative' in sys.argv[3:]:
        C6.FAILS.clear()
        C6.check('controlled C8 negative sample', False)
        return 1 if C6.FAILS else 0

    # The two identities must be distinct in the fixture, not accidentally equal.
    m = M(base, module)
    wire(m, GRENADE)
    check('C8 fixture keeps heap gun and code controller distinct',
          readq(m, P + 0x938) == WSTATE and
          readq(m, WSTATE + 0x38) == GUN and
          readq(m, MAIN + 0x1265A28) == MAIN + GRENADE and
          GUN != MAIN + GRENADE)

    # Normal value and one-shot consistency.
    m.wf(CONTROL, 0.375)
    m.call(0x31BFD4)
    first = m.rf(CONTROL)
    want = expected_control(m)
    check('C8 value is native radians', near(first, want) and abs(first) <= math.pi / 2 + 1e-6)
    check('C8 AIM is the same angle, normalized by 2/pi',
          near(m.rf(AIM), first * NORM))
    old_view = math.atan2(m.rf(G + 0x15C), math.hypot(m.rf(G + 0x158), m.rf(G + 0x160))) * NORM
    check('C8 did not leave the old view-only AIM seed', not near(m.rf(AIM), old_view, 1e-4))

    m.wf(CONTROL, 0.125)
    m.wq(MAIN + 0x124EC50, 0x10)
    m.set_view(0.0, math.radians(-60.0), 1000.0)
    m.call(0x31BFD4)
    check('C8 same held session is one-shot', near(m.rf(CONTROL), 0.125) and
          near(m.rf(AIM), first * NORM))

    # Release/re-aim must prepare a new shared control/AIM value.
    m.wq(MAIN + 0x124EC50, 0)
    m.tick()
    m.wq(MAIN + 0x124EC50, 0x10)
    m.set_view(0.0, math.radians(30.0), 1000.0)
    m.call(0x31BFD4)
    want = expected_control(m)
    check('C8 release/re-aim reseeds both units', near(m.rf(CONTROL), want) and
          near(m.rf(AIM), want * NORM),
          f'+28 {m.rf(CONTROL):.7f} aim {m.rf(AIM):.7f}')

    # Both clamp limits: the target is far above/below the torso, so gain*angle
    # would exceed +/-pi/2.
    m = M(base, module); wire(m); set_origin(m, -2000.0)
    m.set_view(0.0, math.radians(60.0), 1000.0)
    m.call(0x31BFD4)
    want = expected_control(m)
    check('C8 positive control clamp +/-pi/2',
          near(m.rf(CONTROL), want) and near(want, math.pi / 2, 2e-6) and
          near(m.rf(AIM), want * NORM),
          f'+28 {m.rf(CONTROL):.7f} want {want:.7f}')

    m = M(base, module); wire(m); set_origin(m, 2000.0)
    m.set_view(0.0, math.radians(-60.0), 1000.0)
    m.call(0x31BFD4)
    want = expected_control(m)
    check('C8 negative control clamp -pi/2',
          near(m.rf(CONTROL), want) and near(want, -math.pi / 2, 2e-6) and
          near(m.rf(AIM), want * NORM),
          f'+28 {m.rf(CONTROL):.7f} want {want:.7f}')

    # Validation failures must not publish either unit (fail closed).
    cases = (
        ('null wstate', lambda x: x.wq(P + 0x938, 0)),
        ('gun owner mismatch', lambda x: x.wq(GUN + 0x3F8, P + 8)),
        ('controller code mismatch', lambda x: x.wq(MAIN + 0x1265A28, MAIN + HANDGUN)),
        ('owner mismatch', lambda x: x.wq(MAIN + 0x113B398, P + 8)),
        ('release', lambda x: x.wq(MAIN + 0x124EC50, 0)),
    )
    for label, change in cases:
        m = M(base, module); wire(m)
        m.wf(CONTROL, 0.375)
        m.wf(AIM, -0.9)
        change(m)
        m.call(0x31BFD4)
        check(f'C8 {label} fails closed (both units)',
              near(m.rf(CONTROL), 0.375) and near(m.rf(AIM), -0.9))

    # Before/after identity: the fake native call changes exactly one link in
    # wstate -> gun -> owner during 318F50. After returning, C8 must see the
    # object change and publish neither unit.
    before_after = {
        'wstate': [0xD2812709, 0x8B090029, 0xF940012A, 0x9100414A, 0xF900012A,
                   0xB9400BE0, 0xD65F03C0],
        'gun': [0xD2812709, 0x8B090029, 0xF940012A, 0xF9401D4B, 0x9100416B,
                0xF9001D4B, 0xB9400BE0, 0xD65F03C0],
        'owner': [0xD2812709, 0x8B090029, 0xF940012A, 0xF9401D4B, 0xD2807F0C,
                  0x8B0C016C, 0x9100202D, 0xF900018D, 0xB9400BE0, 0xD65F03C0],
    }
    for label, words in before_after.items():
        m = M(base, module); wire(m)
        m.wf(CONTROL, 0.375)
        m.wf(AIM, -0.9)
        m.ww(MAIN + C6.MODDELTA + m.sym['g_c7_pending'], 1)  # stale token must be cleared
        for i, w in enumerate(words):
            m.ww(MAIN + 0x4BEA24 + 4 * i, w)
        m.call(0x31BFD4)
        check(f'C8 before/after {label} change fails closed',
              near(m.rf(CONTROL), 0.375) and near(m.rf(AIM), -0.9))
        check(f'C8 before/after {label} change clears pending tokens',
              pending(m, 'g_special_pending') == 0 and
              pending(m, 'g_c7_pending') == 0 and
              pending(m, 'g_c8_pending') == 0)

    # NaN and Inf inputs are rejected before either seed.
    for label, write in (
        ('NaN target Y', lambda x: x.wf(G + 0x15C, float('nan'))),
        ('Inf target Y', lambda x: x.wf(G + 0x15C, float('inf'))),
        ('Inf player Y', lambda x: x.wf(P + 0xA8, float('inf'))),
        ('Inf horizontal distance',
         lambda x: (x.wf(G + 0x158, float('inf')), x.wf(G + 0x160, float('inf')))),
        ('finite but implausible coordinate',
         lambda x: x.wf(G + 0x158, 1.0e9)),
    ):
        m = M(base, module); wire(m)
        m.wf(CONTROL, 0.375)
        m.wf(AIM, -0.9)
        write(m)
        m.call(0x31BFD4)
        check(f'C8 {label} fails closed (both units)',
              near(m.rf(CONTROL), 0.375) and near(m.rf(AIM), -0.9))

    # Every real special call site, covering both rifle controllers
    # (A=main+0x332CC0, B=main+0x333DF0).
    for site in GRENADE_SITES:
        one_site(base, module, site, GRENADE, 'grenade')
    for site in RIFLE_SITES:
        one_site(base, module, site, RIFLE, 'rifle-A')
        one_site(base, module, site, RIFLE_B, 'rifle-B')

    # C7 stays intact after C8: clear restores AIM/+4, native +8 clears, +28 stays.
    m = M(base, module); wire(m)
    m.call(0x31BFD4)
    control = m.rf(CONTROL)
    pitch = m.rf(AIM)
    m.wf(AIM, 0.3); m.wf(AIM + 4, 0.3); m.wf(AIM + 8, 0.7)
    C7.run(m, 0x31BFE4, 0x31BFEC)
    check('C8 preserves C7 clear restore',
          near(m.rf(AIM), pitch) and near(m.rf(AIM + 4), pitch) and
          m.rf(AIM + 8) == 0.0 and near(m.rf(CONTROL), control))

    print('RESULT', 'FAIL ' + str(C6.FAILS) if C6.FAILS else 'ALL PASS')
    return 1 if C6.FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
