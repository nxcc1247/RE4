"""Actual unheld-reload consumer in the same native final-camera feedback loop."""
from pathlib import Path
import importlib.util,inspect,textwrap,json,math,struct,itertools
O=Path(__file__).parent
s=importlib.util.spec_from_file_location('r5loop',O/'auto-r5-loop-test.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
a=m.a;R=m.R
from unicorn import UC_HOOK_CODE
# Keep the exact integrated input/continuation and camera frame implementation;
# replace only which original movement consumer owns this explicit reload state.
src=textwrap.dedent(inspect.getsource(m.Loop.input))
src=src.replace('if axes!=(0,0):self.anchor[:]=self.root.tick(yaw,self.get(self.g+0xa4,\'f\'),scale)',"if axes!=(0,0):self.move_tick(yaw,scale)")
src=src.replace('if output&64:', 'if output&64 and not self.reload:')
ns={};exec(src,m.__dict__,ns)
class Reload(m.Loop):
 input=ns['input']
 def memory_write(self,u,access,address,size,value,data):
  if self.p+0xa4<=address and address+size<=self.p+0xbc:return
  return super().memory_write(u,access,address,size,value,data)
 def __init__(self,base=0x7100000000,planes=()):
  super().__init__(True,planes,base);self.reload=False;self.samples=[];self.moves=0
  self.put(self.b+0x1265a28,'Q',self.b+0x31cc60)
  self.put(self.p+0x938,'Q',self.save+0x2000);self.put(self.save+0x2038,'Q',self.save+0x2100)
  self.put(self.p+0x348,'f',400);self.put(self.p+0x352,'H',0x300)
  self.u.hook_add(UC_HOOK_CODE,self.capture,begin=self.sub+a.S['subsdk0']['moving_aim'],end=self.sub+a.S['subsdk0']['moving_aim'])
 def capture(self,u,pc,size,data):
  ptr=u.reg_read(R.UC_ARM64_REG_X5);self.samples.append({'frozen':bool(ptr),'vector':struct.unpack('<ff',u.mem_read(ptr,8)) if ptr else None})
 def move_tick(self,yaw,scale):
  if not self.reload:self.anchor[:]=self.root.tick(yaw,self.get(self.g+0xa4,'f'),scale);return
  f=self.root;f.w(f.p+0xa4,m.n.pack('3f',*self.anchor));f.w(f.p+0xb4,m.n.pack('f',yaw));f.call(0x2b6db0,f.p)
  self.u.mem_write(self.p+0x18,f.r(f.p+0x18,48));self.u.mem_write(self.p+0xbc,m.n.pack('3f',1,1,1))
  self.seed_registers();self.u.reg_write(R.UC_ARM64_REG_X0,1);self.u.reg_write(R.UC_ARM64_REG_X1,self.b);self.u.reg_write(R.UC_ARM64_REG_X2,self.p)
  self.u.reg_write(R.UC_ARM64_REG_LR,self.b+0x1c30000)
  before=len(self.samples);self.execute(self.sub-self.b+a.S['subsdk0']['aim_dispatch'],0x1c30000)
  assert len(self.samples)==before+1,'reload consumer did not execute'
  self.anchor[:]=struct.unpack('<3f',self.u.mem_read(self.p+0xa4,12));self.moves+=1

rows=[]
for base,dt,scenario in itertools.product((0x7100000000,0x100000000),(.5,1.,3.),('stable','steer','busy','torn','manual')):
 s=Reload(base);m.prime(s,dt);s.reload=True;s.put(s.p+0x114,'I',0x01040600)
 entry=None;angle=None;max_error=0.;frames=math.ceil(80/dt)
 for k in range(frames):
  axes=(63,0) if scenario=='steer' and k*dt>=50 else (0,-63)
  rx=40 if scenario=='manual' and k*dt>=50 else 0
  s.gap=scenario if scenario in ('busy','torn') and 38<=k*dt<38+dt else None
  # Native exact reload-completion bridge is included without held aim.
  if k*dt>=65:s.put(s.p+0x114,'I',0x00010600)
  old=tuple(s.anchor);r=s.frame(axes=axes,rx=rx,anchor=s.anchor)
  phase=s.get(s.autostate,'I');tick=s.ticks[-1];delta=[s.anchor[i]-old[i] for i in (0,2)]
  sample=s.samples[-1]
  if phase==2 and entry is None:entry=k;angle=math.atan2(delta[0],delta[1])
  # Movement uses the PRE-input final-published view unless a freeze survived.
  ref=math.atan2(*sample['vector']) if sample['frozen'] else tick['camera_before']
  lx,ly=struct.unpack('<ii',s.u.mem_read(s.b+0xb2c7b0,8));mag=max(4096,math.hypot(lx,ly));factor=140*dt/mag
  expected=((math.sin(ref)*ly-math.cos(ref)*lx)*factor,(math.cos(ref)*ly+math.sin(ref)*lx)*factor)
  err=max(abs(x-y) for x,y in zip(delta,expected));max_error=max(max_error,err);assert err<.01,(base,dt,scenario,k,delta,expected)
  if entry is not None and scenario in ('stable','busy','torn'):
   assert abs(m.wrap(math.atan2(delta[0],delta[1])-angle))<2e-5
  if k*dt>=50 and scenario in ('steer','manual'):assert not sample['frozen']
 assert entry is not None
 rows.append(dict(base=hex(base),dt=dt,scenario=scenario,frames=frames,native_movement_calls=s.moves,max_native_delta_error=max_error,exact_ready_bridge=True))
 print('completed reload',hex(base),dt,scenario,flush=True)
out=dict(passed=True,cases=len(rows),frames=sum(x['frames'] for x in rows),rows=rows,baseline_manifest_sha256=a.SHA(a.MANIFEST_BYTES),source_sha256={n:m.sha(O/n) for n in ('auto-r5-candidate.S','movement-r5-input-candidate.S','auto-r5-loop-test.py','movement-r5-reload-test.py')},scope=['Actual unheld SUB gate/producer/move -> SDK helper -> native2B86A0; no replacement yaw/motion oracle','Camera original native collision/final publication returns each actual eye/target to next input','Freeze/reference selection follows actual consumer snapshot; steering/manual revert live; held aiming remains outside this policy','Explicit reload4/sub1 -> ownedready1/sub0 phase boundary'],limits=['Controlled reload state progression, not ammo/timing/upper-body asset playback in this combined fixture','Analytic camera collision planes; no original player capsule-world geometry'])
(O/'movement-r5-reload-results.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps({k:v for k,v in out.items() if k!='rows'},indent=2))
