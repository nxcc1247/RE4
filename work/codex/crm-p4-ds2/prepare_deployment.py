"""Prepare a DS1 -> DS2 transaction manager, keeping its audited transfer/rollback code."""
from pathlib import Path
import json,hashlib,shutil
ROOT=Path('D:/RE4');W=Path(__file__).resolve().parent;OLD=W.parent/'crm-p4-ds1'
SRC=Path('D:/CodexWork/RE4DS/candidate-ds2-02');DEST=ROOT/'mods/crm-p4-ds2'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
receipt=OLD/'deployments/20261107-135940-d9fd9013/receipt.json'
assert sha(receipt)=='8f49d4e58a87c5c5c189660cb14cce38d3b211837c04e333acf611e0826c3599'
r=load(receipt);assert r['State']=='installed-and-readback-verified' and r['Id']=='ac1d04bf3db942d498286e904019d2e5'
manifest=load(SRC/'manifest.json');prior=load(ROOT/'mods/crm-p4-ds1/manifest.json')
assert manifest['id']=='RE4-CRM-P4-DS2' and manifest['hardware_verified'] is False
for row in manifest['modules']:assert sha(SRC/row['patch_file'])==row['patch_sha256']
DEST.mkdir(exist_ok=True)
for name in ['manifest.json','layout.json']+[r['patch_file']for r in manifest['modules']]:
 dest=DEST/name
 assert not dest.exists() or dest.read_bytes()==(SRC/name).read_bytes(),dest
 dest.write_bytes((SRC/name).read_bytes())
template=OLD/'manage-ds1.ps1';assert sha(template)=='c4048f771baf98c29566f2c65e6ad3a6b605c896466a0e43d8aed600bd059d61'
s=template.read_text(encoding='utf-8-sig')
for a,b in [('crm-p4-ds1','crm-p4-ds2'),('P4-DS1','P4-DS2'),('CRM4DS1','CRM4DS2'),('P4R1','P4-DS1'),
 ('c024db115658171ad28f5d7cd1f769d7a00314163215328e2dda4631b5a21013',sha(DEST/'manifest.json')),
 ('a7f1ab6038bec947097f2a1bdd603b285c542fd81d4d244cfb936e8acbe2dd95',sha(receipt)),
 ('6cce83b6da72eb73a3dbff9cb5ab507b02061202794f0436eb7978e2a106e133','249a05ce9cc984e784e276f8daa3f612698e2d93d944750b3e09629f49c94154'),
 ('Bytes=83625','Bytes=85738'),('restoration receipt','installation receipt')]:
 assert a in s,a;s=s.replace(a,b)
(W/'manage-ds2.ps1').write_text(s,encoding='utf-8-sig')
s=(OLD/'deploy-ds1.ps1').read_text(encoding='utf-8-sig').replace('ds1','ds2').replace('P4-DS1','P4-DS2').replace('P4R1','P4-DS1')
s=s.replace("$base.State -ceq 'baseline-restored' -and $base.Id -ceq '5bb255ba12ab4846bf117001c2958167'", "$base.State -ceq 'installed-and-readback-verified' -and $base.Id -ceq 'ac1d04bf3db942d498286e904019d2e5'")
s=s.replace('Restored baseline receipt changed','DS1 installation receipt changed').replace('Baseline restoration not confirmed','DS1 installation not confirmed')
(W/'deploy-ds2.ps1').write_text(s,encoding='utf-8-sig')
binding=dict(manifest_sha256=sha(DEST/'manifest.json'),manager_sha256=sha(W/'manage-ds2.ps1'),template_sha256=sha(template),baseline_receipt=str(receipt),baseline_receipt_sha256=sha(receipt),candidate=str(DEST),baseline='RE4-CRM-P4-DS1')
(W/'deployment-binding.json').write_text(json.dumps(binding,indent=2)+'\n')
s=(OLD/'test_deployment.ps1').read_text(encoding='utf-8-sig').replace('crm-p4-r1','crm-p4-ds1').replace('candidate-camera-01','candidate-ds2-02').replace('ds1.ps1','ds2.ps1')
s=s.replace(r'D:\RE4\work\codex\crm-p4-r2-test\deployments\20261107-011925-b81678b4\receipt.json',str(receipt).replace('/','\\'))
(W/'test_deployment.ps1').write_text(s,encoding='utf-8-sig')
print('Prepared files only. No device access.',binding['manifest_sha256'])
