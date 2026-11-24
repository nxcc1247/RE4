"""Execute the candidate shortcuts with the original 1.0.2 case hit-test, item
classification, equip/attachment and weapon-change functions in ARM64 Unicorn.

Usage: test_quick_equip.py <patch folder> <module ELF>
"""
import struct
import sys

from test_c6_special import M, MAIN, MODDELTA, P, G, STOP
from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as R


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
    print('PASS three native Npad styles, 24 physical binding chords, both installed BLs and native ABI')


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
    ids = [35, 39, 1, 14, 47, 48, 71, 83, 16, 4, 6, 66, 37]
    bindings = {}
    writes, sounds, calls = [], [], []
    hooks = []

    def intercept(address, fn):
        def stop(uc, pc, size, _):
            fn()
            uc.reg_write(R.UC_ARM64_REG_PC, uc.reg_read(R.UC_ARM64_REG_X30))
        hooks.append(u.hook_add(UC_HOOK_CODE, stop, begin=address, end=address))

    def get_slot():
        result = bindings.get((u.reg_read(reg(1)), u.reg_read(reg(2))), 0xffff)
        u.reg_write(reg(0), result)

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
        for actor, flags in ((0,0),(2,0x1000),(2,0x80000000)):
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
        intercept(module + m.sym['crm_shortcut_get'], get_slot)
        intercept(module + m.sym['crm_shortcut_set'], set_slot)
        intercept(MAIN + 0x261c20, lambda: sounds.append(u.reg_read(reg(1))))
        for off, name in ((0x263b00, 'stop sound'), (0x33b190, 'release'),
                          (0x33b3e0, 'initialize'), (0x3118a0, 'reset aim')):
            intercept(MAIN + off, lambda name=name: calls.append(name))
        intercept(MAIN + 0x33b3b0, loaded)

        for profile, (actor, flags) in enumerate(((0, 0), (2, 0x1000), (2, 0x80000000))):
            campaign(actor, flags)
            for index in range(8):
                direction = (8, 2, 4, 1)[index // 2]
                assert bind(index, direction, (0x8000, 0x4000)[index % 2]) == 1
                assert writes[-1] == ((profile, index), ids[index])
            assert len(sounds) == (profile + 1) * 8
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
        for addr, value in ((G + 0x1a8, 0x10000000), (G + 0x5098, 0x40000),
                            (G + 0x5090, 0x1000), (screen + 0x2c, 1), (P + 0x114, 0x900)):
            m.ww(addr, value)
            sample(0)
            sample(4)
            assert read(joy + 0x14, 4) == 0x50004
            call('crm_quick_field', MAIN, P)
            assert read(read(manager + 0x10, 8), 2) == 16
            m.ww(addr, 0)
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
        campaign(2, 0x40000000)
        sample(4)
        assert read(joy + 0x14, 4) == 0x50004
        count = len(writes)
        assert bind(1, 2, 0x8000) and len(writes) == count
        check_notice()
    finally:
        for hook in hooks:
            u.hook_del(hook)
    print('PASS three campaigns, all eight slots, held/diagonal/menu/aim input, '
          'native case lookup, weapon types, attachment resolution and equip/refresh, '
          'real field frame counter, key mapper and six locomotion dispatch states')


def check_icon_geometry(m, module):
    u = m.uc
    reg = lambda i: getattr(R, 'UC_ARM64_REG_X' + str(i))
    def read_float(regid):
        return struct.unpack('<f',struct.pack('<I',u.reg_read(regid)))[0]

    hooks = []
    def intercept(off, callback):
        def wrapped(uc, pc, size, _):
            callback()
            uc.reg_write(R.UC_ARM64_REG_PC, uc.reg_read(reg(30)))
        hooks.append(u.hook_add(UC_HOOK_CODE,wrapped,begin=MAIN+off,end=MAIN+off))
    draws, batches = [], []
    pending = []
    def begin():
        assert not batches, 'GXBegin would discard an unsubmitted primitive'
        batches.append([u.reg_read(reg(0)),u.reg_read(reg(2)),[]])
    def pos():
        assert not pending and read_float(R.UC_ARM64_REG_S2) == 0
        pending.extend([read_float(R.UC_ARM64_REG_S0),read_float(R.UC_ARM64_REG_S1)])
    def color():
        assert len(pending) == 2
        rgba = tuple(u.reg_read(reg(i))&255 for i in range(4))
        batches[-1][2].append((*pending,rgba))
        pending.clear()
    def finish():
        assert batches and len(batches[-1][2]) == batches[-1][1] and not pending
        assert u.reg_read(reg(0)) == 0x34
        draws.append(batches.pop())

    try:
        # Host intercepts at the original graphics command entry points.
        # Geometry, material choices and attachment composition run in ARM64.
        for off in (0x27a0d0,0x2515e0,0x279780,0x2507d0,0x2511a0,0x251260,0x250ea0,
                    0x251140,0x251460,0x250f70,0x251f80,0x251580,0x251520,0x251a80,
                    0x251a20,0x24fd30,0x251f20,0x251e90):
            intercept(off, lambda: None)
        intercept(0x24fb30,begin)
        intercept(0x250bc0,pos)
        intercept(0x24fd80,color)
        intercept(0x250060,finish)
        addr = P+0x18020
        def render(slots,selected,alpha=255,center=(89,115)):
            m.w(addr,struct.pack('<8H',*slots))
            draws.clear()
            for i,v in enumerate((MAIN,addr,selected,*center,alpha)):
                u.reg_write(reg(i),v)
            u.reg_write(R.UC_ARM64_REG_S0,0x3f800000)
            u.reg_write(reg(30),STOP)
            u.emu_start(module+m.sym['crm_shortcut_icons'],STOP,count=500000)
            assert u.reg_read(R.UC_ARM64_REG_PC)==STOP
            assert not batches, 'last primitive never submitted'
            sample=draws
            pad, *tiles = [b for b in sample if b[0] == 0x80]
            assert pad[1] == 20
            pad_colors = [v[2] for v in pad[2][::4]]
            assert [i for i,c in enumerate(pad_colors[1:]) if c != pad_colors[0]] == [selected//2]
            assert len(tiles)==8 and [i for i,b in enumerate(tiles) if b[1]==16]==[selected]
            centers = []
            for _,count,vertices in tiles:
                # The selected tile adds its border before the background quad.
                x,y,_ = vertices[4 if count == 16 else 0]
                centers.append((x + 17 - center[0], y + 10 - center[1]))
            for i,(x,y) in enumerate(centers):
                for j,(other_x,other_y) in enumerate(centers[:i]):
                    border = int(selected in (i,j))
                    assert abs(x-other_x) > 34+border or abs(y-other_y) > 20+border
            for direction,(dx,dy) in enumerate(((0,-1),(1,0),(0,1),(-1,0))):
                near,far = centers[2*direction:2*direction+2]
                assert near[0]*dy == near[1]*dx and far[0]*dy == far[1]*dx
                near_distance = near[0]*dx + near[1]*dy
                far_distance = far[0]*dx + far[1]*dy
                assert near_distance > 0 and far_distance-near_distance > (34 if dx else 20)
            for mode,count,vertices in sample:
                assert count==len(vertices) and mode in (0x80,0x98)
                assert all(abs(x-center[0])<88 and abs(y-center[1])<57 and 0<col[3]<=alpha
                           for x,y,col in vertices)
            return tuple(tuple(b[2]) for b in sample if b[0]==0x98)
        signatures = {}
        for item in range(0x110):
            u.reg_write(reg(0),item)
            u.reg_write(reg(1),P+0x18800)
            u.reg_write(reg(30),STOP)
            u.emu_start(MAIN+0x2970d0,STOP,count=200)
            if u.mem_read(P+0x18802,1)[0] not in (1,3):
                continue
            shape=render([item]+[0xffff]*7,0)
            assert shape, ('missing silhouette',item)
            if shape in signatures:
                assert (signatures[shape],item)==(33,64)  # same Punisher
            else:
                signatures[shape]=item
        assert len(signatures)==38
        assert not render([0xffff]*8,2)
        assert render([1,14,37,50,81,153,109,171],4,63)
        for selected in range(8):
            render([0xffff]*8,selected,center=(256,185))  # same layout in the case
    finally:
        for h in hooks:
            u.hook_del(h)
    print('PASS all 39 bindable IDs classified by native ItemInfo; native HUD geometry, variants, opacity and eight slots')


if __name__ == '__main__':
    machine = M(sys.argv[1], sys.argv[2])
    check_shortcut_hooks(machine, MAIN + MODDELTA)
    check_quick_equip(machine, MAIN + MODDELTA)
    check_icon_geometry(machine, MAIN + MODDELTA)
