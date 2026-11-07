"""Verify owned installer evidence and emit an operator handoff; no device I/O."""
from pathlib import Path
from datetime import datetime,timezone,timedelta
import hashlib,json
O=Path(__file__).parent
R3=Path(r'D:\RE4\mods\crm-p3-r3')
R4=Path(r'D:\RE4\mods\crm-p3-r4')
receipt=Path(r'D:\RE4\work\codex\crm-p3-r3\deployments\20261106-014457-d09cf9ce\receipt.json')
latest=receipt.parent.parent/'latest-receipt.txt'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
load=lambda n:read(O/n)
candidate=O/'installer-r4-manage-candidate.ps1'
base=(R3/'manage-crm-p3.ps1').read_bytes()
assert sha(R3/'manage-crm-p3.ps1')=='42a82287466c5cd09ff1bcdc1d4d453bf3d9d8ece0b276807e7925e7bc4284e1'
assert sha(R3/'manifest.json')=='8e4462f91bc89950f0f69f3a942cb75bfba1cea226d625547a6cc8bbbf1f1544'
assert candidate.read_bytes()==base.replace(b'crm-p3-r3',b'crm-p3-r4').replace(b'P3R3',b'P3R4').replace(b'CRM3R3',b'CRM3R4')
assert candidate.read_bytes().startswith(b'\xef\xbb\xbf')
body=candidate.read_text(encoding='utf-8-sig')
assert body.count('-ComObject')==1 and '$shellMtp=New-Object -ComObject Shell.Application' in body
assert body.index('if ($ValidateOnly)')<body.index('$shellMtp=New-Object')
f=load('installer-r4-results.json');u=load('installer-r4-upgrade-results.json');p=load('installer-r4-preflight-results.json');v=load('installer-r4-unverified-results.json')
assert f['passed'] and f['count']==91 and f['production_payload_bytes_tested']
assert f['installer_sha256']==sha(candidate) and f['test_sha256']==sha(O/'installer-r4-tests.ps1')
assert f['real_com_calls']==0 and not f['real_device_access']
assert u['Passed'] and u['R4ProductionBytesTested'] and u['InstalledReceiptCloned']
assert len(u['Cases'])==2 and u['RealCOMCalls']==0 and not u['RealDeviceAccess']
for s in u['SourceIdentities']:
    assert sha(Path(s['Path']))==s['SHA256'],s['Role']
assert p['Passed'] and len(p['Cases'])==2 and p['InstallerSHA256']==sha(candidate)
assert p['ScriptSHA256']==sha(O/'installer-r4-preflight.ps1')
for c in p['Cases']:assert c['Result']['Validated'] and not c['Result']['TransportOpened'] and len(c['Result']['Modules'])==4
assert v['Passed'] and len(v['Cases'])==2 and v['TransportCalls']==0 and v['InstallerSHA256']==sha(candidate)
assert receipt.resolve()==Path(latest.read_text(encoding='utf-8-sig').strip()).resolve()
live=read(receipt)
assert live['Id']=='346ca588b8554bafa1d45dfdd17ac059' and live['State']=='installed-and-readback-verified'
assert live['ManifestSHA256']==sha(R3/'manifest.json') and len(live['Baseline'])==5 and len(live['Modules'])==4
assert u['InstalledReceiptSourceSHA256']==sha(receipt)
baseline=[]
for x in live['Baseline']:
    q=Path(x['Backup']);assert sha(q)==x['SHA256'] and q.stat().st_size==x['Bytes']
    baseline.append({k:x[k] for k in ('Module','Folder','ActualName','SHA256','Bytes','DisabledName')})
for c in u['Cases']:
    assert c['Passed'] and len(c['FinalActive'])==5 and len(c['DirectUpgradeRejections'])==2
    assert all(x['DeviceMutations']==0 for x in c['DirectUpgradeRejections'])
    for field in ('P3Receipt','R1Receipt'):
        rr=c[field];assert rr['State']=='baseline-restored' and len(rr['Baseline'])==5
        assert sorted((x['Module'],x['Folder'],x['ActualName'],x['SHA256']) for x in rr['Baseline'])==sorted((x['Module'],x['Folder'],x['ActualName'],x['SHA256']) for x in live['Baseline'])
    assert c['P3Receipt']['Id']==live['Id']
source_manifest_sha=sha(R4/'manifest.json');assert source_manifest_sha==f['source_manifest_sha256']==v['ManifestSHA256']
assert source_manifest_sha=='957f2629f5d61eed6a565473652e8a5972050d2f9d5fb927b0ec4da0f58d301c'
prod=read(R4/'manifest.json')
mods=[]
for x in prod['modules']:
    q=R4/x['patch_file'];assert sha(q)==x['patch_sha256'] and q.stat().st_size==x['patch_size']
    mods.append({k:x[k] for k in ('name','patch_file','patch_sha256','patch_size')})
actual=[]
for n in ('reload-r4-auto-actual-results.json','reload-r4-dispatch-actual-results.json','reload-r4-entry-ips-results.json'):
    z=load(n);assert z['status']=='PASS' and z['actual_package']['manifest_sha256']==source_manifest_sha
    actual.append({'file':n,'sha256':sha(O/n),'counts':z.get('counts',{'entry_cases':z.get('entry_cases'),'actual_native_ammo_cases':z.get('actual_native_ammo_cases'),'active_reload_ready_reentry_rejected':z.get('active_reload_ready_reentry_rejected')})})
evidence=['installer-r4-results.json','installer-r4-upgrade-results.json','installer-r4-preflight-results.json','installer-r4-unverified-results.json']
report=dict(passed=True,reviewed_at=datetime.now(timezone(timedelta(hours=8))).isoformat(),candidate=str(candidate),candidate_sha256=sha(candidate),candidate_utf8_bom=True,identity_only_change_from_frozen_r3=True,source_r3_installer_sha256=sha(R3/'manage-crm-p3.ps1'),source_r3_manifest_sha256=sha(R3/'manifest.json'),source_r4_manifest_sha256=source_manifest_sha,source_r4_offline_verified=prod['offline_verified'],source_r4_modules=mods,installed_receipt=str(receipt),installed_transaction=live['Id'],installed_receipt_sha256=sha(receipt),latest_receipt_unchanged=True,original_five=baseline,tests=dict(fault_cases=91,installed_receipt_clone_upgrade_cases=2,direct_upgrade_rejections=4,native_windows_ps51_preflight_cases=2,unverified_manifest_rejections=2,real_com_calls=0,real_device_access=False),formal_manifest_validated=not u['ManifestPreparationOnly'],production_ips_bytes_tested=True,prepared_test_manifest_explicit=True,actual_short_regression=actual,evidence={n:sha(O/n) for n in evidence},limitations=['R4 source manifest remains offline_verified=false; test-local prepared manifests carry test_fixture_only=true. Formal production manifest needs its own preflight and upgrade pass after the parent freezes it.','MTP has no multi-file atomic commit. Installer implements staged verified activation with main last, per-file readback and receipt-driven recovery; local receipt writes are atomic.','Fake filesystem transport does not establish physical USB/MTP timing or power-loss safety.','Receipt Backups are verified audit copies; rollback restores exact disabled on-device files by verified rename, and refuses to invent/overwrite missing or changed rollback sources.','No real device COM, deployment, frozen R3 mutation, payload/manifest mutation, or Git operation performed.'])
(O/'installer-r4-review.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
text=f'''R4 installer candidate and upgrade review — PASS (offline simulation only)

Candidate: {candidate}
SHA256: {sha(candidate)}
Encoding: UTF-8 BOM retained, tested in Windows PowerShell {f['powershell_version']}.
Only R3→R4 identity/default-record-directory/transaction-prefix substitutions;
installer logic is byte-equivalent to frozen R3 after reversing those substitutions.

Checks completed:
- 91 failure/rename-interruption/readback/receipt/foreign-file cases with exact R4 IPS bytes.
- Real installed transaction {live['Id']} reconstructed from its immutable receipt,
  five verified backup files and four frozen R3 payloads in a guarded fake device tree.
- Two hidden-extension modes: exact R3 rollback of five files -> four-module R4
  install/readback -> exact R4 rollback of the same five paths, names and hashes.
- Four direct R4-over-R3 attempts rejected before upload or rename.
- Windows PowerShell 5.1 native -File ValidateOnly, default and explicit manifest,
  from C:\\; no transport opened.
- Unmodified unverified source manifest rejects both ValidateOnly and Install
  before transport. No real COM or device operation was made.

Source manifest: {source_manifest_sha}
It still has offline_verified=false. Simulation used an explicitly test-only,
locally prepared manifest copy containing exact source IPS files. This is not a
claim that the formal production manifest has passed installation preflight.
After parent offline freeze, rerun the supplied upgrade/preflight scripts against
the frozen production manifest WITHOUT -AllowUnverifiedCopy / -AllowTestFixture.

Transaction semantics:
Stage all four inactive payloads and verify readback first. Disable original main
before original helpers. Activate RTLD -> SDK -> subSDK -> main, rechecking the
active set before every dependent activation. Rollback disables new main first,
then helpers, restores original helpers and original main last, and verifies the
exact five-file baseline. Unknown content, foreign active modules, lost sources,
case collisions or mismatched receipts stop rather than overwrite or guess.
Only local receipt writes are atomic; USB/MTP multi-file activation is ordered,
verified and recoverable, not a device-wide atomic primitive.

Original R3 receipt and latest pointer remain unchanged. Backup copies are audit
evidence; restoring uses the disabled device files, not blind copy-overwrite.
Read installer-r4-commands.txt for validation and future operator commands.

Latest short actual-code regressions were rerun against {source_manifest_sha}:
269056 dispatcher predicates, 1152 producer/move/pointer cases, 144 gyro cases;
1536 frozen-vector selectors, 8 invalid vectors, 6 race resets, 720 combo frames;
512 B-entry cases, 32 native-ammo cases and 32 active-reload reentry rejections.
Unrelated previous layer/rate long results retain their original manifest binding.
'''
(O/'installer-r4-review.txt').write_text(text,encoding='utf-8-sig')
print(json.dumps({k:report[k] for k in ('passed','candidate_sha256','source_r4_manifest_sha256','formal_manifest_validated','tests')},indent=2))
