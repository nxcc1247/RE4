"""Independent ABI/gate/exception review for heel helper; no shared edits."""
from pathlib import Path
import sys,struct,math,json,hashlib,importlib.util
O=Path(__file__).parent;sys.path.insert(0,str(O));sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from asm_util import assemble
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm64_const import *
def pack(f,*v):return struct.pack('<'+f,*v)
def bits(x):return struct.unpack('<I',pack('f',x))[0]
def val(x):return struct.unpack('<f',pack('I',x))[0]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
source=O/'ground-r3-heel-candidate.S';ENTRY=0x2300000;STOP=ENTRY+0xF00
code,labels=assemble([source.read_text()],ENTRY)
raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
P=0x2000000;HIP=P+0x1000;ANKLE=P+0x2000;TOE=P+0x3000;POINT=P+0x4000;STACK=P+0x1F000
class Test:
 def __init__(self):
  self.u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);u=self.u;u.mem_map(0,0x2200000);u.mem_map(ENTRY,0x1000);u.mem_write(0,raw);u.mem_write(ENTRY,code)
  u.hook_add(UC_HOOK_CODE,self.hook);u.hook_add(UC_HOOK_MEM_WRITE,self.write)
  self.queries=[];self.writes=[];self.floors=[]
 def write(self,u,a,p,n,v,d):self.writes.append((p,n))
 def hook(self,u,pc,n,d):
  if pc==STOP:u.emu_stop();return
  if pc==0x82B0:
   self.queries.append({'x0':u.reg_read(UC_ARM64_REG_X0),'point':list(struct.unpack('<3f',u.mem_read(u.reg_read(UC_ARM64_REG_X1),12))),'x2':u.reg_read(UC_ARM64_REG_X2),'w3':u.reg_read(UC_ARM64_REG_W3),'up':val(u.reg_read(UC_ARM64_REG_S0)),'down':val(u.reg_read(UC_ARM64_REG_S1))})
   ret=u.reg_read(UC_ARM64_REG_LR);v=self.floors[len(self.queries)-1]
   # Hostile but AAPCS64-compliant query, to catch reliance on caller-saved values.
   for i in range(18):u.reg_write(globals()[f'UC_ARM64_REG_X{i}'],0xBAD00000+i)
   for i in list(range(8))+list(range(16,32)):u.reg_write(globals()[f'UC_ARM64_REG_Q{i}'],0xDEAD0000000000000000000000000000+i)
   u.reg_write(UC_ARM64_REG_S0,bits(v));u.reg_write(UC_ARM64_REG_PC,ret)
 def run(self,*,toe=0.,heel=50.,state=0,owner=True,flags=0x100,toez=100.,child=True,zy=.5):
  u=self.u;self.floors=[toe,heel];self.queries=[];self.writes=[]
  ident=[1,0,0,0,0,1,0,0,0,0,1,0]
  ankle=[1,0,0,0,0,math.sqrt(max(0,1-zy*zy)),zy,0,0,-zy,math.sqrt(max(0,1-zy*zy)),0]
  u.mem_write(P+0x18,pack('12f',*ident));u.mem_write(ANKLE+0x48,pack('12f',*ankle))
  u.mem_write(POINT,pack('3f',0,100,100));u.mem_write(P+0x114,pack('H',state));u.mem_write(0x113B398,pack('Q',P if owner else 0))
  u.mem_write(HIP+0x1D8,pack('I',flags));u.mem_write(ANKLE+0x108,pack('Q',TOE if child else 0));u.mem_write(TOE+0xAC,pack('f',toez))
  saved={}
  for i in range(31):
   v={0:0x2040000,1:POINT,2:0,3:0,17:0,21:HIP,26:ANKLE,28:P,30:STOP}.get(i,0xCAFE00000000+i)
   u.reg_write(globals()[f'UC_ARM64_REG_X{i}'],v)
   if i>=18:saved[i]=v
  simd={}
  for i in range(32):
   v=0xABCDEF12000000000000000000000000+i;u.reg_write(globals()[f'UC_ARM64_REG_Q{i}'],v)
   if 8<=i<16:simd[i]=v&((1<<64)-1)
  u.reg_write(UC_ARM64_REG_S0,bits(200.));u.reg_write(UC_ARM64_REG_S1,bits(300.));u.reg_write(UC_ARM64_REG_SP,STACK)
  before=bytes(u.mem_read(P,0x5000));self.writes=[]
  u.emu_start(ENTRY,STOP,count=3000)
  assert u.reg_read(UC_ARM64_REG_PC)==STOP
  assert u.reg_read(UC_ARM64_REG_SP)==STACK
  for i,v in saved.items():assert u.reg_read(globals()[f'UC_ARM64_REG_X{i}'])==v,('GPR',i)
  for i,v in simd.items():assert u.reg_read(globals()[f'UC_ARM64_REG_D{i}'])==v,('SIMD',i)
  assert before==bytes(u.mem_read(P,0x5000)),'helper changed player/bone/input storage'
  assert all(STACK-0xA0<=a and a+n<=STACK for a,n in self.writes),'write outside own frame'
  for q in self.queries:assert (q['x0'],q['x2'],q['w3'],q['up'],q['down'])==(0x2040000,0,0,200.,300.)
  return val(u.reg_read(UC_ARM64_REG_S0)),self.queries

runner=Test();cases=[];defects=[]
def check(name,args,expected,queries):
 out,qs=runner.run(**args)
 ok=(math.isnan(expected) and math.isnan(out)) or out==expected
 assert ok and len(qs)==queries,(name,out,expected,len(qs),queries)
 cases.append({'case':name,'output':str(out) if not math.isfinite(out) else out,'queries':len(qs),'passed':True})
check('heel compensation +worldDeltaY',{},150.,2)
check('lower heel floor',{'heel':-200.},0.,2)
check('raise exactly256',{'heel':156.},256.,2)
check('raise over256 rejected',{'heel':156.01},0.,2)
check('ordinary heel no-hit',{'heel':-100000.},0.,2)
check('heel NaN',{'heel':math.nan},0.,2)
check('heel positive infinity',{'heel':math.inf},0.,2)
check('heel negative infinity',{'heel':-math.inf},0.,2)
check('toe no-hit skips heel',{'toe':-100000.},-100000.,1)
check('toe NaN skips heel',{'toe':math.nan},math.nan,1)
check('toe positive infinity skips heel',{'toe':math.inf},math.inf,1)
check('toe negative infinity skips heel',{'toe':-math.inf},-math.inf,1)
for state in (0,0x100,0x200,0x300,0x600):check(f'allowed state {state:X}',{'state':state},150.,2)
for state in (1,0x101,0x301,0x400,0x500,0x601,0x700,0xFFFF):check(f'rejected state {state:X}',{'state':state},0.,1)
for name,args in [('foreign owner',{'owner':False}),('not leg',{'flags':0}),('bit4 arm',{'flags':0x110}),('missing toe',{'child':False}),('toe Z >256',{'toez':257}),('toe Z NaN',{'toez':math.nan}),('toe Z infinity',{'toez':math.inf})]:check(name,args,0.,1)
# The known native sentinel MUST not become support after delta compensation.
check('negative-world no-hit must not become support',{'toe':-99975.,'heel':-100000.},-99975.,2)
check('negative-world valid floor retains compensation',{'toe':-99975.,'heel':-99970.},-99870.,2)
check('negative-world valid floor below sentinel',{'toe':-100200.,'heel':-100150.},-100050.,2)
check('negative-world no-hit below sentinel',{'toe':-100200.,'heel':-100000.},-100200.,2)
check('negative-world high raise rejected',{'toe':-99975.,'heel':-99600.},-99975.,2)

# Read actual fixture construction; its inverse bind translations must cancel the
# rest-world matrix, rather than the old incorrect identity inverse bind.
spec=importlib.util.spec_from_file_location('review_native_fixture',O/'anim-r3-native-fixture.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
fixture=mod.Fixture();inversebind=[]
for i in range(len(fixture.skeleton)):
 a=struct.unpack('<12f',fixture.r(fixture.bone(i)+0x18,48));inv=struct.unpack('<12f',fixture.r(fixture.bone(i)+0x110,48))
 err=max(abs(a[k]+inv[k]) for k in (3,7,11));assert err<.001
 assert [inv[k] for k in (0,1,2,4,5,6,8,9,10)]==[1.,0.,0.,0.,1.,0.,0.,0.,1.]
 inversebind.append({'bone':i,'rest_inverse_translation_error':err})
native_path=O/'ground-r3-review-native'/'ground-r3-heel-results.json'
native_path.parent.mkdir(exist_ok=True)
# Re-execute the author's original native corpus, but redirect ONLY its output
# directory so this review never overwrites the shared result awaiting freeze.
spec=importlib.util.spec_from_file_location('review_heel_native',O/'ground-r3-heel-test.py');native_mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(native_mod)
native_mod.O=native_path.parent
native_mod.run()
native=json.loads(native_path.read_text())
assert hashlib.sha256(code).hexdigest()==native['code_sha256'],'review differs from native tested code'
result={'passed_abi_gates_math':True,'defensive_defects':defects,'fixed_defect':'Second no-floor sentinel now rejected before deltaY; previously -99975/-100000/dY=-100 returned false -99900 support.',
 'cases':cases,'code_bytes':len(code),'code_sha256':hashlib.sha256(code).hexdigest(),
 'inverse_bind_checked_bones':len(inversebind),'inverse_bind_max_translation_error':max(r['rest_inverse_translation_error'] for r in inversebind),
 'native_report_summary':{k:v for k,v in native.items() if k!='rows'},
 'source_hashes':{n:sha(O/n) for n in ('ground-r3-heel-candidate.S','ground-r3-heel-test.py','ground-r3-native-test.py','anim-r3-native-fixture.py','ground-r3-review-test.py')},
 'limits':['Direct query returns are controlled doubles; real matrix concatenation executes. No real-room query is claimed.',
 'Native 85-case report checks the minimum of four toe/heel proxies. It does not prove no individual-contact, foot-angle or step-discontinuity regressions.',
 'Inverse-bind fix verified for the fixture identity rest rotations; asset reconstruction and real mesh contact bounds remain assumptions.',
 'Heel proxy mirrors toe local Z about ankle. Actual heel location/shoe mesh and other character equipment bounds are not established.']}
(O/'ground-r3-review-results.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items() if k not in ('cases','native_report_summary')},indent=2))
