"""R4 reproduction and R5 candidates in a closed native movement/camera loop.

No yaw oracle is fed back: actual input consumes prior final-published G camera,
actual original root FCV consumes solved body yaw, then native camera/collision
and final publication consume that resulting position. Room queries use planes.
"""
from pathlib import Path
import importlib.util,inspect,json,math,struct,sys,hashlib,textwrap
O=Path(__file__).parent;R4=O.parent/'crm-p3-r4';R3=O.parent/'crm-p3-r3'
sys.path[:0]=[str(O),str(R4),r'D:\RE4\work\codex\pydeps']
def module(name,path):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
a=module('r5_actual_camera',R4/'camera-r4-actual-test.py');R=a.R
n=module('r5_native_assets',R3/'anim-r3-native-fixture.py')
from unicorn import UC_HOOK_MEM_READ
wrap=a.p.oracle.angle
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
AS=json.loads((O/'auto-r5-candidate.S.symbols.json').read_text())
IS=json.loads((O/'movement-r5-input-candidate.S.symbols.json').read_text())

class Root(n.Fixture):
 def __init__(self):
  super().__init__()
  # Actual main islands include the native per-frame analog-rate hook.
  for off,data in a.RECORDS['main']:self.w(off,data)
  self.w(0x113b398,n.pack('Q',self.p));self.w(self.p+0x114,b'\x00\x03\x03\x00')
  self.w(self.p+0x304,n.pack('f',1));self.call(0x2b7080,self.p,self.p+0x228,self.clip(0x15),0,0,5,0,s0=0)
 def _extern(self,u,pc,size,data):
  if pc==0x6542a0:
   u.reg_write(n.UC_ARM64_REG_S0,n.bits(math.acos(max(-1,min(1,n.fs(u.reg_read(n.UC_ARM64_REG_S0)))))))
   u.reg_write(n.UC_ARM64_REG_PC,u.reg_read(n.UC_ARM64_REG_LR));return
  return super()._extern(u,pc,size,data)
 def tick(self,yaw,dt,scale):
  self.w(self.p+0xb4,n.pack('f',yaw));self.w(self.g+0xa4,n.pack('f',dt))
  self.w(0xb2cc38,n.pack('Q',self.p));self.w(0xb2cc30,n.pack('f',scale))
  self.call(0x2b6db0,self.p);self.call(0x2b6400,self.p)
  return [self.val(self.p+o,'f') for o in (0xa4,0xa8,0xac)]

# Preserve original function assertions but use real previous-held history,
# not the old camera fixture's forced RUN word on every frame.
src=textwrap.dedent(inspect.getsource(a.Actual.input))
src=src.replace("self.put(self.pad+0x10,'Q',64 if self.want_sprint else 0)","self.put(self.pad+0x10,'Q',self.previous_held)")
src=src.replace("self.put(self.mid+0x10,'I',0)","self.put(self.mid+0x10,'I',self.previous_raw_buttons)")
src=src.replace("self.put(self.mid+0x14,'I',(1<<15) if self.want_sprint else 0)","self.put(self.mid+0x14,'I',self.raw_button_pulse)")
ns={};exec(src,a.__dict__,ns);native_input=ns['input']

class Loop(a.Actual):
 def __init__(self,candidate=False,planes=(),base=0x7100000000):
  super().__init__(planes,base,0x7000000000 if base==0x7100000000 else 0x180000000)
  self.candidate=candidate;self.previous_held=0;self.root=Root();self.anchor=[0.,0.,0.]
  self.gap=None;self.ticks=[];self.sprint=False;self.native_turns=0
  self.previous_raw_buttons=0;self.raw_button_pulse=0;self.sprint_started=False
  self.put(self.p+0x114,'I',0x00030300)
  # Native run turn-speed variable remains source-bound to its actual data.
  flat=a.p.oracle.flat
  self.put(base+0xb27d88,'Q',base+struct.unpack_from('<Q',flat,0xb27d88)[0])
  for got in (0xb27178,0xb27180):self.put(base+got,'Q',base+struct.unpack_from('<Q',flat,got)[0])
  self.put(base+0xb25db0,'Q',base+0x127c800);self.put(base+0x127c800,'B',0)
  self.put(base+0xb27160,'Q',base+0xaff39c);self.put(base+0xaff39c,'I',2)
  if candidate:
   for name,off in [('auto-r5-candidate.S',0x1c40000),('movement-r5-input-candidate.S',0x1c41000)]:
    self.u.mem_write(base+off,(O/(name+'.bin')).read_bytes())
   for key,new in [('camera_r4_auto_reference',AS['camera_r4_auto_reference']),('camera_r4_auto_orbit',AS['camera_r4_auto_orbit']),('sdk_input',IS['sdk_input'])]:
    old=a.S['islands'][key];self.u.mem_write(base+old,a.p.oracle.old.build.branch(old,new))
 def input(self,axes=(0,0),held=0,rx=0,mode=0,ry=0,invert=False):
  # Supply original mapped direction bits as a native failure path would see.
  direction=(1 if axes[1]>12 else 2 if axes[1]<-12 else 0)|(4 if axes[0]>12 else 8 if axes[0]<-12 else 0)
  current=held|direction
  phase_before=self.get(self.autostate,'I');body_before=self.get(self.p+0xb4,'f')
  camera_before=a.p.oracle.yaw(a.p.oracle.vec(self.u.mem_read(self.g+0x14c,12)),a.p.oracle.vec(self.u.mem_read(self.g+0x158,12)))
  self.want_sprint=self.sprint
  self.raw_button_pulse=0x8000 if self.sprint and not self.sprint_started else 0
  self.sprint_started=self.sprint
  h=None;restore=None
  if self.gap=='busy':self.put(self.state,'I',1)
  if self.gap=='pin':self.put(self.state+4,'I',0)
  if self.gap=='torn':
   target=self.g+0x158;restore=self.get(target,'f');reads=[0]
   def torn(u,access,address,size,value,data):
    if address==target and size==4:
     reads[0]+=1
     if reads[0]==2:self.put(target,'f',restore+.125)
   h=self.u.hook_add(UC_HOOK_MEM_READ,torn)
  try:native_input(self,axes,held=current,rx=rx,mode=mode,ry=ry,invert=invert)
  finally:
   if h:self.u.hook_del(h);self.put(self.g+0x158,'f',restore)
   if self.gap=='busy':self.put(self.state,'I',0)
  self.previous_raw_buttons=self.raw_button_pulse
  # Full original edge/history bookkeeping, rather than fixture-invented prev.
  self.u.reg_write(R.UC_ARM64_REG_X21,self.b+0x11c7d68)
  self.stop_pc=self.b+0x260d70
  try:self.u.emu_start(self.b+0x260aa0,self.stop_pc,count=100000)
  except Exception as e:raise RuntimeError(('input continuation',hex(self.u.reg_read(R.UC_ARM64_REG_PC)-self.b),{i:hex(self.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}'))) for i in range(12)})) from e
  assert self.u.reg_read(R.UC_ARM64_REG_PC)==self.stop_pc
  assert self.u.reg_read(R.UC_ARM64_REG_SP)==self.stack+0x2c0
  self.u.reg_write(R.UC_ARM64_REG_SP,self.stack)
  output=self.get(self.pad+0x18,'Q');self.previous_held=output
  yaw=self.get(self.p+0xb4,'f');owner=self.get(self.b+0xb2cc38,'Q')
  scale=self.get(self.b+0xb2cc30,'f') if owner==self.p else 1.
  # The native root animation advances before the original run direction tail.
  old=tuple(self.anchor)
  if axes!=(0,0):self.anchor[:]=self.root.tick(yaw,self.get(self.g+0xa4,'f'),scale)
  self.u.mem_write(self.p+0xa4,struct.pack('<3f',*self.anchor))
  if output&64:
   self.seed_registers();self.u.reg_write(R.UC_ARM64_REG_X19,self.p);self.u.reg_write(R.UC_ARM64_REG_X8,output)
   self.execute(0x30dd8c,0x30ddfc);self.native_turns+=1
  self.ticks.append(dict(phase_before=phase_before,phase_after_input=self.get(self.autostate,'I'),camera_before=camera_before,left_angle=math.atan2(*axes),body_before=body_before,body_after=self.get(self.p+0xb4,'f'),scale=scale,held=output,gap=self.gap,delta=[x-y for x,y in zip(self.anchor,old)]))
  return self.get(self.p+0xb4,'f'),output

def prime(s,dt=1.):
 for k in range(4):s.frame(anchor=s.anchor,init=k==0)
 y=s.rendered_history[-1]['rendered_yaw'];s.put(s.p+0xb4,'f',wrap(y-math.pi));s.put(s.g+0xa4,'f',dt)
 s.sprint=True

def sequence(candidate,scenario,dt=1.,planes=(),base=0x7100000000):
 s=Loop(candidate,planes,base);prime(s,dt);rows=[];activated=None;heading=None;steer_error=None
 delay=30 if candidate else 75;turnat=int((delay+30)/dt);end=int((delay+100)/dt)
 for k in range(end):
  axes=(0,-63);s.gap=None;rx=0
  if scenario=='steer' and k>=turnat:axes=(63,0)
  if scenario=='manual' and k>=turnat:rx=40
  if scenario in ('busy','torn','pin') and k in (int((delay+8)/dt),int((delay+16)/dt),int((delay+24)/dt)):s.gap=scenario
  r=s.frame(axes=axes,rx=rx,anchor=s.anchor)
  phase=s.get(s.autostate,'I');tick=s.ticks[-1]
  if phase==2 and activated is None:activated=k+1;heading=tick['body_after']
  if k==turnat and scenario=='steer':
   desired=wrap(tick['camera_before']-tick['left_angle'])
   before_error=wrap(desired-tick['body_before'])
   x=math.log(2)*min(3.,max(0.,dt))
   gain=12*x/(12+6*x+x*x) if candidate else .25
   rate=.6 if candidate else .2
   step=max(-rate*dt,min(rate*dt,gain*before_error))
   steer_error=abs(wrap(tick['body_after']-wrap(tick['body_before']+step)))
  rows.append(dict(frame=k,phase=phase,**tick,rendered_yaw=r['rendered_yaw'],hit_count=r['hit_count']))
 assert activated is not None
 stable=[v for v in rows if v['frame']>=activated and v['frame']<turnat] if scenario in ('steer','manual') else [v for v in rows if v['frame']>=activated]
 maxdrift=max(abs(wrap(v['body_after']-heading)) for v in stable)
 if candidate:
  assert activated*dt==30,(scenario,dt,activated)
  if scenario in ('stable','busy','torn','pin'):assert maxdrift<2e-5,(scenario,maxdrift)
  if scenario=='steer':assert steer_error<2e-5 and rows[turnat]['phase_after_input']==0,(steer_error,rows[turnat])
  if scenario=='manual':assert rows[turnat]['phase_after_input']==0
 return dict(candidate=candidate,scenario=scenario,base=hex(base),dt=dt,frames=len(rows),activation_seconds=activated*dt/30,max_heading_drift_deg=math.degrees(maxdrift),first_steer_step_error_deg=math.degrees(steer_error) if steer_error is not None else None,final_camera_relative_body_degrees=math.degrees(wrap(rows[-1]['rendered_yaw']-rows[-1]['body_after'])),native_motion_calls=len(s.root.calls),native_run_turn_tails=s.native_turns,camera_native_counts=s.native_counts,rows=rows)

def run():
 rows=[]
 for candidate in (False,True):
  for scenario in ('stable','steer','busy','torn','pin','manual'):
   rows.append(sequence(candidate,scenario))
   print('completed',candidate,scenario,flush=True)
 result=dict(passed=True,baseline_manifest_sha256=a.SHA(a.MANIFEST_BYTES),source_sha256={n:sha(O/n) for n in ('auto-r5-candidate.S','movement-r5-input-candidate.S','auto-r5-loop-test.py')},cases=rows,
  limits=['Actual original camera/collision/final publication with analytic plane query and rest-head fixture; not real room geometry or device scheduling.', 'Native FCV root motion and run-turn tail run; full weapon/event state machine and original capsule-world collision are outside this loop. Native root fixture is a separate address space with exact yaw/scale/dt transfer, not a mathematical yaw oracle.'])
 (O/'auto-r5-loop-results.json').write_text(json.dumps(result,indent=2)+'\n')
 print(json.dumps({**{k:v for k,v in result.items() if k!='cases'},'cases':[{k:v for k,v in x.items() if k!='rows'} for x in rows]},indent=2))
if __name__=='__main__':run()
