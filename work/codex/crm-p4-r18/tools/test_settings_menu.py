from itertools import product
from pathlib import Path
import sys
import struct
import elf2nso
from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import *
from test_c6_special import M, MAIN, MODDELTA, P


def main():
    m = M(Path(sys.argv[1]), Path(sys.argv[2]))
    u = m.uc
    # M maps the ELF segments; apply the same relative relocations as rtld.
    loads, dynamic = elf2nso.load_segments(Path(sys.argv[2]).read_bytes())
    tags = elf2nso.dyn_tags(dynamic)
    for addr, info, addend in struct.iter_unpack('<QQq', elf2nso._vread(loads, tags[7], tags[8])):
        if info == 1027:
            m.wq(MAIN + MODDELTA + addr, MAIN + MODDELTA + addend)
    menu, dictionary, slot, pad, psys = (P + n for n in (0x2000, 0x3000, 0x4000, 0x5000, 0x6000))
    label, value, on, off = (P + n for n in (0x7000, 0x7100, 0x7200, 0x7300))
    for address, data in ((label, b'Vibration'), (value, b'Original'), (on, b'Enabled'), (off, b'Disabled')):
        m.w(address, data + b'\0')
    m.wq(slot, dictionary)
    m.wq(MAIN + 0xb1ae10, psys)
    m.ww(MAIN + 0x21fd60, 0xaa1f03e0)  # mov x0, xzr: no active account in this fixture
    m.ww(MAIN + 0x21fd64, 0xd65f03c0)  # ret
    word = MAIN + MODDELTA + m.sym['crm_settings_word']
    sp = u.reg_read(UC_ARM64_REG_SP)
    rows, lookups = [], []

    def string(address):
        return bytes(u.mem_read(address, 96)).split(b'\0', 1)[0].decode()

    def read32(address):
        return int.from_bytes(u.mem_read(address, 4), 'little')

    def draw(uc, address, size, data):
        row, key, result, flags, style = (uc.reg_read(reg) for reg in (
            UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2, UC_ARM64_REG_X3, UC_ARM64_REG_X4))
        assert (row, flags, style, uc.reg_read(UC_ARM64_REG_S0)) == (menu, 1, 1, 0)
        index = read32(menu + 0x1f4)
        rows.append((index, string(key), string(result)))
        m.ww(menu + 0x1f4, index + 1)
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR))

    def lookup(uc, address, size, data):
        assert uc.reg_read(UC_ARM64_REG_X0) == dictionary
        key = uc.reg_read(UC_ARM64_REG_X1)
        lookups.append(string(key))
        uc.reg_write(UC_ARM64_REG_X0, {'text_on': on, 'text_off': off}.get(string(key), key))
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR))

    for offset, callback in ((0x2f6970, draw), (0x21a40, lookup)):
        u.hook_add(UC_HOOK_CODE, callback, begin=MAIN + offset, end=MAIN + offset)

    def run(site, target, registers):
        for reg, value in registers.items():
            u.reg_write(reg, value)
        u.emu_start(MAIN + site, MAIN + target, count=4000)
        assert u.reg_read(UC_ARM64_REG_PC) == MAIN + target, hex(u.reg_read(UC_ARM64_REG_PC))
        assert u.reg_read(UC_ARM64_REG_SP) == sp

    draw_regs = {UC_ARM64_REG_X0: menu, UC_ARM64_REG_X1: label, UC_ARM64_REG_X2: value,
                 UC_ARM64_REG_X3: 1, UC_ARM64_REG_X4: 1, UC_ARM64_REG_X26: slot, UC_ARM64_REG_S0: 0}
    assert read32(word) == 1
    for language, bits, labels in (
        (7, 1, ('\u4f53\u611f\u7784\u51c6', '\u81ea\u52a8\u5173\u5361 QTE', '\u81ea\u52a8\u89e3\u56f4 QTE', '\u81ea\u52a8\u5934\u76ee QTE')),
        (8, 14, ('\u9ad4\u611f\u7784\u6e96', '\u81ea\u52d5\u95dc\u5361 QTE', '\u81ea\u52d5\u89e3\u570d QTE', '\u81ea\u52d5\u982d\u76ee QTE')),
        (2, 0, ('Gyro Aim', 'Auto Scene QTE', 'Auto Grab Escape', 'Auto Boss QTE')),
    ):
        rows.clear()
        lookups.clear()
        m.w(psys + 8, bytes([language]))
        m.ww(word, bits)
        m.ww(menu + 0x1f4, 2)
        run(0x2f0024, 0x2f0028, draw_regs)
        assert rows == [(2, 'Vibration', 'Original')] + [
            (3 + i, caption, 'Enabled' if bits & (1 << i) else 'Disabled')
            for i, caption in enumerate(labels)], ascii(rows)
        assert read32(menu + 0x1f4) == 7 and len(lookups) == 4
    rows.clear()
    m.ww(menu + 0x1f4, 1)
    run(0x2f0024, 0x2f0028, draw_regs)
    assert rows == [(1, 'Vibration', 'Original')]
    print('PASS native draw dispatch, labels, dictionary, default and mixed settings')

    tip_regs = {UC_ARM64_REG_X0: dictionary, UC_ARM64_REG_X1: label, UC_ARM64_REG_X20: menu}
    for idx, expected in enumerate(('Aim using motion controls', 'Scene QTEs are performed automatically',
                                    'Grab escapes are performed automatically',
                                    'Boss QTEs are performed automatically', 'Vibration'), start=3):
        m.w(menu + 0x1e8, bytes([idx]))
        run(0x2f0480, 0x2f0484, tip_regs)
        assert string(u.reg_read(UC_ARM64_REG_X0)) == expected
    print('PASS native tooltip and Back lookup')

    for idx, edges in product(range(8), range(8)):
        keys = sum(((edges >> n) & 1) << bit for n, bit in enumerate((26, 27, 31)))
        m.ww(pad + 0x20, keys)
        initial = 0x81
        m.ww(word, initial)
        dst, changed = 0x2f1500, initial
        if idx == 0:
            dst = 0x2f13b8
        elif 3 <= idx <= 6:
            if edges.bit_count() & 1:
                dst, changed = 0x2eb7e4, initial ^ (1 << (idx - 3))
            else:
                dst = 0x2ee2a8
        run(0x2f13b4, dst, {UC_ARM64_REG_X8: idx, UC_ARM64_REG_X26: pad,
                             UC_ARM64_REG_X20: menu, UC_ARM64_REG_X19: psys,
                             UC_ARM64_REG_NZCV: 0xa0000000})
        assert read32(word) == changed
        assert u.reg_read(UC_ARM64_REG_NZCV) == 0xa0000000
        assert u.reg_read(UC_ARM64_REG_X19) == psys and u.reg_read(UC_ARM64_REG_X20) == menu
        assert u.reg_read(UC_ARM64_REG_X26) == pad
        if changed != initial:
            assert u.reg_read(UC_ARM64_REG_X1) == 0x35
    print('PASS 64 native selection and input combinations')


if __name__ == '__main__':
    main()
