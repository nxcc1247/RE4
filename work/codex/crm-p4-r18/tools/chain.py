"""Lift patch code that is scattered over 12-byte padding islands into readable blocks,
using the real 1.0.2 module as the base. Unconditional b into patched bytes is followed
inline (marked '>'), conditional targets and bl targets inside patched bytes become new blocks.

  py chain.py <patch dir> <module> <entry> [<entry> ...] [--limit 400]
"""
import argparse, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import patchdiff as pd
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

COND = ('b.', 'cbz', 'cbnz', 'tbz', 'tbnz')


def target(ins):
    if not (ins.mnemonic in ('b', 'bl') or ins.mnemonic.startswith(COND)):
        return None
    op = ins.op_str.split(', ')[-1]
    return int(op[1:], 16) if op.startswith('#0x') else None


def lift(img, orig, entries, limit=400):
    cs = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    patched = lambda a: img[a:a + 4] != orig[a:a + 4]
    todo, done, out = list(entries), set(), []
    while todo:
        start = todo.pop(0)
        if start in done:
            continue
        done.add(start)
        out.append(f'block {start:#x}:')
        pc, n, seen = start, 0, set()
        while n < limit:
            if pc in seen:
                out.append(f'    (loops back to {pc:#x})')
                break
            seen.add(pc)
            ins = next(cs.disasm(bytes(img[pc:pc + 4]), pc), None)
            if ins is None:
                out.append(f'  {pc:#08x}: .word {int.from_bytes(img[pc:pc+4], "little"):#010x}')
                break
            t = target(ins)
            mark = '*' if patched(pc) else ' '
            if ins.mnemonic == 'b' and t is not None and patched(t) and t not in done:
                pc = t  # island connector
                continue
            out.append(f' {mark}{pc:#08x}: {ins.mnemonic} {ins.op_str}')
            n += 1
            if t is not None and (ins.mnemonic.startswith(COND) or ins.mnemonic == 'bl') and patched(t):
                todo.append(t)
            if ins.mnemonic in ('ret', 'br', 'b') or ins.mnemonic.startswith('ret'):
                if ins.mnemonic == 'b' and t is not None:
                    out.append(f'    (exits to {"patched" if patched(t) else "native"} {t:#x})')
                break
            pc += 4
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('patch'); ap.add_argument('module'); ap.add_argument('entries', nargs='+')
    ap.add_argument('--limit', type=int, default=400)
    a = ap.parse_args()
    img, orig = pd.apply(a.module, a.patch), pd.flat(a.module)
    print('\n'.join(lift(img, orig, [int(e, 0) for e in a.entries], a.limit)))


if __name__ == '__main__':
    main()
