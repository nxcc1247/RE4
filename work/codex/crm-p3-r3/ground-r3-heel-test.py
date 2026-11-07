from pathlib import Path
import importlib.util,sys,json,math,hashlib,struct
O=Path(__file__).parent;sys.path.insert(0,str(O))
sp=importlib.util.spec_from_file_location('ground',O/'ground-r3-native-test.py')
g=importlib.util.module_from_spec(sp);sp.loader.exec_module(g)
from unicorn.arm64_const import *
from asm_util import assemble
RX=0x2300000
code,symbols=assemble([(O/'ground-r3-heel-candidate.S').read_text()],RX)
class Patched(g.GroundFixture):
 def __init__(self,*args,**kwargs):
  super().__init__(*args,**kwargs)
  self.u.mem_map(RX,0x1000);self.w(RX,code)
  self.w(0x113b398,g.pack('Q',self.p))
  self.hooks=0
 def _extern(self,u,pc,size,data):
  if pc==0x292a68:
   self.hooks+=1
   u.reg_write(UC_ARM64_REG_X17,0);u.reg_write(UC_ARM64_REG_LR,0x292a6c);u.reg_write(UC_ARM64_REG_PC,RX);return
  return super()._extern(u,pc,size,data)

def run():
 rows=[]; improved=0;unchanged=0;regressions=[];flat_equal=0
 geometries=[('flat',lambda x,z:0),('up',lambda x,z:.5*z),('down',lambda x,z:-.5*z),('cross',lambda x,z:.5*x),('step',lambda x,z:150 if z<0 else 0)]
 for arc,frames in [(0xb,(0,15,45)),(0x11,(0,7,14,21)),(0x13,(0,5,10,15)),(0x15,(0,5,10,15)),(0x26,(0,5))]:
  for frame in frames:
   for name,floor in geometries:
    pair=[]
    for cls in (g.GroundFixture,Patched):
     f=cls(floor);f.prepare(arc=arc,frame=frame);root=f.r(f.p+0xa4,24);f.ik()
     assert f.r(f.p+0xa4,24)==root
     pair.append((f.contacts(),f))
    before,after=pair[0][0],pair[1][0]
    old=min(p['clearance']for p in before);new=min(p['clearance']for p in after)
    if new>old+.01:improved+=1
    elif abs(new-old)<=.01:unchanged+=1
    else:regressions.append((hex(arc),frame,name,old,new))
    if name=='flat':
     err=max(abs(a['clearance']-b['clearance'])for a,b in zip(before,after))
     if err<.001:flat_equal+=1
    rows.append(dict(arc=hex(arc),frame=frame,geometry=name,before=before,after=after,native_floor_queries=len(pair[0][1].floor_calls),patched_floor_queries=len(pair[1][1].floor_calls)))
 # State rejection leaves all bone output equal to original native IK.
 gates=[]
 for state,owner in [(0x100,True),(0x300,True),(0x600,True),(1,True),(0x400,True),(0x601,True),(0,False)]:
  f=Patched(lambda x,z:-.75*z);f.prepare(frame=5);f.w(f.p+0x114,g.pack('I',state))
  if not owner:f.w(0x113b398,g.pack('Q',0))
  f.ik();queries=len(f.floor_calls);expected=4 if owner and state in (0x100,0x300,0x600)else 2
  assert queries==expected,(state,owner,queries,expected)
  gates.append(dict(state=hex(state),owner=owner,queries=queries))
 report=dict(passed=not regressions,cases=len(rows),improved=improved,unchanged=unchanged,regressions=regressions,flat_equal=flat_equal,gates=gates,code_bytes=len(code),code_sha256=hashlib.sha256(code).hexdigest(),limits=['Synthetic collision surfaces, real shipped FCV/skeleton and original native IK; not a real-room or mesh penetration proof.','Heel proxy mirrors toe local Z and retains original toe clearance. No root-height displacement.','States main0/move0..3 or6 only; native leg/status/IK enable conditions retained.'],rows=rows)
 (O/'ground-r3-heel-results.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
 print(json.dumps({k:v for k,v in report.items()if k!='rows'},indent=2))
 assert not regressions
if __name__=='__main__':run()
