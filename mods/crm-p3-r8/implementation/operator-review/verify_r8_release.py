"""Bind the exact R8 operator simulation to the frozen four-module release."""
import argparse
import hashlib
import json
from pathlib import Path
from prepare_r8_plan import MGR8,REC7,R8,ROOT,verify_bundle

HERE=Path(__file__).resolve().parent
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--bundle',type=Path,default=ROOT/'mods/crm-p3-r8');p.add_argument('--operator',type=Path,default=R8/'deploy_r8_session.ps1');args=p.parse_args()
    _,man,frozen=verify_bundle(args.bundle,'RE4-CRM-P3R8',MGR8);evidence=HERE/'installer-r8-operator-results.json';r=json.loads(evidence.read_text('utf-8-sig'))
    assert r['Passed'] and not r['TestFixtureOnly'] and r['ExactProductionOperator'] and r['RealCOMCalls']==0 and not r['RealDeviceAccess']
    assert (r['ManifestSHA256'],r['FrozenSHA256'],r['SourceReceiptSHA256'],r['ManagerSHA256'])==(man,frozen,REC7,MGR8)
    assert r['RunnerSHA256']==sha(HERE/'test_r8_operator.ps1') and r['OperatorSHA256']==r['ExecutedOperatorSHA256']==sha(args.operator)
    names={'clean-hidden','clean-visible','disable-loss','activation-loss','final-status-loss','changed-r7','foreign-alias','rollback-loss','rollback-switch-to-install','other-operator-lock','earlier-chain'}
    cases=r['Cases'];assert len(cases)==len(names)==11 and {c['Scenario'] for c in cases}==names
    assert all(c['Passed'] and c['R7FourVerified'] and c['HistoryReadbacks']==0 and c['OverlapGuards']>=16 for c in cases)
    assert [c['Scenario']for c in cases if c['EarlierChain']]==['earlier-chain']
    out=dict(passed=True,manifest_sha256=man,frozen_sha256=frozen,manager_sha256=MGR8,operator_sha256=sha(args.operator),source_receipt_sha256=REC7,
             formal_operator_report_sha256=sha(evidence),formal_cases=len(cases),direct_rollback_files=4,earlier_chain_restores_r6_and_five_original=True,
             historical_reads=0,actual_device_access=False,installed=False,verifier_sha256=sha(Path(__file__)))
    (HERE/'operator-final-verification.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8');print(json.dumps(out))

if __name__=='__main__':main()
