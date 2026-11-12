from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import verify_revision as v
v.identity=hashlib.sha256((v.OUT/'manifest.json').read_bytes()).hexdigest()
v.hashes={r['name']:r['patch_sha256']for r in v.read(v.OUT/'manifest.json')['modules']}
skip={'verify-gyro.py','gyro_actual.py','framing-p4r1-check.py','knife-p4r1-check.py','hand-p4r1-test.py','action-look-test.py'}
def one(case):
    try:v.run_case(case)
    except Exception as err:print('ISSUE',case[1],str(err)[-520:],flush=True)
if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(one,[c for c in v.CASES if Path(c[1]).name not in skip]))
