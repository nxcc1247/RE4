#!/usr/bin/env python3
"""Patch QTE/grab call sites to redirect into a local module.

Candidate patch built only on supported paths. Uses native targets for the
crm_scene_mash, crm_scene_quick, crm_boss_mash, and crm_grab_count symbols.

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

# (site, native_target, name) family tuples; original BL is derived from source.
FAMILIES = (
    ('scene_mash', 0x261390,
     (0x1bca68, 0x179a38, 0x208238, 0x2e7708, 0x3ecf30, 0x3eeeac, 0x3eef5c,
      0x41f80c, 0x41f820, 0x448bc8, 0x448c74,
      # Engaged mechanisms with a one-way native progress accumulator.
      0x39af48, 0x3adf2c, 0x3bf0b4, 0x3e9efc)),
    ('scene_quick', 0x6c10,
     (0x6a04,)),
    ('boss_mash', 0x261390,
     (0x104328, 0x104ce0, 0x104da4, 0x306ef4)),
    ('grab_count', 0x337080,
     (0xb7f1c, 0xb9188, 0xb9198, 0xbac98, 0xbaf44, 0xbaf54, 0xbbdb4, 0xfe468, 0x11de0c,
      0x122914, 0x13ff10, 0x142798, 0x143678, 0x14cf54, 0x14e1fc,
      0x15b1f0, 0x15d098, 0x1721a8, 0x197d60)),
)

EDITS = tuple(
    (site, target, f'crm_{name}')
    for name, target, sites in FAMILIES
    for site in sites
)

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
    edits = [(site, _bl(site, target), name) for site, target, name in EDITS]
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
