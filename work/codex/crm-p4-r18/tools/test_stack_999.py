"""Compare the final item-info table with retail, and run the native stack merge."""
import struct
import sys
from pathlib import Path
from unicorn import arm64_const as R
from test_c6_special import M, MAIN, P, STOP
from patch_settings_menu import STACK_START, STACK_RETURNS, STACK_RULE


def verify(package, elf, enabled):
    original = M('orig', elf)
    patched = M(package, elf)
    for m in (original, patched):
        m.wq(MAIN + 0xb25d78, MAIN + 0xb1ae08)
    metadata = P + 0x18000

    def call(m, address, *args):
        for i, arg in enumerate(args):
            m.uc.reg_write(getattr(R, f'UC_ARM64_REG_X{i}'), arg)
        m.uc.reg_write(R.UC_ARM64_REG_X30, STOP)
        m.uc.emu_start(MAIN + address, STOP, count=4000)
        assert m.uc.reg_read(R.UC_ARM64_REG_PC) == STOP, hex(address)

    def info(m, item):
        m.w(metadata, bytes(8))
        call(m, 0x2970d0, item, metadata)
        return bytes(m.uc.mem_read(metadata, 8))

    def table():
        for item in (*range(0x110), 0x110, 0xffff):
            stock = info(original, item)
            expected = bytearray(stock)
            if enabled and stock[2] in (2,3,6):
                struct.pack_into('<H', expected, 4, 999)
            assert info(patched, item) == expected, hex(item)

    table()
    if not enabled:
        assert bytes(patched.uc.mem_read(MAIN + STACK_START, 40)) == bytes(40)
        # Overlay the external mod's nine returns and 40-byte body as Eden would.
        for site in STACK_RETURNS:
            patched.ww(MAIN + site, 0x14000000 | ((STACK_START-site)//4))
            patched.uc.ctl_remove_cache(MAIN+site, MAIN+site+4)
        patched.w(MAIN+STACK_START, STACK_RULE)
        enabled = True
        table()

    # Execute the relocated controls prefix to its original continuation.
    sp = patched.uc.reg_read(R.UC_ARM64_REG_SP)
    patched.uc.reg_write(R.UC_ARM64_REG_X0, P)
    patched.uc.reg_write(R.UC_ARM64_REG_X1, metadata)
    patched.uc.emu_start(MAIN+0x19ccc, MAIN+STACK_START+len(STACK_RULE), count=20)
    assert patched.uc.reg_read(R.UC_ARM64_REG_PC) == MAIN+STACK_START+len(STACK_RULE)
    assert patched.uc.reg_read(R.UC_ARM64_REG_X24) == P and patched.uc.reg_read(R.UC_ARM64_REG_X23) == metadata
    assert patched.uc.reg_read(R.UC_ARM64_REG_SP) == sp-0x70
    assert struct.unpack('<Q', patched.uc.mem_read(sp-0x68,8))[0] == MAIN+0x19cd0
    patched.uc.reg_write(R.UC_ARM64_REG_SP, sp)

    # Same-item manual combine, including overflow and a full stack.
    dest, src = P+0x18100, P+0x18120
    patched.wq(MAIN+0xb25f60, MAIN+0x124d918)
    for item in (4, 1):  # handgun ammunition and a grenade
        assert info(patched, item)[2] in (2,3)
        for count, incoming, expected in ((998,1,(999,0)), (998,5,(999,4)), (999,1,(999,1))):
            for address, amount in ((dest,count),(src,incoming)):
                patched.w(address, struct.pack('<HHBBHH4B', item, amount, 1,0,0,0,0,0,0,1))
            call(patched, 0x298420, MAIN+0x124d918, dest, src, 0)
            assert tuple(struct.unpack('<H',patched.uc.mem_read(a+2,2))[0] for a in (dest,src)) == expected
            assert bool(patched.uc.mem_read(src+4,1)[0] & 1) == bool(expected[1])
    print('PASS retail item data for 272 IDs and two invalid IDs, controls continuation, '
          'native ammo and grenade merges at 999 and overflow')


if __name__ == '__main__':
    verify(Path(sys.argv[1]), Path(sys.argv[2]), '--stack-999' in sys.argv[3:])
