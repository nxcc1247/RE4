import struct,json, pathlib,sys
targets=tuple(int(x,16) for x in sys.argv[1:]) or (0xb25da8,0xb25dd0,0xb25d78)
d=pathlib.Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
def sx(v,n):return v-(1<<n) if v&(1<<(n-1)) else v
hits=[]
for pc in range(0,0x655850,4):
 w=struct.unpack_from('<I',d,pc)[0]
 if w&0x9f000000 != 0x90000000:continue
 p=(pc&~4095)+(sx(((w>>5&0x7ffff)<<2)|(w>>29&3),21)<<12)
 if p not in (0xb25000,0x124e000,0x11c7000):continue
 rd=w&31
 for q in range(pc+4,min(pc+36,0x655850),4):
  v=struct.unpack_from('<I',d,q)[0]
  if v&0xffc00000==0xf9400000 and (v>>5&31)==rd:
   a=p+(v>>10&4095)*8
   if a in targets:hits.append({'adrp':hex(pc),'load':hex(q),'slot':hex(a),'dest':v&31})
   break
pathlib.Path(r'D:\RE4\work\codex\refs-'+hex(targets[0])+'.json').write_text(json.dumps(hits,indent=2))
for slot in targets:
 h=[x for x in hits if int(x['slot'],16)==slot]
 print(hex(slot),'count',len(h))
 print(' '.join(x['load'] for x in h if 0x2e0000<int(x['load'],16)<0x340000))
