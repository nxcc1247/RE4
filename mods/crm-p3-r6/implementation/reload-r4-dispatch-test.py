"""Own complete dispatcher/gates/gyro consumers; never build shared layout."""
from pathlib import Path
import hashlib,itertools,json,struct,sys
O=Path(__file__).resolve().parent;R3=O.parent/'crm-p3-r3';sys.path[:0]=[str(O),r'D:\RE4\work\codex\pydeps']
from asm_util import assemble
src=(R3/'aim-dispatch-test.py').read_text().split('\nstarted=time.monotonic()')[0]
a=src.index('from build_layout import SOURCE_FILES');z=src.index('original=Path(',a)
src=src[:a]+'''R3=O.parent/'crm-p3-r3'
main=(R3/'integrated-main.bin').read_bytes();ms=json.loads((R3/'integrated-main-symbols.json').read_text())
sdk=(R3/'integrated-sdk.bin').read_bytes();ss=json.loads((R3/'integrated-sdk-symbols.json').read_text())
sub,us=assemble([(O/'reload-r4-aim-candidate.S').read_text(),(O/'reload-r4-movement-speed-candidate.S').read_text()],0x3418c8,{'layer_rtld_delta':0})
'''+src[z:]
ns={'__file__':str(O/'reload-r4-dispatch-fixture.py'),'__name__':'r4_dispatch_fixture'}
exec(compile(src,str(O/'reload-r4-dispatch-fixture.py'),'exec'),ns)
Case=ns['Case'];u32=ns['u32'];u64=ns['u64'];f32=ns['f32']
from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as R
counts={'predicate':0,'critical':0,'producer_move_pointer':0,'layer_flags':0,'gyro':0};sizes={}
for base in (0x10000000,0x130000000):
 c=Case(base);own=base+0xb2c768
 for role,phase,sub,held,owner,cam in itertools.product((0,1,2),range(8),range(8),(0,16),(0,c.p,c.p+8),(10,17,0)):
  c.w(c.p+0x116,bytes([phase,sub]));c.w(base+0x124ec50,u64(held));c.w(own,u64(owner));c.w(base+0x113176c,bytes([cam]))
  special=phase==4 and sub<=3 or phase==1 and sub==0 and owner==c.p
  state=(phase==1 and sub in (0,1,4)) or phase==2 and sub<=1 or phase==4 and sub<=3 or role==2 and phase==0 and sub<=3
  expected=bool(held or special) and (role==0 or state and cam in (10,17))
  assert bool(c.quick(role,'aim_common' if role==0 else 'aim_gate'))==expected,(role,phase,sub,held,owner,cam)
  counts['predicate']+=1
 # Full 16-bit unheld state ownership predicate, native assembly loop.
 desc=bytearray()
 for phase,sub,owner in itertools.product(range(256),range(256),(0,1)):
  expected=phase==4 and sub<=3 or phase==1 and sub==0 and owner
  desc+=struct.pack('<HBB',phase|(sub<<8),owner,int(bool(expected)))
 c.u.mem_map(base+0x5000000,0x100000);c.w(base+0x5000000,bytes(desc))
 h,hs=assemble(['''
 stp x29,x30,[sp,#-16]!
 mov x28,xzr
r4_loop:
 ldrh w8,[x21]
 strh w8,[x20,#0x116]
 ldrb w8,[x21,#2]
 cmp w8,#0
 csel x8,x20,xzr,ne
 str x8,[x24]
 mov x1,x19
 mov x2,x20
 blr x23
 cmp x0,#0
 cset w9,ne
 ldrb w8,[x21,#3]
 cmp w8,w9
 b.ne r4_end
 add x28,x28,#1
 add x21,x21,#4
 cmp x21,x25
 b.ne r4_loop
 mov x28,#-1
r4_end:
 mov x0,x28
 ldp x29,x30,[sp],#16
 ret
'''],0x5080000)
 c.w(base+0x5080000,h);c.reset();c.w(base+0x124ec50,u64(0))
 for i,v in {19:base,20:c.p,21:base+0x5000000,23:c.ub+ns['us']['aim_common'],24:own,25:base+0x5000000+len(desc)}.items():c.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),v)
 c.u.reg_write(R.UC_ARM64_REG_SP,c.top);c.u.reg_write(R.UC_ARM64_REG_LR,c.stop)
 c.u.emu_start(base+0x5080000,c.stop,count=30000000)
 assert c.u.reg_read(R.UC_ARM64_REG_PC)==c.stop and c.u.reg_read(R.UC_ARM64_REG_X0)==0xffffffffffffffff
 counts['predicate']+=len(desc)//4
 for phase,sub,held,run,owner,axes,dt in itertools.product((1,4),range(4),(0,16),(0,64),(0,c.p),((0,4096),(0,2048),(1,0)),(.5,1.,3.)):
  c.reset();c.w(base+0x124ec50,u64(held|run));c.w(own,u64(owner));c.w(c.p+0x116,bytes([phase,sub]));c.w(c.state+0x30,struct.pack('<ii',*axes));c.w(c.g+0xa4,f32(dt))
  published=bool(held or phase==4 or phase==1 and sub==0 and owner==c.p)
  assert bool(c.quick(0))==published
  assert c.r64(c.state+0x58)==(c.p if published else 0)
  if published:
   assert bytes(c.u.mem_read(c.state+0x40,8))==(struct.pack('<ii',31,-32) if held else b'\0'*8)
   assert bytes(c.u.mem_read(c.state+0x70,8))==struct.pack('<ii',*axes)
  canmove=published and (phase==4 or phase==1 and sub<=1)
  before=(c.rf(c.p+0xa4),c.rf(c.p+0xac));c.checked(1)
  assert c.native_calls==int(canmove)
  if canmove:
   speed=30 if held else (140 if run else 58);k=speed*dt/4096
   assert abs(c.rf(c.p+0xa4)-before[0]+axes[0]*k)<.001 and abs(c.rf(c.p+0xac)-before[1]-axes[1]*k)<.001
   c.checked(1);assert c.native_calls==1
  counts['producer_move_pointer']+=1
 # Actual dispatcher RUN and intent bits into a boundary layer function.
 got=[];entry=c.ub+0x341000;c.w(entry,bytes.fromhex('c0035fd6'))
 hh=c.u.hook_add(UC_HOOK_CODE,lambda u,pc,size,data:got.append(u.reg_read(R.UC_ARM64_REG_W3)),begin=entry,end=entry)
 for held,run,axes in itertools.product((0,16),(0,64),((0,0),(1,0),(0,4096))):
  c.reset();c.w(c.p+0x116,b'\x04\x01');c.w(base+0x124ec50,u64(held|run));c.w(c.state+0x30,struct.pack('<ii',*axes));c.w(c.state+0x68,u64(entry))
  assert c.quick(0);c.quick(3)
  assert got[-1]==1|((axes!=(0,0))<<1)|((bool(run) and not held)<<2)
  counts['layer_flags']+=1
 c.u.hook_del(hh)
 # Existing collision/radius protections still distinguish motion/pointer.
 for collision,radius in itertools.product((0,0x100,0x200,0x300),(0,1,0x3f800000,0x7f7fffff,0x7f800000,0x7fc00000,0xbf800000)):
  c.reset();c.w(c.p+0x116,b'\x01\x00');c.w(base+0x124ec50,u64(0));c.w(own,u64(c.p));c.w(c.p+0x352,struct.pack('<H',collision));c.w(c.p+0x348,u32(radius))
  assert c.quick(2,'aim_gate')==c.p
  assert bool(c.quick(1,'aim_gate'))==(collision==0x300 and 0<radius<0x7f800000)
  counts['critical']+=1
 gyro,gy=assemble([(O/'reload-r4-gyro-candidate.S').read_text()],0x1800000,{'rtld_resolver_sdk_delta':0})
 c.u.mem_map(base+0x1800000,0x2000);c.w(base+0x1800000,gyro)
 for held,active,value,which in itertools.product((0,16),(0,1),(-17.,-16.,-.4,0.,.4,16.,17.,float('nan'),float('inf')),('pitch','yaw')):
  c.w(base+0x124ec50,u64(held));c.w(c.state+0x14,u32(active));c.w(c.state+(4 if which=='pitch' else 0),f32(value))
  for i in range(31):c.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),0x777000+i)
  for i in range(32):c.u.reg_write(getattr(R,f'UC_ARM64_REG_Q{i}'),(0x1234+i)<<64|i)
  c.u.reg_write(R.UC_ARM64_REG_X17,c.stop);c.u.reg_write(R.UC_ARM64_REG_SP,c.top)
  c.u.emu_start(base+gy['gyro_load_'+which],c.stop,count=100)
  expect=bool(held and active and abs(value)<=16)
  assert bool(c.u.reg_read(R.UC_ARM64_REG_W16))==expect
  for i in range(31):
   if i not in (16,17):assert c.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}'))==0x777000+i
  for i in range(29):assert c.u.reg_read(getattr(R,f'UC_ARM64_REG_Q{i}'))==(0x1234+i)<<64|i
  assert c.u.reg_read(R.UC_ARM64_REG_SP)==c.top
  counts['gyro']+=1
sizes={'dispatcher_with_moving':len(ns['sub']),'gyro_main':len(gyro)}
out={'status':'PASS','counts':counts,'sizes':sizes,'dispatcher_code_sha256':hashlib.sha256(ns['sub']).hexdigest(),'gyro_code_sha256':hashlib.sha256(gyro).hexdigest(),
 'scope':['real own dispatcher+moving with original native motion helpers','complete phase/sub unheld bridge ownership','producer zero synthetic right when unheld, preserve left/epoch','30/58/140 speeds and duplicate epoch guard','RUN layer flag and collision/radius gates','held-only gyro delta fetch + ABI'],
 'limits':['Layer function itself is a flag-capture boundary here; separate actual decoder test covers layer','No shared build or runtime modules changed','Original ammo entry unchanged, prior R3 tests remain applicable']}
(O/'reload-r4-dispatch-results.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
