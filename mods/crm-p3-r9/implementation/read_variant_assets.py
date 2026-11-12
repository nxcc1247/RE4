"""Read additional original handgun and shotgun models for same-handler tests.

The existing IVFC reader verifies each block to the recorded game root.
Archives live only in the local test folder, outside the release and Git.
"""
from pathlib import Path
import sys
from prepare_workspace import WORK,BUNDLE,R6_INDEX,read,sha,once

ASSETS=WORK/'variant-review'/'assets'
NAMES=('wep04','wep08','wep33','wep48')
def prepare():
    r6=BUNDLE.with_name('crm-p3-r6')
    assert sha((r6/'FROZEN.json').read_bytes())==R6_INDEX
    key='implementation/weapons-review/preview-support/read_weapon_assets.py'
    data=(r6/key).read_bytes()
    assert sha(data)==read(r6/'FROZEN.json')['files'][key]
    source=data.decode().replace('\r\n','\n')
    source=once(source,"R3=HERE.parents[2]/'crm-p3-r3'","R3="+repr(str(WORK.parent/'crm-p3-r3')))
    source=once(source,"AS=R3/'animation-assets'","R3=Path(R3)\nAS=R3/'animation-assets'")
    source=once(source,"('wep01','wep02','wep05','wep06','wep07','wep11','wep15','wep38')",repr(NAMES))
    ASSETS.mkdir(exist_ok=True,parents=True)
    old=sys.argv[:]
    try:
        sys.argv=['read-verified-models',*NAMES]
        src=ASSETS/'read-selected-models.py'
        exec(compile(source,str(src),'exec'),{'__name__':'__main__','__file__':str(src)})
    finally:sys.argv=old
    result=read(ASSETS/'weapon-resource-verification.json')
    assert result['passed'] and {r['name'] for r in result['files']}==set(NAMES)
    return result
if __name__=='__main__':prepare()
