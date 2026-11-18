"""Verify the two native options pages and their input routing."""
from itertools import product
from pathlib import Path
import struct
import sys

import elf2nso
from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import *
from test_c6_special import M, MAIN, MODDELTA, P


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
    page = module + m.sym['crm_qte_page']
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
        for active in (0, 1):
            rows.clear()
            m.ww(page, active)
            m.ww(menu + 0x1f4, 0)
            m.w(sysobj + 8, bytes([lang]))
            run(0x2efce8, 0x2efcec, draw | {UC_ARM64_REG_X2: 1})
            run(0x2efe88, 0x2efe8c, draw)
            run(0x2f0024, 0x2f0028, draw)
            if active:
                assert rows == [(name, 'Disabled') for name in child[:3]] + [(child[3], '')]
            else:
                assert rows == [('Native', ''), ('Native', 'Disabled'), ('Native', 'Disabled'),
                                (parent[0], parent[1]), (parent[2], 'Enabled'), (parent[3], '')]
    select = {UC_ARM64_REG_X26: pad, UC_ARM64_REG_X20: menu}
    for active, index, edges in product(range(2), range(6), range(8)):
        if active and index > 3:
            continue
        m.ww(page, active)
        m.ww(menu + 0x1e8, index)
        m.ww(settings, 1)
        m.ww(pad + 0x20, sum(((edges >> n) & 1) << bit for n, bit in enumerate((26, 27, 31))))
        dest, bits, next_page = 0x2ee2a8, 1, active
        if not active and index < 3:
            dest = 0x2f13a4
        elif index == (3 if active else 5):
            if edges & 4:
                dest, next_page = 0x2eb7e4, 1 - active
        elif edges.bit_count() & 1:
            bit = index + 1 if active else 4 if index == 3 else 0
            dest, bits = 0x2eb7e4, 1 ^ (1 << bit)
        run(0x2f13a0, dest, select)
        assert word(settings) == bits and word(page) == next_page
        if next_page != active:
            assert word(MAIN + 0x1265380) == (0 if next_page else 5)
    for active, cancel, dest in ((0, 0, 0x2f12c4), (0, 1, 0x2f11e4),
                                 (1, 0, 0x2f12c4), (1, 1, 0x2eb7e4)):
        m.ww(page, active)
        run(0x2f11e0, dest, select | {UC_ARM64_REG_X0: cancel})
        assert word(page) == (active and not cancel)
    print('PASS both pages, localized labels, focus, Cancel and independent switches')

    for flags, route, free, held in (
        (1, 0x1bcd78, 0x338230, 0x316b00),
        (0x11, 0x329878, 0x655ed0, 0x3446d4),
    ):
        m.ww(settings, flags)
        run(0x1bcd74, route, {})
        run(0x315f0c, free, {})
        for site in (0x3271d0, 0x32747c, 0x335264, 0x3354e8):
            run(site, held, {})
    m.ww(settings, 1)
    m.wq(pad, P)
    run(0x1bf9c8, 0x1bf9cc, {UC_ARM64_REG_X3: 0x840040, UC_ARM64_REG_X4: pad})
    assert u.reg_read(UC_ARM64_REG_X0) == 0x840040
    assert bytes(u.mem_read(pad, 8)) == bytes(8)
    m.ww(settings, 0x11)
    run(0x1bf9c8, 0x1e2544, {})
    print('PASS both presets route native sprint, R/R3 and reload independently')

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
