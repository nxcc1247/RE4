"""Exercise both ground-item feedback paths at the native call boundaries."""
from pathlib import Path
import struct
import sys

from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import *
from test_playable_roles import ROLES
from test_c6_special import G, M, MAIN, P


def main(actor, flags):
    m = M(Path(sys.argv[1]), Path(sys.argv[2]))
    m.w(G + 0x503c, bytes([actor]))
    m.ww(G + 0x78, flags)
    u = m.uc
    item = P + 0x3000
    message = P + 0x4000
    text = message + 0x200
    viewer = P + 0x5000
    case = P + 0x6000
    m.wq(MAIN + 0xb26c98, case)
    m.w(item + 0x94, struct.pack('<HHH', 15, 1234, 12))
    # Simplified Chinese native pickup, including the wait argument 0x0a.
    original_text = (0, 9, 0x0a, 0x13a, 0x13b, 0x98, 0x10, 0x99, 8, 1)
    counted_text = (*original_text[:-2], 0x80, 0x0a, *original_text[-2:])
    m.w(text, struct.pack('<10H', *original_text))
    calls = []
    ticks = 0
    dismiss = True

    def stub(uc, address, *_):
        nonlocal ticks
        args = [uc.reg_read(UC_ARM64_REG_X0 + i) for i in range(8)]
        offset = address - MAIN
        calls.append(offset)
        if offset == 0x4a2100:
            assert args[0] == item
        elif offset in (0x210de0, 0x211760, 0x211770):
            assert args[0] == viewer
        elif offset == 0x2b15c0:
            assert args == [message, 0x15, 100, 200, 0x11, 0, 0, 5]
            m.w(message + 0x24, b'\x01')
            m.wq(message + 0xb8, text)
        elif offset == 0x2970d0:
            assert args[0] == 15
            m.w(args[1] + 2, b'\x05\x06')
        elif offset == 0x261c20:
            assert args[:6] == [0, 0x10, 0, 0, 0, 0]
            assert bytes(m.uc.mem_read(message + 0x32, 2)) == b'\x0f\x00'
            expected = int.from_bytes(u.mem_read(item + 0x98, 2), 'little') or 6
            assert struct.unpack('<I', u.mem_read(message + 0xe0, 4))[0] == expected
            counted = struct.unpack('<Q', u.mem_read(message + 0xb8, 8))[0]
            assert tuple(struct.unpack('<12H', u.mem_read(counted, 24))) == counted_text
        elif offset == 0x4a6740:
            assert args[0] == 1
            ticks += 1
            if dismiss:
                m.w(message + 0x24, b'\x00')
        elif offset == 0x2b1b50:
            assert args[:2] == [message, 0]
            m.w(message + 0x24, b'\x00')
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    for offset in (0x4a2100, 0x2b15c0, 0x2970d0, 0x261c20, 0x4a6740, 0x2b1b50,
                   0x210de0, 0x211760, 0x211770):
        u.hook_add(UC_HOOK_CODE, stub, begin=MAIN + offset, end=MAIN + offset)

    def run(site, x0=0):
        sp = u.reg_read(UC_ARM64_REG_SP)
        u.reg_write(UC_ARM64_REG_X0, x0)
        u.reg_write(UC_ARM64_REG_X19, item)
        u.reg_write(UC_ARM64_REG_X3, 200)
        u.emu_start(MAIN + site, MAIN + site + 4, count=8000)
        assert u.reg_read(UC_ARM64_REG_PC) == MAIN + site + 4
        assert u.reg_read(UC_ARM64_REG_SP) == sp

    for start, preview, success, modeled in ((0x4a04b4, 0x4a0934, 0x4a0ba0, True),
                                              (0x4a0ee0, 0x4a1368, 0x4a1494, False)):
        dismiss = modeled
        calls.clear()
        ticks = 0
        count = 12 if modeled else 0
        m.w(item + 0x98, struct.pack('<H', count))
        run(start, item)
        run(preview, message)
        assert calls == [0x4a2100]
        u.reg_write(UC_ARM64_REG_W22, 1)
        run(success, viewer)
        expected = [0x4a2100, 0x2b15c0]
        if not count:
            expected.append(0x2970d0)
        expected.append(0x261c20)
        assert calls[:len(expected)] == expected
        render = calls[len(expected):]
        assert ticks == (1 if dismiss else 90)
        if modeled:
            assert render == [0x210de0, 0x211760, 0x4a6740, 0x211770]
        else:
            assert render == [0x4a6740] * 90 + [0x2b1b50]
            assert u.reg_read(UC_ARM64_REG_W21) == 1
        calls.clear()
        cleanup = [0x211770] if modeled else []
        run(success, viewer)
        assert calls == cleanup
        calls.clear()
        run(preview, message)
        run(start, item)
        run(success, viewer)
        assert calls == [0x4a2100] + cleanup

    calls.clear()
    run(0x4a04b4, item)
    run(0x4a0934, message)
    for accepted, full in ((0, 0), (0, 1), (1, 1)):
        u.reg_write(UC_ARM64_REG_W22, accepted)
        m.w(MAIN + 0x126bccc, bytes([full]))
        run(0x4a0ba0, viewer)
    assert calls == [0x4a2100, 0x211770, 0x211770, 0x211770]

    # The native case result bypasses both notices. A canceled placement jumps
    # to the original restoration code while a successful one marks the item.
    for start, success, cancel in ((0x4a0c24, 0x4a0c48, 0x4a0cc8),
                                   (0x4a14b0, 0x4a14d4, 0x4a1598)):
        for accepted in (0, 1):
            calls.clear()
            m.ww(case + 0x34, 1)
            m.w(case + 0x44, bytes([accepted]))
            u.reg_write(UC_ARM64_REG_X19, item)
            u.reg_write(UC_ARM64_REG_X20, case)
            end = success if accepted else cancel
            u.emu_start(MAIN + start, MAIN + end, count=40)
            assert u.reg_read(UC_ARM64_REG_PC) == MAIN + end
            assert not calls
            if accepted:
                assert u.reg_read(UC_ARM64_REG_W8) == 1234
    print('PASS native model, localized item name, quantity, sound and full-case result')


if __name__ == '__main__':
    for role in ROLES:
        main(*role)
    print('PASS all nine playable contexts')
