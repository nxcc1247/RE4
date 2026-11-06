"""Run each gun's own Switch model, FCV and first visible native laser.

The original per-weapon attachment, animation, laser, marker and collision
dispatch run. Only the explicit graphics, sound, input and plane of the
reused Ready experiment are fixture boundaries. No device I/O.
"""
from pathlib import Path
import hashlib
import importlib.util
import json
import math
import struct
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
PREVIEW = HERE.parents[1] / 'preview-review'
mod = importlib.util.spec_from_file_location('beam_cmp', PREVIEW / 'preview-r6-resource-compare.py')
compare = importlib.util.module_from_spec(mod)
mod.loader.exec_module(compare)
Ready = compare.probe.Ready
reg = compare.probe.R
pack = reg.pack

GUNS = {
    'wep01': dict(number=1,handler=0x31cc60,slot=0xb27b98,setup=0x33faf0,objtype=0x32,
                  mdl=lambda m:0x18+4*m,tpl=0x14,models=(0,1),idle=0xb,walk=0x15),
    'wep02': dict(number=2,handler=0x31cc60,slot=0xb27be0,setup=0x33fcc0,objtype=0x21,
                  mdl=lambda m:0x18+4*m,tpl=0x14,models=(0,1),idle=0xb,walk=0x15),
    'wep05': dict(number=5,handler=0x31cc60,slot=0xb27b90,setup=0x3408a0,objtype=0x2e,
                  mdl=lambda m:0x18,tpl=0x14,models=(0,),idle=0xb,walk=0x15),
    'wep06': dict(number=6,handler=0x31cc60,slot=0xb28018,setup=0x341210,objtype=0x31,
                  mdl=lambda m:0x18+4*m,tpl=0x14,models=(0,1),idle=0xb,walk=0x15),
    'wep07': dict(number=7, handler=0x3351a0, slot=0xb28030, item=0x2c,
                  setup=0x341c30,objtype=0x2b,mdl=lambda m:0x14, tpl=0x18, models=(0,), idle=0xa, walk=0x14),
    'wep11': dict(number=11, handler=0x3270f0, slot=0xb27bb0, item=0x30,
                  setup=0x342ab0,objtype=0x2d,mdl=lambda m:0x18+4*m, tpl=0x14, models=tuple(range(4)), idle=0xd, walk=0x16),
}


class Equipped(Ready):
    def __init__(self, key, model=0, start=None, frame=0):
        self.key = key
        self.info = GUNS[key]
        self.model = model
        self.input_resource = (PREVIEW if key in ('wep07','wep11') else HERE) / ('private-'+key+'.udas')
        self.filebytes = self.input_resource.read_bytes()
        self.arc_off = struct.unpack_from('<I', self.filebytes, 0x2c)[0]
        self.arcdata = self.filebytes[self.arc_off:]
        super().__init__(self.info['idle'] if start is None else start, frame)
        self.w(self.g+0x5034, bytes([self.info['number'],model]))
        self.call(self.info['setup'])
        assert self.val(0x1265a28,'Q')==self.info['handler']
        self.ctor=self.val(0x1264018+self.info['objtype']*8,'Q')
        assert 0x2d0000 <= self.ctor < 0x360000
        self.vt = self.val(self.info['slot'], 'Q')+16
        self.w(self.weapon, pack('Q', self.vt))
        self.mdl = self.arc+self.val(self.arc+self.info['mdl'](model))
        self.tpl = self.arc+self.val(self.arc+self.info['tpl'])
        self.part_count = self.val(self.mdl+0x29,'B')
        assert 1 <= self.part_count <= 32
        part_table = self.mdl+self.val(self.mdl,'Q')
        self.w(self.weapon+0x11a, bytes([self.part_count]))
        for i in range(self.part_count):
            bone = self.wbone+i*0x1f0
            self.w(bone,bytes(0x1f0))
            parent = self.val(part_table+i*16+1,'B')
            assert parent == 255 or parent < i
            self.w(bone+0x78,pack('Q',self.weapon if parent==255 else self.wbone+parent*0x1f0))
            self.w(bone+0x108,pack('Q',bone+0x1f0 if i+1<self.part_count else 0))
            self.w(bone+0xbc,pack('3f',1,1,1))
            self.w(bone+0xc8,pack('3f',1,1,1))
        self.w(self.weapon+0x3f8,bytes(8))
        self.call(0x2b4b40,self.weapon,self.mdl)
        self.call(self.val(self.vt+0x78,'Q'),self.weapon,self.p)
        pl = (HERE.parents[2]/'crm-p3-r3/animation-assets/anim-r3-pl00.udas').read_bytes()
        pl_offset = struct.unpack_from('<I',pl,0x2c)[0]
        self.u.mem_map(0x2300000,0x200000)
        self.w(0x2300000,pl[pl_offset:]);self.w(self.g+0x70,pack('Q',0x2300000))
        # Native character constructor 311970 stores GOT B27DC8 + 16 as the
        # actor vtable before normal weapon initialization and selection.
        self.w(self.p,pack('Q',self.val(0xb27dc8,'Q')+16))
        self.w(self.p+0x548,pack('Q',0x2099000))
        self.call(self.val(self.vt+0x80,'Q'),self.weapon,self.p)
        assert self.val(0x2099000,'Q')==self.clip(self.info['idle'])
        assert self.val(self.weapon+0x3f8,'Q') == self.p
        assert self.val(self.wbone+0x78,'Q') == self.bone(10)
        self.real_item = self.val(self.weapon+0x400,'H')
        self.call(0x2e8590,self.weapon)
        self.call(0x2b4d70,self.weapon)

    def prepare(self, arc=0xb,frame=0,pos=(0,0,0)):
        # Discard the common fixture's initial WEP04 archive before any clip
        # or model code executes. Entries are parsed from this gun's archive.
        self.w(self.arc,bytes(0x70000))
        self.w(self.arc,self.arcdata)
        count = self.val(self.arc)
        self.entries = [dict(offset=self.val(self.arc+16+i*4)) for i in range(count)]
        return super().prepare(arc,frame,pos)

    def _extern(self,u,pc,size,data):
        if pc == 0x2b4260:
            assert (u.reg_read(reg.UC_ARM64_REG_X0),u.reg_read(reg.UC_ARM64_REG_X1),u.reg_read(reg.UC_ARM64_REG_X2))==(self.weapon,self.mdl,self.tpl)
            u.reg_write(reg.UC_ARM64_REG_X0,self.weapon)
            u.reg_write(reg.UC_ARM64_REG_PC,u.reg_read(reg.UC_ARM64_REG_LR))
            return
        if pc in (0x2e8750,0x2e8ef0,0x2e89f0,0x1d1980,0x3183f0):
            self.boundaries.append(hex(pc))
        if pc==0x2e8f80:
            self.marker_bone = u.reg_read(reg.UC_ARM64_REG_W1)
        return super()._extern(u,pc,size,data)

    def hold(self):
        self.last_laser = None
        self.visible = False
        self.call(self.info['handler'],self.p)
        self.call(0x2e8590,self.weapon)
        self.call(0x2b4d70,self.weapon)
        state = list(self.r(self.p+0x114,4))
        state_frame = self.val(self.p+0x2fc,'f')
        if not self.visible or self.last_laser is None or not self.last_laser['hit']:
            return state,state_frame,None
        point = struct.unpack('<3f',self.r(self.weapon+0x40c,12))
        return state,state_frame,dict(point=point, ray=self.last_laser,
            hand=struct.unpack('<12f',self.r(self.bone(10)+0x18,48)),
            mount=struct.unpack('<12f',self.r(self.wbone+0x48,48)),
            marker_bone=self.marker_bone,marker=struct.unpack('<3f',self.r(0xa09b00+self.info['number']*12,12)))


def run(key,model,dt,start,frame,wall=5000,yaw=0.,pos=(0.,0.,0.)):
    f = Equipped(key,model,start,frame)
    f.wall_z=wall
    f.w(f.g+0xa4,pack('f',dt))
    f.w(f.p+0xa4,pack('3f',*pos))
    f.w(f.p+0xb4,pack('f',yaw))
    f.w(f.p+0x18,pack('12f',*compare.body_matrix(yaw,pos)))
    f.call(0x2b4d10,f.p)
    f.call(0x2b4d70,f.p)
    visible=[]
    for tick in range(1,121):
        state,frame,row=f.hold()
        if row is not None:
            if math.dist(row['point'],row['ray']['start'])<500: continue
            visible.append(dict(tick=tick,state=state,frame=frame,**row))
            if state[:3]==[0,6,1] and frame>=3 and tick>=visible[0]['tick']+5:
                break
        if not visible and state==[0,6,1,1] and frame>=6:
            break
    return dict(weapon=key,model=model,item=f.real_item,dt=dt,start=hex(start),floor_wall=wall,parts=f.part_count,yaw=yaw,pos=pos,
        resource_sha256=hashlib.sha256(f.filebytes).hexdigest(),archive_offset=hex(f.arc_off),
        vtable=hex(f.vt),registered_constructor=hex(f.ctor),native_boundaries=sorted(set(f.boundaries)),first=visible[0] if visible else None,later=visible[-1] if visible else None,
        resource_arc_header=[hex(x) for x in struct.unpack_from('<5I',f.arcdata,16)])


if __name__=='__main__':
    if len(sys.argv)>1:
        key = sys.argv[1]
        print(json.dumps(run(key,int(sys.argv[2]),float(sys.argv[3]),GUNS[key]['idle'],0),indent=2))
