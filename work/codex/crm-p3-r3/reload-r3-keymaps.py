"""Execute original default-map initializer; replace only std::map node insert.
Values are written by the actual original instructions, not inferred constants.
"""
from pathlib import Path
import sys,struct,json
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_CODE
from unicorn import arm64_const as R
O=Path(__file__).parent;raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
b=0x10000000;u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);u.mem_map(b,0x2000000);u.mem_write(b,raw)
obj=b+0x1800000;nodes=b+0x1810000;stop=b+0x1c10000;records=[]
def rd(a):return struct.unpack('<Q',u.mem_read(a,8))[0]
def hook(u,pc,size,data):
 if pc==b+0x363ac0:
  node=nodes+len(records)*0x40
  records.append({'map_offset':u.reg_read(R.UC_ARM64_REG_X0)-obj,
   'key':rd(u.reg_read(R.UC_ARM64_REG_X1)),'callsite':u.reg_read(R.UC_ARM64_REG_LR)-b-4,'node':node})
  u.reg_write(R.UC_ARM64_REG_X0,node);u.reg_write(R.UC_ARM64_REG_PC,u.reg_read(R.UC_ARM64_REG_LR))
u.hook_add(UC_HOOK_CODE,hook)
u.reg_write(R.UC_ARM64_REG_X0,obj);u.reg_write(R.UC_ARM64_REG_SP,b+0x1c00000);u.reg_write(R.UC_ARM64_REG_LR,stop)
u.emu_start(b+0x361030,stop,count=100000)
assert u.reg_read(R.UC_ARM64_REG_PC)==stop
names=raw[0x6cc3ff:0x6cc600].split(b'\0');names=[x.decode('ascii') for x in names if x.startswith(b'KEY_')]
maps={}
for r in records:
 r['value']=rd(r.pop('node')+0x28);key=r['key'];r['key_name']=names[key.bit_length()-1] if key and key&(key-1)==0 and key.bit_length()<=len(names) else hex(key)
 maps.setdefault(hex(r['map_offset']),[]).append(r)
out={'source_sha256':__import__('hashlib').sha256(raw).hexdigest(),'initializer':'361030','insert_boundary_stub':'363AC0 only','maps':maps}
(O/'reload-r3-keymaps.json').write_text(json.dumps(out,indent=2)+'\n')
for off,rs in maps.items():
 print(off,[(r['key_name'],hex(r['value']),hex(r['callsite'])) for r in rs if r['key'] in (0x10,0x40,0x80,0x40000,0x80000,0x10000,0x20000,1<<32,1<<33,1<<34,1<<35,1<<48)])
