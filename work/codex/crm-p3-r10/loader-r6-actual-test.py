"""Actual R6 loader bridges/version headers/raw poll reset. NN services doubled.
The unchanged 516-byte SDK sensor sampler is hash-compared with frozen R3 and
its prior 68-case service-boundary result retained rather than redundantly run.
"""
from pathlib import Path
import hashlib,itertools,json,struct,sys
O=Path(__file__).resolve().parent
sys.path[:0]=[str(O),r'D:\RE4\work\codex\pydeps']
from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as R
path=O/'input-r6-actual-test.py';s=path.read_text(encoding='utf-8');s=s[:s.index('\ndef wrap(')]
env={'__file__':str(path),'__name__':'loader_input_fixture'};exec(compile(s,str(path),'exec'),env)
Base=env['Model'];sha=lambda b:hashlib.sha256(b).hexdigest()
assert (O/'integrated-sdk.bin').read_bytes()[:516]==(O.parent/'crm-p3-r3/integrated-sdk.bin').read_bytes()[:516]
old=json.loads((O.parent/'crm-p3-r3/gyro-sdk-results.json').read_text());assert old['passed']and old['cases']==68

class Model(Base):
 def __init__(self,*a):
  super().__init__(*a);self.loader_calls=[];self.u.hook_add(UC_HOOK_CODE,self.loader_hook)
 def loader_hook(self,u,pc,size,data):
  result=None
  if pc==self.b+0x25f680:
   assert self.get(self.raw,'Q')==self.get(self.raw+0x10,'Q')==0
   result=0x12345678;self.loader_calls.append('native_poll')
  elif pc==self.b+0x654540:
   assert self.get(u.reg_read(R.UC_ARM64_REG_X0),'I')==0
   self.put(self.b+0xb25158,'Q',self.sdk+0x2d1bd0);result=1;self.loader_calls.append('nn_style_plt')
  elif pc==self.b+0x654df0:
   self.put(self.b+0xb255b0,'Q',self.sub+0x1288e0);result=42;self.loader_calls.append('movie_plt')
  elif pc==self.sdk+0x4e7960:
   assert u.reg_read(R.UC_ARM64_REG_X0)==self.sensor
   result=0;self.loader_calls.append('unchanged_sampler')
  if result is None:return
  ret=u.reg_read(R.UC_ARM64_REG_LR)
  for i in range(18):u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),0xbad00000+i)
  for i in list(range(8))+list(range(16,32)):u.reg_write(getattr(R,f'UC_ARM64_REG_Q{i}'),0xcafe0000+i)
  u.reg_write(R.UC_ARM64_REG_X0,result);u.reg_write(R.UC_ARM64_REG_PC,ret)

counts=0
for bases in ((0x7100000000,0x7140000000,0x7120000000,0x7102800000),(0x7203400000,0x7251200000,0x7237000000,0x7201000000)):
 m=Model(*bases)
 for sdk_prefix,sdk_rev,sub_rev,rtld_rev in itertools.product((True,False),(0x414d5243,0x394d5243,0x384d5243,0x374d5243,0x364d5243,0x354d5243,0x344d5243,0x334d5243),(0x414d5243,0x394d5243,0x384d5243,0x374d5243,0x364d5243,0x354d5243,0x344d5243,0x334d5243),(0x41525443,0x39525443,0x38525443,0x37525443,0x36525443,0x35525443,0x34525443,0x33525443)):
  m.u.mem_write(m.sdk+0x4e7960,bytes.fromhex('ffc302d1fd7b06a9')if sdk_prefix else bytes(8))
  # Use the exact published sampler prologue, not a hand-encoded assumption.
  if sdk_prefix:m.u.mem_write(m.sdk+0x4e7960,(O/'integrated-sdk.bin').read_bytes()[:8])
  m.put(m.sdk+0x4e7960+516,'I',sdk_rev);m.put(m.sub+0x3418c8,'I',sub_rev);m.put(m.rtld+0x19a0,'I',rtld_rev)
  for off in(0x20,0x28,0x68):m.put(m.sensor+off,'Q',0)
  m.put(m.raw,'Q',0xdeadbeef);m.put(m.raw+0x10,'Q',0xbadcafe)
  m.put(m.b+0xb24ce0,'Q',m.rtld+0x15d4);m.loader_calls=[]
  for i in range(18,30):m.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),0xabcd0000+i)
  result=m.call(env['sym']['main']['gyro_poll'])
  assert result==0x12345678
  for i in range(18,30):assert m.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}'))==0xabcd0000+i
  sdk_ok=sdk_prefix and sdk_rev==0x414d5243;sub_ok=sub_rev==0x414d5243;rtld_ok=sdk_ok and rtld_rev==0x41525443
  assert m.get(m.sensor+0x20,'Q')==(m.sdk+0x4e7960 if sdk_ok else 0)
  assert m.get(m.sensor+0x28,'Q')==(m.sub+0x3418cc if sub_ok else 0)
  assert m.get(m.sensor+0x68,'Q')==(m.rtld+0x19a4 if rtld_ok else 0)
  assert ('unchanged_sampler'in m.loader_calls)==sdk_ok
  counts+=1
out=dict(passed=True,manifest_sha256=env['mh'],patch_sha256=env['hashes'],script_sha256=sha(Path(__file__).read_bytes()),cases=counts,
 unchanged_sensor_sampler_sha256=sha((O/'integrated-sdk.bin').read_bytes()[:516]),retained_sensor_tests=68,
 raw_poll_owner_reset=True,R9_R8_R7_R6_R5_R4_R3_revision_headers_rejected=True,original_poll_result_and_callee_ABI_preserved=True,
 limits=['NN style resolver/movie import and unchanged sensor sampler call are service-boundary doubles.', 'Real HID IPC and device timing remain hardware tests; no actual Switch access.'])
(O/'loader-r6-actual-results.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8');print(json.dumps(out,indent=2))
