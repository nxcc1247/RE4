"""Build RE4-CRM-P4R4-Test: P4R3 plus the CRM code module (subsdk1).

The only main change: the aim-camera hook exit (main tail 0x655FD8) now looks for the module
at main + 0x23B8000 and checks its magic word. Found: branch into the module, which logs and
then continues into the P4R2 wall slide in subsdk0. Not found (sdk code sits there instead):
return to native as P4R1 would. Everything else is P4R3 byte for byte.

Needs the Eden NSO dumps, zig on PATH, and a built module (module/build_module.py).
Usage: build_p4r4.py <P4R3 patch dir> <module out dir> <out dir>
"""
import hashlib, json, shutil, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tools'))
import crm_build as cb
import patchdiff as pd

VERSION = 'RE4-CRM-P4R4-Test'
BASE = 'RE4-CRM-P4R3-Test'
TAIL, TAIL_END = 0x655FD8, 0x656000
MODULE_DELTA = 0x1CC0000 + 0x6F8000      # main image + subsdk0 image (Eden: measured 0x23B8000)
MAGIC_OFF, MAGIC = 0x30, 0x000C3000
RET_NATIVE = 0x655FAC                     # P4R1's plain ret; s1 was loaded at 0x290B18
OLD_TAIL = bytes.fromhex('b02600f010d643f970feffb410221a9100021fd6')   # P4R3 r5_wall_tail

# adrp reaches the module page directly: main + 0x23B8000 is just page arithmetic.
# Second tail (display copy): main's "bl memcpy(G+0xA8, CAMERA, 0xF8)" after the camera update
# (main+FE20 every frame, main+1209C in one mode) calls it instead; without the module it is that
# memcpy (tail call, the bl's return address is kept). The module tells camera hook and display
# copy apart by the return address (main+19CE4 or not).
# main+25FB70 is a third memcpy (pad state, 0x180 bytes) at the start of each frame's input update:
# the module puts G's native Eye/Target back there, before any player logic reads them.
DISPLAY_AT, MEMCPY = (0xFE20, 0x1209C, 0x25FB70), 0x653C90
TAIL_SRC = f"""
crm_main_tail:
    adrp x16, {MODULE_DELTA:#x}
    ldr w17, [x16, #{MAGIC_OFF:#x}]
    cmp w17, #{MAGIC >> 12:#x}, lsl #12
    b.ne {RET_NATIVE:#x}
    br x16
crm_display_tail:
    adrp x16, {MODULE_DELTA:#x}
    ldr w17, [x16, #{MAGIC_OFF:#x}]
    cmp w17, #{MAGIC >> 12:#x}, lsl #12
    b.ne {MEMCPY:#x}
    br x16
"""


def bl(at, to):
    return (0x94000000 | (((to - at) >> 2) & 0x3FFFFFF)).to_bytes(4, 'little')


def build(p4r3, module_out, out):
    out.mkdir(parents=True, exist_ok=True)
    code, syms = cb.assemble([TAIL_SRC], TAIL)
    origs = {m: pd.flat(m) for m in pd.MODULES}
    imgs = {m: pd.apply(m, p4r3) for m in pd.MODULES}
    assert bytes(imgs['main'][TAIL:TAIL + len(OLD_TAIL)]) == OLD_TAIL, 'base is not P4R3'
    assert not any(imgs['main'][TAIL + len(OLD_TAIL):TAIL_END]), 'tail space not free'
    assert TAIL + len(code) <= TAIL_END
    imgs['main'][TAIL:TAIL + len(OLD_TAIL)] = bytes(len(OLD_TAIL))
    imgs['main'][TAIL:TAIL + len(code)] = code
    for at in DISPLAY_AT:
        assert bytes(imgs['main'][at:at + 4]) == bl(at, MEMCPY), f'display copy at {at:#x} is not bl memcpy'
        imgs['main'][at:at + 4] = bl(at, syms['crm_display_tail'])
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
    shutil.copy2(module_out / 'subsdk1', out / 'subsdk1')
    hashes['subsdk1'] = hashlib.sha256((out / 'subsdk1').read_bytes()).hexdigest()
    meta = {'id': VERSION, 'base': BASE, 'main_tail': {'at': hex(TAIL), 'bytes': len(code), 'free_after': TAIL_END - TAIL - len(code)},
            'display_hook': {'at': [hex(a) for a in DISPLAY_AT], 'tail': hex(syms['crm_display_tail'])},
            'module_delta': hex(MODULE_DELTA), 'magic': {'offset': hex(MAGIC_OFF), 'value': hex(MAGIC)}, 'sha256': hashes}
    (out / 'p4r4-build.json').write_text(json.dumps(meta, indent=1), encoding='utf-8')
    return meta


if __name__ == '__main__':
    print(json.dumps(build(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))['main_tail']))
