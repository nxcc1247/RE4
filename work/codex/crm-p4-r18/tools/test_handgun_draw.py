"""Exercise the installed native handgun draw and hand-layer capture gates."""
import math
import os
import struct
import sys
from pathlib import Path

from test_c6_special import G, HANDGUN, M, MAIN, P, STOP
from unicorn import arm64_const as arm


def check_mercenary_weapons(package, module):
    """Execute retail module registration and read the same item/type rows as Equip."""
    m = M(package, module)
    u = m.uc
    def word(addr):
        return int.from_bytes(u.mem_read(MAIN + addr, 8), 'little')
    def run(start, target):
        u.reg_write(arm.UC_ARM64_REG_LR, STOP)
        u.emu_start(MAIN + start, target, count=160)
        assert u.reg_read(arm.UC_ARM64_REG_PC) == target

    for got in (0xb27a70, 0xb27d90, 0xb27f90, 0xb27fc8, 0xb27fe0, 0xb28080, 0xb28088,
                0xb28158, 0xb28160, 0xb28168, 0xb28170, 0xb28178, 0xb28268):
        target = word(got)
        assert 0x100000 < target < 0x1400000
        m.wq(MAIN + got, MAIN + target)

    for row, item, slot, actor, init, handler, effect in (
        (0xa07cdc, 0x24, 2, 5, 0x34ea90, 0x31cc60, (0x2e29c0,0x2e29f0,0x39,1)),
        (0xa07ff4, 0x3e, 11, 3, 0x3497a0, 0x3270f0, (0x2da5a8,0x2da5e8,0x48,0)),
        (0xa07fde, 0x52, 28, 4, 0x349560, 0x313790, None),
    ):
        item_id, _, number, variant = struct.unpack('<HBBB', u.mem_read(MAIN + row, 5))
        assert (item_id, number) == (item, slot)
        m.w(G + 0x5034, bytes([number,variant]))
        m.w(G + 0x503c, bytes([actor]))
        m.ww(G + 0x78, 0x40000000)
        run(init, STOP)
        assert word(0x1265a28) == MAIN + handler
        if effect:
            start, finish, bank, sequence = effect
            u.reg_write(arm.UC_ARM64_REG_X8, G)
            u.reg_write(arm.UC_ARM64_REG_X19, m.gun)
            run(start, MAIN + finish)
            assert tuple(u.reg_read(reg) for reg in (arm.UC_ARM64_REG_X0, arm.UC_ARM64_REG_W4,
                         arm.UC_ARM64_REG_W5, arm.UC_ARM64_REG_W7)) == (m.gun, bank, sequence, 10)
    # Longbow has four native phases and no reload entry. The aim table has
    # an idle and three turn/finish substates; each uses the genuine bow FCV.
    assert [word(0xb06a78 + 8*i) for i in range(5)] == [0x3137e0,0x313900,0x3139d0,0x3139f0,0]
    assert [word(0xb06ab8 + 8*i) for i in range(5)] == [0x313e80,0x313f20,0x313f30,0x3140c0,0x314250]
    print('PASS stock Mercenaries items, registration, suppressed handgun/TMP flash arguments and longbow phases')


def main(package, module):
    check_mercenary_weapons(package, module)
    m = M(package, module)
    u = m.uc
    check_upper_body_world(m)
    # PlWepLockRand must retain the equipped weapon's unmodified idle tuning.
    assert bytes(u.mem_read(MAIN + 0x33ecac, 4)) == struct.pack('<I', 0x290226c8)

    def hook(site):
        u.emu_start(MAIN + site, MAIN + site + 4, count=120000)
        assert u.reg_read(arm.UC_ARM64_REG_PC) == MAIN + site + 4

    # Distinguish real native fallthrough from our completion return.
    m.ww(MAIN + 0x2b6400, 0x52800ba0)  # mov w0, #0x5d
    m.ww(MAIN + 0x2b6404, 0xd65f03c0)
    m.w(G + 0x28, bytes([3]))
    m.ww(G + 0x5028, 1200)
    m.wf(G + 0xa4, .5)
    m.wf(P + 0x304, 1.)
    m.w(P + 0x300, struct.pack('<H', 15))

    def draw(frame, finish, handler=HANDGUN, state=0x04010600, held=0x10):
        m.wq(MAIN + 0x1265a28, MAIN + handler)
        m.wq(MAIN + 0x124ec50, held)
        m.ww(P + 0x114, state)
        m.wf(P + 0x2fc, frame)
        m.w(P + 0x27e, b'\x04\0')
        u.reg_write(arm.UC_ARM64_REG_X0, P)
        hook(0x31dc70)
        assert u.reg_read(arm.UC_ARM64_REG_X0) == (5 if finish else 0x5d)
        assert u.mem_read(P + 0x27e, 2) == bytes([5 if finish else 4, 0])
        assert m.rf(P + 0x2fc) == frame

    for actor, flags, stop, accepted in (
        (0, 0, 0, True), (2, 0x1000, 0, True), (2, 0x80000000, 0, True),
        *((actor, 0x40000000, 0, True) for actor in (0, 2, 3, 4, 5)),
        (1, 0, 0, False), (2, 0, 0, False), (2, 0x1000, 0x40000000, False), (3, 0, 0, False),
    ):
        m.w(G + 0x503c, bytes([actor]))
        m.ww(G + 0x78, flags)
        m.ww(G + 0x1a8, stop)
        u.reg_write(arm.UC_ARM64_REG_X20, G)
        saved_indices = [*range(8), *range(9, 18)]
        args = [P + 128, P, G, P + 256, *[0xaabc + i for i in saved_indices[4:]]]
        regs = [getattr(arm, f'UC_ARM64_REG_X{i}') for i in saved_indices]
        for reg, arg in zip(regs, args):
            u.reg_write(reg, arg)
        u.reg_write(arm.UC_ARM64_REG_NZCV, 0xa0000000)
        hook(0x569554)
        assert (u.reg_read(arm.UC_ARM64_REG_X8) == 0) == accepted
        assert [u.reg_read(reg) for reg in regs] == args
        assert u.reg_read(arm.UC_ARM64_REG_NZCV) == 0xa0000000
        for start, finish, result in ((0x586e64, 0x587084, arm.UC_ARM64_REG_X12),
                                      (0x5ae788, 0x5af488, arm.UC_ARM64_REG_X8)):
            u.reg_write(arm.UC_ARM64_REG_X23, G)
            u.reg_write(arm.UC_ARM64_REG_X30, STOP)
            u.reg_write(arm.UC_ARM64_REG_NZCV, 0xa0000000)
            u.emu_start(MAIN + start, MAIN + finish, count=200)
            assert u.reg_read(arm.UC_ARM64_REG_PC) == MAIN + finish
            assert u.reg_read(result) == (0 if accepted else 1)
            assert u.reg_read(arm.UC_ARM64_REG_X30) == STOP
            assert u.reg_read(arm.UC_ARM64_REG_NZCV) == 0xa0000000
        draw(13.5, False)  # key 14 is still a real pose
        draw(14., accepted)  # key 14.5 would blend key 14 with the holstered pose
        draw(14., False, state=0x01010600)
        draw(14., False, held=0)
        draw(14., False, handler=0x332cc0)
    print('PASS shared handgun draw finishes before the outgoing pose wraps, with native fallback')
    print('PASS all eight playable armed roles share hand-layer and early-view gates, with native fallback')
    check_raise_sway(m, hook)
    check_ready_handoff(m)
    check_machine_draw_manual(m)
    check_raised_bore(m)
    check_ready_motion(m, hook)
    check_machine_grip_mixer(m, hook)


def check_upper_body_world(m):
    """Aim is a world-space transform of the current chest and its descendants."""
    u = m.uc
    pose = MAIN + 0xb2cd20
    origin = (12200., -3300., -47000.)
    rotation = (0, 0, 1, 0, 0, 1, 0, 0, -1, 0, 0, 0)
    identity = (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0)
    m.w(pose + 0x70, struct.pack('<12f', *rotation))
    for packed in (False, True):
        stride = 0x1f0 if packed else 0x260
        parts = [P + 0x2000 + stride*i for i in range(6)]
        foreign = P + 0x5000
        chest = parts[2]
        m.w(P + 9, bytes([0x20 if packed else 0]))
        m.w(P + 0x11a, bytes([len(parts)]))
        m.wq(P + 0x108, parts[0])
        originals = {}
        for i, (part, parent) in enumerate(zip(parts+[foreign],
                [P, parts[0], parts[1], chest, parts[3], parts[0], chest])):
            # An unused link in a packed model may still address another object.
            nxt = foreign if packed else (parts[i+1] if i+1 < len(parts) else 0)
            m.wq(part+0x108, nxt if part != foreign else 0)
            m.wq(part+0x78, parent)
            pos = tuple(a+(i-2)*d for a,d in zip(origin, (5, 13, 29)))
            rows = list(identity)
            rows[3::4] = pos
            originals[part] = pos
            m.w(part+0x18, struct.pack('<12f', *rows))
            m.w(part+0x80, struct.pack('<3f', *pos))

        def apply(saved, expect_rotation):
            m.wq(pose + 0x50, saved)
            u.reg_write(arm.UC_ARM64_REG_X0, P)
            u.reg_write(arm.UC_ARM64_REG_X1, pose)
            u.reg_write(arm.UC_ARM64_REG_LR, STOP)
            u.emu_start(MAIN + 0x4fc914, STOP, count=3500)
            assert u.reg_read(arm.UC_ARM64_REG_PC) == STOP
            for i, (part, pos) in enumerate(originals.items()):
                rotated = expect_rotation and i in (2,3,4)
                expect = list(rotation if rotated else identity)
                x,y,z = pos
                a,b,c = origin
                expect[3::4] = (a+z-c, y, c-x+a) if rotated else pos
                rows = struct.unpack('<12f', u.mem_read(part+0x18, 48))
                assert tuple(expect) == rows, (packed, i, expect, rows)
                assert tuple(rows[3::4]) == struct.unpack('<3f', u.mem_read(part+0x80, 12))

        for saved in (0, foreign, 0xfafafafaf0, chest):
            # All three replaced loads keep the original ABI, even when the
            # cached skeleton has been freed and its address is unmapped.
            for site, resume, model, state, joint in (
                (0x4fc914,0x4fc918,0,1,3), (0x5472b8,0x5472bc,19,21,8),
                (0x5527c4,0x5527c8,19,20,22),
            ):
                m.wq(pose+0x50, saved)
                def reg(i): return getattr(arm, f'UC_ARM64_REG_X{i}')
                u.reg_write(reg(model), P)
                u.reg_write(reg(state), pose)
                u.reg_write(reg(9), 0x123456789)
                u.reg_write(reg(10), 0xabcdefab)
                u.reg_write(arm.UC_ARM64_REG_NZCV, 0x90000000)
                regs = [reg(i) for i in range(31) if i != joint]
                regs += [arm.UC_ARM64_REG_SP, arm.UC_ARM64_REG_NZCV]
                before = [u.reg_read(r) for r in regs]
                u.reg_write(arm.UC_ARM64_REG_PC, MAIN+site)
                for _ in range(40):
                    pc = u.reg_read(arm.UC_ARM64_REG_PC)
                    if pc == MAIN+resume: break
                    u.emu_start(pc, STOP, count=1)
                assert u.reg_read(arm.UC_ARM64_REG_PC) == MAIN+resume
                assert u.reg_read(reg(joint)) == (chest if saved == chest else 0)
                changed = [(r, old, u.reg_read(r)) for r,old in zip(regs,before) if u.reg_read(r) != old]
                assert not changed, (hex(site), packed, hex(saved), changed)
            if saved != chest: apply(saved, False)
        apply(chest, True)
    print('PASS linked and packed upper-body joints, world-space origins and stale pose on aim/recoil/fire')


def check_raise_sway(m, hook):
    u = m.uc
    sp = u.reg_read(arm.UC_ARM64_REG_SP)
    muzzle, target = (38120., -32800., -114508.), (27920., -42000., -96408.)
    m.w(sp, struct.pack('<3f', *muzzle))
    m.wf(m.gun + 0x3e0, .1)
    m.wf(m.wstate + 0x28, -.5)
    m.wf(m.wstate + 0x2c, .2)
    m.wq(MAIN + 0x124ec50, 0x10)
    m.wq(MAIN + 0x1265a28, MAIN + HANDGUN)
    m.w(MAIN + 0x113176c, bytes([10]))
    actors = [(0, 0), (2, 0x1000), (2, 0x80000000)]
    actors += [(actor, 0x40000000) for actor in (0, 2, 3, 4, 5)]

    def sample(pitch, yaw, state, gun):
        m.ww(P + 0x114, state)
        m.wf(MAIN + 0x1265a0c, (-.5 + pitch) / (math.pi/2))
        m.wf(P + 0x524, .2 + yaw)
        m.w(sp + 0x20, struct.pack('<4f', *target, 42.))
        u.reg_write(arm.UC_ARM64_REG_X19, gun)
        u.reg_write(arm.UC_ARM64_REG_X20, P)
        hook(0x4e9ae8)
        assert u.reg_read(arm.UC_ARM64_REG_X0) == u.reg_read(arm.UC_ARM64_REG_SP) == sp
        assert len(u.mem_read(sp, 12)) == 12 and tuple(struct.unpack('<3f', u.mem_read(sp,12))) == muzzle
        point = struct.unpack('<4f', u.mem_read(sp + 0x20, 16))
        assert point[3] == 42.
        return point[:3]

    def direction(point):
        x, y, z = (v-s for v,s in zip(point,muzzle))
        return math.atan2(x,z), math.atan2(y,math.hypot(x,z))

    base_yaw, base_pitch = direction(target)
    m.ww(G + 0x1a8, 0)
    for actor, flags in actors:
        m.w(G + 0x503c, bytes([actor]))
        m.ww(G + 0x78, flags)
        for yaw, pitch in ((.02,.03),(-.02,-.03),(-.02,.03)):
            # Same sway from the first visible laser through the ready blend.
            for state in (0x04010600, 0x01010600):
                point = sample(pitch, yaw, state, m.gun)
                actual_yaw, actual_pitch = direction(point)
                assert abs(actual_yaw-base_yaw-yaw) < .00001
                assert abs(actual_pitch-base_pitch-pitch/1.34) < .00001
                assert abs(math.dist(muzzle, target)-math.dist(muzzle, point)) < .05
    assert sample(.03, .02, 0x00020600, m.gun) == target  # recoil owns the firing pose
    assert sample(.03, .02, 0x01010600, m.gun+4) == target
    assert sample(.03, .5, 0x01010600, m.gun) == target  # aim centre hasn't been seeded
    m.w(G + 0x503c, bytes([1]))
    m.ww(G + 0x78, 0)
    assert sample(.03, .02, 0x01010600, m.gun) == target
    print('PASS early bore solve preserves signed stock weapon sway from first laser to ready in all armed roles')


def check_raised_bore(m):
    """Run the real warm quaternion solver and its separate blend weight."""
    u=m.uc
    pose, stack = MAIN + 0xb2cd20, u.reg_read(arm.UC_ARM64_REG_SP)
    def vec(addr, v):
        m.w(addr,struct.pack('<4f',*v,0.))
    def direction(deg):
        a=math.radians(deg)
        return (0., math.sin(a), math.cos(a))
    def trial(frame, bore, goal, slot=11, substate=0, expected=True, serial=1, handler=0x3270f0,
              pose_phase=2):
        origin=(1427.,832.,-581.)
        def point(deg):
            return tuple(a+9000*b for a,b in zip(origin,direction(deg)))
        m.w(G+0x503c,b'\0');m.ww(G+0x78,0);m.ww(G+0x1a8,0);m.w(G+0x28,b'\3')
        m.w(G+0x5034,bytes([slot]));m.w(MAIN+0x113176c,bytes([10]));m.wq(MAIN+0x124ec50,0x10)
        m.wq(MAIN+0x1265a28,MAIN+handler);m.ww(P+0x114,0x600 | (substate<<16))
        m.wf(P+0x2fc,frame);m.wq(pose,P);m.wq(pose+8,m.gun);m.ww(pose+0x18,pose_phase);m.ww(pose+0x1c,serial)
        if frame == 0 and substate == 0 and expected:
            from test_c6_special import MODDELTA
            u.reg_write(arm.UC_ARM64_REG_X0,MAIN)
            u.reg_write(arm.UC_ARM64_REG_X1,P)
            sight_y = direction(goal)[1]
            u.reg_write(arm.UC_ARM64_REG_S0, struct.unpack('<I', struct.pack('<f', sight_y))[0])
            u.reg_write(arm.UC_ARM64_REG_LR,STOP)
            u.emu_start(MAIN+MODDELTA+m.sym['crm_begin_raise_grip'],STOP,count=500)
        vec(stack,origin);vec(stack+16,point(bore));vec(stack+32,point(goal));vec(stack+64,origin)
        for i,v in ((0,stack),(1,stack+16),(2,stack+64),(3,stack+32),(5,1),(19,P),(20,pose),(21,m.gun),(22,P+0x1000),(23,stack+64)):
            u.reg_write(getattr(arm,'UC_ARM64_REG_X'+str(i)),v)
        u.reg_write(arm.UC_ARM64_REG_LR,STOP)
        u.emu_start(MAIN+0x539a54,MAIN+0x539a58,count=1500)
        assert u.reg_read(arm.UC_ARM64_REG_PC)==MAIN+0x539a58
        assert u.reg_read(arm.UC_ARM64_REG_W0)==1 and bool(u.reg_read(arm.UC_ARM64_REG_X23))==expected
        q=struct.unpack('<4f',u.reg_read(arm.UC_ARM64_REG_Q17).to_bytes(16,'little'))
        aim=bore+math.degrees(2*math.atan2(-q[0],q[3]))
        assert abs(q[1])+abs(q[2])<1e-4
        u.reg_write(arm.UC_ARM64_REG_S0,struct.unpack('<I',struct.pack('<f',.25))[0])
        u.emu_start(MAIN+0x540818,MAIN+0x54081c,count=100)
        assert u.reg_read(arm.UC_ARM64_REG_PC)==MAIN+0x54081c
        weight=struct.unpack('<f',u.reg_read(arm.UC_ARM64_REG_S0).to_bytes(4,'little'))[0]
        assert weight==(1. if expected else .25)
        return aim

    # In each draw the native grip first turns in the wrong direction. The
    # world ray must still progress from its initial direction to the live
    # target, including subsequent native ready and return to another gun.
    for slot in (11,12):
        for sign in (-1,1):
            target, start = sign*41., sign*11.
            ticket=slot*100+sign
            course=[trial(i*.5,sign*b,target,slot,serial=ticket)
                    for i,b in enumerate((11,10,8,5,2,0,2,5,9,14,19,22,30))]
            assert abs(course[0]-start)<.002 and abs(course[-1]-target)<.002
            assert all(sign*(b-a)>=-.002 for a,b in zip(course,course[1:])),course
            assert abs(trial(0.,13.,target,slot,substate=1,serial=ticket)-target)<.002
        # Change the target with the stick halfway through this same draw.
        serial = 12000 + slot
        trial(0., -20., -40., slot, serial=serial)
        assert abs(trial(3., 1., -24., slot, serial=serial) + 22.) < .002
        assert abs(trial(6., 1., -15., slot, serial=serial) + 15.) < .002
        trial(0.,13.,20.,slot,substate=2,expected=False)
    # The handgun exposes its first laser at four native FCV units.
    duration = 4.
    for slot in (1,2,3,4,5,6,15):
        ticket = 13000 + slot
        target = -38.
        course = [trial(i*.5, 5.-i, target, slot, serial=ticket, handler=HANDGUN)
                  for i in range(int(2*duration)+1)]
        assert abs(course[0]-5.) < .003 and abs(course[-1]-target) < .003
        assert all(b <= a+.002 for a,b in zip(course,course[1:])), (slot,course)
        assert abs(course[int(duration)]+16.5) < .003
        assert abs(trial(duration, 8., target, slot, substate=1, serial=ticket, handler=HANDGUN)-target)<.003
        trial(2., 8., target, slot, substate=2, serial=ticket, handler=HANDGUN, expected=False)
        for phase in (3, 4):
            trial(duration+1., 8., target, slot, substate=1, serial=ticket,
                  handler=HANDGUN, pose_phase=phase, expected=False)

    # Without a registered handgun/SMG draw, each shotgun animation keeps
    # its native chest blend and grip through the first laser and ready.
    for slot in (7,8,33,48):
        for frame, substate in ((0.,0),(5.,0),(10.,0),(11.,1)):
            trial(frame, 8., -38., slot, substate=substate, serial=13000+slot,
                  handler=0x3351a0, expected=False)

    # Only the active handgun may take the native (live) marker in place
    # of Leon's measured ready grip, including while its file and room persist.
    trial(0.,15.,25.,slot=3,serial=14551,handler=HANDGUN)
    def calibration(serial, must_use_static):
        m.ww(pose+0x1c,serial)
        u.reg_write(arm.UC_ARM64_REG_X0,P)
        u.reg_write(arm.UC_ARM64_REG_X1,stack)
        u.reg_write(arm.UC_ARM64_REG_X8,G)
        u.reg_write(arm.UC_ARM64_REG_LR,STOP)
        finish = MAIN + 0x55ca54 if must_use_static else STOP
        u.emu_start(MAIN+0x55a244,finish,count=1000)
        assert u.reg_read(arm.UC_ARM64_REG_PC)==finish
        if not must_use_static:
            assert u.reg_read(arm.UC_ARM64_REG_W0)==0
    calibration(14551,False)
    calibration(14552,True)
    trial(0.,13.,20.,slot=2,handler=HANDGUN,expected=False)
    trial(2.,13.,20.,substate=1,serial=99991,expected=False)
    print('PASS handgun and Wep11 bore handoff, native shotgun blend, first-ready and fire fallbacks')


def check_ready_handoff(m):
    u = m.uc
    capture = MAIN + 0xb2cd20
    handoff, timer = MAIN + 0x51e1d4, MAIN + 0x51dbb8
    solve, cancel = MAIN + 0x4e2d08, MAIN + 0x4fb264
    for state, remaining, manual, hand, aim, destination in (
        (0x01010600, 2, 0, 0, 0, solve), (0x01010600, 2, 1, 0, 42, solve),
        (0x01010600, 1, 1, 0, 42, solve), (0x01010600, 0, 1, 0, 42, cancel),
        (0x04010600, 2, 1, 0, 42, cancel), (0x00020600, 2, 1, 0, 42, cancel),
        (0x01010600, 2, 1, 41, 0, cancel), (0x01010600, 2, 1, 0, 41, cancel),
        (0x01010600, 0, 1, 42, 0, solve),  # already accepted by the hand layer
    ):
        m.ww(P + 0x114, state)
        m.w(P + 0x309, bytes([remaining]))
        u.reg_write(arm.UC_ARM64_REG_X20, P)
        u.reg_write(arm.UC_ARM64_REG_X21, capture)
        m.ww(capture + 0x1c, 42)
        m.ww(MAIN + 0xb2cf60, hand)
        m.ww(MAIN + 0xb2cf70, aim)
        u.reg_write(arm.UC_ARM64_REG_W8, manual)
        u.reg_write(arm.UC_ARM64_REG_NZCV, 0xb0000000)
        u.emu_start(MAIN + 0x4e2d04, destination, count=96)
        assert u.reg_read(arm.UC_ARM64_REG_PC) == destination
        assert u.reg_read(arm.UC_ARM64_REG_W8) == manual
        assert u.reg_read(arm.UC_ARM64_REG_X20) == P
        assert u.reg_read(arm.UC_ARM64_REG_NZCV) == 0xb0000000
    for state, remaining, manual, destination in (
        (0x01010600, 2, 1, STOP), (0x01010600, 1, 1, STOP),
        (0x01010600, 1, 0, STOP), (0x01010600, 0, 1, handoff),
        (0x01010600, 0, 0, timer), (0x00020600, 3, 1, handoff),
    ):
        m.ww(P + 0x114, state)
        m.w(P + 0x309, bytes([remaining]))
        m.wq(MAIN + 0x124ec50, 0x110)
        registers = ((arm.UC_ARM64_REG_X8, capture), (arm.UC_ARM64_REG_X9, P),
                     (arm.UC_ARM64_REG_W13, manual), (arm.UC_ARM64_REG_S1, 0x41400000),
                     (arm.UC_ARM64_REG_LR, STOP), (arm.UC_ARM64_REG_NZCV, 0xb0000000))
        for reg, value in registers:
            u.reg_write(reg, value)
        u.emu_start(MAIN + 0x51dbb4, destination, count=32)
        assert u.reg_read(arm.UC_ARM64_REG_PC) == destination
        assert all(u.reg_read(reg) == value for reg, value in registers)
        assert m.uc.mem_read(MAIN + 0x124ec50, 8) == struct.pack('<Q', 0x110)
    print('PASS shared ready pose stays calibrated while its native blend is active; fire and inputs survive')


def check_machine_draw_manual(m):
    u = m.uc
    capture = MAIN + 0xb2cd20
    # The first four TMP rows follow Leon's slot-20 draw with the stick held.
    # HUNK's equipped TMP shares this controller; Matilda has a separate one.
    for handler, slot, phase, state, blend, expected in (
        (0x3270f0, 11, 1, 0x00000600, 0, 0),
        (0x3270f0, 11, 2, 0x01000600, 0, 0),
        (0x3270f0, 11, 2, 0x04010600, 0, 0),
        (0x3270f0, 11, 3, 0x00010600, 0, 0),
        (0x3270f0, 11, 3, 0x01010600, 2, 0),
        (0x3270f0, 11, 3, 0x01010600, 0, 1),
        (0x3270f0, 11, 4, 0x01010600, 0, 1),
        (0x3270f0, 11, 3, 0x00020600, 2, 1),
        (0x3452d0, 0x11, 2, 0x04010600, 0, 1),
        (HANDGUN, 3, 2, 0x04010600, 0, 1),
        (0x3351a0, 7, 2, 0x04010600, 0, 1),
    ):
        m.wq(MAIN + 0x1265a28, MAIN + handler)
        m.w(G + 0x5034, bytes([slot]))
        m.ww(P + 0x114, state)
        m.w(P + 0x309, bytes([blend]))
        m.ww(capture + 0x18, phase)
        m.ww(capture + 0x4c, 0)
        for reg, value in ((arm.UC_ARM64_REG_X8, capture), (arm.UC_ARM64_REG_X9, P),
                           (arm.UC_ARM64_REG_X11, G)):
            u.reg_write(reg, value)
        u.emu_start(MAIN + 0x519078, MAIN + 0x519d18, count=40)
        assert u.reg_read(arm.UC_ARM64_REG_PC) == MAIN + 0x519d18
        assert bytes(u.mem_read(capture + 0x4c, 4)) == struct.pack('<I', expected)
        if phase == 2 and slot == 11:
            # Execute the real first-beam decision without a handgun ticket.
            m.ww(MAIN + 0xb2cf60, 0)
            u.reg_write(arm.UC_ARM64_REG_W8, expected)
            u.reg_write(arm.UC_ARM64_REG_X21, capture)
            u.emu_start(MAIN + 0x4e2d04, MAIN + 0x4e2d08, count=25)
            assert u.reg_read(arm.UC_ARM64_REG_PC) == MAIN + 0x4e2d08
    print('PASS early machine-gun input preserves first-beam alignment through the ready blend')


def motion_archive(name):
    for variable in ('CRM_MOTION_ASSETS', 'CRM_ADA_ASSETS'):
        directory = os.environ.get(variable)
        if directory:
            path = Path(directory) / (name + '.udas')
            if path.is_file():
                return path
    return None


def check_machine_grip_mixer(m, hook):
    from test_c6_special import MODDELTA
    u = m.uc
    arc = G + 0x40000
    u.mem_map(arc,0x100000)
    capture = MAIN + MODDELTA + m.sym['draw_view']
    m.ww(G + 0x28,3)
    m.ww(G + 0x5028,1200)
    m.ww(G + 0x1a8,0)
    m.ww(G + 0x78,0)
    m.w(G + 0x503c,b'\0')
    m.w(P + 0x11a,bytes([119]))
    m.ww(MAIN + 0xb2cc4c,1)
    m.ww(MAIN + 0xb2c7e0,52)
    m.wq(MAIN + 0x1265a28,MAIN + 0x3270f0)
    m.wq(MAIN + 0x124ec50,0x10)
    m.wq(G + 0x58,arc)
    m.ww(G + 0x5020,0x103)
    m.ww(P + 0x114,0x600)
    m.w(capture,struct.pack('<4Q3I',G,P,m.gun,MAIN+0x3270f0,0x103,1,52))
    m.wf(capture+60,-.5)  # captured camera direction Y
    regs=[getattr(arm,f'UC_ARM64_REG_X{i}') for i in range(8)]
    for slot,frames in ((11,12),(12,15)):
        path = motion_archive(f'wep{slot}')
        if path is None:
            print(f'SKIP optional retail wep{slot}.udas (set CRM_MOTION_ASSETS)')
            continue
        archive=path.read_bytes()
        archive=archive[struct.unpack_from('<I',archive,0x2c)[0]:]
        m.w(arc,archive)
        m.w(G+0x5034,bytes([slot]))
        draw=arc+struct.unpack_from('<I',archive,0x68)[0]
        ready=arc+struct.unpack_from('<I',archive,0x6c)[0]
        args=[P+0x400,P,draw,draw,draw,0,3,0]
        for elevation in (-.5, -.09, -.08, 0., .08, .09, .3):
            m.wf(capture+60,elevation)
            for site in (0x327da8,0x327dfc):
                for r,v in zip(regs,args):u.reg_write(r,v)
                m.w(P + 0x300,struct.pack('<H',70))
                hook(site)
                assert [u.reg_read(r) for r in regs[2:8]]==[ready,ready,ready,0,24,0], (slot,hex(site),elevation)
                assert struct.unpack('<H',u.mem_read(P+0x300,2))[0]==frames
        m.wf(capture+60,-.5)
        # A mismatched archive or stale handoff keeps the original mixer.
        m.ww(arc + 0x7c,0)
        for r,v in zip(regs,args):u.reg_write(r,v)
        m.w(P+0x300,struct.pack('<H',70))
        hook(0x327da8)
        assert [u.reg_read(r) for r in regs[2:8]]==args[2:]
        assert struct.unpack('<H',u.mem_read(P+0x300,2))[0]==70
        print(f'PASS retail wep{slot} ready pose bank and original {frames}-frame timer through both draw entries')

    # Start at the two installed caller sites with each ordinary retail FCV.
    # Preserve its authored draw, event pointer, and action timer, and carry
    # the capture serial into the world-space solver even on mixed layouts.
    pose, scratch = MAIN + 0xb2cd20, P + 0x16000
    target_solver = MAIN + MODDELTA + m.sym['crm_raise_grip_target']
    m.wq(pose,P)
    m.wq(pose+8,m.gun)
    m.ww(pose+0x10,0x103)
    m.ww(pose+0x14,1)
    m.ww(pose+0x18,1)
    m.w(MAIN+0x113176c,bytes([10]))
    m.wq(m.gun+0x3f8,P)
    for handler, slots, base, sites, duration in (
        (HANDGUN, (1,2,3,4,5,6,15), 0x88, (0x31d6a8,0x31d738), 4.),
        (0x3351a0, (7,8,33,48), 0x60, (0x335d44,0x335dd4), 10.),
    ):
        m.wq(MAIN + 0x1265a28,MAIN+handler)
        m.wq(capture+24,MAIN+handler)
        for slot in slots:
            path = motion_archive(f'wep{slot:02d}')
            if not path:
                print(f'SKIP optional ordinary bank wep{slot:02d}.udas (set CRM_MOTION_ASSETS)')
                continue
            archive = path.read_bytes()
            archive = archive[struct.unpack_from('<I', archive, 0x2c)[0]:]
            m.w(arc, archive)
            m.w(G + 0x5034, bytes([slot]))
            draw = arc + struct.unpack_from('<I', archive, base)[0]
            overrides_grip = handler == HANDGUN and slot not in (1, 2, 3, 4)
            if handler == 0x3351a0:
                hi, lo = (arc + struct.unpack_from('<I',archive,k)[0] for k in (0x80,0x88))
                for site in sites:
                    for angles in ((draw,draw),(hi,lo)):
                        args = [P+0x400,P,draw,*angles,0,3,0]
                        for r,v in zip(regs,args):
                            u.reg_write(r,v)
                        m.w(P+0x300, struct.pack('<H',71))
                        hook(site)
                        expected = [draw,hi,lo,0,8,0] if slot == 8 else [draw,*angles,0,36,0]
                        assert [u.reg_read(r) for r in regs[2:]] == expected, (slot,hex(site))
                        assert struct.unpack('<H',u.mem_read(P+0x300,2))[0] == 71
            for i,site in enumerate(sites):
                serial = 20000 + 2*slot+i
                m.ww(pose+0x1c, serial)
                args=[P+0x400,P,draw,draw,draw,P+0x600,3,0]
                for r,v in zip(regs,args):
                    u.reg_write(r,v)
                m.w(P+0x300, struct.pack('<H',71))
                hook(site)
                assert u.reg_read(regs[2])==draw and u.reg_read(regs[5])==args[5]
                assert int.from_bytes(u.mem_read(P+0x300,2),'little')==71
                m.ww(pose+0x18,2)
                m.w(scratch,struct.pack('<4f',0.,0.,0.,0.))
                m.w(scratch+16,struct.pack('<4f',0.,0.,3000.,0.))
                for frame,expected in ((0.,0.),(duration/2.,-15.),(duration,-30.)):
                    m.wf(P+0x2fc,frame)
                    m.w(scratch+32,struct.pack('<4f',0.,-1500.,2598.0762,0.))
                    for r,v in zip(regs,(MAIN,P,m.gun,pose,scratch,scratch+16,scratch+32)):
                        u.reg_write(r,v)
                    u.reg_write(arm.UC_ARM64_REG_LR,STOP)
                    u.emu_start(target_solver,STOP,count=2000)
                    assert u.reg_read(regs[0])==int(overrides_grip), (slot,hex(site),frame)
                    _,y,z=struct.unpack('<3f',u.mem_read(scratch+32,12))
                    assert abs(math.degrees(math.atan2(y,z))-(expected if overrides_grip else -30.))<.002
                m.ww(pose+0x18,1)
            grip = f'{duration:g}-frame bore handoff' if overrides_grip else 'previous draw grip'
            print(f'PASS retail wep{slot:02d} draw and event tracks, owner, and {grip}')



def check_ready_motion(m, hook):
    u = m.uc
    arc = P + 0x11000
    # Retain the real caller's register and stack arguments at the native FCV
    # initializer. Both Ada archives have the exact same draw and ready clips.
    m.ww(MAIN + 0x318f50, 0xd65f03c0)
    m.wq(G + 0x58, arc)
    m.wq(MAIN + 0xb2cd20, P)
    m.wq(MAIN + 0xb2cd28, m.gun)
    m.ww(MAIN + 0xb2cd38, 1)
    m.ww(MAIN + 0xb2cd3c, 45)
    m.ww(MAIN + 0xb2cf60, 45)
    m.wq(MAIN + 0x1265a28, MAIN + HANDGUN)
    m.w(G + 0x503c, b'\2')
    m.ww(G + 0x78, 0x1000)
    m.ww(G + 0x1a8, 0)
    m.ww(P + 0x114, 0x600)
    draw, event, ready = 0x200, 0x1100, 0x1200
    m.w(P + 0x11a, bytes([26]))
    m.ww(arc, 60)
    for index, offset in ((0x88, draw), (0x8c, event), (0x98, ready), (0x9c, ready + 5728)):
        m.ww(arc + index, offset)
    m.w(arc + event, struct.pack('<H', 15))
    regs = [getattr(arm, f'UC_ARM64_REG_X{i}') for i in range(8)]
    sp = u.reg_read(arm.UC_ARM64_REG_SP)
    stack_data = bytes(u.mem_read(sp, 16))

    def init(site, changed, alternate=False):
        args = [P + 0x400, P, arc + draw, arc + draw, arc + draw, arc + event, 3, 0]
        if alternate:
            args[3] = arc + ready
        for reg, value in zip(regs, args):
            u.reg_write(reg, value)
        hook(site)
        if changed:
            args[2:5] = [arc + ready] * 3
            args[6] = 8
        assert [u.reg_read(reg) for reg in regs] == args
        assert u.reg_read(arm.UC_ARM64_REG_SP) == sp and u.mem_read(sp, 16) == stack_data

    for site in (0x31d6a8, 0x31d738):
        init(site, False)  # matching sizes alone must not accept a replacement

    def bits(value):
        return int.from_bytes(struct.pack('<f', value), 'little')

    def weight(expected):
        for reg, value in ((arm.UC_ARM64_REG_X19, P), (arm.UC_ARM64_REG_X20, MAIN + 0xb2cd20),
                           (arm.UC_ARM64_REG_X21, m.gun), (arm.UC_ARM64_REG_S0, bits(.25))):
            u.reg_write(reg, value)
        hook(0x540818)
        assert u.reg_read(arm.UC_ARM64_REG_S0) == bits(expected)
        assert u.reg_read(arm.UC_ARM64_REG_S1) == bits(2 * expected)

    weight(.25)
    for name, story in (('wep54', 0x1000), ('wep38', 0x80000000)):
        path = motion_archive(name)
        if path is None:
            print(f'SKIP optional native {name} FCV replay (set CRM_MOTION_ASSETS or CRM_ADA_ASSETS)')
            continue
        data = path.read_bytes()
        file_arc = data[struct.unpack_from('<I', data, 0x2c)[0]:]
        for index, addr, size in ((0x88, draw, 3840), (0x98, ready, 5728)):
            start, = struct.unpack_from('<I', file_arc, index)
            m.w(arc + addr, file_arc[start:start + size])
        m.ww(G + 0x78, story)
        for site in (0x31d6a8, 0x31d738):
            init(site, True)
            weight(0.)
            init(site, False, alternate=True)
        # Ready is relocated at first use. The stock draw may also already
        # have been decoded when the player changes weapons or reloads a save.
        for part, table, count in ((ready, 80, 24), (draw, 76, 22)):
            for channel in range(count):
                field = arc + part + table + 8 * channel
                relative, = struct.unpack('<Q', u.mem_read(field, 8))
                m.wq(field, arc + part + relative)
            for site in (0x31d6a8, 0x31d738):
                init(site, True)
                weight(0.)
        m.ww(MAIN + 0xb2cd3c, 46)
        weight(.25)
        init(0x31d6a8, False)
        m.ww(MAIN + 0xb2cd3c, 45)
        for changed in (arc + draw + 325, arc + ready + 1752, arc + ready + 80):
            saved = bytes(u.mem_read(changed, 1))
            m.w(changed, bytes([saved[0] ^ 1]))
            init(0x31d6a8, False)
            weight(.25)
            m.w(changed, saved)
        print(f'PASS {name} raw and relocated FCVs, retained events, changed curves and stale ownership')


if __name__ == '__main__':
    main(*map(Path, sys.argv[1:]))
