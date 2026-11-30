"""Execute the r100 ambush identity test inside the native villager death routine."""
from pathlib import Path
import struct
import sys

from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as arm
from test_c6_special import G, M, MAIN, P


def main(package, module):
    m = M(package, module)
    u = m.uc
    # The two outcomes continue in the original routine. The fade branch
    # stores 0x303 at actor+0x114; the hold branch advances only its substate.
    fade, hold = MAIN + 0xa65c4, MAIN + 0xa6624
    for address in (fade, hold):
        u.hook_add(UC_HOOK_CODE, lambda uc, *_: uc.emu_stop(), begin=address, end=address)

    for room in (0x100, 0x101, 0x104, 0x400, 0x404, 0x405, 0x510):
        for slot in (*range(8), 0x12, 0x13, 0x26, 0x27, 0xff):
            for flags, actor_type, variant, placement in (
                (0, 1, 0, 0), (1 << 28, 1, 0, 0), (0x100, 1, 1, 0),
                (0x100, 1, 0, 0), (0x8000003c, 1, 0, 0), (0x2000003c, 1, 0, 0),
                (0x0900003c, 1, 0, 0), (0, 6, 0, 0), (0, 1, 0, 0x39)):
                m.w(G+0x5020, struct.pack('<H', room))
                m.ww(P+0x48c, flags)
                for offset, value in ((0x458,slot), (0x119,actor_type),
                                      (0xb8c,variant), (0x445,placement)):
                    m.w(P+offset, bytes([value]))
                u.reg_write(arm.UC_ARM64_REG_X8,G+0x5020)
                u.reg_write(arm.UC_ARM64_REG_W9, room>>8)
                u.reg_write(arm.UC_ARM64_REG_X19, P)
                u.emu_start(MAIN+0xa6548, 0, count=50)
                room_keeps_actor = room == 0x100 and slot not in (3, 4, 5)
                actor_keeps_body = flags & (1 << 28) or (variant == 1 and flags & 0x100)
                special_type = actor_type in (2, 6, 10, 13, 26) or placement == 0x39
                keep = room_keeps_actor or actor_keeps_body or special_type
                expected = hold if keep and not 0x400 <= room <= 0x404 else fade
                actual = u.reg_read(arm.UC_ARM64_REG_PC)
                assert actual == expected, (hex(room), slot, hex(actual), hex(expected))
    print('PASS outdoor r100 ambush cleanup, indoor victim, other placements, actor flags and other rooms')


if __name__ == '__main__':
    main(*(Path(s) for s in sys.argv[1:]))
