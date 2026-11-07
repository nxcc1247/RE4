"""Prepare reviewable DS2 -> DS3-HAND files only. No device access."""
from pathlib import Path
import hashlib,json
ROOT=Path('D:/RE4');HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'crm-p4-ds2';W=HERE.parent/'crm-p4-ds3-hand'
SRC=Path('D:/CodexWork/RE4DS/candidate-ds3-hand-01');DEST=ROOT/'mods/crm-p4-ds3-hand'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_text('utf-8-sig'))
receipt=OLD/'deployments/20261107-150221-2ec10d86/receipt.json'
r=read(receipt)
assert r['State']=='installed-and-readback-verified' and r['Id']=='7850b33a1b564f22aecfcf661c511f45'
oldbind=read(OLD/'deployment-binding.json')
assert sha(OLD/'manage-ds2.ps1')==oldbind['manager_sha256']
manifest=read(SRC/'manifest.json');prior=read(ROOT/'mods/crm-p4-ds2/manifest.json')
assert manifest['id']=='RE4-CRM-P4-DS3-HAND' and manifest['wall_fix_included'] is False
W.mkdir(exist_ok=True);(W/'evidence').mkdir(exist_ok=True);DEST.mkdir(exist_ok=True)
for name in ['manifest.json','layout.json']+[m['patch_file'] for m in manifest['modules']]:
    out=DEST/name
    assert not out.exists() or out.read_bytes()==(SRC/name).read_bytes()
    out.write_bytes((SRC/name).read_bytes())
for m in manifest['modules']:assert sha(DEST/m['patch_file'])==m['patch_sha256']
def names(s):
    return s.replace('P4-DS2','P4-__NEW__').replace('P4-DS1','P4-DS2').replace('P4-__NEW__','P4-DS3-HAND').replace('CRM4DS2','CRM4DS3HAND')
s=names((OLD/'manage-ds2.ps1').read_text('utf-8-sig'))
changes={
    'crm-p4-ds2':'crm-p4-ds3-hand',
    sha(ROOT/'mods/crm-p4-ds2/manifest.json'):sha(DEST/'manifest.json'),
    oldbind['baseline_receipt_sha256']:sha(receipt),
    '249a05ce9cc984e784e276f8daa3f612698e2d93d944750b3e09629f49c94154':'934319dc2d3eda524c73feb7d83163cb2e3d6e5ecf4bc67e693db5d7dff66968',
    'Bytes=85738':'Bytes=85236'}
for a,b in changes.items():
    assert a in s,a
    s=s.replace(a,b)
(W/'manage-ds3-hand.ps1').write_text(s,encoding='utf-8-sig')
s=names((OLD/'deploy-ds2.ps1').read_text('utf-8-sig'))
s=s.replace('manage-ds2.ps1','manage-ds3-hand.ps1')
s=s.replace('DS1 installation','DS2 installation').replace('ac1d04bf3db942d498286e904019d2e5',r['Id'])
s=s.replace("    $active=@(ReadJson (Join-Path (Split-Path $result.Receipt) 'post-install-status.json') | Where-Object {$_.Active})", "    $inventory=ReadJson (Join-Path (Split-Path $result.Receipt) 'post-install-status.json')\n    $active=@($inventory | Where-Object {$_.Active})")
(W/'deploy-ds3-hand.ps1').write_text(s,encoding='utf-8-sig')
binding=dict(manifest_sha256=sha(DEST/'manifest.json'),manager_sha256=sha(W/'manage-ds3-hand.ps1'),
    template_sha256=sha(OLD/'manage-ds2.ps1'),baseline_receipt=str(receipt),baseline_receipt_sha256=sha(receipt),
    candidate=str(DEST),baseline='RE4-CRM-P4-DS2')
(W/'deployment-binding.json').write_text(json.dumps(binding,indent=2)+'\n')
s=(OLD/'test_deployment.ps1').read_text('utf-8-sig')
s=s.replace('crm-p4-ds1','crm-p4-ds2').replace('candidate-ds2-02','candidate-ds3-hand-01')
s=s.replace('deploy-ds2.ps1','deploy-ds3-hand.ps1').replace('manage-ds2.ps1','manage-ds3-hand.ps1')
s=s.replace('20261107-135940-d9fd9013','20261107-150221-2ec10d86')
s=s.replace("$root=Join-Path $PSScriptRoot ('fixture-'", "$fixtureParent='D:\\CodexWork\\RE4DS'\n$root=Join-Path $fixtureParent ('fixture-'")
s=s.replace('[IO.Path]::GetFullPath($PSScriptRoot)', '[IO.Path]::GetFullPath($fixtureParent)')
s=s.replace('catch{$failed=$true}', 'catch{$failed=$true;$failure=$_}')
s=s.replace("Assert (-not $failed) 'Install failed'", 'if($failed){throw $failure}')
(W/'test_deployment.ps1').write_text(s,encoding='utf-8-sig')
(DEST/'.gitattributes').write_text('*.ips binary\n*.json -text\n')
print('Prepared local transaction files only',W,sha(DEST/'manifest.json'))
