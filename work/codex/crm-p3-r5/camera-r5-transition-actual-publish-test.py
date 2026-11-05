"""Native aim-entry output preservation using current four actual IPS artifacts."""
from pathlib import Path
import importlib.util,json,struct
O=Path(__file__).parent
sp=importlib.util.spec_from_file_location('r5_actual_publish_harness',O/'camera-r5-transition-actual-test.py');m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m)
R=m.R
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
    a=m.n.Full('r4',base=base,rtld_base=rtld);b=m.Actual(base=base,rtld_base=rtld)
    before=m.t.point(.7,.1);desired=m.t.point(-.8,.2,eye=(250,1750,-800))
    for s in (a,b):
     for k in range(3):s.frame()
     s.put(s.p+0x114,'I',0x10600);s.put(s.pad+0x18,'Q',16);s.put(s.ctrl+0x54,'B',mode)
     s.put(s.b+0x1265A28,'Q',s.b+0x31CC60);s.put(s.p+0x938,'Q',s.save+0x800);s.put(s.save+0x838,'Q',s.save+0x900)
     s.u.mem_write(s.ctrl+0x280,struct.pack('<8f',*before));s.put(s.ctrl+0x2A0,'f',6)
     s.u.mem_write(s.filter+0x130,struct.pack('<8f',*before));s.put(s.filter+0x12C,'B',1);s.put(s.filter+0xF8,'I',0);s.put(s.g+0xA4,'f',dt)
    points=[]
    for k in range(int(8/dt)):
     ra=finalframe(a,desired);rb=finalframe(b,desired);assert ra==rb
     assert bytes(b.u.mem_read(b.transition+0x28,24))==rb[:24]
     assert b.get(b.transition+0x24,'I')==2 and b.get(b.transition+0x10,'I')&3==3
     points.append(list(struct.unpack('<8f',rb)))
    assert points[0]!=list(desired)
    rows.append({'base':hex(base),'mode':hex(mode),'dt':dt,'frames':len(points),'bit_identical_R4_native_13770_138B0':True,'actual_aim_snapshot_exact':True,'first':points[0],'last':points[-1]})
 result={'passed':True,'cases':len(rows),'rows':rows,'manifest_sha256':m.SHA(m.MB),'module_patch_sha256':{k:m.SHA(v) for k,v in m.PATCH.items()},'module_code_sha256':{k:v['code_sha256'] for k,v in m.M.items()},'island_map_sha256':m.SHA(m.IB),'source_sha256':m.MAN['assembly_sha256'],'runner_sha256':m.SHA(Path(__file__).read_bytes()),'actual_harness_sha256':m.SHA((O/'camera-r5-transition-actual-test.py').read_bytes()),'limits':['R5 helper code is executed from current four IPS files; private candidate region is zero and forbidden.','Mode11 pose producer is represented by supplied valid CAMERA_POINT; actual13770/138B0/12044..74 execute.','This preserves existing native aim-entry interpolation; it does not claim newly added mode11 pre-collision ease.']}
 (O/'camera-r5-transition-actual-publish-results.json').write_text(json.dumps(result,indent=2)+'\n');print('passed',len(rows),'actual native aim-entry cases',flush=True)
if __name__=='__main__':run()
