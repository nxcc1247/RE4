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
    slots, saves, rects, panels, labels = {}, [], [], [], []
    frame = 1
    writable = True

    def stub(address, fn):
        def hook(uc, _, size, data):
            out = fn()
            if out is not None:
                uc.reg_write(reg(0), int(out))
            uc.reg_write(R.UC_ARM64_REG_PC,arg(30))
        u.hook_add(UC_HOOK_CODE,hook,begin=address,end=address)

    def save():
        if not writable:
            return 0
        slots[arg(1),arg(2)] = arg(3)
        saves.append((arg(1),arg(2),arg(3)))
        return 1

    def rectangle_batch():
        rects.extend(struct.iter_unpack('<ffffI', bytes(u.mem_read(arg(1),arg(2)*20))))

    def text_label():
        name = bytes(u.mem_read(arg(1), 80)).split(b'\0')[0].decode()
        dims = [struct.unpack('<f', struct.pack('<I', u.reg_read(getattr(R, f'UC_ARM64_REG_S{i}'))))[0]
                for i in range(4)]
        labels.append((name, *dims, arg(2)))

    stub(module+m.sym['crm_case_text'], text_label)
    stub(module+m.sym['crm_case_row_text'], text_label)
    stub(module+m.sym['crm_shortcut_set'],save)
    def read_profile():
        m.w(arg(2), struct.pack('<8H', *(slots.get((arg(1), i), 0xffff) for i in range(8))))
    stub(module+m.sym['crm_shortcut_profile'], read_profile)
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
    # Real ITA search and real weapon-menu builder. Each template owns a
    # distinct native unit array; mirror groups have opposite border widths.
    table = MAIN+0x4700000
    ita = P+0xc000
    m.wq(MAIN+0xb26c90,ita)
    m.wq(ita+0x58,table)
    m.w(MAIN+0x124d5f8,b'\x01')
    m.ww(ita,64)
    for group in range(2):
        for index in range(32):
            unit = table + (group*32+index)*0x170
            m.w(unit,bytes([5,0,0x1c+group,index]))
            m.w(unit+0x9a,bytes([0x7f]))
            m.w(unit+0xfc,bytes([95 if index & 1 else 205]*3+[255]))
            if index in (0,0x10):
                m.wf(unit+0xa4,20.)
                m.wf(unit+0xa8,90.)
            elif index in (2,0x12):
                m.wf(unit+0xa4,-80. if group else 80.)
                m.wf(unit+0xf0,65. if index==2 else 87.)
            elif index in (0x16,0x17):
                m.wf(unit+0xa8,-25.)

    ptr = lambda addr: int.from_bytes(u.mem_read(addr,8),'little')
    byte = lambda addr: u.mem_read(addr,1)[0]
    row = lambda: byte(menu+0x2f4)
    def build(mirror=0,kind=0):
        u.reg_write(reg(0),kind)
        u.reg_write(reg(1),action+0x20)
        u.reg_write(reg(2),action+0x124)
        u.reg_write(reg(3),mirror)
        u.reg_write(reg(19),menu)
        u.reg_write(reg(20),action)
        u.emu_start(MAIN+0x4d1644,MAIN+0x4d1698,count=20000)
        assert u.reg_read(R.UC_ARM64_REG_PC)==MAIN+0x4d1698
        m.w(menu+0x2f4,b'\0')
        m.w(action+0x125,b'\x01')
        return byte(action+0x124)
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
        labels.clear()
        panels.clear()
        rects.clear()
        call('crm_case_assignment_draw')
        return panels[:]

    def command(index):
        m.w(menu+0x2f4,bytes([index]))
        u.reg_write(reg(19),action)
        u.reg_write(reg(20),menu)
        u.emu_start(MAIN+0x4d206c,MAIN+0x4d25bc,count=100)
        assert u.reg_read(R.UC_ARM64_REG_PC)==MAIN+0x4d25bc
        return arg(8)

    from test_playable_roles import ROLES
    for profile,(actor,flags) in enumerate(ROLES):
        m.w(G+0x503c,bytes([actor]))
        m.ww(G+0x78,flags)
        if actor == 1:
            assert build() == 3  # Ashley's inventory retains the native action list.
            continue
        for mirror in (0,1):
            assert build(mirror)==4
            ids = [byte(ptr(action+0x20+8*i)+3) for i in range(14)]
            assert ids==[0x10,0x11,0x12,0x13,0x1c,0x1d,*range(0x14,0x1c)],ids
            for i in range(14):
                unit=ptr(action+0x20+8*i)
                assert byte(unit+2)==0x1c+mirror
                assert byte(unit+0x9a)==(0x7f if i in (8,9) else 0x70)
            assert m.rf(ptr(action+0x30)+0xf0)==87.0
            assert [command(i) for i in (0,2,3)]==[0,5,6]
            m.w(menu+0x2f4,b'\0')
            assert step(0)=='idle' and draw()==[] and not rects
            name,x,y,height,width,tint=labels[0]
            assert name=='Set Shortcut' and 130<y<152 and 9<height<12
            assert abs(x-(210.4 if mirror else 274.4))<.01 and abs(width-59.2)<.01 and tint==0xa0a0a0ff,labels
            assert step(up)=='idle' and row()==3
            assert step(down)=='idle' and row()==0
            assert step(down)=='idle' and row()==1
            assert byte(ptr(action+0x60))&8 and not byte(ptr(action+0x50))&8
            assert draw()==[] and labels[0][-1]==0xffffffff
            assert step(a)=='idle' and draw()==[0] and len(rects)==4
            assert labels[-1][0]=='[A] Confirm    [B] Back'
            assert step(b)=='idle' and row()==1 and draw()==[]
            assert step(b)=='native B'
        for first,direction in enumerate((up,right,down,left)):
            assert build()==4 and step(down)=='idle' and row()==1
            assert step(a)=='idle'
            assert step(direction)=='idle' and draw()==[first*2]
            assert step(direction)=='idle' and draw()==[first*2+1]
            assert step(a)=='idle' and saves[-1]==(profile,first*2+1,35)
            assert draw()==[] and labels[0][0]=='Saved'
            assert step(b)=='native B'
    assert build()==4 and step(down)=='idle' and step(a)=='idle'
    assert step(left)=='idle' and draw()==[6]
    writable = False
    count = len(saves)
    assert step(a)=='idle' and draw()==[6] and len(saves)==count
    assert [label[0] for label in labels[-2:]]==['Could not save shortcut.', '[A] Retry    [B] Back']
    writable = True
    assert step(a)=='idle' and draw()==[] and labels[0][0]=='Saved'
    assert len(saves)==count+1 and saves[-1][1]==6
    assert step(a)=='idle'
    m.w(item+4,b'\0')
    count=len(saves)
    assert step(a)=='idle' and len(saves)==count
    assert step(b)=='idle' and step(b)=='native B'
    assert build()==3
    m.w(item+4,b'\1')
    for item_id in (4,12):
        m.w(item,struct.pack('<H',item_id))
        assert build()==3
        assert [command(i) for i in (0,1,2)]==[0,5,6]
        m.w(menu+0x2f4,b'\0')
        assert step(up)=='idle' and row()==2 and draw()==[] and not labels
    assert build(kind=1)==4
    assert byte(ptr(action+0x60)+0x9a)==0x70 and draw()==[] and not labels
    m.w(item,struct.pack('<H',35))
    assert build()==4 and step(0)=='idle' and draw()==[] and labels
    m.ww(G+0x5380,frame+3)
    assert draw()==[] and not labels
    print('PASS four-row stock ITA bounds/visibility, mirrored row label, native highlight, '
          'wrapping, original commands, A/B, eight armed profiles and unarmed Ashley')


if __name__ == '__main__':
    main(*map(Path,sys.argv[1:]))
