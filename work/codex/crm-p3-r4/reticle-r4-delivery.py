"""Owned HUD evidence index; never modifies shared sources or production package."""
from pathlib import Path
import json,hashlib,sys
O=Path(__file__).parent;sys.path.insert(0,str(O))
from asm_util import assemble
sha=lambda b:hashlib.sha256(b).hexdigest()
source=(O/'reticle-r4-main.S').read_bytes()
assert sha(source)=='2ba7ac26d4ae2053b862101301a5c290a9a921cb9dfee13dec28a89117fe8681'
code,symbols=assemble([source.decode()],0x2300000,{'crm_gate':0x2370000})
(O/'reticle-r4-main.bin').write_bytes(code)
(O/'reticle-r4-symbols.json').write_text(json.dumps(symbols,indent=2))
raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
out={'candidate_frozen':True,'source_sha256':sha(source),'reference_bytes':len(code),'reference_bin_sha256':sha(code),'reference_origin':'0x2300000','reference_only':True,
 'state':{'start':'0xB2CC40','end_exclusive':'0xB2CC70','used_bytes':32,'reserved_bytes':48},
 'hooks':[{'flat':hex(a),'ips':hex(a+0x100),'original_hex':raw[a:a+4].hex(),'new_kind':k,'symbol':s}for a,k,s in [(0x2e89f0,'B','reticle_publish'),(0x21d278,'BL','reticle_camera_tail')]],
 'tests':{},'files':{}}
for stem in ('hud-r4-native','hud-r4-gate','hud-r4-frame'):
 for suffix in ('-results.json','-actual-results.json'):
  p=O/(stem+suffix)
  if p.exists():
   b=p.read_bytes();r=json.loads(b)
   out['tests'][p.name]={'sha256':sha(b),'passed':r.get('passed'),'source_sha256':r.get('source_sha256'),'actual_ips':r.get('actual_ips',False)}
   if r.get('actual_ips'):out['tests'][p.name]['artifacts']=r['artifacts']
for n in ('reticle-r4-main.S','reticle-r4-main.bin','reticle-r4-symbols.json','reticle-r4-handoff.txt','hud-r4-native-test.py','hud-r4-gate-test.py','hud-r4-frame-test.py','hud-r4-islands-review.py','hud-r4-islands-review-results.json','reticle-r4-delivery.py'):
 out['files'][n]=sha((O/n).read_bytes())
(O/'reticle-r4-delivery.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps({k:v for k,v in out.items()if k not in ('tests','files')},indent=2))
