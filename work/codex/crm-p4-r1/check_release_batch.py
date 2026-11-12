"""Local worker for the regression suites not already assigned to dedicated runners."""
import hashlib
import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import verify_revision as v

def test(c):
    try:
        try:
            v.verify_report(c[0],c[1],v.identity,v.hashes)
        except (OSError,AssertionError,KeyError,ValueError):
            pass
        else:
            print('VERIFIED',c[1],flush=True)
            return True
        v.run_case(c)
        return True
    except Exception as err:
        print('FAILED',c[1],str(err),flush=True)
        return False

if __name__=='__main__':
    v.identity=hashlib.sha256((v.OUT/'manifest.json').read_bytes()).hexdigest()
    assert v.identity==sys.argv[1]
    v.hashes={r['name']:r['patch_sha256'] for r in v.read(v.OUT/'manifest.json')['modules']}
    external={'aim-review','gyro-review','view-review','knife-review'}
    cases=[c for c in v.CASES if c[1].split('/')[0] not in external]
    priority={'proof9-view/view-r9-check.py':0,'lower-review/lower-right-proof.py':1,'variant-full-test.py':2,'y-review/vault-room-race-proof.py':3,'transition-r6-actual-test.py':4,'proof9-aim/aim-r9-test.py':5}
    cases.sort(key=lambda c:priority.get(c[1],6))
    group=sys.argv[2] if len(sys.argv)>2 else 'all'
    expensive={'proof9-view/view-r9-check.py','lower-review/lower-right-proof.py','variant-full-test.py',
               'y-review/vault-room-race-proof.py','transition-r6-actual-test.py','proof9-aim/aim-r9-test.py',
               'proof9-aim/aim-r9-boundary-test.py','view-entry-test.py'}
    if group!='all':
        cases=[c for c in cases if (c[1] in expensive)==(group=='heavy')]
    remaining=[]
    for c in cases:
        try:
            v.verify_report(c[0],c[1],v.identity,v.hashes)
            print('VERIFIED',c[1],flush=True)
        except (OSError,AssertionError,ValueError,KeyError):
            remaining.append(c)
    workers=int(sys.argv[3]) if len(sys.argv)>3 else 1
    with ThreadPoolExecutor(workers) as pool:results=list(pool.map(test,remaining))
    cases=remaining
    print('Completed',sum(results),'of',len(cases),v.identity,flush=True)
    sys.exit(0 if all(results) else 1)
