from pathlib import Path
import json,hashlib,difflib
O=Path(__file__).parent;OLD=O.parent/'crm-p3-r2'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(n):return json.loads((O/n).read_text(encoding='utf-8-sig'))
r=read('installer-r3-results.json');u=read('installer-r3-upgrade-results.json');p=read('installer-r3-preflight-results.json')
assert r['passed'] and r['count']==91 and r['installer_sha256']==sha(O/'installer-r3-manage.ps1')
assert u['Passed'] and len(u['Cases'])==2 and u['RealCOMCalls']==0 and not u['RealDeviceAccess']
assert p['Passed'] and not p['ProductionBytesTested']
assert any(x['SHA256']==sha(O/'installer-r3-manage.ps1') for x in u['SourceIdentities'])
assert all(len(c['Baseline'])==5 and len(c['FinalActive'])==5 for c in u['Cases'])
diff=''.join(difflib.unified_diff((OLD/'manage-crm-p3.ps1').read_text(encoding='utf-8-sig').splitlines(True),(O/'installer-r3-manage.ps1').read_text(encoding='utf-8-sig').splitlines(True),fromfile='frozen R2 installer',tofile='four-module R3 candidate'))
(O/'installer-r3.diff.txt').write_text(diff)
report={'passed':True,'installer_sha256':r['installer_sha256'],'base_installer_sha256':sha(OLD/'manage-crm-p3.ps1'),
 'tests':91,'powershell_version':r['powershell_version'],'upgrade_cases':2,'upgrade_direct_rejections':4,
 'production_R3_bytes_tested':False,'real_device_access':False,'baseline':'Exact five original P2/gyro paths/names/hashes; no active RTLD baseline',
 'rtld_build_id':'E701850BDB94823AFB3C0F133137832BF0E8D666000000000000000000000000',
 'activation':['rtld','sdk','subsdk0','main'],'deactivation':['main','subsdk0','sdk','rtld'],
 'files':{n:sha(O/n) for n in ('installer-r3-manage.ps1','installer-r3-tests.ps1','installer-r3-upgrade-test.ps1','installer-r3-preflight.ps1','installer-r3-prepare.py','installer-r3-results.json','installer-r3-upgrade-results.json','installer-r3-preflight-results.json')},
 'limitations':['MTP is a filesystem Shell test double; no device access or real disconnect/power-loss simulation.',
 'Receipt replacement is atomic locally; multi-file MTP activation is ordered and verified, not a device-wide atomic operation.',
 'Formal R3 payloads/manifest remain to be tested after offline freeze. This run uses actual frozen R2 and explicit synthetic valid four-module R3 IPS32 payloads.',
 'Recovery blocks if an unknown/conflicting active file appears; it never guesses, deletes, overwrites or restores main atop foreign RTLD.']}
(O/'installer-r3-review.json').write_text(json.dumps(report,indent=2)+'\n')
text='''R3 four-module installer — independent candidate delivery

Reviewed candidate installer-r3-manage.ps1 is ready for root adoption as manage-crm-p3.ps1.
Requires exactly main/sdk/subsdk0/rtld, manifest id RE4-CRM-P3R3, original title ID,
offline_verified=true and exact local payload size/SHA. RTLD build ID is
E701850BDB94823AFB3C0F133137832BF0E8D666000000000000000000000000.
No fixed pretend payload hash is introduced. Inventory covers all four identities,
including lower-case hexadecimal names and legal zero-tail abbreviations.

All four files stage under invalid names and are read back before any active file
changes. Original main is disabled first. Activation order is RTLD, SDK, subSDK, main;
each new active module must remain present and exact before dependent activation.
Final inventory permits exactly the four manifest payloads. Receipt is atomic on
the PC; four MTP renames cannot form one device-wide atomic operation.

Rollback disables main before any helpers, then subSDK, SDK, RTLD; restores original
helpers before main, requiring the exact expected RTLD set (zero for this baseline).
The same-hash duplicate exception remains exclusive to reviewed old SDK/subSDK.
Two old helper copies each plus P2 main are captured and restored by physical path,
actual filename and hash: exactly five files. Unknown RTLD, mixed revisions or a
tampered/new duplicate cannot become an automatically disabled baseline.

Windows PowerShell5.1 test results: 91 cases passed, including all four upload and
seven/nine rename stages, pre/post rename failures, retry rollback, five-file
baseline, RTLD missing/foreign/case collisions and caller parameter defaults.
Native powershell.exe -File ValidateOnly ran both default/explicit manifest from C:\\.
ExecutionPolicy Bypass was per process for these known local scripts; no machine
policy was changed. Child ValidateOnly reported TransportOpened=false.

installer-r3-upgrade-test.ps1 additionally passed two display modes using actual
frozen R2 installer/manifest/payloads plus explicit synthetic four-module R3 payloads.
Four direct R2-to-R3 overlay attempts rejected without mutation. Proper R2 rollback,
R3 install/idempotence, R3 rollback/idempotence restored the exact five original files.
No R2/R3 mixture appeared after any fake mutation. Formal R3 bytes are NOT yet verified.

After root freezes the actual R3 manifest, run:
powershell.exe -NoProfile -ExecutionPolicy Bypass -File installer-r3-preflight.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File installer-r3-upgrade-test.ps1 -NextInstaller D:\\RE4\\mods\\crm-p3-r3\\manage-crm-p3.ps1 -NextManifest D:\\RE4\\mods\\crm-p3-r3\\manifest.json
Require ProductionBytesTested / R3ProductionBytesTested true in those results before
claiming the release bundle was tested. Do not use -UseTestFixture in that release check.

Freeze integration changes remaining for root
- Use new R3 freeze/release paths, filenames, bundle id and receipt RecordRoot;
  the copied freeze_r2_release.py still points at R2 artifacts and old checks.
- Its installer assertion count67 must become this report's count91 (or the final
  suite count), and bind the adopted installer/source/test hashes.
- Replace old upgrade-r1-r2/preflight reports with installer-r3-upgrade-results.json
  and installer-r3-preflight-results.json; require true production byte flags.
- Old preflight hardcodes modules.Count==3. The owned R3 preflight checks all four.
- Old upgrade helper hardcodes three installed files and R1/R2 bundle identities.
  The owned R3 helper compares manifest count and audits R2 versus R3 across all four IDs.

No device was accessed by this agent. Only installer-r3-* candidates/reports and
uniquely named local fixture trees were written. Frozen R2 remains unchanged.
'''
(O/'installer-r3-review.txt').write_text(text,encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k!='files'},indent=2))
