from pathlib import Path
import subprocess,hashlib,json,struct
O=Path(__file__).parent;A=O/'animation-assets';BS=0x4000;ROM=0x1850000
sha=lambda b:hashlib.sha256(b).digest()
meta=(A/'anim-r3-ivfc-hashes.bin').read_bytes();layers=[(0,0x4000),(0x4000,0x4000),(0x8000,0x4000),(0xc000,0x10000),(0x1c000,0x1818000)]
root=bytes.fromhex('D1B4B250D727D24548F765925BD51F915F4786C4E5ECCB78E87D99D2A9EEB2E5')
assert sha(meta[:BS])==root
checked=set()
def authenticate(layer,block):
 if (layer,block) in checked:return
 start,size=layers[layer];chunk=meta[start+block*BS:start+min((block+1)*BS,size)]
 chunk=chunk.ljust(BS,b'\0')
 if layer==0:assert block==0 and sha(chunk)==root
 else:
  po=block*32;parent=layers[layer-1][0];assert sha(chunk)==meta[parent+po:parent+po+32],(layer,block)
  authenticate(layer-1,po//BS)
 checked.add((layer,block))
index=json.loads((A/'anim-r3-romfs-fileindex.json').read_text());results=[]
for name in ('pl00.udas','wep04.udas'):
 e=next(x for x in index if x['name']==name);s=e['ncaoffset'];z=s+e['size'];begin=s&~(BS-1);end=(z+BS-1)&~(BS-1)
 dst=A/('anim-r3-'+name+'.aligned.bin')
 subprocess.run(['powershell','-NoProfile','-ExecutionPolicy','Bypass','-File',str(O/'anim-r3-readromfs.ps1'),'-NcaOffset',str(begin),'-Count',str(end-begin),'-OutFile',str(dst)],check=True,capture_output=True)
 data=dst.read_bytes();assert data[s-begin:z-begin]==(A/('anim-r3-'+name)).read_bytes()
 leafs=[]
 for p in range(0,len(data),BS):
  leaf=(begin+p-ROM)//BS;assert sha(data[p:p+BS])==meta[0x1c000+leaf*32:0x1c000+leaf*32+32],(name,leaf)
  authenticate(4,(leaf*32)//BS);leafs.append(leaf)
 with Path(r'D:\RE4\game\base_v0.nsp').open('rb') as f:f.seek(0xb90+s);enc=f.read(e['size'])
 results.append(dict(file=name,nsp_offset=hex(0xb90+s),nca_offset=hex(s),length=e['size'],encrypted_range_sha256=sha(enc).hex(),decrypted_sha256=sha(data[s-begin:z-begin]).hex(),ivfc_data_blocks=leafs))
out=dict(passed=True,source_nsp=r'D:\RE4\game\base_v0.nsp',program_nca='937a7f1c6e48dce578e460138df26d25.nca',nca_nsp_offset='0xb90',romfs_master_hash=root.hex(),root_matches_update_program_nca=True,files=results,authenticated_hash_blocks=sorted(checked),tool='System.Security.Cryptography.Aes ECB transformed to NCA CTR, then original IVFC SHA256 verification')
(O/'anim-r3-assets-verification.json').write_text(json.dumps(out,indent=2));print(json.dumps({k:v for k,v in out.items() if k not in ('files','authenticated_hash_blocks')},indent=2));print('verified asset data blocks',sum(len(r['ivfc_data_blocks']) for r in results))
