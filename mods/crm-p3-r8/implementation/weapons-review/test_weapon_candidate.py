"""Run the actually scattered candidate instructions and original weapon functions."""
import itertools,json,math,struct,sys
from pathlib import Path
from inspect_weapons import O,raw,words,signed
ACTUAL='--actual' in sys.argv
D=O.parent if ACTUAL else O/'candidate-layout';R3=O.parent.parent/'crm-p3-r3';sys.path.insert(0,str(D))
from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as R
from asm_util import assemble
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
sha=lambda b:__import__('hashlib').sha256(b).hexdigest()
isa=read(D/'r4-islands.json'); sy=isa['symbols'];digest={n:sha((D/f'integrated-{n}.bin').read_bytes()) for n in ('main','sdk','subsdk0','rtld')}
src=(R3/'aim-dispatch-test.py').read_text(encoding='utf-8').split('\nstarted=time.monotonic()')[0]
a=src.index('from build_layout import SOURCE_FILES');z=src.index('original=Path(',a)
src=src[:a]+'''main=(O/'integrated-main.bin').read_bytes();ms=json.loads((O/'integrated-main-symbols.json').read_text())
sdk=(O/'integrated-sdk.bin').read_bytes();ss=json.loads((O/'integrated-sdk-symbols.json').read_text())
sub=(O/'integrated-subsdk0.bin').read_bytes();us=json.loads((O/'integrated-subsdk0-symbols.json').read_text())
'''+src[z:]
ns={'__file__':str(D/'fixture.py'),'__name__':'weapon_fixture'}
exec(compile(src,str(D/'fixture.py'),'exec'),ns)
pack=lambda fmt,*v:struct.pack('<'+fmt,*v)
def branch(pc,dst):return pack('I',0x94000000|(((dst-pc)//4)&0x3ffffff))
hooks=(0x3271d0,0x32747c,0x335264,0x3354e8)
if ACTUAL:
 import importlib.util
 spec=importlib.util.spec_from_file_location('weapon_actual_release',D/'release-loader.py');release=importlib.util.module_from_spec(spec);spec.loader.exec_module(release)
 basecase=release.make_case(ns)
else:basecase=ns['Case']
class Case(basecase):
 def __init__(self,b):
  super().__init__(b)
  if not ACTUAL:
   for chunk in isa['chunks']:self.w(b+chunk['offset'],bytes.fromhex(chunk['new_hex']))
  for pc in hooks:
   assert raw[pc:pc+4]==branch(pc,0x316b00)
   if ACTUAL:assert bytes(self.u.mem_read(b+pc,4))==branch(pc,sy['r6_weapon_held_reload'])
   else:self.w(b+pc,branch(pc,sy['r6_weapon_held_reload']))
  # Relocate only the native GOT/data pointers consumed by these actual paths.
  for a in (0xb25da0,0xb25d78,0xb25d88,0xb25e30,0xb25da8,0xb25dd0,0xb27e20,0xb27d90,0xb25dc0,0xb25f60):
   self.w(b+a,pack('Q',b+struct.unpack_from('<Q',raw,a)[0]))
  self.save=b+0x2015000;self.w(b+0xb1ae10,pack('Q',self.save));self.u.ctl_flush_tb()
 def set(self,handler,move,phase,sub,keys,mode=0,cam=10):
  self.reset();b=self.base
  self.w(b+0xb27d90,pack('Q',b+0x1265a28));self.w(b+0x1265a28,pack('Q',b+handler))
  self.w(self.p+0x114,bytes((0,move,phase,sub)));self.w(b+0x113176c,bytes([cam]))
  self.w(b+0x124ec50,pack('Q',keys)); self.w(b+0x124ec48,pack('Q',keys))
  self.w(b+0xb1ae10,pack('Q',self.save)); self.w(self.save+3,bytes([mode]));self.w(self.wep+0x4e,bytes([0]))
  self.w(self.state+0x30,pack('iiii',0,4096,23,-17))
 def call(self,off,stop=None,regs=None):
  for n,v in (regs or {}).items():self.u.reg_write(getattr(R,f'UC_ARM64_REG_X{n}'),v)
  self.u.reg_write(R.UC_ARM64_REG_SP,self.top);self.u.reg_write(R.UC_ARM64_REG_LR,self.stop)
  target=self.stop if stop is None else self.base+stop
  self.u.emu_start(self.base+off,target,count=12000)
  assert self.u.reg_read(R.UC_ARM64_REG_PC)==target,(hex(off),hex(self.u.reg_read(R.UC_ARM64_REG_PC)-self.base))
  return self.u.reg_read(R.UC_ARM64_REG_X0)

def guns_and_knife(c):
 n=0;full=0; fall=0
 for h,m,phase,s,held in itertools.product((0x31cc60,0x3351a0,0x3270f0,0x332cc0,0x333df0,0x31fa30),(6,11),(0,1,2,3,4),range(6),(0,16,2048)):
  c.set(h,m,phase,s,held)
  c.w(c.base+struct.unpack_from('<Q',raw,0xb25dd0)[0],pack('I',int(h==0x3270f0 and phase==4 and s==4)))
  gun=h in (0x31cc60,0x3351a0,0x3270f0)
  unheld=phase==4 and (s<=3 or (h==0x3270f0 and s==4))
  gunphase=(phase==1 and (s in (0,1) or s==4 and h!=0x3270f0)) or phase==2 and s<=1 or unheld
  kn=m==11 and phase in (0,1) and s<=(3 if phase==0 else 1) and held==2048
  extra_valid=gunphase or phase==0 and s<=3
  pub=kn or (m==6 and gun and (held==16 or unheld) and (h==0x31cc60 or extra_valid))
  motion=(m==11 and kn and phase==1) or (m==6 and pub and gunphase)
  pointer=(kn or (m==6 and pub and (gunphase or (phase==0 and s<=3))))
  got=bool(c.checked(0))
  assert got==pub,(h,m,phase,s,held,'publish',got,pub)
  if pub:
   expected=pack('ii',23,-17) if held==16 or kn else bytes(8)
   assert bytes(c.u.mem_read(c.state+0x40,8))==expected,(h,m,phase,s,held)
  assert bool(c.checked(2))==pointer,(h,m,phase,s,held,'pointer',pointer)
  before=(c.rf(c.p+0xa4),c.rf(c.p+0xac));c.checked(1)
  assert c.native_calls==int(motion),(h,m,phase,s,held,'motion',c.native_calls,motion)
  if motion:
   desired=30 if held==16 or kn else 58
   assert abs(c.rf(c.p+0xac)-before[1]-desired)<.001
   c.checked(1);assert c.native_calls==1
  if h==0x332cc0 and m==6: assert not got and not pointer and not motion;fall+=1
  n+=1;full+=int(motion)
 # Native knife alternate control preset (save+3 bit2) reuses pad held-bit4
 # only when native P545 bit4 authorizes the blade; scope/menu/quick attack reject.
 neutral=[]
 for keys,switch,cam,menu,quick in itertools.product((0,16,2048),(0,16),(10,17,0),(False,True),(0,1,2)):
  c.set(0x31cc60,11,1,1,keys,4,cam);c.w(c.p+0x545,bytes([switch]));c.w(c.wep+0x4e,bytes([quick])); c.w(c.g+0x1a8,pack('I',int(menu)<<31))
  got=c.checked(0)
  if menu or quick or not (keys==16 and switch):assert not got
  p=c.checked(2)
  if cam not in (10,17) or not got:assert not p
  neutral.append(bool(got))
 return dict(dispatch_cases=n,moving_native_cases=full,rifle_native_fallbacks=fall,knife_alternate_guards=len(neutral))

def reload_predicates(c):
 rows=[]
 # Execute patched BL, the true original 316B00, and its return to the real
 # native caller (do not simulate fired/loaded state or ammo).
 for pc,mode,held,pressed in itertools.product(hooks,(0,1,2),(0,16),(0,1<<18,1<<32,1<<48)):
  c.set(0x3351a0 if pc>0x330000 else 0x3270f0,6,1,1,held)
  address=struct.unpack_from('<Q',raw,0xb25dd0)[0]
  c.w(c.base+address,pack('I',mode));c.w(c.base+0x124ec58,pack('Q',pressed));c.w(c.base+0x1265a51,bytes([1]))
  out=c.call(pc,pc+4,regs={0:c.p})
  want=bool(held and ((pressed>>18)&1 or mode==1 and (pressed>>32)&0x1000f))
  assert bool(out)==want and bytes(c.u.mem_read(c.base+0x1265a51,1))==b'\0',(hex(pc),mode,held,pressed,out,want)
  rows.append(bool(out))
 return len(rows)

def reload_equivalence(c):
 equal=0; mode1_added=0; mode1_same=0
 assert struct.unpack_from('<Q',raw,0xb25da8)[0]==0x124ec38
 assert bytes(c.u.mem_read(c.base+0x316b00,0x64))==raw[0x316b00:0x316b64]
 pressed_cases=[0,1<<18,1<<32,1<<33,1<<34,1<<35,1<<48,1<<49,(1<<18)|(1<<48),(1<<18)|(1<<49),(1<<64)-1]
 for pc,mode,held,pressed in itertools.product(hooks,(0,1,2),(0,16,64,80),pressed_cases):
  c.set(0x3351a0 if pc>0x330000 else 0x3270f0,6,1,1,held)
  c.w(c.base+0x11c7d68,pack('I',mode));c.w(c.base+0x124ec58,pack('Q',pressed))
  c.w(c.base+0x1265a51,b'\x01'); native=c.call(0x316b00,regs={0:c.p})
  assert bytes(c.u.mem_read(c.base+0x1265a51,1))==b'\0'
  c.w(c.base+0x1265a51,b'\x01'); actual=c.call(pc,pc+4,regs={0:c.p})
  assert bytes(c.u.mem_read(c.base+0x1265a51,1))==b'\0'
  if mode!=1: assert native==actual;equal+=1
  elif native!=actual:
   assert not native and actual==1 and held&16 and pressed&(1<<18)
   mode1_added+=1
  else:mode1_same+=1
 return dict(layout_0_and_2_identical=equal,layout_1_native_identical=mode1_same,layout_1_extra_held_b=mode1_added)

def transitions(c):
 masks=0;entry=0;knife=[]
 for h,move,phase,sub,held,expected in (
    (0x3351a0,6,1,1,16,2),(0x3351a0,6,4,1,16,2),(0x3270f0,6,4,4,16,2),
    (0x3351a0,6,4,4,16,3),(0x332cc0,6,1,1,16,3),
    (0x31cc60,11,1,1,2048,2),(0x31cc60,11,2,0,2048,1),(0x31cc60,11,3,0,0,1)):
  c.set(h,move,phase,sub,held); c.w(c.g+0x28,b'\x03');c.w(c.g+0x5020,pack('I',0x101))
  got=c.call(sy['camera_r5_classify'],regs={0:0,1:c.g,2:c.p})
  assert got==expected,(hex(h),move,phase,sub,held,got,expected)
  for flag in (1<<31,1<<28):
   c.w(c.g+0x1a8,pack('I',flag));assert not c.checked(0) and not c.checked(2);masks+=1
 for h,keys,ok in [(0x31cc60,16,True),(0x3351a0,16,True),(0x3270f0,16,True),(0x332cc0,16,False),(0x31cc60,2048,True)]:
  c.set(h,0,0,0,keys);c.w(c.base+0x124ec48,pack('Q',0))
  c.w(c.g+0x14c,pack('ffffff',12,0,10,100,0,10))
  yaw0=c.rf(c.p+0xb4);assert bool(c.checked(0))==ok
  if ok:assert abs(c.rf(c.p+0xb4)-math.pi/2)<1e-6
  else:assert c.rf(c.p+0xb4)==yaw0
  entry+=1
 for h,move,phase,sub,keys,cam,mode in (
    (0x332cc0,0,0,0,16|2048,10,0),(0x3351a0,12,0,0,16,10,0),
    (0x3270f0,7,0,0,16,10,0),(0x3351a0,6,1,1,16,15,0),
    (0x3270f0,6,4,4,16,10,0),(0x3270f0,6,4,4,0,10,2),
    (0x31cc60,0,0,0,2048,15,0),(0x31cc60,11,1,1,2048,15,0)):
  c.set(h,move,phase,sub,keys,cam=cam);c.w(c.base+struct.unpack_from('<Q',raw,0xb25dd0)[0],pack('I',mode))
  c.w(c.base+0x124ec48,pack('Q',0));original=c.rf(c.p+0xb4)
  assert not c.checked(0) and not c.checked(2) and c.rf(c.p+0xb4)==original,(hex(h),move,phase,sub,keys,cam,mode)
 for held,press,expect in ((2048,0,0x01010b00),(2048,1<<48,0x00020b00),(0,0,0x00030b00)):
  c.set(0x31cc60,11,1,1,held);c.w(c.base+0x124ec58,pack('Q',press))
  before=c.rf(c.p+0xac);pub=c.checked(0);c.checked(1)
  assert c.native_calls==int(bool(held))
  c.call(0x31fd18,0x31fe34,regs={19:c.p})
  assert c.r32(c.p+0x114)==expect,(held,press,hex(c.r32(c.p+0x114)))
  if press or not held:
   assert not c.checked(0) and not c.checked(2)
   before_calls=c.native_calls;c.checked(1);assert c.native_calls==before_calls
  knife.append(dict(held=held,press=press,native_state=hex(expect),native_displacement=c.rf(c.p+0xac)-before))
 return dict(camera_cases=8,pause_rejections=masks,entry_cases=entry,new_scope_rejections=8,native_knife_transitions=knife)

if __name__=='__main__':
 out=[]
 for b in (0x10000000,0x130000000):
  c=Case(b);x=guns_and_knife(c);x['held_reload_requests']=reload_predicates(c);x['original_reload_comparison']=reload_equivalence(c);x.update(transitions(c));out.append(x)
 report=dict(passed=True,bases=out,layout=read(D/'layout.json'),module_code_sha256=digest,island_sha256=sha((D/'r4-islands.json').read_bytes()),runner_sha256=sha(Path(__file__).read_bytes()))
 if ACTUAL:
  release.assert_unchanged()
  report.update(actual_package={**release.meta,'island_map_sha256':report['island_sha256'],'source_sha256':release.manifest['assembly_sha256']},actual_ips=True)
 (O/('weapon-actual-results.json' if ACTUAL else 'weapon-candidate-results.json')).write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');print(json.dumps({k:v for k,v in report.items()if k in ('passed','bases','actual_ips')}))
