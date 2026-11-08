"""v1.1 candidate: let the P4R1 knife states keep the aim camera and movement.

Three equal-length instruction edits in the knife-only classifier branch, no code movement:

  main 0x342614  cmp w8,#1 -> cmp w8,#2   (knife phase 0..2 enter the ready path)
  main 0x342618  b.eq     -> b.ls         (phase 0..2 share the ready substate check)
  main 0x342aa4  cmp w9,#1 -> cmp w9,#4   (knife ready/attack substates 0..4)

The branch is reached only when P+0x115==0x0B (knife). r6_weapon_intent still rejects every
non-knife state exactly as before; aim_gate is untouched, so phase1 sub4 and phase2 sub0/1
pass its existing checks while phase0 movement stays pointer-only.

Usage: patch_v11.py <build dir with the four IPS and subsdk1> [--check]
"""
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import crm_build as cb
import patchdiff as pd

PATCHES = {
    'main': [
        (0x342614, 0x7100051F, 0x7100091F, 'knife phase 0..2 -> ready path'),
        (0x342618, 0x54002460, 0x54002469, 'knife b.eq -> b.ls'),
        (0x342AA4, 0x7100053F, 0x7100113F, 'knife ready substate <=4'),
    ],
    # No subsdk0 patch: aim_gate's generic phase checks stay baseline. With the classifier
    # widened, phase1 sub4 and phase2 sub0/1 pass the existing gate; phase0 movement remains
    # pointer-only. This keeps every non-knife weapon byte-identical.
    'subsdk0': [],
}


def ipswrite(module, image, out):
    orig = pd.flat(module)
    recs = []
    for s, e in pd.diff_ranges(orig, image, gap=0):
        while s < e:
            n = min(e - s, 0xFFFF)
            recs.append((s + 0x100, bytes(image[s:s + n])))
            s += n
    path = out / f'{pd.MODULES[module]}.ips'
    cb.write_ips(path, recs)
    got = pd.apply(module, out)
    assert got == image, f'{module}: IPS round trip failed'
    return path


def main():
    out = Path(sys.argv[1]).resolve()
    check = '--check' in sys.argv[2:]
    report = {'patches': {}, 'sha256': {}}
    for module, rows in PATCHES.items():
        if not rows:
            continue
        image = bytearray(pd.apply(module, out))
        for addr, old, new, why in rows:
            have = int.from_bytes(image[addr:addr + 4], 'little')
            if check:
                assert have == new, f'{module} {addr:#x}: expected patched {new:#010x}, have {have:#010x}'
                continue
            assert have == old, f'{module} {addr:#x}: expected {old:#010x}, have {have:#010x} ({why})'
            image[addr:addr + 4] = new.to_bytes(4, 'little')
        if not check:
            path = ipswrite(module, image, out)
            report['patches'][module] = [{'address': hex(a), 'old': hex(o), 'new': hex(n), 'why': w}
                                         for a, o, n, w in rows]
            report['sha256'][module] = hashlib.sha256(path.read_bytes()).hexdigest()
        else:
            report['patches'][module] = 'already patched'
    if not check:
        (out / 'v11-patches.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        meta_path = next(out.glob('p4r*-build.json'), None)
        if meta_path:
            meta = json.loads(meta_path.read_text(encoding='utf-8'))
            meta.setdefault('sha256', {}).update(report['sha256'])
            meta['v11_patches'] = report['patches']
            meta_path.write_text(json.dumps(meta, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
