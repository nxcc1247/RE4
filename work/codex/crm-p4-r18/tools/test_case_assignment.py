"""Exercise the patched 1.0.2 item action dispatcher, stock rows and registration panel."""
from pathlib import Path
import struct
import sys

from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as R
from test_c6_special import G, MAIN, MODDELTA, P, STOP, M


def main(package, elf):
    m = M(package, elf)
    u, module = m.uc, MAIN+MODDELTA
    action, menu, puzzle, board, piece, item, units, sysobj = (
        P+n for n in (0x4000,0x5000,0x6000,0x6100,0x6200,0x6300,0x7000,0xa800))
    manager, pad = MAIN+0x124d918, MAIN+0x124ec38
    up, down, right, left = (1 << n for n in (24,25,26,27))
    a, b = 1 << 31, 1 << 30
    reg = lambda i: getattr(R, 'UC_ARM64_REG_X'+str(i))
    arg = lambda i: u.reg_read(reg(i))
    slots, saves, rects, panels = {}, [], [], []
    frame = 1

    def stub(address, fn):
        def hook(uc, _, size, data):
            out = fn()
            if out is not None:
                uc.reg_write(reg(0), int(out))
            uc.reg_write(R.UC_ARM64_REG_PC,arg(30))
        u.hook_add(UC_HOOK_CODE,hook,begin=address,end=address)

    def save():
        slots[arg(1),arg(2)] = arg(3)
        saves.append((arg(1),arg(2),arg(3)))
        return 1

    def rectangle_batch():
        rects.extend(struct.iter_unpack('<ffffI', bytes(u.mem_read(arg(1),arg(2)*20))))

    stub(module+m.sym['crm_shortcut_set'],save)
    stub(module+m.sym['crm_shortcut_get'],lambda: slots.get((arg(1),arg(2)),0xffff))
    stub(module+m.sym['crm_shortcut_rects'],rectangle_batch)
    stub(module+m.sym['crm_shortcut_icons'],lambda: panels.append(arg(2)))
    stub(MAIN+0x261c20,lambda: None)
    m.wq(MAIN+0xb25da8,pad)
    m.wq(MAIN+0xb25d78,MAIN+0xb1ae08)
    m.wq(MAIN+0xb1ae08,G)
    m.wq(MAIN+0xb1ae10,sysobj)
    m.wq(MAIN+0x1272168,piece)
    m.wq(menu+0x338,puzzle)
    m.wq(puzzle,board)
    m.wq(puzzle+0x58,board)
    m.wq(piece+0x30,item)
    m.wq(manager+0x20,item)
    m.ww(manager+0x30,1)
    m.w(item,struct.pack('<HHBBHH4B',35,1,1,0,0,0,0,0,0,1))
    m.w(action+0x124,b'\x03')
    for n,offset in enumerate((0x20,0x30,0x50,0x60,0x70)):
        m.wq(action+offset, units+n*0x100)
    m.wf(units+0xa4,.262)
    m.wf(units+0xa8,92.451)
    m.wf(units+0x100+0xa4,80)
    m.wf(units+0x100+0xf0,65)
    # Observe where retail confirm/cancel would go. The native up/down
    # wrap and highlight routines still run unchanged up to their epilogue.
    route = []
    for off, tag in ((0x4d2580,'idle'),(0x4d2040,'native A'),(0x4d1a98,'native B')):
        def boundary(uc, addr, size, tag):
            route.append(tag)
            uc.emu_stop()
        u.hook_add(UC_HOOK_CODE,boundary,tag,begin=MAIN+off,end=MAIN+off)

    def step(press):
        nonlocal frame
        frame += 1
        m.ww(G+0x5380,frame)
        m.wq(pad+0x20,press)
        m.wq(pad+0x30,press)
        u.reg_write(reg(19),action)
        u.reg_write(reg(20),menu)
        u.reg_write(reg(24),MAIN+0x1272168)
        sp = u.reg_read(R.UC_ARM64_REG_SP)
        route.clear()
        u.emu_start(MAIN+0x4d1a5c,STOP,count=10000)
        assert route and u.reg_read(R.UC_ARM64_REG_SP) == sp
        return route[-1]

    def call(name):
        u.reg_write(reg(0),MAIN)
        u.reg_write(reg(30),STOP)
        u.emu_start(module+m.sym[name],STOP,count=200000)
        assert u.reg_read(R.UC_ARM64_REG_PC) == STOP

    def draw():
        panels.clear()
        rects.clear()
        call('crm_case_assignment_draw')
        return panels[:]

    row = lambda: u.mem_read(menu+0x2f4,1)[0]
    for profile,(actor,flags) in enumerate(((0,0),(2,0x1000),(2,0x80000000))):
        m.w(G+0x503c,bytes([actor]))
        m.ww(G+0x78,flags)
        m.w(menu+0x2f4,b'\x00')
        for lang in (2,7,8):
            m.w(sysobj+8,bytes([lang]))
            assert step(0)=='idle' and draw()==[] and len(rects)>30
            assert abs(rects[0][0]-256.21)<.01 and abs(rects[0][1]-170.04)<.01
        assert step(a)=='native A'
        assert step(0)=='idle'
        assert step(down)=='idle' and row()==1
        assert step(down)=='idle' and row()==2
        assert step(down)=='idle' and step(a)=='idle' and draw()==[0]
        assert step(b)=='idle' and draw()==[]
        assert not any(key==profile for key,_,_ in saves)
        assert step(up)=='idle' and row()==2
        assert step(a)=='native A'
        for first,direction in enumerate((up,right,down,left)):
            m.w(menu+0x2f4,b'\x00')
            assert step(up)=='idle' and step(a)=='idle'
            assert step(direction)=='idle' and draw()==[first*2]
            assert step(direction)=='idle' and draw()==[first*2+1]
            assert step(a)=='idle' and saves[-1]==(profile,first*2+1,35) and draw()==[]
            assert step(b)=='native B'
    # New stock/ownership state must be revalidated before confirming.
    assert step(up)=='idle' and step(a)=='idle'
    m.w(item+4,b'\x00')
    count=len(saves)
    assert step(a)=='idle' and len(saves)==count
    assert step(b)=='idle' and step(b)=='native B'
    m.w(item+4,b'\x01')
    for off in (4,12):
        m.w(item,struct.pack('<H',off))  # ammo/mission item keep only the original menu
        m.w(menu+0x2f4,b'\x00')
        assert step(up)=='idle' and row()==2 and draw()==[] and not rects
        assert step(a)=='native A'
    m.w(item,struct.pack('<H',35))
    assert step(0)=='idle' and draw()==[] and rects
    m.ww(G+0x5380,frame+3)
    assert draw()==[] and not rects
    print('PASS native item action A/B, appended row wrapping, localized graphics, all eight slots, '
          'three profiles, cancel, stale/sold/mission item guards and frame expiry')


if __name__ == '__main__':
    main(*map(Path,sys.argv[1:]))
