"""Check the formal offline installer reports against one immutable R6 package."""
from pathlib import Path
import hashlib
import json

HERE=Path(__file__).resolve().parent
BUNDLE=Path(r'D:\RE4\mods\crm-p3-r6')
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    manifest=BUNDLE/'manifest.json'
    identity=sha(manifest)
    manager=sha(BUNDLE/'manage-crm-p3.ps1')
    m=read(manifest)
    assert m['id']=='RE4-CRM-P3R6' and m['offline_verified'] is True and not m.get('test_fixture_only')
    assert m['installer_sha256']==manager==sha(HERE/'manage-crm-p3.ps1')
    frozen=read(BUNDLE/'FROZEN.json')
    assert frozen['manifest_sha256']==identity
    for name,digest in frozen['files'].items():
        path=(BUNDLE/name).resolve()
        assert path.is_relative_to(BUNDLE.resolve()) and sha(path)==digest,name
    tests=read(HERE/'installer-r6-results.json')
    assert tests['passed'] and tests['count']==93 and tests['production_payload_bytes_tested'] and tests['source_manifest_sha256']==identity
    assert tests['installer_sha256']==manager and tests['test_sha256']==sha(HERE/'installer-r6-tests.ps1')
    assert tests['real_com_calls']==0 and not tests['real_device_access'] and not tests['exact_production_manifest_tested']
    prep=read(HERE/'installer-r6-preflight-results.json')
    assert prep['Passed'] and len(prep['Cases'])==2 and prep['ProductionBytesTested'] and not prep['TestFixtureOnly']
    assert prep['ManifestSHA256']==identity and prep['InstallerSHA256']==manager and prep['ScriptSHA256']==sha(HERE/'installer-r6-preflight.ps1')
    assert all(c['Passed'] and not c['Result']['TransportOpened'] for c in prep['Cases'])
    upgrade=read(HERE/'installer-r6-upgrade-results.json')
    assert upgrade['Passed'] and upgrade['R6ProductionBytesTested'] and upgrade['ExactProductionManifestTested'] and not upgrade['TestFixtureOnly']
    assert upgrade['InstalledReceiptCloned'] and upgrade['InstalledReceiptSourceSHA256']=='af5b333fc9e6e45f7b98ac658316d763c33e02e5f031c27992f075e496ab7f38'
    assert upgrade['RealCOMCalls']==0 and not upgrade['RealDeviceAccess'] and len(upgrade['Cases'])==2
    assert all(c['Passed'] and len(c['DirectUpgradeRejections'])==2 and len(c['FinalActive'])==5 and c['VersionOverlapChecks']>0 for c in upgrade['Cases'])
    assert {c['InitialHiddenExtensions'] for c in upgrade['Cases']}=={True,False}
    roles={x['Role']:x['SHA256'] for x in upgrade['SourceIdentities']}
    for digest in (identity,manager,sha(HERE/'installer-r6-upgrade-test.ps1')):
        assert digest in roles.values()
    op=read(HERE/'installer-r6-operator-results.json')
    assert op['Passed'] and op['ExactProductionManifestTested'] and op['ExactOperatorBytesTested'] and not op['TestFixtureOnly']
    assert op['ManifestSHA256']==identity and op['InstallerSHA256']==manager and op['FrozenIndexSHA256']==sha(BUNDLE/'FROZEN.json')
    assert op['OperatorSHA256']==op['ExecutedDriverSHA256']==sha(HERE/'deploy_r6_session.ps1')
    assert op['RunnerSHA256']==sha(HERE/'installer-r6-operator-test.ps1') and op['UpgradeHarnessSHA256']==sha(HERE/'installer-r6-upgrade-test.ps1') and op['DonorSHA256']==sha(HERE/'installer-r6-tests.ps1')
    assert op['RealCOMCalls']==0 and not op['RealDeviceAccess'] and op['RealInstalledReceiptSHA256']==upgrade['InstalledReceiptSourceSHA256']
    assert {c['Case'] for c in op['Cases']}=={'clean-hidden','clean-visible','old-mid-rollback','baseline-status-interrupted','new-mid-install','final-status-interrupted','changed-known-baseline'}
    assert all(c['Passed'] and c['FinalBaselineFiles']==5 and c['HistorySentinelReadbacks']==0 and c['NoMixedVersionChecks']>0 for c in op['Cases'])
    names=('installer-r6-results.json','installer-r6-preflight-results.json','installer-r6-upgrade-results.json','installer-r6-operator-results.json')
    out=dict(passed=True,manifest_sha256=identity,frozen_sha256=op['FrozenIndexSHA256'],installer_sha256=manager,operator_sha256=op['OperatorSHA256'],
             wrapper_data_sha256=sha(HERE/'prepare_r6_plan.py'),production_payload_fixture_cases=93,formal_preflight_cases=2,formal_upgrade_modes=2,formal_upgrade_rejections=4,
             formal_operator_cases=7,historical_sentinel_readbacks=0,actual_device_access=False,installed=False,hardware_verified=False,
             evidence_sha256={n:sha(HERE/n) for n in names},verifier_sha256=sha(Path(__file__)))
    (HERE/'operator-final-verification.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(out,indent=2))


if __name__=='__main__':
    main()
