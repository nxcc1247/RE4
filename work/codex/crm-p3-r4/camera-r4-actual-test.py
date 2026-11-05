"""Read actual R4 IPS32 artifacts; no build/layout invocation or shared writes."""
from pathlib import Path
import importlib.util,json,hashlib,struct,math
O=Path(__file__).parent;BUNDLE=Path(r'D:\RE4\mods\crm-p3-r4')
sp=importlib.util.spec_from_file_location('publish_oracle',O/'camera-r4-publish-test.py')
p=importlib.util.module_from_spec(sp);sp.loader.exec_module(p);R=p.R
from unicorn import UC_HOOK_MEM_READ
aq=importlib.util.spec_from_file_location('reviewed_auto',O/'camera-r4-auto-test.py')
review=importlib.util.module_from_spec(aq);aq.loader.exec_module(review)
# Independent contiguous candidates provide a numerical oracle for scattered
# relocated payload execution. This assembles fixtures only, never root layout.
review.p.PUBCODE,_=review.p.assemble([(O/'camera-r4-final-publish-clearance.S').read_text()],review.p.PUBLISH,{'crm_gate':review.p.full.SYMS['main']['crm_gate']})
SHA=lambda b:hashlib.sha256(b).hexdigest()
MANIFEST_BYTES=(BUNDLE/'manifest.json').read_bytes()
MANIFEST=json.loads(MANIFEST_BYTES.decode('utf-8-sig'))
M={m['name']:m for m in MANIFEST['modules']}
S={n:json.loads((O/f'integrated-{n}-symbols.json').read_text(encoding='utf-8-sig')) for n in M}
ISLANDS=json.loads((O/'r4-islands.json').read_text());S['islands']=ISLANDS['symbols']
SOURCE={n:SHA((O/n).read_bytes()) for n in MANIFEST['assembly_sha256']}
assert SOURCE==MANIFEST['assembly_sha256']
assert ISLANDS['source_files']['camera-r4-auto.S']==SOURCE['camera-r4-auto.S']
PATCH={n:(BUNDLE/m['patch_file']).read_bytes() for n,m in M.items()}
for n,data in PATCH.items():assert SHA(data)==M[n]['patch_sha256']

def records(data):
 assert data[:5]==b'IPS32';k=5;out=[]
 while data[k:k+4]!=b'EEOF':
  offset=int.from_bytes(data[k:k+4],'big')-0x100;size=int.from_bytes(data[k+4:k+6],'big');k+=6
  if size:payload=data[k:k+size];k+=size
  else:
   count=int.from_bytes(data[k:k+2],'big');payload=data[k+2:k+3]*count;k+=3
  assert offset>=0 and payload;out.append((offset,payload))
 assert k+4==len(data)
 return out
RECORDS={n:records(v) for n,v in PATCH.items()}

class Actual(p.Rendered):
 def __init__(self,planes=(),base=0x7100000000,rtld_base=0x7000000000,missing=None):
  # Reuse mapped original modules and geometric fixtures; clear ALL previous
  # helper caves before applying actual four IPS payloads, including islands.
  self.actual_entries={};self.missing=missing;self.want_sprint=False
  super().__init__('r3',planes,base,rtld_base)
  self.symbols=S['main'];self.actual_ready=True;self.autostate=base+0xB2CC80
  modules={'main':base,'sdk':self.sdk,'subsdk0':self.sub,'rtld':self.rtld}
  for n,mb in modules.items():
   self.u.mem_write(mb+p.full.ORIGINS[n],bytes(p.full.CAP[n]))
   for offset,data in RECORDS[n]:self.u.mem_write(mb+offset,data)
   code=bytes(self.u.mem_read(mb+int(M[n]['code_start'],0),int(M[n]['code_end'],0)-int(M[n]['code_start'],0)))
   assert SHA(code)==M[n]['code_sha256']
  self.u.mem_write(base+0xB2C740,bytes(0x570))
  self.put(base+0xB2C7A0,'Q',self.sdk+0x4E7960);self.put(base+0xB2C7A8,'Q',self.sub+S['subsdk0']['aim_dispatch'])
  self.put(base+0xB24CE0,'Q',0 if missing=='null-anchor' else self.rtld+0x15D4)
  if missing=='unpatched':self.put(self.rtld+0x19A0,'I',0)
  if missing=='foreign-signature':self.put(self.rtld+0x19A0,'I',0x33525443)
  self.rawslot=base+0x1B50000;self.rawdesc=base+0x1B50100
  self.put(self.rawslot,'Q',self.rawdesc)
  self.resolve_actual()
 def memory_write(self,uc,access,address,size,value,data):
  if self.b+0xB2C740<=address and address+size<=self.b+0xB2CCB0:return
  return super().memory_write(uc,access,address,size,value,data)
 def execute(self,start,stop):
  self.stop_pc=self.b+stop;self.recording=True
  try:self.u.emu_start(self.b+start,self.stop_pc,count=100000)
  finally:self.recording=False
  assert self.u.reg_read(R.UC_ARM64_REG_PC)==self.stop_pc
  assert self.u.reg_read(R.UC_ARM64_REG_SP)==self.stack
 def import_call(self,u,pc,size,data):
  if getattr(self,'actual_ready',False):
   points={'input':self.b+S['islands']['sdk_input'],'auto_reference':self.b+S['islands']['camera_r4_auto_reference'],
    'auto_orbit':self.b+S['islands']['camera_r4_auto_orbit'],'final_publish':self.b+S['islands']['camera_r4_final_publish'],
    'camera':self.b+S['main']['camera_hook'],'postcollision':self.b+S['main']['camera_r3_postcollision'],
    'pitch':self.sdk+S['sdk']['pitch_sdk'],'follow_bridge':self.b+S['main']['rtld_follow_bridge'],
    'follow':self.sub+S['subsdk0']['follow_camera'],'orbit':self.rtld+S['rtld']['orbit_r3_standalone'],
    'resolver':self.sdk+S['sdk']['sdk_rtld_resolve'],'wrap':self.b+S['islands']['crm_wrap']}
   for name,addr in points.items():
    if pc==addr:self.actual_entries[name]=self.actual_entries.get(name,0)+1
  return super().import_call(u,pc,size,data)
 def resolve_actual(self):
  self.seed_registers();self.execute(0x25FB78,0x25FB7C)
  assert self.u.reg_read(R.UC_ARM64_REG_X0)==0x12345678
  ptr=self.get(self.b+0xB2C7E8,'Q')
  assert ptr==(0 if self.missing else self.rtld+S['rtld']['orbit_r3_standalone'])
 def input(self,axes=(0,0),held=0,rx=0,mode=0,ry=0,invert=False):
  self.u.mem_write(self.mid,struct.pack('<ii',*axes))
  self.put(self.mid+8,'b',rx);self.put(self.mid+9,'b',ry)
  self.put(self.pad+0x18,'Q',held);self.put(self.pad+0x10,'Q',64 if self.want_sprint else 0)
  self.put(self.mid+0x10,'I',0);self.put(self.mid+0x14,'I',(1<<15) if self.want_sprint else 0)
  self.put(self.pad+8,'b',rx);self.put(self.pad+0xC0,'b',rx);self.put(self.pad+9,'b',ry);self.put(self.pad+0xC1,'b',ry)
  self.put(self.save,'I',0x80000000 if invert else 0);self.put(self.b+0x11C7D68,'I',mode)
  # Supplied HID descriptor snapshot, before native optional left/right swap.
  # Execute actual260164 and full actual input continuation/normalizer. The
  # upstream HID/IPC owner publication is covered by root's separate test.
  raw=[round(max(-63,min(63,v))*32767/63) for v in axes]
  self.put(self.b+0xB2CC10,'Q',self.rawdesc)
  self.u.mem_write(self.b+0xB2CC18,struct.pack('<ii',*raw))
  self.seed_registers();self.u.reg_write(R.UC_ARM64_REG_X19,self.mid)
  self.u.reg_write(R.UC_ARM64_REG_X26,self.rawslot);self.u.reg_write(R.UC_ARM64_REG_X21,self.b+0x11C7D68)
  self.execute(0x260164,0x260168)
  self.seed_registers();self.u.reg_write(R.UC_ARM64_REG_X8,held)
  self.u.reg_write(R.UC_ARM64_REG_X19,self.mid);self.u.reg_write(R.UC_ARM64_REG_X24,self.pad)
  kept={i:self.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in (18,19,24,29)}
  d={i:self.u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}')) for i in range(8,16)}
  self.execute(0x260A9C,0x260AA0)
  assert {i:self.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in kept}==kept
  assert {i:self.u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}')) for i in d}==d
  assert self.u.reg_read(R.UC_ARM64_REG_FPCR)==0 and self.u.reg_read(R.UC_ARM64_REG_FPSR)==3
  assert self.u.reg_read(R.UC_ARM64_REG_X8)==self.get(self.pad+0x18,'Q')
  return self.get(self.p+0xB4,'f'),self.get(self.pad+0x18,'Q')

def prime(s,dt=1.):
 for k in range(4):s.frame(init=k==0)
 s.put(s.p+0xB4,'f',p.oracle.angle(s.rendered_history[-1]['rendered_yaw']-math.pi))
 s.put(s.g+0xA4,'f',dt)

def compare(actual,expected,label):
 for field in ('published_eye','published_target','rendered_eye','rendered_target','matrix','offset','player_yaw','held_base_yaw','held_pitch'):
  assert actual[field]==expected[field],(label,field,actual[field],expected[field])

def head_matrix(s,yaw):
 s.put(s.p+0xB4,'f',yaw);s.native_base(yaw,(0,1,0))
 co,si=math.cos(yaw),math.sin(yaw);h=s.head_bind
 m=[co,0,si,co*h[0]+si*h[2],0,1,0,h[1],-si,0,co,-si*h[0]+co*h[2]]
 m=p.oracle.vec(struct.pack('<12f',*m));s.u.mem_write(s.bones+4*0x1F0+0x18,struct.pack('<12f',*m))
 return p.oracle.transform(m,(0,85,30))

def publish_direct(s,point,original=False):
 s.u.mem_write(s.ctrl+0x280,struct.pack('<8f',*point))
 if original:s.put(s.filter+0xF8,'I',s.get(s.filter+0xF8,'I')|1)
 s.seed_registers();s.u.reg_write(R.UC_ARM64_REG_X0,s.filter);s.u.reg_write(R.UC_ARM64_REG_X1,s.ctrl+0x280)
 s.u.reg_write(R.UC_ARM64_REG_LR,s.b+0x12044)
 g={i:s.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in range(18,30)}
 d={i:s.u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}')) for i in range(8,16)}
 s.stop_pc=s.b+0x12044;s.u.emu_start(s.b+(0x138B0 if original else 0x12040),s.stop_pc,count=100000)
 assert s.u.reg_read(R.UC_ARM64_REG_SP)==s.stack
 assert {i:s.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in g}==g
 assert {i:s.u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}')) for i in d}==d
 return p.oracle.vec(s.u.mem_read(s.filter+0x100,32))

def run():
 scenes=[('open',(),(0,1,0)),('wall700',(((0,0,1),-700),),(0,1,0)),('wall300',(((0,0,1),-300),),(0,1,0)),
  ('oblique700',((p.oracle.unit((.6,0,.8)),-700),),(0,1,0)),('corner800',(((0,0,1),-800),((1,0,0),-800)),(0,1,0)),
  ('corner300',(((0,0,1),-300),((1,0,0),-300)),(0,1,0)),('slope_wall',(((0,0,1),-700),(p.oracle.unit((0,1,.4)),0)),p.oracle.unit((0,1,.4)))]
 rows=[];autos=[];missing=[];gates=[];heads=[];snapshots=[]
 for base,rtld in ((0x7100000000,0x7000000000),(0x100000000,0x180000000)):
  for name,planes,normal in scenes:
   for rx in (-63,63):
    s=Actual(planes,base,rtld);oracle=review.p.Rendered('r4',planes,base,rtld);frames=[]
    for k in range(245):
     kw=dict(rx=rx if k>=5 else 0,normal=normal,init=k==0);r=s.frame(**kw);e=oracle.frame(**kw)
     compare(r,e,(name,rx,k));frames.append(r)
    err=max(abs(v['final_error_deg']) for v in frames[20:]);assert err<.001,(name,rx,err)
    ratios=[p.oracle.angle(v['rendered_yaw']-u['rendered_yaw'])/p.oracle.angle(v['published_yaw']-u['published_yaw']) for u,v in zip(frames[20:],frames[21:])]
    assert min(ratios)>.9999 and max(ratios)<1.0001
    rows.append({'base':hex(base),'scenario':name,'rx':rx,'frames':245,'bit_identical_reviewed_candidate':True,'max_final_yaw_lag_deg':err,'min_speed_ratio':min(ratios),'max_speed_ratio':max(ratios),'actual_entries':s.actual_entries})
  for dt in (1.,.5):
   for name,planes,normal in (scenes[0],scenes[1],scenes[4]):
    s=Actual(planes,base,rtld);oracle=review.Auto(planes,base);prime(s,dt);review.prime(oracle,dt)
    s.want_sprint=True;oracle.want_sprint=True;first=None;direction=None;anchor=[0.,0.,0.]
    for k in range(int(180/dt)):
     r=s.frame(axes=(0,-63),anchor=anchor)
     compare(r,oracle.frame(axes=(0,-63),anchor=anchor),('auto',base,dt,name,k))
     if s.get(s.autostate,'I')==2:
      if first is None:first=k+1;direction=r['player_yaw']
      assert abs(p.oracle.angle(r['player_yaw']-direction))<2e-5
     anchor[0]+=math.sin(r['player_yaw'])*60*dt;anchor[2]+=math.cos(r['player_yaw'])*60*dt
    assert first is not None and first*dt==75,(base,name,dt,first,s.actual_entries)
    err=abs(p.oracle.angle(s.rendered_history[-1]['rendered_yaw']-direction));assert err<.002
    s.frame(axes=(0,-63),rx=40);assert s.get(s.autostate,'I')==0
    autos.append({'base':hex(base),'scenario':name,'dt':dt,'frames':int(180/dt),'bit_identical_reviewed_candidate':True,'activation_seconds':first*dt/30,'world_heading_stable':True,'final_behind_error_deg':math.degrees(err),'manual_override_clears':True,'actual_entries':s.actual_entries})
  for mode in ('null-anchor','unpatched','foreign-signature'):
   s=Actual((),base,rtld,mode)
   for k in range(30):s.frame(rx=30 if k>3 else 0,init=k==0)
   assert not s.actual_entries.get('orbit') and not s.actual_entries.get('follow')
   assert s.get(s.b+0xB2C7E8,'Q')==0
   missing.append({'base':hex(base),'mode':mode,'frames':30,'no_rtld_call':True,'finite_native_fallback':True})
  for gate in ('aim','menu','stop','nonchase','player-stop','lock-busy','init','left-neutral','sprint-release','right-y'):
   s=Actual((),base,rtld);prime(s);s.want_sprint=True
   for k in range(80):s.frame(axes=(0,-63))
   assert s.get(s.autostate,'I')==2;kwargs={'axes':(0,-63)}
   if gate=='aim':kwargs['held']=16
   elif gate=='menu':s.put(s.g+0x1A8,'I',1<<31)
   elif gate=='stop':s.put(s.g+0x1A8,'I',1<<28)
   elif gate=='nonchase':s.put(s.ctrl+0x54,'B',0x11)
   elif gate=='player-stop':s.put(s.p+0x544,'I',2)
   elif gate=='lock-busy':s.put(s.state,'I',1)
   elif gate=='init':s.put(s.q+0x222,'B',1)
   elif gate=='left-neutral':kwargs['axes']=(0,0)
   elif gate=='sprint-release':s.want_sprint=False;kwargs['axes']=(0,0)
   elif gate=='right-y':kwargs['ry']=40
   s.frame(**kwargs);assert s.get(s.autostate,'I')==0,(gate,s.get(s.autostate,'I'))
   gates.append({'base':hex(base),'gate':gate,'actual_phase_reset':True})
  for field in (0x14C,0x154,0x158,0x160):
   s=Actual((),base,rtld);prime(s);s.want_sprint=True
   s.put(s.autostate,'I',2);s.put(s.autostate+8,'Q',s.p);s.put(s.autostate+0x18,'I',1)
   target=s.g+field;original=s.get(target,'f');reads=[0]
   def change_on_second(u,access,address,size,value,data):
    if address==target and size==4:
     reads[0]+=1
     if reads[0]==2:s.put(target,'f',original+.125)
   hook=s.u.hook_add(UC_HOOK_MEM_READ,change_on_second)
   try:s.input(axes=(0,-63))
   finally:s.u.hook_del(hook)
   assert reads[0]>=2 and s.get(s.autostate,'I')==0 and s.get(s.autostate+0x18,'I')==0
   assert s.get(s.state+4,'I')==1 and s.get(s.state+8,'Q')==s.p
   snapshots.append({'base':hex(base),'coordinate':hex(field),'reads':reads[0],'auto_phase_and_eligible_cleared':True,'pin_valid_and_owner_preserved':True})
  # Original native head-clearance Eye output is the safety oracle. Only the
  # actual IPS12040 wrapper may translate Target to retain the incoming vector.
  a=Actual((),base,rtld);b=Actual((),base,rtld);prime(a);prime(b)
  for radius in (0.,50.,100.,200.,229.,231.,400.):
   maxerr=0;maxyaw=0;hits=0
   for degrees in range(-180,180,5):
    y=math.radians(degrees);h=head_matrix(a,y);head_matrix(b,y)
    eye=(h[0]+radius,h[1],h[2]);view=y+.7
    point=(*eye,eye[0]+1000*math.sin(view),eye[1]+300,eye[2]+1000*math.cos(view),-.125,45.)
    original=publish_direct(a,point,True);out=publish_direct(b,point)
    inp=p.oracle.vec(struct.pack('<8f',*point))
    assert out[:3]==original[:3] and out[6:]==original[6:]==inp[6:]
    dv=p.oracle.sub(out[3:6],out[:3]);wanted=p.oracle.sub(inp[3:6],inp[:3])
    err=max(abs(x-y) for x,y in zip(dv,wanted));assert err<.001
    ye=abs(p.oracle.angle(p.oracle.yaw(out[:3],out[3:6])-p.oracle.yaw(inp[:3],inp[3:6])))
    assert ye<2e-6;maxerr=max(maxerr,err);maxyaw=max(maxyaw,ye)
    if b.get(b.filter+0x12C,'B'):
     hits+=1;assert bytes(b.u.mem_read(b.filter+0x100,32))==bytes(b.u.mem_read(b.filter+0x130,32))
   heads.append({'base':hex(base),'distance':radius,'yaw_cases':72,'native_body_hits':hits,'native_eye_bit_identical':True,'max_view_component_error':maxerr,'max_yaw_error_deg':math.degrees(maxyaw),'history_synchronized':True,'ABI_preserved':True})
 for n in M:assert SHA((BUNDLE/M[n]['patch_file']).read_bytes())==M[n]['patch_sha256']
 for n,h in SOURCE.items():assert SHA((O/n).read_bytes())==h
 result={'passed':True,'manifest_sha256':SHA(MANIFEST_BYTES),'module_patch_sha256':{n:M[n]['patch_sha256'] for n in M},
  'module_code_sha256':{n:M[n]['code_sha256'] for n in M},'module_code_bytes':{n:int(M[n]['code_end'],0)-int(M[n]['code_start'],0) for n in M},
  'source_sha256':SOURCE,'islands_sha256':SHA((O/'r4-islands.json').read_bytes()),'script_sha256':SHA(Path(__file__).read_bytes()),
  'manual_frames':sum(v['frames'] for v in rows),'auto_frames':sum(v['frames'] for v in autos),'head_yaw_cases':sum(v['yaw_cases'] for v in heads),'manual_cases':rows,'auto_cases':autos,'missing_rtld':missing,'reset_cases':gates,'head_cases':heads,'snapshot_race_cases':snapshots,
  'limits':['Actual supplied IPS32 records over original native modules, including all scattered code islands; no layout/build call.',
   'Native17F40/18520/18990/10940/19CE0/13770/138B0/19F60 execute;12214 and FDB0 publication use witnessed32B field-copy fixtures.',
   'Physical snapshot260164 and actual input4096 normalizer execute; upstream HID/IPC capture is supplied descriptor evidence, covered separately by root tests.',
   'Analytic walls/slopes and real rest-head fixture; no real room meshes, live animation, OS scheduler or hardware proof.',
   'Original11F80 pre12000 height-clearance is not executed. HUD/reticle outside this camera chain is independently reviewed.']}
 (O/'camera-r4-actual-results.json').write_text(json.dumps(result,indent=2)+'\n')
 print(json.dumps({k:v for k,v in result.items() if k not in ('source_sha256','manual_cases','auto_cases','missing_rtld','reset_cases','head_cases','snapshot_race_cases')},indent=2))
if __name__=='__main__':run()
