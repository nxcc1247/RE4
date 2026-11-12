"""Equip genuine Punisher/pl00 resources and enter Leon's native knife move."""
from pathlib import Path
import argparse
import json
import math
import runpy
import struct
import sys
HERE=Path(__file__).resolve().parent
R9=HERE.parents[1]/'crm-p3-r9'
saved=sys.argv[:]
try:pose=runpy.run_path(str(R9/'aim-review/pose9.py'))
finally:sys.argv[:]=saved
saved=sys.argv[:]
try:hand=runpy.run_path(str(HERE.parent/'aim-review/hand10.py'))
finally:sys.argv[:]=saved
R=pose['reg'];pack=pose['pack']
class Knife(hand['Trace']):
    def __init__(self,yaw,pitch,variant='r9'):
        eye=(150.,1750.,-2300.);ray=(math.sin(yaw)*math.cos(pitch),math.sin(pitch),math.cos(yaw)*math.cos(pitch))
        self.kframe=-1;self.contacts=[];self.stages=[];self.hold_mask=0;self.trace_knife=False
        super().__init__('wep01',1.,eye,ray,3500.,variant)
        self.trace_knife=True;self.live_input=False;self.seed_override=None
        self.w(self.p+0x114,bytes(4));self.w(0x124ec48,bytes(32))
        self.w(self.p+0xb4,pack('f',-.55))
        self.w(self.p+0x18,pack('12f',*pose['a'].beam.compare.body_matrix(-.55,(0,0,0))))
        self.call(0x2b4d70,self.p)
    def _extern(self,u,pc,size,data):
        if getattr(self,'trace_knife',False):
            if pc in (0x30d540,0x30e2c0,0x31fa30,0x31fac0,0x31fcd0,0x31fe40,0x31fea0,
                      0x31ff30,0x320150,0x320310,0x320450,0x3205e0,0x320770,0x3207e0,0x320900,0x320e10,0x321030):
                self.stages.append(hex(pc))
            if pc==0x13b90 and self.seed_override is not None:
                u.reg_write(R.UC_ARM64_REG_S0,struct.unpack('<I',pack('f',self.seed_override))[0])
                u.reg_write(R.UC_ARM64_REG_PC,u.reg_read(R.UC_ARM64_REG_LR));return
            if pc==0x33b770:
                vec=[struct.unpack('<3f',self.r(u.reg_read(R.UC_ARM64_REG_X0+i),12)) for i in (1,2)]
                self.contacts.append(dict(n=self.kframe,segments=vec,lr=hex(u.reg_read(R.UC_ARM64_REG_LR)),
                         mode=u.reg_read(R.UC_ARM64_REG_W3),flags=u.reg_read(R.UC_ARM64_REG_W4)))
            if pc in (0x338110,0x3381f0,0x338210,0x338230,0x338330) and self.live_input:
                # Both the gun and the knife predicates run against the same
                # PAD: a gun-only Ready fixture otherwise overrides 338230.
                return
            if pc==0x8d470 and u.reg_read(R.UC_ARM64_REG_LR) in (0x1f7e14,0x1f6e74):
                u.reg_write(R.UC_ARM64_REG_X0,0);u.reg_write(R.UC_ARM64_REG_PC,u.reg_read(R.UC_ARM64_REG_LR));return
        return super()._extern(u,pc,size,data)
    def pad(self,mask):
        for addr,raw in ((0x124ec48,self.hold_mask),(0x124ec50,mask),(0x124ec58,mask&~self.hold_mask),(0x124ec60,self.hold_mask&~mask)):
            self.w(addr,pack('Q',raw))
        self.hold_mask=mask
        self.call(self.dispatch,0,0,0)
    def tick_knife(self,mask):
        self.kframe+=1;self.stages=[];self.pad(mask)
        state=self.val(self.p+0x114,'I')
        mode=(state>>8)&255
        if mode==0:self.call(0x30d540,self.p)
        elif mode==11:self.call(0x31fa30,self.p)
        else:raise AssertionError(('unknown state',hex(state)))
        self.native_final()
        return dict(frame=self.kframe,state=hex(self.val(self.p+0x114,'I')),axis=self.val(self.control+0x28,'f'),
                    body=self.val(self.p+0xb4,'f'),stages=self.stages[:],hits=[v for v in self.contacts if v['n']==self.kframe])
def action(seed=None,yaw=.65,pitch=.22,n=76,force=True,install=None,eye=None,ray=None,fire=14,release=38):
    f=Knife(yaw,pitch);f.live_input=True;f.seed_override=seed
    if eye is not None:
        f.w(f.g+0x14c,pack('3f',*eye));f.w(f.g+0x158,pack('3f',*(a+5000*b for a,b in zip(eye,ray))))
    if install:install(f)
    if force:
        f.pad(0x800);f.w(f.p+0x114,pack('I',0xb00))
    rows=[]
    for i in range(n):
        mask=(0x800 if i<release else 0)|(128 if i==fire else 0)
        row=f.tick_knife(mask);row['held']=mask
        row['root']=struct.unpack('<3f',f.r(f.p+0xa4,12))
        row['head_matrix']=struct.unpack('<12f',f.r(f.bone(4)+0x18,48))
        row['control']=f.r(f.control+0x28,4).hex()
        row['globals']=f.r(f.val(0xb27d00,'Q'),12).hex()
        row['swing']=f.r(f.p+0x520,12).hex()
        rows.append(row)
        if i>release and (f.val(f.p+0x114,'I')&0xffff)==0:break
    return rows
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--seed',type=float);ap.add_argument('--yaw',type=float,default=.65)
    ap.add_argument('--pitch',type=float,default=.22);o=ap.parse_args()
    f=Knife(o.yaw,o.pitch);f.seed_override=o.seed;f.live_input=True
    f.pad(0x800);print('published-before knife',f.val(f.p+0xb4,'f'),flush=True)
    f.w(f.p+0x114,pack('I',0xb00))
    for i in range(54):
        try:
            r=f.tick_knife(0x800|(128 if i in (14,15) else 0) if i<38 else 0)
        except Exception as e:
            print('FAIL',i,hex(f.u.reg_read(R.UC_ARM64_REG_PC)),hex(f.u.reg_read(R.UC_ARM64_REG_LR)),f.stages,
                  [hex(f.u.reg_read(R.UC_ARM64_REG_X0+j)) for j in range(12)],flush=True)
            raise
        print(r['frame'],r['state'],round(r['body'],3),round(r['axis'],3),r['stages'],len(r['hits']),flush=True)
if __name__=='__main__':main()
