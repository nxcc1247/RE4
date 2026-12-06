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
import elf2nso
from patch_gyro_poll import symbol, _bl, MOD_DELTA

EDITS = (
    (0x22149c, _bl(0x22149c, 0x1e4864), 'crm_capture_sticks'),  # FullKey
    (0x22193c, _bl(0x22193c, 0x1e4864), 'crm_capture_sticks'),  # Handheld
    (0x221df0, _bl(0x221df0, 0x1e4864), 'crm_capture_sticks'),  # JoyDual
    (0x19ccc, _bl(0x19ccc, 0x655850), 'crm_controls_hook_prefix'),
    (0x2efce8, 0x940018ae, 'crm_menu_first_entry'),
    (0x2efe88, 0x94001aba, 'crm_menu_invert_entry'),
    (0x2f0024, 0x94001a53, 'crm_menu_draw_entry'),
    (0x2f0358, 0xf8697901, 'crm_menu_tip_key_entry'),
    (0x2f0480, 0x97f4c570, 'crm_menu_tip_entry'),
    (0x2f11e0, 0x34000720, 'crm_menu_cancel_entry'),
    (0x2f13a0, 0x3947a288, 'crm_menu_select_entry'),
    (0x1bcd74, 0x9405b2c1, 'crm_buttons_route'),
    (0x6ba0, 0x940aaa88, 'crm_ashley_prompt'),
    (0x1fe98, 0x39401268, 'crm_ashley_icon_refresh'),
    (0x20020, 0x9409b280, 'crm_ashley_icon'),
    (0x260a9c, _bl(0x260a9c, 0x655c08) ^ 0x80000000, 'crm_pad_field_input'),
    (0x260aa0, 0xf9000b08, 'crm_publish_field_input'),
    (0x1bf9c8, 0x94008adf, 'crm_buttons_run'),
    (0x315f0c, 0x940cfff1, 'crm_buttons_reload_free'),
    (0x314544, _bl(0x314544, 0x316b00), 'crm_ada_bow_reload_held'),
    (0x3147d4, _bl(0x3147d4, 0x316b00), 'crm_ada_bow_reload_held'),
    (0x332dcc, _bl(0x332dcc, 0x316b00), 'crm_rifle_reload_held'),
    (0x333068, _bl(0x333068, 0x316b00), 'crm_rifle_reload_held'),
    (0x34545c, _bl(0x34545c, 0x316b00), 'crm_buttons_reload_held'),
    (0x3456a8, _bl(0x3456a8, 0x316b00), 'crm_buttons_reload_held'),
    (0x3271d0, 0x94007541, 'crm_buttons_reload_held'),
    (0x32747c, 0x94007496, 'crm_buttons_reload_held'),
    (0x335264, 0x94003d1c, 'crm_buttons_reload_held'),
    (0x3354e8, 0x94003c7b, 'crm_buttons_reload_held'),
    (0x25fb78, _bl(0x25fb78, 0x655cd4), 'crm_settings_tick'),
    (0x2608e0, _bl(0x2608e0, 0x362b90), 'crm_quick_pad_entry'),
    (0x26014c, _bl(0x26014c, 0x362b90), 'crm_custom_pad_entry'),
    (0x26096c, 0xf9400f09, 'crm_action_keys'),
    (0x315f28, _bl(0x315f28, 0x338330), 'crm_quick_field_entry'),
    (0x315f90, 0x37000449, 'crm_select_walk_turn'),
    (0x2a203c, _bl(0x2a203c, 0x2b12c0), 'crm_quick_notice_entry'),
    (0x8adbc, _bl(0x8adbc, 0x653ec0), 'crm_quick_io_sleep_entry'),
    (0x4952f0, _bl(0x4952f0, 0x89610), 'crm_shortcut_rel_request'),
    (0x49534c, 0xf0003496, 'crm_shortcut_rel_observe'),
    (0x4d0ae8, _bl(0x4d0ae8, 0x356030), 'crm_case_select_entry'),
    (0x4ccd7c, 0xd63f0100, 'crm_case_model_entry'),
    (0x4d1644, _bl(0x4d1644, 0x4cefe0), 'crm_case_list_entry'),
    (0x4d1a5c, 0xb9412268, 'crm_case_assignment_entry'),
    (0x4d206c, 0x398bd288, 'crm_case_command_index'),
)

# These leaf classifiers own LR. Tail-branch and replay the comparison.
RIFLE_COMPARE = (
    (0x655f24, 'crm_rifle_reload_entry'),
    (0x1aa0a4, 'crm_rifle_reload_free'),
    (0x3388b4, 'crm_rifle_reload_intent'),
)

# The controller page starts at row 3 on a 720p viewport. A sixth visible row
# fits below the gyro label and keeps the QTE entry visible with the preset.
VISIBLE_ROWS = (0x2efba4, 0x2a0403e6, 0x528000c6)

# Stack 999 for update 1.0.2 redirects all nine item-info returns here.
# Only types 2, 3 and 6 receive a new uint16 stack cap; other fields pass through.
STACK_START = 0x655850
STACK_RETURNS = (0x297144,0x29718c,0x2971c8,0x297204,0x297240,
                 0x297288,0x2972e4,0x297330,0x297370)
STACK_RULE = bytes.fromhex('28084039 1f090071 a0000054 1f0d0071 60000054 '
                           '1f190071 61000054 e87c8052 28080079 c0035fd6')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('src', type=Path)
    ap.add_argument('out', type=Path)
    ap.add_argument('elf', type=Path)
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--stack-999', action='store_true')
    args = ap.parse_args()

    src, out, elf = args.src, args.out, args.elf

    if src.resolve() == out.resolve():
        ap.error('source and output packages must differ')

    orig_source = pd.apply('main', src)
    expected = bytearray(orig_source)
    prefix = symbol(elf, 'crm_controls_hook_prefix')
    loads, _ = elf2nso.load_segments(elf.read_bytes())
    end = STACK_START + len(STACK_RULE)
    assert expected[STACK_START:end] == elf2nso._vread(loads, prefix, len(STACK_RULE))
    assert not any(pd.flat('main')[STACK_START:end])
    expected[STACK_START:end] = STACK_RULE if args.stack_999 else bytes(len(STACK_RULE))
    for site in STACK_RETURNS:
        assert struct.unpack_from('<I', expected, site)[0] == 0xd65f03c0
        if args.stack_999:
            struct.pack_into('<I', expected, site, _bl(site, STACK_START) & 0x7fffffff)
    # The historical orbit routine used to publish its calculated animation
    # direction as held buttons and replace both physical left-stick axes.
    # Only its facing, magnitude and owner belong to the movement solver now.
    for site, old, new in (VISIBLE_ROWS,
            (0x3301a4, 0x51000508, 0xd503201f),  # all three control types use modern R/R3
            (0x3301a8, 0x7100051f, 0x7100091f),  # cmp w8, #2
            (0x1c0638, 0xf9000f1c, 0xd503201f),  # calculated sprint
            (0x1deb54, 0xf9000f08, 0xd503201f),  # forward clip
            (0x1dfda4, 0xf9000f1c, 0xd503201f),  # centered stick
            (0x328078, 0xf9000f1c, 0xd503201f),  # camera lock contention
            (0x1f8068, 0x2900267f, 0xd503201f)): # JOY left axes
        assert struct.unpack_from('<I', expected, site)[0] == old, hex(site)
        struct.pack_into('<I', expected, site, new)
    for site, old, name in EDITS:
        (cur,) = struct.unpack_from('<I', expected, site)
        assert cur == old, (
            f'{name} @ 0x{site:x}: expected 0x{old:08x}, got 0x{cur:08x}')
        struct.pack_into('<I', expected, site,
                         _bl(site, MOD_DELTA + symbol(elf, name)))

    for site, name in RIFLE_COMPARE:
        assert struct.unpack_from('<I', expected, site)[0] == 0xeb09011f, hex(site)
        target = MOD_DELTA + symbol(elf, name)
        struct.pack_into('<I', expected, site, _bl(site, target) & ~(1 << 31))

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
