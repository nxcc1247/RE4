"""Real19B20 producer/19A80 reset/18520/collision/final-publish transition probe.
Independent candidates assembled in emulator-only memory; frozen R4 unchanged.
"""
from pathlib import Path
import importlib.util,struct,math,json,hashlib
O=Path(__file__).parent
sp=importlib.util.spec_from_file_location('r5core',O/'camera-r5-transition-test.py');t=importlib.util.module_from_spec(sp);sp.loader.exec_module(t)
a,R=t.a,t.R
aliases={**{k:a.S['islands'][k] for k in ('crm_gate','crm_wrap','camera_r4_auto_orbit')},**{k:a.S['main'][k] for k in ('pitch_mainbridge','rtld_follow_bridge')},'crm_atan2f':0x654090,'crm_cosf':0x654050,'crm_sinf':0x654060}
camera=(O/'camera-r5-transition-camera.S').read_text();camera=camera[:camera.index('camera_r3_postcollision:')]+(O/'wall-r5-turn-postcollision.S').read_text()
sources=[(O/n).read_text() for n in ('camera-r5-transition-core.S','camera-r5-transition-wrappers.S')]+[camera,(O/'camera-r5-transition-publish.S').read_text()]
CODE,S=t.assemble('\n'.join(sources),aliases)
class Full(t.Sim):
 def memory_write(self,uc,access,address,size,value,data):
  if address==self.q+0x222 and size==1:return
  return super().memory_write(uc,access,address,size,value,data)
 def __init__(self,variant,planes=(),base=0x7100000000,rtld_base=0x7000000000):
  super().__init__(planes,base,rtld_base);self.fix=variant=='r5';self.nativeprefix=False
  self.put(self.b+0xB27D00,'Q',self.save+0xA00);self.put(self.save+0xA00,'f',.2)
  if self.fix:
   self.u.mem_write(self.b+t.ORIGIN,CODE)
   for off,label in [(0x19CCC,'camera_hook'),(0x19CE0,'camera_r3_postcollision'),(0x12040,'camera_r4_final_publish'),(0x4E8B1C,'camera_r5_room_commit')]+[(x,'camera_r5_native_reset') for x in (0x111D4,0x11320,0x11348,0x115F8,0x11D70)]:
    self.u.mem_write(self.b+off,a.p.oracle.old.build.branch(off,S[label],True))
  self.native_init()
 def call_helper(self,label,args=(),fp=None):
  self.seed_registers()
  for i,v in enumerate(args):self.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),v)
  if fp is not None:self.u.reg_write(R.UC_ARM64_REG_S0,t.bits(fp))
  self.u.reg_write(R.UC_ARM64_REG_LR,self.b+0x1C1FFF0);self.stop_pc=self.b+0x1C1FFF0
  self.u.emu_start(self.b+S[label],self.stop_pc,count=100000)
  assert self.u.reg_read(R.UC_ARM64_REG_SP)==self.stack
 def reset(self):
  self.nativeprefix=True;self.seed_registers();self.u.reg_write(R.UC_ARM64_REG_X0,self.q)
  self.u.reg_write(R.UC_ARM64_REG_LR,self.b+0x11324);self.stop_pc=self.b+0x11324
  self.put(self.ctrl+0x57,'B',0xA)
  self.u.emu_start(self.b+0x11320,self.stop_pc,count=100000);self.nativeprefix=False
 def frame(self,rx=0,ry=0,held=0,action='free',anchor=(0,0,0),normal=(0,1,0),**unused):
  self.put(self.g+0x1A8,'I',0);self.put(self.g+0x5090,'I',0);self.put(self.g+0x5094,'I',0)
  self.put(self.p+0x114,'H',0);self.put(self.p+0x116,'H',0)
  if action=='menu':self.put(self.g+0x1A8,'I',1<<31)
  elif action=='item':self.put(self.g+0x5094,'I',2)
  elif action=='interaction':self.put(self.g+0x5090,'I',0x4000)
  elif action=='vault':self.put(self.p+0x114,'I',0x03010C00)
  elif action in ('aim','lower'):
   self.put(self.p+0x114,'H',0x600);self.put(self.p+0x116,'H',1 if action=='aim' else 3)
   self.put(self.b+0x1265A28,'Q',self.b+0x31CC60);self.put(self.p+0x938,'Q',self.save+0x800);self.put(self.save+0x838,'Q',self.save+0x900)
   held=16 if action=='aim' else 0
  # R4 actual input clears camera valid for known gate rejection. Candidate
  # input observer runs only on that explicit reject under an acquired lock.
  self.input(held=held,rx=rx,ry=ry)
  if self.fix and action!='free':
   self.seed_registers();self.u.reg_write(R.UC_ARM64_REG_X21,self.g)
   self.u.reg_write(R.UC_ARM64_REG_LR,self.b+0x1C1FFF0);self.stop_pc=self.b+0x1C1FFF0
   self.put(self.state,'I',1);self.u.emu_start(self.b+S['camera_r5_input_observe'],self.stop_pc,count=100000);self.put(self.state,'I',0)
  self.native_base(self.get(self.p+0xB4,'f'),normal,anchor)
  self.native_prefix()
  self.seed_registers();self.u.reg_write(R.UC_ARM64_REG_X0,self.q);self.u.reg_write(R.UC_ARM64_REG_X1,self.stack+0x28)
  self.u.reg_write(R.UC_ARM64_REG_X19,self.q);self.u.reg_write(R.UC_ARM64_REG_X20,self.p)
  self.execute(0x19CCC,0x19CD0)
  matrix=a.p.oracle.vec(self.u.mem_read(self.stack+0x58,48));offset=a.p.oracle.vec(self.u.mem_read(self.stack+0x28,44))
  desiredE=a.p.oracle.transform(matrix,offset[:3]);desiredT=a.p.oracle.transform(matrix,offset[6:9])
  self.seed_registers();self.u.reg_write(R.UC_ARM64_REG_X19,self.q);self.u.reg_write(R.UC_ARM64_REG_X20,self.p)
  self.stop_pc=self.b+0x19E10;self.u.emu_start(self.b+0x19CD0,self.stop_pc,count=100000)
  yaw=self.get(self.p+0xB4,'f');c,s=math.cos(yaw),math.sin(yaw);h=self.head_bind
  hm=[c,0,s,anchor[0]+c*h[0]+s*h[2],0,1,0,anchor[1]+h[1],-s,0,c,anchor[2]-s*h[0]+c*h[2]]
  self.u.mem_write(self.bones+4*0x1F0+0x18,struct.pack('<12f',*hm))
  self.u.mem_write(self.ctrl+0x58,bytes(self.u.mem_read(self.q+0xA4,32)))
  self.seed_registers();self.u.reg_write(R.UC_ARM64_REG_X19,self.ctrl);self.stop_pc=self.b+0x1207C
  self.u.emu_start(self.b+0x12000,self.stop_pc,count=100000)
  point=a.p.oracle.vec(self.u.mem_read(self.ctrl+0x12C,32));assert all(math.isfinite(v) for v in point)
  self.u.mem_write(self.g+0x14C,struct.pack('<8f',*point))
  d=[point[i+3]-point[i] for i in range(3)];length=math.sqrt(sum(v*v for v in d))
  return {'eye':point[:3],'target':point[3:6],'yaw':math.atan2(d[0],d[2]),'pitch':math.asin(d[1]/length),'held_pitch':self.get(self.pitch_state,'f'),'desired_yaw':a.p.oracle.yaw(desiredE,desiredT),'flags':self.get(self.transition+0x10,'I'),'init':self.get(self.q+0x222,'B'),'lock':self.get(self.state,'I')}
def warm(s):
 for k in range(15):r=s.frame(rx=40 if k>4 else 0,ry=-25 if 5<k<12 else 0)
 return r
def run():
 rows=[]
 for base,rtld in ((0x7100000000,0x7000000000),(0x100000000,0x180000000)):
  for planes,name in (((),'open'),((((0,0,1),-300),),'wall300'),((((0,0,1),-700),((1,0,0),-700)),'corner')):
   for action in ('menu','item','interaction','no-menu-frame','no-menu-busy','aim','vault'):
    result={}
    for variant in ('r4','r5'):
     s=Full(variant,planes,base,rtld);before=warm(s)
     if action=='aim':
      # Original aim producer/table and final filter execute. Changing player
      # yaw models the already verified aim producer, not a stubbed camera yaw.
      s.put(s.p+0xB4,'f',-.8)
      for k in range(8):latest=s.frame(action='aim')
      s.frame(action='lower');expected=latest
     else:
      expected=before
      if action not in ('no-menu-frame','no-menu-busy'):
       for k in range(3):s.frame(action=action)
      if action=='vault':
       s.seed_registers();s.u.reg_write(R.UC_ARM64_REG_X19,s.p);s.stop_pc=s.b+0x30EE1C
       s.u.emu_start(s.b+0x30EE18,s.stop_pc,count=10)
       assert s.get(s.p+0x114,'I')==0
      # All soft reset cases execute the actual native reset call/zero writes.
      s.put(s.g+0x1A8,'I',0);s.put(s.g+0x5090,'I',0);s.put(s.g+0x5094,'I',0)
      if action=='no-menu-busy':s.put(s.state,'I',1)
      s.reset()
      if action=='no-menu-busy':assert s.get(s.state,'I')==1;s.put(s.state,'I',0)
     frames=[s.frame() for _ in range(16)]
     maxyaw=max(abs(a.p.oracle.angle(f['yaw']-expected['yaw'])) for f in frames)
     firstyaw=abs(a.p.oracle.angle(frames[0]['yaw']-expected['yaw']))
     result[variant]={'first_yaw_jump_deg':math.degrees(firstyaw),'max_yaw_deviation_deg':math.degrees(maxyaw),'pitch_before':expected['pitch'],'pitch_after':frames[-1]['pitch'],'held_pitch_before':before['held_pitch'],'held_pitch_after':frames[-1]['held_pitch'],'first':frames[0],'last':frames[-1]}
     if variant=='r5':
      assert firstyaw<.002,(name,action,math.degrees(firstyaw),frames[0],expected)
      assert all(f['lock']==0 for f in frames)
      assert frames[-1]['flags']&16==0
      if action!='aim':assert abs(frames[-1]['held_pitch']-before['held_pitch'])<1e-6
    rows.append({'base':hex(base),'scene':name,'action':action,'result':result})
    print('passed',hex(base),name,action,flush=True)
 result={'passed':True,'cases':len(rows),'candidate_combined_bytes':len(CODE),'source_sha256':{n:hashlib.sha256((O/n).read_bytes()).hexdigest() for n in ('camera-r5-transition-core.S','camera-r5-transition-wrappers.S','camera-r5-transition-camera.S','camera-r5-transition-publish.S','wall-r5-turn-postcollision.S')},'rows':rows,'limits':['Original camera collision queries use analytic planes; this is not real-room/hardware proof.','Original19B20 prefix,317630 predicate,33CB00 aim pitch,18520 and19A80 execute.331A30/338A50 environmental fixtures return0.','Mode11 polymorphic aim producer is not emulated; its original13770/138B0 path is preserved by candidate and separately checked via publish snapshots.','Input observer is invoked at equivalent locked reject boundary by harness; actual scattered integration is root-owned.']}
 (O/'camera-r5-transition-native-results.json').write_text(json.dumps(result,indent=2)+'\n')
 print(json.dumps({k:v for k,v in result.items() if k not in ('rows','source_sha256')},indent=2))
 print(json.dumps([{'scene':r['scene'],'action':r['action'],'r4_first':r['result']['r4']['first_yaw_jump_deg'],'r5_first':r['result']['r5']['first_yaw_jump_deg']} for r in rows[:15]],indent=2))
if __name__=='__main__':run()
