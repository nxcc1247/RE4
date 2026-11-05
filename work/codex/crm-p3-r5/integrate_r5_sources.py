"""Integrate reviewed R5 candidates, never mutate the frozen R4 baseline."""
from pathlib import Path
import hashlib
import json

O = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
CHECKED = {
    'auto-r5-candidate.S':'fc602e873dc5f99d44d3f7c17fdbf2c7f2d47500c4d0a15b8254ab502b51b49a',
    'movement-r5-input-candidate.S':'9a635469a7b67800dfe2518edc8c61a2cddd81511d768310cfaebf63524f446c',
    'reticle-r5-main.S':'98760dafd908f3cd0b7f60b7a6c2bedc73cf5bfcc7341b7264fb2e404726aa78',
    'wall-r5-turn-postcollision.S':'7237f857b46b9930171dedc56c04177122f5856fb010e5d97b0f2648e63511f0',
    'camera-r5-transition-core.S':'aeb287c27d3914304a91dee6cff32146b994f203b82a7a788d00a4ab430ae69c',
    'camera-r5-transition-wrappers.S':'6f55b33b3a10d91d97eb108ef1a7e751bae1322baba661584a6bb112e117d479',
    'camera-r5-transition-camera.S':'117ca260d767f77ff6d7ba384ba64ca1f02ad84ebd113bfa8794757ef651debc',
    'camera-r5-transition-publish.S':'b8513276769beb82e9eae2cf718f618289b47aa4fb8aec803c57ff218f6e2495',
}

def integrate():
    for n,h in CHECKED.items():
        assert sha(O/n) == h, n
    for src,dst in [('auto-r5-candidate.S','camera-r4-auto.S'),
                    ('movement-r5-input-candidate.S','input-main-islands.S'),
                    ('reticle-r5-main.S','reticle-main.S'),
                    ('wall-r5-turn-postcollision.S','wall-postcollision.S'),
                    ('camera-r5-transition-core.S','camera-transition-core.S'),
                    ('camera-r5-transition-wrappers.S','camera-transition-wrappers.S'),
                    ('camera-r5-transition-publish.S','camera-r4-final-publish-clearance.S')]:
        (O/dst).write_bytes((O/src).read_bytes())
    p = O/'input-main-islands.S'
    s = p.read_text(encoding='utf-8')
    marker = 'input_invalidate:\n'
    assert s.count(marker) == 1
    s = s.replace(marker, marker+'cbnz x20, input_r5_observed\nbl camera_r5_input_observe\ninput_r5_observed:\n')
    p.write_text(s,encoding='utf-8')
    p = O/'camera-p3.S'
    baseline = json.loads((O/'baseline-r4-manifest.json').read_text(encoding='utf-8'))
    original = O.parent/'crm-p3-r4'/'camera-p3.S'
    assert sha(original) == baseline['assembly_sha256']['camera-p3.S']
    s = (O/'camera-r5-transition-camera.S').read_text(encoding='utf-8')
    marker = '// Candidate BL replaces original19CE0:'
    assert s.count(marker) == 1
    # Separate the whole post-collision helper into audited main islands, to
    # retain the original main cave bounds with the new camera wrapper.
    s = s[:s.index(marker)]
    reset = '    str wzr, [x8, #0xc98]\n'
    assert s.count(reset) == 1
    s = s.replace(reset, reset+'    str xzr, [x8, #0xca8]\n')
    p.write_text(s, encoding='utf-8')
    report = dict(status='R5 movement, transitions, HUD and wall-direction integrated; actual-IPS verification pending',
        candidate_sha256=CHECKED, device_changes=False)
    (O/'integration-progress.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))

if __name__ == '__main__':
    integrate()
