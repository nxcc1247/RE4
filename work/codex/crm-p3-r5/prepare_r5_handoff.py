"""Create exact operator handoff for a frozen R5 release; no device access."""
from pathlib import Path
import hashlib
import json
import re

O = Path(__file__).resolve().parent
OLD = O.parent/'crm-p3-r4'
MOD = Path(r'D:\RE4\mods\crm-p3-r5')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
write = lambda p,v: p.write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
release = json.loads((O/'release.json').read_text(encoding='utf-8'))
frozen = json.loads((MOD/'FROZEN.json').read_text(encoding='utf-8'))
assert release['offline_verified'] and not release['hardware_verified']
assert sha(MOD/'manifest.json') == release['manifest_sha256'] == frozen['manifest_sha256']
for n,h in frozen['files'].items(): assert sha(MOD/n) == h, n
receipt = OLD/'deployments/20261106-034912-5d221730/receipt.json'
previous = json.loads(receipt.read_text(encoding='utf-8-sig'))
assert previous['Id'] == 'af4cc0a3a6114a899bf7f1071e759244' and previous['State'] == 'installed-and-readback-verified'

mapping = {
    'crm-p3-r4':'crm-p3-r5','crm-p3-r3':'crm-p3-r4',
    'R4':'R5','R3':'R4','r4-':'r5-','r3-':'r4-',
    '20261106-014457-d09cf9ce':'20261106-034912-5d221730',
    '346ca588b8554bafa1d45dfdd17ac059':'af4cc0a3a6114a899bf7f1071e759244',
    '8e4462f91bc89950f0f69f3a942cb75bfba1cea226d625547a6cc8bbbf1f1544':'3b02e1d552a6cf73d2885fbb38b0ba76d5d7010bdd696e210733ff23052c4622',
    '42a82287466c5cd09ff1bcdc1d4d453bf3d9d8ece0b276807e7925e7bc4284e1':'a80cc3fc6a7331e27026090e6ab24faf601b15e2ba1507f59e180ac6dd10581d',
    '3b02e1d552a6cf73d2885fbb38b0ba76d5d7010bdd696e210733ff23052c4622':release['manifest_sha256'],
    'a80cc3fc6a7331e27026090e6ab24faf601b15e2ba1507f59e180ac6dd10581d':release['installer_sha256'],
}
s = (OLD/'deploy_r4_session.ps1').read_text(encoding='utf-8-sig')
pattern = re.compile('|'.join(re.escape(k) for k in sorted(mapping,key=len,reverse=True)))
s = pattern.sub(lambda m: mapping[m.group(0)],s)
script = O/'deploy_r5_session.ps1'
script.write_text(s,encoding='utf-8-sig',newline='\r\n')
assert 'RollbackR4' in s and 'InstallR5' in s and 'VerifyR5' in s
assert str(receipt) in s and release['manifest_sha256'] in s

plan = dict(version='RE4-CRM-P3R5',status='frozen offline verified; ready for installer handoff',
    current_installed_version='RE4-CRM-P3R4',current_installed_transaction=previous['Id'],
    previous_receipt=str(receipt),previous_receipt_sha256=sha(receipt),previous_manifest_sha256=previous['ManifestSHA256'],
    bundle=str(MOD),manifest_sha256=release['manifest_sha256'],installer_sha256=release['installer_sha256'],
    archive=release['archive'],archive_sha256=release['zip_sha256'],modules=release['modules'],
    script=str(script),script_sha256=sha(script),requires_windows_powershell_5_1=True,
    stages=['Preflight','RollbackR4','InstallR5','VerifyR5'],
    baseline='Exactly the five paths/names/hashes in the installed R4 receipt; no graphics patch activation',
    owner='Little Code Sauce / dedicated installation chat; no concurrent device writes',
    install_chat_id='01a1ad39-dc5b-7030-bdf1-2081b9d5f34d',
    direct_chat_message_delivered=False,coordination='COLLAB.md shared log; target chat not readable by read_thread in this session',
    prerequisites=['User completely exits RE4 and opens DBI MTP','Read latest COLLAB and inspect any existing current-upgrade session before writing'],
    recovery='On interruption inspect the same session and installer receipt; do not layer another version or create a second transaction',
    hardware_checklist=str(O/'TEST-CHECKLIST.txt'),offline_verified=True,hardware_verified=False,device_changes=False)
write(O/'deployment-plan.json',plan)
write(O/'installation-handoff.json',plan)
print(json.dumps({k:plan[k] for k in ('status','bundle','manifest_sha256','script','script_sha256','device_changes')},indent=2))
