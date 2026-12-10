"""Execute the candidate shortcuts with the original 1.0.2 case hit-test, item
classification, equip/attachment and weapon-change functions in ARM64 Unicorn.

Usage: test_quick_equip.py <patch folder> <module ELF>
"""
import struct
import sys

from test_c6_special import M, MAIN, MODDELTA, P, G, STOP
from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as R


def check_stick_reports(m):
    """Run the original three Npad normalizers with the inputs returned by nn::hid."""
    u = m.uc
    state, out, report = (P + offset for offset in (0x7000, 0x7100, 0x7200))
    snapshot = MAIN + 0xb2cc00
    ids, = struct.unpack('<Q', u.mem_read(MAIN + 0xb26e60, 8))
    assert struct.unpack('<2I', u.mem_read(MAIN + ids, 8)) == (0x20, 0)
    active = (25000, -21000, -22500, 24000)
    neutral = (0, 0, 0, 0)

    def begin_poll():
        # The native pad poll clears its output; the existing gyro poll
        # clears the snapshot owner once, before querying both IDs.
        m.wq(snapshot, 0)
        m.w(state, bytes(64))
        m.w(out, bytes(64))

    def read_report(style, pad_index, axes, connected=True):
        data = bytearray(40)
        struct.pack_into('<Q', data, 8, 1 if connected else 0)
        struct.pack_into('<4i', data, 16, *axes)
        struct.pack_into('<I', data, 32, (0x15 if style == 2 else 1) if connected else 0)
        m.w(report, bytes(data))
        for reg, value in zip((R.UC_ARM64_REG_X0, R.UC_ARM64_REG_X1,
                               R.UC_ARM64_REG_X2, R.UC_ARM64_REG_X3),
                              (state, out, report, pad_index)):
            u.reg_write(reg, value)
        u.reg_write(R.UC_ARM64_REG_X30, STOP)
        entry = (0x221040, 0x2214e0, 0x221980)[style]
        u.emu_start(MAIN + entry, STOP, count=2200)
        assert u.reg_read(R.UC_ARM64_REG_PC) == STOP
        return (*struct.unpack('<2i', u.mem_read(snapshot + 8, 8)),
                *struct.unpack('<2i', u.mem_read(snapshot + 0xc8, 8)))

    for second_style in (0, 1, 2):
        begin_poll()
        assert read_report(1, 0, active) == active
        assert read_report(second_style, 1, neutral, connected=False) == active
        captured = read_report(second_style, 1, neutral)
        native = struct.unpack('<4h', u.mem_read(out + 0xc, 8))
        assert all(native) and captured == native, (second_style, native, captured)
        assert struct.unpack('<H', u.mem_read(out + 8, 2))[0] != 0
        begin_poll()
        assert read_report(1, 0, neutral) == neutral
        assert read_report(second_style, 1, active) == struct.unpack('<4h', u.mem_read(out + 0xc, 8))
    print('PASS handheld-only and paired reports across all three Npad styles, four axes and buttons')


def check_shortcut_hooks(m, module):
    u = m.uc
    reg = lambda i: getattr(R, 'UC_ARM64_REG_X' + str(i))
    report, pad_data, joy = P + 0x5000, P + 0x5100, P + 0x5200
    directions = {12: 1, 13: 8, 14: 2, 15: 4}
    # Execute all three real Npad styles' digital decode, then the native JOY translation.
    for start in (0x2210a8, 0x221548, 0x2219e8):
        for physical, expected in directions.items():
            for stick, modifier in ((4, 0x8000), (5, 0x4000)):
                m.wq(report + 8, (1 << physical) | (1 << stick))
                u.reg_write(reg(22), report)
                u.reg_write(reg(23), 0)
                u.emu_start(MAIN + start, MAIN + start + 0xe0, count=120)
                translated = u.reg_read(reg(23)) & 0xffff
                m.w(pad_data, struct.pack('<H', translated))
                u.reg_write(reg(20), pad_data)
                u.emu_start(MAIN + 0x25fc8c, MAIN + 0x25fd30, count=100)
                assert u.reg_read(reg(22)) & 0xffff == expected | modifier

    # Actual candidate BL calls and both displaced native targets returning a result.
    for site, target, context, symbol in (
        (0x26014c, 0x362b90, joy, 'crm_custom_pad_entry'),
        (0x2608e0, 0x362b90, joy, 'crm_quick_pad_entry'),
        (0x315f28, 0x338330, P, 'crm_quick_field_entry')
    ):
        off = module + m.sym[symbol] - (MAIN + site)
        assert int.from_bytes(u.mem_read(MAIN + site, 4), 'little') == (
            0x94000000 | ((off >> 2) & 0x3ffffff))
        observed = []
        def native(uc, address, size, _):
            observed.append(address)
            assert uc.reg_read(reg(19)) == context
            uc.reg_write(reg(0), 0xb0d1)
            uc.reg_write(R.UC_ARM64_REG_PC, uc.reg_read(reg(30)))
        hook = u.hook_add(UC_HOOK_CODE, native, begin=MAIN + target, end=MAIN + target)
        try:
            u.reg_write(reg(19), context)
            for i in range(20, 29):
                u.reg_write(reg(i), P + i)
            frame = P + 0x6f00
            u.reg_write(reg(29), frame)
            m.wq(frame + 8, MAIN + 0x2a1e6c)
            sp = u.reg_read(R.UC_ARM64_REG_SP)
            u.emu_start(MAIN + site, MAIN + site + 4, count=2000)
            assert observed == [MAIN + target] and u.reg_read(reg(0)) == 0xb0d1
            assert u.reg_read(R.UC_ARM64_REG_SP) == sp
            assert all(u.reg_read(reg(i)) == P + i for i in range(20, 29))
            assert u.reg_read(reg(29)) == frame
        finally:
            u.hook_del(hook)
    print('PASS three native Npad styles, 24 physical binding chords and installed pad/field hook ABI')


def check_standard_back_turn(m):
    u = m.uc
    orbit, keys = P + 0x4200, P + 0x4300
    m.wq(MAIN + 0xb25da0, orbit)
    m.wq(orbit, orbit + 0x100)
    m.wq(MAIN + 0xb25da8, keys)
    # Follow the game's real input history, including its short grace period
    # after a new B press. A B held before the backward stick may simply run.
    def poll(held, pressed):
        m.wq(keys + 0x18, held)
        m.wq(keys + 0x20, pressed)
        u.reg_write(R.UC_ARM64_REG_X0, P)
        u.emu_start(MAIN + 0x311520, MAIN + 0x311524, count=200)
        assert u.reg_read(R.UC_ARM64_REG_PC) == MAIN + 0x311524
        edge, = struct.unpack('<Q', u.mem_read(keys + 0x20, 8))
        return bool(edge & 0x100)

    back, run = 0x02, 0x40
    for history, expected in (
        ([(back, back), (back | run, run)], [False, True]),
        ([(back | run, back | run)], [True]),
        ([(run, run), (back | run, back)], [False, True]),
        ([(run, run), (run, 0), (run, 0), (back | run, back)], [False] * 4),
    ):
        m.w(P + 0x656, b'\x00')
        assert [poll(*sample) for sample in history] == expected
    print('PASS standard Back then B, simultaneous press and both sides of the B-first grace period')


def check_quick_equip(m, module):
    u = m.uc
    reg = lambda i: getattr(R, 'UC_ARM64_REG_X' + str(i))
    read = lambda a, n: int.from_bytes(u.mem_read(a, n), 'little')
    byte = lambda a, n: m.w(a, bytes([n]))
    half = lambda a, n: m.w(a, struct.pack('<H', n))
    manager = MAIN + 0x124d918
    screen = MAIN + 0x1270f70
    joy, case, board, piece, grid, pieces, shape = (P + i for i in range(0x2000, 0x2700, 0x100))
    items = P + 0x3000
    ids = [35, 39, 1, 14, 47, 48, 71, 83, 16, 4, 6, 66, 37, 65, 109]
    bindings = {}
    writes, sounds, calls = [], [], []
    hooks = []

    def intercept(address, fn):
        def stop(uc, pc, size, _):
            fn()
            uc.reg_write(R.UC_ARM64_REG_PC, uc.reg_read(R.UC_ARM64_REG_X30))
        hooks.append(u.hook_add(UC_HOOK_CODE, stop, begin=address, end=address))

    def selects_turn(native=0, actor=P):
        stops = (MAIN + 0x315f94, MAIN + 0x316018)
        u.reg_write(reg(9), native)
        u.reg_write(reg(19), actor)
        handles = [u.hook_add(UC_HOOK_CODE, lambda uc, *_: uc.emu_stop(),
                              begin=addr, end=addr) for addr in stops]
        try:
            u.emu_start(MAIN + 0x315f90, STOP, count=18)
            pc = u.reg_read(R.UC_ARM64_REG_PC)
            assert pc in stops
            return pc == stops[1]
        finally:
            for hook in handles:
                u.hook_del(hook)

    assert selects_turn(native=1) and not selects_turn()
    def get_slot():
        profile = u.reg_read(reg(1))
        m.w(u.reg_read(reg(2)), struct.pack('<8H', *(bindings.get((profile, i), 0xffff) for i in range(8))))

    def set_slot():
        key = (u.reg_read(reg(1)), u.reg_read(reg(2)))
        value = u.reg_read(reg(3))
        writes.append((key, value))
        bindings[key] = value
        u.reg_write(reg(0), 1)

    def loaded():
        assert u.reg_read(reg(0)) == P
        slot, variant = u.reg_read(reg(1)), u.reg_read(reg(2))
        calls.append(('load', slot, variant))
        byte(G + 0x5034, slot)
        byte(G + 0x5035, variant)

    def call(name, *args):
        for i, value in enumerate(args):
            u.reg_write(reg(i), value)
        u.reg_write(reg(30), STOP)
        u.emu_start(module + m.sym[name], STOP, count=100000)
        assert u.reg_read(R.UC_ARM64_REG_PC) == STOP, name
        return u.reg_read(reg(0))

    def sample(direction, analog=0x50000, caller=0x2a1e6c):
        # Native held, trigger and repeat; each joystick retains its own axis bits.
        for offset in range(0x10, 0x28, 4):
            m.ww(joy + offset, analog | direction)
        call('crm_quick_pad', MAIN, joy, MAIN + caller)
        if caller == 0x2a1e6c:
            u.reg_write(reg(26), MAIN + 0xb1ae08)
            u.emu_start(MAIN + 0x2a1e88, MAIN + 0x2a1ea0, count=15)

    def tap(direction):
        sample(0)
        sample(direction)
        call('crm_quick_field', MAIN, P)
        record = read(manager + 0x10, 8)
        return read(record, 2) if record else None

    def bind(index, direction, modifier, press=None):
        m.wq(piece + 0x30, items + index * 14)
        return call('crm_quick_bind', MAIN, case, board,
                    direction | modifier, direction if press is None else press)

    def campaign(actor, flags):
        byte(G + 0x503c, actor)
        m.ww(G + 0x78, flags)

    # Capture the icon grid after the real equipment manager has chosen its
    # accessory variant. The renderer itself is exercised below at GX level.
    def check_notice():
        m.wf(G + 0xa4, .5)
        draws = []
        def capture():
            icons = struct.unpack('<8H', u.mem_read(u.reg_read(reg(1)), 16))
            cx, cy = (u.reg_read(reg(index)) for index in (3, 4))
            # All eight cards and their active borders fit the 16:9 game view.
            assert cx - 82 >= 6 and cx + 82 <= 506
            assert cy - 56 >= 54 and cy + 56 <= 330
            draws.append((icons, u.reg_read(reg(2)), u.reg_read(reg(5))))
        intercept(module + m.sym['crm_shortcut_icons'], capture)
        intercept(module + m.sym['crm_stock_model_warm'], lambda: None)
        default_slots = bytes(u.mem_read(MAIN+0xb00648, 16*0x140))
        def check_draw_hook():
            controller = MAIN+0xb00648
            calls = []
            def native(uc, address, size, _):
                assert uc.reg_read(reg(0)) == controller
                calls.append(address)
                uc.reg_write(R.UC_ARM64_REG_PC, uc.reg_read(reg(30)))
            hook = u.hook_add(UC_HOOK_CODE, native, begin=MAIN+0x2b12c0, end=MAIN+0x2b12c0)
            try:
                u.reg_write(reg(0), controller)
                sp = u.reg_read(R.UC_ARM64_REG_SP)
                for i in range(19, 30):
                    u.reg_write(reg(i), P+i)
                previous = len(draws)
                u.emu_start(MAIN+0x2a203c, MAIN+0x2a2040, count=100000)
                assert calls == [MAIN+0x2b12c0] and len(draws) == previous+1
                assert u.reg_read(R.UC_ARM64_REG_PC) == MAIN+0x2a2040
                assert u.reg_read(R.UC_ARM64_REG_SP) == sp
                assert all(u.reg_read(reg(i)) == P+i for i in range(19,30))
            finally:
                u.hook_del(hook)
        def draw():
            call('crm_quick_notice_draw', MAIN)
        def confirm(item, index):
            draw()
            icons, selected, alpha = draws[-1]
            assert icons[index] == item and selected == index and alpha == 255
        from test_playable_roles import ROLES
        for actor, flags in ROLES:
            if actor == 1:
                continue
            campaign(actor, flags)
            assert bind(0,8,0x8000) and bind(1,8,0x4000)
            assert tap(8) == 35
            confirm(35,0)
            m.ww(P + 0x114, 0x600)
            check_draw_hook()
            m.ww(P + 0x114, 0)
            assert tap(8) == 39
            confirm(39,1)
            byte(items + 4, 0)
            assert tap(8) == 39
            confirm(39,1)
            assert draws[-1][0][0] == 0xffff
            byte(items + 4, 1)
        for _ in range(75):
            sample(0)
            draw()
        assert 0 < draws[-1][2] < 255
        for _ in range(25):
            sample(0)
            draw()
        n = len(draws)
        draw()
        assert len(draws) == n
        assert tap(8) == 35
        m.ww(screen + 0x2c, 1)
        draw()
        m.ww(screen + 0x2c, 0)
        draw()
        assert len(draws) == n
        assert bytes(u.mem_read(MAIN+0xb00648, 16*0x140)) == default_slots
        print('PASS native HUD draw ABI and aim, present/sold icon slots across campaigns, fade and menu cancellation')

    try:
        m.wq(MAIN + 0xb25d78, MAIN + 0xb1ae08)
        m.wq(MAIN + 0xb25d88, MAIN + 0x113b398)
        m.wq(MAIN + 0xb25f60, manager)
        m.wq(MAIN + 0xb26c98, screen)
        m.wq(MAIN + 0xb1ae08, G)
        m.wq(MAIN + 0x113b398, P)
        byte(G + 0x28, 3)
        half(G + 0x5028, 600)
        m.ww(P + 0x114, 0)
        m.wq(manager + 0x20, items)
        m.ww(manager + 0x30, len(ids))
        for i, item_id in enumerate(ids):
            # Base record, owner 0, one instance positioned on the main board.
            m.w(items + i * 14, struct.pack('<HHBB7xB', item_id, 1, 1, 0, 1))
        m.wq(case, board)
        m.wq(case + 0x58, board)
        m.wq(board, grid)
        m.w(board + 8, bytes([2, 2, 1]))
        m.wq(board + 0x10, pieces)
        m.wq(pieces, piece)
        m.wq(piece + 8, shape)
        m.w(grid, bytes([1, 0, 0, 0]))
        m.w(shape, bytes([1, 1]) + bytes(10) + b'1')
        # Imported trigonometry on one unrotated shape at (0,0).
        intercept(MAIN + 0x654050, lambda: u.reg_write(R.UC_ARM64_REG_S0, 0x3f800000))
        intercept(MAIN + 0x654060, lambda: u.reg_write(R.UC_ARM64_REG_S0, 0))
        intercept(module + m.sym['crm_shortcut_profile'], get_slot)
        intercept(module + m.sym['crm_shortcut_set'], set_slot)
        intercept(MAIN + 0x261c20, lambda: sounds.append(u.reg_read(reg(1))))
        for off, name in ((0x263b00, 'stop sound'), (0x33b190, 'release'),
                          (0x33b3e0, 'initialize'), (0x3118a0, 'reset aim')):
            intercept(MAIN + off, lambda name=name: calls.append(name))
        intercept(MAIN + 0x33b3b0, loaded)

        from test_playable_roles import ROLES
        for profile, (actor, flags) in enumerate(ROLES):
            if actor == 1:
                continue
            prior_sounds = len(sounds)
            campaign(actor, flags)
            for index in range(8):
                direction = (8, 2, 4, 1)[index // 2]
                assert bind(index, direction, (0x8000, 0x4000)[index % 2]) == 1
                assert writes[-1] == ((profile, index), ids[index])
            assert len(sounds) == prior_sounds + 8
            # Empty cell, regular navigation, diagonals, repeat, both buttons, wrong type.
            count = len(writes)
            assert bind(0, 8, 0) == 0
            for args in ((0, 8, 0xc000), (0, 9, 0x8000), (0, 8, 0x8000, 0),
                         (9, 8, 0x8000), (10, 8, 0x8000), (11, 8, 0x8000)):
                assert bind(*args) == 1
            byte(board + 0x48, 1)
            assert bind(0, 8, 0x8000) == 1
            byte(board + 0x48, 0)
            m.wq(case + 0x20, piece)
            assert bind(0, 8, 0x8000) == 1
            m.wq(case + 0x20, 0)
            assert len(writes) == count

            for pair, direction in enumerate((8, 2, 4, 1)):
                assert tap(direction) == ids[2 * pair]
                assert read(joy + 0x14, 4) == 0x50000
                count = len(calls)
                for _ in range(4):
                    sample(direction)
                    call('crm_quick_field', MAIN, P)
                assert len(calls) == count
                assert tap(direction) == ids[2 * pair + 1]
                assert tap(direction) == ids[2 * pair]

        # The equipped ID can include an attachment variant such as Red9 + stock.
        campaign(0, 0)
        # Bind the two special Leon rewards from the actual case and alternate
        # them using the same physical direction and the native equip action.
        assert bind(ids.index(65), 8, 0x8000)
        assert bind(ids.index(109), 8, 0x4000)
        assert {tap(8), tap(8)} == {65, 109}
        assert bind(0, 8, 0x8000) and bind(1, 8, 0x4000)
        red_index = ids.index(37)
        stock = items + ids.index(66) * 14
        half(stock + 6, 1)
        half(stock + 8, red_index)
        assert bind(red_index, 8, 0x8000) and tap(8) == 37
        assert read(manager + 0x18, 2) == 38
        display = P+0x18000
        call('crm_shortcut_owned_icons', MAIN, 0, display)
        assert read(display, 2) == 38  # Red9 shows its fitted stock in the grid.

        assert tap(8) == 39
        # Sold, in transit, wrong owner and zero-count fallback to the surviving slot.
        backup = bytes(u.mem_read(items + red_index * 14, 14))
        for off, value in ((4, 0), (13, 0), (5, 1), (2, 0)):
            byte(items + red_index * 14 + off, value)
            assert tap(8) == 39
            m.w(items + red_index * 14, backup)

        assert bind(ids.index(16), 2, 0x8000)
        assert tap(2) == 16 and read(G + 0x5034, 1) == 48
        assert calls[-5:-3] == ['stop sound', 'release']
        assert calls[-2:] == ['initialize', 'reset aim']

        # Walk/run directions combine two bindings in the actual native map.
        # Isolate a single KEY_FORWARD node without changing the mapper's code.
        keymap, node, logical = P + 0x6800, P + 0x6900, P + 0x6a00
        m.wq(keymap + 8, node)
        m.wq(node + 0x20, 1)
        m.wq(node + 0x28, 0x80008)  # analog stick up OR D-pad up
        for analog, expected in ((0, 0), (0x80000, 1)):
            sample(8, analog=analog)
            m.wq(logical + 0x18, 0)
            u.reg_write(reg(0), keymap)
            u.reg_write(reg(19), joy)
            u.reg_write(reg(24), logical)
            u.emu_start(MAIN + 0x2608f8, MAIN + 0x26096c, count=1800)
            assert read(logical + 0x18, 8) == expected

        # Enter via the retail player action dispatcher, using its ordinary
        # no-aim/no-knife predicates and each eligible locomotion substate.
        m.wq(MAIN + 0xb25da8, logical)
        m.wq(logical + 0x18, 0x41)  # KEY_FORWARD | KEY_RUN
        intercept(MAIN + 0x338230, lambda: u.reg_write(reg(0), 0))
        intercept(MAIN + 0x338330, lambda: u.reg_write(reg(0), 0))
        assert tap(1) == 71
        for state in range(6):
            m.ww(P + 0x114, state << 8)
            sample(0)
            sample(4 if state % 2 else 2)
            saved_sp = u.reg_read(R.UC_ARM64_REG_SP)
            u.reg_write(reg(0), P)
            u.emu_start(MAIN + 0x315e80, MAIN + 0x315f2c, count=50000)
            assert u.reg_read(R.UC_ARM64_REG_PC) == MAIN + 0x315f2c
            actual = read(read(manager + 0x10, 8), 2)
            assert actual == (47 if state % 2 else 16), (state, actual)
            u.reg_write(R.UC_ARM64_REG_SP, saved_sp)
        m.ww(P + 0x114, 0)
        assert tap(2) == 16
        for addr, value in ((G + 0x1a8, 0x10000000), (G + 0x5098, 0x04040000),
                            (G + 0x5090, 0x1000), (screen + 0x2c, 1), (P + 0x114, 0x900)):
            m.ww(addr, value)
            sample(0)
            sample(4)
            assert read(joy + 0x14, 4) == 0x50004
            call('crm_quick_field', MAIN, P)
            assert read(read(manager + 0x10, 8), 2) == 16
            m.ww(addr, 0)
        # Run the merchant's retail contact store. Its visit bit survives
        # the return to play, including when the merchant is visited again.
        u.reg_write(reg(9), G + 0x5098)
        u.reg_write(reg(10), 0)
        u.emu_start(MAIN + 0x4d5d84, MAIN + 0x4d5d8c, count=2)
        assert read(G + 0x5098, 4) == 0x40000
        m.wq(logical + 0x18, 0)  # The earlier sprint input has been released.
        m.wq(MAIN + 0x124ec50, 0)
        m.ww(MAIN + 0xb2cc28, 0)
        m.ww(joy, 0)
        # Load 20, talk at the typewriter, then leave the Buy/Sell/Tune screen.
        # These are the live game and subscreen values on either side of that exit.
        for _ in range(2):
            m.ww(G + 0x1a8, 0xffffffbf)
            m.w(G + 0x5090, struct.pack('<III', 0x10c0010, 0x206, 0x4040000))
            m.ww(screen + 0x2c, 16)
            m.ww(joy + 4, -100 & 0xffffffff)
            sample(0)
            sample(4 | 0x20)
            call('crm_quick_field', MAIN, P)
            assert read(joy + 0x14, 4) & 0x2f == 0x24
            assert not (read(logical + 0x20, 8) & 0x100)
            m.ww(G + 0x1a8, 0)
            m.ww(screen + 0x2c, 0)
            m.w(G + 0x5090, struct.pack('<II', 0x3080110, 0x204))
            m.ww(G + 0x5098, read(G + 0x5098, 4) & ~0x4000000)
            assert read(G + 0x5098, 4) == 0x40000
            assert tap(4) == 47 and read(joy + 0x14, 4) == 0x50000
            assert tap(2) == 16
            m.w(MAIN + 0x113176c, bytes([10]))
            sample(0)
            sample(0x20)
            call('crm_quick_field', MAIN, P)
            assert not (read(logical + 0x20, 8) & 0x100)
            assert selects_turn() and not selects_turn()
            m.wq(logical + 0x20, 0)
        sample(0)
        m.ww(joy + 4, 0)
        m.w(G + 0x5090, bytes(12))
        print('PASS repeat merchant visits: native navigation in shop, equip and back+R on return')
        # Run a complete field poll and the actual equip/turn selector before,
        # during and after the native boarding sequence. The ship's moving
        # floor can clear and reacquire its passenger contact between updates.
        for room, actor, vehicle_flags in ((0x10f, 0, 0), (0x21b, 0, 0),
                                           (0x30f, 0, 0x800000), (0x334, 0, 0x800000),
                                           (0x508, 2, 0), (0x513, 2, 0)):
            campaign(actor, 0x1000 if actor else 0)
            m.ww(G + 0x5020, room | (3 << 16))
            assert bind(4, 4, 0x8000) and bind(8, 2, 0x8000)
            for phase, contact in (('on foot', 0), ('boarding', 0x20), ('onboard', 0x20),
                                   ('docking', 0), ('landed', 0)):
                locked = phase == 'boarding'
                status = 0x03080110 | contact | (0x1000 if locked else 0)
                m.w(G + 0x5090, struct.pack('<IIII', status, 0x12000200 if locked else 0x204,
                                             vehicle_flags, 0x04000000))
                m.ww(G + 0x1a8, 0x80400100 if locked else 0)
                byte(MAIN + 0x113176c, 17 if locked else 10)
                if locked:
                    old = read(manager + 0x10, 8)
                    sample(0)
                    sample(4)
                    call('crm_quick_field', MAIN, P)
                    assert read(joy + 0x14, 4) & 0xf == 4 and read(manager + 0x10, 8) == old
                else:
                    assert tap(2) == 16 and tap(4) == 47, (hex(room), phase)
                    assert read(joy + 0x14, 4) == 0x50000
                m.ww(joy + 4, -100 & 0xffffffff)
                sample(0)
                sample(0x20)
                call('crm_quick_field', MAIN, P)
                assert selects_turn() == (not locked), (hex(room), phase, 'Back + R')
        campaign(0, 0)
        sample(0)
        # The synchronous streaming loop also polls Npad while the field is
        # playable. Controller edges and queued actions belong to the field tick.
        for direction, expected, callers in ((2, 16, (0x2a1e6c, 0x8b08c)), (4, 47, (0x8b08c, 0x2a1e6c))):
            sample(0)
            for caller in callers:
                sample(direction, caller=caller)
                assert read(joy + 0x14, 4) & 0xf == (direction if caller == 0x8b08c else 0)
            call('crm_quick_field', MAIN, P)
            assert read(read(manager + 0x10, 8), 2) == expected, ('interleaved field equip', callers)
        for io_first in (False, True):
            sample(0)
            for caller in ((0x8b08c, 0x2a1e6c) if io_first else (0x2a1e6c, 0x8b08c)):
                sample(0x20, caller=caller)
            call('crm_quick_field', MAIN, P)
            assert selects_turn() and not selects_turn(), ('interleaved Back + R', io_first)
        assert tap(2) == 16 and tap(4) == 47
        sample(0)
        sample(2 | 0x20)
        m.ww(G + 0x1a8, 0x80400100)  # An actual scene lock cancels both requests.
        sample(2 | 0x20, caller=0x8b08c)
        m.ww(G + 0x1a8, 0)
        sample(2 | 0x20)             # Held through the lock, no new field press.
        call('crm_quick_field', MAIN, P)
        assert read(read(manager + 0x10, 8), 2) == 47 and not selects_turn()
        sample(0)
        m.ww(joy + 4, 0)
        m.w(G + 0x5090, bytes(16))
        assert tap(2) == 16
        print('PASS shortcut equip and Back+R across six rides and interleaved native I/O input polls')
        m.ww(P + 0x114, 0x600)
        assert tap(8) == 16 and read(joy + 0x14, 4) == 0x50000
        m.ww(P + 0x114, 0)
        # Pending presses expire while blocked and on each input poll.
        sample(0)
        sample(1)
        sample(0)
        call('crm_quick_field', MAIN, P)
        assert read(read(manager + 0x10, 8), 2) == 16
        sample(1, caller=0x8b08c)
        assert read(joy + 0x14, 4) == 0x50001
        call('crm_quick_field', MAIN, P)
        sample(0)
        sample(1)
        m.ww(G + 0x5380, read(G + 0x5380, 4) + 1)
        call('crm_quick_field', MAIN, P)
        assert read(read(manager + 0x10, 8), 2) == 16
        campaign(1, 0)  # The playable Ashley has no weapon.
        sample(4)
        assert read(joy + 0x14, 4) == 0x50004
        count = len(writes)
        assert bind(1, 2, 0x8000) and len(writes) == count
        check_notice()
        # A light or diagonal retreat is already a real walk even when the
        # native JOY axis never reaches -30. Follow the actual field key edge.
        from test_playable_roles import ROLES
        byte(MAIN + 0x113176c, 10)
        m.ww(MAIN + 0xb2cc28, 1)
        m.wq(MAIN + 0x124ec50, 2)
        m.wq(logical + 0x18, 2)
        m.ww(P + 0x114, 0x10200)
        for actor, flags in ROLES:
            campaign(actor, flags)
            for x, y, expected in ((0,-10482,True),(6300,-12500,True),
                                   (0,-4700,False),(14000,-7500,False),(0,16000,False)):
                m.w(joy, struct.pack('<ii', 0, -11))
                m.w(MAIN + 0xb2cc20, struct.pack('<ii', x, y))
                sample(0)
                for edge in (True, False):
                    m.wq(logical + 0x20, 0)
                    sample(0x20)
                    call('crm_quick_field', MAIN, P)
                    assert not (read(logical + 0x20, 8) & 0x100)
                    assert selects_turn() == (expected and edge) and not selects_turn()
                    assert bool(read(joy + 0x14,4) & 0x20) != expected

        # The normalized JOY sample is changed before native edge production.
        # Rotate all assignable buttons, including triggers, stick clicks and Plus.
        masks = (0x200,0x100,0x800,0x400,0x40,0x20,0x80,0x10,0x8000,0x4000,0x1000)
        default_mapping = bytes(u.mem_read(module + m.sym['crm_button_bindings'], 11))
        default_mask = read(module + m.sym['crm_buttons_changed'], 4)
        assert default_mapping[0] == 3 and default_mask == masks[0] | masks[3]
        mapping = bytes(range(1,11)) + bytes([0])
        m.w(module + m.sym['crm_button_bindings'], mapping)
        m.ww(module + m.sym['crm_buttons_changed'], sum(masks))
        m.ww(P + 0x114, 0)
        def remap(physical):
            m.ww(joy+0x14, physical)
            call('crm_custom_pad', MAIN, joy)
            return read(joy+0x14, 4)
        for actor, flags in ROLES:
            campaign(actor, flags)
            remap(0)
            for i, mask in enumerate(masks):
                assert remap(masks[mapping[i]] | 0x200f) == mask | 0x200f
                assert bool(read(joy+10,1)) == bool(mask & 0x80)
                assert bool(read(joy+11,1)) == bool(mask & 0x10)
            assert remap(masks[0] | masks[1]) == (masks[-1] | masks[0])
            m.ww(screen + 0x2c, 1)
            assert remap(masks[1]) == 0  # held across the boundary, no menu confirm
            assert remap(0) == 0 and remap(masks[1]) == masks[1]
            m.ww(screen + 0x2c, 0)
            assert remap(masks[1]) == 0
            remap(0)
            m.ww(G + 0x1a8, 0x10000000)
            assert remap(masks[3]) == masks[3]  # native QTE input
            m.ww(G + 0x1a8, 0)
        remap(0)
        m.ww(P + 0x114, 0x03010004)
        m.wq(MAIN + 0xb067a8, MAIN + 0xa4950)  # normal farm kick
        m.ww(G + 0x5098, 0x40000000)
        assert remap(masks[mapping[6]]) == masks[6]
        m.ww(P + 0x114, 0)
        m.ww(G + 0x5098, 0)
        assert remap(masks[mapping[6]]) == masks[6]  # aim held through the kick exit
        remap(0)
        # D-right still equips the registered weapon after all buttons are reassigned.
        campaign(0, 0)
        m.ww(joy + 4, 0)
        assert bind(4, 2, 0x8000)
        sample(0)
        sample(remap(2), analog=0)
        call('crm_quick_field', MAIN, P)
        assert read(read(manager + 0x10, 8), 2) == ids[4]
        remap(0)
        # Recreate the overlapping rows of each retail key map. Run the game's
        # actual tree lookup, the installed action hook and the interaction handler.
        m.wq(MAIN + 0xb25d78, MAIN + 0xb1ae08)
        m.wq(MAIN + 0xb25e88, P + 0x5e00)
        interact = (1 << 10) | (1 << 19) | (1 << 31)
        commands = {0:interact, 1:1<<18, 3:0, 4:1<<11, 5:1<<5,
                    6:1<<4, 7:1<<7, 9:1<<9}
        for layout in range(3):
            retail = {4:0x80 if layout else 0x20, 5:0x40 if layout else 0x80,
                      7:0x610 if layout else 0x600, 9:0x20 if layout else 0x10,
                      10:0x400, 11:0x40, 18:0x100, 19:0x600, 31:0x600}
            # Sorted right children make a valid map for the retail lower_bound.
            first = P + 0x7200
            m.wq(keymap + 8, first)
            for i, (bit, raw) in enumerate(retail.items()):
                entry = first + 0x40*i
                m.wq(entry, 0)
                m.wq(entry+8, entry+0x40 if i+1 < len(retail) else 0)
                m.wq(entry+0x20, 1<<bit)
                m.wq(entry+0x28, raw)
            for actor, flags in ROLES:
                campaign(actor, flags)
                for actions in [(), *((i,) for i in commands), (6,7), (6,1), (6,0), (4,7)]:
                    remap(0)
                    physical = sum(masks[mapping[i]] for i in actions)
                    expected = sum(commands[i] for i in actions)
                    sample(remap(physical), analog=0)
                    m.wq(logical + 0x18, 0)
                    u.reg_write(reg(0), keymap)
                    u.reg_write(reg(19), joy)
                    u.reg_write(reg(24), logical)
                    u.emu_start(MAIN + 0x2608f8, MAIN + 0x260970, count=8000)
                    assert u.reg_read(reg(9)) == read(logical+0x18,8) == expected, (layout,actor,actions)
                    m.wq(logical+0x20, expected)  # first frame after release
                    m.ww(G+0x5090, 0)
                    u.reg_write(reg(30), STOP)
                    u.emu_start(MAIN+0x317710, STOP, count=100)
                    assert read(G+0x5090,4) == (0x60004000 if 0 in actions else 0)
                    m.ww(G+0x5090, 0)
        remap(0)
        m.w(module + m.sym['crm_button_bindings'], default_mapping)
        m.ww(module + m.sym['crm_buttons_changed'], default_mask)
        for actor, flags in ROLES:
            campaign(actor, flags)
            for physical, expected in ((masks[3], interact), (masks[0], 0)):
                remap(0)
                sample(remap(physical), analog=0)
                m.wq(logical + 0x18, 0)
                u.reg_write(reg(0), keymap)
                u.reg_write(reg(19), joy)
                u.reg_write(reg(24), logical)
                u.emu_start(MAIN + 0x2608f8, MAIN + 0x260970, count=8000)
                assert read(logical + 0x18,8) == expected
        # A field interaction can start a scripted player action, e.g. pushing
        # a cabinet, which then reads the held key with native mapping. The
        # bound interaction key keeps working there; other held keys and menus,
        # events or QTEs still block a key whose meaning changes.
        Y, A, R_KEY = masks[3], masks[0], masks[5]
        for actor, flags in ROLES:
            campaign(actor, flags)
            remap(0)
            assert remap(Y) == masks[0]              # field: Y drives interaction
            m.ww(P + 0x114, 0x900)                   # scripted action, e.g. push
            assert remap(Y) == Y                     # held Y: native check/confirm
            assert remap(Y | A) == Y | A             # A keeps its native meaning
            m.ww(P + 0x114, 0)
            assert remap(Y | A) == masks[0]          # back in field, Y still held
            assert remap(Y) == masks[0] and remap(0) == 0
            # Held field spare A becomes native A in the scripted action: blocked.
            assert remap(A) == masks[3]
            m.ww(P + 0x114, 0x900)
            assert remap(A) == 0 and remap(0) == 0 and remap(A) == A
            m.ww(P + 0x114, 0)
            remap(0)
            # Menus, events and QTEs still drain a held interaction key.
            for addr, value in ((screen + 0x2c, 1), (G + 0x1a8, 0x10000000)):
                assert remap(Y) == masks[0]
                m.ww(P + 0x114, 0x900)
                m.ww(addr, value)
                assert remap(Y) == 0
                m.ww(addr, 0)
                assert remap(Y) == 0                 # held until released
                assert remap(0) == 0 and remap(Y) == Y
                m.ww(P + 0x114, 0)
                assert remap(Y) == masks[0] and remap(0) == 0
        # A custom interaction key also continues a scripted action. It
        # reaches the native check key there, and Y follows its field binding.
        custom = bytearray(default_mapping)
        custom[0], custom[5] = 5, 3                  # R interacts, Y recenters
        m.w(module + m.sym['crm_button_bindings'], bytes(custom))
        m.ww(module + m.sym['crm_buttons_changed'], masks[0] | masks[3] | masks[5])
        for actor, flags in ROLES:
            campaign(actor, flags)
            remap(0)
            assert remap(R_KEY) == masks[0]
            m.ww(P + 0x114, 0x900)
            assert remap(R_KEY) == Y                 # carried, native check
            assert remap(R_KEY | Y) == Y             # Y is not interaction now
            assert remap(0) == 0 and remap(Y) == 0 and remap(A) == A
            m.ww(P + 0x114, 0)
            remap(0)
        m.w(module + m.sym['crm_button_bindings'], default_mapping)
        m.ww(module + m.sym['crm_buttons_changed'], default_mask)
        remap(0)
        print('PASS held interaction key continues scripted actions (push) in nine roles; '
              'menus, events and QTEs still block it; custom interaction key reaches native check')
        print('PASS default Y -> check/melee and A -> spare through retail field mapping in nine roles')
        print('PASS action bindings in all nine roles and three retail control types: separate fire, '
              'interaction and reload, simultaneous aim, fixed movement/weapon slots and menu controls')
    finally:
        for hook in hooks:
            u.hook_del(hook)
    print('PASS eight armed profiles and unarmed Ashley, all eight slots, held/diagonal/menu/aim input, '
          'native case lookup, weapon types, attachment resolution and equip/refresh, '
          'real field frame counter, key mapper and six locomotion dispatch states')


def stock_archives():
    """Optional user's own RomFS files. CI uses a generated two-material model."""
    import os
    from pathlib import Path

    mesh = bytearray(0x150)
    # One front-facing triangle and the separate native case-shadow quad.
    struct.pack_into('<Q', mesh, 0x18, 0xc0)
    struct.pack_into('<H', mesh, 0x2a, 2)
    struct.pack_into('<Q', mesh, 0x30, 0x100)
    struct.pack_into('<Q', mesh, 0x48, 0x60)
    struct.pack_into('<H', mesh, 0x58, 7)
    pts = [(-40,0,0),(0,20,0),(40,0,0),(-50,-50,1),(-50,50,1),(50,50,1),(50,-50,1)]
    for i,p in enumerate(pts):
        struct.pack_into('<fff',mesh,0x60+i*12,*p)
        struct.pack_into('<ff',mesh,0xc0+i*8,i/7.,i/7.)
    for i,(kind,n) in enumerate(((5,3),(8,4))):
        pos = 0x100+i*40
        mesh[pos+11] = 4 if i else 0
        struct.pack_into('<IIIHH',mesh,pos+24,8,1 if not i else 2,1,kind,n)
    def template(index):
        t = bytearray(0x48)
        struct.pack_into('<IIQQ',t,0,0x12345678,1,0x10,0x20)
        struct.pack_into('<HHIQ',t,0x20,64,64,14,0x40)
        struct.pack_into('<II',t,0x40,0x3b000009,index)
        return t
    count = 300
    data = bytearray(16+8*count)
    struct.pack_into('<I',data,0,count)
    for i in range(count):
        struct.pack_into('<I',data,16+4*i,len(data))
        data[16+4*(count+i):20+4*(count+i)] = b'TPL\0' if i%2 else b'BIN\0'
        data.extend(template(i) if i%2 else mesh)
    return [Path(os.environ[k]).read_bytes() if k in os.environ else bytes(data)
            for k in ('CRM_ICON_QA_ARCHIVE','CRM_ICON_QA_ADA_ARCHIVE')]


def check_icon_geometry(m, module):
    archives = stock_archives()
    u = m.uc
    reg = lambda i: getattr(R,'UC_ARM64_REG_X'+str(i))
    def arg(i): return u.reg_read(reg(i))
    def scalar(i):
        value = u.reg_read(getattr(R,'UC_ARM64_REG_S'+str(i)))
        return struct.unpack('<f',struct.pack('<I',value))[0]
    def ret(v): u.reg_write(reg(0),v)
    def hook(off,fn):
        def intercept(uc,pc,size,_):
            fn()
            uc.reg_write(R.UC_ARM64_REG_PC, arg(30))
        hooks.append(u.hook_add(UC_HOOK_CODE,intercept,begin=MAIN+off,end=MAIN+off))
    slots=P+0x18020
    memory=0x690000000
    u.mem_map(memory,0x1200000)
    hooks,opens,texrefs,batches,requests=[],[],[],[],[]
    current=None
    queued=[]
    chunks=[]
    def open_archive():
        path=bytes(u.mem_read(arg(1),46)).split(b'\0',1)[0].decode()
        assert path.startswith(('Contents:/bio4/ss/chs/','Contents:/bio4/ss/eng/')),path
        assert path.rsplit('/',1)[1] in ('ss_pzzl.dat','omk_pzzl.dat'),path
        i=int(path.endswith('omk_pzzl.dat')); opens.append(i)
        m.wq(arg(0),i+1);ret(0)
    def alloc(): ret(memory+opens[-1]*0x400000)
    def read():
        raw=archives[arg(1)-1]
        offset,length=arg(2),arg(4)
        assert 0<length<=96*1024 and offset+length<=len(raw)
        m.w(arg(3),raw[offset:offset+length]);m.wq(arg(0),length);ret(0)
        chunks.append(length)
    def begin():
        nonlocal current
        assert current is None
        current=[arg(0),arg(2),[],[]]
    def position(): current[2].append((scalar(0),scalar(1)))
    def color(): current[3].append(tuple(arg(i)&255 for i in range(4)))
    def submit():
        nonlocal current
        if current[0]!=0x90:
            assert current[1]==len(current[2])==len(current[3])
        assert arg(0)==(0x2f if current[0]==0x90 else 0x34)
        batches.append(current);current=None
    def reserve_run():
        assert current[0]==0x90 and 32<arg(0)<=32+64*3*16
        addr=memory+0xb00000+len(queued)*0x1000
        m.w(addr+8,struct.pack('<HH',arg(0),2))
        queued.append((current,addr))
        ret(addr)
    def batch_color():
        assert arg(0)==P
        current[3].append(tuple(arg(i)&255 for i in range(1,5)))
    def texobj():
        pack,index=struct.unpack('<II',u.mem_read(arg(1),8))
        texrefs.append((pack,index))
        m.ww(arg(1)+4,0xff00003c)  # GXInitTexObj caches a GPU handle in its source words
        assert arg(2)>0 and arg(3)>0
    def install_pack(pack,place):
        data=memory+0x900000+place*0x20000
        registry=MAIN+0x11829b0+16*place
        m.wq(registry,data);m.ww(registry+8,pack);m.ww(data,pack);m.ww(data+4,512)
        for i in range(512):m.wq(data+8+8*i,data+0x2000+i*32)
    def render(ids,selected,alpha=255,center=(89,115)):
        nonlocal current
        batches.clear();texrefs.clear();queued.clear()
        m.w(slots,struct.pack('<8H',*ids))
        for i,v in enumerate((MAIN,slots,selected,*center,alpha)):u.reg_write(reg(i),v)
        u.reg_write(R.UC_ARM64_REG_S0,0x3f800000);u.reg_write(reg(30),STOP)
        u.emu_start(module+m.sym['crm_shortcut_icons'],STOP,count=4000000)
        assert u.reg_read(R.UC_ARM64_REG_PC)==STOP and current is None
        for current,addr in queued:
            m.wq(MAIN+0xb27030,memory+0xa00000)
            m.wq(memory+0xa00000+2*8,P)
            execute=struct.unpack('<Q',u.mem_read(addr,8))[0]
            u.reg_write(reg(0),addr);u.reg_write(reg(30),STOP)
            u.emu_start(execute,STOP,count=100000)
            assert u.reg_read(R.UC_ARM64_REG_PC)==STOP
        current=None
        tiles=[b for b in batches if b[0]==0x80]
        assert len(tiles)==8, 'extra quad at center of cross'
        assert [i for i,b in enumerate(tiles) if b[1]==16]==[selected]
        centers=[]
        for _,n,xy,_ in tiles:
            x,y=xy[4 if n==16 else 0]
            centers.append((x+17-center[0],y+10-center[1]))
        assert centers==[(0,-22),(0,-45),(27,0),(64,0),(0,22),(0,45),(-27,0),(-64,0)]
        models=[b for b in batches if b[0]==0x90]
        for _,count,xy,rgba in models:
            assert count==len(xy)==len(rgba) and count%3==0
            assert all(abs(x-center[0])<=81 and abs(y-center[1])<=55 for x,y in xy)
            assert all(rgb[:3]==(255,255,255) and 0<rgb[3]<alpha for rgb in rgba)
        return list(texrefs),sum(b[1] for b in models)
    try:
        for off in (0x27a0d0,0x2515e0,0x279780,0x2507d0,0x2511a0,0x251260,0x250ea0,
                    0x251140,0x251460,0x250f70,0x251f80,0x251580,0x251520,0x251a80,
                    0x251a20,0x24fd30,0x251f20,0x251e90,0x251c10,0x2508d0,0x250850,0x252000,
                    0x654830,0x282180):hook(off,lambda:None)
        hook(0x24fb30,begin);hook(0x250bc0,position);hook(0x24fd80,color);hook(0x250060,submit)
        hook(0x24fb80,reserve_run);hook(0x23a180,position);hook(0x23a490,batch_color)
        hook(0x23a4e0,lambda:None)
        hook(0x23cc10,texobj); hook(0x654810,open_archive);hook(0x282040,alloc);hook(0x654820,read)
        hook(0x654850,lambda:(m.wq(arg(0),len(archives[arg(1)-1])),ret(0)))
        hook(0x24dac0,lambda:requests.append((arg(1),arg(2))))
        m.wq(MAIN+0xb1ae10,G+0x1000)
        m.w(G+0x1008,b'\x07')
        m.w(G+0x503c,b'\0\0'); m.wq(MAIN+0xb1ae08,G)
        m.ww(G+0x78,0)
        for i in range(64):m.ww(MAIN+0x11829b0+i*16+8,0xffffffff)
        for i,pack in enumerate((0x3b000009,0x2e000009)):install_pack(pack,i)
        def warm(id):
            for _ in range(2+sum((len(a)+98303)//98304 for a in archives)):
                u.reg_write(reg(30),STOP)
                u.emu_start(module+m.sym['crm_stock_frame'],STOP,count=100)
                for i,v in enumerate((MAIN,id,0)):u.reg_write(reg(i),v)
                u.reg_write(reg(30),STOP)
                u.emu_start(module+m.sym['crm_stock_model_warm'],STOP,count=4000000)
                assert u.reg_read(R.UC_ARM64_REG_PC)==STOP
        warm(39)
        reads_before=len(chunks)
        seen={}
        for item in range(0x110):
            u.reg_write(reg(0),item);u.reg_write(reg(1),P+0x18800);u.reg_write(reg(30),STOP)
            u.emu_start(MAIN+0x2970d0,STOP,count=200)
            if u.mem_read(P+0x18802,1)[0] in (1,3):
                tex,count=render([item]+[0xffff]*7,0)
                assert tex and count>0, ('missing stock material',item)
                seen[item]=tex
        assert len(seen)==39 and len({tuple(seen[i]) for i in (1,2,14)})==3
        assert len(chunks)==reads_before
        assert seen[40]==seen[65] and seen[38]==seen[37] and seen[23]!=seen[109]
        repeated=[39]+[0xffff]*7
        first=render(repeated,0)
        assert first[0] and first[1]>0 and render(repeated,0)==first
        assert opens==[0]
        assert render([0xffff]*8,0)==([],0)
        m.w(G+0x503c,b'\x02')
        m.ww(G+0x78,0x1000)
        warm(39)
        for selected in range(8):
            tex,count=render([39,14,37,50,81,153,109,171],selected,90,center=(256,185))
            assert len(tex)>=8 and count>=24
        assert opens==[0,1]
        for item in seen:
            mats,vertices=render([item]+[0xffff]*7,0,center=(256,185))
            assert mats and vertices>0, ('Ada missing stock material',item)
        # The field may ask for a pack before anyone has opened the case.
        # An engine load in progress can expose raw offsets for one frame.
        m.w(G+0x503c,b'\0')
        m.ww(G+0x78,0)
        m.ww(memory+0x900000+4,0)
        assert render(repeated,0)==([],0) and not requests
        registry=MAIN+0x11829b0
        for i in range(64):m.ww(registry+16*i+8,0x6000+i)
        assert render(repeated,0)==([],0) and not requests  # registry full
        m.ww(registry+8,0xffffffff)
        assert render(repeated,0)==([],0) and render(repeated,0)==([],0)
        assert requests==[(first[0][0][0],0)]
        install_pack(first[0][0][0],0)
        assert render(repeated,0)==first
        m.ww(registry+8,0xffffffff)
        assert render(repeated,0)==([],0) and requests==[(first[0][0][0],0)]*2
        install_pack(first[0][0][0],0)
        # Reallocation can reuse the old archive's address. Refresh cached
        # model pointers when the game's language setting changes.
        m.w(G+0x1008,b'\x01')
        warm(39)
        assert render(repeated,0)==first and opens==[0,1,0]
    finally:
        for handle in hooks:u.hook_del(handle)
        u.mem_unmap(memory,0x1200000)
    print('PASS 39 native item IDs, stock BIN/TPL rendering, aliases and attachments, '
          'two campaigns, eight translucent slots, selection and empty center')


if __name__ == '__main__':
    machine = M(sys.argv[1], sys.argv[2])
    check_stick_reports(machine)
    check_shortcut_hooks(machine, MAIN + MODDELTA)
    check_quick_equip(machine, MAIN + MODDELTA)
    check_standard_back_turn(machine)
    check_icon_geometry(machine, MAIN + MODDELTA)
