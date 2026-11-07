"""Read-only frozen R2 gate differential and native reload->produce->move test.
The exhaustive differential loop itself runs in AArch64, avoiding millions of
host callbacks. Neither build_layout nor any integrated source is mutated.
"""
from pathlib import Path
import hashlib,importlib.util,itertools,json,struct,sys
O=Path(__file__).parent
spec=importlib.util.spec_from_file_location('reload_native_support',O/'reload-native-test.py')
n=importlib.util.module_from_spec(spec);spec.loader.exec_module(n)
Model=n.Model;R=n.R
from asm_util import assemble
layout=json.loads((O/'layout.json').read_text());assert all(v['remaining']>=0 for v in layout.values())
bins={name:(O/f'integrated-{name}.bin').read_bytes() for name in ('main','sdk','subsdk0')}
hashes={k:hashlib.sha256(v).hexdigest() for k,v in bins.items()}
ss=json.loads((O/'integrated-subsdk0-symbols.json').read_text())
sub_origin=0x3418c8

# Descriptor = state word, role byte, camera byte, reserved half, held64.
desc=bytearray()
for phase,sub,held,cam,role in itertools.product(range(256),range(256),(0,16),(0xa,0x11,0x10),(0,1,2)):
 desc+=struct.pack('<IBBHQ',0x600|(phase<<16)|(sub<<24),role,cam,0,held)
case_count=len(desc)//16
harness,_=assemble(['''
    stp x29, x30, [sp, #-16]!
    mov x28, xzr
reload_pair_loop:
    ldr w8, [x21]
    str w8, [x5]
    ldr x8, [x21, #8]
    str x8, [x6]
    ldrb w8, [x21, #5]
    strb w8, [x7]
    ldrb w22, [x21, #4]
    cmp w22, #0
    csel x19, x25, x23, eq
    csel x20, x26, x24, eq
    mov w0, w22
    blr x19
    mov x4, x0
    mov w0, w22
    blr x20
    cmp x0, x4
    b.ne reload_pair_fail
    add x28, x28, #1
    add x21, x21, #16
    cmp x21, x27
    b.ne reload_pair_loop
    mov x0, #-1
    b reload_pair_done
reload_pair_fail:
    mov x0, x28
reload_pair_done:
    ldp x29, x30, [sp], #16
    ret
'''],0)

def attach(m):
 m.sub=m.b+0x20000000;m.u.mem_map(m.sub,0x400000)
 m.u.mem_write(m.sub+sub_origin,bins['subsdk0'])
def root_call(m,label,role=1):
 m.u.reg_write(R.UC_ARM64_REG_X0,role)
 m.u.reg_write(R.UC_ARM64_REG_X1,m.b);m.u.reg_write(R.UC_ARM64_REG_X2,m.p)
 return m.call(m.sub-m.b+ss[label])

paired=0;critical=0;pipeline=[]
for base in (0x10000000,0x130000000):
 m=Model(base);attach(m)
 # Both gates are pure bounded GPR code: no native/import hooks are needed.
 m.u.hook_del(m.code_hook)
 data=base+0x4000000;hentry=base+0x1840000
 m.u.mem_map(data,(len(desc)+0xfff)&~0xfff);m.u.mem_write(data,bytes(desc))
 m.u.mem_write(hentry,harness)
 args={1:base,2:m.p,5:m.p+0x114,6:m.pad+0x18,7:base+0x113176c,
       21:data,23:m.entry+n.syms['reload_candidate_gate'],24:m.sub+ss['aim_gate'],
       25:m.entry+n.syms['reload_candidate_common'],26:m.sub+ss['aim_common'],27:data+len(desc)}
 for reg,value in args.items():m.u.reg_write(getattr(R,f'UC_ARM64_REG_X{reg}'),value)
 m.u.reg_write(R.UC_ARM64_REG_SP,m.stack);m.u.reg_write(R.UC_ARM64_REG_LR,m.stop)
 m.u.emu_start(hentry,m.stop,count=600000000)
 assert m.u.reg_read(R.UC_ARM64_REG_PC)==m.stop
 result=m.u.reg_read(R.UC_ARM64_REG_X0)
 assert result==0xffffffffffffffff,('predicate mismatch',hex(base),result,struct.unpack_from('<IBBHQ',desc,result*16))
 assert m.u.reg_read(R.UC_ARM64_REG_X28)==case_count
 paired+=case_count

 # Additional effects of root's paired 64-bit status masks vs scalar candidate.
 m.state(held=False)
 contexts=[(m.p+0x938,'Q',0),(m.wc+0x38,'Q',0),(base+0x113b398,'Q',m.p+0x1000),
           (base+0xb1ae08,'Q',0),(base+0x1265a28,'Q',base+0x31cc64)]
 for a in (m.g+0x1a8,m.g+0x5090,m.g+0x5094,m.g+0x5098,m.g+0x509c,m.p+0x544):
  contexts.extend((a,'I',1<<bit) for bit in range(32))
 contexts.extend((m.p+0x348,'I',bits) for bits in (0,1,0x3f800000,0x7f7fffff,0x7f800000,0x7fc00000,0x80000000,0xbf800000,0xff800000))
 contexts.extend((m.p+0x352,'H',v) for v in (0,0x100,0x200,0x300,0xffff))
 for a,f,bad in contexts:
  old=m.get(a,f);m.put(a,f,bad)
  for held,role in itertools.product((False,True),(0,1,2)):
   m.put(m.pad+0x18,'Q',16 if held else 0)
   expected=m.gate(role,producer=role==0,abi=True)
   actual=root_call(m,'aim_common' if role==0 else 'aim_gate',role)
   assert bool(actual)==expected,(hex(a-base),bad,held,role,expected,actual)
   critical+=1
  m.put(a,f,old)
 for role in (0,1,2):
  m.u.reg_write(R.UC_ARM64_REG_X0,role);m.u.reg_write(R.UC_ARM64_REG_X1,base);m.u.reg_write(R.UC_ARM64_REG_X2,0)
  expected=m.call(m.entry-base+n.syms['reload_candidate_common' if role==0 else 'reload_candidate_gate'])
  m.u.reg_write(R.UC_ARM64_REG_X0,role);m.u.reg_write(R.UC_ARM64_REG_X1,base);m.u.reg_write(R.UC_ARM64_REG_X2,0)
  actual=m.call(m.sub-base+ss['aim_common' if role==0 else 'aim_gate'])
  assert expected==actual==0;critical+=1

 # Execute native reload first, then ACTUAL root producer/move using native
 # moving_aim and2B86A0. No movement/native matrix helper is a stub here.
 m=Model(base);attach(m)
 for row in range(3):m.u.mem_write(m.p+0x18+row*16,struct.pack('<4f',*[float(j==row) for j in range(3)],0.))
 m.put(m.g+0x158,'f',0);m.put(m.g+0x160,'f',100)
 staging=base+0xb2c7b0
 m.u.mem_write(staging,struct.pack('<4i',0,63,0,0))
 for mode,sub,held,frame,vertical in itertools.product((0,1),range(4),(False,True),(0.,37.),(0.,.5)):
  m.state(sub=sub,held=held);m.put(base+0x11c7d68,'I',mode)
  m.put(m.p+0x254,'f',frame);m.put(m.p+0x504,'I',0);m.put(m.p+0x2fc,'f',0)
  m.put(base+0x1265a08,'f',vertical);m.put(base+0x12661c4,'f',vertical)
  m.call(0x31d020,m.p)
  after=tuple(m.u.mem_read(m.p+0x114,4))
  permitted=after[0:2]==(0,6) and ((after[2]==4 and after[3]<=3) or (held and ((after[2]==1 and after[3] in (0,1,4)) or (after[2]==2 and after[3]<=1))))
  before=m.get(m.p+0xac,'f');yaw=m.get(m.p+0xb4,'f')
  root_call(m,'aim_dispatch',0)
  root_call(m,'aim_dispatch',1)
  moved=m.get(m.p+0xac,'f')-before
  assert abs(moved-(30 if permitted else 0))<.001,(mode,sub,held,frame,vertical,after,moved)
  assert m.get(m.p+0xb4,'f')==yaw
  root_call(m,'aim_dispatch',1)
  assert m.get(m.p+0xac,'f')-before==moved,'duplicate epoch moved twice'
  pipeline.append({'base':hex(base),'mode':mode,'start_sub':sub,'held':held,'animation_frame':frame,'vertical':vertical,'after':after,'world_z_delta':moved})

 # Completion endpoints are important: the unheld reload exception must cease
 # on the native instruction that returns to ready, not one snapshot later.
 for mode,held,kind in itertools.product((0,1),(False,True),('clip_complete','recovery_complete')):
  sub=1 if kind=='clip_complete' else 3
  m.state(sub=sub,held=held);m.put(base+0x11c7d68,'I',mode)
  m.put(m.p+0x254,'f',0.);m.put(m.p+0x504,'I',8 if sub==3 else 0)
  m.put(m.p+0x2fc,'f',99. if sub==1 else 0.);m.put(m.p+0x300,'f',100.)
  m.put(base+0x1265a08,'f',0.);m.put(base+0x12661c4,'f',0.)
  m.call(0x31d020,m.p)
  after=tuple(m.u.mem_read(m.p+0x114,4))
  assert after==(0,6,1,0),(mode,held,kind,after)
  before=m.get(m.p+0xac,'f');yaw=m.get(m.p+0xb4,'f')
  root_call(m,'aim_dispatch',0);root_call(m,'aim_dispatch',1)
  moved=m.get(m.p+0xac,'f')-before
  assert abs(moved-(30 if held else 0))<.001,(mode,held,kind,after,moved)
  assert m.get(m.p+0xb4,'f')==yaw
  root_call(m,'aim_dispatch',1)
  assert m.get(m.p+0xac,'f')-before==moved,'completion duplicate epoch moved twice'
  pipeline.append({'base':hex(base),'mode':mode,'start_sub':sub,'held':held,'completion':kind,'after':after,'world_z_delta':moved})

assert hashes=={k:hashlib.sha256((O/f'integrated-{k}.bin').read_bytes()).hexdigest() for k in hashes},'frozen code changed during test'
out={'passed':True,'paired_predicate_cases':paired,'actual_gate_executions':paired*2,
     'critical_paired_cases':critical,'native_reload_producer_move_cases':len(pipeline),
     'native_completion_producer_move_cases':sum('completion' in x for x in pipeline),
     'duplicate_epoch_calls_checked':len(pipeline),'module_sha256':hashes,'layout':layout,
     'candidate_sha256':hashlib.sha256(n.code).hexdigest(),
     'full_cross_product':['phase0..255','sub0..255','held0/16','cameraA/11/10','producer/move/pointer','two ASLR'],
     'native_helpers':['31D020 reload branches','31DCB0 lower','338230 and real weapon held virtual','root producer and mover','moving_aim','2B86A0','279AB0','28B570'],
     'limits':['Native reload animation asset setup/33E6D0 retain declared support-test stubs',
               'No room mesh, clip assets, ammo mutation, render or hardware test'],
     'pipeline':pipeline}
(O/'reload-integrated-results.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps({k:v for k,v in out.items() if k!='pipeline'},indent=2))
