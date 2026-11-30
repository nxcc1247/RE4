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
                                        (0x3270f0,11,True),(0x332cc0,17,False)):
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


if __name__ == '__main__':
    main(*map(Path, sys.argv[1:]))
