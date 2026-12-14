#!/usr/bin/env python3
"""Patch QTE/grab call sites to redirect into a local module.

Route active events to their own progress or completion code after retail input handling.

Usage:
    python tools/patch_qte.py <src> <out> <local_module_elf> [--check]
"""
import argparse
import shutil
import struct
from pathlib import Path

import patchdiff as pd
import crm_build as cb
from patch_gyro_poll import symbol, _bl, MOD_DELTA

# The same table assembles the retail continuations and validates the displaced
# instruction. A wrong condition or destination must fail before packaging.
def event_sites():
    table = Path(__file__).resolve().parents[1] / 'module/src/qte_events.inc'
    for line in table.read_text(encoding='ascii').splitlines():
        if not line or line.startswith('//'):
            continue
        kind, args = line.split(' ', 1)
        name, *values = args.split(', ')
        yield kind, 'crm_' + name, values


def decision_edits():
    for kind, name, values in event_sites():
        if kind == 'step':
            _, site, advance, idle = (int(value, 0) for value in values)
            if advance == site + 4:
                op, dest = 0x34000000, idle  # cbz w0, idle
            else:
                assert idle == site + 4
                op, dest = 0x35000000, advance  # cbnz w0, advance
            word = op | (((dest - site) // 4 & 0x7ffff) << 5)
        elif kind == 'escape':
            site, cond, dest, taken = values
            site, dest = int(site, 0), int(dest, 0)
            condition = {'hs': 2, 'lo': 3, 'hi': 8, 'ls': 9}[cond]
            assert bool(int(taken)) == (cond in ('hi', 'hs'))
            word = 0x54000000 | (((dest - site) // 4 & 0x7ffff) << 5) | condition
        elif kind == 'select_escape':
            offset, dst, priority = values
            site = int(offset, 0)
            rd, rn = int(dst[1:]), int(priority[1:])
            word = 0x1a808000 | (rd << 16) | (rn << 5) | rd  # csel dst, priority, dst, hi
        else:
            raise ValueError(kind)
        yield site, word, name


# Each reaction hook follows a native prompt and enters its existing success path.
SCENE_REACTIONS = (
    (0x3edd24, 0x900039c8, 'crm_scene_dodge_high', 0x3ee054),
    (0x3edfbc, 0x900039c8, 'crm_scene_dodge_low', 0x3ee054),
    (0x3ee008, 0xf00039a8, 'crm_scene_dodge_pair', 0x3ee054),
    (0x3ef158, 0xd00039a8, 'crm_scene_jump', 0x3ef3a4),
    (0x422390, 0xf0003808, 'crm_scene_laser_first', 0x4223e4),
    (0x422628, 0xf0003808, 'crm_scene_laser_second', 0x42267c),
    (0x423348, 0xd0003808, 'crm_scene_laser_final', 0x42338c),
)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('src', type=Path)
    ap.add_argument('out', type=Path)
    ap.add_argument('elf', type=Path)
    ap.add_argument('--check', action='store_true')
    args = ap.parse_args()

    src, out, elf = args.src, args.out, args.elf

    if src.resolve() == out.resolve():
        ap.error('source and output packages must differ')

    orig_source = pd.apply('main', src)
    expected = bytearray(orig_source)
    edits = list(decision_edits())
    edits.append((0x3ecf4c, 0xf90002df, 'crm_statue_run_reset'))
    edits.append((0x6a08, 0x3607f780, 'crm_reaction_dispatch'))
    edits.extend((site, word, name) for site, word, name, _ in SCENE_REACTIONS)
    for site, old, name in edits:
        (cur,) = struct.unpack_from('<I', expected, site)
        assert cur == old, (
            f'{name} @ 0x{site:x}: expected 0x{old:08x}, got 0x{cur:08x}')
        struct.pack_into('<I', expected, site,
                         _bl(site, MOD_DELTA + symbol(elf, name)))

    other_files = [f'{stem}.ips' for module, stem in pd.MODULES.items()
                   if module != 'main'] + ['subsdk1']

    if not args.check:
        out.mkdir(parents=True, exist_ok=True)
        orig = pd.flat('main')
        records = []
        for start, end in pd.diff_ranges(orig, expected, gap=0):
            pos = start
            while pos < end:
                n = min(end - pos, 0xffff)
                records.append((pos + 0x100, bytes(expected[pos:pos + n])))
                pos += n
        cb.write_ips(out / f'{pd.MODULES["main"]}.ips', records)
        for name in other_files:
            shutil.copy2(src / name, out / name)

    assert pd.apply('main', out) == expected
    for name in other_files:
        assert (out / name).read_bytes() == (src / name).read_bytes(), name
    print('Native QTE patch: PASS')


if __name__ == '__main__':
    main()
