"""Aim-entry native easing remains bit-identical; no mode11 camera rewrite."""
from pathlib import Path
import importlib.util,json,struct,hashlib,math
O=Path(__file__).parent
sp=importlib.util.spec_from_file_location('nativecandidate',O/'camera-r5-transition-native-test.py');n=importlib.util.module_from_spec(sp);sp.loader.exec_module(n)
R=n.R
def finalframe(s,newpoint):
 s.u.mem_write(s.ctrl+0x58,struct.pack('<8f',*newpoint));s.seed_registers();s.u.reg_write(R.UC_ARM64_REG_X19,s.ctrl)
 s.stop_pc=s.b+0x1207C;s.u.emu_start(s.b+0x12000,s.stop_pc,count=100000)
 assert s.u.reg_read(R.UC_ARM64_REG_SP)==s.stack
 return bytes(s.u.mem_read(s.ctrl+0x12C,32))
def run():
 rows=[]
 for base,rtld in ((0x7100000000,0x7000000000),(0x100000000,0x180000000)):
  for mode in (0xA,0x11):
   for dt in (1.,.5):
    a=n.Full('r4',base=base,rtld_base=rtld);b=n.Full('r5',base=base,rtld_base=rtld)
    before=n.t.point(.7,.1);desired=n.t.point(-.8,.2,eye=(250,1750,-800))
    for s in (a,b):
     for k in range(3):s.frame()
     s.put(s.p+0x114,'I',0x10600);s.put(s.pad+0x18,'Q',16);s.put(s.ctrl+0x54,'B',mode)
     s.put(s.b+0x1265A28,'Q',s.b+0x31CC60);s.put(s.p+0x938,'Q',s.save+0x800);s.put(s.save+0x838,'Q',s.save+0x900)
     s.u.mem_write(s.ctrl+0x280,struct.pack('<8f',*before));s.put(s.ctrl+0x2A0,'f',6)
     s.u.mem_write(s.filter+0x130,struct.pack('<8f',*before));s.put(s.filter+0x12C,'B',1);s.put(s.filter+0xF8,'I',0);s.put(s.g+0xA4,'f',dt)
    points=[]
    for k in range(int(8/dt)):
     ra=finalframe(a,desired);rb=finalframe(b,desired);assert ra==rb
     snapshot=bytes(b.u.mem_read(b.transition+0x28,24));assert snapshot==rb[:24]
     assert b.get(b.transition+0x24,'I')==2 and b.get(b.transition+0x10,'I')&3==3
     points.append(list(struct.unpack('<8f',rb)))
    assert points[0]!=list(desired) # original timer/filter still eases entry
    rows.append({'base':hex(base),'mode':hex(mode),'dt':dt,'frames':len(points),'bit_identical_original_R4_native_13770_138B0':True,'latest_actual_aim_snapshot_exact':True,'first':points[0],'last':points[-1]})
 result={'passed':True,'cases':len(rows),'rows':rows,'source_sha256':{f:hashlib.sha256((O/f).read_bytes()).hexdigest() for f in ('camera-r5-transition-core.S','camera-r5-transition-wrappers.S','camera-r5-transition-camera.S','camera-r5-transition-publish.S')},'limits':['Mode11 pose producer is represented by supplied valid CAMERA_POINT; actual13770/138B0/12044..74 execute.','This preserves existing aim entry interpolation; it does not claim newly added mode11 pre-collision ease.']}
 (O/'camera-r5-transition-publish-results.json').write_text(json.dumps(result,indent=2)+'\n');print('passed',len(rows),'native aim entry cases')
if __name__=='__main__':run()
