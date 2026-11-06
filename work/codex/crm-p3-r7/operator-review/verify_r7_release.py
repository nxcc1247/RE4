"""Verify the final fast operator report against the untouched frozen R7 bundle."""
import argparse
import hashlib
import json
from pathlib import Path
from prepare_r7_plan import MGR7,REC6,R7,ROOT,verify_bundle

HERE=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--bundle',type=Path,default=ROOT/'mods/crm-p3-r7');p.add_argument('--operator',type=Path,default=R7/'deploy_r7_session.ps1')
    args=p.parse_args();_,man,frozen=verify_bundle(args.bundle,'RE4-CRM-P3R7',MGR7)
    path=HERE/'installer-r7-operator-results.json';report=json.loads(path.read_text('utf-8-sig'))
    assert report['Passed'] and not report['RealDeviceAccess'] and report['RealCOMCalls']==0
    assert not report['TestFixtureOnly'] and report['ExactProductionOperator']
    assert report['ManifestSHA256']==man and report['FrozenSHA256']==frozen and report['ManagerSHA256']==MGR7
    assert report['SourceReceiptSHA256']==REC6 and report['OperatorSHA256']==report['ExecutedOperatorSHA256']==sha(args.operator)
    assert report['RunnerSHA256']==sha(HERE/'test_r7_operator.ps1')
    cases=report['Cases'];names={r['Scenario'] for r in cases}
    assert len(names)==len(cases)==13 and names=={'clean-hidden','clean-visible','partial-r7-disable','partial-r7-activate','after-final-commit','changed-r6','foreign-alias','rollback-loss','rollback-switch-to-install','original-loss','original-switch-to-install','r6-reinstall-loss','other-operator-lock'}
    assert all(r['Passed'] and r['FinalActive']==5 and r['HistoryReadbacks']==0 and r['OverlapGuards']>=16 for r in cases)
    result=dict(passed=True,manifest_sha256=man,frozen_sha256=frozen,manager_sha256=MGR7,operator_sha256=sha(args.operator),source_receipt_sha256=REC6,
                operator_report_sha256=sha(path),operator_cases=len(cases),original_active_files=5,prior_active_files=4,historical_reads=0,
                actual_device_access=False,installed=False,verifier_sha256=sha(Path(__file__)))
    (HERE/'operator-final-verification.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(json.dumps(result))

if __name__=='__main__':main()
