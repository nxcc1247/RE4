"""Exercise the native village death and encounter music exit conditions."""
from pathlib import Path
import struct
import sys

from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as arm
import patchdiff as pd
from test_c6_special import G, M, MAIN, P, STACK, STOP


def test_encounter_music(m):
    u = m.uc
    start_music, stop_music = 0x2664b0, 0x266780
    stock = pd.flat('main')[:pd.TEXT_END['main']]
    counts = {start_music: 0, stop_music: 0}
    for index, (word,) in enumerate(struct.iter_unpack('<I', stock)):
        if word >> 26 not in (0b000101, 0b100101):  # B and BL include tail calls
            continue
        offset = index * 4
        displacement = ((word & 0x3ffffff) ^ 0x2000000) - 0x2000000
        target = offset + displacement * 4
        if target in counts:
            assert u.mem_read(MAIN+offset, 4) == stock[offset:offset+4], hex(offset)
            counts[target] += 1
    assert counts == {start_music: 143, stop_music: 141}, counts

    # r104 consults four wave flags before asking the native enemy manager
    # whether a villager is still fighting. Keep a visible crow and villager
    # model present throughout, including after the final enemy is defeated.
    flags, room_work, manager = G+0x2000, G+0x3000, G+0x4000
    enemy, crow, stride = P+0x1000, P+0x2000, 0x1000
    m.wq(MAIN+0xb25d78, MAIN+0xb1ae08)
    m.wq(MAIN+0x126a018, room_work)
    m.wq(room_work+0x168, 0x1234)
    m.ww(G+0x5020, 0x104)
    m.wq(MAIN+0xb25e00, manager)
    m.wq(manager+8, enemy)
    m.ww(manager+0x10, 2)
    m.ww(manager+0x14, stride)
    for actor, kind in ((enemy, 0x12), (crow, 0x23)):
        m.ww(actor+8, 3)
        m.w(actor+0x118, bytes([kind]))
        m.ww(actor+0x488, 1 << 5)

    music_events = []
    def external(uc, address, size, user):
        offset = address - MAIN
        result = uc.reg_read(arm.UC_ARM64_REG_X0)
        if offset == 0x1c2e0:  # Player detected
            result = 1
        elif offset == 0x495d80:  # Current room save
            assert uc.reg_read(arm.UC_ARM64_REG_W1) == 0x104
            result = flags
        elif offset in counts:
            music_events.append((offset, result))
        uc.reg_write(arm.UC_ARM64_REG_X0, result)
        uc.reg_write(arm.UC_ARM64_REG_PC, uc.reg_read(arm.UC_ARM64_REG_X30))
        if offset == 0x4a6740:  # Yield to the next game tick
            assert result == 1
            uc.emu_stop()

    for offset in (0x1c2e0, 0x495d80, start_music, stop_music, 0x4a6740):
        u.hook_add(UC_HOOK_CODE, external, begin=MAIN+offset, end=MAIN+offset)
    u.reg_write(arm.UC_ARM64_REG_SP, STACK+0x80000)
    u.reg_write(arm.UC_ARM64_REG_X30, STOP)
    pc = MAIN+0x371680
    all_waves = 0x12480000
    for missing in (0x10000000, 0x02000000, 0x00400000, 0x00080000, 0):
        m.ww(flags+4, all_waves ^ missing)
        u.emu_start(pc, STOP, count=400)
        pc = u.reg_read(arm.UC_ARM64_REG_PC)
        assert pc == MAIN+(0x3716e0 if missing else 0x37174c), hex(pc)
        assert music_events == [(start_music, 1)]
    m.ww(enemy+0x488, 0)
    u.emu_start(pc, STOP, count=400)
    assert u.reg_read(arm.UC_ARM64_REG_PC) == STOP
    assert music_events == [(start_music, 1), (stop_music, 3)], music_events
    assert bytes(u.mem_read(room_work+0x168, 8)) == bytes(8)
    print('PASS 284 native music call sites; valley waits for waves and last threat, then stops with visible bodies')


def main(package, module):
    m = M(package, module)
    u = m.uc
    # No patch should replace the original game's room exemption.
    start, end = 0xa6548, 0xa6564
    assert u.mem_read(MAIN + start, end - start) == pd.flat('main')[start:end]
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
                room_keeps_actor = room == 0x100
                actor_keeps_body = flags & (1 << 28) or (variant == 1 and flags & 0x100)
                special_type = actor_type in (2, 6, 10, 13, 26) or placement == 0x39
                keep = room_keeps_actor or actor_keeps_body or special_type
                expected = hold if keep and not 0x400 <= room <= 0x404 else fade
                actual = u.reg_read(arm.UC_ARM64_REG_PC)
                assert actual == expected, (hex(room), slot, hex(actual), hex(expected))
    print('PASS retail r100 death rule and retained ambush bodies, indoor victim, actor flags and other rooms')
    test_encounter_music(m)


if __name__ == '__main__':
    main(*(Path(s) for s in sys.argv[1:]))
