"""Execute the new case text in ARM64. CRM_FONT_QA can name the user's stock common_p.fnt."""
import os
import struct
import sys
from pathlib import Path

from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as R
from test_c6_special import M, MAIN, MODDELTA, P, STOP


def sample_font():
    if 'CRM_FONT_QA' in os.environ:
        return Path(os.environ['CRM_FONT_QA']).read_bytes()
    b = bytearray(648)
    struct.pack_into('<II', b, 0, 32, 128)
    struct.pack_into('<IIQQQ', b, 32, 0x12345678, 1, 16, 48, 32)
    struct.pack_into('<HHIQ', b, 80, 768, 2048, 8, 88)
    struct.pack_into('<Q', b, 72, 88)
    struct.pack_into('<II', b, 120, 0x0f000001, 0)
    for i in range(260):
        b[128+2*i:130+2*i] = bytes((4, 32))
    return bytes(b)


def check(m):
    u, data = m.uc, sample_font()
    reg = lambda i: getattr(R, 'UC_ARM64_REG_X'+str(i))
    arg = lambda i: u.reg_read(reg(i))
    mem = lambda addr, n: bytes(u.mem_read(addr,n))
    gly, opens, loads, hooks = [], [], [], []
    def hook(off, fn):
        def call(uc, pc, size, opaque):
            fn()
            u.reg_write(R.UC_ARM64_REG_PC, arg(30))
        hooks.append(u.hook_add(UC_HOOK_CODE,call,begin=MAIN+off,end=MAIN+off))
    def native_font_file():
        assert mem(arg(1),32).split(b'\0')[0]==b'Contents:/bio4/font/common_p.fnt'
        opens.append(1);m.wq(arg(0),11);u.reg_write(reg(0),0)
    def read():
        assert arg(1)==11 and arg(2)==0 and arg(4)==len(data)
        m.w(arg(3),data);m.wq(arg(0),len(data));u.reg_write(reg(0),0)
    registry = MAIN+0x11829b0
    pack, dds, active = P+0x16000, P+0x16400, MAIN+0x124fab0
    def load():
        assert (arg(1),arg(2))==(0x0f000001,0)
        m.wq(registry,pack);m.ww(registry+8,0x0f000001)
        m.ww(pack+4,1);m.wq(pack+8,dds);m.ww(dds+4,0xffffffff);loads.append(1)
    def texture():
        assert mem(arg(1),8)==struct.pack('<II',0x0f000001,0)
        m.ww(dds+4,64);m.ww(arg(0),64);m.ww(arg(1)+4,0xff000040)
    def draw():
        x,y,c,w,h,col,_,font,vis=struct.unpack('<hhHBBIIQB',mem(arg(0),25))
        assert vis and col==0xf2eeddff and h>0 and w>0
        gly.append((x,y,c,w,h,font))
    def run(s, height, max_width, symbol="crm_case_text"):
        gly.clear()
        p=P+0x14000;m.w(p,s.encode()+b'\0')
        for i,v in enumerate((MAIN,p,0xf2eeddff)): u.reg_write(reg(i),v)
        for i,v in enumerate((30.,20.,height,max_width)):
            u.reg_write(getattr(R,'UC_ARM64_REG_S'+str(i)),struct.unpack('<I',struct.pack('<f',v))[0])
        u.reg_write(reg(30),STOP)
        u.emu_start(MAIN+MODDELTA+m.sym[symbol],STOP,count=400000)
        assert u.reg_read(R.UC_ARM64_REG_PC)==STOP and gly
        assert gly[-1][0]+gly[-1][3]-30<=max_width+1
        return list(gly)
    try:
        for i in range(64):m.ww(registry+i*16+8,0xffffffff)
        hook(0x654810,native_font_file);hook(0x654820,read);hook(0x654830,lambda:None)
        hook(0x654850,lambda:(m.wq(arg(0),len(data)),u.reg_write(reg(0),0)))
        hook(0x24c310,load);hook(0x23d0c0,texture);hook(0x23d550,lambda:None)
        hook(0x279ea0,lambda:None)
        hook(0x2b28e0,draw);hook(0x2b2a30,draw)
        row=run('Set Shortcut',10.,70.)
        assert [x[2] for x in row]==[57,69,84,57,72,79,82,84,67,85,84]
        assert opens==[1] and loads==[1]
        assert [x[2] for x in run('[A] Confirm    [B] Back',9.,200.) if x[2]>90]==[178,176]
        assert row==run('Set Shortcut',10.,70.)
        assert [x[2] for x in run('Saved',9.,50.)]==[57,65,86,69,68]
        whole = run('Set Shortcut',12.,200.,'crm_case_row_text')
        narrow = run('Set Shortcut',12.,59.,'crm_case_row_text')
        assert narrow[0][4] == whole[0][4] and narrow[-1][0] < whole[-1][0]
        native = mem(row[0][5],256)
        m.w(active,native)
        assert run('Set Shortcut',10.,70.)[0][5]==active and loads==[1]
    finally:
        for h in hooks:u.hook_del(h)
    print('PASS original Western font constructor, native glyph runs, stock Switch buttons and row fitting')


if __name__=='__main__':
    check(M(sys.argv[1],sys.argv[2]))
