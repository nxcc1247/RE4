#!/usr/bin/env python3
"""Patch settings menu call sites to redirect into a local module.

Usage:
    python tools/patch_settings_menu.py <src> <out> <local_module_elf> [--check]
"""
import argparse
import shutil
import struct
from pathlib import Path

import patchdiff as pd
import crm_build as cb
from patch_gyro_poll import symbol, _bl, MOD_DELTA

EDITS = (
    (0x2f0024, 0x94001a53, 'crm_menu_draw_entry'),
    (0x2f0480, 0x97f4c570, 'crm_menu_tip_entry'),
    (0x2f13b4, 0x35000a68, 'crm_menu_select_entry'),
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
    for site, old, name in EDITS:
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
    print('Native settings patch: PASS')


if __name__ == '__main__':
    main()
