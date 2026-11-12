"""Full controller publication against frozen R6 and candidate/real R7 IPS."""
from pathlib import Path
import argparse
import hashlib
import json
import math
import struct
import types

HERE=Path(__file__).resolve().parent
R6=HERE.parents[1]/"crm-p3-r6"
sha=lambda data:hashlib.sha256(data).hexdigest()


def load(code,bundle):
    path=R6/"transition-r6-actual-test.py"
    text=path.read_text(encoding="utf-8")
    text=text[:text.index("\ndef run():")]
    text=text.replace("O=Path(__file__).parent;B=Path(r'D:\\RE4\\mods\\crm-p3-r6')",f"O=Path({str(code)!r});B=Path({str(bundle)!r})")
    text=text.replace("O.parent/'crm-p3-r5/camera-r5-transition-native-test.py'",repr(str(R6.parent/'crm-p3-r5/camera-r5-transition-native-test.py')))
    text=text.replace("assert MAN['id']=='RE4-CRM-P3R6' and ","assert ")
    obj=types.ModuleType("actual_camera_release")
    obj.__file__=str(path)
    exec(compile(text,str(path),"exec"),obj.__dict__)
    return obj


def orientation(p):
    d=tuple(p[i+3]-p[i] for i in range(3))
    return math.atan2(d[0],d[2]),math.atan2(d[1],math.hypot(d[0],d[2]))


def wrap(x):
    return math.atan2(math.sin(x),math.cos(x))


def scene_type(t):
    R=t.R
    active=t.Actual
    class Scene(active):
        def __init__(self,*args,**kwargs):
            self.controller=False
            self.raw_prev=0
            self.native_weapon_hits=[]
            self.native_camera_hits=[]
            super().__init__(*args,**kwargs)
            # Reproduce the game's relocated Punisher (FN57) registration callback.
            self.put(self.b+0x1265a28,"Q",self.b+0x31cc60)
            self.put(self.p+0x938,"Q",self.save+0x800)
            self.put(self.save+0x838,"Q",self.save+0x900)
        def memory_write(self,u,access,address,size,value,data):
            if self.b+0xb2cf00<=address and address+size<=self.b+0xb2cf10:
                return
            return super().memory_write(u,access,address,size,value,data)
        def import_call(self,u,pc,size,data):
            if getattr(self,"controller",False):
                offset=pc-self.b
                if offset in (0x18520,0x18990,0x12040,0x317630,0x33cb00,0x13770,0x138b0):
                    self.native_camera_hits.append(offset)
                if offset==0x18520:
                    assert u.reg_read(R.UC_ARM64_REG_X0)==self.q
                    assert self.stack-0x370<=u.reg_read(R.UC_ARM64_REG_X1)<=self.stack-4
                    return
                if offset==0x1ea5c0: # terrain-height query; wall/ground solver 18990 remains native
                    self.api_return(integer=0)
                    return
            return super().import_call(u,pc,size,data)
        def input(self,axes=(0,0),held=0,**kwargs):
            # Use real previous-held PAD mask even on rapid successive presses.
            dest=self.b+0x260a9c
            hook=self.u.hook_add(t.t.UC_HOOK_CODE,lambda u,pc,size,data:self.put(self.pad+0x10,"Q",self.raw_prev),begin=dest,end=dest)
            try: result=super().input(axes=axes,held=held,**kwargs)
            finally:self.u.hook_del(hook)
            self.raw_prev=result[1]
            return result
        def draw(self,state,held=0,mode=10,right=(0,0),anchor=(0.,0.,0.),dt=1.,shoulder=None,input_state=None,override=None):
            self.put(self.g+0x1a8,"I",0);self.put(self.g+0x5090,"I",0x100);self.put(self.g+0x5094,"I",0)
            self.put(self.ctrl+0x54,"B",mode);self.put(self.p+0x114,"I",state if input_state is None else input_state)
            self.put(self.g+0xa4,"f",dt)
            self.input(held=held,rx=right[0],ry=right[1])
            self.put(self.p+0x114,"I",state)
            yaw=self.get(self.p+0xb4,"f")
            self.native_base(yaw,(0,1,0),anchor)
            c,si=math.cos(yaw),math.sin(yaw);h=self.head_bind
            mat=(c,0,si,anchor[0]+c*h[0]+si*h[2],0,1,0,anchor[1]+h[1],-si,0,c,anchor[2]-si*h[0]+c*h[2])
            self.u.mem_write(self.bones+4*0x1f0+0x18,struct.pack("<12f",*mat))
            if mode==17:
                # This mode uses a polymorphic producer. Its returned world point
                # is supplied as an interface, never in place of the Chase or final
                # pipeline. The real 11F30 dispatcher executes the vtable/copy.
                obj=self.b+0x1b66000
                self.put(self.ctrl+0x7b0,"Q",obj);self.put(obj,"Q",obj+0x400)
                self.put(obj+0x410,"Q",self.b+0x1e314)
                self.u.mem_write(obj+0xac,struct.pack("<8f",*shoulder))
            self.nativeprefix=self.controller=True
            self.seed_registers()
            self.u.reg_write(R.UC_ARM64_REG_X19,self.ctrl)
            self.u.reg_write(R.UC_ARM64_REG_X22,self.b+0xb1ae08)
            self.stop_pc=self.b+0x1207c
            try:
                self.u.emu_start(self.b+(0x1220c if mode==10 else 0x11f30),self.stop_pc,count=400000)
            except Exception as error:
                raise RuntimeError(dict(pc=hex(self.u.reg_read(R.UC_ARM64_REG_PC)-self.b),lr=hex(self.u.reg_read(R.UC_ARM64_REG_LR)-self.b),state=hex(state),mode=mode)) from error
            finally:
                self.nativeprefix=self.controller=False
            assert self.u.reg_read(R.UC_ARM64_REG_PC)==self.stop_pc
            assert self.u.reg_read(R.UC_ARM64_REG_SP)==self.stack and not self.get(self.state,"I")
            # FDF8..FE3C, including its optional 248-byte backup. This yields
            # the displayed G view rather than an assumed copy of filter+100.
            backup=self.b+0x1b66800
            if override is not None:
                self.u.mem_write(backup,bytes(self.u.mem_read(self.ctrl+0x88,248)))
                self.u.mem_write(backup+0xa4,struct.pack("<8f",*override))
                self.put(self.ctrl+0x278,"Q",backup)
                self.put(self.ctrl+0x50,"I",self.get(self.ctrl+0x50,"I")&~64)
            else:
                self.put(self.ctrl+0x278,"Q",0)
            self.seed_registers()
            self.u.reg_write(R.UC_ARM64_REG_X19,self.ctrl)
            self.u.reg_write(R.UC_ARM64_REG_X22,self.b+0xb1ae08)
            self.stop_pc=self.b+0xfe40
            self.u.emu_start(self.b+0xfdf8,self.stop_pc,count=40000)
            assert self.u.reg_read(R.UC_ARM64_REG_PC)==self.stop_pc
            data=bytes(self.u.mem_read(self.g+0x14c,32))
            assert data==(struct.pack("<8f",*override) if override is not None else bytes(self.u.mem_read(self.ctrl+0x12c,32)))
            p=struct.unpack("<8f",data); y,pitch=orientation(p)
            return dict(y=y,p=pitch,point=p,body=self.get(self.p+0xb4,"f"),
                        action=self.get(self.transition+0x24,"I"),flags=self.get(self.transition+0x10,"I"),
                        kind=self.get(self.b+0xb2cde0+0x68,"I"),standing=self.get(self.pitch_state,"f"))
    return Scene


def run_simple(variant,code,bundle):
    t=load(code,bundle)
    s=scene_type(t)()
    for i in range(18): stand=s.draw(0,right=(35 if 4<=i<11 else 0,-18 if 7<=i<12 else 0))
    s.put(s.p+0xb4,"f",-.8)
    aimed=[s.draw(0x01010600,16) for _ in range(8)]
    lower=[s.draw(0x00030600) for _ in range(5)]
    free=[s.draw(0) for _ in range(24)]
    def row(v):return tuple(round(math.degrees(v[k]),3) for k in ("y","p"))+(v["flags"],v["kind"])
    print(variant,"stand",row(stand),"aim",row(aimed[-1]),"lower",list(map(row,lower)),"firstfree",row(free[0]),"last",row(free[-1]),flush=True)
    return t,s,aimed,lower,free


if __name__=="__main__":
    run_simple("frozen-R6",R6,Path(r"D:\RE4\mods\crm-p3-r6"))
    run_simple("private-R7",HERE/"candidate",HERE/"candidate"/"private-package")
