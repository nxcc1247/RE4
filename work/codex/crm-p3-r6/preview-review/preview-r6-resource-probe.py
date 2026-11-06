"""Read-only game-function probe for standard-handgun onset and neutral aim pose.

The attachment is a stated fixture input. This file does not install any target
code or claim it is a released predictor.
"""
from pathlib import Path
import importlib.util
import math
import struct
import sys

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
R3=HERE.parents[1]/'crm-p3-r3'


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ground=load('native_fcvs',R3/'ground-r3-native-test.py')
R=ground.mod
pack=R.pack


class Ready(ground.GroundFixture):
    def __init__(self,start_arc=0xb,start_frame=0,attachment=((0,0,0),(0,0,0))):
        super().__init__()
        self.weapon=0x2060000;self.wbone=0x2064000
        self.control=0x2070000;self.save=0x2090000
        self.wall_z=5000.;self.rays=[];self.boundaries=[];self.last_laser=None;self.visible=False
        self.w(self.p+0x304,pack('f',1))
        self.w(self.p+0x938,pack('3Q',self.control,0x2080000,0x2080800))
        self.w(self.p+0x950,pack('Q',0x2081000))
        self.w(0x2081070,pack('Q',self.p))
        self.w(self.control+0x38,pack('Q',self.weapon))
        self.w(0xb1ae10,pack('Q',self.save))
        self.w(0x113b398,pack('Q',self.p))
        self.w(self.g+0x58,pack('Q',self.arc))
        self.w(self.g+0x5034,bytes([4]))
        self.w(self.weapon+9,bytes([0x20]))
        self.w(self.weapon+0x108,pack('Q',self.wbone))
        self.w(self.weapon+0x11a,bytes([1]))
        self.mat(self.weapon+0x18);self.mat(self.weapon+0x48)
        self.w(self.weapon+0xbc,pack('3f',1,1,1));self.w(self.weapon+0xc8,pack('3f',1,1,1))
        self.w(self.wbone+0xbc,pack('3f',1,1,1));self.w(self.wbone+0xc8,pack('3f',1,1,1))
        self.prepare(start_arc,start_frame)
        self.w(0x2098000,pack('3f',*attachment[0]))
        self.w(0x2098020,pack('3f',*attachment[1]))
        self.call(0x2e8cb0,self.weapon,self.p,10,0x2098000,0x2098020)
        assert self.val(self.wbone+0x78,'Q')==self.bone(10)
        self.call(0x2b4d10,self.weapon)
        self.w(self.p+0x114,pack('I',0x600))
        self.w(0x124ec50,pack('Q',16)); self.w(0x1265a28,pack('Q',0x31cc60)); self.w(self.g+0x28,bytes([3]))

    def _extern(self,u,pc,size,data):
        if pc==0x2e89f0:
            self.visible=True
        if pc in (0x338230,0x338110,0x316b00):
            # Inputs for this experiment: hold aim, no fire or reload actions.
            u.reg_write(R.UC_ARM64_REG_X0,int(pc==0x338230))
            u.reg_write(R.UC_ARM64_REG_PC,u.reg_read(R.UC_ARM64_REG_LR))
            return
        if pc in (0x261c20,0x90c0,0x1f1830,0x1f1900):
            u.reg_write(R.UC_ARM64_REG_X0,0)
            u.reg_write(R.UC_ARM64_REG_PC,u.reg_read(R.UC_ARM64_REG_LR))
            return
        if pc==0x8330:
            ptr=[u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in (1,2,3)]
            p0=struct.unpack('<3f',self.r(ptr[0],12));p1=struct.unpack('<3f',self.r(ptr[1],12))
            d=p1[2]-p0[2]
            t=(self.wall_z-p0[2])/d if d else math.inf
            if 0<=t<=1:
                self.w(ptr[2],pack('3f',*(a+t*(b-a) for a,b in zip(p0,p1))))
            self.rays.append({'start':p0,'end':p1,'hit':0<=t<=1})
            if u.reg_read(R.UC_ARM64_REG_LR)==0x1d19ec:
                self.last_laser={'start':p0,'end':p1,'hit':0<=t<=1}
            u.reg_write(R.UC_ARM64_REG_X0,int(0<=t<=1))
            u.reg_write(R.UC_ARM64_REG_PC,u.reg_read(R.UC_ARM64_REG_LR))
            return
        if pc in (0x33f130,0x14380,0x318f50,0x319020,0x2e8ef0,0x1d1980):
            self.boundaries.append(hex(pc))
        return super()._extern(u,pc,size,data)

    def ray(self):
        self.call(0x2b4d70,self.p)
        self.call(0x2b4d70,self.weapon)
        self.call(0x2e8ef0,self.weapon,0x2098100,0x2098120)
        return (struct.unpack('<3f',self.r(0x2098100,12)),struct.unpack('<3f',self.r(0x2098120,12)))

    def step(self):
        state=struct.unpack('<4B',self.r(self.p+0x114,4))
        if state[2]==0:
            addr={0:0x31d440,1:0x31d7c0,2:0x31d980,3:0x31da10}[state[3]]
        elif state[2]==1:
            addr={0:0x31dbb0,1:0x31dc50,4:0x31dc60}[state[3]]
        else:
            raise AssertionError(state)
        self.call(addr,self.p)
        return list(struct.unpack('<4B',self.r(self.p+0x114,4)))

    def native_hold(self):
        self.last_laser=None;self.visible=False
        self.call(0x31cc60,self.p)
        state=list(self.r(self.p+0x114,4))
        hand=struct.unpack('<12f',self.r(self.bone(10)+0x18,48))
        hit=struct.unpack('<3f',self.r(self.weapon+0x40c,12)) if self.last_laser is not None and self.visible else None
        return dict(state=state,frame=self.val(self.p+0x2fc,'f'),hand=hand,shot=hit,ray=self.last_laser)


if __name__=='__main__':
    runner=Ready()
    for k in range(20):
        state=runner.step()
        origin,end=runner.ray()
        print(k,state,[round(v,2)for v in origin],runner.val(runner.p+0x2fc,'f'))
