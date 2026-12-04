"""Exercise the native bow, mine and throwable initializers and held shoulder."""
import math
import struct
import sys
from pathlib import Path
from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as reg
from test_c6_special import G, M, MAIN, MODDELTA, P, STOP


def run(package, module):
    m = M(package, module)
    u = m.uc
    aim = MAIN+0x1265a08
    eye, target = P+0x7100, P+0x7120
    m.ww(G+0x28, 3)
    m.ww(G+0x5020, 0x11d)
    m.ww(G+0x5028, 1000)
    m.wf(G+0xa4, 1.)
    m.ww(MAIN+0x113176c, 10)
    m.wq(MAIN+0xb27d00, aim)
    m.wq(MAIN+0xb25dd0, P+0x5800)
    m.wq(MAIN+0xb25e30, P+0x16000)
    def vec(addr, xyz):
        m.w(addr, struct.pack('<3f', *xyz))
    def xyz(addr):
        return struct.unpack('<3f', u.mem_read(addr, 12))
    def direction(yaw, pitch):
        return math.sin(yaw)*math.cos(pitch), math.sin(pitch), math.cos(yaw)*math.cos(pitch)
    def execute(start, stop, *args):
        for i, arg in enumerate(args):
            u.reg_write(reg.UC_ARM64_REG_X0+i, arg)
        u.reg_write(reg.UC_ARM64_REG_LR, STOP)
        u.emu_start(start, stop, count=30000)
        assert u.reg_read(reg.UC_ARM64_REG_PC) == stop
    def call(name, *args):
        execute(MAIN+MODDELTA+m.sym[name], STOP, *args)
    def float_reg(index):
        return struct.unpack('<f', struct.pack('<I', u.reg_read(reg.UC_ARM64_REG_S0+index)))[0]
    wall = False
    stick = [0., 0.]
    def collision(uc, *_):
        if wall:
            a = [float_reg(i) for i in range(3)]
            b = [float_reg(i) for i in range(3, 6)]
            vec(uc.reg_read(reg.UC_ARM64_REG_X0), [x+.45*(y-x) for x,y in zip(a,b)])
            vec(uc.reg_read(reg.UC_ARM64_REG_X1), (0.,0.,1.))
        uc.reg_write(reg.UC_ARM64_REG_X0, int(wall))
        uc.reg_write(reg.UC_ARM64_REG_PC, uc.reg_read(reg.UC_ARM64_REG_LR))
    def input_handler(index):
        def read(uc, *_):
            bits, = struct.unpack('<I', struct.pack('<f', stick[index]))
            uc.reg_write(reg.UC_ARM64_REG_S0, bits)
            uc.reg_write(reg.UC_ARM64_REG_PC, uc.reg_read(reg.UC_ARM64_REG_LR))
        return read
    for axis, name in enumerate(('crm_aim_stick_axis', 'crm_knife_stick_y')):
        addr = MAIN + MODDELTA + m.sym[name]
        u.hook_add(UC_HOOK_CODE, input_handler(axis), begin=addr, end=addr)
    yaw = -.75
    pose = MAIN+0xb2cd20
    u.hook_add(UC_HOOK_CODE, collision, begin=MAIN+0x10940, end=MAIN+0x10940)
    cases = [(0x342f90, 14, 0x3439c0, 0x3439f0, 0, 0),
             (0x3144a0, 48, 0x315200, 0x315234, 2, 0x1000),
             (0x313790, 28, 0x313b10, 0x313b44, 4, 0x40000000)]
    # Wep19's own appearance table distinguishes three grenades and three
    # eggs. Items 8/9/10 also belong to the edible inventory category.
    throwables = {1:19, 2:22, 14:23, 8:25, 9:31, 10:32}
    table = [struct.unpack('<HBBBBH7H', u.mem_read(MAIN+0xa07cc6+22*i,22)) for i in range(43)]
    assert {row[0]:row[2] for row in table if row[0] in throwables} == throwables
    cases += [(0x31b9f0, slot, 0x31bf10, 0x31bf48, 2, 0x1000) for slot in throwables.values()]
    for handler, slot, start, end, actor, story in cases:
        for direction_sign in (-1, 1):
            pitch = direction_sign*math.radians(35)
            ray = direction(yaw, pitch)
            vec(P+0xa4, (0.,0.,0.))
            m.w(G+0x5034, bytes([slot,0]))
            m.w(G+0x503c, bytes([actor]))
            m.ww(G+0x78, story)
            m.wq(MAIN+0x1265a28, MAIN+handler)
            m.wq(MAIN+0x124ec50, 0)
            m.ww(P+0x114, 0x10000)
            m.ww(MAIN+0xb2c7e0, 20)
            m.wq(pose, 0)
            for i, axis in enumerate(ray):
                m.wf(G+0xa8+16*i+8, -axis)
                m.wf(G+0xa8+16*i+12, (0.,2050.,-1900.)[i])
            call('crm_remember_aim_entry', MAIN)
            m.ww(MAIN+0xb2c7e0, 21)
            m.wq(MAIN+0x124ec50, 16)
            m.ww(P+0x114, 0x600)
            u.reg_write(reg.UC_ARM64_REG_X19, P)
            execute(MAIN+start, MAIN+end, P+0x16000)
            desired = pitch*1.34
            normalized = desired*(2/math.pi)
            assert abs(m.rf(m.wstate+0x28)-desired)<.0002, (slot, pitch, 'native motion')
            assert abs(m.rf(aim)-normalized)<.0002, (slot, pitch, 'normalized')
            if handler in (0x31b9f0, 0x342f90):
                site = 0x31bfe4 if handler == 0x31b9f0 else 0x343b70
                if handler == 0x31b9f0:
                    m.wf(P+0xb4, yaw+.12)  # earlier legacy world-target heading
                u.reg_write(reg.UC_ARM64_REG_X21, aim)
                execute(MAIN+site, MAIN+site+4)
                assert abs(m.rf(aim)-normalized)<.0002 and abs(m.rf(aim+4)-normalized)<.0002
                execute(MAIN+site, MAIN+site+4)
                assert m.rf(aim) == m.rf(aim+4) == 0., 'clear must return to stock'
            assert abs(m.rf(P+0xb4)-yaw)<.0002 and int.from_bytes(u.mem_read(pose, 8),'little') == 0
            m.ww(P+0x114, 0x1010600)
            final = []
            for step in range(27):
                m.ww(MAIN+0xb2c7e0, 21+step)
                vec(eye, (30.*(-1)**step, 1700.+10.*(-1)**step, -1150.))
                vec(target, (0., 1550., 0.))
                call('crm_gun_return_view', MAIN, eye, target, eye, target, 0)
                e, t = xyz(eye), xyz(target)
                length = math.dist(e,t)
                assert math.dist([(b-a)/length for a,b in zip(e,t)], ray)<.0004, (slot, step)
                if step > 20: final.append(e)
            assert max(math.dist(final[0], p) for p in final)<.01
            # Move the actual actor, turn with the game's aim controller and
            # then place an obstacle halfway down the camera boom.
            vec(P+0xa4, (150.,0.,50.))
            m.ww(MAIN+0xb2c7e0, 48)
            call('crm_gun_return_view', MAIN, eye, target, eye, target, 0)
            assert math.dist([b-a for a,b in zip(final[-1],xyz(eye))],(150.,0.,50.)) < .02
            stick[:] = [.5,.5]
            m.wf(P+0xb4, yaw+.04)
            m.wf(m.wstate+0x28, (pitch+.03)*1.34)
            m.ww(MAIN+0xb2c7e0, 49)
            call('crm_gun_return_view', MAIN, eye, target, eye, target, 0)
            e, t = xyz(eye), xyz(target)
            assert math.dist([(b-a)/math.dist(e,t) for a,b in zip(e,t)],direction(yaw+.04,pitch+.03)) < .0004
            stick[:] = [0.,0.]
            wall = True
            m.ww(MAIN+0xb2c7e0, 50)
            call('crm_gun_return_view', MAIN, eye, target, eye, target, 0)
            assert math.dist(e, xyz(eye)) > 100., (slot, 'camera obstruction')
            wall = False

    # A scope attachment, an unowned bow and the normal knife button do not
    # acquire a held shoulder or supply a pose to the selected weapon.
    for handler, slot, start, end, actor, story in cases[:3]:
        m.w(G+0x5034, bytes([slot,1 if slot == 14 else 0]))
        m.w(G+0x503c, bytes([actor]))
        m.ww(G+0x78, story)
        m.wq(MAIN+0x1265a28, MAIN+handler)
        m.wq(MAIN+0x124ec50, 0)
        m.ww(P+0x114, 0x10000)
        m.ww(MAIN+0xb2c7e0, 100)
        call('crm_remember_aim_entry', MAIN)
        m.wq(MAIN+0x124ec50, 16 if slot == 14 else 0x800)
        m.ww(P+0x114, 0x600)
        execute(MAIN+start, MAIN+end, P+0x16000)
        assert m.rf(m.wstate+0x28) == 0. and m.rf(aim) == 0.
    print('PASS native special weapon pitch, steady shoulder, strafe, manual aim and wall clearance: '
          'mine, both bows, three grenades and three eggs; native fallbacks')


if __name__ == '__main__':
    run(*map(Path, sys.argv[1:]))
