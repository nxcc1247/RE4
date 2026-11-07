"""Prepare DS3-HAND -> DS4 transaction; no device access."""
from pathlib import Path
import hashlib,json
ROOT=Path('D:/RE4');HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'crm-p4-ds3-hand';OUT=HERE.parent/'crm-p4-ds4'
SRC=Path('D:/CodexWork/RE4DS/candidate-ds4-01');DEST=ROOT/'mods/crm-p4-ds4'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_text('utf-8-sig'))
receipt=OLD/'deployments/20261107-165211-d63ea4f6/receipt.json'
prior=read(OLD/'deployment-binding.json');r=read(receipt);man=read(SRC/'manifest.json')
assert r['Id']=='a8275b7f7419498389a304e04161aca3' and r['State']=='installed-and-readback-verified'
assert sha(OLD/'manage-ds3-hand.ps1')==prior['manager_sha256']
OUT.mkdir(exist_ok=True);(OUT/'evidence').mkdir(exist_ok=True);DEST.mkdir(exist_ok=True)
for n in ['manifest.json','layout.json']+[m['patch_file'] for m in man['modules']]:
    target=DEST/n;assert not target.exists() or target.read_bytes()==(SRC/n).read_bytes()
    target.write_bytes((SRC/n).read_bytes())
for m in man['modules']:assert sha(DEST/m['patch_file'])==m['patch_sha256']
def names(s):
    return s.replace('P4-DS3-HAND','P4-__NEW__').replace('P4-DS2','P4-DS3-HAND').replace('P4-__NEW__','P4-DS4').replace('CRM4DS3HAND','CRM4DS4')
s=names((OLD/'manage-ds3-hand.ps1').read_text('utf-8-sig'))
for a,b in {'crm-p4-ds3-hand':'crm-p4-ds4',prior['manifest_sha256']:sha(DEST/'manifest.json'),
            prior['baseline_receipt_sha256']:sha(receipt),
            '934319dc2d3eda524c73feb7d83163cb2e3d6e5ecf4bc67e693db5d7dff66968':'60bc9b0f3eb58577cce28cf6bf8268fe4083ddf85cb8679129d81da34faa7060',
            'Bytes=85236':'Bytes=87372'}.items():
    assert a in s,a;s=s.replace(a,b)
(OUT/'manage-ds4.ps1').write_text(s,encoding='utf-8-sig')
s=names((OLD/'deploy-ds3-hand.ps1').read_text('utf-8-sig')).replace('manage-ds3-hand.ps1','manage-ds4.ps1')
s=s.replace('DS2 installation','DS3-HAND installation').replace('7850b33a1b564f22aecfcf661c511f45',r['Id'])
(OUT/'deploy-ds4.ps1').write_text(s,encoding='utf-8-sig')
binding=dict(manifest_sha256=sha(DEST/'manifest.json'),manager_sha256=sha(OUT/'manage-ds4.ps1'),
    template_sha256=sha(OLD/'manage-ds3-hand.ps1'),baseline_receipt=str(receipt),baseline_receipt_sha256=sha(receipt),
    candidate=str(DEST),baseline='RE4-CRM-P4-DS3-HAND')
(OUT/'deployment-binding.json').write_text(json.dumps(binding,indent=2)+'\n')
s=(OLD/'test_deployment.ps1').read_text('utf-8-sig')
s=s.replace('mods\\crm-p4-ds2','mods\\crm-p4-ds3-hand').replace('candidate-ds3-hand-01','candidate-ds4-01')
s=s.replace('deploy-ds3-hand.ps1','deploy-ds4.ps1').replace('manage-ds3-hand.ps1','manage-ds4.ps1')
s=s.replace('crm-p4-ds2\\deployments\\20261107-150221-2ec10d86','crm-p4-ds3-hand\\deployments\\20261107-165211-d63ea4f6')
(OUT/'test_deployment.ps1').write_text(s,encoding='utf-8-sig')
(DEST/'.gitattributes').write_text('*.ips binary\n*.json -text\n')
print('Prepared local DS4 transaction',sha(DEST/'manifest.json'))
