"""Native18990 regression with reviewed R4 actual IPS and isolated R5 posthook."""
from pathlib import Path
import importlib.util,sys,math,struct,json,hashlib
O=Path(__file__).parent;R4=O.parent/'crm-p3-r4';sys.path.insert(0,str(R4))
s=importlib.util.spec_from_file_location('wall_actual_r4',R4/'camera-r4-actual-test.py');a=importlib.util.module_from_spec(s);s.loader.exec_module(a);o=a.p.oracle;R=a.R
ENTRY=0x1C20000;code,syms=a.p.assemble([(O/'wall-r5-turn-postcollision.S').read_text()],ENTRY,{'crm_gate':a.S['islands']['crm_gate']})
class Candidate(a.Actual):
 def __init__(self,planes=(),base=0x7100000000):
  super().__init__(planes,base);self.u.mem_write(base+ENTRY,code);self.u.mem_write(base+0x19CE0,o.old.build.branch(0x19CE0,ENTRY,True))
 def frame(self,**kwargs):
  r=super().frame(**kwargs);r['final_desired_yaw_error_deg']=math.degrees(o.angle(r['rendered_yaw']-r['desired_yaw']));return r

def direct(s,gate=None,desired=None,solved=None):
 # Invoke actual patched caller instruction with source stack layout and ABI.
 if desired is None:desired=[-700.,2000.,-2000.,0.,1450.,0.,0.,1450.,0.,0.,45.]
 if solved is None:solved=[10.,1445.,10.,0.,1450.,0.,0.,45.]
 s.put(s.state+4,'I',1);s.put(s.state+8,'Q',s.p)
 if gate=='pin':s.put(s.state+4,'I',0)
 if gate=='owner':s.put(s.state+8,'Q',s.p+0x100)
 if gate=='rtld':s.put(s.b+0xB2C7E8,'Q',0)
 if gate=='menu':s.put(s.g+0x1a8,'I',1<<31)
 if gate=='aim':s.put(s.pad+0x18,'Q',16)
 if gate=='mode':s.put(s.ctrl+0x54,'B',0x11)
 if gate=='player':s.put(s.p+0x544,'I',2)
 s.u.mem_write(s.stack+0x28,struct.pack('<11f',*desired));s.u.mem_write(s.stack+8,struct.pack('<8f',*solved));before=bytes(s.u.mem_read(s.stack+8,32));state=bytes(s.u.mem_read(s.state,0x570))
 s.seed_registers();s.u.reg_write(R.UC_ARM64_REG_X20,s.p)
 preserved={i:s.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in range(18,30)};fp={i:s.u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}')) for i in range(8,16)}
 from unicorn import UC_HOOK_MEM_WRITE
 def guard(u,access,address,size,value,data):
  allowed=[(s.stack+8,s.stack+0x28),(s.b+0x1132A30,s.b+0x1132A48)]
  assert any(lo<=address and address+size<=hi for lo,hi in allowed),(hex(address),size)
 hook=s.u.hook_add(UC_HOOK_MEM_WRITE,guard)
 s.stop_pc=s.b+0x19CE4;s.recording=False
 try:s.u.emu_start(s.b+0x19CE0,s.stop_pc,count=100000)
 finally:s.u.hook_del(hook)
 assert s.u.reg_read(R.UC_ARM64_REG_PC)==s.stop_pc
 assert s.u.reg_read(R.UC_ARM64_REG_SP)==s.stack
 assert all(s.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}'))==v for i,v in preserved.items())
 assert all(s.u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}'))==v for i,v in fp.items())
 assert s.u.reg_read(R.UC_ARM64_REG_S1)==struct.unpack('<I',before[:4])[0]
 after=bytes(s.u.mem_read(s.stack+8,32));assert after[:12]==before[:12] and after[24:]==before[24:]
 assert bytes(s.u.mem_read(s.state,0x570))==state
 return before,after

def run():
 scenes=[('open',(),(0,1,0)),('wall700',(((0,0,1),-700),),(0,1,0)),('wall300',(((0,0,1),-300),),(0,1,0)),('oblique300',((o.unit((.6,0,.8)),-300),),(0,1,0)),('corner300',(((0,0,1),-300),((1,0,0),-300)),(0,1,0)),('slope_50deg',((o.unit((0,1,1.2)),0),),o.unit((0,1,1.2))),('raised_slope',((o.unit((.4,1,.8)),900),),o.unit((.4,1,.8)))]
 rows=[]
 for base in (0x7100000000,0x100000000):
  for name,planes,normal in scenes:
   for rx in (-63,63):
    old=a.Actual(planes,base);new=Candidate(planes,base);worst=0.;bad=0;steps=[];prev=None;head=0;count=0
    for k in range(115):
     kw=dict(rx=rx if k>=5 else 0,normal=normal,init=k==0)
     x=old.frame(**kw);y=new.frame(**kw)
     # Eye from QFPS remains identical at ALL points; final head clearance uses
     # prior view matrix and may differ after an original 180-degree reversal.
     assert x['published_eye']==y['published_eye'],(name,k,x['published_eye'],y['published_eye'])
     assert x['desired_eye']==y['desired_eye'] and x['desired_target']==y['desired_target']
     if k>=5:
      err=abs(y['final_desired_yaw_error_deg']);worst=max(worst,err);bad+=abs(x['yaw_error_deg'])>1
      assert err<.001,(name,rx,k,err)
      if prev is not None:steps.append(math.degrees(o.angle(y['rendered_yaw']-prev)))
      prev=y['rendered_yaw']
     head+=bool(new.get(new.filter+0x12c,'B'));count+=y['hit_count']
    row={'base':hex(base),'scene':name,'rx':rx,'frames':115,'native_hit_count':count,'native_reversed_or_drift_frames':bad,'max_fixed_rendered_vs_desired_deg':worst,'min_step_deg':min(steps),'max_step_deg':max(steps),'native_solved_eye_bit_identical':True,'final_native_head_clearance_frames':head};rows.append(row);(O/'wall-r5-turn-sweep-checkpoint.json').write_text(json.dumps(rows,indent=2));print(row,flush=True)
 gates=[]
 for gate in (None,'pin','owner','rtld','menu','aim','mode','player'):
  z=Candidate();before,after=direct(z,gate)
  if gate:assert before==after,gate
  else:assert before!=after
  gates.append({'gate':gate,'native_eye_roll_fov_preserved':True,'ABI_and_state_unchanged':True,'target_changed':before!=after})
 invalid=[]
 for val in (float('nan'),float('inf'),-float('inf')):
  for index in (0,1,2,6,7,8):
   z=Candidate();v=[-700.,2000.,-2000.,0.,1450.,0.,0.,1450.,0.,0.,45.];v[index]=val;b,c=direct(z,desired=v);assert b==c;invalid.append({'offset_index':index,'value':str(val)})
 z=Candidate();b,c=direct(z,desired=[0.,1450.,0.,0.,1450.,0.,0.,1450.,0.,0.,45.]);assert b==c
 result={'passed':True,'candidate_bytes':len(code),'candidate_sha256':a.SHA((O/'wall-r5-turn-postcollision.S').read_bytes()),'script_sha256':a.SHA(Path(__file__).read_bytes()),'r4_manifest_sha256':a.SHA(a.MANIFEST_BYTES),'r4_patch_sha256':{n:m['patch_sha256']for n,m in a.M.items()},'frames':sum(v['frames']for v in rows),'rows':rows,'gates':gates,'invalid_desired':invalid,'zero_ray':True,'limits':['Four actual frozen R4 module IPS plus isolated contiguous R5 post-collision source; not final R5 merged IPS.','Actual17F40/18520/18990/10940/13770/138B0/19F60; analytic halfspaces replace C4A0, C870/8330 no-hit in this sweep.','Full QFPS19B20 prelude, real room geometry, camera input/state cadence, live head animation, hardware are not simulated.','Native post-collision Eye stays bit-identical. Target points along original view direction; when native Eye crosses target, physical avatar may lie behind camera. No promise of full body visibility at impossible clearance.','Original11F80 height clearance changes only Eye.Y; not executed by this sweep and does not modify yaw.']}
 (O/'wall-r5-turn-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({'passed':True,'candidate_bytes':len(code),'frames':result['frames']}))
if __name__=='__main__':run()
