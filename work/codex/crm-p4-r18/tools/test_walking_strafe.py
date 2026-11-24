"""Run the installed pad, motion and pre-IK branches for ordinary walking in ARM64."""
import math
import struct
import sys
from pathlib import Path

import crm_build
import patchdiff
from test_c6_special import G, M, MAIN, P, STACK
from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as arm


def main(package, module):
    m = M(package, module)
    u = m.uc
    sdk = MAIN + 0x4000000
    rtld = MAIN + 0x6000000
    for name, address in (('sdk', sdk), ('rtld', rtld)):
        m.w(address, bytes(patchdiff.apply(name, package)))
    m.wq(MAIN + 0xb2c7a0, sdk + crm_build.SDK)
    m.wq(MAIN + 0xb2c7e8, rtld + crm_build.RTLD + 4)
    original = MAIN + 0x7000000
    m.ww(original, 0xd65f03c0)  # ret; record the forwarded arguments below
    m.wq(MAIN + 0xb2c7a8, original)
    m.wq(MAIN + 0x124ec50, 0)
    m.ww(G + 0x28, 3)
    m.ww(G + 0x1a8, 0)
    m.wf(G + 0xa4, .5)
    m.ww(P + 0x114, 0)
    m.w(P + 0x11a, bytes([26]))
    # A valid linked model with pelvis 17 and both four-bone leg chains.
    for i in range(26):
        bone = P + 0x1000 + i * 0x200
        m.wq((P if i == 0 else bone - 0x200) + 0x108, bone)
        if i >= 17:
            parent = 0 if i == 17 else 17 if i == 22 else i - 1
            m.wq(bone + 0x78, P + 0x1000 + parent * 0x200)

    def set_reg(number, value):
        u.reg_write(getattr(arm, f'UC_ARM64_REG_X{number}'), value)

    def reg(number):
        return u.reg_read(getattr(arm, f'UC_ARM64_REG_X{number}'))

    def words(address, fmt):
        return struct.unpack(fmt, u.mem_read(address, struct.calcsize(fmt)))

    def run(start, end):
        u.emu_start(MAIN + start, MAIN + end, count=5000)
        assert u.reg_read(arm.UC_ARM64_REG_PC) == MAIN + end, hex(start)
        assert u.reg_read(arm.UC_ARM64_REG_SP) == STACK + 0x80000

    calls = []
    def observe(uc, address, size, label):
        if label == 'sdk':
            calls.append((label, *words(reg(2), '<3i')))
        elif label == 'legs':
            calls.append((label, reg(0), reg(1), reg(3)))
        else:
            calls.append((label, reg(0), reg(1), reg(2)))
    for label, address in (('sdk', sdk + crm_build.SDK + 0x404),
                           ('legs', rtld + crm_build.RTLD + 4 + 0xdc),
                           ('original', original)):
        u.hook_add(UC_HOOK_CODE, observe, user_data=label, begin=address, end=address)

    mid, pad, p2 = P + 0x16000, P + 0x16200, MAIN + 0xb2c740
    frame = 100
    def poll(x, y, *, busy=False, mapped=0x2000009):
        nonlocal frame
        frame += 1
        m.ww(MAIN + 0xb2c7e0, frame)
        m.wq(MAIN + 0x124ec50, mapped)
        m.w(p2 + 0x70, struct.pack('<ii', x, y))
        m.w(mid, struct.pack('<4i', x // 32, y // 32, 47, -39))
        m.wq(pad + 0x18, mapped)
        m.ww(p2, 9 if busy else 1)
        for n, value in ((19, mid), (20, P), (21, G), (22, p2), (24, pad),
                         (25, MAIN), (26, 0), (27, 0), (28, mapped), (9, 1)):
            set_reg(n, value)
        run(0x1e0db4 if busy else 0x1c3564, 0x260aa0)
        assert words(mid + 8, '<ii') == (47, -39)
        assert words(p2, '<I') == (9 if busy else 0,)
        held = words(pad + 0x18, '<Q')[0]
        assert reg(8) == held
        return held

    def consume(site=0x311778, player=P, was_moving=False):
        calls.clear()
        for number in range(20, 30):
            set_reg(number, 0xabba0000 + number)
        set_reg(22, int(was_moving))
        set_reg(19, player)
        run(site, site + 4)
        assert reg(0) == reg(19) == player
        assert all(reg(n) == 0xabba0000 + n for n in range(20, 30) if n != 22)
        return list(calls)

    # The SDK converts the axes into model space, then the native game
    # function updates P+0xa4. Use a rotated (orthonormal) local matrix so
    # accidentally applying a world vector twice will change the result.
    camera = P + 0x18000
    m.wq(MAIN + 0xb25e30, camera - 0x2a8)
    for actor, story in ((0,0), (2,0x1000), (2,0x80000000)):
        m.w(G + 0x503c, bytes([actor]))
        m.ww(G + 0x78, story)
        for x, y, heading, busy in ((4096,0,0.,False), (-4096,0,0.,True),
                                    (2457,3277,.75,False), (-2457,-3277,-1.1,True)):
            m.w(P + 0xa4, struct.pack('<3f', 100., 200., 300.))
            m.w(P + 0x2a8, struct.pack('<3f', 100., 200., 300.))
            m.w(P + 0x18, struct.pack('<12f', 0,0,1,100, 0,1,0,200, -1,0,0,300))
            m.wf(P + 0xb4, heading)
            m.set_view(-2.3, .45, 1000.)
            geometry = bytes(u.mem_read(G + 0x14c, 24))
            assert poll(x, y, busy=busy) == 0x2000000
            assert words(mid, '<ii') == (0, 0)
            assert consume() == [('sdk', x, y, 0)]
            pos = words(P + 0xa4, '<3f')
            scale = 29. / max(4096., math.hypot(x, y))
            dx = (math.sin(heading)*y - math.cos(heading)*x)*scale
            dz = (math.cos(heading)*y + math.sin(heading)*x)*scale
            assert math.dist(pos, (100.+dx, 200., 300.+dz)) < .002, (actor, x, y, pos)
            assert abs(m.rf(P + 0xb4)-heading) < 1.e-6
            assert reg(22) == 1, 'new displacement must schedule native Chase anchor update'
            # Run the native model update, then the native conditional publisher.
            # The collision pass between these two runs in Eden with world geometry.
            run(0x31177c, 0x311780)
            run(0x311824, 0x311840)
            anchor = words(camera + 0x1e0, '<12f')
            assert math.dist(anchor[3::4], pos) < .002, (anchor[3::4], pos)
            assert consume() == [] and words(P + 0xa4, '<3f') == pos
            assert reg(22) == 0, 'duplicate tick set the movement flag'
            assert bytes(u.mem_read(G + 0x14c, 24)) == geometry

    # First frame of side-stepping enters the actual packaged leg layer.
    # Releasing the stick requests that layer's ordinary fade-out.
    assert consume(0x2b8098) == [('legs', P, MAIN, 3)]
    assert poll(0, 0, mapped=0) == 0
    assert consume() == [] and reg(22) == 0
    assert consume(was_moving=True) == [] and reg(22) == 1
    assert consume(0x2b8098) == [('legs', P, MAIN, 1)]
    for y in (-4096, 4096):
        assert poll(0, y, mapped=3) == 3 and words(mid, '<ii') == (0, y//32)
        assert consume() == []

    for off, fmt, value in (
            (MAIN + 0xb2c7e0, '<I', frame + 9), (MAIN + 0xb2cc4c, '<I', 2),
            (G + 0x5020, '<I', 99), (G + 0x28, '<B', 4), (G + 0x1a8, '<I', 1 << 28),
            (P + 0x114, '<H', 0x600), (MAIN + 0x124ec50, '<Q', 0x10),
            (MAIN + 0x124ec50, '<Q', 0x800), (MAIN + 0x124ec50, '<Q', 0x40)):
        poll(4096, 0)
        old = bytes(u.mem_read(off, struct.calcsize(fmt)))
        m.w(off, struct.pack(fmt, value))
        assert consume() == [('original', 1, MAIN, P)], (hex(off), value)
        m.w(off, old)
    poll(-4096, 0)
    assert consume(0x2b8098, P+0x7000) == [('original', 3, MAIN, P+0x7000)]
    print('PASS signed and diagonal native displacement and Chase anchors in three campaigns, stable facing and view, '
          'per-frame dedupe, neutral and forward inputs, leg layer, and action/owner guards')


if __name__ == '__main__':
    main(*(Path(p) for p in sys.argv[1:]))
