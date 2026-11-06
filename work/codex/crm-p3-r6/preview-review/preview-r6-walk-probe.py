"""Compare stationary and held-left first beams with the real R6 move hook.

Input and analytic-floor/renderer boundaries are explicit. The player handler,
weapon update, input snapshot gate and native ApplyMotMove/DAT laser math run.
"""
from pathlib import Path
import hashlib
import importlib.util
import json
import math
import struct
import sys

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
def module(name,path):
    sp=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m);return m
eq=module('r6_equipped_walking',HERE/'preview-r6-equipped-test.py')
rel=module('r6_walking_ips',HERE.parent/'release-loader.py')
R=eq.R
pack=eq.pack

class Walking(eq.Equipped):
    def __init__(self,dt,wall,yaw=0.,allowed=1.):
        super().__init__(0,0x15,5)
        self.wall_z=wall
        self.allowed=allowed
        self.sb=0x4000000;self.ub=0x6000000;self.rb=0x8000000
        for name,addr in [('main',0),('sdk',self.sb),('subsdk0',self.ub),('rtld',self.rb)]:
            if addr:self.u.mem_map(addr,(len(rel.patched[name])+0xfff)&-0x1000)
            if name=='main':
                for start,blob in rel.patches[name]:self.w(start,blob)
            else:self.w(addr,rel.patched[name])
        self.u.ctl_flush_tb()
        self.cpu_dispatch=self.ub+rel.symbols['subsdk0']['aim_dispatch']
        self.w(0xb2c7a0,pack('Q',self.sb+rel.origins['sdk']))
        self.w(0xb2c7a8,pack('Q',self.cpu_dispatch))
        self.w(0xb2c7e8,pack('Q',self.rb+rel.origins['rtld']+4))
        self.w(self.p+0x348,pack('f',320));self.w(self.p+0x352,pack('H',0x300))
        si,co=math.sin(yaw),math.cos(yaw)
        self.w(self.g+0xa4,pack('f',dt));self.w(self.g+0x14c,pack('3f',-si*2400,1750,-co*2400))
        self.w(self.g+0x158,pack('3f',si*2500,1750,co*2500))
        self.w(0x113176c,b'\x0a');self.w(0x124ec48,pack('Q',0));self.w(0x124ec50,pack('Q',16))
        self.positions=[]
    def first(self,axes):
        self.w(self.p+0x114,pack('I',0x100))
        self.w(0xb2c7b0,pack('4i',*axes,0,0))
        assert self.call(self.cpu_dispatch,0,0,0)==1
        self.w(self.p+0x114,pack('I',0x600))
        for tick in range(32):
            self.w(0x124ec48,pack('Q',16))
            assert self.call(self.cpu_dispatch,0,0,0)==1
            row=self.native_hold()
            pos=self.r(self.p+0xa4,12)
            # This is the actual call installed at 311778 in PlMove before
            # the original world collision stage. Player handler/laser result
            # is already observed for this frame.
            self.u.reg_write(R.UC_ARM64_REG_X19,self.p)
            self.u.reg_write(R.UC_ARM64_REG_SP,self.top)
            self.u.emu_start(0x311778,0x31177c,count=10000)
            assert self.u.reg_read(R.UC_ARM64_REG_PC)==0x31177c
            if self.allowed!=1.:
                # Explicit blocking/slide boundary, after the real motion
                # update. Normal open-plane samples leave this path untouched.
                old=struct.unpack('<3f',pos);current=struct.unpack('<3f',self.r(self.p+0xa4,12))
                if self.allowed=='diagonal_plane':
                    delta=[b-a for a,b in zip(old,current)]
                    normal_component=max(0.,(delta[0]+delta[2])*.5)
                    current=(current[0]-normal_component,current[1],current[2]-normal_component)
                else: current=tuple(a+(b-a)*self.allowed for a,b in zip(old,current))
                self.w(self.p+0xa4,pack('3f',*current))
            self.call(0x2b4d10,self.p);self.call(0x2b4d70,self.p)
            self.positions.append((tick,row['state'],struct.unpack('<3f',pos),
                                   struct.unpack('<3f',self.r(self.p+0xa4,12))))
            if row['shot']:return row
        raise AssertionError(self.positions)

def run():
    rows=[]
    h=eq.compare.hud.Fixture()
    for dt,wall,axes,yaw,allowed in (
        (1.,900,(4096,0),0.,1.),(1.,5000,(4096,0),0.,1.),(.5,900,(0,4096),0.,1.),(1.,5000,(0,0),0.,1.),
        (1.,5000,(1000,700),.25,1.),(.5,1000,(-600,-900),-.2,1.),(1.,12000,(-4096,800),.4,1.),
        (.5,4200,(2000,-1300),-.22,1.),(1.,5000,(1000,700),.25,0.),(1.,5000,(1000,700),.25,.4),
        (1.,900,(-4096,0),.1,0.),(.5,5000,(0,-4096),.1,.5),
        (1.,900,(0,4096),0.,'diagonal_plane'),(1.,12000,(0,4096),0.,'diagonal_plane'),
        (1.,16000,(3500,0),0.,1.),(1.,9000,(0,4096),-.3,1.)):
        si,co=math.sin(yaw),math.cos(yaw)
        h.camera(eye=(-si*2400,1750,-co*2400),yaw=math.pi-yaw,pitch=-.08)
        f=Walking(dt,wall,yaw,allowed)
        _,pred=eq.compare.raycast(f,eq.first_ray(f,yaw,(0.,0.,0.)))
        scale=30*dt/max(4096,math.hypot(*axes))
        dx=(si*axes[1]-co*axes[0])*scale;dz=(co*axes[1]+si*axes[0])*scale
        _,full=eq.compare.raycast(f,eq.first_ray(f,yaw,(dx,0.,dz)))
        live=f.first(axes)
        error=math.dist(h.project(pred)[1][:2],h.project(live['shot'])[1][:2])
        full_error=math.dist(h.project(full)[1][:2],h.project(live['shot'])[1][:2])
        if allowed==1: assert full_error<.12,(axes,full_error,f.positions)
        rows.append(dict(dt=dt,wall=wall,axes=axes,yaw=yaw,allowed=allowed,pred_if_still=pred,pred_full=full,
                         full_delta=[dx,dz],actual_first=live['shot'],first_beam_error_pixels_if_still=error,
                         first_beam_error_pixels_full_delta=full_error,per_frame=f.positions))
        print(dt,wall,axes,yaw,allowed,round(error,4),round(full_error,4),flush=True)
    rel.assert_unchanged()
    (HERE/'preview-r6-walk-results.json').write_text(json.dumps(dict(passed=True,actual_package=rel.meta,
         sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),rows=rows,
         limits=['Analytic open-floor calculation; navigation geometry and future changes of user input are outside this test.']),
         indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':run()
