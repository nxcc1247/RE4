"""Execute the real 25FB78 BL and real SDK sampler with six-axis IPC samples.

Only ordinary raw-pad input, libc memset, import resolution and the five NN
sensor exports are doubles. No fixture writes the published yaw/pitch pair.
"""
from pathlib import Path
import math
import struct
import sys

sys.dont_write_bytecode=True
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from unicorn import arm64_const as R

RAW=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
NN={0x2d1bd0:'style',0x2d4620:'handles',0x2d4680:'start',0x2d46d0:'stop',0x2d4b90:'state'}
pack=lambda fmt,*v:struct.pack('<'+fmt,*v)
def floats(data):return struct.unpack('<2f',data)
def f32(x):return struct.unpack('<f',pack('f',x))[0]

class SixAxis:
    def __init__(self,u,b,sdk,sub,rtld,g,stack):
        self.u=u;self.b=b;self.sdk=sdk;self.sub=sub;self.rtld=rtld;self.g=g;self.stack=stack
        self.enabled=False;self.events=[];self.rows=[];self.styles={0:1,32:0};self.sample=0;self.axes=(0.,0.,0.);self.attrs=1;self.count=None
        self.running=False;self.sampler=False
        self.r=lambda p,n:bytes(self.u.mem_read(p,n));self.w=lambda p,d:self.u.mem_write(p,d)
        self.get=lambda p,fmt='I':struct.unpack('<'+fmt,self.r(p,struct.calcsize('<'+fmt)))[0]
        self.put=lambda p,fmt,*v:self.w(p,pack(fmt,*v))
        for off in (0xb27138,0xb27140,0xb27150,0xb27168,0xb27170):self.put(b+off,'Q',b+struct.unpack_from('<Q',RAW,off)[0])
        self.put(b+0xb1ae08,'Q',g);self.put(b+0x11c7d50,'I',1);self.put(b+0x11c7d55,'B',0)
        self.put(b+0xb25158,'Q',b+0x653c40);self.put(b+0xb255b0,'Q',b+0x653c40);self.put(b+0xb24ce0,'Q',rtld+0x15d4)
        self.w(b+0xb2c780,bytes(0x30));self.put(b+0xb2c7e8,'Q',0)
    def returned(self,u,out):
        # NN/libc may clobber all caller-saved registers (and high D8..15),
        # while preserving the caller's platform register and callee-saved set.
        for j in range(18):u.reg_write(R.UC_ARM64_REG_X0+j,0xaba000+j)
        for j in [*range(8),*range(16,32)]:u.reg_write(R.UC_ARM64_REG_Q0+j,0xabcd1234000000000000000000000000+j)
        for j in range(8,16):u.reg_write(R.UC_ARM64_REG_Q0+j,(0xabcd1234<<64)|u.reg_read(R.UC_ARM64_REG_D0+j))
        u.reg_write(R.UC_ARM64_REG_NZCV,0x90000000);u.reg_write(R.UC_ARM64_REG_X0,out);u.reg_write(R.UC_ARM64_REG_PC,u.reg_read(R.UC_ARM64_REG_LR))
    def boundary(self,u,pc):
        if not self.running:return False
        b=self.b;off=pc-b;x=[u.reg_read(R.UC_ARM64_REG_X0+i)for i in range(4)]
        if off==0x25f680:self.events.append(['native-pad']);return False
        if off==0x2202f0:
            assert x[0]==0;self.w(x[1],bytes(24));self.events.append(['neutral-pad-report']);self.returned(u,0);return True
        if off==0x653ce0:
            assert 0<=x[2]<=0x1000;self.w(x[0],bytes([x[1]&255])*x[2]);self.returned(u,x[0]);return True
        if off==0x2202a0:
            self.events.append(['pad-connected-event']);self.returned(u,0);return True
        if off==0x654540:
            assert self.get(x[0])==0;self.put(b+0xb25158,'Q',self.sdk+0x2d1bd0);self.events.append(['main-nn-style-resolve']);self.returned(u,self.styles.get(0,0));return True
        if off==0x654df0:
            self.put(b+0xb255b0,'Q',self.sub+0x1288e0);self.events.append(['main-movie-resolve']);self.returned(u,42);return True
        if pc==self.sdk+0x4e7960:
            assert x[0]==b+0xb2c780 and x[1] in (0,32);self.events.append(['actual-sdk-sampler',x[1]]);self.sampler=True;return False
        name=NN.get(pc-self.sdk)
        if name is None:return False
        assert self.sampler and u.reg_read(R.UC_ARM64_REG_SP)%16==0
        handle=0x100
        if name=='style':
            ident=self.get(x[0]);assert ident in (0,32);out=self.styles.get(ident,0);info=[ident,out]
        elif name=='handles':
            ident=self.get(x[2]);style=x[3];assert ident in (0,32) and style in (1,2,4) and x[1]==(2 if style==4 else 1)
            for i in range(x[1]):self.put(x[0]+4*i,'I',handle+i)
            out=x[1] if self.count is None else self.count;info=[ident,style,out]
        elif name in ('start','stop'):
            h=self.get(x[0]);assert h in (0x100,0x101);out=0;info=[h]
        else:
            h=self.get(x[1]);assert h in (0x100,0x101)
            payload=bytearray(0x60);struct.pack_into('<Q',payload,8,self.sample);struct.pack_into('<3f',payload,0x1c,*self.axes);payload[0x58]=self.attrs;self.w(x[0],bytes(payload));out=0;info=[self.sample,h,self.attrs]
        self.events.append([name,*info]);self.returned(u,out);return True
    def poll(self,seq,axes=(0.,0.,0.),*,styles=None,preferred=0,attrs=1,dt=1.,count=None):
        if styles is not None:self.styles=dict(styles)
        self.sample=seq;self.axes=tuple(axes);self.attrs=attrs;self.count=count;self.events=[];self.sampler=False
        self.put(self.g+0xa4,'f',dt);self.put(self.b+0x113e05c,'I',int(preferred!=32))
        ctx=self.u.context_save();u=self.u
        for i in range(18,30):u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),0x12345000+i)
        for i in range(8,16):u.reg_write(R.UC_ARM64_REG_Q0+i,(0xab123<<64)|(300+i))
        u.reg_write(R.UC_ARM64_REG_X0,0);u.reg_write(R.UC_ARM64_REG_SP,self.stack);u.reg_write(R.UC_ARM64_REG_LR,self.b+0x25fb7c)
        self.running=True
        try:
            u.emu_start(self.b+0x25fb78,self.b+0x25fb7c,count=45000)
            assert u.reg_read(R.UC_ARM64_REG_PC)==self.b+0x25fb7c and u.reg_read(R.UC_ARM64_REG_SP)==self.stack
            assert all(u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}'))==0x12345000+i for i in range(18,30))
            assert all(u.reg_read(R.UC_ARM64_REG_D0+i)==300+i for i in range(8,16))
            result=u.reg_read(R.UC_ARM64_REG_X0);assert result==1 and self.sampler and ['native-pad'] in self.events
        finally:self.running=False;u.context_restore(ctx)
        assert self.get(self.b+0xb2c7a0,'Q')==self.sdk+0x4e7960 and self.get(self.b+0xb2c7a8,'Q')==self.sub+0x3418cc and self.get(self.b+0xb2c7e8,'Q')==self.rtld+0x19a4
        row=dict(request_seq=seq,axes=list(self.axes),attr=attrs,dt=dt,returned=result,poll_epoch=self.get(self.b+0xb2ccc0),aim_epoch_before=self.get(self.b+0xb2c7e0),yaw_pitch=floats(self.r(self.b+0xb2c780,8)),active=self.get(self.b+0xb2c794),id_style=struct.unpack('<II',self.r(self.b+0xb2c788,8)),last_seq=self.get(self.b+0xb2c798,'Q'),ipc=list(self.events))
        self.rows.append(row);return row
