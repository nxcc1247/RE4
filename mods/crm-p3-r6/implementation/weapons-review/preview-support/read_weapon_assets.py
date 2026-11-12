"""Read only requested original weapon archives; verify full IVFC hash chain."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


HERE=Path(__file__).resolve().parent
R3=HERE.parents[2]/'crm-p3-r3'
AS=R3/'animation-assets'
BLOCK=0x4000
ROOT=bytes.fromhex('D1B4B250D727D24548F765925BD51F915F4786C4E5ECCB78E87D99D2A9EEB2E5')
LEVELS=((0,0x4000),(0x4000,0x4000),(0x8000,0x4000),(0xc000,0x10000),(0x1c000,0x1818000))


def main():
    meta=(AS/'anim-r3-ivfc-hashes.bin').read_bytes()
    index={r['name']:r for r in json.loads((AS/'anim-r3-romfs-fileindex.json').read_text())}
    done=set()
    def verify(level,seq):
        if (level,seq) in done:return
        start,n=LEVELS[level]
        data=meta[start+seq*BLOCK:start+min((seq+1)*BLOCK,n)].ljust(BLOCK,b'\0')
        if level==0:
            assert seq==0 and hashlib.sha256(data).digest()==ROOT
        else:
            pstart=LEVELS[level-1][0]+32*seq
            assert hashlib.sha256(data).digest()==meta[pstart:pstart+32]
            verify(level-1,32*seq//BLOCK)
        done.add((level,seq))
    rows=[]
    for name in sys.argv[1:]:
        if name not in ('wep01','wep02','wep05','wep06','wep07','wep11','wep15','wep38'):
            raise ValueError(name)
        r=index[name+'.udas']; s=r['ncaoffset'];z=s+r['size']
        begin=s&-BLOCK;end=(z+BLOCK-1)&-BLOCK
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            file=Path(tmp)/'archive-aligned.bin'
            subprocess.run([str(Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'),'-NoProfile','-ExecutionPolicy','Bypass','-File',str(R3/'anim-r3-readromfs.ps1'),'-NcaOffset',str(begin),'-Count',str(end-begin),'-OutFile',str(file)],check=True,capture_output=True)
            data=file.read_bytes()
        leaves=[]
        for i in range(0,len(data),BLOCK):
            n=(begin+i-0x1850000)//BLOCK;where=LEVELS[-1][0]+n*32
            assert hashlib.sha256(data[i:i+BLOCK]).digest()==meta[where:where+32]
            verify(len(LEVELS)-1,n*32//BLOCK);leaves.append(n)
        blob=data[s-begin:z-begin]
        if name in ('wep07','wep11'):
            target=HERE.parents[1]/'preview-review'/('private-'+name+'.udas')
            if not target.is_file():
                target.parent.mkdir(parents=True,exist_ok=True)
                with tempfile.TemporaryDirectory(dir=target.parent) as staging:
                    complete=Path(staging)/target.name
                    complete.write_bytes(blob)
                    try:os.link(complete,target)
                    except FileExistsError:pass
            assert target.read_bytes()==blob
        else:
            target=HERE/('private-'+name+'.udas')
            target.write_bytes(blob)
        rows.append(dict(name=name,sha256=hashlib.sha256(blob).hexdigest(),bytes=len(blob),nca_offset=hex(s),ivfc_leaves=leaves))
    out=dict(passed=True,ivfc_root=ROOT.hex(),files=rows)
    (HERE/'weapon-resource-verification.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
    for r in rows:print(r['name'],r['sha256'],len(r['ivfc_leaves']))


if __name__=='__main__':main()
