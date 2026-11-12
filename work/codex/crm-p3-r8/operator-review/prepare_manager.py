"""Derive the R8 transaction manager from the exact frozen R7 manager."""
import hashlib
import json
import re
from pathlib import Path

HERE=Path(__file__).resolve().parent
R7=Path(r'D:\RE4\mods\crm-p3-r7')
RECEIPT=Path(r'D:\RE4\work\codex\crm-p3-r7\deployments\20261106-172116-b2a7ee94\receipt.json')
MAN7='188aca52aa2d3d02678887cbb32861c459c727312667df14c72338384d069acf'
MGR7='406429fc07d2d6633c1edd4787cac10efa0f687ce469a8f37069605c59dc19d1'
REC7='75cf55210690b1a626547eb2c04083c8869b1e9dc758fe00702f81e20c0a43c9'

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    source=R7/'manage-crm-p3.ps1';manifest=R7/'manifest.json'
    assert sha(source)==MGR7 and sha(manifest)==MAN7 and sha(RECEIPT)==REC7
    m=json.loads(manifest.read_text('utf-8-sig'));r=json.loads(RECEIPT.read_text('utf-8-sig'))
    assert r['Id']=='b3204944b31746c499cc21d8dac70361' and r['State']=='installed-and-readback-verified' and r['ManifestSHA256']==MAN7 and len(r['Modules'])==4
    s=source.read_text('utf-8-sig');s=s.replace('crm-p3-r7','crm-p3-r8')
    s=re.sub(r'R[67]',lambda x:{'R6':'R7','R7':'R8'}[x[0]],s)
    # R6, R7 and R8 share the same active modules and must all acquire the original lock.
    s=s.replace('Local\\RE4-R7-Upgrade','Local\\RE4-R6-Upgrade')
    prior='dd4c7f4c666302c0163e224ab51cd57223766e501ea16068534879dd2e679287'
    assert s.count(prior)==1;s=s.replace(prior,REC7)
    rows=[]
    for mod in m['modules']:
        item=next(e for e in r['Modules'] if e['Name']==mod['name'])
        assert item['File']==mod['patch_file'] and item['SHA256']==mod['patch_sha256'] and item['Bytes']==mod['patch_size']
        rows.append("    '%s'=[pscustomobject]@{File='%s';SHA256='%s';Bytes=%d}"%(mod['name'],item['File'],item['SHA256'],item['Bytes']))
    a=s.index('$previousFiles=@{');b=s.index('function Assert-AllowedMultiplicity',a)
    s=s[:a]+'$previousFiles=@{\n'+'\n'.join(rows)+'\n}\n'+s[b:]
    target=HERE/'manage-crm-p3.ps1';target.write_text(s,encoding='utf-8-sig',newline='\r\n')
    print(sha(target))

if __name__=='__main__':main()
