"""Freeze tested R5 bytes in two stages; never builds or accesses a device."""
from pathlib import Path
from datetime import datetime, timezone, timedelta
import hashlib
import json
import shutil
import sys
import zipfile
from release_metadata_r5 import FEATURES, LIMITS, CONTROLS

O = Path(__file__).resolve().parent
OUT = Path(r'D:\RE4\mods\crm-p3-r5')
DELIVERY = Path(r'C:\Users\Administrator\Documents\Codex\2026-11-05\new-chat\outputs')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_text(encoding='utf-8-sig'))
write = lambda p,v: p.write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
now = lambda: datetime.now(timezone(timedelta(hours=8))).isoformat()

def copy(n,sub='evidence'):
    src = O/n
    dest = OUT/sub/n if sub else OUT/n
    dest.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(src,dest)

def check_report(name,script,m,tested):
    d = read(O/name)
    assert d.get('passed') is True or d.get('status') == 'PASS', name
    b = d.get('actual_package',d.get('artifacts',d.get('binding',d)))
    assert b['manifest_sha256'] == tested, name
    assert b.get('patch_sha256',b.get('module_patch_sha256')) == {x['name']:x['patch_sha256'] for x in m['modules']}, name
    for field in ('code_sha256','module_code_sha256'):
        if field in b: assert b[field] == {x['name']:x['code_sha256'] for x in m['modules']}, name
    hashes = [d.get('script_sha256'),b.get('script_sha256'),b.get('actual_runner_sha256'),d.get('runner_sha256'),b.get('runner_sha256')]
    # Some combined suites bind all their implementation and test sources.
    for field in ('source_sha256','source_hashes','test_source_sha256'):
        for source in (d,b):
            values = source.get(field,{})
            if isinstance(values,dict):
                if script in values: hashes.append(values[script])
                for n,h in values.items():
                    assert sha(O/n) == h, (name,n)
    assert sha(O/script) in hashes, ('missing current runner binding',name,script)
    for field in ('islands_sha256','island_map_sha256','islands_map_sha256'):
        if field in b: assert b[field] == sha(O/'r4-islands.json'), name

def prepare():
    assert not (OUT/'FROZEN.json').exists() and not (OUT/'PREPARED.json').exists()
    config = read(O/'release-checks.json')
    tested = config['tested_build_manifest_sha256']
    assert sha(OUT/'manifest.json') == tested
    m = read(OUT/'manifest.json')
    assert m['id'] == 'RE4-CRM-P3R5' and not m['offline_verified'] and not m['hardware_verified']
    assert len(config['actual_reports']) >= 12
    for name,script in config['actual_reports'].items():
        check_report(name,script,m,tested)
    for mod in m['modules']:
        p = OUT/mod['patch_file']
        assert sha(p) == mod['patch_sha256'] and p.stat().st_size == mod['patch_size']
    for n,h in m['assembly_sha256'].items(): assert sha(O/n) == h, n
    installer = sha(O/'manage-crm-p3.ps1')
    assert installer == config['installer_sha256']
    fault = read(O/'installer-r5-results.json')
    assert fault['passed'] and fault['count'] == 91 and fault['production_payload_bytes_tested']
    assert fault['source_manifest_sha256'] == tested and fault['installer_sha256'] == installer
    assert fault['real_com_calls'] == 0 and not fault['real_device_access']
    rejected = read(O/'installer-r5-unverified-results.json')
    assert rejected['Passed'] and rejected['TransportCalls'] == 0 and rejected['ManifestSHA256'] == tested
    assert sha(Path(r'D:\RE4\mods\crm-p3-r4\manifest.json')) == config['previous_manifest_sha256']
    assert sha(Path(r'D:\RE4\mods\crm-p3-r4\manage-crm-p3.ps1')) == config['previous_installer_sha256']
    shutil.copyfile(OUT/'manifest.json',O/'tested-build-manifest.json')
    reports = list(config['actual_reports'])+config['support_reports']+[
        'installer-r5-results.json','installer-r5-unverified-results.json','tested-build-manifest.json','release-checks.json']
    scripts = config['scripts']
    # Check the complete copy set before changing the manifest's verification state.
    for n in set(reports + scripts + config['support_files'] + config['candidate_sources'] +
                 list(m['assembly_sha256']) + ['manage-crm-p3.ps1','RELEASE-NOTES.txt','TEST-CHECKLIST.txt']):
        assert (O/n).is_file(), ('missing release input',n)
        assert (O/n).resolve().parent == O, ('unexpected nested release input',n)
    m.update(features=FEATURES,limits=LIMITS,controls=CONTROLS,offline_verified=True,hardware_verified=False,
        status='R5 integrated and offline verified; device installation and gameplay acceptance pending',
        verified_at=now(),tested_build_manifest_sha256=tested,installer_sha256=installer,
        offline_evidence={n:sha(O/n) for n in reports},verification_scripts={n:sha(O/n) for n in scripts},
        package_scope='IPS32 patches, own sources and bounded verification reports; no game images, resources, user video or credentials')
    write(OUT/'manifest.json',m)
    for n in ('manage-crm-p3.ps1','RELEASE-NOTES.txt','TEST-CHECKLIST.txt'): copy(n,'')
    for n in set(m['assembly_sha256']) | set(scripts) | set(config['candidate_sources']): copy(n,'implementation')
    for n in set(reports+config['support_files']): copy(n)
    prepared = dict(prepared_at=now(),manifest_sha256=sha(OUT/'manifest.json'),tested_build_manifest_sha256=tested,
        metadata_only=True,payloads_unchanged=True,
        files={p.relative_to(OUT).as_posix():sha(p) for p in sorted(OUT.rglob('*')) if p.is_file()})
    write(OUT/'PREPARED.json',prepared)
    print(json.dumps(dict(prepared=True,manifest_sha256=prepared['manifest_sha256'],offline_verified=True,hardware_verified=False)))

def package():
    assert not (OUT/'FROZEN.json').exists()
    m = read(OUT/'manifest.json'); prepared = read(OUT/'PREPARED.json')
    assert m['offline_verified'] and not m['hardware_verified']
    for n,h in prepared['files'].items(): assert sha(OUT/n) == h, n
    for field in ('assembly_sha256','verification_scripts','offline_evidence'):
        for n,h in m[field].items(): assert sha(O/n) == h, n
    upgrade = read(O/'installer-r5-upgrade-results.json')
    preflight = read(O/'installer-r5-preflight-results.json')
    assert upgrade['Passed'] and upgrade['R5ProductionBytesTested'] and not upgrade['TestFixtureOnly']
    assert upgrade['ExactProductionManifestTested'] and upgrade['InstalledReceiptCloned']
    assert upgrade['RealCOMCalls'] == 0 and not upgrade['RealDeviceAccess']
    assert len(upgrade['Cases']) == 2 and all(c['Passed'] for c in upgrade['Cases'])
    assert any(c['SHA256'] == sha(OUT/'manifest.json') for c in upgrade['SourceIdentities'])
    assert any(c['SHA256'] == m['installer_sha256'] for c in upgrade['SourceIdentities'])
    assert preflight['Passed'] and preflight['ProductionBytesTested'] and not preflight['TestFixtureOnly']
    assert preflight['ManifestSHA256'] == sha(OUT/'manifest.json') and preflight['InstallerSHA256'] == m['installer_sha256']
    for n in ('installer-r5-upgrade-results.json','installer-r5-preflight-results.json'): copy(n)
    frozen = dict(frozen_at=now(),manifest_sha256=sha(OUT/'manifest.json'),
        files={p.relative_to(OUT).as_posix():sha(p) for p in sorted(OUT.rglob('*')) if p.is_file()})
    write(OUT/'FROZEN.json',frozen)
    DELIVERY.mkdir(parents=True,exist_ok=True)
    archive = DELIVERY/'RE4-CRM-P3R5-offline-verified.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(OUT.rglob('*')):
            if p.is_file(): z.write(p,'RE4-CRM-P3R5/'+p.relative_to(OUT).as_posix())
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for n,h in frozen['files'].items(): assert hashlib.sha256(z.read('RE4-CRM-P3R5/'+n)).hexdigest() == h
    result = dict(status=m['status'],archive=str(archive),zip_bytes=archive.stat().st_size,zip_sha256=sha(archive),
        manifest_sha256=sha(OUT/'manifest.json'),installer_sha256=m['installer_sha256'],
        modules=[{k:v[k] for k in ('name','patch_file','patch_size','patch_sha256')} for v in m['modules']],
        offline_verified=True,hardware_verified=False,installed=False,
        upgrade_report_sha256=sha(O/'installer-r5-upgrade-results.json'))
    write(O/'release.json',result)
    shutil.copyfile(OUT/'manifest.json',O/'release-manifest.json')
    print(json.dumps({k:v for k,v in result.items() if k != 'modules'},indent=2))

if __name__ == '__main__':
    (package if '--package' in sys.argv else prepare)()
