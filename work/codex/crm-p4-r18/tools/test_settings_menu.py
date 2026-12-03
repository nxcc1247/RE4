"""Verify the native Controls menu, its submenus and input routing."""
from itertools import product
from pathlib import Path
import struct
import sys

import elf2nso
from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import *
from test_c6_special import M, MAIN, MODDELTA, P, G, STOP
from test_quick_slots import check_quick_slots


def check_settings_store(m, module, settings):
    u = m.uc
    mgr = P + 0x7600
    files = {1: b'CRM\x01\x0a\xf5\0\0', 2: b'CRM\x02\x19\xe6\0\0',
             4: b'CRM\x03\x00\xff\x0b\xf4', 5: b'CRM\x03\x00\xff\x07\x00'}
    uid = 0
    writes = []
    mount_available = True
    def sdk(uc, address, *_):
        a, b, c, d = (uc.reg_read(r) for r in (UC_ARM64_REG_X0, UC_ARM64_REG_X1,
                                               UC_ARM64_REG_X2, UC_ARM64_REG_X3))
        offset = address - MAIN
        result = 0
        if offset == 0x21fd60:
            result = mgr
        elif offset == 0x6547c0 and not mount_available:
            result = 0x402
        elif offset == 0x654810:  # Open file for the active Switch user.
            if uid not in files:
                result = 0x202
            else:
                m.wq(a, uid)
        elif offset == 0x654850:
            m.wq(a, len(files[b]))
        elif offset == 0x654820:
            m.wq(a, len(files[b]))
            m.w(d, files[b])
        elif offset == 0x654840:
            files[uid] = bytes(b)
        elif offset == 0x654870:
            files[a] = bytes(u.mem_read(c, d))
        elif offset == 0x6547f0:
            writes.append(uid)
        uc.reg_write(UC_ARM64_REG_X0, result)
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    hooks = [u.hook_add(UC_HOOK_CODE, sdk, begin=MAIN + n, end=MAIN + n)
             for n in (0x21fd60, 0x6547c0, 0x654800, 0x654810, 0x654820,
                       0x654830, 0x654840, 0x654850, 0x654870, 0x6547f0)]
    def call(name, setting=0, step=0):
        for reg, value in ((UC_ARM64_REG_X0, MAIN), (UC_ARM64_REG_W1, setting),
                           (UC_ARM64_REG_W2, step), (UC_ARM64_REG_X30, STOP)):
            u.reg_write(reg, value)
        u.emu_start(module + m.sym[name], STOP, count=5000)
        assert u.reg_read(UC_ARM64_REG_PC) == STOP
        return int.from_bytes(u.mem_read(settings, 4), 'little')

    try:
        for uid, expected in ((1, 0x0a), (2, 0x19), (3, 1), (4, 1), (5, 1)):
            m.wq(mgr + 0x10, uid)
            assert call('crm_settings_load') == expected
            if uid in (1, 2, 3):
                assert call('crm_settings_change', 5, 1) == expected | (6 << 8)
                assert files[uid] == b'CRM\x03' + bytes([expected, 255 ^ expected, 6, 249])
        for uid, expected in ((2,0x19), (1,0x0a), (3,1)):
            m.wq(mgr + 0x10, uid)
            assert call('crm_settings_load') == expected | 6 << 8
        assert writes == [1,2,3]
        mount_available = False
        assert call('crm_settings_change', 5, 1) == (1 | 6 << 8)
        assert u.reg_read(UC_ARM64_REG_X0) == 0
        uid = 2
        m.wq(mgr + 0x10, uid)
        assert call('crm_settings_load') == 1
        mount_available = True
        assert call('crm_settings_change', 5, 1) == (0x19 | 7 << 8)
        assert writes == [1,2,3,2]
    finally:
        for hook in hooks:
            u.hook_del(hook)
    print('PASS v1/v2 migration, default values, corruption checks and per-user v3 save/reload')


def check_case_controls(m, module):
    """Replay the patched idle cursor call. Distinguish sorting from slot chords."""
    u = m.uc
    puzzle, board, menu, joy = (P + n for n in (0x2000, 0x3000, 0x4000, 0x5000))
    m.wq(MAIN + 0xb25dc0, joy)
    m.wq(puzzle + 0x20, 0)
    m.wq(puzzle + 0x28, 0)
    m.ww(menu + 0x2c, 0)
    calls = []

    def intercept(uc, address, _size, kind):
        calls.append(kind)
        a, b, c = (uc.reg_read(reg) for reg in (UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2))
        if kind == 'bind':
            assert (a, b, c) == (MAIN, puzzle, board)
            held = uc.reg_read(UC_ARM64_REG_X3)
            result = int(bool(held & 0xc000 and held & 15))
        elif kind == 'sort':
            assert (a, b, c) == (puzzle, board, MAIN)
            result = 1
        else:
            assert (a, b, c) == (puzzle, board, 1)
            result = 3
        uc.reg_write(UC_ARM64_REG_X0, result)
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    hooks = [u.hook_add(UC_HOOK_CODE, intercept, kind, begin=addr, end=addr)
             for kind, addr in [('bind', module + m.sym['crm_quick_bind']),
                                ('sort', module + m.sym['crm_case_sort']), ('cursor', MAIN + 0x356030)]]

    def frame(previous, held):
        calls.clear()
        for off, value in ((0x10, previous), (0x14, held), (0x18, held & ~previous)):
            m.ww(joy + off, value)
        for reg, value in ((UC_ARM64_REG_X0, puzzle), (UC_ARM64_REG_X1, board),
                           (UC_ARM64_REG_X2, 1), (UC_ARM64_REG_X20, menu)):
            u.reg_write(reg, value)
        u.emu_start(MAIN + 0x4d0ae8, MAIN + 0x4d0aec, count=800)
        assert u.reg_read(UC_ARM64_REG_PC) == MAIN + 0x4d0aec
        return list(calls)

    try:
        assert frame(0, 8) == ['bind', 'cursor']
        assert frame(0, 0x8000) == ['bind', 'cursor']
        assert frame(0x8000, 0) == ['bind', 'sort']
        assert frame(0, 0) == ['bind', 'cursor']
        assert frame(0, 0x8000) == ['bind', 'cursor']
        assert frame(0x8000, 0x8008) == ['bind']
        assert frame(0x8008, 0x8000) == ['bind', 'cursor']
        assert frame(0x8000, 0) == ['bind', 'cursor']
        for addr, flag in ((menu + 0x2c, 4), (puzzle + 0x20, 1), (puzzle + 0x28, 1)):
            m.ww(addr, flag)
            assert frame(0, 0x8000) == ['cursor'] and frame(0x8000, 0) == ['cursor']
            m.ww(addr, 0)
    finally:
        for hook in hooks:
            u.hook_del(hook)
    print('PASS inventory navigation, sort-on-release, binding chords and pending pickups')


def check_reload_sprint(package, elf):
    # Follow the actual pad latch through the two recovery poses captured in Eden.
    # The input gate returns a null player in these frames, even with the stick held.
    m = M(package, elf)
    u = m.uc
    m.ww(MAIN + MODDELTA + m.sym['crm_settings_word'], 0x11)
    pad = P + 0x3000
    owner = MAIN + 0xb2c768
    axes, raw = pad + 0x100, pad + 0x200
    m.w(G + 0x28, bytes([3]))
    m.wq(MAIN + 0x124ec50, 0)
    m.w(MAIN + 0x113176c, bytes([10]))
    def poll(player, pose, frame, previous, stick=3000, held=0, l3=False):
        m.ww(P + 0x114, pose)
        m.ww(owner + 0x78, frame)
        m.wq(pad + 0x10, previous)
        m.w(axes, struct.pack('<ii', 0, stick))
        m.w(raw + 0x10, struct.pack('<II', 0, int(l3) << 15))
        regs = {UC_ARM64_REG_X0: player, UC_ARM64_REG_X1: axes,
            UC_ARM64_REG_X2: pad, UC_ARM64_REG_X3: held, UC_ARM64_REG_X4: owner,
            UC_ARM64_REG_X5: raw, UC_ARM64_REG_X6: 1}
        for reg, value in regs.items():
            u.reg_write(reg, value)
        u.emu_start(MAIN + 0x1bf9c8, MAIN + 0x1bf9cc, count=5000)
        assert u.reg_read(UC_ARM64_REG_PC) == MAIN + 0x1bf9cc
        internal = u.reg_read(UC_ARM64_REG_X0)
        # Pad publication returns the physical mapped mask, even while a run
        # is active. Scripted rooms, cranks and menus can read both axes.
        original_axes = bytes(u.mem_read(raw, 8))
        u.reg_write(UC_ARM64_REG_X8, internal | 1)
        u.reg_write(UC_ARM64_REG_X19, raw)
        u.reg_write(UC_ARM64_REG_X24, pad)
        u.emu_start(MAIN + 0x260aa0, MAIN + 0x260aa4, count=64)
        assert bytes(u.mem_read(raw, 8)) == original_axes
        assert int.from_bytes(u.mem_read(pad + 0x18, 8), 'little') == held & ~64
        return internal

    for slot, handler, release in ((11, 0x3270f0, 0x1030600),
                                   (9, 0x332cc0, 0x30600), (10, 0x332cc0, 0x30600)):
        m.w(G + 0x5034, bytes([slot]))
        m.wq(MAIN + 0x1265a28, MAIN + handler)
        for case in ('keep', 'center', 'walk', 'aim', 'knife', 'pause', 'swap', 'new_player', 'stale', 'hit'):
            m.wq(MAIN + 0x124d928, m.gun)
            m.wq(MAIN + 0x113b398, P)
            m.wq(owner, P)
            assert poll(P, 0, 99, 0, stick=0) == 0
            assert poll(P, 0x1040600, 100, 0, l3=(case != 'walk')) == (0 if case == 'walk' else 64)
            if case == 'swap':
                m.wq(MAIN + 0x124d928, m.gun + 32)
            if case == 'new_player':
                m.wq(MAIN + 0x113b398, P + 32)
            if case == 'pause':
                m.ww(G + 0x1a8, 0x80000000)
            held = {'aim': 16, 'knife': 0x800}.get(case, 0)
            kept = poll(0, 4 if case == 'hit' else release, 104 if case == 'stale' else 101,
                        0 if case == 'walk' else 64, 0 if case == 'center' else 3000, held)
            expected = 64 if case == 'keep' else 0
            assert kept == held | expected, (slot, case, kept)
            m.ww(G + 0x1a8, 0)
            assert poll(P, 0x20000, 102, 0) == expected
        assert poll(0, release, 106, 64, l3=True) == 0
    print('PASS TMP and both rifle reloads retain existing sprint through lowering and release it on interruption')


def main():
    elf = Path(sys.argv[2])
    m = M(Path(sys.argv[1]), elf)
    u = m.uc
    module = MAIN + MODDELTA
    loads, dynamic = elf2nso.load_segments(elf.read_bytes())
    tags = elf2nso.dyn_tags(dynamic)
    for addr, info, addend in struct.iter_unpack('<QQq', elf2nso._vread(loads, tags[7], tags[8])):
        if info == 1027:
            m.wq(module + addr, module + addend)
    settings = module + m.sym['crm_settings_word']
    page = module + m.sym['crm_controls_page']
    menu, pad, sysobj, dictslot, dictionary = (P+i*0x1000 for i in range(2, 7))
    label, value, other = (P+i*0x100 for i in range(0x70, 0x73))
    m.w(label, b'Native\0')
    m.w(value, b'Disabled\0')
    m.w(other, b'Enabled\0')
    m.wq(dictslot, dictionary)
    m.wq(MAIN + 0xb1ae10, sysobj)
    m.ww(MAIN + 0x21fd60, 0xaa1f03e0)
    m.ww(MAIN + 0x21fd64, 0xd65f03c0)
    rows = []

    def string(address):
        return bytes(u.mem_read(address, 96)).split(b'\0', 1)[0].decode()

    def word(address):
        return int.from_bytes(u.mem_read(address, 4), 'little')

    def callback(uc, address, *_):
        x0, x1, x2 = (uc.reg_read(reg) for reg in (UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2))
        if address == MAIN + 0x21a40:
            assert x0 == dictionary
            uc.reg_write(UC_ARM64_REG_X0, {'text_off': value, 'text_on': other}.get(string(x1), x1))
        else:
            assert x0 == menu
            rows.append((string(x1), '' if address == MAIN + 0x2f5fa0 else string(x2)))
            m.ww(menu + 0x1f4, word(menu + 0x1f4) + 1)
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    for offset in (0x21a40, 0x2f5fa0, 0x2f6970):
        u.hook_add(UC_HOOK_CODE, callback, begin=MAIN + offset, end=MAIN + offset)

    def run(start, end, regs):
        sp = u.reg_read(UC_ARM64_REG_SP)
        for reg, value in regs.items():
            u.reg_write(reg, value)
        u.emu_start(MAIN + start, MAIN + end, count=5000)
        assert u.reg_read(UC_ARM64_REG_PC) == MAIN + end
        assert u.reg_read(UC_ARM64_REG_SP) == sp

    draw = {UC_ARM64_REG_X0: menu, UC_ARM64_REG_X1: label, UC_ARM64_REG_X2: value,
            UC_ARM64_REG_X3: 1, UC_ARM64_REG_X4: 1, UC_ARM64_REG_X26: dictslot, UC_ARM64_REG_S0: 0}
    assert word(settings) == 1
    for lang, parent, child in (
        (7, ('键位方案', '标准', '体感瞄准', '自动 QTE'), ('自动关卡 QTE', '自动解围 QTE', '自动头目 QTE', '返回')),
        (8, ('按鍵配置', '標準', '體感瞄準', '自動 QTE'), ('自動關卡 QTE', '自動解圍 QTE', '自動頭目 QTE', '返回')),
        (2, ('Button Preset', 'Official', 'Gyro Aim', 'Auto QTE'), ('Auto Scene QTE', 'Auto Grab Escape', 'Auto Boss QTE', 'Back')),
    ):
        for active in (0, 1, 2):
            rows.clear()
            m.ww(page, active)
            m.ww(menu + 0x1f4, 0)
            m.w(sysobj + 8, bytes([lang]))
            run(0x2efce8, 0x2efcec, draw | {UC_ARM64_REG_X2: 1})
            run(0x2efe88, 0x2efe8c, draw)
            run(0x2f0024, 0x2f0028, draw)
            if active == 2:
                sensitivity = {7: '体感灵敏度', 8: '體感靈敏度', 2: 'Gyro Sensitivity'}[lang]
                assert rows == [(parent[2], 'Enabled'), (sensitivity, '5'), (child[3], '')]
            elif active == 1:
                assert rows == [(name, 'Disabled') for name in child[:3]] + [(child[3], '')]
            else:
                assert rows == [('Native', ''), ('Native', 'Disabled'), ('Native', 'Disabled'),
                                (parent[0], parent[1]), (parent[2], ''), (parent[3], '')]
    select = {UC_ARM64_REG_X26: pad, UC_ARM64_REG_X20: menu}
    for active, index, edges in product(range(3), range(6), range(8)):
        if index >= (6, 4, 3)[active]:
            continue
        m.ww(page, active)
        m.ww(menu + 0x1e8, index)
        m.ww(settings, 1)
        m.ww(pad + 0x20, sum(((edges >> n) & 1) << bit for n, bit in enumerate((26, 27, 31))))
        dest, bits, next_page = 0x2ee2a8, 1, active
        if not active and index < 3:
            dest = 0x2f13a4
        elif (not active and index in (4, 5)) or (active and index == 4 - active):
            if edges & 4:
                dest, next_page = 0x2eb7e4, 0 if active else 6 - index
        elif active == 2 and index == 1:
            step = (edges & 1) - ((edges >> 1) & 1)
            if step or edges & 4:
                dest, bits = 0x2eb7e4, 1 | ((5 + (step or 1)) << 8)
        elif edges.bit_count() & 1:
            bit = index + 1 if active == 1 else 4 if not active else 0
            dest, bits = 0x2eb7e4, 1 ^ (1 << bit)
        run(0x2f13a0, dest, select)
        assert word(settings) == bits and word(page) == next_page
        if next_page != active:
            assert word(MAIN + 0x1265380) == (0 if next_page else 6 - active)
    for active, cancel, dest in ((0, 0, 0x2f12c4), (0, 1, 0x2f11e4),
                                 (1, 0, 0x2f12c4), (1, 1, 0x2eb7e4),
                                 (2, 0, 0x2f12c4), (2, 1, 0x2eb7e4)):
        m.ww(page, active)
        run(0x2f11e0, dest, select | {UC_ARM64_REG_X0: cancel})
        assert word(page) == (0 if cancel else active)
        if active and cancel:
            assert word(MAIN + 0x1265380) == 6 - active
    for level, edge, expected in ((1, 27, 1), (10, 26, 10), (10, 31, 1)):
        m.ww(page, 2)
        m.ww(menu + 0x1e8, 1)
        m.ww(settings, 0x1e | (level << 8))
        m.ww(pad + 0x20, 1 << edge)
        run(0x2f13a0, 0x2eb7e4 if expected != level else 0x2ee2a8, select)
        assert word(settings) == 0x1e | (expected << 8)
    print('PASS Controls, gyro and QTE pages, localized labels, focus, Cancel and independent values')
    check_settings_store(m, module, settings)
    check_quick_slots(m, module)
    check_case_controls(m, module)

    for flags, route, free, held in (
        (1, 0x1bcd78, 0x338230, 0x316b00),
        (0x11, 0x329878, 0x655ed0, 0x3446d4),
    ):
        m.ww(settings, flags)
        run(0x1bcd74, route, {})
        run(0x315f0c, free, {})
        for site in (0x3271d0, 0x32747c, 0x335264, 0x3354e8, 0x34545c, 0x3456a8):
            run(site, held, {})
    m.ww(settings, 1)
    m.wq(pad, P)
    run(0x1bf9c8, 0x1bf9cc, {UC_ARM64_REG_X0: 0, UC_ARM64_REG_X2: 0, UC_ARM64_REG_X5: 0,
                               UC_ARM64_REG_X3: 0x840040, UC_ARM64_REG_X4: pad})
    assert u.reg_read(UC_ARM64_REG_X0) == 0x840040
    assert bytes(u.mem_read(pad, 8)) == bytes(8)
    m.ww(settings, 0x11)
    run(0x1bf9c8, 0x1bf9cc, {UC_ARM64_REG_X0: 0, UC_ARM64_REG_X4: pad})
    assert u.reg_read(UC_ARM64_REG_X0) & 64 == 0
    print('PASS both presets route native sprint, R/R3 and reload independently')

    check_reload_sprint(Path(sys.argv[1]), elf)

    # Both rifles share a handler. Another scoped weapon has no reload
    # dispatch, so it must never enter phase 4 through the modern binding.
    m.w(G + 0x28, bytes([3]))
    for slot, handler, character, story, stop, allowed_slot in (
        (9, 0x332cc0, 0, 0, 0, True), (10, 0x332cc0, 0, 0, 0, True),
        (9, 0x333df0, 0, 0, 0, False), (11, 0x332cc0, 0, 0, 0, False),
        *((slot, 0x332cc0, actor, 0x40000000, 0, True)
          for actor in (0, 2, 3, 4, 5) for slot in (9, 10)),
        (9, 0x332cc0, 1, 0, 0, False), (10, 0x332cc0, 2, 0, 0, False),
        (10, 0x332cc0, 2, 0x1000, 0, True), (10, 0x332cc0, 2, 0x80000000, 0, True),
        (10, 0x332cc0, 2, 0x40000000, 0, True), (10, 0x332cc0, 2, 0x80001000, 0, False),
        (9, 0x332cc0, 2, 0x1000, 0, True), (10, 0x332cc0, 2, 0x1000, 0x80000000, False),
    ):
        eligible = allowed_slot and handler == 0x332cc0
        m.ww(G + 0x78, story)
        m.ww(G + 0x1a8, stop)
        m.w(G + 0x5034, bytes([slot]))
        m.w(G + 0x503c, bytes([character]))
        m.wq(MAIN + 0x1265a28, MAIN + handler)
        run(0x655f24, 0x655f2c if eligible else 0x655f5c, {
            UC_ARM64_REG_X1: G, UC_ARM64_REG_X8: MAIN + handler,
            UC_ARM64_REG_X9: MAIN + 0x3270f0,
        })
        for flags in (1, 0x11):
            m.ww(settings, flags)
            for site in (0x332dcc, 0x333068):
                # These sites belong exclusively to the reload-capable handler.
                modern = flags == 0x11 and allowed_slot
                run(site, 0x3446d4 if modern else 0x316b00, {})
        for phase, sub, held in product(range(6), range(4), (0, 16)):
            m.w(P + 0x114, bytes((0, 6, phase, sub)))
            m.wq(MAIN + 0x124ec50, held)
            m.w(MAIN + 0x113176c, bytes([10]))
            wanted = eligible and phase == 4 and sub <= 1
            reg = {UC_ARM64_REG_X2: P, UC_ARM64_REG_X3: G, UC_ARM64_REG_X30: STOP}
            run(0x336f58, STOP - MAIN, reg)
            assert u.reg_read(UC_ARM64_REG_X11) == ((1 if held else 3) if wanted else 0)
            run(0x1aa0a4, 0x1aa344 if wanted else 0x1b3c18, {
                UC_ARM64_REG_X0: P, UC_ARM64_REG_X1: G, UC_ARM64_REG_X8: MAIN + handler,
                UC_ARM64_REG_X9: MAIN + 0x3270f0,
            })
    m.ww(G + 0x78, 0)
    m.ww(G + 0x1a8, 0)
    print('PASS moving rifle reload for all eight armed campaigns/characters, with event and handler guards')
    m.wq(P + 0x938, m.wstate)
    m.wq(m.wstate + 0x38, m.gun)
    m.wq(m.gun + 0x3f8, P)
    m.wq(MAIN + 0x1265a28, MAIN + 0x3452d0)
    for slot, actor, stop, allowed in ((17,0,0,True), (11,0,0,False),
                                       (17,1,0,False), (17,0,0x80000000,False)):
        m.w(G+0x5034, bytes([slot]))
        m.w(G+0x503c, bytes([actor]))
        m.ww(G+0x1a8, stop)
        registers = {UC_ARM64_REG_X1:G, UC_ARM64_REG_X8:MAIN+0x3452d0,
                     UC_ARM64_REG_X9:MAIN+0x3270f0}
        run(0x655f24, 0x655f2c if allowed else 0x655f5c, registers)
        for phase, sub in product(range(5), range(6)):
            m.w(P+0x114, bytes((0,6,phase,sub)))
            m.wq(MAIN+0x124ec50,16)
            run(0x336f58, STOP-MAIN, {UC_ARM64_REG_X2:P, UC_ARM64_REG_X3:G,
                                      UC_ARM64_REG_X30:STOP})
            assert u.reg_read(UC_ARM64_REG_X11) == int(allowed and sub < (4,5,2,0,4)[phase])
    m.ww(G+0x1a8,0)
    m.w(G+0x503c,bytes(1))
    print('PASS Matilda free reload and the actual Wep17 draw, aim, fire and reload state tables')

    m.wq(MAIN + 0x1265a28, MAIN + 0x3144a0)
    for story, slot, actor, stop, layout in product(
            (0, 0x1000, 0x80000000, 0x80001000, 0x40000000), (48, 10), (0, 1, 2, 3, 4, 5),
            (0, 0x80000000), (1, 0x11)):
        m.ww(G + 0x78, story)
        m.w(G + 0x5034, bytes([slot]))
        m.w(G + 0x503c, bytes([actor]))
        m.ww(G + 0x1a8, stop)
        m.ww(settings, layout)
        playing = ((actor, story) == (0, 0) or (actor == 2 and story in (0x1000, 0x80000000))
                   or (actor != 1 and story == 0x40000000))
        modern = playing and slot == 48 and not stop and layout == 0x11
        for site in (0x314544, 0x3147d4):
            run(site, 0x3446d4 if modern else 0x316b00, {})
    m.ww(G + 0x78, 0)
    m.ww(G + 0x1a8, 0)
    print('PASS both dedicated Ada bowgun reload callers select the current layout only in playable chapters')

    # Execute the movement consumer and game translation function on a unit
    # transform. The real poller supplies the verified SDK pointer and epoch.
    import patchdiff
    sdk = MAIN + 0x4000000
    m.w(sdk, bytes(patchdiff.apply('sdk', Path(sys.argv[1]))))
    state = MAIN + 0xb2c780
    m.wq(state + 0x20, sdk + 0x4e7960)
    m.wq(state + 0x58, P)
    m.w(state + 0x70, struct.pack('<ii', 0, 4096))
    m.w(P + 0x18, struct.pack('<12f', 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0))
    m.w(P + 0x352, struct.pack('<H', 0x300))
    m.wf(P + 0x348, 10.0)
    m.wf(G + 0xa4, 1.0)
    m.set_view(0.0, 0.0, 1000.0)
    m.wq(P + 0x938, m.wstate)
    m.wq(m.wstate + 0x38, m.gun)
    m.wq(m.gun + 0x3f8, P)
    pairs = ((0, 0, 9, 0x332cc0), (0, 0, 10, 0x332cc0),
             (2, 0x1000, 10, 0x332cc0), (2, 0x80000000, 10, 0x332cc0),
             (2, 0x1000, 48, 0x3144a0), (2, 0x80000000, 48, 0x3144a0),
             *((actor, 0x40000000, slot, handler) for actor in (0, 2, 3, 4, 5)
               for slot, handler in ((9, 0x332cc0), (10, 0x332cc0), (48, 0x3144a0))))
    for epoch, ((actor, story, slot, handler), held, sub) in enumerate(product(pairs, (0, 16, 0x40), range(4)), 4):
        m.ww(G + 0x78, story)
        m.w(G + 0x503c, bytes([actor]))
        m.wq(MAIN + 0x1265a28, MAIN + handler)
        m.w(G + 0x5034, bytes([slot]))
        m.w(P + 0x114, bytes((0, 6, 4, sub)))
        m.w(P + 0xa4, bytes(12))
        m.wq(MAIN + 0x124ec50, held)
        m.ww(state + 0x60, epoch)
        m.ww(state + 0x64, epoch - 1)
        regs = {UC_ARM64_REG_X0: 1, UC_ARM64_REG_X1: MAIN,
                UC_ARM64_REG_X2: P, UC_ARM64_REG_X30: STOP}
        dispatch = 0x1cc0000 + 0x3418cc
        run(dispatch, STOP - MAIN, regs)
        travelled = abs(m.rf(P + 0xac))
        expected = {0: 58, 16: 30, 0x40: 140}[held] if sub < 2 or slot == 48 else 0
        assert abs(travelled - expected) < 0.001, (actor, slot, held, sub, travelled)
        run(dispatch, STOP - MAIN, regs)
        assert abs(m.rf(P + 0xac)) == travelled
    # The bowgun uses five ready substates, including its two manual sight
    # transitions. Drive the installed movement consumer with real lateral input.
    m.w(G + 0x503c, bytes([2]))
    m.ww(G + 0x78, 0x1000)
    m.w(G + 0x5034, bytes([48]))
    m.wq(MAIN + 0x1265a28, MAIN + 0x3144a0)
    m.wq(MAIN + 0x124ec50, 16)
    m.wq(m.gun + 0x3f8, P)
    for phase, sub, active in (
        *((1, sub, True) for sub in range(5)), (2, 0, True), (2, 1, True),
        (0, 3, False), (1, 5, False), (2, 2, False), (3, 0, False)):
        for axis in (-4096, 4096):
            epoch += 1
            m.ww(state + 0x60, epoch)
            m.w(state + 0x70, struct.pack('<2i', axis, 0))
            m.w(P + 0x114, bytes([0, 6, phase, sub]))
            m.w(P + 0xa4, bytes(12))
            run(dispatch, STOP-MAIN, regs)
            pos = struct.unpack('<3f', u.mem_read(P + 0xa4, 12))
            expected = -30.0 * axis / 4096 if active else 0.
            assert abs(pos[0] - expected) < .001, ('crossbow lateral', phase, sub, axis, pos, expected)
    print('PASS Ada bowgun moves both ways while aiming and firing, rejects lowering and invalid substates')
    for actor, story, slot, owner, phase, sub, allowed in (
        (2, 0x1000, 48, P, 4, 3, True), (2, 0x80000000, 48, P, 4, 2, True),
        (0, 0, 48, P, 4, 1, True), (2, 0, 48, P, 4, 1, False),
        (2, 0x1000, 10, P, 4, 1, False), (2, 0x1000, 48, P+8, 4, 1, False),
        (2, 0x1000, 48, P, 1, 1, False), (2, 0x1000, 48, P, 4, 4, False),
    ):
        m.w(G + 0x503c, bytes([actor]))
        m.ww(G + 0x78, story)
        m.w(G + 0x5034, bytes([slot]))
        m.wq(m.gun + 0x3f8, owner)
        m.w(P + 0x114, bytes([0, 6, phase, sub]))
        run(0x1aa0a4, 0x1aa344 if allowed else 0x1b3c18, {
            UC_ARM64_REG_X0: P, UC_ARM64_REG_X1: G, UC_ARM64_REG_X8: MAIN + 0x3144a0,
            UC_ARM64_REG_X9: MAIN + 0x3270f0,
        })
        eligible = (actor == 0 or (actor == 2 and story in (0x1000, 0x80000000))) and slot == 48 and owner == P
        run(0x655f24, 0x655f2c if eligible else 0x655f5c, {
            UC_ARM64_REG_X19: P, UC_ARM64_REG_X1: G, UC_ARM64_REG_X8: MAIN + 0x3144a0,
            UC_ARM64_REG_X9: MAIN + 0x3270f0,
        })
    print('PASS native movement once per poll for rifle and owned Ada bow walk/run reloads')

    action = P + 0x9000
    message = P + 0xa000
    original = P + 0xb000
    m.w(original, struct.pack('<5H', 0, 0x183, 0x184, 8, 1))
    m.w(sysobj + 0xb, bytes([1]))
    shown = []

    def choose_message(uc, address, *_):
        assert uc.reg_read(UC_ARM64_REG_X0) == message
        assert word(uc.reg_read(UC_ARM64_REG_SP)) == 0
        m.wq(message + 0x1f8, original)
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    def show_icon(uc, address, *_):
        shown.append(uc.reg_read(UC_ARM64_REG_X2))
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    for offset, handler in ((0x2b15c0, choose_message), (0x28ca20, show_icon)):
        u.hook_add(UC_HOOK_CODE, handler, begin=MAIN + offset, end=MAIN + offset)
    m.ww(u.reg_read(UC_ARM64_REG_SP), 0)
    for flags, kind, modern in ((1, 6, False), (0x11, 6, True), (0x11, 1, False),
                                (0x11, 6, True), (1, 6, False)):
        m.ww(settings, flags)
        m.w(action, bytes((kind, kind, 0, 0, 1, 0, 1)))
        run(0x6ba0, 0x6ba4, {UC_ARM64_REG_X0: message, UC_ARM64_REG_X22: kind})
        pointer, = struct.unpack('<Q', u.mem_read(message + 0x1f8, 8))
        assert (pointer != original) == modern
        if modern:
            assert struct.unpack('<8H', u.mem_read(pointer, 16)) == (
                0, 0xb8, 0x86, 0x80, 0x183, 0x184, 8, 1)
        run(0x1fe98, 0x1fe9c, {UC_ARM64_REG_X19: action})
        shown.clear()
        run(0x20020, 0x20024, {UC_ARM64_REG_X19: action, UC_ARM64_REG_X2: 0x11})
        assert shown == ([] if modern else [0x11])
    print('PASS Ashley localized prompt follows the modern or official binding')


if __name__ == '__main__':
    main()
