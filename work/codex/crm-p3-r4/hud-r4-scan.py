from pathlib import Path
import struct,json,sys
O=Path(__file__).parent;sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from capstone import *
from capstone.arm64_const import *
raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes();cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
def dis(a,b):return '\n'.join(f'{i.address:08X} {i.mnemonic:9s} {i.op_str}'for i in cs.disasm(raw[a:b],a))
def adr_refs(target):
 out=[]
 for pc in range(0,0x655850,4):
  w=struct.unpack_from('<I',raw,pc)[0]
  if w&0x9f000000!=0x90000000:continue
  imm=((w>>5)&0x7ffff)*4+((w>>29)&3)
  if imm&0x100000:imm-=0x200000
  if (pc&~4095)+(imm<<12)==target&~4095:out.append(pc)
 return out
def call_refs(target):
 out=[]
 for pc in range(0,0x655850,4):
  w=struct.unpack_from('<I',raw,pc)[0]
  if w&0x7c000000!=0x14000000:continue
  imm=w&0x3ffffff
  if imm&0x2000000:imm-=0x4000000
  if pc+imm*4==target:out.append(pc)
 return out
if __name__=='__main__':
 if sys.argv[1]=='dis':
  a,b=map(lambda x:int(x,16),sys.argv[2:4]);v=dis(a,b)
  if len(sys.argv)>4:(O/sys.argv[4]).write_text(v)
  print(v)
 elif sys.argv[1]=='refs':print([hex(v)for v in adr_refs(int(sys.argv[2],16))])
 elif sys.argv[1]=='calls':print([hex(v)for v in call_refs(int(sys.argv[2],16))])
 elif sys.argv[1]=='seed':
  for name,vals in [('marker_ofs',[500,0,0,262,-24,32,228,-24,29]),('ortho_rect',[0,0,512,448,0,1])]:
   p=struct.pack('<'+'f'*len(vals),*vals);s=0;hits=[]
   while (s:=raw.find(p,s))>=0:hits.append(hex(s));s+=4
   print(name,hits)
  for s in [b'D:/Bio4/Prog/objWep.cpp',b'CameraMove(): Fovy',b'GetScreenPos',b'Draw_Point',b'Draw_line2d']:
   start=0;hits=[]
   while (start:=raw.find(s,start))>=0:hits.append(hex(start));start+=1
   print(s,hits)
