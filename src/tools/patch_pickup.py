"""Skip the pickup question for the two native ground-item handlers."""
import argparse
import shutil
import struct
from pathlib import Path

import crm_build as cb
import patchdiff as pd
from patch_gyro_poll import MOD_DELTA, _bl, symbol


YES = 0x52800028                     # mov w8, #1
EDITS = (
    (0x4a0a14, 0x394526a8, YES),
    (0x4a1374, 0x39452688, YES),
)
HOOKS = (
    (0x4a04b4, 0x94000713, 'crm_pickup_begin_model'),
    (0x4a0ee0, 0x94000488, 'crm_pickup_begin_unloaded'),
    (0x4a05fc, 0x97f843f1, 'crm_pickup_remember_item'),
    (0x4a0934, 0x97f84323, 'crm_pickup_remember_item'),
    (0x4a1038, 0x97f84162, 'crm_pickup_remember_item'),
    (0x4a1368, 0x97f84096, 'crm_pickup_remember_item'),
    (0x4a0ba0, 0x97f5c2f4, 'crm_pickup_close_model'),
    (0x4a1494, 0x320003f5, 'crm_pickup_success_unloaded'),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('src', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('elf', type=Path)
    args = parser.parse_args()
    if args.src.resolve() == args.out.resolve():
        parser.error('source and output packages must differ')
    original = pd.flat('main')
    expected = pd.apply('main', args.src)
    hooks = tuple((site, old, _bl(site, MOD_DELTA + symbol(args.elf, name)))
                  for site, old, name in HOOKS)
    for site, old, new in EDITS + hooks:
        assert struct.unpack_from('<I', original, site)[0] == old, hex(site)
        assert struct.unpack_from('<I', expected, site)[0] == old, hex(site)
        struct.pack_into('<I', expected, site, new)

    main_name = f'{pd.MODULES["main"]}.ips'
    args.out.mkdir(parents=True, exist_ok=True)
    for path in args.src.iterdir():
        if path.is_file() and path.name != main_name:
            shutil.copy2(path, args.out / path.name)
    records = []
    for start, end in pd.diff_ranges(original, expected, gap=0):
        for pos in range(start, end, 0xffff):
            records.append((pos + 0x100, bytes(expected[pos:min(end, pos + 0xffff)])))
    cb.write_ips(args.out / main_name, records)
    assert pd.apply('main', args.out) == expected
    print('Pickup follows native accept, case placement and cancellation: PASS')


if __name__ == '__main__':
    main()
