"""Run the shipped role gates and damage-to-field camera for every playable context."""
import math
import struct
import sys

from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as R
from test_c6_special import G, M, MAIN, MODDELTA, P, STOP

# In saved-shortcut profile order. The stock Mercenaries actor order differs
# from its select screen (the game presents Krauser before HUNK).
ROLES = ((0, 0), (2, 0x1000), (2, 0x80000000), (1, 0),
         (0, 0x40000000), (2, 0x40000000), (3, 0x40000000),
         (4, 0x40000000), (5, 0x40000000))


def check(m):
    u = m.uc
    def run(start, end, args=()):
        for n, value in enumerate(args):
            u.reg_write(getattr(R,'UC_ARM64_REG_X'+str(n)), value)
        u.reg_write(R.UC_ARM64_REG_X30, STOP)
        u.emu_start(start,end,count=20000)
        assert u.reg_read(R.UC_ARM64_REG_PC) == end, hex(start)

    def libm(fn):
        def impl(uc, address, size, user):
            def f(reg):
                return struct.unpack('<f',uc.reg_read(reg).to_bytes(4,'little'))[0]
            x = f(R.UC_ARM64_REG_S0)
            value = fn(x,f(R.UC_ARM64_REG_S1)) if fn == math.atan2 else fn(x)
            uc.reg_write(R.UC_ARM64_REG_S0, int.from_bytes(struct.pack('<f',value),'little'))
            uc.reg_write(R.UC_ARM64_REG_PC,uc.reg_read(R.UC_ARM64_REG_X30))
        return impl

    for offset, fn in ((0x654090,math.atan2),(0x654050,math.cos),(0x654060,math.sin)):
        u.hook_add(UC_HOOK_CODE,libm(fn),begin=MAIN+offset,end=MAIN+offset)
    def clear_ray(uc,addr,size,user):
        uc.reg_write(R.UC_ARM64_REG_X0,0)
        uc.reg_write(R.UC_ARM64_REG_PC,uc.reg_read(R.UC_ARM64_REG_X30))
    u.hook_add(UC_HOOK_CODE,clear_ray,begin=MAIN+0x10940,end=MAIN+0x10940)
    eye, tr, pin, pitch = P+0x16000, MAIN+0xb2cc40, MAIN+0xb2c740, MAIN+0xb2c800
    m.w(G+0x28,b'\x03')
    m.wf(G+0xa4,1.)
    m.wq(MAIN+0x124ec50,0)
    m.w(MAIN+0x113176c,b'\x0a')
    m.ww(G+0x5020,0x500)
    m.ww(P+0x544,0x800)
    first = MAIN+MODDELTA+m.sym['crm_hit_return_view']
    def frame(epoch,state,hp,yaw,angle,origin=(0.,1500.,-1800.),manual=0):
        c = math.cos(angle)*2000.
        x,y,z = origin
        m.w(eye,struct.pack('<6f',x,y,z,x+c*math.sin(yaw),
                            y+math.sin(angle)*2000.,z+c*math.cos(yaw)))
        m.ww(P+0x114,state)
        m.ww(G+0x5028,hp)
        m.ww(MAIN+0xb2c7e0,epoch)
        run(first,STOP,(MAIN,eye,eye+12,manual))
        x,y,z,tx,ty,tz = struct.unpack('<6f',u.mem_read(eye,24))
        return math.atan2(tx-x,tz-z), math.atan2(ty-y,math.hypot(tx-x,tz-z))

    for n,(actor,flags) in enumerate((*ROLES,(6,0),(2,0),(1,0x40000000),(0,0xc0001000))):
        m.w(G+0x503c,bytes([actor]))
        m.ww(G+0x78,flags)
        valid = n<len(ROLES)
        for offset,arg,out in ((0x5d3e14,1,8),(0x5dac64,1,8),(0x5df948,9,8),(0x5f12e8,8,9)):
            u.reg_write(getattr(R,'UC_ARM64_REG_X'+str(arg)),G)
            u.reg_write(R.UC_ARM64_REG_NZCV,0xa0000000)
            run(MAIN+offset,MAIN+offset+4)
            assert u.reg_read(getattr(R,'UC_ARM64_REG_X'+str(out))) == int(not valid)
            assert u.reg_read(R.UC_ARM64_REG_X30)==STOP and u.reg_read(R.UC_ARM64_REG_NZCV)==0xa0000000
        if not valid:
            continue
        for event,first_state in enumerate((0x10001,0x10002,0x10004)):
            base = 10000*(n+1)+100*event
            m.ww(tr+12,base)
            m.ww(pin+4,0)
            m.ww(pitch+4,0)
            desired = tuple(map(math.radians,(162.57,-49.87)))
            # Status banks observed immediately before the island soldier's grab.
            m.ww(G+0x5090,0x03000110)
            m.ww(G+0x5094,0x0a000200)
            m.ww(G+0x5098,0x00100000)
            frame(base,0x1010000,1200,*desired)
            for k,state in enumerate((first_state,first_state,0xa0001,0x10000,0x10000),1):
                if first_state == 0x10004:
                    m.ww(G+0x5094,0x0a008200 if k<=2 else 0x0a000200)
                    m.ww(G+0x5098,0x40100000 if k==3 else 0x00100000)
                if k==4:
                    m.wq(tr,P)
                    m.ww(tr+8,0x500)
                    m.ww(tr+0x10,0x41)
                    m.ww(tr+0x24,0)
                    for address in (pin,pitch):
                        m.wq(address+8,P)
                        m.ww(address+4,1)
                got = frame(base+k,state,820,-1.64,-.165)
                assert math.dist(got,desired)<.0001,(n,hex(state),got)
            assert abs(m.rf(pin+0x10)-desired[0])<.0001
            # A live scripted camera may take ownership on the very next tick.
            m.w(MAIN+0x113176c,b'\x0b')
            assert math.dist(frame(base+6,0x10000,820,0.,.1),(0.,.1))<.0001
            m.w(MAIN+0x113176c,b'\x0a')
    # User's r11d platform with Ashley: 17 keeps running two ticks after the
    # callback releases the player. On the live build Chase then reset 40/26
    # degrees in one frame. Also cover a vault, a ladder, and an unsafe exit.
    m.w(G+0x503c,b'\x00')
    m.ww(G+0x78,0)
    m.ww(G+0x5020,0x11d)
    manager = P+0xe000
    m.wq(MAIN+0xb25e30,manager)
    for case,(action,blocked) in enumerate(((0x104,''),(0x40e00,''),(0xc00,''),(0x1000,''),
                                           (0x104,'cut'),(0x104,'extra'),(0x104,'room'),
                                           (0x104,'event'),(0x600,'gun'))):
        epoch = 101000+100*case
        before = tuple(map(math.radians,(74.9535,-2.9379)))
        after = tuple(map(math.radians,(35.136,-28.9996)))
        m.ww(tr+12,epoch)
        m.ww(G+0x5020,0x11d)
        m.ww(G+0x5090,0x03080110)
        m.ww(G+0x5094,0x40600 if blocked=='event' else 0x600)
        m.ww(G+0x5098,0)
        m.wq(manager+0x278,P+0xf000 if blocked=='extra' else 0)
        m.w(MAIN+0x113176c,bytes([5 if blocked=='cut' else 17]))
        for i,(state,angle) in enumerate(((action,(.12,.23)),(action,before),(0,before),(0x200,before))):
            assert math.dist(frame(epoch+i,state,821,*angle),angle)<.0001,(case,i,'action camera')
            assert u.reg_read(R.UC_ARM64_REG_W0)==0
        m.w(MAIN+0x113176c,bytes([10]))
        m.ww(G+0x5094,0x604)
        if blocked=='room': m.ww(G+0x5020,0x116)
        for i in range(24):
            got=frame(epoch+4+i,0x10200,821,*after,origin=(1600.,1800.,0.))
            assert math.dist(got,after if blocked else before)<.0001,(action,blocked,i,got)
            if not blocked:
                assert math.dist(struct.unpack('<3f',u.mem_read(eye,12)),(0.,1500.,-1800.))<.1
    m.wq(manager+0x278,0)
    # A neutral or late-aim damage recovery must not blend its eye toward a
    # live native boom on the wrong side while the orbit is still reacquiring.
    m.w(MAIN+0x113176c,bytes([10]))
    m.ww(G+0x5094,0x604)
    before=(1.2,-.3)
    frame(102000,0x10000,820,*before)
    frame(102001,0x10001,730,-1.1,.1,origin=(1600.,1800.,0.))
    for i in range(25):
        got=frame(102002+i,0x10000,730,-1.1,.1,origin=(1600.,1800.,0.))
        assert math.dist(got,before)<.0001
        assert math.dist(struct.unpack('<3f',u.mem_read(eye,12)),(0.,1500.,-1800.))<.1,('damage eye',i)
    manual = P+0x16700
    m.w(manual,struct.pack('<II',0x52800020,0xd65f03c0))
    axis=MAIN+MODDELTA+m.sym['crm_aim_stick_axis']
    def right(uc,*_):
        stick = 0. if uc.reg_read(R.UC_ARM64_REG_W1) else .5
        uc.reg_write(R.UC_ARM64_REG_S0,struct.unpack('<I',struct.pack('<f',stick))[0])
        uc.reg_write(R.UC_ARM64_REG_PC,uc.reg_read(R.UC_ARM64_REG_X30))
    hook=u.hook_add(UC_HOOK_CODE,right,begin=axis,end=axis)
    moved=frame(102027,0x10000,730,-1.1,.1,manual=manual)
    u.hook_del(hook)
    assert abs(moved[0]-(before[0]-.03))<.0002 and abs(moved[1]-before[1])<.0001
    rear=MAIN+0xb2cde0
    m.wq(rear+0x58,P)
    m.ww(rear+0x60,0x11d)
    m.ww(rear+0x64,101800)
    m.ww(rear+0x68,1)
    m.ww(rear+0x8c,1)
    assert math.dist(frame(102028,0x10000,730,-1.1,.1),(-1.1,.1))<.0001
    print('PASS r11d partner interaction and field vault/drop/ladder final heading, native staged cameras, neutral damage boom, manual turn and recenter')
    # The first CAMERA copy is sometimes followed by the grab's own camera at
    # FE3C. Exercise both copies, including the attacker's source/FOV and the
    # one-frame catch flag that can outlast the actual grab.
    primary, alternate, dst = P+0x14800, P+0x14900, G+0xa8
    def camera(at, yaw, fov):
        m.w(at,bytes(0xf8))
        m.w(at+0xa4,struct.pack('<8f',0.,1500.,-1500.,1500.*math.sin(yaw),
                                1500.,-1500.+1500.*math.cos(yaw),0.,fov))

    # Only replace the imported renderer's platform call; check the actual
    # resolved eye/target and lens delivered to the final native camera.
    u.hook_add(UC_HOOK_CODE,clear_ray,begin=MAIN+0x19f60,end=MAIN+0x19f60)
    pad_reader = MAIN+MODDELTA+m.sym['crm_sv_right_stick']
    u.hook_add(UC_HOOK_CODE,clear_ray,begin=pad_reader,end=pad_reader)
    m.wq(MAIN+0x1265a28,0)
    m.w(G+0x503c,b'\x02')
    m.ww(G+0x78,0x80000000)
    m.ww(tr+12,0x210)
    m.ww(G+0x5090,0x03000110)
    m.ww(G+0x5098,0x00100000)
    for k,(state,caught) in enumerate(((0x10000,0),(0x10004,0x8000),(0x30004,0xa000),
                                       (0,0xa000),(0x10000,0))):
        m.ww(G+0x5094,0x0a000200|caught)
        m.ww(P+0x114,state)
        m.ww(G+0x5028,880)
        m.ww(MAIN+0xb2c7e0,700000+k)
        camera(primary,.9 if k==0 else -1.,50.)
        for i,value in enumerate((dst,primary,0xf8)):
            u.reg_write(getattr(R,'UC_ARM64_REG_X'+str(i)),value)
        u.reg_write(R.UC_ARM64_REG_X30,MAIN+0xfe24)
        u.emu_start(MAIN+MODDELTA+m.sym['crm_hook_display'],MAIN+0xfe24,count=40000)
        assert u.reg_read(R.UC_ARM64_REG_PC)==MAIN+0xfe24
        camera(alternate,-1.5,56.)
        run(MAIN+0xfe3c,MAIN+0xfe40,(dst,alternate,0xf8))
        pose=struct.unpack('<8f',u.mem_read(dst+0xa4,32))
        shown=math.atan2(pose[3]-pose[0],pose[5]-pose[2])
        assert abs(shown-(-1.5 if k==0 else .9))<.0001,(k,shown)
        assert pose[-1]==56.
    print('PASS native second camera copy during a grab, preserved lens, neutral escape '
          'with stale catch flag, and unrestricted non-damage camera')

    print('PASS nine playable contexts, four native legacy gates, invalid actors, '
          'sideways/downward hit, damaging grab, both orbit axes and scripted camera handoff')


if __name__=='__main__':
    check(M(*sys.argv[1:]))
