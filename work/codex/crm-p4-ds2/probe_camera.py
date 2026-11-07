"""Controlled action sequence through native camera collision; no real actor/room capture."""
from pathlib import Path
import importlib.util,sys,json,runpy,struct,math
P=Path(__file__).resolve().parent;R=P.parent;sys.path.insert(0,str(R/'pydeps'));sys.dont_write_bytecode=True
sp=importlib.util.spec_from_file_location('wall',R/'crm-p4-r2-fix/tests/retain_effects.py');m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m)
V=runpy.run_path(str(R/'crm-p3-r9/view-review/paired-view.py'));P4=R/'crm-p4-r1'
from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as ar
out=[]
for bundle in (Path('D:/RE4/mods/crm-p4-ds1'),Path('D:/CodexWork/RE4DS/candidate-ds2-02')):
 pkg=m.package(bundle);cam=V['cameras'](P4)
 old_scene=cam['common']['scene_type']
 def expanded(t):
  class Extended(old_scene(t)):
   def memory_write(self,u,access,address,size,value,data):
    if self.b+0xb2cf60 <= address and address+size <= self.b+0xb2cff0:return
    return super().memory_write(u,access,address,size,value,data)
  return Extended
 cam['common']['scene_type']=expanded
 for label,planes in [('side',(((1,0,0),-350.),)),('corner',(((0,0,1),-300.),((1,0,0),-350.)))]:
  s=cam['fixture'](P4,0x7100000000,0x7000000000,planes)
  s.u.mem_write(s.b,pkg.patched['main'][:0x656000]);s.u.ctl_flush_tb()
  for _ in range(20):q=s.draw(0)
  hits=[]
  def hook(u,pc,n,data):
   if pc==s.b+0x28b048:
    ptr=u.reg_read(ar.UC_ARM64_REG_SP)
    hits.append(dict(solved=list(struct.unpack('<3f',u.mem_read(ptr+8,12))),desired=list(struct.unpack('<3f',u.mem_read(ptr+0x28,12)))))
  s.u.hook_add(UC_HOOK_CODE,hook)
  rows=[];prev=0
  for i in range(28):
   state=0x01000600 if i<5 else 0x04010600 if i<16 else 0x01010600
   q=s.draw(state,16,input_state=prev);prev=state
   rows.append(dict(frame=i+1,eye=q['point'][:3],at=q['point'][3:6],yaw=q['y'],pitch=q['p']))
  assert all(math.isfinite(v)for row in rows for v in row['eye']+row['at'])
  out.append(dict(bundle=bundle.name,scene=label,hook_visits=len(hits),boundary=hits,rows=rows,modules=pkg.meta))
  print(bundle.name,label,'frames',len(rows),'held boundary',len(hits),flush=True)
(P/'evidence/camera-sequence.json').write_text(json.dumps(dict(scope=__doc__,cases=out),indent=2,allow_nan=False)+'\n')
