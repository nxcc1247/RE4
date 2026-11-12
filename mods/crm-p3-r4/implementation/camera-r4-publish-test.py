"""R3/R4 comparison through native final camera filtering and publication."""
from pathlib import Path
import json,math,struct,hashlib,importlib.util,sys
O=Path(__file__).parent;R3=O.parent/'crm-p3-r3';sys.path.insert(0,str(O))
sp=importlib.util.spec_from_file_location('read_only_loader',O/'camera-r4-oracle-loader.py');ld=importlib.util.module_from_spec(sp);sp.loader.exec_module(ld)
full=ld.load();oracle=full.oracle;R=full.R
from asm_util import assemble
PUBLISH=0x1C10000
PUBCODE,PUBSYMS=assemble([(O/'camera-r4-final-publish.S').read_text()],PUBLISH,{'crm_gate':full.SYMS['main']['crm_gate']})
FOLLOW,FOLLOWSYMS=assemble([(O/'camera-r4-follow.S').read_text()],full.SYMS['subsdk0']['follow_camera'])
assert len(PUBCODE)==80
assert len(FOLLOW)+full.SYMS['subsdk0']['follow_camera']<=0x342000

class Rendered(full.Integrated):
 def __init__(self,variant='r3',planes=(),base=0x7100000000,rtld_base=0x7000000000):
  super().__init__(planes,base,rtld_base)
  self.render_variant=variant;self.ctrl=base+0x1131718;self.filter=base+0x1131F50
  self.put(base+0xB25E70,'Q',self.filter);self.put(base+0xB25E30,'Q',self.ctrl)
  self.put(self.filter+0xFC,'f',.8);self.put(self.filter+0xF8,'I',1)
  self.put(self.ctrl+0x2A0,'f',0);self.final_counts={};self.rendered_history=[]
  self.bones=base+0x1B40000;self.put(self.p+9,'B',0x20);self.put(self.p+0x108,'Q',self.bones)
  self.head_bind=(-0.0000433424,1650.0000305,-23.3999978)
  if variant in ('bypass','r4'):
   self.u.mem_write(base+PUBLISH,PUBCODE)
   self.u.mem_write(base+0x12040,oracle.old.build.branch(0x12040,PUBLISH,True))
  if variant=='r4':self.u.mem_write(self.sub+full.SYMS['subsdk0']['follow_camera'],FOLLOW)
 def import_call(self,u,pc,size,data):
  if hasattr(self,'final_counts'):
   for offset in (0x13770,0x138B0,0x19F60,0x654080):
    if pc==self.b+offset:self.final_counts[hex(offset)]=self.final_counts.get(hex(offset),0)+1
   if pc==self.b+0x654080:
    self.api_return(fp=math.pow(self.sf(R.UC_ARM64_REG_S0),self.sf(R.UC_ARM64_REG_S1)));return
  return super().import_call(u,pc,size,data)
 def frame(self,**kwargs):
  r=super().frame(**kwargs)
  # Real pl00 rest-world bone4 translation. Native2B4F90 remains executable;
  # animation is not modeled here, and the head matrix follows solved root yaw.
  yaw=self.get(self.p+0xB4,'f');c,s=math.cos(yaw),math.sin(yaw);a=kwargs.get('anchor',(0,0,0));h=self.head_bind
  hm=[c,0,s,a[0]+c*h[0]+s*h[2],0,1,0,a[1]+h[1],-s,0,c,a[2]-s*h[0]+c*h[2]]
  self.u.mem_write(self.bones+4*0x1F0+0x18,struct.pack('<12f',*hm))
  # Native12214..3C copies this exact eight-float point into CamCtrl+58.
  self.u.mem_write(self.ctrl+0x58,bytes(self.u.mem_read(self.q+0xA4,32)))
  self.seed_registers();self.u.reg_write(R.UC_ARM64_REG_X19,self.ctrl)
  self.stop_pc=self.b+0x1207C
  try:self.u.emu_start(self.b+0x12000,self.stop_pc,count=100000)
  except Exception as e:raise AssertionError(('native publish fault',hex(self.u.reg_read(R.UC_ARM64_REG_PC)),hex(self.u.reg_read(R.UC_ARM64_REG_LR)),self.final_counts,{i:hex(self.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}'))) for i in range(11)})) from e
  assert self.u.reg_read(R.UC_ARM64_REG_PC)==self.stop_pc
  assert self.u.reg_read(R.UC_ARM64_REG_SP)==self.stack
  point=oracle.vec(self.u.mem_read(self.ctrl+0x12C,32));eye=point[:3];target=point[3:6]
  assert all(math.isfinite(x) for x in point)
  # NativeFDB0/FE10 copies CAMERA to G; copy only these witnessed fields here.
  self.u.mem_write(self.g+0x14C,struct.pack('<8f',*point))
  r.update(rendered_eye=eye,rendered_target=target,rendered_yaw=oracle.yaw(eye,target),
   final_error_deg=math.degrees(oracle.angle(oracle.yaw(eye,target)-r['published_yaw'])),
   follow_lag=math.hypot(self.get(self.follow_state+0x20,'f')-kwargs.get('anchor',(0,0,0))[0],self.get(self.follow_state+0x24,'f')-kwargs.get('anchor',(0,0,0))[2]))
  self.rendered_history.append(r);return r

def run():
 scenarios=[('open',(),(0,1,0)),('wall700',(((0,0,1),-700),),(0,1,0)),
  ('wall300',(((0,0,1),-300),),(0,1,0)),('wall_oblique',((oracle.unit((.6,0,.8)),-700),),(0,1,0)),
  ('corner800',(((0,0,1),-800),((1,0,0),-800)),(0,1,0)),
  ('corner300',(((0,0,1),-300),((1,0,0),-300)),(0,1,0)),
  ('slope_wall',(((0,0,1),-700),(oracle.unit((0,1,.4)),0)),oracle.unit((0,1,.4)))]
 rows=[]
 for variant in ('r3','bypass','r4'):
  for name,planes,normal in scenarios:
   for rx in (-63,63):
    s=Rendered(variant,planes);frames=[]
    for k in range(245):frames.append(s.frame(rx=0 if k<5 else rx,normal=normal,init=k==0))
    f=frames[20:];steps=[math.degrees(oracle.angle(b['rendered_yaw']-a['rendered_yaw'])) for a,b in zip(f,f[1:])]
    requested=[math.degrees(oracle.angle(b['published_yaw']-a['published_yaw'])) for a,b in zip(f,f[1:])]
    ratio=[a/b for a,b in zip(steps,requested) if abs(b)>.01]
    assert ratio
    if variant!='r3':assert max(abs(x['final_error_deg']) for x in f)<.001,(variant,name,rx)
    rows.append({'variant':variant,'scenario':name,'rx':rx,'frames':len(frames),'minimum_speed_ratio':min(ratio),'maximum_speed_ratio':max(ratio),
     'max_final_yaw_lag_deg':max(abs(x['final_error_deg']) for x in f),'native_final_calls':s.final_counts,'frames_data':frames})
 motions=[]
 for variant in ('r3','bypass','r4'):
  for heading in (0,math.pi/2,math.pi,3*math.pi/2):
   s=Rendered(variant);frames=[]
   for k in range(100):
    distance=max(0,k-10)*60
    # Four world headings; anchors represent explicit solved player positions.
    anchor=(math.sin(heading)*distance,0,math.cos(heading)*distance)
    frames.append(s.frame(anchor=anchor,axes=(0,-63) if k>=10 else(0,0),init=k==0))
   f=frames[50:]
   # Pivot lag is measured against unfiltered QFPS target, not camera distance.
   lag=[math.hypot(v['rendered_target'][0]-v['desired_target'][0],v['rendered_target'][2]-v['desired_target'][2]) for v in f]
   motions.append({'variant':variant,'world_heading':heading,'steady_outer_filter_lag':max(lag),'steady_private_follow_lag':max(v['follow_lag'] for v in f),
    'sum_follow_and_outer_upper_bound':max(lag)+max(v['follow_lag'] for v in f),'native_final_calls':s.final_counts})
 gates=[]
 for gate in ('aim','menu','move6','nonchase','missing-pin','foreign-pin-owner','missing-rtld'):
  a=Rendered('r3');b=Rendered('r4')
  for k in range(4):a.frame(init=k==0);b.frame(init=k==0)
  held=16 if gate=='aim' else 0
  for s in (a,b):
   if gate=='menu':s.put(s.g+0x1A8,'I',1<<31)
   elif gate=='move6':s.put(s.p+0x114,'H',0x600)
   elif gate=='nonchase':s.put(s.ctrl+0x54,'B',0x11)
   elif gate=='missing-rtld':s.put(s.b+0xB2C7E8,'Q',0)
   # Private valid/owner cases set immediately before final wrapper, below.
  for k in range(6):
   if gate=='missing-pin':
    for s in (a,b):s.put(s.state+4,'I',0)
   if gate=='foreign-pin-owner':
    for s in (a,b):s.put(s.state+8,'Q',s.p+0x100)
   # Menu/aim/alternate mode use the same native pipeline. Warm positions remain
   # static so pre-existing private follow differences do not pollute fallback.
   ra=a.frame(held=held,rx=40);rb=b.frame(held=held,rx=40)
   if gate in ('aim','menu','move6','nonchase','missing-rtld'):
    assert ra['rendered_eye']==rb['rendered_eye'] and ra['rendered_target']==rb['rendered_target'],gate
  gates.append({'gate':gate,'frames':6,'native_fallback_checked':gate in ('aim','menu','move6','nonchase','missing-rtld')})
 result={'passed':True,'sweep_cases':len(rows),'sweep_frames':sum(r['frames'] for r in rows),'motion_cases':motions,'gate_cases':gates,
  'publish_wrapper_bytes':len(PUBCODE),'follow_bytes':len(FOLLOW),'follow_growth':len(FOLLOW)-(len(full.CODE['subsdk0'])-(full.SYMS['subsdk0']['follow_camera']-full.ORIGINS['subsdk0'])),
  'module_baseline_sha256':full.HASHES,'source_sha256':{n:hashlib.sha256((O/n).read_bytes()).hexdigest() for n in ('camera-r4-final-publish.S','camera-r4-follow.S','camera-r4-oracle-loader.py','camera-r4-publish-test.py')},
  'rows':rows,'limitations':['Analytic wall/slope/corner halfspaces replace lower geometry queries. No actual room mesh or hardware proof.',
   'Native17F40/18520/18990/10940/19CE0 and now13770/138B0/19F60 execute. Native12214 copy and FDB0 CAMERA publication are field-copy witnesses in harness.',
   'GOT B25E70 correctly points at separate1131F50 filter, unlike earlier QFPS-only fixture. powf PLT654080 is symbol-proven.',
   'Original11F80 height-clearance query before12000 is not executed. Native transition timer in13770 uses ordinary zero baseline; transition timer behavior requires separate guard tests.',
   'Root owns any automatic-yaw policy; these candidates never generate player-facing auto-pan.']}
 (O/'camera-r4-publish-results.json').write_text(json.dumps(result,indent=2)+'\n')
 print(json.dumps({k:v for k,v in result.items() if k not in ('rows','source_sha256')},indent=2))
 print(json.dumps([{k:v for k,v in r.items() if k not in ('frames_data','native_final_calls')} for r in rows],indent=2))
if __name__=='__main__':run()
