from pathlib import Path
import hashlib,struct,sys
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
O=Path(__file__).resolve().parent
raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
assert hashlib.sha256(raw).hexdigest()=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
C=Cs(CS_ARCH_ARM64,CS_MODE_ARM);C.skipdata=True
words=struct.unpack_from('<'+'I'*(0x655850//4),raw)
def signed(x,n):return x-(1<<n) if x & (1<<(n-1)) else x
def dump(a,z):
 for ins in C.disasm(raw[a:z],a):print(f'{ins.address:06x}  {ins.mnemonic:<8} {ins.op_str}')
def refs(t,span=100):
 found=[]
 for i,w in enumerate(words):
  pc=4*i
  if w&0x9f000000==0x90000000:
   va=(pc&~4095)+(signed(((w>>29)&3)|(((w>>5)&0x7ffff)<<2),21)<<12);r=w&31
   if va!=(t&~4095):continue
   for j in range(i+1,min(i+1+span,len(words))):
    v=words[j];p=j*4
    if v&0xffc00000==0xf9400000 and (v>>5)&31==r and va+((v>>10)&4095)*8==t:found.append((pc,p,'ldr',v&31))
    if v&0xffc00000==0x91000000 and (v>>5)&31==r and va+((v>>10)&4095)==t:found.append((pc,p,'add',v&31))
    if v&0x9f000000==0x90000000 and v&31==r:break
    if v&0xfffffc1f==0xd65f0000:break
 return found
if __name__=='__main__':
 mode=sys.argv[1]; args=[int(x,16) for x in sys.argv[2:]]
 if mode=='dump':dump(*args)
 if mode=='refs':
  for a in args:
   print(hex(a),[(hex(b),hex(p),m,r) for b,p,m,r in refs(a)])
 if mode=='table':
  for a in args:
   print(hex(a),[hex(struct.unpack_from('<Q',raw,a+8*i)[0]) for i in range(16)])
