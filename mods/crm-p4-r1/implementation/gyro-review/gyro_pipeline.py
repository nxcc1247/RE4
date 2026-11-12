"""Couple controlled six-axis input to actual installed gun/animation instructions."""
from functools import lru_cache
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import math
import runpy
import struct
import sys

sys.dont_write_bytecode=True
from producer import R,SixAxis,pack

HERE=Path(__file__).resolve().parent;WORK=HERE.parent;R9=WORK.parent/'crm-p3-r9'
SHA9='81b70fe8ef4d3aa8378e2053b07a1e6beba321eabc9ac690b0fed940ad68319b'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
pose=runpy.run_path(str(R9/'aim-review/pose9.py'));base=pose['a'];OLD=pose['actual_r9']()
assert OLD.meta['manifest_sha256']==SHA9
@lru_cache(maxsize=3)
def release(work):
    if work==R9:return OLD
    s=importlib.util.spec_from_file_location('gyro_production',work/'release-loader.py');mod=importlib.util.module_from_spec(s);s.loader.exec_module(mod);return mod
def vec(data):return struct.unpack('<3f',data)
def orientation(eye,at):
    dx,dy,dz=[v-u for u,v in zip(eye,at)];return math.atan2(dx,dz),math.atan2(dy,math.hypot(dx,dz))

class Body(pose['Frame']):
    def __init__(self,key,dt,eye,look,wall,work):
        self.device=None;self.observing=False;self.native_visits=[];self.site_samples={};self.native_entry=[];self.observations=[];self.work=work
        super().__init__(key,dt,eye,look,wall,'r9')
        self.release=release(work)
        if work!=R9:
            raw=OLD.paths['main'].read_bytes()
            for off,blob in OLD.patches['main']:self.w(off,raw[off:off+len(blob)])
            for off,blob in self.release.patches['main']:self.w(off,blob)
            for mod,addr in (('sdk',base.SDKBASE),('rtld',base.RTBASE),('subsdk0',base.SUBBASE)):self.w(addr,self.release.patched[mod])
            self.cs=json.loads((work/'r4-islands.json').read_bytes())['symbols'];self.dispatch=base.SUBBASE+self.release.symbols['subsdk0']['aim_dispatch'];self.u.ctl_flush_tb()
        for name,start in [('main',0),('sdk',base.SDKBASE),('subsdk0',base.SUBBASE),('rtld',base.RTBASE)]:
            for offset,data in self.release.patches[name]:assert self.r(start+offset,len(data))==data,(name,hex(offset))
        self.device=SixAxis(self.u,0,base.SDKBASE,base.SUBBASE,base.RTBASE,self.g,self.top)
        self.w(0x124ec50,pack('Q',0));self.w(0x124ec48,pack('Q',0));self.observing=True
    def _extern(self,u,pc,n,data):
        if self.device is not None and self.device.boundary(u,pc):return
        if self.observing and pc==0x33df80:
            self.native_entry.append(dict(lr=hex(u.reg_read(R.UC_ARM64_REG_LR)),action=list(self.r(self.p+0x114,4)),tf=self.val(self.p+0x2fc,'f'),normalized=struct.unpack('<2f',self.r(self.val(0xb27d00,'Q'),8))))
        if self.observing and pc in (0x33e304,0x33e308,0x33e3c0,0x33e3c4,0x33e3d8,0x33e888,0x33e918,0x2e87e0,0x2e89f0):
            self.native_visits.append(hex(pc))
            if pc in (0x33e304,0x33e308,0x33e3c0,0x33e3c4):
                i=3 if pc in (0x33e304,0x33e308) else 1
                self.site_samples[pc]=struct.unpack('<f',pack('I',u.reg_read(R.UC_ARM64_REG_S0+i)))[0]
        return super()._extern(u,pc,n,data)
    def movement(self):
        return dict(body_yaw=self.val(self.p+0xb4,'f'),body_pitch=self.val(self.p+0x520,'f'),left_right=self.val(self.p+0x524,'f'),
                    ctrl_pitch=self.val(self.control+0x28,'f'),yaw_pitch=struct.unpack('<2f',self.r(0xb2c780,8)),camera=orientation(vec(self.r(self.g+0x14c,12)),vec(self.r(self.g+0x158,12))),
                    private_phase=self.val(0xb2cd38),private_manual=self.val(0xb2cd6c),state=list(self.r(self.p+0x114,4)))
    def one_tick(self,oldheld=16,repeat=False):
        self.native_visits=[];self.site_samples={};self.native_entry=[];self.w(0x124ec48,pack('Q',oldheld));self.w(0x124ec50,pack('Q',16))
        if oldheld:self.call(self.dispatch,0,0,0)
        else:self.selected=self.entry()
        if repeat:self.call(self.dispatch,0,0,0)
        self.elapsed+=1;before=self.movement();self.hold();after=self.movement();f=self.frames[-1]
        native=[self.site_samples.get(o) for o in (0x33e304,0x33e308,0x33e3c0,0x33e3c4)]
        native_delta=None if None in native else [native[3]-native[2],native[1]-native[0]]
        if native_delta is not None:
            assert all(abs(raw-delivered)<5e-7 for raw,delivered in zip(after['yaw_pitch'],native_delta)),(self.elapsed,after['yaw_pitch'],native_delta)
        row=dict(tick=self.elapsed,before=before,after=after,native=self.native_visits.copy(),point=f['contact'],cast=f['fired_ray'],rendered=f['final']['ray'],
                 native_delta=native_delta,common_entry=self.native_entry.copy(),hand=f['final']['hand_pos'],state=f['state'],motion=f['tf'])
        self.observations.append(row);return row

EYE=(220.,1700.,-2400.);LOOK=(0.,math.sin(.10),math.cos(.10))
def actor(work,key='wep01',wall=5000.,dt=1.):return Body(key,dt,EYE,LOOK,wall,work)

def install_gun_probe(f):
    h=runpy.run_path(str(WORK/'aim-review/hand10.py'))
    ref=R9/'r4-islands.json';symbols=json.loads(ref.read_bytes())['symbols'];here=h['ORIGIN']
    blob,syms=base.asm.assemble([(WORK/'aim-review/aim-r8-main.S').read_text(encoding='utf-8')],here,dict(right_camera_vector=symbols['right_camera_vector']))
    f.u.mem_map(here,0x12000);f.w(here,blob)
    for pc,name,link,orig in h['HOOKS']:f.w(pc,pose['branch'](pc,syms[name],link))
    for name in ('r8_aim_capture','r8_aim_tick'):f.w(symbols[name],pose['branch'](symbols[name],syms[name]))
    f.u.ctl_flush_tb()
