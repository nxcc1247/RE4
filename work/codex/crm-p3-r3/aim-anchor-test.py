"""Cross-frame lock-foot regression using actual original engine instructions.
Runs actual 2B56C0 capture, 2B4D70 parts update, 2B5760 correction, injected
moving_aim/2B86A0, 2B6DB0 sync and 2B5650 history. No engine function stubs.
Fixture supplies one ordinary linked part and synthetic local animation poses;
it does not claim to execute a real game animation clip or collision geometry.
"""
from pathlib import Path
import hashlib,json,math,struct,sys
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from keystone import Ks,KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_CODE
from unicorn.arm64_const import *
O=Path(__file__).resolve().parent;raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
assert hashlib.sha256(raw).hexdigest()=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
src='\n'.join(line.split('//')[0] for line in (O/'moving-aim.S').read_text().splitlines())
code=bytes(Ks(KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN).asm(src,addr=0)[0])
def vec(v):return struct.pack('<fff',*v)
def u64(v):return struct.pack('<Q',v)

class Model:
 def __init__(self,base,yaw,axes):
  self.b=base;self.p=base+0x400000;self.part=base+0x402000;self.g=base+0x404000;self.pad=base+0x406000
  self.entry=base+0x500000;self.top=base+0x610000;self.stop=base+0x700000
  self.u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);u=self.u
  for a,n in [(base,0x300000),(self.p,0x8000),(self.entry,0x1000),(self.top-0x10000,0x10000),(self.stop,0x1000)]:u.mem_map(a,n)
  u.mem_write(base,raw[:0x300000]);u.mem_write(self.entry,code)
  c,s=math.cos(yaw),math.sin(yaw);r=[[c,0,s],[0,1,0],[-s,0,c]]
  for k in range(3):u.mem_write(self.p+0x18+k*16,struct.pack('<ffff',*r[k],(100,20,-80)[k]))
  u.mem_write(self.p+0xa4,vec((100,20,-80)));u.mem_write(self.p+0xb0,vec((0,yaw,0)))
  u.mem_write(self.p+0xbc,vec((1,1,1)));u.mem_write(self.p+0x108,u64(self.part))
  u.mem_write(self.part+0x78,u64(self.p));u.mem_write(self.part+0xbc,vec((1,1,1)))
  for k in range(3):u.mem_write(self.part+0x48+k*16,struct.pack('<ffff',*[float(j==k) for j in range(3)],(7,-20,5)[k]))
  u.mem_write(self.g+0xa4,struct.pack('<f',1));u.mem_write(self.g+0x158,vec((0,0,100)))
  u.mem_write(self.pad,struct.pack('<ii',*axes));self.counts={}
  for fn in [0x2B56C0,0x2B4D70,0x2B5760,0x2B6DB0,0x2B5650,0x2B86A0]:
   u.hook_add(UC_HOOK_CODE,self.count,begin=base+fn,end=base+fn)
  self.call(0x2B4D70)
 def count(self,u,pc,size,data):key=hex(pc-self.b);self.counts[key]=self.counts.get(key,0)+1
 def call(self,fn,*args):
  u=self.u;u.reg_write(UC_ARM64_REG_SP,self.top);u.reg_write(UC_ARM64_REG_LR,self.stop)
  u.reg_write(UC_ARM64_REG_X0,self.p)
  for j,v in enumerate(args,1):u.reg_write(UC_ARM64_REG_X0+j,v)
  u.emu_start(self.b+fn,self.stop,count=10000)
  assert u.reg_read(UC_ARM64_REG_PC)==self.stop and u.reg_read(UC_ARM64_REG_SP)==self.top
 def values(self,a):return struct.unpack('<fff',self.u.mem_read(a,12))
 def frame(self,k,capture,inject):
  u=self.u
  if capture:
   oldpart=self.values(self.part+0x80);self.call(0x2B56C0,0)
   assert self.values(self.p+0x164)==oldpart
   assert struct.unpack('<I',u.mem_read(self.p+0x160,4))[0]==1
  # Synthetic ankle motion: evaluate NEW pose after anchor capture, as native caller does.
  u.mem_write(self.part+0x54,struct.pack('<f',7+2*math.sin(k*.71)))
  u.mem_write(self.part+0x74,struct.pack('<f',5+3*math.cos(k*.37)))
  self.call(0x2B4D70);self.call(0x2B5760)
  assert struct.unpack('<I',u.mem_read(self.p+0x160,4))[0]==0
  anchor=bytes(u.mem_read(self.p+0x164,12))
  if inject:self.call(0x500000,self.g,self.pad,self.b+0x2B86A0)
  self.call(0x2B6DB0);self.call(0x2B5650)
  assert bytes(u.mem_read(self.p+0x164,12))==anchor, 'sync does not advance dormant anchor'
  assert self.values(self.p+0x128)==self.values(self.p+0xa4)
  assert self.values(self.part+0x8c)==self.values(self.part+0x80)
  return self.values(self.p+0xa4)

results=[];frames=120
for base in [0x10000000,0x130000000]:
 for capture_mode in ['every_frame','first_only','never']:
  for yaw in [0.,.8,-2.4]:
   for axes in [(0,63),(0,-63),(-45,45)]:
    control=Model(base,yaw,axes);moving=Model(base+0x1000000,yaw,axes)
    mag=math.hypot(*axes);dx=-axes[0]*30/max(mag,63);dz=axes[1]*30/max(mag,63)
    worst=0.
    for k in range(frames):
     capture=capture_mode=='every_frame' or capture_mode=='first_only' and k==0
     a=control.frame(k,capture,False);b=moving.frame(k,capture,True)
     expected=(dx*(k+1),0,dz*(k+1))
     error=max(abs(b[i]-a[i]-expected[i]) for i in range(3));worst=max(worst,error)
     assert error<.06,(capture_mode,yaw,axes,k,a,b,expected,error)
    assert moving.counts.get('0x2b86a0')==frames
    results.append({'base':hex(base),'capture':capture_mode,'yaw':yaw,'axes':axes,
                    'frames':frames,'max_position_difference_error':worst,
                    'injected_minus_control':list(b[i]-a[i] for i in range(3)),
                    'native_calls':moving.counts})
out={'series_passed':len(results),'frames_per_series':frames,'paired_frame_cases':len(results)*frames,
     'native_function_stubs':False,'moving_code_sha256':hashlib.sha256(code).hexdigest(),
     'conclusion':'Native correction clears P+160; capture2B56C0 refreshes anchor from already shifted parts. Injected displacement accumulates across frames.',
     'limits':['One ordinary linked model part with synthetic local motion','No actual clip assets or world collision geometry'],
     'series':results}
(O/'aim-anchor-results.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps({k:v for k,v in out.items() if k!='series'},indent=2))
