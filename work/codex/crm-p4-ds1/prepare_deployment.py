"""Derive a new transaction manager bound to the restored P4R1 and DS1 payload."""
from pathlib import Path
import hashlib
import json

ROOT = Path(r'D:\RE4')
WORK = Path(__file__).resolve().parent
CANDIDATE = ROOT / 'mods/crm-p4-ds1'
sha = lambda data: hashlib.sha256(data).hexdigest()
source = (ROOT/'work/codex/crm-p4-r2-test/manage-test.ps1').read_bytes()
assert sha(source) == '2cc03f7d38b15f5c4de21df4895ebe8cb1926fbdb517331018f83d7877651875'
manifest_hash = sha((CANDIDATE/'manifest.json').read_bytes())
receipt = ROOT/'work/codex/crm-p4-r2-test/deployments/20261107-011925-b81678b4/receipt.json'
receipt_hash = sha(receipt.read_bytes())
assert receipt_hash == 'a7f1ab6038bec947097f2a1bdd603b285c542fd81d4d244cfb936e8acbe2dd95'
assert json.loads(receipt.read_bytes())['State'] == 'baseline-restored'
text = source.decode('utf-8-sig')
replacements = {
    'crm-p4-r2-test\\deployments': 'crm-p4-ds1\\deployments',
    'P4R2-Test': 'P4-DS1',
    'CRM4R2T': 'CRM4DS1',
    '0aa90e0035516bd03e4d79f4d9e96b2f60ba0b645f76c8080beb9af92bbdc1ba': manifest_hash,
    '27af7e2df53347ce03b3d8d17611779e6ca3382c80990795fe94e488acf872b5': receipt_hash,
    'verified P4R1 installation receipt': 'verified P4R1 restoration receipt',
}
for old,new in replacements.items():
    assert old in text, old
    text = text.replace(old,new)
manager = text.encode('utf-8-sig')
(WORK/'manage-ds1.ps1').write_bytes(manager)
(WORK/'deployment-binding.json').write_text(json.dumps({
    'manifest_sha256': manifest_hash, 'manager_sha256': sha(manager),
    'template_sha256': sha(source), 'baseline_receipt': str(receipt),
    'baseline_receipt_sha256': receipt_hash,
    'candidate': str(CANDIDATE), 'baseline': 'RE4-CRM-P4R1',
},indent=2),encoding='utf-8')
