"""Authenticate selected Switch RomFS ranges. Only hashes and skeleton metadata are reportable."""
from pathlib import Path
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=Path(r'D:\RE4');R3=ROOT/'work/codex/crm-p3-r3';A=R3/'animation-assets'
CACHE=HERE/'private';BLOCK=0x4000;ROM=0x1850000
IVFC=bytes.fromhex('D1B4B250D727D24548F765925BD51F915F4786C4E5ECCB78E87D99D2A9EEB2E5')
LAYERS=((0,0x4000),(0x4000,0x4000),(0x8000,0x4000),(0xc000,0x10000),(0x1c000,0x1818000))
INDEX=hashlib.sha256((A/'anim-r3-romfs-fileindex.json').read_bytes()).hexdigest()
def sha(data):return hashlib.sha256(data).hexdigest()
def u32(b,p):return struct.unpack_from('<I',b,p)[0]
def u64(b,p):return struct.unpack_from('<Q',b,p)[0]
def archive(name):
    blob=(CACHE/(name+'.udas')).read_bytes();off=u32(blob,0x2c);arc=blob[off:]
    count=u32(arc,0);assert 0<count<512
    entries=[u32(arc,16+4*i)for i in range(count)]
    assert all(16+count*4<=v<len(arc) for v in entries)
    return arc,entries
def skeleton(name,slot=4):
    raw,offsets=archive(name);model=raw[offsets[slot-4]:];count=model[0x29];start=u64(model,0);assert 0<count and start+16*count<=len(model)
    bones=[]
    for i in range(count):
        a=start+16*i;part,parent=model[a:a+2];assert parent==255 if i==0 else parent<i
        bones.append(dict(id=i,part=part,parent=parent,pos=struct.unpack_from('<3f',model,a+4)))
    return bones
def extract(names):
    CACHE.mkdir(exist_ok=True);meta=(A/'anim-r3-ivfc-hashes.bin').read_bytes();index=json.loads((A/'anim-r3-romfs-fileindex.json').read_text());seen=set()
    def auth(level,n):
        if (level,n) in seen:return
        start,size=LAYERS[level];block=meta[start+n*BLOCK:start+min((n+1)*BLOCK,size)].ljust(BLOCK,b'\0')
        digest=hashlib.sha256(block).digest()
        if level==0:assert n==0 and digest==IVFC
        else:
            pos=LAYERS[level-1][0]+32*n;assert digest==meta[pos:pos+32];auth(level-1,32*n//BLOCK)
        seen.add((level,n))
    rows=[]
    for name in names:
        if not re.fullmatch(r'(?:pl|wep)[0-9a-f]{2}',name):raise ValueError(name)
        found=[r for r in index if r['name']==name+'.udas'];assert len(found)==1
        ent=found[0];p=ent['ncaoffset'];z=p+ent['size'];start=p&-BLOCK;end=(z+BLOCK-1)&-BLOCK
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            aligned=Path(tmp)/'tmp.bin'
            subprocess.run([str(Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'),'-NoProfile','-ExecutionPolicy','Bypass','-File',str(R3/'anim-r3-readromfs.ps1'),'-NcaOffset',str(start),'-Count',str(end-start),'-OutFile',str(aligned)],check=True,capture_output=True)
            data=aligned.read_bytes()
        leaves=[]
        for i in range(0,len(data),BLOCK):
            leaf=(start+i-ROM)//BLOCK;pos=LAYERS[-1][0]+leaf*32
            assert hashlib.sha256(data[i:i+BLOCK]).digest()==meta[pos:pos+32],(name,leaf)
            auth(len(LAYERS)-1,32*leaf//BLOCK);leaves.append(leaf)
        blob=data[p-start:z-start];target=CACHE/ent['name']
        if target.exists():assert target.read_bytes()==blob
        else:target.write_bytes(blob)
        row=dict(name=name,romfs_parent=ent['parent'],nca_offset=hex(p),bytes=len(blob),sha256=sha(blob),ivfc_leaf_range=[leaves[0],leaves[-1]],ivfc_leaf_count=len(leaves))
        if name.startswith('pl'):
            bones=skeleton(name);row.update(body_arc=4,bones=len(bones),core= bones[:26],skeleton_sha256=sha(json.dumps(bones,separators=(',',':')).encode()))
        rows.append(row);print(name,len(blob),row.get('bones'))
    dest=HERE/'ada-assets.json';prev=json.loads(dest.read_text('utf-8'))['assets'] if dest.is_file() else []
    merged={row['name']:row for row in prev+rows};report=dict(index_sha256=INDEX,ivfc_root=IVFC.hex(),assets=[merged[k]for k in sorted(merged)])
    dest.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')

if __name__=='__main__':extract(sys.argv[1:])
