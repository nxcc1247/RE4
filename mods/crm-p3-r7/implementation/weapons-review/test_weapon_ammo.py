"""Real R6 main and original magazine/inventory/weapon phase dispatch."""
import importlib.util,itertools,json,struct,sys,hashlib
from pathlib import Path
O=Path(__file__).resolve().parent;R6=O.parent;R3=R6.parent/'crm-p3-r3'
sys.path[:0]=[str(R6),r'D:\RE4\work\codex\pydeps']
from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as R
spec=importlib.util.spec_from_file_location('weapon_ammorelease',R6/'release-loader.py')
rel=importlib.util.module_from_spec(spec);spec.loader.exec_module(rel)
fixture=R3/'reload-r3-native-test.py';s=fixture.read_text(encoding='utf-8').split('\nfor b in (0x10000000,0x130000000):')[0]
ns={'__file__':str(fixture),'__name__':'weapon_ammo_support'};exec(compile(s,str(fixture),'exec'),ns)
Model=ns['Model']; raw=ns['n'].raw
def q(a):return struct.unpack_from('<Q',raw,a)[0]
# Vtable returned by the actual registered factory constructors in the Switch
# binary, with its C++ address point (+0x10). The A0 permission slot is native.
types={'shotgun':(0x2c,7,0x3351a0,q(0xb28030)+16,0x3354e8,0x33552c,0x3355c0,0x335600),'tmp':(0x30,11,0x3270f0,q(0xb27bb0)+16,0x32747c,0x3274c0,0x3274c0,0x3275f0)}
class Weapon(Model):
 def __init__(self,b,kind):
  super().__init__(b);self.kind=kind
  self.item,self.weapon_no,self.handler,vt,self.pc,self.yes,self.no,self.reload=types[kind]
  self.u.mem_write(b,rel.patched['main'][:0x656000])
  self.module_base={'sdk':b+0x4000000,'subsdk0':b+0x8000000,'rtld':b+0xc000000}
  for mod,base in self.module_base.items():
   flat=rel.patched[mod];self.u.mem_map(base,(len(flat)+4095)&~4095);self.u.mem_write(base,flat)
  self.put(self.w,'Q',b+vt)
  for k in range(0,0xb0,8):
   if 0<q(vt+k)<0x655850:self.put(b+vt+k,'Q',b+q(vt+k))
  self.put(self.g+0x5034,'B',self.weapon_no);self.put(self.g+0x503c,'B',0)
  self.put(b+0x1265a28,'Q',b+self.handler);self.put(self.items,'H',self.item);self.put(self.items+2,'H',1)
  self.put(b+0xb25f60,'Q',self.inv)
  self.put(self.inv+0x38,'Q',self.items+0x1000)
  self.u.ctl_flush_tb();self.saved=self.u.hook_add(UC_HOOK_CODE,self.trace_calls)
  self.watch=set();self.counts={};self.endpoints=set()
  self.put(b+0xb2c7a0,'Q',self.module_base['sdk']+0x4e7960)
  for row in range(3):
   self.u.mem_write(self.p+0x18+16*row,struct.pack('<4f',*[1.0 if i==row else 0.0 for i in range(3)],0.0))
  for off,val in ((0x14c,0.),(0x154,0.),(0x158,0.),(0x160,100.)):self.put(self.g+off,'f',val)
  self.u.mem_write(b+0xb2c7b0,struct.pack('<4i',0,4096,23,-17))
 def trace_calls(self,u,pc,n,data):
  o=pc-self.b
  if o in self.watch:self.counts[o]=self.counts.get(o,0)+1
  if o in self.endpoints:u.emu_stop()
 def pressed(self,mode,held,press,clip,spare):
  self.put(self.b+q(0xb25dd0),'I',mode)
  self.state(move=6,phase=1,sub=1,held=held)
  self.put(self.pad+0x20,'Q',press);self.put(self.items+6,'I',clip<<19)
  self.put(self.items+18,'B',int(spare));self.put(self.inv+0x10,'Q',self.items)
  self.watch={0x316b00,0x2e8ee0,0x299110};self.counts={};self.endpoints={self.yes,self.no}
  self.u.reg_write(R.UC_ARM64_REG_X19,self.p);self.u.reg_write(R.UC_ARM64_REG_X0,self.p)
  self.u.reg_write(R.UC_ARM64_REG_SP,self.stack);self.u.reg_write(R.UC_ARM64_REG_LR,self.stop)
  self.u.emu_start(self.b+self.pc,self.stop,count=16000);self.endpoints=set()
  pc=self.u.reg_read(R.UC_ARM64_REG_PC)-self.b
  assert pc in (self.yes,self.no),hex(pc)
  return self.get(self.p+0x114,'I')==0x00040600
 def transfer(self,event):
  float_event=struct.unpack_from('<f',raw,0xa0cb7c)[0] if self.kind=='shotgun' else float(struct.unpack_from('<i',raw,0xa096d4)[0])
  self.put(self.w+0x403,'B',1)
  self.put(self.w+0x108,'Q',self.motion);self.put(self.w+0x228,'Q',self.motion)
  self.put(self.w+0x254,'f',float_event if event else float_event-1)
  self.put(self.w+0x25c,'f',float_event-1 if event else float_event-2)
  self.watch={0x3417e0,0x2da760,0x2b9810,0x299310,0x298420};self.counts={}
  # The audio player is unavailable. Only sound submission is substituted;
  # the native FCV event threshold, inventory lookup, and transfers all run.
  def sound(u,pc,n,d):u.reg_write(R.UC_ARM64_REG_X0,0);u.reg_write(R.UC_ARM64_REG_PC,u.reg_read(R.UC_ARM64_REG_LR))
  def single_stack_sort(u,pc,n,d):
   assert u.reg_read(R.UC_ARM64_REG_X1)==1 and u.reg_read(R.UC_ARM64_REG_X2)==16 and u.reg_read(R.UC_ARM64_REG_X3)==self.b+0x297aa0
   u.reg_write(R.UC_ARM64_REG_PC,u.reg_read(R.UC_ARM64_REG_LR))
  hook=self.u.hook_add(UC_HOOK_CODE,sound,begin=self.b+0x261c20,end=self.b+0x261c20)
  sort=self.u.hook_add(UC_HOOK_CODE,single_stack_sort,begin=self.b+0x6548c0,end=self.b+0x6548c0)
  try:self.call(0x2e8590,self.w,stop=0x2e8610)
  finally:self.u.hook_del(hook);self.u.hook_del(sort)
  return float_event
 def move_frame(self,speed=30):
  self.watch={0x2b86a0};self.counts={}
  entry=self.module_base['subsdk0']+rel.symbols['subsdk0']['aim_dispatch']-self.b
  self.u.reg_write(R.UC_ARM64_REG_X1,self.b);self.u.reg_write(R.UC_ARM64_REG_X2,self.p)
  assert self.call(entry,0)
  old=self.get(self.p+0xac,'f')
  self.u.reg_write(R.UC_ARM64_REG_X1,self.b);self.u.reg_write(R.UC_ARM64_REG_X2,self.p)
  self.call(entry,1);delta=self.get(self.p+0xac,'f')-old
  assert self.counts.get(0x2b86a0)==1 and abs(delta-speed)<0.001,(self.kind,delta,self.counts)
  return delta
def run():
 rows=[];unheld=[];predicate=0
 for base,kind in itertools.product((0x10000000,0x130000000),types):
  m=Weapon(base,kind);ammo,capacity=(0x18,6) if kind=='shotgun' else (0x20,30)
  m.put(m.items+14,'H',ammo)
  assert q(types[kind][3]+0xa0)==0x2e8ee0
  for mode,held,b,clip,spare in itertools.product((0,1,2),(False,True),(False,True),(0,capacity-1,capacity,capacity+1),(False,True)):
   old=m.get(m.items+16,'H')
   ok=m.pressed(mode,held,int(b)<<18,clip,spare)
   assert ok==bool(held and b and clip<capacity and spare),(kind,mode,held,b,clip,spare,ok)
   assert m.counts.get(0x2e8ee0,0)==int(held and b) and m.counts.get(0x299110,0)==int(held and b)
   assert (m.get(m.items+6,'I')>>19,m.get(m.items+16,'H'))==(clip,old)
   predicate+=1
  for mode,event in itertools.product((0,1,2),(False,True)):
   m.state(move=6,phase=1,sub=1,held=True)
   lead=m.move_frame();m.put(m.items+16,'H',52);assert m.pressed(mode,True,1<<18,1,True)
   entered=m.move_frame()
   m.call(m.reload,m.p)
   assert (m.get(m.p+0x114,'I'),m.get(m.w+0x402,'H'))==(0x01040600,5)
   during=m.move_frame()
   frame=m.transfer(event);clip=m.get(m.items+6,'I')>>19;spare=m.get(m.items+16,'H')
   assert m.counts.get(0x299310,0)==int(event)
   assert (clip,spare)==((capacity,52-(capacity-1)) if event else (1,52)),(kind,mode,event,clip,spare,m.counts)
   assert m.get(m.inv+0x10,'Q')==m.items and m.get(m.items+4,'B')&1 and m.get(m.items+2,'H')==1
   rows.append(dict(base=hex(base),weapon=kind,mode=mode,event=event,animation_frame=frame,magazine=clip,spare=spare,actual_movement_deltas=[lead,entered,during],native_inventory_transfers=m.counts.get(0x298420,0)))
  for mode,move,run in itertools.product((0,1,2),(1,3),(False,True)):
   m.put(m.b+q(0xb25dd0),'I',mode);m.put(m.items+16,'H',52);m.put(m.items+6,'I',1<<19);m.put(m.items+18,'B',1)
   m.state(move=move,phase=0,sub=0,held=False); m.put(m.pad+0x18,'Q',1|(64 if run else 0));m.put(m.pad+0x20,'Q',1<<18)
   assert m.start() and m.get(m.p+0x114,'I')==0x00040600,(hex(base),kind,mode,move,run,hex(m.get(m.p+0x114,'I')),hex(m.get(m.g+0x5090,'I')))
   unheld.append(dict(weapon=kind,mode=mode,move=move,run=run,unheld_native_displacement=m.move_frame(140 if run else 58)))
 rel.assert_unchanged(); binding={**rel.meta,'island_map_sha256':rel.sha((R6/'r4-islands.json').read_bytes()),'source_sha256':rel.manifest['assembly_sha256']}
 report=dict(passed=True,actual_ips=True,actual_package=binding,predicates=predicate,weapon_animation_cases=rows,unheld_cases=unheld,runner_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),limits='Real magazine/inventory logic, clip event and phase dispatch; clip time is fixture-controlled, sound and the one-element sorting service are bounded doubles. No real gameplay claim.')
 (O/'weapon-ammo-actual-results.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');print(predicate,len(rows),rows[:2])
if __name__=='__main__':run()
