"""Lift the code out of CRM IPS patches into readable, linearised listings.

New code lives in regions that were zero in the game (module tails and padding
after RET), so those bytes are complete even without the game. A patched word
in original code may be partial, because the IPS omits bytes equal to the
original; such words are listed as in-place edits. Code that hops between
12-byte islands is followed and printed as one straight run.

Usage: ips_lift.py <patch dir> <out dir>
"""
import argparse, collections, json, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

MODULES = {'main': '82C2A04A21D3E0B850F273D4149C9003', 'sdk': 'F7C7B7A90ECDC2D41C97508CC7236B8AF973B76C',
           'subsdk0': '2E8D3A967B3539EB77F50D1647380378CD481ACF', 'rtld': 'E701850BDB94823AFB3C0F133137832BF0E8D666'}
CAVES = {'main': (0x655850, 0x656000), 'sdk': (0x4E7960, 0x4E8000), 'subsdk0': (0x3418C8, 0x342000), 'rtld': (0x19A0, 0x2000)}
md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
NL = chr(10)


def parse_ips(path):
    b = Path(path).read_bytes()
    assert b[:5] == b'IPS32'
    i, recs = 5, []
    while b[i:i + 4] != b'EEOF':
        off = int.from_bytes(b[i:i + 4], 'big')
        n = int.from_bytes(b[i + 4:i + 6], 'big')
        recs.append((off - 0x100, b[i + 6:i + 6 + n]))
        i += 6 + n
    return recs


def sext(v, bits):
    return v - (1 << bits) if v >> (bits - 1) else v


class Module:
    def __init__(self, name, path):
        self.name, self.bytes = name, {}
        for off, data in parse_ips(path):
            for k, c in enumerate(data):
                self.bytes[off + k] = c
        words, have = collections.defaultdict(int), collections.Counter()
        for a, c in self.bytes.items():
            words[a & ~3] |= c << (8 * (a & 3))
            have[a & ~3] += 1
        self.words, self.have, self.cave = dict(words), have, CAVES[name]

    def in_cave(self, a):
        return self.cave[0] <= a < self.cave[1]


def text(w, pc):
    for i in md.disasm(struct.pack('<I', w), pc):
        return i.mnemonic, i.op_str
    return '.word', f'0x{w:08x}'


def branch_target(w, pc):
    top = w >> 26
    if top in (0x05, 0x25):
        return pc + (sext(w & 0x3FFFFFF, 26) << 2)
    if (w & 0xFF000010) == 0x54000000 or (w & 0x7E000000) == 0x34000000:
        return pc + (sext((w >> 5) & 0x7FFFF, 19) << 2)
    if (w & 0x7E000000) == 0x36000000:
        return pc + (sext((w >> 5) & 0x3FFF, 14) << 2)
    return None


def is_uncond(w):
    return w >> 26 == 0x05 or (w & 0xFFFFFC1F) in (0xD65F0000, 0xD61F0000)


def adrp_target(w, pc):
    imm = sext(((w >> 29) & 3) | (((w >> 5) & 0x7FFFF) << 2), 21)
    return (pc & ~0xFFF) + (imm << 12)


def linear(mod, entry, limit=8000):
    """Follow one entry; unconditional hops inside patched code collapse."""
    lines, seen, queue = [], set(), [entry]
    words = mod.words
    while queue and len(lines) < limit:
        pc = queue.pop(0)
        if pc in seen or pc not in words:
            continue
        first = True
        while pc in words and pc not in seen and len(lines) < limit:
            seen.add(pc)
            w = words[pc]
            mn, ops = text(w, pc)
            t = branch_target(w, pc)
            note = ''
            if mn == 'adrp':
                note = f'page {adrp_target(w, pc):#x}'
            if t is not None and t not in words:
                note = 'native'
            if w >> 26 == 0x05 and t in words:
                if t in seen:
                    lines.append((pc, f'b loc_{t:x}', ''))
                    break
                pc = t
                continue
            if first and pc != entry:
                lines.append((None, f'loc_{pc:x}:', ''))
            first = False
            lines.append((pc, f'{mn} {ops}', note))
            if t is not None and w >> 26 != 0x25 and t in words and t not in seen:
                queue.append(t)
            if is_uncond(w):
                break
            pc += 4
            if pc not in words:
                lines.append((None, f'; falls through to native {pc:#x}', ''))
                break
    return lines, seen


def analyse(mod):
    words, preds, bl_targets = mod.words, collections.Counter(), set()
    for a, w in words.items():
        t = branch_target(w, a)
        if t in words:
            preds[t] += 1
            if w >> 26 == 0x25:
                bl_targets.add(t)
        if not is_uncond(w) and a + 4 in words:
            preds[a + 4] += 1
    return preds, bl_targets


def resolve_partial(mod, a, w, preds):
    """A partly recorded hook: try unknown byte values, keep targets that start patched code."""
    missing = [k for k in range(4) if (a + k) not in mod.bytes]
    if len(missing) != 1:
        return []
    out = []
    for v in range(256):
        cand = w | (v << (8 * missing[0]))
        if cand >> 26 not in (0x05, 0x25):
            continue
        t = branch_target(cand, a)
        if t in mod.words and not preds[t]:
            out.append((cand, t))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('patch_dir')
    ap.add_argument('out_dir')
    a = ap.parse_args()
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    summary = {}
    for name, stem in MODULES.items():
        mod = Module(name, Path(a.patch_dir) / f'{stem}.ips')
        preds, bl_targets = analyse(mod)
        words = mod.words
        hooks, inplace = [], []
        for s, w in sorted(words.items()):
            if mod.in_cave(s):
                continue
            solo = s - 4 not in words and s + 4 not in words
            if not solo or preds[s]:
                continue
            t = branch_target(w, s)
            full = all((s + k) in mod.bytes for k in range(4))
            if t in words and full and w >> 26 in (0x05, 0x25):
                hooks.append((s, t, w >> 26 == 0x25))
            else:
                inplace.append((s, w, mod.have[s], resolve_partial(mod, s, w, preds) if not full else []))
        special = {h[0] for h in hooks} | {i[0] for i in inplace}
        covered, stream = set(), []
        order = [t for _, t, _ in hooks] + sorted(bl_targets) + sorted(x for x in words if mod.in_cave(x))
        order += [c[0][1] for _, _, _, c in inplace if len(c) == 1]
        order += sorted(x for x in words if not preds[x] and x not in special)
        for e in order:
            if e in covered or e not in words:
                continue
            lines, seen = linear(mod, e)
            covered |= seen
            stream.append((e, lines))
        with open(out / f'{name}.lst', 'w', encoding='utf-8', newline=NL) as f:
            for h, t, link in hooks:
                f.write(f'; hook {h:#x} {"bl" if link else "b"} -> {t:#x}{NL}')
            for s, w, have, cands in inplace:
                mn, ops = text(w, s)
                f.write(f'; inplace {s:#x} bytes={have} word={w:08x} {mn} {ops} {" ".join(f"cand->{t:#x}" for _, t in cands)}{NL}')
            for e, lines in stream:
                f.write(f'{NL}=== entry {e:#x} ({len(lines)} lines){NL}')
                for pc, s, note in lines:
                    if pc is None:
                        f.write(s + NL)
                    else:
                        f.write(f'{pc:08x}  {s:<46}{("; " + note) if note else ""}{NL}')
        stray = sorted(x for x in words if x not in covered)
        meta = {'hooks': [{'site': hex(h), 'target': hex(t), 'link': l} for h, t, l in hooks],
                'inplace': [{'site': hex(s), 'word': f'{w:08x}', 'bytes': b, 'cands': [hex(t) for _, t in c]} for s, w, b, c in inplace]}
        (out / f'{name}.meta.json').write_text(json.dumps(meta, indent=0), encoding='utf-8')
        summary[name] = dict(words=len(words), hooks=len(hooks), inplace=len(inplace), entries=len(stream), covered=len(covered), stray=len(stray), stray_sample=[hex(x) for x in stray[:12]])
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
