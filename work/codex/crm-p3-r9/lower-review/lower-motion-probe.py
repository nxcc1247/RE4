"""Exercise R7 camera/input and native Punisher -> idle -> walk/run with real FCVs."""
from pathlib import Path
import argparse
import json
import inspect
import math
import runpy
import struct
import sys
import textwrap

HERE=Path(__file__).resolve().parent
R7=HERE.parents[1]/"crm-p3-r7"
sys.path[:0]=[str(R7),str(R7.parent/"pydeps"),r"D:\RE4\tools"]
import ips_patch
from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as reg
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM

cam=runpy.run_path(str(R7/"camera-review/aim-release-proof.py"))
gun=runpy.run_path(str(R7/"camera-review/punisher-sequence.py"))
flat=Path(r"D:\RE4\game\main_102_flat.bin").read_bytes()


class Actor(gun["Punisher"]):
    """Real ordinary state handlers and movement root on the native actor fixture."""
    def __init__(self,main_patch):
        self.extra_hits=[]
        super().__init__()
        _,records=ips_patch.parse_ips(main_patch)
        for fileoff,payload in records:
            self.w(fileoff-0x100,payload)
        self.u.ctl_flush_tb()
        table=0x2040000
        self.w(self.p+0x548,struct.pack("<Q",table))
        self.w(self.g+0x5034,b"\x08") # Punisher registration-key fixture
        leon_vtable=struct.unpack_from("<Q",flat,0xb27f20)[0]+16
        assert struct.unpack_from("<Q",flat,leon_vtable+0x58)[0]==0x31ed40
        self.w(self.p,struct.pack("<Q",leon_vtable))
        self.w(self.p+0x968,struct.pack("<Q",0x2095000))
        self.w(0x2095000,struct.pack("<Q",self.p))
        general=0x2030000
        self.w(self.g+0x70,struct.pack("<Q",general))
        for off in range(0,0x400,8):
            self.w(general+off,struct.pack("<II",self.clip(0xb)-general,self.clip(0xc)-general))
        for off,clip in ((0xe0,0x15),(0x108,0x11),(0x100,0xb)):
            self.w(general+off,struct.pack("<II",self.clip(clip)-general,self.clip(clip+1)-general))
        # Original resource offsets for standing, forward walk, back walk and run.
        for offset,clip in ((0,0xb),(0x10,0x11),(0x30,0x15),(0x40,0x13),
                            (0x1c8,0x11),(0x1f8,0xb)):
            self.w(table+offset,struct.pack("<Q",self.clip(clip)))
            self.w(table+offset+8,struct.pack("<Q",self.clip(clip+1)))
        for offset in (0x2f8,0x300,0x308,0x310,0x328,0x330):
            self.w(table+offset,struct.pack("<Q",self.clip(0xb)))
        self.w(self.p+0x304,struct.pack("<f",1.))
        self.calls.clear()
    def _extern(self,u,pc,size,data):
        if pc in (0x30d540,0x30d6e0,0x30da40,0x315e80,0x315d00,0x2b6db0,0x2b6400,0x2b86a0,
                  0x31dcb0,0x30d6c8,0x316060):
            self.extra_hits.append(pc)
        if pc==0x6542a0:
            v=struct.unpack("<f",struct.pack("<I",u.reg_read(reg.UC_ARM64_REG_S0)))[0]
            angle=math.acos(min(1.,max(-1.,v)))
            u.reg_write(reg.UC_ARM64_REG_S0,struct.unpack("<I",struct.pack("<f",angle))[0])
            u.reg_write(reg.UC_ARM64_REG_PC,u.reg_read(reg.UC_ARM64_REG_LR))
            return
        return super()._extern(u,pc,size,data)
    def motion(self,held,previous,body,dt=1.,amp=1.):
        self.key_held=bool(held&16)
        for off,value in ((0x124ec48,previous),(0x124ec50,held),(0x124ec58,held&~previous),(0x124ec60,previous&~held)):
            self.w(off,struct.pack("<Q",value))
        self.w(self.p+0xb4,struct.pack("<f",body))
        self.w(self.g+0xa4,struct.pack("<f",dt))
        self.w(0xb2cc38,struct.pack("<Q",self.p));self.w(0xb2cc30,struct.pack("<f",amp))
        state=self.val(self.p+0x114,"I")
        m=state>>8&255
        if m==6:self.call(0x31cc60,self.p)
        else:
            assert m<4,state
            routine=struct.unpack_from("<Q",flat,0xb067c0+8*m)[0]
            try:self.call(routine,self.p)
            except Exception as error:
                pc=self.u.reg_read(reg.UC_ARM64_REG_PC)
                lr=self.u.reg_read(reg.UC_ARM64_REG_LR)
                code=list(Cs(CS_ARCH_ARM64,CS_MODE_ARM).disasm(self.r(pc,4),pc)) if pc<len(flat) else []
                raise RuntimeError((hex(state),hex(pc),hex(lr),[(i.mnemonic,i.op_str) for i in code],
                                  [hex(self.u.reg_read(getattr(reg,f"UC_ARM64_REG_X{i}"))) for i in range(12)])) from error
        self.call(0x2b6db0,self.p)
        self.call(0x2b4d70,self.p)
        return self.val(self.p+0x114,"I"),struct.unpack("<3f",self.r(self.p+0xa4,12))


def test_actor():
    bundle=Path(r"D:\RE4\mods\crm-p3-r7")
    manifest=json.loads((bundle/"manifest.json").read_text())
    main=next(m for m in manifest["modules"] if m["name"]=="main")
    a=Actor((bundle/main["patch_file"]).read_bytes())
    a.w(a.p+0x114,struct.pack("<I",0x600))
    last=0
    for i in range(52):
        held=(16 if i<18 else 0 if i<31 else 1 if i<41 else 65)
        st,pos=a.motion(held,last,0.)
        print(i,hex(st),held,tuple(round(v,1)for v in pos),flush=True)
        last=held


def linked_class(t):
    base=cam["scene_type"](t)
    class Scene(base):
        def __init__(self,planes=(),base_addr=0x7100000000,rtld=0x7000000000):
            self.linked=False
            self.axes=(0,0)
            self.sprinting=False
            self.prior_raw=0
            self.next_mode=0
            self.manager=False
            self.samples=[]
            self.current_anchor=[0.,0.,0.]
            self.site_hits=[]
            self.request_reset=False
            self.panel=None
            self.clash=False
            self.clash_taken=False
            super().__init__(planes,base_addr,rtld)
            self.actor=Actor(t.PATCH["main"])
            for got in (0xb25e08,0xb25e30,0xb25d88,0xb25d78):
                rel=struct.unpack_from("<Q",flat,got)[0]
                self.put(self.b+got,"Q",self.b+rel)
            self.put(self.ctrl+0x48,"B",1)
            self.put(self.ctrl+0x7b8,"B",255)
        def update_manager(self):
            # Original full 10470 decision pass, with the player's real hip
            # height available to its mode A/B height check.
            for bone in range(5):
                obj=self.bones+bone*0x1f0
                self.u.mem_write(obj+0x80,self.actor.r(self.actor.bone(bone)+0x80,12))
            if self.request_reset:
                self.put(self.ctrl+0x4c,"I",self.get(self.ctrl+0x4c,"I")|16)
                self.request_reset=False
            self.seed_registers()
            self.u.reg_write(reg.UC_ARM64_REG_X0,self.ctrl)
            end=self.b+0x1c1fff0;self.u.reg_write(reg.UC_ARM64_REG_LR,end);self.stop_pc=end
            self.in_manager=True
            try:self.u.emu_start(self.b+0x10470,end,count=100000)
            except Exception as exc:
                raise RuntimeError(("Native camera manager",hex(self.u.reg_read(reg.UC_ARM64_REG_PC)-self.b),
                                    hex(self.u.reg_read(reg.UC_ARM64_REG_LR)-self.b))) from exc
            finally:self.in_manager=False
            assert self.u.reg_read(reg.UC_ARM64_REG_PC)==end
            assert self.get(self.ctrl+0x54,"B")==10,("native manager chose camera mode",self.get(self.ctrl+0x54,"B"))
        def input(self,axes=(0,0),held=0,**kwargs):
            if not self.linked:return super().input(axes=axes,held=held,**kwargs)
            axes=self.axes
            raw=0x8000 if self.sprinting else 0
            prev=self.raw_prev
            left=((1 if axes[1]>12 else 2 if axes[1]<-12 else 0)|
                  (4 if axes[0]>12 else 8 if axes[0]<-12 else 0))
            site=self.b+0x260a9c
            h=self.u.hook_add(UC_HOOK_CODE,lambda u,p,z,d:self.u.mem_write(self.mid+0x10,struct.pack("<II",self.prior_raw,raw)),
                              begin=site,end=site)
            try:
                body,mask=super().input(axes=axes,held=held|left,**kwargs)
            finally:self.u.hook_del(h)
            self.prior_raw=raw
            self.actor.w(self.actor.g+0x5090,struct.pack("<I",self.get(self.g+0x5090,"I")))
            amp=self.get(self.b+0xb2cc30,"f") if self.get(self.b+0xb2cc38,"Q")==self.p else 1.
            self.actor_state,pos=self.actor.motion(mask,prev,body,self.get(self.g+0xa4,"f"),amp)
            self.current_anchor[:]=pos
            self.put(self.p+0xb4,"f",self.actor.val(self.actor.p+0xb4,"f"))
            self.put(self.p+0x544,"I",self.actor.val(self.actor.p+0x544,"I"))
            self.put(self.g+0x5034,"B",self.actor.val(self.actor.g+0x5034,"B"))
            clip=self.actor.val(self.actor.p+0x310,"Q")
            if clip:
                mirrored=self.b+0x1b74000
                self.u.mem_write(mirrored,self.actor.r(clip,64))
                self.put(self.p+0x310,"Q",mirrored)
            else:self.put(self.p+0x310,"Q",0)
            self.u.mem_write(self.g+0x5090,self.actor.r(self.actor.g+0x5090,16))
            self.samples.append((mask,amp))
            return body,mask
        def import_call(self,u,pc,size,data):
            if getattr(self,"linked",False):
                off=pc-self.b
                if self.clash and not self.clash_taken and off==0x19ccc:
                    assert self.get(self.state,"I")==0
                    self.put(self.state,"I",1)
                    self.clash_taken=True
                elif self.clash and self.clash_taken and off==0x19cd0 and self.get(self.state,"I")==1:
                    self.put(self.state,"I",0)
                if off==0xc4a0 and self.panel is not None:
                    hitptr,normalptr,sptr,eptr=[u.reg_read(getattr(reg,f"UC_ARM64_REG_X{i}")) for i in range(4)]
                    start=struct.unpack("<3f",u.mem_read(sptr,12));end=struct.unpack("<3f",u.mem_read(eptr,12))
                    hits=[]
                    for normal,d in self.planes:
                        first=sum(x*y for x,y in zip(normal,start))-d;last=sum(x*y for x,y in zip(normal,end))-d
                        if first>=0 and last<0:
                            fraction=first/(first-last)
                            point=tuple(start[i]+fraction*(end[i]-start[i]) for i in range(3))
                            if self.panel[0]<=point[0]<=self.panel[1]:hits.append((fraction,point,normal))
                    hit=min(hits,key=lambda q:q[0]) if hits else None
                    if hit:
                        u.mem_write(hitptr,struct.pack("<3f",*hit[1]));u.mem_write(normalptr,struct.pack("<3f",*hit[2]))
                    self.lower.append({"hit":bool(hit),"start":start,"end":end,"t":hit[0]if hit else None})
                    self.api_return(integer=int(bool(hit)));return
                if (getattr(self,"controller",False) or getattr(self,"in_manager",False)) and off in (0x331a30,0x338a50):
                    return
                if off in (0x19a80,0x111d4,0x11320,0x11348,0x115f8,0x11d70,t.S["camera_r5_restore"],t.S["r6_vault_offsets"],
                           t.S["camera_r5_ease_cancel"]):self.site_hits.append(off)
            return super().import_call(u,pc,size,data)
        def step(self,aim=False,left=(0,0),run=False,right=(0,0),dt=1.):
            self.linked=True;self.axes=left;self.sprinting=run
            self.site_hits=[]
            state=self.actor.val(self.actor.p+0x114,"I")
            inp=0 if self.next_mode==1 else state
            self.next_mode=0
            return self.draw(state,held=16 if aim else 0,right=right,anchor=self.current_anchor,dt=dt,input_state=inp)
    # Preserve the existing tested native controller solver and FDF8 renderer.
    # The actor has really stepped by the time camera reads its final state/bones.
    source=textwrap.dedent(inspect.getsource(base.draw))
    source=source.replace('self.put(self.p+0x114,"I",state)\n','self.put(self.p+0x114,"I",self.actor_state if self.linked else state)\n')
    source=source.replace('self.u.mem_write(self.bones+4*0x1f0+0x18,struct.pack("<12f",*mat))',
                          'self.u.mem_write(self.bones+4*0x1f0+0x18,self.actor.r(self.actor.bone(4)+0x18,48) if self.linked else struct.pack("<12f",*mat))\n'
                          '    if self.linked and self.manager:self.update_manager()')
    scope={"math":math,"struct":struct,"orientation":cam["orientation"],"R":reg}
    exec(source,scope);Scene.draw=scope["draw"]
    return Scene


def series(t,onset=14,left=(63,0),run=False,dt=1.,planes=(),base_addr=0x7100000000,rtld=0x7000000000,manager=False,reset=False,panel=None,aim_frames=18,clash_at=None,look=(0,0),look_len=3):
    s=linked_class(t)(planes,base_addr,rtld)
    s.manager=manager
    s.panel=panel
    for i in range(16):
        stand=s.draw(0,right=(32 if 3<i<11 else 0,-16 if 5<i<13 else 0))
    s.actor.w(s.actor.p+0x114,struct.pack("<I",0x600));s.next_mode=1
    for i in range(aim_frames):aim=s.step(aim=True,dt=dt)
    rows=[];previous=aim
    for i in range(30):
        axes=left if onset<=i<onset+11 else (0,0)
        s.request_reset=reset and i==onset
        s.clash=i==clash_at
        previous_pos=list(s.current_anchor)
        hit_idx=len(s.lower)
        right=look if onset<=i<onset+look_len else (0,0)
        frame=s.step(left=axes,run=run and i==onset,right=right,dt=dt)
        pos=list(s.current_anchor)
        rel=[frame["point"][j]-previous["point"][j]-(pos[j]-previous_pos[j]) for j in range(3)]
        nextrow=dict(frame=i,axes=axes,state=hex(s.actor_state),body=math.degrees(frame["body"]),yaw=math.degrees(frame["y"]),
                     pitch=math.degrees(frame["p"]),eye=list(frame["point"][:3]),target=list(frame["point"][3:6]),
                     eye_step=math.dist(previous["point"][:3],frame["point"][:3]),
                     relative_eye_step=math.hypot(*rel),relative_eye_delta=rel,
                     radius=math.dist(pos,frame["point"][:3]),
                     right=right,
                     hits=sum(bool(q["hit"]) for q in s.lower[hit_idx:]),
                     hit_x=[round(q["start"][0]+q["t"]*(q["end"][0]-q["start"][0]),2) for q in s.lower[hit_idx:] if q["hit"]],
                     yaw_step=math.degrees(cam["wrap"](frame["y"]-previous["y"])),pos=pos,
                     flags=frame["flags"],left=s.samples[-1],kind=frame["kind"],remain=s.get(s.transition+0x14,"f"),
                     pin=math.degrees(s.get(s.state+0x10,"f")),native_reset="0x19a80" in map(hex,s.site_hits),
                     lock_clash=s.clash and s.clash_taken,
                     controller_hits=list(map(hex,s.site_hits)))
        rows.append(nextrow);previous=frame
    return rows


if __name__=="__main__":
    t=cam["load"](R7,Path(r"D:\RE4\mods\crm-p3-r7"))
    p=argparse.ArgumentParser();p.add_argument("--actor",action="store_true");p.add_argument("--onset",type=int,default=14)
    p.add_argument("--axes",type=int,nargs=2,default=(63,0));p.add_argument("--run",action="store_true");p.add_argument("--manager",action="store_true");a=p.parse_args()
    if a.actor:test_actor()
    else:
        rows=series(t,a.onset,tuple(a.axes),a.run,manager=a.manager)
        (HERE/"probe-rows.json").write_text(json.dumps(rows,indent=2)+"\n",encoding="utf-8")
        for r in rows:print(r["frame"],r["state"],r["flags"],r["kind"],round(r["eye_step"],1),round(r["yaw_step"],1),[round(v,1) for v in r["pos"]],r["native_reset"],flush=True)
