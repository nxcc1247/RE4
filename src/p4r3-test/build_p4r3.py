"""Build RE4-CRM-P4R3-Test on top of Codex's RE4-CRM-P4-DS4 test build.

DS4 already carries the P4R2 framing, head-scale, solver and fire-frame edits byte for byte,
so this adds only the aim wall slide from P4R2, with one correction found in the real 1.0.2
code: after the collision hook returns, native code smooths the camera's world x as
0.4 * new + 0.6 * stored (eye at main+1132A30, target at +A3C). P4R1 refreshes the stored
values before the wall slide runs, so P4R2's slide only landed 40 % in world x. The sdk part
now refreshes them with the final eye and target.

Needs the Eden NSO dumps of RE4 1.0.2 (see tools/patchdiff.py) and zig on PATH.
Usage: build_p4r3.py <DS4 patch dir> <out dir>
"""
import hashlib, json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tools'))
sys.path.insert(0, str(HERE.parent / 'p4r2-test'))
import crm_build as cb
import patchdiff as pd
import build_p4r2 as p2

VERSION = 'RE4-CRM-P4R3-Test'
BASE = 'RE4-CRM-P4-DS4'
MAIN_TAIL, SUB_TAIL, SDK_TAIL = p2.MAIN_TAIL, p2.SUB_TAIL, p2.SDK_TAIL
CAVE_END = {'main': 0x656000, 'subsdk0': 0x342000, 'sdk': 0x4E8000}
HOOK = 0x290B1C
CAM = 0x1132A30          # native camera eye; target at +0xC
CAM_HI = CAM & ~0xFFF    # 0x1132000, reached with two adds (imm12 tops out at 0xFFF)

# Wall slide, second part. Same as P4R2 except: 1.125t - 0.125 in one fnmsub, the eye written
# with one 16-byte store (its 4th lane lands on target x, rewritten right after), and the
# native camera's stored x refreshed with the final eye and target.
SDK_SRC = f"""
r5_wall_b:
    add x16, x22, #0x10, lsl #12
    add x16, x16, #0x940
    blr x16
    tbz w0, #0, r5_nohit
    ldr q0, [sp, #0x30]
    ldr q1, [sp, #0x40]
    ldr q2, [sp, #0x50]
    fsub v1.4s, v1.4s, v0.4s
    fsub v2.4s, v2.4s, v0.4s
    mov v1.s[3], wzr
    fmul v3.4s, v2.4s, v1.4s
    faddp v3.4s, v3.4s, v3.4s
    faddp s3, v3.2s
    fmul v4.4s, v1.4s, v1.4s
    faddp v4.4s, v4.4s, v4.4s
    faddp s4, v4.2s
    fdiv s3, s3, s4
    fmov s4, #1.125
    fmov s5, #0.125
    fnmsub s3, s3, s4, s5
    ldur q0, [x21, #0x34]
    ldr q1, [sp, #0x20]
    fsub v1.4s, v1.4s, v0.4s
    fmla v0.4s, v1.4s, v3.s[0]
    str q0, [sp, #0x20]
r5_nohit:
    ldr q0, [sp, #0x20]
    ldr q1, [x21, #0x40]
    ldr q2, [x21, #0x28]
    fsub v1.4s, v1.4s, v2.4s
    fadd v1.4s, v1.4s, v0.4s
    stur q0, [x21, #8]
    stur d1, [x21, #0x14]
    mov s2, v1.s[2]
    str s2, [x21, #0x1c]
    add x9, x22, #0xfff, lsl #12
    add x9, x9, #{(CAM_HI >> 12) - 0xFFF:#x}, lsl #12
    str s0, [x9, #{CAM & 0xFFF:#x}]
    str s1, [x9, #{(CAM & 0xFFF) + 0xC:#x}]
    ldp x21, x22, [sp, #0x10]
    ldp x29, x30, [sp], #0x70
    ldr s1, [sp, #8]
    ret
"""


def build(ds4_dir, out):
    out.mkdir(parents=True, exist_ok=True)
    main_code, main_syms = cb.assemble([p2.MAIN_SRC], MAIN_TAIL)
    sub_code, sub_syms = cb.assemble([p2.SUB_SRC], SUB_TAIL)
    sdk_code, sdk_syms = cb.assemble([SDK_SRC], SDK_TAIL)
    origs = {m: pd.flat(m) for m in pd.MODULES}
    imgs = {m: pd.apply(m, ds4_dir) for m in pd.MODULES}

    fire_len = main_syms['r5_wall_tail'] - MAIN_TAIL
    assert bytes(imgs['main'][MAIN_TAIL:MAIN_TAIL + fire_len]) == main_code[:fire_len], 'DS4 fire wrapper is not the P4R2 one'
    places = {'main': (main_syms['r5_wall_tail'], main_code[fire_len:]),
              'subsdk0': (SUB_TAIL, sub_code), 'sdk': (SDK_TAIL, sdk_code)}
    caves = {}
    for m, (at, code) in places.items():
        end = CAVE_END[m]
        assert at + len(code) <= end, (m, len(code), end - at)
        assert not any(origs[m][at:end]), f'{m}: game bytes at {at:#x} are not padding'
        assert not any(imgs[m][at:end]), f'{m}: {BASE} already uses {at:#x}'
        imgs[m][at:at + len(code)] = code
        caves[m] = {'at': hex(at), 'added_bytes': len(code), 'free_after': end - at - len(code)}

    have = pd.dis(imgs['main'], HOOK, 1)[0].split(': ', 1)[1]
    assert have == 'b #0x290ba4', have
    imgs['main'][HOOK:HOOK + 4] = p2.word(f'b {main_syms["r5_wall_tail"]:#x}', HOOK).to_bytes(4, 'little')

    inherited = []
    for at, new, _old, why in p2.edits(main_syms):
        if at == HOOK:
            continue
        w = int.from_bytes(imgs['main'][at:at + 4], 'little')
        assert w == p2.word(new, at), f'{BASE} lacks the P4R2 edit at {at:#x} ({why})'
        inherited.append({'flat': hex(at), 'instruction': new, 'why': why})

    hashes = {}
    for m, stem in pd.MODULES.items():
        recs = []
        for s, e in pd.diff_ranges(origs[m], imgs[m], gap=0):
            while s < e:
                n = min(e - s, 0xFFFF)
                recs.append((s + 0x100, bytes(imgs[m][s:s + n])))
                s += n
        path = out / f'{stem}.ips'
        cb.write_ips(path, recs)
        assert pd.apply(m, out) == imgs[m], f'{m}: IPS round trip failed'
        hashes[m] = hashlib.sha256(path.read_bytes()).hexdigest()

    base_hashes = {m: hashlib.sha256((ds4_dir / f'{s}.ips').read_bytes()).hexdigest() for m, s in pd.MODULES.items()}
    meta = {'id': VERSION, 'base': BASE, 'base_sha256': base_hashes, 'hook': {'flat': hex(HOOK), 'to': hex(main_syms['r5_wall_tail'])},
            'caves': caves, 'inherited_from_p4r2': inherited, 'camera_global': hex(CAM), 'sha256': hashes,
            'symbols': {'main': main_syms, 'subsdk0': sub_syms, 'sdk': sdk_syms}}
    (out / 'p4r3-build.json').write_text(json.dumps(meta, indent=1), encoding='utf-8')
    return meta


if __name__ == '__main__':
    meta = build(Path(sys.argv[1]), Path(sys.argv[2]))
    print(json.dumps(meta['caves']))
