"""C9 ANCHOR takeover regression at the real display-copy boundary.

The module under Unicorn is the real payload: the session is started by the real
318F50 call-boundary wrapper from the prepress shown ray, every frame below is one
real crm_display_hook camera copy (ret 0xE24, the last copy of a frame, which is
what sets camera_tick), and the takeover decision uses the shipped
right_camera_vector helper in the patched main image (main+0x2B5A68) with its own
layout mapping (main+B25DD0 / main+B25DA8) and its own radial dead zone.  Nothing
here re-implements the PAD read, the layout mapping or the dead zone, and no test
mocks an "active" value: the stick is written as real s8 PAD bytes and the helper
decides.

Defect under test: CRM_SV_ANCHOR only left on a change of the native *vertical*
control (wstate+0x28) or on a fully settled native camera.  A held horizontal aim
input moves the native yaw every frame and never touches wstate+0x28, so the
anchor stayed pinned to the prepress target for the 90-frame cap: the picture
ignored the player's turn for 1.5 s.  The same code also folded the triggering
frame's own native step into the recalibrated offset, so the first frame of an
input produced no picture motion at all.

This test fails on the unfixed module and passes on the fixed one.
"""
import math
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, r'D:\CodexWork\RE4-v1.1\pydeps')
sys.path.insert(0, r'D:\CodexWork\ns版生化危机4现代操作\work\codex\pydeps')
from unicorn.arm64_const import UC_ARM64_REG_X0, UC_ARM64_REG_X30

from test_c6_special import MAIN, P, G
import test_c9_special_view as T9
from test_c9_special_view import C9, check, near, r2d, d2r, FAILS

CRM_SV_ANCHOR = 1
CRM_SV_RELATIVE = 2
RIGHT_ENTRY = 0x2B5A68
RIGHT_LAYOUT_PTR = 0xB25DD0
RIGHT_PAD_PTR = 0xB25DA8
PAD = P + 0x18000
LAYOUT = P + 0x1C000


def fixture(m, layout=0, x=0, y=0):
    """Real PAD bytes + real pointer table for the shipped helper."""
    m.uc.mem_write(PAD, bytes(0x200))
    m.uc.mem_write(LAYOUT, struct.pack('<i', layout))
    m.uc.mem_write(PAD + (0xC0 if layout == 1 else 8), struct.pack('<bb', x, y))
    m.wq(MAIN + RIGHT_LAYOUT_PTR, LAYOUT)
    m.wq(MAIN + RIGHT_PAD_PTR, PAD)
    m.ww(MAIN + 0xB2CCC0, 0)          # no published poll pair -> native PAD fallback


def arm(base, module, shown_yaw=21.4, shown_pitch=17.4,
        native_yaw=30.0, native_pitch=12.0):
    """Start a real session through the real press path."""
    m = C9(base, module)
    m.set_ctrl(0x31B9F0)
    m.set_aim(False)
    m.set_g(0.0, 0.0)
    m.display(1, d2r(shown_yaw), d2r(shown_pitch))
    m.wq(MAIN + 0x124EC50, 0x10)
    m.w(P + 0x114, bytes([0, 0, 0, 0]))
    m.tick()
    m.set_aim(True, phase=0, sub=1)
    m.set_g(d2r(native_yaw), d2r(native_pitch))
    m.ray_result = 0
    m.call(0x31BFD4)
    return m


def frame(m, yaw, pitch, state=2):
    """One real display copy of one camera frame -> (display yaw, pitch) in deg."""
    y, p, _ = m.display(state, d2r(yaw), d2r(pitch))
    return y, p


def helper(m):
    """Call the shipped helper directly through the module's own ABI expectations."""
    uc = m.uc
    uc.reg_write(UC_ARM64_REG_X30, 0xF000000)
    uc.emu_start(MAIN + RIGHT_ENTRY, 0xF000000, count=4000)
    return uc.reg_read(UC_ARM64_REG_X0)


def test_stick_holds_then_takes_over(base, module):
    m = arm(base, module)
    if not m.active():
        check('stick session armed', False)
        return
    fixture(m, 0, 0, 0)
    # The helper itself: neutral and just-inside-deadzone are not input.
    check('helper neutral is not input', helper(m) == 0)
    fixture(m, 0, 7, 0)
    check('helper dead-zone 7/63 is not input', helper(m) == 0)
    fixture(m, 0, 30, 0)
    check('helper right 30/63 is input', helper(m) == 1)
    fixture(m, 0, -30, 0)
    check('helper left -30/63 is input', helper(m) == 1)
    fixture(m, 0, 0, 30)
    check('helper up 30/63 is input', helper(m) == 1)

    # Native yaw moves every frame (the automatic ready camera), no stick.
    fixture(m, 0, 0, 0)
    y = 30.0
    held = 0
    for f in range(8):
        dy, dp = frame(m, y, 12.0)
        if m.phase() != CRM_SV_ANCHOR or not near(dy, 21.4, 0.1):
            held = f + 1
            break
        y += 1.5
    check('native yaw motion alone keeps the inherit', held == 0,
          'left anchor at %d' % held)

    # Same native motion, real right stick: the frame that first reports input
    # must hand over and show its own native pitch step.
    fixture(m, 0, 30, 0)
    dy, dp = frame(m, y, 10.0)
    check('held +yaw stick hands over on its first frame',
          m.phase() == CRM_SV_RELATIVE, 'phase=%d' % m.phase())
    check('takeover frame shows its own native yaw/pitch step',
          near(dy, 22.9, 0.1) and near(dp, 15.4, 0.1),
          'yaw %.3f pitch %.3f' % (dy, dp))
    # Constant offset afterwards: one native step, one display step.
    a0, b0 = frame(m, y, 10.0)
    a1, b1 = frame(m, y + 2.0, 10.0)
    check('after takeover the picture follows native 1:1',
          near(a1 - a0, 2.0, 0.05) and near(b1, b0, 0.02),
          'd=%.3f b=%.2f' % (a1 - a0, b0))
    for k in range(5):
        y += 3.0
        a1, b1 = frame(m, y, 10.0)
    check('after takeover the picture is not pinned', abs(a1 - 21.4) > 8.0,
          'a1=%.2f' % a1)


def test_directions(base, module):
    for label, layout, x, y in (('left -30', 0, -30, 0),
                                ('up +30', 0, 0, 30),
                                ('alternate layout right +30', 1, 30, 0)):
        m = arm(base, module)
        fixture(m, layout, 0, 0)
        frame(m, 30.0, 12.0)
        frame(m, 31.5, 12.0)
        check(label + ': anchored while neutral', m.phase() == CRM_SV_ANCHOR)
        fixture(m, layout, x, y)
        dy, dp = frame(m, 33.0, 10.5)
        check(label + ': hands over at once', m.phase() == CRM_SV_RELATIVE,
              'phase=%d' % m.phase())
        check(label + ': takeover frame shows its native yaw/pitch step',
              near(dy, 22.9, 0.1) and near(dy - 21.4, 1.5, 0.1)
              and near(dp, 15.9, 0.1), 'yaw %.3f pitch %.3f' % (dy, dp))


def test_timeout_keeps_view_then_follows(base, module):
    """Neutral PAD, native yaw moving every frame: the 90-frame timeout must keep
    the current shown view; only the next frame may follow native motion."""
    m = arm(base, module)
    fixture(m, 0, 0, 0)
    y = 30.0
    timed = 0
    dy, dp = 0.0, 0.0
    for f in range(95):
        dy, dp = frame(m, y, 12.0)
        if m.phase() == CRM_SV_RELATIVE:
            timed = f + 1
            break
        if not (near(dy, 21.4, 0.1) and near(dp, 17.4, 0.1)):
            check('neutral native motion holds the shown view', False,
                  'frame %d %.3f/%.3f' % (f + 1, dy, dp))
            return
        y += 1.5
    check('neutral native motion times out at the 90-frame cap', timed == 90,
          'timed=%d' % timed)
    check('timeout frame keeps the shown view',
          near(dy, 21.4, 0.1) and near(dp, 17.4, 0.1), '%.3f/%.3f' % (dy, dp))
    dy2, dp2 = frame(m, y + 1.5, 12.0)
    check('frame after the timeout follows native yaw',
          near(dy2 - dy, 1.5, 0.1) and near(dp2, dp, 0.1),
          'dyaw %.3f pitch %.3f' % (dy2 - dy, dp2))


def test_stick_already_held_at_press(base, module):
    m = arm(base, module)
    fixture(m, 0, 30, 0)
    dy, dp = frame(m, 31.5, 10.5)
    check('stick held at the press hands over on the first tick',
          m.phase() == CRM_SV_RELATIVE, 'phase=%d' % m.phase())
    # The press-time view (21.4/17.4) is inherited on the first frame: the frame
    # still shows the calibrated prepress target, not the post-raise native one.
    check('first tick inherits the press-time view',
          near(dy, 21.4, 0.1) and near(dp, 17.4, 0.1), '%.3f/%.3f' % (dy, dp))
    dy2, dp2 = frame(m, 33.0, 10.5)
    check('next frame follows the real native delta',
          near(dy2 - dy, 1.5, 0.1) and near(dp2, dp, 0.1),
          'dyaw %.3f pitch %.3f' % (dy2 - dy, dp2))


def test_unusable_helper_is_fail_safe(base, module):
    # No valid layout pointer: the module must not call the helper.
    m = arm(base, module)
    fixture(m, 0, 30, 0)
    m.wq(MAIN + RIGHT_LAYOUT_PTR, 0)
    y = 30.0
    held = 0
    for f in range(20):
        frame(m, y, 12.0)
        if m.phase() != CRM_SV_ANCHOR:
            held = f + 1
            break
        y += 1.5
    check('null layout pointer: no call, no takeover', held == 0, 'left at %d' % held)

    # A different helper than the fingerprinted one must not be called either.
    m = arm(base, module)
    fixture(m, 0, 30, 0)
    m.ww(MAIN + RIGHT_ENTRY, 0xD503201F)
    y = 30.0
    held = 0
    for f in range(20):
        frame(m, y, 12.0)
        if m.phase() != CRM_SV_ANCHOR:
            held = f + 1
            break
        y += 1.5
    check('foreign helper fingerprint: no takeover', held == 0, 'left at %d' % held)


def test_scope_release_repress(base, module):
    m = arm(base, module)
    fixture(m, 0, 0, 0)
    frame(m, 30.0, 12.0)
    m.set_aim(True, phase=1, sub=1, mode=0x11)
    m.tick()
    y, p = frame(m, 50.0, 10.0, state=1)
    check('scope still hands off untouched', near(y, 50.0, 0.05) and near(p, 10.0, 0.05))
    m.set_aim(False)
    m.tick()
    check('release still clears', not m.active())
    y, p = frame(m, -7.0, 12.0, state=1)
    check('release keeps the native camera', near(y, -7.0, 0.2))
    m2 = arm(base, module, shown_yaw=-7.0, shown_pitch=12.0)
    fixture(m2, 0, 0, 0)
    check('re-press arms a new session', m2.active())
    check('re-press body seed uses the new shown yaw',
          near(r2d(m2.rf(P + 0xB4)), -7.0, 0.2), '%.3f' % r2d(m2.rf(P + 0xB4)))


def main():
    base = Path(sys.argv[1]).resolve()
    module = Path(sys.argv[2]).resolve()
    test_stick_holds_then_takes_over(base, module)
    test_directions(base, module)
    test_timeout_keeps_view_then_follows(base, module)
    test_stick_already_held_at_press(base, module)
    test_unusable_helper_is_fail_safe(base, module)
    test_scope_release_repress(base, module)
    print('RESULT', 'FAIL ' + str(FAILS) if FAILS else 'ALL PASS')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
