"""Execute final four-module camera code against reviewed R3 geometry oracle.

No layout/build invocation and no shared source edits. Native camera/collision
math executes; analytic planes remain query fixtures, not shipped room meshes.
"""
from pathlib import Path
import importlib.util,json,hashlib,struct,math,sys
O=Path(__file__).parent
spec=importlib.util.spec_from_file_location('reviewed_camera_oracle',O/'camera-r3-simulation.py')
oracle=importlib.util.module_from_spec(spec);spec.loader.exec_module(oracle)
R=oracle.R
ORIGINS={'main':0x655850,'sdk':0x4E7960,'subsdk0':0x3418C8,'rtld':0x19A0}
CAP={'main':1968,'sdk':1696,'subsdk0':1848,'rtld':1632}
CODE={n:(O/f'integrated-{n}.bin').read_bytes() for n in ORIGINS}
SYMS={n:json.loads((O/f'integrated-{n}-symbols.json').read_text()) for n in ORIGINS}
HASHES={n:hashlib.sha256(v).hexdigest() for n,v in CODE.items()}
LAYOUT=json.loads((O/'layout.json').read_text())
EXPECTED={'main':1864,'sdk':1696,'subsdk0':1836,'rtld':1628}
assert {n:len(v) for n,v in CODE.items()}==EXPECTED
for n in ORIGINS:assert len(CODE[n])==LAYOUT[n]['bytes'] and len(CODE[n])<=CAP[n]
source_names=['shared-main.S','camera-p3.S','pitch-mainbridge.S','bridges-main.S','gyro-main.S','reload-main.S',
 'gyro-sdk.S','input-sdk.S','pitch-sdk.S','rtld-resolver-sdk.S','aim-subsdk.S','moving-aim.S','follow-subsdk.S',
 'orbit-rtld.S','layer-rtld.S','follow-rtld-bridge.S','build_layout.py']
SOURCE_HASHES={n:hashlib.sha256((O/n).read_bytes()).hexdigest() for n in source_names}

class Integrated(oracle.Sim):
 def __init__(self,planes=(),base=0x7100000000,rtld_base=0x7000000000,rtld_mode='present'):
  self.module_entries={};self.resolver_checks=[];self.rtld=rtld_base;self.rtld_mode=rtld_mode
  super().__init__('r3_full',planes,base)
  self.symbols=SYMS['main'];self.variant='integrated_fourmodule'
  self.u.mem_map(self.rtld,0x10000);self.u.mem_write(self.rtld,(O/'rtld-r3-flat.bin').read_bytes())
  for name,mb in [('main',base),('sdk',self.sdk),('subsdk0',self.sub),('rtld',self.rtld)]:
   self.u.mem_write(mb+ORIGINS[name],bytes(CAP[name]));self.u.mem_write(mb+ORIGINS[name],CODE[name])
  for pc,label in ((0x260A9C,'input_hook'),(0x19CCC,'camera_hook'),(0x19CE0,'camera_r3_postcollision'),(0x25FB78,'gyro_poll')):
   self.u.mem_write(base+pc,oracle.old.build.branch(pc,self.symbols[label],pc!=0x260A9C))
  self.put(base+0xB24CE0,'Q',0 if rtld_mode=='null-anchor' else self.rtld+0x15D4)
  self.put(base+0xB2C7E8,'Q',0)
  if rtld_mode=='unpatched':self.put(self.rtld+0x19A0,'I',0)
  if rtld_mode=='foreign-signature':self.put(self.rtld+0x19A0,'I',0xDEADBEEF)
  self.resolve_rtld()
 def import_call(self,u,pc,size,data):
  if hasattr(self,'symbols'):
   entries=[('main_camera',self.b+SYMS['main']['camera_hook']),('main_postcollision',self.b+SYMS['main']['camera_r3_postcollision']),
    ('sdk_input',self.sdk+SYMS['sdk']['sdk_input']),('sdk_pitch',self.sdk+SYMS['sdk']['pitch_sdk']),
    ('sdk_rtld_resolver',self.sdk+SYMS['sdk']['sdk_rtld_resolve']),('subsdk_follow',self.sub+SYMS['subsdk0']['follow_camera']),
    ('rtld_orbit',self.rtld+SYMS['rtld']['orbit_r3_standalone']),('rtld_follow_bridge',self.rtld+SYMS['rtld']['rtld_follow_bridge'])]
   for name,addr in entries:
    if pc==addr:self.module_entries[name]=self.module_entries.get(name,0)+1
   # Original input poll and gyro sampler are API doubles for this camera scope.
   # Main gyro_poll_return and SDK RTLD resolver themselves execute unmodified.
   if pc==self.b+0x25F680:self.api_return(integer=0x12345678);return
   if pc==self.sdk+0x4E7960:self.api_return(integer=0);return
  return super().import_call(u,pc,size,data)
 def resolve_rtld(self):
  self.seed_registers();before=self.u.reg_read(R.UC_ARM64_REG_X19)
  self.execute(0x25FB78,0x25FB7C)
  assert self.u.reg_read(R.UC_ARM64_REG_X0)==0x12345678
  assert self.u.reg_read(R.UC_ARM64_REG_X19)==before
  got=self.get(self.b+0xB2C7E8,'Q')
  expected=self.rtld+SYMS['rtld']['orbit_r3_standalone'] if self.rtld_mode=='present' else 0
  assert got==expected,(hex(got),hex(expected))
  self.resolver_checks.append({'mode':self.rtld_mode,'cached':hex(got),'native_main_poll_return_preserved':True})

class MissingOracle(oracle.Sim):
 def __init__(self,planes,base):
  super().__init__('r3_full',planes,base)
  self.pose_pc=self.symbols['camera_orbit_framing'];self.original=bytes(self.u.mem_read(self.b+self.pose_pc,4))
  self.u.mem_write(self.b+self.pose_pc,oracle.old.build.branch(self.pose_pc,self.symbols['camera_pose_done']))
 def restore(self):
  self.u.mem_write(self.b+self.pose_pc,self.original)
  # Unicorn can retain translated blocks after a host-side instruction rewrite.
  # This change is an oracle-only availability toggle, never a payload mutation.
  self.u.ctl_flush_tb()

def compare(a,b,label):
 for name in ('published_eye','published_target','matrix','offset','player_yaw','held_base_yaw','held_pitch','cast_count','hit_count'):
  assert a[name]==b[name],(label,name,a[name],b[name])
 return max(abs(a['yaw_error_deg']),abs(b['yaw_error_deg']))

def params(name,k):
 normal=oracle.unit((0,1,.4)) if name.startswith('up_slope') else oracle.unit((.4,1,0)) if name=='side_slope_look_up' else (0,1,0)
 if name=='changing_base_normal_walk':normal=oracle.unit((.3*math.sin(k*.047),1,.4*math.sin(k*.061)))
 warmup=40 if name.endswith('look_up') else 10
 return dict(rx=0 if k<warmup else 40,ry=63 if name.endswith('look_up') and k<30 else 0,
  axes=(0,63) if name.endswith('walk') else (0,0),normal=normal,
  anchor=(k*12.,0,k*8.) if name=='changing_base_normal_walk' else (k*12.,0,0) if name=='back_wall_walk' else (0,0,0),init=k==0)

def run():
 result={'passed':False,'status':'running','module_sha256':HASHES}
 (O/'camera-r3-fourmodule-results.json').write_text(json.dumps(result)+'\n')
 scenarios=[('open',()),('back_wall',(((0,0,1),-700),)),('oblique_wall',((oracle.unit((.6,0,.8)),-700),)),
  ('up_slope',((oracle.unit((0,1,.4)),0),)),('up_slope_look_up',((oracle.unit((0,1,.4)),0),)),
  ('side_slope_look_up',((oracle.unit((.4,1,0)),0),)),('changing_base_normal_walk',()),('back_wall_walk',(((0,0,1),-700),))]
 bases=[(0x7100000000,0x7000000000),(0x100000000,0x180000000)]
 rows=[];gate_rows=[];missing=[];count=0
 for base,rtld in bases:
  for name,planes in scenarios:
   a=Integrated(planes,base,rtld);b=oracle.Sim('r3_full',planes,base);maximum=0;hitframes=0
   for k in range(120):
    p=params(name,k);ra=a.frame(**p);rb=b.frame(**p);maximum=max(maximum,compare(ra,rb,(base,name,k)));hitframes+=ra['hit_count']>0;count+=1
   for entry in ('main_camera','main_postcollision','sdk_input','sdk_pitch','sdk_rtld_resolver','subsdk_follow','rtld_orbit','rtld_follow_bridge'):
    assert a.module_entries.get(entry,0)>0,(entry,a.module_entries)
   rows.append({'main_base':hex(base),'rtld_base':hex(rtld),'scenario':name,'frames':120,'bit_identical':True,'max_yaw_error_deg':maximum,'hit_frames':hitframes,'entries':a.module_entries,'resolver':a.resolver_checks})
  # Common camera rejection must preserve the reviewed native fallback outputs.
  for gate in ('aim-held','menu','stop','nonchase','main-state','move6','player-stop','lock-busy','init-frame','stale-input'):
   a=Integrated((),base,rtld);b=oracle.Sim('r3_full',(),base)
   for k in range(4):compare(a.frame(init=k==0),b.frame(init=k==0),(gate,'warm',k));count+=1
   held=0
   for s in (a,b):
    if gate=='aim-held':held=16
    elif gate=='menu':s.put(s.g+0x1A8,'I',1<<31)
    elif gate=='stop':s.put(s.g+0x1A8,'I',1<<28)
    elif gate=='nonchase':s.put(s.b+0x113176C,'B',0x11)
    elif gate=='main-state':s.put(s.p+0x114,'H',1)
    elif gate=='move6':s.put(s.p+0x114,'H',0x600)
    elif gate=='player-stop':s.put(s.p+0x544,'I',2)
    elif gate=='lock-busy':s.put(s.state,'I',1)
    elif gate=='init-frame':s.put(s.q+0x222,'B',1)
    elif gate=='stale-input':s.input=lambda **kw:None
   for k in range(12):compare(a.frame(held=held,rx=40),b.frame(held=held,rx=40),(base,gate,k));count+=1
   assert bytes(a.u.mem_read(a.pitch_state,8))==bytes(b.u.mem_read(b.pitch_state,8))
   gate_rows.append({'main_base':hex(base),'gate':gate,'paired_frames':16,'bit_identical':True,'p2valid':a.get(a.state+4,'I'),'pitchvalid':a.get(a.pitch_state+4,'I'),'followvalid':a.get(a.follow_state+12,'I')})
  for mode in ('null-anchor','unpatched','foreign-signature'):
   a=Integrated((((0,0,1),-700),),base,rtld,mode);b=MissingOracle((((0,0,1),-700),),base)
   for k in range(20):compare(a.frame(rx=40 if k>3 else 0,init=k==0),b.frame(rx=40 if k>3 else 0,init=k==0),(mode,k));count+=1
   assert not a.module_entries.get('rtld_orbit') and not a.module_entries.get('rtld_follow_bridge') and a.get(a.b+0xB2C7E8,'Q')==0
   # A formerly unavailable patch may be resolved on the next actual poll.
   a.put(a.b+0xB24CE0,'Q',rtld+0x15D4);a.put(rtld+0x19A0,'I',struct.unpack_from('<I',CODE['rtld'])[0]);a.rtld_mode='present'
   a.resolve_rtld();b.restore()
   for k in range(12):compare(a.frame(rx=30),b.frame(rx=30),(mode,'recovered',k));count+=1
   assert a.module_entries.get('rtld_orbit',0)>0
   missing.append({'main_base':hex(base),'mode':mode,'absent_frames':20,'recovery_frames':12,'no_absent_indirect_call':True,'bit_identical_to_skip_orbit_follow_oracle':True,'resolver':a.resolver_checks})
 for n,h in HASHES.items():assert hashlib.sha256((O/f'integrated-{n}.bin').read_bytes()).hexdigest()==h,'module changed during run'
 for n,h in SOURCE_HASHES.items():assert hashlib.sha256((O/n).read_bytes()).hexdigest()==h,'source changed during run'
 result={'passed':True,'module_sha256':HASHES,'module_bytes':EXPECTED,'source_sha256':SOURCE_HASHES,'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
  'paired_frames':count,'actual_and_oracle_frame_calls':count*2,'two_aslr_layouts':[[hex(x),hex(y)] for x,y in bases],
  'geometry_comparisons':rows,'gate_comparisons':gate_rows,'missing_rtld':missing,
  'native_paths':['main17F40','main18520','main18990','main10940','main19CE0..19E10','actual four module caves','main gyro_poll_return and SDK RTLD resolver'],
  'limits':['Planes replace C4A0; C870/8330 return no hit. These are synthetic geometry fixtures, not actual rooms or mesh safety proof.',
   'Original input poll25F680 and SDK gyro sampler are controlled API doubles; HID/IPC is not simulated. Main poll calls actual SDK RTLD resolver; cached SDK/subSDK pointers are fixture setup.',
   'RTLD permanent GOT anchor is installed by fixture from separately verified native loader evidence, not by running OS startup in this test.',
   'QFPS output is copied to G by harness; no complete game outer dispatcher, renderer, thread scheduler or device execution.',
   'Absent RTLD intentionally skips orbit/follow; pin/pitch wrapper and native collision still execute. This is a safe fallback check, not permission to deploy an incomplete bundle.']}
 (O/'camera-r3-fourmodule-results.json').write_text(json.dumps(result,indent=2)+'\n')
 print(json.dumps({k:v for k,v in result.items() if k not in ('source_sha256','geometry_comparisons','gate_comparisons','missing_rtld')},indent=2))
if __name__=='__main__':run()
