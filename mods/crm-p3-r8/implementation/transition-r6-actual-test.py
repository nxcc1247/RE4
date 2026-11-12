"""Execute actual four R5 IPS payloads/islands. No private candidate code writes.
Read-only build/artifacts; owned evidence outputs only.
"""
from pathlib import Path
import importlib.util,struct,math,json,hashlib,inspect,textwrap
O=Path(__file__).parent;B=Path(r'D:\RE4\mods\crm-p3-r8')
sp=importlib.util.spec_from_file_location('r5_native_oracle',O.parent/'crm-p3-r5/camera-r5-transition-native-test.py');n=importlib.util.module_from_spec(sp);sp.loader.exec_module(n)
a,t,R=n.a,n.t,n.R
SHA=lambda b:hashlib.sha256(b).hexdigest()
MB=(B/'manifest.json').read_bytes();MAN=json.loads(MB.decode('utf-8-sig'))
assert MAN['id']=='RE4-CRM-P3R8' and MAN['title_id']=='010099A00BC1E000'
M={m['name']:m for m in MAN['modules']};SYM={k:json.loads((O/f'integrated-{k}-symbols.json').read_text()) for k in M}
IB=(O/'r4-islands.json').read_bytes();IS=json.loads(IB);S=IS['symbols']
PATCH={k:(B/v['patch_file']).read_bytes() for k,v in M.items()};REC={k:a.records(v) for k,v in PATCH.items()}
for k,v in PATCH.items():assert SHA(v)==M[k]['patch_sha256']
for k,v in MAN['assembly_sha256'].items():assert SHA((O/k).read_bytes())==v,k
for k,v in IS['source_files'].items():assert SHA((O/k).read_bytes())==v,k
class Actual(a.Actual):
 native_init=t.Sim.native_init
 native_prefix=t.Sim.native_prefix
 reset=n.Full.reset
 def __init__(self,planes=(),base=0x7100000000,rtld_base=0x7000000000,missing=None):
  self.r5active=False
  super().__init__(planes,base,rtld_base)
  # Remove previous fixture/R4 executable changes before applying every actual
  # R5 record. No candidate transition helper is written anywhere in this class.
  original=t.a.p.oracle.flat
  self.u.mem_write(base,original[:0x656000])
  modules={'main':base,'sdk':self.sdk,'subsdk0':self.sub,'rtld':self.rtld}
  for k,mb in modules.items():
   self.u.mem_write(mb+a.p.full.ORIGINS[k],bytes(a.p.full.CAP[k]))
   for off,payload in REC[k]:self.u.mem_write(mb+off,payload)
   code=bytes(self.u.mem_read(mb+int(M[k]['code_start'],0),int(M[k]['code_end'],0)-int(M[k]['code_start'],0)))
   assert SHA(code)==M[k]['code_sha256']
  self.u.mem_write(base+0x1C20000,bytes(0x10000))
  self.u.mem_write(base+0xB2C740,bytes(int(MAN['state']['end_exclusive'],0)-0xB2C740));self.put(base+0xB2C7A0,'Q',self.sdk+0x4E7960)
  self.put(base+0xB2C7A8,'Q',self.sub+SYM['subsdk0']['aim_dispatch'])
  self.put(base+0xB24CE0,'Q',0 if missing=='null-anchor' else self.rtld+0x15D4)
  if missing=='unpatched':self.put(self.rtld+0x19A0,'I',0)
  if missing=='foreign-signature':self.put(self.rtld+0x19A0,'I',0x35525443)
  self.trace=[];self.nativeprefix=False;self.fullstack=None;self.transition=base+0xB2CC40;self.fix=True
  self.r5entries={};self.r5active=True;self.missing=missing;self.symbols=SYM['main']
  self.put(self.g+0x28,'B',3);self.put(self.g+0x5020,'I',0x101)
  # Reproduce the NSO data-pointer relocation and the current native input type.
  # The older camera fixture never read this word during its partial input call.
  input_type=struct.unpack_from('<Q',original,0xB27160)[0]
  self.put(base+0xB27160,'Q',base+input_type);self.put(base+input_type,'I',2)
  self.put(self.b+0xB27D00,'Q',self.save+0xA00);self.put(self.save+0xA00,'f',.2)
  self.u.ctl_flush_tb()
  self.seed_registers();self.execute(0x25FB78,0x25FB7C)
  assert self.get(base+0xB2C7E8,'Q')==(0 if missing else self.rtld+SYM['rtld']['orbit_r3_standalone'])
  self.native_init()
 def input(self,axes=(0,0),held=0,rx=0,mode=0,ry=0,invert=False):
  # This transition fixture supplies controller samples; the dedicated right
  # stick suite runs the full native HID producers. Supply the right descriptor
  # value as well as the left snapshot seeded by the inherited R4 fixture.
  if getattr(self,'r5active',False):
   raw_right=tuple(round(max(-63,min(63,v))*32767/63) for v in (rx,ry))
   self.u.mem_write(self.b+0xB2CCD0,struct.pack('<ii',*raw_right))
  return super().input(axes,held,rx,mode,ry,invert)
 def import_call(self,u,pc,size,data):
  if getattr(self,'full_vault_stack',False) and pc==self.b+0x18520:
   # The actual nested 19B20 uses its own native stack, not the synthesized
   # outer-frame address of the older partial-camera rig. Execute original code.
   assert u.reg_read(R.UC_ARM64_REG_X0)==self.q
   assert u.reg_read(R.UC_ARM64_REG_X1)==self.stack-16-0x1c0+0x28
   return
  if getattr(self,'r5active',False):
   assert not self.b+0x1C20000<=pc<self.b+0x1C30000,('private code reached',hex(pc))
   for label in ('camera_r5_observe','camera_r5_restore','camera_r5_align','camera_r5_ease','camera_r5_classify','camera_r5_input_observe','camera_r5_native_reset','camera_r5_prepare','camera_r5_publish_observe','camera_r5_room_commit'):
    if pc==self.b+S[label]:self.r5entries[label]=self.r5entries.get(label,0)+1
   off=pc-self.b
   if off in (0x19870,0x19A80,0x19B20,0x317630,0x33CB00,0x13770,0x138B0):self.trace.append(hex(off))
   if self.nativeprefix:
    if off in (0x331A30,0x338A50):self.api_return(integer=0);return
    if off==0x317630:return
  return super().import_call(u,pc,size,data)
 def memory_write(self,uc,access,address,size,value,data):
  if self.b+0xB2CCC0<=address and address+size<=self.b+0xB2CF60:return
  if hasattr(self,'q') and address==self.q+0x222 and size==1:return
  return super().memory_write(uc,access,address,size,value,data)
 def call(self,label,args=(),fp=None):
  self.seed_registers()
  for i,v in enumerate(args):self.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),v)
  if fp is not None:self.u.reg_write(R.UC_ARM64_REG_S0,t.bits(fp))
  self.u.reg_write(R.UC_ARM64_REG_LR,self.b+0x1C1FFF0);self.stop_pc=self.b+0x1C1FFF0
  regs={i:self.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in range(18,30)}
  ds={i:self.u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}')) for i in range(8,16)}
  self.u.emu_start(self.b+S[label],self.stop_pc,count=100000)
  assert self.u.reg_read(R.UC_ARM64_REG_SP)==self.stack
  assert {i:self.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in regs}==regs
  assert {i:self.u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}')) for i in ds}==ds
  return self.u.reg_read(R.UC_ARM64_REG_X0)
 def observe(self,action):return self.call('camera_r5_observe',(action,self.p,self.get(self.g+0x5020,'I'),self.transition))
 def restore(self):return self.call('camera_r5_restore',(self.transition,self.state,self.pitch_state,self.get(self.state+0x1C,'I'),0))
 def classify(self,free=False):return self.call('camera_r5_classify',(self.p if free else 0,self.g,self.p))
# Reuse native geometry/order code only. Remove the candidate-only observer
# injection: actual input continuation now contains the real BL under its lock.
source=textwrap.dedent(inspect.getsource(n.Full.frame))
lo=source.index(" if self.fix and action!='free':")
hi=source.index(' self.native_base(',lo)
source=source[:lo]+source[hi:]
source=source.replace(" self.execute(0x19CCC,0x19CD0)",""" saved={i:self.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in range(18,30)}
 dsave={i:self.u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}')) for i in range(8,16)}
 self.execute(0x19CCC,0x19CD0)
 assert {i:self.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in saved}==saved
 assert {i:self.u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}')) for i in dsave}==dsave""")
scope={'a':a,'R':R,'struct':struct,'math':math,'S':S};exec(source,scope);Actual.frame=scope['frame']
def prime(s):
 for k in range(4):s.frame()
def run():
 rows=[];races=[];hooks=[];gates=[];missing=[];interleavings=[];busy=[]
 for base,rtld in ((0x7100000000,0x7000000000),(0x100000000,0x180000000)):
  for planes,name in (((),'open'),((((0,0,1),-300),),'wall300'),((((0,0,1),-700),((1,0,0),-700)),'corner')):
   for action in ('menu','item','interaction','no-menu-frame','no-menu-busy','aim','vault'):
    s=Actual(planes,base,rtld);before=n.warm(s)
    if action=='aim':
     s.put(s.p+0xB4,'f',-.8)
     for k in range(8):latest=s.frame(action='aim')
     s.frame(action='lower');expected=latest
    else:
     expected=before
     if action not in ('no-menu-frame','no-menu-busy'):
      for k in range(3):s.frame(action=action)
     if action=='vault':
      s.seed_registers();s.u.reg_write(R.UC_ARM64_REG_X19,s.p);s.stop_pc=s.b+0x30EE1C;s.u.emu_start(s.b+0x30EE18,s.stop_pc,count=10)
      assert s.get(s.p+0x114,'I')==0
     s.put(s.g+0x1A8,'I',0);s.put(s.g+0x5090,'I',0);s.put(s.g+0x5094,'I',0)
     if action=='no-menu-busy':s.put(s.state,'I',1)
     s.reset()
     if action=='no-menu-busy':assert s.get(s.state,'I')==1;s.put(s.state,'I',0)
    frames=[s.frame() for _ in range(24 if action=='aim' else 16)]
    yawerr=abs(a.p.oracle.angle(frames[0]['yaw']-expected['yaw']));pitcherr=abs(frames[0]['pitch']-expected['pitch'])
    if action=='aim':
     # R6 begins a smooth rear orbit from the last aimed point, then returns
     # to the saved standing pitch. First frame moves a little by design.
     assert yawerr<.02 and pitcherr<.025,(name,frames[0],expected)
     assert abs(a.p.oracle.angle(frames[-1]['yaw']-s.get(s.p+0xb4,'f')))<.02
     assert abs(frames[-1]['held_pitch']-before['held_pitch'])<1e-6
    else:
     assert yawerr<.002 and pitcherr<.002,(name,action,frames[0],expected)
    assert all(f['lock']==0 for f in frames) and frames[-1]['flags']&16==0
    if action!='aim':assert abs(frames[-1]['held_pitch']-before['held_pitch'])<1e-6
    rows.append({'base':hex(base),'scene':name,'action':action,'first_yaw_error_deg':math.degrees(yawerr),'first_pitch_error_deg':math.degrees(pitcherr),'held_pitch_before':before['held_pitch'],'held_pitch_after':frames[-1]['held_pitch'],'ease_expired':True,'entries':s.r5entries})
    print('actual passed',hex(base),name,action,flush=True)
  # Every existing native-reset hook and the shared room commit execute from
  # the real patched instruction, including same room/sameP/normal routine.
  for pc in (0x111D4,0x11320,0x11348,0x115F8,0x11D70):
   s=Actual(base=base,rtld_base=rtld);prime(s);s.put(s.g+0x28,'B',2);s.nativeprefix=True
   s.seed_registers();s.u.reg_write(R.UC_ARM64_REG_X0,s.q);s.u.reg_write(R.UC_ARM64_REG_LR,s.b+pc+4);s.stop_pc=s.b+pc+4
   s.u.emu_start(s.b+pc,s.stop_pc,count=100000)
   assert s.get(s.transition+0x10,'I')==0 and s.get(s.q+0x270,'Q')==0 and s.get(s.q+0x222,'B')==1
   assert s.r5entries.get('camera_r5_native_reset') and s.u.reg_read(R.UC_ARM64_REG_SP)==s.stack
   hooks.append({'base':hex(base),'actual_hook':hex(pc),'native_original_replayed':True})
  for room in (0x101,0x202):
   s=Actual(base=base,rtld_base=rtld);prime(s);s.put(s.g+0x30,'H',room);s.put(s.g+0x32,'B',2)
   s.seed_registers();s.u.reg_write(R.UC_ARM64_REG_X8,s.g);s.stop_pc=s.b+0x4E8B20
   s.u.emu_start(s.b+0x4E8B04,s.stop_pc,count=10000)
   assert s.get(s.g+0x5020,'I')==room+(2<<16) and s.get(s.transition+0x10,'I')==0 and s.get(s.transition+0x24,'I')==3
   assert s.u.reg_read(R.UC_ARM64_REG_X0)==1 and s.r5entries.get('camera_r5_room_commit')
   hooks.append({'base':hex(base),'actual_hook':'0x4e8b1c','room':hex(room),'sameP_normalRoutine_cleared':True})
  for mode in (0xA,0x11,5):
   s=Actual(base=base,rtld_base=rtld);prime(s);before=bytes(s.u.mem_read(s.transition+0x18,40))
   s.put(s.p+0x114,'I',0x07010C00);s.put(s.ctrl+0x54,'B',mode);s.input()
   assert s.get(s.transition+0x24,'I')==(1 if mode in (0xA,0x11) else 3)
   assert bytes(s.u.mem_read(s.transition+0x28,24))==before[16:]
   gates.append({'base':hex(base),'vault_camera':hex(mode),'snapshot_preserved':True,'hard_if_unknown':True})
  # Use actual island listing for all semantic snapshot/publish instructions.
  # Inserted trampoline/long-TBZ expansion words do not mutate state and are
  # separately root-decoded; injection covers each candidate semantic word.
  ls=IS['listing'];lo=S['camera_r5_publish_observe'];hi=S['camera_r5_publish_return']
  targets=[r['pc'] for r in ls if ((lo<=r['pc']<hi and r.get('file')=='camera-transition-wrappers.S') or (S['camera_r5_snapshot']<=r['pc']<S['camera_r5_snapshot_done'] and r.get('file')=='camera-transition-core.S')) and r.get('source') and r['source']!='<trampoline>']
  for aim in (False,True):
   s=Actual(base=base,rtld_base=rtld);prime(s);baseline=bytes(s.u.mem_read(s.transition,64));executed=0
   if aim:
    s.put(s.p+0x114,'I',0x10600);s.put(s.pad+0x18,'Q',16);s.put(s.ctrl+0x54,'B',0x11)
    s.put(s.b+0x1265A28,'Q',s.b+0x31CC60);s.put(s.p+0x938,'Q',s.save+0x800);s.put(s.save+0x838,'Q',s.save+0x900)
   for pc in targets:
    s.u.mem_write(s.transition,baseline);s.put(s.state,'I',0);fired=[False]
    def inject(u,address,size,data):
     if address==s.b+pc and not fired[0]:
      fired[0]=True;s.put(s.transition+0x10,'I',0);s.put(s.transition+0xC,'I',s.get(s.transition+0xC,'I')+1);s.put(s.transition+0x24,'I',3)
    hook=s.u.hook_add(t.UC_HOOK_CODE,inject)
    try:s.call('camera_r5_publish_observe')
    finally:s.u.hook_del(hook)
    if fired[0]:executed+=1;assert s.get(s.transition+0x10,'I')&1==0,(aim,hex(pc))
    assert s.get(s.state,'I')==0
   races.append({'base':hex(base),'aim':aim,'reachable_injections':executed,'no_stale_HAVE':True})
  for mode in ('null-anchor','unpatched','foreign-signature'):
   s=Actual(base=base,rtld_base=rtld,missing=mode)
   for k in range(5):s.frame()
   assert s.get(s.b+0xB2C7E8,'Q')==0 and s.get(s.transition+0x10,'I')&1==0
   missing.append({'base':hex(base),'missing':mode,'native_fallback_no_pose_snapshot':True})
  commit_start=S['camera_r5_room_commit']
  commit_end=next(r['pc'] for r in IS['listing'] if r['pc']>commit_start and r.get('file')=='camera-transition-wrappers.S' and r['source']=='ret')
  commit_pcs=[r['pc'] for r in IS['listing'] if commit_start<r['pc']<=commit_end and r.get('file')=='camera-transition-wrappers.S']
  for aim in (False,True):
   for cut in commit_pcs:
    s=Actual(base=base,rtld_base=rtld);prime(s)
    if aim:
     s.put(s.p+0x114,'I',0x10600);s.put(s.pad+0x18,'Q',16);s.put(s.ctrl+0x54,'B',0x11)
     s.put(s.b+0x1265A28,'Q',s.b+0x31CC60);s.put(s.p+0x938,'Q',s.save+0x800);s.put(s.save+0x838,'Q',s.save+0x900)
    s.seed_registers();s.u.reg_write(R.UC_ARM64_REG_LR,s.b+0x1C1FFF0);s.stop_pc=s.b+cut
    s.u.emu_start(s.b+S['camera_r5_room_commit'],s.stop_pc,count=10000);ctx=s.u.context_save()
    s.call('camera_r5_publish_observe');middle=(s.get(s.transition+0x10,'I'),s.get(s.transition+0x24,'I'))
    s.u.context_restore(ctx);s.stop_pc=s.b+0x1C1FFF0;s.u.emu_start(s.b+cut,s.stop_pc,count=10000)
    assert s.get(s.transition+0x10,'I')==0 and s.get(s.transition+0x24,'I')==3
    s.observe(0);assert s.get(s.transition+0x10,'I')==0 and s.restore()==0
    interleavings.append({'base':hex(base),'aim':aim,'actual_commit_cut':hex(cut),'middle_flags_action':middle,'hard_completed_no_resume':True})
  # Execute the actual separate flags-exclusive path while another owner keeps
  # the P2 lock. CLREX is a test-only two-instruction disturbance, not helper code.
  il=[r for r in IS['listing'] if S['camera_r5_reset_busy']<=r['pc']<S['camera_r5_reset_return'] and r.get('file')=='camera-transition-wrappers.S']
  ld=next(r['pc'] for r in il if r.get('source','').startswith('ldaxr '));st=next(r['pc'] for r in il if r.get('source','').startswith('stxr '))
  for kind in ('success','foreign-owner','foreign-room','hard-action','no-have','exclusive-failure','commit-before-exclusive','commit-after-exclusive'):
   s=Actual(base=base,rtld_base=rtld);prime(s);s.put(s.ctrl+0x57,'B',0xA);s.put(s.state,'I',1)
   before=bytes(s.u.mem_read(s.transition+0x18,40))
   if kind=='foreign-owner':s.put(s.transition,'Q',s.p+0x100)
   if kind=='foreign-room':s.put(s.transition+8,'I',0x202)
   if kind=='hard-action':s.put(s.transition+0x24,'I',3)
   if kind=='no-have':s.put(s.transition+0x10,'I',0)
   s.u.mem_write(s.b+0x1C1FFE0,bytes(t.Ks(t.KS_ARCH_ARM64,t.KS_MODE_LITTLE_ENDIAN).asm('clrex;ret')[0]));fired=[False]
   def inject(u,pc,size,data):
    target=st if kind=='exclusive-failure' else ld if kind=='commit-before-exclusive' else st+4
    if kind not in ('exclusive-failure','commit-before-exclusive','commit-after-exclusive') or pc!=s.b+target or fired[0]:return
    fired[0]=True
    if kind=='exclusive-failure':
     s.exclusive_saved_lr=u.reg_read(R.UC_ARM64_REG_LR);u.reg_write(R.UC_ARM64_REG_LR,pc);u.reg_write(R.UC_ARM64_REG_PC,s.b+0x1C1FFE0)
    else:
     s.put(s.transition+0xC,'I',s.get(s.transition+0xC,'I')+1);s.put(s.transition+0x24,'I',3);s.put(s.transition+0x10,'I',0)
   def restore_lr(u,pc,size,data):
    if kind=='exclusive-failure' and fired[0] and pc==s.b+st+4 and hasattr(s,'exclusive_saved_lr'):
     u.reg_write(R.UC_ARM64_REG_LR,s.exclusive_saved_lr);del s.exclusive_saved_lr
   h=s.u.hook_add(t.UC_HOOK_CODE,inject);h2=s.u.hook_add(t.UC_HOOK_CODE,restore_lr);s.nativeprefix=True
   try:s.call('camera_r5_native_reset',(s.q,))
   finally:s.u.hook_del(h);s.u.hook_del(h2);s.nativeprefix=False
   assert s.get(s.state,'I')==1 and bytes(s.u.mem_read(s.transition+0x28,24))==before[16:]
   pending=bool(s.get(s.transition+0x10,'I')&4);assert pending==(kind=='success'),(kind,pending)
   if kind.startswith('commit') or kind=='exclusive-failure':assert fired[0]
   busy.append({'base':hex(base),'kind':kind,'pending':pending,'other_P2_lock_preserved':True,'pose_unchanged':True})
 result={'passed':True,'manifest_sha256':SHA(MB),'module_patch_sha256':{k:SHA(v) for k,v in PATCH.items()},'module_code_sha256':{k:v['code_sha256'] for k,v in M.items()},'island_map_sha256':SHA(IB),'source_sha256':MAN['assembly_sha256'],'runner_sha256':SHA(Path(__file__).read_bytes()),'native_cases':rows,'new_hook_cases':hooks,'vault_gates':gates,'race_cases':races,'commit_internal_interleavings':interleavings,'busy_exclusive_cases':busy,'missing_rtld':missing,'limits':['All executed helper bytes are actual four IPS records; emulator private candidate region is zero and any execution there asserts. The exclusive-failure test adds only a CLREX/RET disturbance in the test return area.','Original geometry/query/environment fixtures match independent native candidate test. Analytic room planes are not actual rooms or hardware.','Hard-reset races inject exact private-state commit writes at executable instruction boundaries; commit-internal tests pause/resume real helper instructions. Neither is a live OS scheduler or exhaustive ARM weak-memory proof.','Mode11 polymorphic pose producer is not executed; its classification/snapshot retention is tested while native final transition stages are separately preserved.']}
 (O/'transition-r6-actual-results.json').write_text(json.dumps(result,indent=2)+'\n')
 print(json.dumps({k:v for k,v in result.items() if k in ('passed','manifest_sha256','module_patch_sha256','runner_sha256','island_map_sha256','race_cases')},indent=2))
if __name__=='__main__':run()
