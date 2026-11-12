"""Bind the exact P4R1 operator simulation to the frozen four-module release."""
import argparse
import hashlib
import json
from pathlib import Path
from prepare_p4r1_plan import MGR_P4R1,REC9,P4R1,ROOT,verify_bundle

HERE=Path(__file__).resolve().parent
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--bundle',type=Path,default=ROOT/'mods/crm-p4-r1');p.add_argument('--operator',type=Path,default=P4R1/'deploy_p4r1_session.ps1');args=p.parse_args()
    _,man,frozen=verify_bundle(args.bundle,'RE4-CRM-P4R1',MGR_P4R1);evidence=HERE/'installer-p4r1-operator-results.json';r=json.loads(evidence.read_text('utf-8-sig'))
    assert r['Passed'] and not r['TestFixtureOnly'] and r['ExactProductionOperator'] and r['RealCOMCalls']==0 and not r['RealDeviceAccess']
    assert (r['ManifestSHA256'],r['FrozenSHA256'],r['SourceReceiptSHA256'],r['ManagerSHA256'])==(man,frozen,REC9,MGR_P4R1)
    assert r['RunnerSHA256']==sha(HERE/'test_p4r1_operator.ps1') and r['OperatorSHA256']==r['ExecutedOperatorSHA256']==sha(args.operator)
    names={'clean-hidden','clean-visible','legacy-p3r1-conflict','missing-size','valid-prefix-incomplete-copy','disable-loss','activation-loss','final-status-loss','changed-r9','foreign-alias','rollback-loss','rollback-switch-to-install','other-operator-lock','earlier-chain'}
    cases=r['Cases'];assert len(cases)==len(names)==14 and {c['Scenario'] for c in cases}==names
    assert all(c['Passed'] and c['R9FourVerified'] and c['HistoryReadbacks']==0 and c['OverlapGuards']>=16 for c in cases)
    assert [c['Scenario']for c in cases if c['EarlierChain']]==['earlier-chain']
    clean=[c for c in cases if c['Scenario'] in ('clean-hidden','clean-visible')]
    assert all(c['InstallUSBOpens']==2 and c['InstallReadbacks']>0 and c['InstallPollWaits']==0 for c in clean)
    assert next(c for c in cases if c['Scenario']=='missing-size')['InstallPollWaits']>0
    out=dict(passed=True,manifest_sha256=man,frozen_sha256=frozen,manager_sha256=MGR_P4R1,operator_sha256=sha(args.operator),source_receipt_sha256=REC9,
             formal_operator_report_sha256=sha(evidence),formal_cases=len(cases),direct_rollback_files=4,earlier_chain_restores_r8_r7_r6_and_five_original=True,
             clean_install_opens=2,clean_install_readbacks=clean[0]['InstallReadbacks'],historical_reads=0,actual_device_access=False,installed=False,verifier_sha256=sha(Path(__file__)))
    (HERE/'operator-final-verification.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8');print(json.dumps(out))

if __name__=='__main__':main()
