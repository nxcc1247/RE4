"""Exercise TMP's draw mixer boundary and the two rifle scope constructors on ARM64."""
import math
import os
import struct
import sys
from pathlib import Path

from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as reg
from test_c6_special import G, M, MAIN, MODDELTA, P, STOP


def main(package, module):
    machine = M(package, module)
    u = machine.uc
    machine.ww(G + 0x5028, 1200)
    machine.w(G + 0x28, bytes([3]))
    machine.w(MAIN + 0x113176c, bytes([10]))
    arc, scope = P + 0x11000, P + 0x12000
    machine.wq(G + 0x58, arc)
    machine.ww(arc, 54)
    machine.w(P + 0x11a, bytes([26]))
    def clip(addr, frames, joints=(0, 2, 13)):
        count = len(joints)
        desc = struct.pack('<' + 'H'*count, *([0x5002]*count))
        machine.w(addr, struct.pack('<HB', frames, count) + desc + bytes(joints))
    for index, offset in enumerate(range(0x200, 0xe00, 0x80)):
        machine.ww(arc + 0x68 + 4*index, offset)
        clip(arc + offset, 12 if index == 0 else 40)
    upper, lower = [arc + (0x200 + 0x80*i) for i in (5, 7)]
    pending_hit = None
    def ray(uc, addr, size, data):
        if pending_hit:
            machine.w(uc.reg_read(reg.UC_ARM64_REG_X0), struct.pack('<3f', *pending_hit))
        uc.reg_write(reg.UC_ARM64_REG_X0, int(pending_hit is not None))
        uc.reg_write(reg.UC_ARM64_REG_PC, uc.reg_read(reg.UC_ARM64_REG_LR))
    u.hook_add(UC_HOOK_CODE, ray, begin=MAIN + 0x10940, end=MAIN + 0x10940)
    machine.ww(MAIN + 0x318f50, 0xd65f03c0)
    def site(address):
        u.emu_start(MAIN + address, MAIN + address + 4, count=20000)
        assert u.reg_read(reg.UC_ARM64_REG_PC) == MAIN + address + 4
    def capture(handler, yaw, pitch):
        machine.ww(G + 0x5090, 0)
        machine.wq(MAIN + 0x1265a28, MAIN + handler)
        machine.wq(MAIN + 0x124ec50, 0)
        direction = (math.sin(yaw)*math.cos(pitch), math.sin(pitch), math.cos(yaw)*math.cos(pitch))
        for i, component in enumerate(direction):
            machine.wf(G + 0xa8 + 16*i + 8, -component)
        machine.tick()
        machine.wq(MAIN + 0x124ec50, 0x10)
        return direction

    # Run every installed weapon initializer with a queued movement turn.
    # A real sample overrides it only for the same draw. Both paths consume
    # the native pending value and leave the actual body animation to the game.
    from patch_gyro_poll import HOOKS
    camera = P + 0x16000
    machine.wq(MAIN + 0xb25e30, camera)
    for address, _, name in HOOKS:
        if name != 'crm_weapon_draw_turn':
            continue
        for yaw, facing, owner, held, expected in (
                (-2.9, 3.0, P, 16, 2*math.pi-5.9),
                (1.1, -.7, P, 16, 1.8),
                (1.1, -.7, P+0x200, 16, -.41),
                (1.1, -.7, P, 0, -.41)):
            machine.ww(P + 0x114, 0x600)
            capture(0x3270f0, yaw, -.35)
            machine.wq(MAIN + 0x124ec50, held)
            machine.wf(P + 0xb4, facing)
            machine.wf(camera + 0x51c, -.41)
            u.reg_write(reg.UC_ARM64_REG_X19, owner)
            site(address)
            value = struct.unpack('<f', struct.pack('<I', u.reg_read(reg.UC_ARM64_REG_S0)))[0]
            assert abs(value - expected) < .002, (hex(address), value, expected)
            assert bytes(u.mem_read(camera + 0x51c, 4)) == bytes(4)
    print('PASS weapon draw pending yaw: signed shortest turn, stale owner and physical release')

    # Buffer aim during the last frames of a hit. The native pending body
    # turn can still refer to the attacker, far away from the visible ray.
    draw_site = next(addr for addr, _, name in HOOKS if name == 'crm_weapon_draw_turn')
    for actor, campaign in ((0, 0), (2, 0x80000000)):
        machine.w(G + 0x503c, bytes([actor]))
        machine.ww(G + 0x78, campaign)
        for routine, mode, stop, alive, use_view in (
                (1, 10, 0, True, True), (2, 10, 0, True, True),
                (3, 10, 0, True, True), (4, 10, 0, True, True),
                (1, 16, 0, True, False), (1, 10, 0x80000000, True, False),
                (1, 10, 0, False, False)):
            machine.ww(MAIN + 0xb2c7e0, 10)
            capture(0x31cc60, -.2, .1)
            machine.ww(MAIN + 0xb2c7e0, 40)
            machine.ww(P + 0x114, 0x010000 | routine)
            machine.w(MAIN + 0x113176c, bytes([mode]))
            machine.ww(G + 0x5094, 0x2000)
            machine.ww(G + 0x1a8, stop)
            machine.ww(G + 0x5028, 1200 if alive else 0)
            yaw, pitch = 1.17, -.26
            direction = (math.sin(yaw)*math.cos(pitch), math.sin(pitch), math.cos(yaw)*math.cos(pitch))
            for i, component in enumerate(direction):
                machine.wf(G + 0xa8 + 16*i + 8, -component)
            machine.tick()
            machine.ww(MAIN + 0xb2c7e0, 41)
            machine.ww(G + 0x5094, 0)
            machine.ww(G + 0x1a8, 0)
            machine.ww(G + 0x5028, 1200)
            machine.w(MAIN + 0x113176c, bytes([10]))
            machine.ww(P + 0x114, 0x600)
            machine.wf(P + 0xb4, -.4)
            machine.wf(camera + 0x51c, -.32)
            u.reg_write(reg.UC_ARM64_REG_X19, P)
            site(draw_site)
            value = struct.unpack('<f', struct.pack('<I', u.reg_read(reg.UC_ARM64_REG_S0)))[0]
            expected = yaw + .4 if use_view else -.32
            assert abs(value - expected) < .002, ('buffered hit draw', actor, routine, mode, stop, value)
    machine.w(G + 0x503c, bytes([0]))
    machine.ww(G + 0x78, 0)
    print('PASS buffered hit draw for Leon and Ada, including scope, cutscene and death exclusions')

    def stock_matilda_pitch(uc, *_):
        assert uc.reg_read(reg.UC_ARM64_REG_X0) == camera
        uc.reg_write(reg.UC_ARM64_REG_S0, 0x3e800000)
        uc.reg_write(reg.UC_ARM64_REG_PC, uc.reg_read(reg.UC_ARM64_REG_LR))
    hook = u.hook_add(UC_HOOK_CODE, stock_matilda_pitch, begin=MAIN+0x13b90, end=MAIN+0x13b90)
    for slot, held, expected in ((17,16,1.22), (11,16,-2.5), (17,0,-2.5)):
        machine.w(G+0x5034, bytes([slot]))
        machine.ww(P+0x114, 0x600)
        capture(0x3452d0, 1.22, .36)
        machine.wq(MAIN+0x124ec50, held)
        machine.wf(P+0xb4, -2.5)
        u.reg_write(reg.UC_ARM64_REG_X0, camera)
        u.reg_write(reg.UC_ARM64_REG_X19, P)
        site(0x345f3c)
        assert abs(machine.rf(P+0xb4) - expected) < .002
        assert u.reg_read(reg.UC_ARM64_REG_S0) == 0x3e800000
    u.hook_del(hook)
    for address, reference in ((0x26b998, 9), (0x349518, 9), (0x34f474, 10), (0x3ccca4, 9)):
        for handler, slot, accepted in ((0x3452d0,17,True),(0x3452d0,11,False),
                                        (0x3270f0,11,True),(0x332cc0,17,False),
                                        (0x3212e0,46,True),(0x3212e0,17,False)):
            machine.w(G+0x5034, bytes([slot]))
            u.reg_write(reg.UC_ARM64_REG_X8, MAIN+handler)
            u.reg_write(getattr(reg, f'UC_ARM64_REG_X{reference}'), MAIN+0x3270f0)
            site(address)
            assert bool(u.reg_read(reg.UC_ARM64_REG_NZCV) & (1<<30)) == accepted
    print('PASS Wep17 draw faces captured camera, preserves stock pitch and rejects wrong handlers and slots')
    for addr, handler in ((0x33368c, 0x332cc0), (0x33441c, 0x333df0)):
        capture(handler, 1.22, .36)
        machine.wf(P + 0xb4, -2.5)
        u.reg_write(reg.UC_ARM64_REG_X19, P)
        site(addr)
        assert abs(machine.rf(P + 0xb4) - 1.22) < .002
        assert u.reg_read(reg.UC_ARM64_REG_S0) == 0   # no queued second turn
    machine.w(G + 0x5034, bytes([46]))
    machine.ww(P + 0x114, 0x600)
    capture(0x3212e0, -2.21, .26)
    machine.wf(P + 0xb4, .47)
    u.reg_write(reg.UC_ARM64_REG_X19, P)
    site(0x3219d4)
    assert abs(machine.rf(P + 0xb4) + 2.21) < .001
    assert u.reg_read(reg.UC_ARM64_REG_S0) == 0
    # First the native animation and then the effect dispatcher independently
    # read the full-charge bit to choose the short flash or the charged ray.
    machine.wq(MAIN + 0xb25d78, MAIN + 0xb1ae08)
    for flags, anim_offset, effect in ((2, 0xa8, 0x2d91b8), (6, 0xb4, 0x2d92a8)):
        machine.w(machine.gun + 0x405, bytes([flags]))
        machine.ww(arc + anim_offset, anim_offset * 4)
        u.reg_write(reg.UC_ARM64_REG_X20, machine.gun)
        u.emu_start(MAIN + 0x321ee4, MAIN + 0x321f18, count=20)
        assert u.reg_read(reg.UC_ARM64_REG_X2) == arc + anim_offset * 4
        u.reg_write(reg.UC_ARM64_REG_X19, machine.gun)
        u.emu_start(MAIN + 0x2d91b0, MAIN + effect, count=2)
        assert u.reg_read(reg.UC_ARM64_REG_PC) == MAIN + effect
    print('PASS P.R.L. draw heading, short flash and full charge effect dispatch')
    # Ada's crossbow can start with the camera behind her back. Exercise its
    # own initializer and the native animation's queued yaw store.
    machine.w(G + 0x503c, bytes([2]))
    machine.ww(G + 0x78, 0x1000)
    for slot, owner, aligned in ((48, P, True), (48, P + 8, False), (17, P, False)):
        machine.w(G + 0x5034, bytes([slot]))
        machine.wq(machine.gun + 0x3f8, owner)
        machine.ww(P + 0x114, 0x600)
        capture(0x3144a0, -2.21, .26)
        machine.wf(P + 0xb4, .47)
        machine.wf(camera + 0x51c, -.41)
        u.reg_write(reg.UC_ARM64_REG_X19, P)
        u.emu_start(MAIN + 0x315250, MAIN + 0x31525c, count=20000)
        assert u.reg_read(reg.UC_ARM64_REG_PC) == MAIN + 0x31525c
        actual = machine.rf(P + 0xb4), machine.rf(machine.wstate + 0x30)
        expected = (-2.21, 0.) if aligned else (.47, -.41)
        assert math.dist(actual, expected) < .002, ('Ada crossbow draw', slot, actual, expected)
    machine.wq(machine.gun + 0x3f8, P)
    machine.w(G + 0x503c, bytes(1))
    machine.ww(G + 0x78, 0)
    print('PASS owned Ada crossbow faces the displayed view on draw with no queued duplicate turn')
    registers = [getattr(reg, f'UC_ARM64_REG_X{i}') for i in range(8)]
    pose = MAIN + 0xb2cd20
    machine.wq(pose, P)
    machine.wq(pose + 8, machine.gun)
    machine.ww(pose + 0x1c, 42)
    for slot, pitch, changes in ((11, -.6, True), (11, .4, True), (11, 0, True)):
        machine.w(G + 0x5034, bytes([slot]))
        machine.ww(P + 0x114, 0x600)
        machine.wf(MAIN + 0x1265a0c, 0)  # the native control has not been seeded yet
        capture(0x3270f0, .4, pitch)
        for addr in (0x327da8, 0x327dfc):
            args = [P + 0x1800, P, arc + 0x200, upper, lower, P + 0x1a00, 3, 0]
            for register, arg in zip(registers, args):
                u.reg_write(register, arg)
            machine.w(P + 0x300, struct.pack('<H', 7))
            site(addr)
            if changes:
                args[3:5] = [upper, lower]
                args[6] = 8
            assert [u.reg_read(r) for r in registers] == args
            assert int.from_bytes(u.mem_read(P + 0x300, 2), 'little') == 7
            for register, value in ((reg.UC_ARM64_REG_X19, P), (reg.UC_ARM64_REG_X20, pose),
                                    (reg.UC_ARM64_REG_X21, machine.gun)):
                u.reg_write(register, value)
            u.reg_write(reg.UC_ARM64_REG_S0, 0x3e800000)  # 1/4 of the draw
            site(0x540818)
            assert u.reg_read(reg.UC_ARM64_REG_S0) == 0x3e800000
    print('PASS TMP uses its draw clock, original event track and independent elevation overlay')

    # Exercise both forms of each native draw, reading each gun's own archive
    # exactly as the retail ready handler does. Keep event and frame arguments.
    for handler, entries, sites in (
            (0x31cc60, (0x88, 0x98, 0x9c, 0xa0), (0x31d6a8, 0x31d738)),
            (0x3351a0, (0x60, 0x68, 0x80, 0x88), (0x335d44, 0x335dd4))):
        def track(entry):
            return arc + 0x400 + (entry // 4) * 0x80
        for offset in range(0x10, 0xb0, 4):
            machine.ww(arc + offset, track(offset) - arc)
            clip(track(offset), 40)
        for pitch in (-.66, 0., .57):
            for site_addr in sites:
                for case in ('match', 'encoding', 'count', 'joint order', 'missing joint',
                             'channel', 'truncated', 'wrist translation', 'draw order'):
                    capture(handler, .45, pitch)
                    # WEP01-04 translate both wrists (10, 16) in draw while the
                    # ready layers only rotate them. Even if both overlays match
                    # one another, keep all of the retail draw tracks and blend.
                    draw_joints = ((0, 10, 10, 16, 16) if case == 'wrist translation' else
                                   (0, 13, 2) if case == 'draw order' else (0, 2, 13))
                    clip(track(entries[0]), 14, draw_joints)
                    if case == 'wrist translation':
                        for i in (2, 4): machine.w(track(entries[0])+3+2*i, b'\x04')
                    clip(track(entries[2]), 40, (0, 10, 16) if case == 'wrist translation' else (0, 2, 13))
                    down = track(entries[3])
                    joints = {'count': (0, 2), 'joint order': (0, 13, 2),
                              'missing joint': (0, 2, 26), 'wrist translation': (0, 10, 16)}.get(case, (0, 2, 13))
                    clip(down, 40, joints)
                    if case == 'encoding': machine.w(down+8, b'\x60')
                    if case == 'channel': machine.w(down+7, b'\x04')
                    machine.ww(arc + entries[3] + 4,
                               (down + 10 if case == 'truncated' else track(entries[3]+4)) - arc)
                    args = [P+0x1800, P, *([track(entries[0])]*3), P+0x1900, 3, 0]
                    for register, val in zip(registers, args):
                        u.reg_write(register, val)
                    machine.w(P + 0x300, struct.pack('<H', 22))
                    site(site_addr)
                    change = case in ('match', 'encoding')
                    if change:
                        args[3:5] = [track(k) for k in entries[2:]]
                        args[6] = 8
                    assert [u.reg_read(r) for r in registers] == args, (hex(site_addr), case)
                    assert int.from_bytes(u.mem_read(P+0x300, 2),'little') == 22
    print('PASS handgun and shotgun draw poses for high/low/level views, event tracks and incompatible assets')

    assets = os.getenv('CRM_MOTION_ASSETS')
    if assets:
        check_stock_motion_banks(machine, Path(assets), capture)

    def enter():
        machine.ww(G + 0x5090, 0x8040)  # native camera manager, main+145e8
        u.reg_write(reg.UC_ARM64_REG_X19, scope)
        site(0x1513c)
        return machine.rf(P + 0xb4), machine.rf(scope + 0x118)
    def angles(vector):
        x, y, z = vector
        return math.atan2(x, z), math.atan2(y, math.hypot(x, z))
    def close(a, b):
        return abs(math.remainder(a-b, 2*math.pi)) < .001
    origin = (100., 1450., 175.)
    machine.w(scope + 0x100, struct.pack('<6f', *origin, 0, 0, 10000))
    machine.wf(scope + 0x130, math.radians(70.))
    armed = [(0, 0), (2, 0x1000), (2, 0x80000000)]
    armed.extend((actor, 0x40000000) for actor in (0, 2, 3, 4, 5))
    for handler in (0x332cc0, 0x333df0):
        for actor, flags in armed:
            machine.w(G + 0x503c, bytes([actor]))
            machine.ww(G + 0x78, flags)
            for yaw, pitch, distance in ((.83, .46, 0), (-1.37, -.53, 0), (2.2, -.28, 2700)):
                eye = (-260., 1700., -530.)
                machine.w(G + 0x14c, struct.pack('<3f', *eye))
                direction = capture(handler, yaw, pitch)
                pending_hit = tuple(e + distance*d for e, d in zip(eye, direction)) if distance else None
                # The native eyepiece offset and weapon axis can both start off-centre.
                machine.w(scope+0x100, struct.pack('<6f', *origin, 80., -30., 10000.))
                result_yaw, result_pitch = enter()
                assert close(result_yaw, yaw) and close(result_pitch, -pitch)
                local = struct.unpack('<6f', u.mem_read(scope+0x100, 24))
                sy, cy = math.sin(yaw), math.cos(yaw)
                origin_world = (cy*local[0]+sy*local[2], local[1], cy*local[2]-sy*local[0])
                delta = tuple(o-e for o,e in zip(origin_world,eye))
                depth = sum(d*v for d,v in zip(delta,direction))
                assert max(abs(d-depth*v) for d,v in zip(delta,direction)) < 1.0
                assert local[3:5] == (0.,0.) and local[5] > 9900
                if distance:
                    assert depth < distance
                machine.wf(P + 0xb4, -.75)
                assert enter() == (-.75, 0.)  # no stale capture on another constructor call
    capture(0x332cc0, .8, -.6)
    machine.ww(MAIN + 0xb2cc4c, 1)
    machine.wf(P + 0xb4, -.25)
    assert enter() == (-.25, 0)
    machine.w(G + 0x503c, bytes([1]))
    machine.ww(G + 0x78, 0)
    capture(0x333df0, .8, -.6)
    assert enter() == (-.25, 0)
    print('PASS both rifle controllers in eight armed roles: high, low, off-axis, close target, '
          'one-shot, room reset and unarmed Ashley fallback')


def check_stock_motion_banks(machine, folder, capture):
    """Replay the user's own weapon and playable model banks, without bundling them."""
    import collections
    u = machine.uc
    scratch, tracks = 0x510000000, P+0x1f000
    u.mem_map(scratch, 0x1000000)
    machine.w(P+0x11a, bytes([255]))
    machine.wq(G+0x58, scratch)
    machine.ww(G+0x78, 0)
    machine.w(G+0x503c, bytes([0]))
    machine.ww(G+0x1a8, 0)

    def layout(arc, byte):
        if byte+8 > len(arc): return None
        total, = struct.unpack_from('<I', arc)
        if total > 512 or byte+8 > 16+4*total: return None
        start,end = struct.unpack_from('<II',arc,byte)
        if not 16+4*total <= start <= end-4 <= len(arc)-4: return None
        frames,n = struct.unpack_from('<HB',arc,start)
        if not n or ((3+3*n+7)&~3)+8*n > end-start: return None
        typ = struct.unpack_from('<'+'H'*n, arc, start+3)
        ids = arc[start+3+2*n:start+3+3*n]
        if 255 in ids: return None
        return frames, tuple((i,t & 0x0f0f) for i,t in zip(ids,typ)), scratch+start

    def execute(name, args, original):
        for regno,val in enumerate(args):
            u.reg_write(getattr(reg,f'UC_ARM64_REG_X{regno}'),val)
        machine.w(tracks, struct.pack('<4Q', *original))
        u.reg_write(reg.UC_ARM64_REG_LR,STOP)
        u.emu_start(MAIN+MODDELTA+machine.sym[name],STOP,count=12000)
        assert u.reg_read(reg.UC_ARM64_REG_PC) == STOP
        return u.reg_read(reg.UC_ARM64_REG_W0), struct.unpack('<4Q',u.mem_read(tracks,32))

    profiles = collections.defaultdict(list)
    files = sorted(folder.glob('wep*.udas')) + sorted(folder.glob('pl*.udas'))
    assert files
    for file in files:
        data = file.read_bytes()
        arc = data[struct.unpack_from('<I',data,0x2c)[0]:]
        if len(arc)<4: continue
        assert len(arc) < 0x1000000
        machine.w(scratch,arc)
        if file.stem.startswith('wep'):
            for handler, entries in ((0x31cc60,(0x88,0x9c,0xa0)), (0x3270f0,(0x68,0x7c,0x84)),
                                     (0x3351a0,(0x60,0x80,0x88))):
                draw,hi,lo = (layout(arc,k) for k in entries)
                if not draw or not hi or not lo or not 2 <= draw[0] <= hi[0] == lo[0] or hi[1] != lo[1]:
                    continue
                machine.ww(P+0x114,0x600)
                capture(handler,.2,-.3)
                # Validate the generic mixer directly. The two asset-specific
                # matched Ada replacements also have a separate event/hash test.
                machine.wq(MAIN+0xb2cd20,0)
                original = (draw[2],draw[2],draw[2],P+0x1a00)
                actual = execute('crm_start_gun_raise',(MAIN,P,draw[2],tracks),original)
                safe = draw[1] == hi[1]
                expect = (8,(draw[2],hi[2],lo[2],original[3])) if safe else (0,original)
                assert actual == expect, file.stem
                profiles['gun overlay' if safe else 'native gun draw'].append(file.stem)
        else:
            draw,neutral,hi,lo = (layout(arc,k) for k in (0x8c,0x204,0x20c,0x214))
            if not all((draw,neutral,hi,lo)) or not 2 <= draw[0] <= neutral[0] == hi[0] == lo[0]:
                continue
            event = scratch+struct.unpack_from('<I',arc,0x90)[0]
            original = (draw[2], draw[2], draw[2], event)
            actual = execute('crm_start_knife_raise',(scratch,P,tracks),original)
            valid = (hi[1] == lo[1] and neutral[1] in (hi[1], ((0,1),)+hi[1]))
            if not valid: expect = (0xffffffff,original)
            else:
                same = draw[1] == neutral[1]
                expect = (0 if same else draw[0],(draw[2] if same else neutral[2],hi[2],lo[2],event))
            assert actual == expect, file.stem
            profiles['knife draw overlay' if expect[0] == 0 else 'knife ready set'
                     if expect[0] != 0xffffffff else 'native knife draw'].append(file.stem)
    for mode,names in profiles.items():
        print('PASS', mode, ','.join(names))
    # The original first-village handgun exercises the actual regression.
    if any(f.stem == 'wep02' for f in files):
        assert 'wep02' in profiles['native gun draw']
    machine.wq(G+0x58,0)
    machine.w(P+0x11a,bytes([26]))


def test_buffered_optics(package, module):
    """Replay the hit-to-draw handoff with different body, native and displayed headings."""
    m = M(package, module)
    u = m.uc
    pose = MAIN + 0xb2cd20
    camera = P + 0x16000
    for got, pointer in ((0xb25d78, MAIN+0xb1ae08), (0xb25d88, MAIN+0x113b398),
                         (0xb25da0, MAIN+0xb1ae10), (0xb25dd0, MAIN+0x11c7d68),
                         (0xb25da8, MAIN+0x124ec40), (0xb25e00, P+0x3000),
                         (0xb25e30, camera), (0xb24f00, MAIN+MODDELTA+m.sym['crm_atan2f'])):
        m.wq(MAIN+got, pointer)
    m.wq(MAIN+0xb1ae10, P+0x800)
    m.ww(G+0x28, 3)
    m.ww(G+0x5020, 0x103)
    m.ww(G+0x5028, 878)
    m.w(P+0x11a, bytes([26]))
    m.w(G+0x5090, struct.pack('<4I', 0x3000110, 512, 0, 0))
    m.w(MAIN+0x113176c, bytes([10]))
    m.wf(G+0xa4, 1.)
    captures = []
    recovered_owners = []
    def count_capture(uc, *_):
        captures.append(uc.reg_read(reg.UC_ARM64_REG_X0))
    u.hook_add(UC_HOOK_CODE, count_capture, begin=MAIN+0x3b3c64, end=MAIN+0x3b3c64)
    def observe_recovery(uc, *_):
        if uc.reg_read(reg.UC_ARM64_REG_X1):
            recovered_owners.append((uc.reg_read(reg.UC_ARM64_REG_X1), uc.reg_read(reg.UC_ARM64_REG_X3)))
    arm = MAIN+MODDELTA+m.sym['crm_arm_hit_sight']
    u.hook_add(UC_HOOK_CODE, observe_recovery, begin=arm, end=arm)
    wall_z = None
    def miss(uc, *_):
        intersect = False
        if wall_z is not None and uc.reg_read(reg.UC_ARM64_REG_PC)==MAIN+0x10940:
            a = [struct.unpack('<f', struct.pack('<I',uc.reg_read(reg.UC_ARM64_REG_S0+i)))[0] for i in range(6)]
            if a[2] > wall_z > a[5]:
                t = (wall_z-a[2])/(a[5]-a[2])
                point = [a[i]+t*(a[i+3]-a[i]) for i in range(3)]
                m.w(uc.reg_read(reg.UC_ARM64_REG_X0),struct.pack('<4f',*point,0))
                m.w(uc.reg_read(reg.UC_ARM64_REG_X1),struct.pack('<4f',0,0,1,0))
                intersect = True
        uc.reg_write(reg.UC_ARM64_REG_X0, int(intersect))
        uc.reg_write(reg.UC_ARM64_REG_PC, uc.reg_read(reg.UC_ARM64_REG_LR))
    for addr in (0x1d1980, 0x10940):
        u.hook_add(UC_HOOK_CODE, miss, begin=MAIN+addr, end=MAIN+addr)
    def call(name, *args):
        for i, value in enumerate(args):
            u.reg_write(reg.UC_ARM64_REG_X0+i, value)
        u.reg_write(reg.UC_ARM64_REG_LR, STOP)
        u.emu_start(MAIN+MODDELTA+m.sym[name], STOP, count=20000)
        assert u.reg_read(reg.UC_ARM64_REG_PC) == STOP
    yaw, pitch = math.radians(-106.7035), math.radians(-20.4873)
    direction = (math.sin(yaw)*math.cos(pitch), math.sin(pitch), math.cos(yaw)*math.cos(pitch))
    eye, target, native_eye, native_target = (P+0x7000 + i*16 for i in range(4))
    for frame, (actor, handler, slot, hit, previous, delay, expect) in enumerate((
            (0, 0x31cc60, 2, True, 16, 1, True), (2, 0x3351a0, 5, True, 16, 1, True),
            (2, 0x3270f0, 11, True, 16, 1, True), (0, 0x3452d0, 17, True, 16, 1, True),
            (0, 0x31cc60, 15, True, 16, 1, True), (0, 0x3270f0, 12, True, 16, 1, True),
            (2, 0x3270f0, 12, True, 16, 1, True),
            (0, 0x31cc60, 2, False, 16, 1, False), (0, 0x31cc60, 2, True, 0, 1, False),
            (0, 0x31cc60, 2, True, 16, 5, False), (0, 0x332cc0, 9, True, 16, 1, False),
            (2, 0x3144a0, 48, True, 16, 1, False),
            (2, 0x31cc60, 1, 'assignment hold', 16, 1, True),
            (2, 0x31cc60, 4, 'separate ways hold', 16, 1, True),
            (0, 0x31cc60, 2, 'player kick', 16, 1, False),
            (2, 0x3351a0, 5, 'interaction', 16, 1, False))):
        m.wq(pose, 0)
        m.w(G+0x503c, bytes([actor]))
        m.ww(G+0x78, 0x1000 if actor == 2 else 0)
        if hit == 'assignment hold':
            m.ww(G+0x78, 0x80000000)
        m.w(G+0x5034, bytes([slot]))
        m.wq(MAIN+0x1265a28, MAIN+handler)
        m.ww(MAIN+0xb2c7e0, 2720+frame*20)
        m.ww(P+0x114, 0x10001 if hit else 0)
        m.wq(MAIN+0x124ec50, 16 if hit else 0)
        m.wq(MAIN+0x124ec48, previous)
        for i, component in enumerate(direction):
            m.wf(G+0xa8+16*i+8, -component)
            m.wf(G+0xa8+16*i+12, (100.,1500.,-1200.)[i])
        # Enter a real damage orbit in the existing view. The game can
        # publish one idle frame after the hit and before 0600 accepts the gun.
        if expect or isinstance(hit, str):
            m.wq(MAIN+0x124ec50, 0)
            m.ww(P+0x114, 0)
            m.ww(G+0x5028, 1000)
            m.set_view(yaw, pitch, 2400.)
            m.w(eye, bytes(u.mem_read(G+0x14c,12)))
            m.w(target, bytes(u.mem_read(G+0x158,12)))
            call('crm_hit_return_view', MAIN, eye, target, 0)
            m.ww(P+0x114, 0x10004 if isinstance(hit, str) else 0x10001)
            # The r405 soldier lowered health without setting either catch bit.
            # Player-initiated routine-4 actions do not lower health.
            if hit in ('assignment hold', 'separate ways hold'):
                m.ww(G+0x5028, 156)
            call('crm_hit_return_view', MAIN, eye, target, 0)
            m.wq(MAIN+0x124ec50, 16)
            if isinstance(hit, str):
                call('crm_hit_return_view', MAIN, eye, target, 0)
        call('crm_remember_aim_entry', MAIN)
        m.wq(MAIN+0x124ec50, 16)
        m.ww(MAIN+0xb2c7e0, 2720+frame*20+delay)
        if expect:
            m.ww(P+0x114, 0)
            m.set_view(math.radians(-169.48), math.radians(-8.89), 2400.)
            m.w(eye, bytes(u.mem_read(G+0x14c,12)))
            m.w(target, bytes(u.mem_read(G+0x158,12)))
            call('crm_hit_return_view', MAIN, eye, target, 0)
            assert u.reg_read(reg.UC_ARM64_REG_W0) == 1, ('idle frame lost the active hit orbit', actor, hit)
            start, end = (struct.unpack('<3f', u.mem_read(addr,12)) for addr in (eye,target))
            ray = [b-a for a,b in zip(start,end)]
            assert math.dist([x/math.sqrt(sum(t*t for t in ray)) for x in ray], direction) < .0001
            assert not int.from_bytes(u.mem_read(pose,8),'little')
            m.ww(MAIN+0xb2c7e0, 2721+frame*20+delay)
        m.ww(P+0x114, 0x600)
        m.wf(P+0xb4, math.radians(179.91))
        m.set_view(math.radians(-169.48), math.radians(-8.89), 2400.)
        for dest, src in ((eye,G+0x14c), (target,G+0x158), (native_eye,G+0x14c), (native_target,G+0x158)):
            m.w(dest, bytes(u.mem_read(src,12)))
        captures.clear()
        # Either the first rendered draw or the weapon initializer can run first.
        if expect and frame == 1:
            call('crm_native_draw_turn', MAIN, P)
        call('crm_gun_return_view', MAIN, eye, target, native_eye, native_target, 0)
        call('crm_remember_aim_entry', MAIN)
        assert captures == ([P] if expect else []), (frame, captures)
        if expect:
            assert int.from_bytes(u.mem_read(pose,8),'little') == P
            assert math.dist(struct.unpack('<3f', u.mem_read(pose+0x30,12)), direction) < .0001
            start, end = (struct.unpack('<3f', u.mem_read(addr,12)) for addr in (eye,target))
            ray = [b-a for a,b in zip(start,end)]
            assert math.dist([x/math.sqrt(sum(t*t for t in ray)) for x in ray], direction) < .0001
            assert abs(m.rf(P+0xb4)-yaw) < .001
    print('PASS buffered shoulder draw reuses optical capture once, aligns the rendered view and weapon, and excludes scopes, fresh presses and stale hits')

    for case, (actor,story,wall,queued_state,native_seed) in enumerate((
            (0,0,False,0x10000,False), (2,0x1000,False,0x10100,False),
            (0,0,True,0x10200,False), (2,0x80000000,True,0x10000,False),
            (0,0,False,0x10000,True), (2,0x1000,False,0x10100,False))):
        base = 9000+case*100
        recovered_owners.clear()
        m.ww(G+0x78,story)
        m.w(G+0x503c,bytes([actor]))
        m.w(G+0x5034,bytes([2 if not actor else 1]))
        m.wq(MAIN+0x1265a28,MAIN+0x31cc60)
        m.wq(MAIN+0x124ec50,0)
        m.wq(MAIN+0x124ec48,0)
        m.ww(MAIN+0xb2c7e0,base)
        m.ww(P+0x114,0x10000)
        m.w(P+0xa4,struct.pack('<3f',0,0,0))
        m.w(eye,struct.pack('<3f',310,1450,-1800))
        m.w(target,struct.pack('<3f',310,1450,1800))
        call('crm_hit_return_view', MAIN, eye,target,0)
        wall_z = -1070. if wall else None
        def impact(when, state, x):
            m.ww(MAIN+0xb2c7e0,when)
            m.ww(P+0x114,state)
            m.w(P+0xa4,struct.pack('<3f',x,0,0))
            # Retail's enemy camera is aimed sideways from across the actor.
            m.w(eye,struct.pack('<3f',x-1400,1400,200))
            m.w(target,struct.pack('<3f',x+1800,1400,200))
            call('crm_hit_return_view',MAIN,eye,target,0)
            assert u.reg_read(reg.UC_ARM64_REG_W0)==1,(case,state,'lost recovery frame')
            shown = struct.unpack('<3f',u.mem_read(eye,12))
            assert shown[0]>x and shown[2]<-800,(case,state,shown)
            assert wall_z is None or shown[2]>wall_z
            return (shown[0]-x,shown[1],shown[2])
        offset = impact(base+1,0x10001,30.)
        for i in range(3):
            m.wf(G+0xa8+16*i+8,(0.,0.,-1.)[i])
            m.wf(G+0xa8+16*i+12,offset[i]+(30. if i==0 else 0.))
        call('crm_remember_aim_entry',MAIN)
        if case==5:
            # Wait half a second before aiming. Chase still faces across the
            # actor and only the displayed, player-relative recovery is valid.
            for _ in range(30):
                base+=1
                offset=impact(base+1,0x10100,50.)
                call('crm_remember_aim_entry',MAIN)
        # Player first presses aim in the recovery gap while moving. Collision
        # has also displaced the actor since the hit's last displayed camera.
        m.wq(MAIN+0x124ec50,16)
        if case==3:
            wall_z=None
        last_offset=offset
        offset=impact(base+2,queued_state,96.)
        if case==3:
            assert 1.<math.dist(last_offset,offset)<120.1,('wall release',last_offset,offset)
        if native_seed:
            call('crm_gun_entry_seed',P,G,P+0x7800,MAIN)
        m.wq(MAIN+0x124ec48,16)
        m.ww(MAIN+0xb2c7e0,base+3)
        m.ww(P+0x114,0x600)
        m.w(P+0xa4,struct.pack('<3f',180.,0,0))
        m.w(native_eye,struct.pack('<3f',-1200,1450,200))
        m.w(native_target,struct.pack('<3f',1800,1450,200))
        m.w(eye,bytes(u.mem_read(native_eye,12)))
        m.w(target,bytes(u.mem_read(native_target,12)))
        captures.clear()
        call('crm_gun_return_view',MAIN,eye,target,native_eye,native_target,0)
        assert captures==([] if native_seed else [P]) and u.reg_read(reg.UC_ARM64_REG_W0)==1,(case,'draw',captures)
        x,y,z=struct.unpack('<3f',u.mem_read(eye,12))
        assert math.dist((x-180.,y,z),offset)<1., (case,'shoulder origin',offset,(x-180.,y,z))
        aiming=struct.unpack('<3f',u.mem_read(target,12))
        assert abs(aiming[0]-x)<1. and aiming[2]>z,(case,'heading')
        assert recovered_owners == [(P, m.gun)], (case, 'missing or duplicate recovery owner', recovered_owners)
        wall_z=None
    print('PASS Leon and both Ada campaigns carry a collision-safe, player-relative camera into a fresh recovery draw while moving')

    # The recorded farm kick ends in 03010004, then 00000000 and 00010000
    # while camera 17 is still displayed. Chase rotates away over the next frames.
    # Feed the real capture and both draw consumers in their normal order.
    origin = (280., 1600., -1500.)

    def show(view_yaw, view_pitch):
        axis = (math.sin(view_yaw)*math.cos(view_pitch), math.sin(view_pitch), math.cos(view_yaw)*math.cos(view_pitch))
        end = [a+3000.*v for a,v in zip(origin,axis)]
        m.w(G+0x14c, struct.pack('<6f', *origin, *end))
        for i, v in enumerate(axis):
            m.wf(G+0xa8+16*i+8, -v)
            m.wf(G+0xa8+16*i+12, origin[i])
        m.w(eye, struct.pack('<3f', *origin))
        m.w(target, struct.pack('<3f', *end))
        return axis

    pad = MAIN+0xb2cc00
    m.wq(pad,P+0x1000)
    m.wq(pad+0x10,P+0x1010)
    for off in (0x28,0xc0,0xc4,0xe8):
        m.ww(pad+off,1)
    timings = (
            (0,3,0xa4950,False,True), (1,3,0xa4950,False,True), (2,3,0xa4950,False,True),
            (3,4,0xa4950,False,True),  # native press after Chase is already accepting input
            (1,1,0xa4950,False,True), (2,2,0xa4950,False,True),
            (2,3,0xa4500,False,True), (2,3,0xa5720,False,True),
            (2,3,0x115680,False,True), (2,3,0x1241c0,False,True),
            (1,3,0,False,False), (1,3,0xa4950,True,False), (1,8,0xa4950,False,False))
    cases = [(*timing,0,0,4,0x31cc60) for timing in timings]
    # Both Ada chapters and the three Mercenaries starting with a pistol.
    for actor, story in ((2,0x1000),(2,0x80000000),(0,0x40000000),(2,0x40000000),(5,0x40000000)):
        cases.append((1,3,0xa4950,False,True,actor,story,2,0x31cc60))
    # The village kick registration selects the actor, independently of the equipped gun.
    for actor, story, slot, handler in ((2,0x1000,5,0x3351a0),(2,0x80000000,11,0x3270f0),
            (0,0,5,0x3351a0),(3,0x40000000,11,0x3270f0),(0,0,17,0x3452d0),(0,0,46,0x3212e0)):
        cases.append((1,3,0xa4950,False,True,actor,story,slot,handler))
    # Ashley, the rifle scopes and Krauser's bow do not use the shoulder capture.
    for actor, story, slot, handler in ((1,0,0,0),(2,0x1000,9,0x332cc0),(4,0x40000000,28,0x313790)):
        cases.append((1,3,0xa4950,False,False,actor,story,slot,handler))
    for case, (press, gun_at, callback, changed_room, expect, actor, story, slot, handler) in enumerate(cases):
        base = 20000 + 50*case
        m.w(G+0x5034, bytes([slot]))
        m.w(G+0x503c, bytes([actor]))
        m.ww(G+0x78, story)
        m.wq(MAIN+0x1265a28, MAIN+handler if handler else 0)
        m.wq(MAIN+0xb067a8, MAIN+callback)
        captures.clear()
        # In the Ada recording, a neutral stick left Chase at -24.07 or
        # +9.45 degrees. The kick camera finished at -3.92 in both cases.
        before_pitch = math.radians(-24.07 if case % 2 else 9.45)
        m.ww(MAIN+0x113176c,10)
        m.ww(G+0x5020,0x103)
        m.ww(G+0x5098,0)
        m.ww(P+0x114,0x04030300)
        m.wq(MAIN+0x124ec50,0)
        m.ww(MAIN+0xb2c7e0,base-1)
        show(-1.01,before_pitch)
        call('crm_remember_aim_entry',MAIN)
        for step in range(max(gun_at,3)+4):
            chase = step >= 3
            state = 0x600 if step == gun_at else 0x1010600 if step > gun_at else (0x3010004,0,0x10000)[min(step,2)]
            m.ww(MAIN+0xb2c7e0, base+step)
            m.ww(MAIN+0x113176c, 10 if chase else 17)
            m.ww(G+0x5020, 0x104 if changed_room and chase else 0x103)
            m.ww(G+0x5098, 0x40000000 if step < 2 else 0)
            m.ww(P+0x114, state)
            m.wq(MAIN+0x124ec50, 16 if step >= press else 0)
            m.wq(MAIN+0x124ec48, 16 if step > press else 0)
            # The controller supplies the actual gun elevation once the player
            # moves the vertical stick. Carry its delta from the restored pitch.
            tilt = 0.
            if step >= max(3,gun_at)+2:
                tilt = .025 if case % 2 else -.025
            m.w(pad+0xd8,struct.pack('<2i',0,round(tilt*900000)))
            m.wf(m.wstate+0x28,1.34*tilt)
            view_angles = (-1.3, -.34) if chase else (-1.88, math.radians(-3.92))
            show(*view_angles)
            call('crm_remember_aim_entry', MAIN)
            if press == 3 and step == press:
                u.reg_write(reg.UC_ARM64_REG_X0,P)
                u.reg_write(reg.UC_ARM64_REG_X1,G)
                u.reg_write(reg.UC_ARM64_REG_LR,STOP)
                u.emu_start(MAIN+0x3b3c64,STOP,count=20000)
                assert u.reg_read(reg.UC_ARM64_REG_PC) == STOP
            if step == gun_at:
                call('crm_native_draw_turn', MAIN, P)
            call('crm_gun_return_view', MAIN, eye, target, eye, target, 0)
            first = press if press == 3 else max(3,gun_at)
            assert captures == ([P] if expect and step >= first else []), (case,step,captures)
            if expect and chase and step >= gun_at:
                start,end = [struct.unpack('<3f',u.mem_read(addr,12)) for addr in (eye,target)]
                ray = [b-a for a,b in zip(start,end)]
                gun_axis = (math.sin(-1.88)*math.cos(before_pitch),math.sin(before_pitch),math.cos(-1.88)*math.cos(before_pitch))
                assert abs(math.atan2(ray[1],math.hypot(ray[0],ray[2])) - (before_pitch+tilt)) < .001, (case,step,ray)
                assert abs(math.atan2(ray[0],ray[2])+1.88) < .001, (case,step,ray)
                assert math.dist(struct.unpack('<3f',u.mem_read(pose+0x30,12)),gun_axis) < .001, (case,step,'gun sight')
                if step == max(3,gun_at):
                    assert math.dist(start,origin) < 1., (case,'first eye',start)
    print('PASS buffered shoulder draw keeps player pitch and the last kick eye/heading across both Ada chapters, other rigs and invalid owners')


def test_prl_sight(package, module):
    m = M(package, module)
    u = m.uc
    eye, muzzle = (400., 600., -800.), (-230., 70., 0.)
    m.w(MAIN + 0x113176c, bytes([10]))
    m.ww(P + 0x114, 0x1020600)
    m.w(G + 0x28, bytes([3]))
    m.ww(G + 0x5028, 1200)
    m.wq(MAIN + 0x1265a28, MAIN + 0x3212e0)
    m.w(G + 0x5034, bytes([46]))
    stack = u.reg_read(reg.UC_ARM64_REG_SP)
    frame = stack + 0x1e0
    matrix = P + 0x1800
    m.w(matrix, struct.pack('<12f', 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0))
    calls = []
    def scenery(uc, *_):
        values = tuple(struct.unpack('<f', struct.pack('<I', uc.reg_read(
            getattr(reg, 'UC_ARM64_REG_S' + str(i)))))[0] for i in range(6))
        calls.append(values)
        if contact is not None:
            m.w(uc.reg_read(reg.UC_ARM64_REG_X0), struct.pack('<3f', *contact))
        uc.reg_write(reg.UC_ARM64_REG_X0, int(contact is not None))
        uc.reg_write(reg.UC_ARM64_REG_PC, uc.reg_read(reg.UC_ARM64_REG_X30))
    u.hook_add(UC_HOOK_CODE, scenery, begin=MAIN + 0x10940, end=MAIN + 0x10940)
    for pitch in (-.7, 0., .8):
        sine, cosine = math.sin(pitch), math.cos(pitch)
        direction = (0., sine, cosine)
        far = tuple(a + 50000.*b for a,b in zip(eye, direction))
        m.w(G + 0xa8, struct.pack('<12f', -1,0,0,eye[0], 0,cosine,-sine,eye[1],
                                   0,-sine,-cosine,eye[2]))
        for depth in (None, 100., 8000.):
            contact = None if depth is None else tuple(a + depth*b for a,b in zip(eye, direction))
            target = contact if depth == 8000. else far
            for short, address in ((False, 0x2d9300),(True, 0x2d9204)):
                origin, output = (stack + 0x20, frame - 0x60) if short else (frame - 0x60, stack + 0x80)
                raw = (-3000., 0., 0.) if short else (-50000., 0., 0.)
                original = tuple(a-b for a,b in zip(raw,muzzle)) if short else raw
                for owner, slot, expected in ((P, 46, True),(P+8, 46, False),(P, 17, False)):
                    m.wq(m.gun + 0x3f8, owner)
                    m.w(G + 0x5034, bytes([slot]))
                    m.w(origin, struct.pack('<3f', *muzzle))
                    m.w(output, struct.pack('<3f', *raw))
                    for r,v in ((reg.UC_ARM64_REG_X0,matrix),(reg.UC_ARM64_REG_X1,output),
                                (reg.UC_ARM64_REG_X2,output),(reg.UC_ARM64_REG_X19,m.gun),
                                (reg.UC_ARM64_REG_X29,frame)):
                        u.reg_write(r, v)
                    calls.clear()
                    u.emu_start(MAIN+address, MAIN+address+4, count=10000)
                    assert u.reg_read(reg.UC_ARM64_REG_PC) == MAIN+address+4
                    result = struct.unpack('<3f',u.mem_read(output,12))
                    if expected:
                        assert len(calls) == 1 and math.dist(calls[0][:3],eye)<.01
                        assert math.dist(calls[0][3:],far) < .02
                        result = tuple(a-b for a,b in zip(result,muzzle)) if short else result
                        desired = tuple((a-b)*math.hypot(*original)/math.dist(muzzle,target)
                                        for a,b in zip(target,muzzle))
                        assert math.dist(result,desired) < .02, ('P.R.L. sight',pitch,depth,short,result,desired)
                    else:
                        assert result == raw and not calls
    print('PASS P.R.L. actual short cone and long beam high/level/low, distance, wall behind muzzle and ownership')


def test_scope_holster(package, module):
    m = M(package, module)
    u = m.uc
    scope, eye, target = P+0x15000, P+0x7400, P+0x7420
    tr, pin, vertical = MAIN+0xb2cc40, MAIN+0xb2c740, MAIN+0xb2c800
    m.ww(G+0x28, 3)
    m.ww(G+0x5020, 0x103)
    m.ww(G+0x5028, 1200)
    m.wf(G+0xa4, 1.)
    m.wq(MAIN+0x1131ec8, scope)
    m.wf(scope+0x13c, .25)
    m.wq(MAIN+0x124ec48, 0)
    manual_pad = P+0x7000
    m.w(manual_pad, struct.pack('<II', 0x52800020, 0xd65f03c0))  # manual() returns true
    stick_at = MAIN+MODDELTA+m.sym['crm_aim_stick_axis']
    def stick_axis(uc, _address, _size, _data):
        value = -.25 if uc.reg_read(reg.UC_ARM64_REG_W1) else .5
        uc.reg_write(reg.UC_ARM64_REG_S0, struct.unpack('<I',struct.pack('<f',value))[0])
        uc.reg_write(reg.UC_ARM64_REG_PC, uc.reg_read(reg.UC_ARM64_REG_LR))
    u.hook_add(UC_HOOK_CODE, stick_axis, begin=stick_at, end=stick_at)
    def call(name, *args):
        for i, value in enumerate(args):
            u.reg_write(reg.UC_ARM64_REG_X0+i, value)
        u.reg_write(reg.UC_ARM64_REG_LR, STOP)
        u.emu_start(MAIN+MODDELTA+m.sym[name], STOP, count=10000)
        assert u.reg_read(reg.UC_ARM64_REG_PC) == STOP
        return u.reg_read(reg.UC_ARM64_REG_W0)
    def sight(yaw,pitch):
        return (math.sin(yaw)*math.cos(pitch), math.sin(pitch), math.cos(yaw)*math.cos(pitch))
    def render(native_ray=None, manual=0):
        start = (100.,500.,-350.)
        end = tuple(a+1000*b for a,b in zip(start, native_ray or sight(.14,-.35)))
        m.w(eye, struct.pack('<3f', *start))
        m.w(target, struct.pack('<3f', *end))
        applied = call('crm_gun_return_view', MAIN, eye, target, eye, target, manual)
        assert tuple(struct.unpack('<3f',u.mem_read(eye,12))) == start
        end = struct.unpack('<3f',u.mem_read(target,12))
        return applied, [(b-a)/1000 for a,b in zip(start,end)]
    for n, (handler, slot, pitch) in enumerate(((0x333df0,13,.18), (0x332cc0,9,-.55), (0x333df0,10,.24))):
        for interruption in ('none','stick','damage','cutscene','room','equip','reaim','recenter'):
            yaw = -1.57
            ray = sight(yaw,pitch)
            base = 10000+1000*n
            m.wq(MAIN+0x1265a28, MAIN+handler)
            m.w(G+0x5034, bytes([slot]))
            m.ww(G+0x5020, 0x103)
            m.ww(G+0x1a8, 0)
            m.ww(G+0x5090, 0x3088150)
            m.ww(tr+12, base)
            m.ww(pin+4,0)
            m.ww(vertical+4,0)
            m.w(MAIN+0x113176c,b'\x10')
            m.ww(P+0x114, 0x1010600)
            m.wq(MAIN+0x124ec50, 16)
            m.ww(MAIN+0xb2ce6c,0)
            for i, v in enumerate(ray):
                m.wf(G+0xa8+16*i+8,-v)
            for tick in (base,base+1):
                m.ww(MAIN+0xb2c7e0,tick)
                call('crm_remember_aim_entry',MAIN)
            m.wq(MAIN+0x124ec50, 16 if interruption=='reaim' else 0)
            m.w(MAIN+0x113176c,b'\x0a')
            m.ww(G+0x5090, 0x3080110)
            if interruption == 'room': m.ww(G+0x5020, 0x104)
            if interruption == 'equip': m.wq(MAIN+0x1265a28, MAIN+0x31cc60)
            if interruption == 'cutscene': m.ww(G+0x1a8, 0x80000000)
            if interruption == 'recenter':
                rear = MAIN+0xb2cde0
                m.wq(rear+0x58,P)
                m.ww(rear+0x60,0x103)
                m.ww(rear+0x64,base)
                m.ww(rear+0x68,1)
                m.ww(rear+0x8c,1)
            for frame in range(1,74 if interruption=='none' else 2):
                free = frame >= 70
                m.ww(MAIN+0xb2c7e0,base+1+frame)
                m.ww(P+0x114, 0x10001 if interruption=='damage' else 0x10000 if free else 0x1030600)
                if free:
                    m.wq(tr,P)
                    m.ww(tr+8,0x103)
                    m.ww(tr+0x24,0)
                    for off in (pin,vertical):
                        m.wq(off+8,P)
                        m.ww(off+4,1)
                call('crm_remember_aim_entry',MAIN)
                active, shown = render(manual=manual_pad if interruption=='stick' else 0)
                if interruption=='stick':
                    expected = sight(yaw-.025, pitch-.005)
                    assert active and math.dist(shown,expected)<.001, (slot,shown,expected)
                    # A second render in the same input tick must not turn twice.
                    active, again = render(manual=manual_pad)
                    assert active and math.dist(shown,again)<.001
                elif interruption!='none':
                    assert not active, (handler,interruption)
                else:
                    assert active and math.dist(shown,ray)<.001, (slot,frame,shown,ray)
                    if free:
                        assert abs(m.rf(pin+0x10)-yaw)<.001
                        assert abs(m.rf(vertical)-(math.sin(pitch)+.35)/(.65 if math.sin(pitch)+.35>=0 else .5))<.001
            if interruption == 'none':
                # Once the native orbit matches the last picture, release its
                # two axes so the next camera movement responds normally.
                m.ww(MAIN+0xb2c7e0,base+75)
                call('crm_remember_aim_entry',MAIN)
                render(ray)
                m.ww(MAIN+0xb2c7e0,base+76)
                call('crm_remember_aim_entry',MAIN)
                assert not render()[0]
    print('PASS scoped launcher and rifles retain the last sight through a 70-tick holster, seed both free axes, and drop stale owners')
    # Drive the shoulder capture and its published render through the exact
    # 48-tick boundary that snapped the Chicago's last aim to the walking limit.
    for ix, (slot, handler, initial, dt) in enumerate((
            (12,0x3270f0,math.radians(23.0282),.5), (2,0x31cc60,-1.32,.5),
            (15,0x31cc60,1.38,1.), (11,0x3270f0,.15,.5))):
        epoch = 19000+300*ix
        yaw = .24
        goal = min(math.asin(.3),max(math.asin(-.85),initial))
        m.wf(G+0xa4,dt)
        m.wq(MAIN+0x1265a28,MAIN+handler)
        m.w(G+0x5034,bytes([slot]))
        m.ww(G+0x1a8,0)
        m.ww(G+0x5090,0x3080110)
        m.wq(MAIN+0x124ec50,16)
        m.ww(MAIN+0xb2c7e0,epoch)
        m.ww(P+0x114,0x1010600)
        for i, v in enumerate(sight(yaw,initial)):
            m.wf(G+0xa8+16*i+8,-v)
            m.wf(G+0xa8+16*i+12, m.rf(P+0xa4+4*i)+(1450. if i==1 else 0.))
        call('crm_gun_entry_seed',P,G,P+0x7300,MAIN)
        active, shown = render(sight(yaw,initial))
        assert active and math.dist(shown,sight(yaw,initial))<.001, (slot,active,shown)
        m.wq(MAIN+0x124ec50,0)
        previous = initial
        for step in range(1,165):
            m.ww(MAIN+0xb2c7e0,epoch+step)
            m.ww(P+0x114,0x1030600 if step<20 else 0x10000)
            active, shown = render(sight(yaw,goal))
            value = math.asin(shown[1])
            assert abs(value-previous)<.032*dt+.0001, (slot,step,previous,value)
            assert abs(value-goal)<=abs(previous-goal)+.0001
            assert math.dist(shown,render(sight(yaw,goal))[1])<.0001
            if step<20:
                assert abs(value-initial)<.0001
            previous = value
        assert not active and abs(previous-goal)<.0001
    print('PASS Chicago and shoulder weapons join both free-look limits without a snap, even beyond 48 ticks')


if __name__ == '__main__':
    package, module = map(Path, sys.argv[1:])
    main(package, module)
    test_buffered_optics(package, module)
    test_prl_sight(package, module)
    test_scope_holster(package, module)
