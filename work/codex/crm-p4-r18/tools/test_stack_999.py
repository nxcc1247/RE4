"""Compare the final item-info table with retail, and run the native stack merge."""
import struct
import sys
from pathlib import Path
from unicorn import arm64_const as R
from test_c6_special import M, MAIN, P, STOP
from patch_settings_menu import STACK_START, STACK_SIZE, STACK_RETURNS

# External Switch 1.0.2 Stack 999 body used only to test overlay coexistence.
EXTERNAL_STACK_999 = bytes.fromhex(
    '28084039 1f090071 a0000054 1f0d0071 60000054 '
    '1f190071 61000054 e87c8052 28080079 c0035fd6')


def verify(package, elf):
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

    def table(stacked):
        for item in (*range(0x110), 0x110, 0xffff):
            stock = info(original, item)
            expected = bytearray(stock)
            if stacked and stock[2] in (2,3,6):
                struct.pack_into('<H', expected, 4, 999)
            assert info(patched, item) == expected, hex(item)

    # Shipped package must keep 100% vanilla item stack caps (no integrated Stack 999)
    # and leave the 40-byte cave and all nine item-info returns completely untouched.
    table(False)
    assert bytes(patched.uc.mem_read(MAIN + STACK_START, STACK_SIZE)) == bytes(STACK_SIZE)
    for site in STACK_RETURNS:
        assert struct.unpack('<I', patched.uc.mem_read(MAIN + site, 4))[0] == 0xd65f03c0, hex(site)

    # Overlay an external Stack 999 mod's nine returns and 40-byte body to verify coexistence.
    for site in STACK_RETURNS:
        patched.ww(MAIN + site, 0x14000000 | ((STACK_START-site)//4))
        patched.uc.ctl_remove_cache(MAIN+site, MAIN+site+4)
    patched.w(MAIN+STACK_START, EXTERNAL_STACK_999)
    table(True)

    # Execute the relocated controls prefix to its original continuation.
    sp = patched.uc.reg_read(R.UC_ARM64_REG_SP)
    patched.uc.reg_write(R.UC_ARM64_REG_X0, P)
    patched.uc.reg_write(R.UC_ARM64_REG_X1, metadata)
    patched.uc.emu_start(MAIN+0x19ccc, MAIN+STACK_START+STACK_SIZE, count=20)
    assert patched.uc.reg_read(R.UC_ARM64_REG_PC) == MAIN+STACK_START+STACK_SIZE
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
    print('PASS vanilla retail item data for 272 IDs and two invalid IDs (no integrated Stack 999), '
          'untouched 40-byte cave, controls continuation and external Stack 999 overlay coexistence')


if __name__ == '__main__':
    verify(Path(sys.argv[1]), Path(sys.argv[2]))
