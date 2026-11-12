"""Pause native helper between commit stores; run a whole publisher; resume.
Instruction interleaving fixture only, not a hardware/OS memory-model proof.
"""
from pathlib import Path
import importlib.util,json,hashlib
O=Path(__file__).parent
sp=importlib.util.spec_from_file_location('r5_fixedcore',O/'camera-r5-transition-test.py');m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m)
def run():
 rows=[]
 for base,rtld in ((0x7100000000,0x7000000000),(0x100000000,0x180000000)):
  for aim in (False,True):
   for cut in range(m.S['camera_r5_room_commit']+4,m.S['camera_r5_hard0'],4):
    s=m.Sim(base=base,rtld_base=rtld);m.prime(s);s.observe(0,token=0x101);s.snapshot()
    if aim:
     s.put(s.p+0x114,'I',0x10600);s.put(s.pad+0x18,'Q',16);s.put(s.ctrl+0x54,'B',0x11)
     s.put(s.b+0x1265A28,'Q',s.b+0x31CC60);s.put(s.p+0x938,'Q',s.save+0x800);s.put(s.save+0x838,'Q',s.save+0x900)
    s.seed_registers();s.u.reg_write(m.R.UC_ARM64_REG_LR,s.b+0x1C1FFF0);s.stop_pc=s.b+cut
    s.u.emu_start(s.b+m.S['camera_r5_room_commit'],s.stop_pc,count=1000)
    ctx=s.u.context_save();before={k:s.get(s.transition+off,'I') for k,off in [('flags',0x10),('gen',0xC),('action',0x24)]}
    s.call('camera_r5_publish_observe');middle={k:s.get(s.transition+off,'I') for k,off in [('flags',0x10),('gen',0xC),('action',0x24)]}
    s.u.context_restore(ctx);s.stop_pc=s.b+0x1C1FFF0;s.u.emu_start(s.b+cut,s.stop_pc,count=1000)
    assert s.get(s.transition+0x10,'I')==0 and s.get(s.transition+0x24,'I')==3
    s.observe(0,token=0x101);assert s.get(s.transition+0x10,'I')==0 and s.restore()==0
    rows.append({'base':hex(base),'aim':aim,'cut_before_instruction':hex(cut),'before_publish':before,'after_publish':middle,'after_complete_hard_flags_zero':True,'hard_to_free_did_not_resume':True})
  # Even externally corrupted/stale HAVE cannot convert HARD into PENDING.
  s=m.Sim(base=base,rtld_base=rtld);m.prime(s);s.put(s.transition+0x10,'I',31);s.put(s.transition+0x24,'I',3)
  generation=s.get(s.transition+0xC,'I');s.observe(0);assert s.get(s.transition+0x10,'I')==0 and s.get(s.transition+0xC,'I')==generation
  rows.append({'base':hex(base),'hard_with_stale_have_explicitly_cleared':True})
  for kind in ('success','foreign-owner','foreign-room','hard-action','no-have','exclusive-failure','commit-before-exclusive','commit-after-exclusive'):
   s=m.Sim(base=base,rtld_base=rtld);s.native_init();m.prime(s);s.observe(0,token=0x101);s.snapshot()
   s.put(s.ctrl+0x57,'B',0xA);s.put(s.state,'I',1)
   before=bytes(s.u.mem_read(s.transition+0x18,40))
   if kind=='foreign-owner':s.put(s.transition,'Q',s.p+0x100)
   if kind=='foreign-room':s.put(s.transition+8,'I',0x202)
   if kind=='hard-action':s.put(s.transition+0x24,'I',3)
   if kind=='no-have':s.put(s.transition+0x10,'I',0)
   # Force an actual CLREX immediately before the candidate's STXR for the
   # failed-exclusive case; code remains candidate bytes and STXR executes.
   from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
   ins=list(Cs(CS_ARCH_ARM64,CS_MODE_ARM).disasm(m.CODE[m.S['camera_r5_reset_busy']-m.ORIGIN:m.S['camera_r5_reset_return']-m.ORIGIN],m.S['camera_r5_reset_busy']))
   ld=next(i.address for i in ins if i.mnemonic=='ldaxr');st=next(i.address for i in ins if i.mnemonic=='stxr')
   clrex=bytes(m.Ks(m.KS_ARCH_ARM64,m.KS_MODE_LITTLE_ENDIAN).asm('clrex;ret')[0]);s.u.mem_write(s.b+0x1C1FFE0,clrex)
   fired=[False]
   def inject(u,pc,size,data):
    target=st if kind=='exclusive-failure' else ld if kind=='commit-before-exclusive' else st+4
    if kind not in ('exclusive-failure','commit-before-exclusive','commit-after-exclusive') or pc!=s.b+target or fired[0]:return
    fired[0]=True
    if kind=='exclusive-failure':
     # Route to CLREX without changing the saved outer caller LR. RET resumes
     # the STXR; restore outer LR at the next instruction using this callback.
     saved_lr=u.reg_read(m.R.UC_ARM64_REG_LR);s.exclusive_saved_lr=saved_lr
     u.reg_write(m.R.UC_ARM64_REG_LR,pc);u.reg_write(m.R.UC_ARM64_REG_PC,s.b+0x1C1FFE0)
    else:
     s.put(s.transition+0xC,'I',s.get(s.transition+0xC,'I')+1);s.put(s.transition+0x24,'I',3);s.put(s.transition+0x10,'I',0)
   def restore_lr(u,pc,size,data):
    if kind=='exclusive-failure' and fired[0] and pc==s.b+st+4 and hasattr(s,'exclusive_saved_lr'):
     u.reg_write(m.R.UC_ARM64_REG_LR,s.exclusive_saved_lr);del s.exclusive_saved_lr
   h=s.u.hook_add(m.UC_HOOK_CODE,inject);h2=s.u.hook_add(m.UC_HOOK_CODE,restore_lr)
   s.nativeprefix=True
   try:s.call('camera_r5_native_reset',(s.q,))
   except Exception as e:raise AssertionError((kind,hex(s.u.reg_read(m.R.UC_ARM64_REG_PC)),hex(s.u.reg_read(m.R.UC_ARM64_REG_LR)),[hex(s.u.reg_read(getattr(m.R,f'UC_ARM64_REG_X{i}'))) for i in range(12)])) from e
   finally:s.u.hook_del(h);s.u.hook_del(h2);s.nativeprefix=False
   assert s.get(s.state,'I')==1 and bytes(s.u.mem_read(s.transition+0x28,24))==before[16:]
   pending=bool(s.get(s.transition+0x10,'I')&4)
   assert pending==(kind=='success'),(kind,pending,s.get(s.transition+0x10,'I'))
   if kind.startswith('commit') or kind=='exclusive-failure':assert fired[0]
   rows.append({'base':hex(base),'busy_native_reset':kind,'pending':pending,'other_thread_P2_lock_preserved':True,'pose_unchanged':True})
 j={'passed':True,'cases':len(rows),'rows':rows,'core_wrapper_bytes':len(m.CODE),'source_sha256':{f:hashlib.sha256((O/f).read_bytes()).hexdigest() for f in ('camera-r5-transition-core.S','camera-r5-transition-wrappers.S')},'baseline_actual_bug':{'manifest_sha256':'7f48bc86a3feb4aabd75743ea15227875f063cba95d4169161e1cc03c1f35be1','patch_main_sha256':'7abb61aeb98e4b37fddcd1b11f26ac97522fe2a19768210eecc751663c17c229','actual_cut_pc':'0x350e38','observed_after_clear':[0,0],'observed_after_publisher':[1,0],'observed_after_commit':[1,3],'observed_after_FREE_flags':5,'observed_restore_result':1},'limits':['Baseline actual artifact observation was recorded before root rebuild; fixture states/PC trace are retained here, not falsely called a replay after artifacts change.','Current candidate is paused between each commit instruction; publisher runs and commit resumes using Unicorn contexts.','STLR final clear and DMB store-to-postcheck ordering are present in decoded candidate. Unicorn does not emulate every ARM weak-memory execution or live thread scheduling.']}
 (O/'camera-r5-transition-commit-race-results.json').write_text(json.dumps(j,indent=2)+'\n');print('passed',len(rows),'commit interleavings; bytes',len(m.CODE));print(j['source_sha256'])
if __name__=='__main__':run()
