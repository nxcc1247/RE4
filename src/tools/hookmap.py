"""List every place where a patch set changes the game's own code (not padding), per module.

A "hook" is a changed word whose original bytes were real code. For each hook the original
and patched instruction are printed, plus where the patched branch leads. Also lists the
data the patch code reads/writes in the game's bss/data (adrp page + offset pairs).

  py hookmap.py <patch dir> [--json out.json]
"""
import argparse, json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import patchdiff as pd
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

cs = Cs(CS_ARCH_ARM64, CS_MODE_ARM)


def one(img, a):
    ins = next(cs.disasm(bytes(img[a:a + 4]), a), None)
    return f'{ins.mnemonic} {ins.op_str}' if ins else f'.word {int.from_bytes(img[a:a+4], "little"):#x}'


def func_start(orig, a, text_end):
    """Nearest preceding padding/ret boundary: rough start of the native function."""
    k = a
    while k > 0:
        w = int.from_bytes(orig[k - 4:k], 'little')
        if w == 0 or w == 0xD65F03C0:   # zero padding or ret
            return k
        k -= 4
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('patch'); ap.add_argument('--json')
    a = ap.parse_args()
    report = {}
    for m in pd.MODULES:
        orig, img = pd.flat(m), pd.apply(m, a.patch)
        end = pd.TEXT_END[m]
        hooks, data_refs = [], set()
        for s, e in pd.diff_ranges(orig, img, gap=0):
            for w in range(s & ~3, e, 4):
                if w >= end:
                    continue
                if orig[w:w + 4] != b'\0\0\0\0':
                    hooks.append({'at': hex(w), 'func': hex(func_start(orig, w, end)),
                                  'orig': one(orig, w), 'new': one(img, w)})
        # data touched by patch code: adrp xN, page ... [xN, #off]
        changed = [w for s, e in pd.diff_ranges(orig, img, gap=3) for w in range(s & ~3, e, 4)]
        cset = set(changed)
        for w in changed:
            t = one(img, w)
            mm = re.match(r'adrp (x\d+), #(0x[0-9a-f]+)', t)
            if not mm:
                continue
            reg, page = mm.group(1), int(mm.group(2), 16)
            k, steps = w + 4, 0
            while steps < 6:
                # follow island connectors
                tt = one(img, k)
                bm = re.match(r'b #(0x[0-9a-f]+)$', tt)
                if bm and int(bm.group(1), 16) in cset:
                    k = int(bm.group(1), 16)
                    continue
                om = re.search(r'\[' + reg + r', #(0x[0-9a-f]+)\]', tt)
                if om:
                    data_refs.add(page + int(om.group(1), 16))
                am = re.match(r'add ' + reg + ', ' + reg + r', #(0x[0-9a-f]+)$', tt)
                if am:
                    data_refs.add(page + int(am.group(1), 16))
                k += 4
                steps += 1
        report[m] = {'hooks': hooks, 'data': sorted(hex(x) for x in data_refs if x >= 0x656000)}
        print(f'== {m}: {len(hooks)} hooks on game code')
        for h in hooks:
            print(f"  {h['at']:>10} (fn~{h['func']:>9})  {h['orig']:40} -> {h['new']}")
        print(f"  data used: {', '.join(report[m]['data'][:60])}")
    if a.json:
        Path(a.json).write_text(json.dumps(report, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
