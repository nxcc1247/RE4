"""Read and verify the current four IPS files; never invokes a builder."""
from pathlib import Path
import hashlib,json,sys
O=Path(__file__).resolve().parent;MOD=Path(r'D:\RE4\mods\crm-p3-r10')
sys.path[:0]=[str(O),r'D:\RE4\work\codex\pydeps',r'D:\RE4\tools']
import ips_patch
sha=lambda b:hashlib.sha256(b).hexdigest()
manifest_bytes=(MOD/'manifest.json').read_bytes();manifest=json.loads(manifest_bytes)
origins={'main':0x655850,'sdk':0x4e7960,'subsdk0':0x3418c8,'rtld':0x19a0}
paths={'main':Path(r'D:\RE4\game\main_102_flat.bin'),'sdk':O.parent/'crm-p3/gyro-sdk-flat.bin','subsdk0':O.parent/'crm-p3/gyro-subsdk0-flat.bin','rtld':O.parent/'crm-p3-r5/rtld-r3-flat.bin'}
symbols={n:json.loads((O/f'integrated-{n}-symbols.json').read_text())for n in origins}
patched={};patches={};bins={};hashes={};patchhashes={};flat_hashes={}
for row in manifest['modules']:
 n=row['name'];raw=paths[n].read_bytes();patch=(MOD/row['patch_file']).read_bytes();blob=(O/f'integrated-{n}.bin').read_bytes()
 assert sha(raw)==row['source_flat_sha256'] and sha(patch)==row['patch_sha256'] and sha(blob)==row['code_sha256'],n
 kind,records=ips_patch.parse_ips(patch);assert kind=='IPS32'
 out=bytearray(raw);patches[n]=[(a-256,b)for a,b in records]
 for a,b in patches[n]:assert a>=0 and a+len(b)<=len(out);out[a:a+len(b)]=b
 assert out[origins[n]:origins[n]+len(blob)]==blob,n
 patched[n]=bytes(out);bins[n]=blob;hashes[n]=sha(blob);patchhashes[n]=sha(patch);flat_hashes[n]=sha(out)
meta={'manifest_sha256':sha(manifest_bytes),'built_at':manifest['built_at'],'code_sha256':hashes,'patch_sha256':patchhashes,'patched_flat_sha256':flat_hashes}
def assert_unchanged():
 assert (MOD/'manifest.json').read_bytes()==manifest_bytes,'package changed during test'
 for row in manifest['modules']:assert sha((MOD/row['patch_file']).read_bytes())==row['patch_sha256']
def make_case(ns):
 from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_CODE
 ns['us']=symbols['subsdk0'];ns['ms']=symbols['main'];ns['ss']=symbols['sdk'];ns['sub']=bins['subsdk0']
 Base=ns['Case']
 class Actual(Base):
  def __init__(self,base):
   self.base=base;self.sb=base+0x4000000;self.ub=base+0x8000000;self.rb=base+0xc000000
   self.p=base+0x2000000;self.g=base+0x2002000;self.wep=base+0x2010000;self.gun=base+0x2012000
   self.top=base+0x2110000;self.stop=base+0x2200000;self.state=base+0xb2c780
   self.u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);u=self.u
   for n,b in [('main',base),('sdk',self.sb),('subsdk0',self.ub),('rtld',self.rb)]:
    u.mem_map(b,max(0x1280000 if n=='main' else 0,(len(patched[n])+4095)&~4095));u.mem_write(b,patched[n])
   for b,z in [(self.p,0x20000),(self.top-0x10000,0x10000),(self.stop,0x1000)]:u.mem_map(b,z)
   u.hook_add(UC_HOOK_CODE,self.atan,begin=base+0x654090,end=base+0x654090)
   u.hook_add(UC_HOOK_CODE,self.native,begin=base+0x2b86a0,end=base+0x2b86a0)
   self.native_calls=0;self.atan_calls=0;self.reset()
  def reset(self):
   super().reset();self.w(self.state+0x68,ns['u64'](self.rb+origins['rtld']+4))
 return Actual
