"""Exercise both installed weapon REL hooks, including original request ABI and arena bounds."""
from pathlib import Path
import struct
import sys

from test_c6_special import G, M, MAIN, MODDELTA, P, STACK, STOP
from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as regs


def main():
    m = M(Path(sys.argv[1]), Path(sys.argv[2]))
    u = m.uc
    module = MAIN + MODDELTA
    x = lambda index: getattr(regs, f'UC_ARM64_REG_X{index}')
    sp = STACK + 0x80000
    arena = MAIN + 0x5000000
    dest = arena + 0x4000
    table, files, names = MAIN + 0x910000, MAIN + 0x912000, MAIN + 0x916000
    m.wq(MAIN + 0xb288c0, table)
    m.wq(MAIN + 0xb26168, files)
    m.wq(MAIN + 0x124f088, arena)
    m.wq(MAIN + 0x124f090, arena + 0x175800)
    m.ww(G + 0x78, 0)
    m.w(G + 0x28, bytes([3]))
    m.w(G + 0x503c, bytes([0]))
    m.ww(G + 0x1a8, 0)
    m.w(table, bytes(49 * 8))
    m.w(names, b'rel/wep02.rel\0rel/wep11.rel\0rel/wep09.rel\0')
    ids = (10, 110, 126)
    for j, file_id in enumerate(ids):
        m.w(table + 8*j, struct.pack('<4H', 100+j, file_id, 0, 0))
        m.wq(files + 16*file_id, names + 14*j)
    # In CI substitute the stock fingerprint of one generated fixture. Local
    # acceptance can instead use all bytes captured from the actual ROM.
    captured = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    original = ((captured / 'measured_code-10.bin').read_bytes() if captured else
                bytes((i * 17 + 9) & 255 for i in range(35152)))
    assert len(original) == 35152
    if not captured:
        fingerprint = 14695981039346656037
        for byte in original:
            fingerprint = ((fingerprint ^ byte) * 1099511628211) & ((1 << 64) - 1)
        signatures = module + m.sym['stock']
        for j in range(40):
            if struct.unpack('<H', u.mem_read(signatures+j*16, 2))[0] == 10:
                m.wq(signatures + j*16 + 8, fingerprint)
                break
        else:
            raise AssertionError('stock reference missing')
    replacement = b'player mod' * 40
    data = {'Contents:/bio4/rel/wep02.rel': original,
            'Contents:/bio4/rel/wep11.rel': replacement,
            'Contents:/bio4/rel/wep09.rel': bytes(50000)}
    open_files, file_reads = {}, []
    def quick_task(active):
        m.wq(module + m.sym['equip_stack'], sp + 0x20 if active else 0)

    def intercept(offset, callback):
        def stub(uc, *_):
            result = callback(*(uc.reg_read(x(i)) for i in range(5)))
            uc.reg_write(x(0), result or 0)
            uc.reg_write(regs.UC_ARM64_REG_PC, uc.reg_read(x(30)))
        u.hook_add(UC_HOOK_CODE, stub, begin=offset, end=offset)

    def open_file(out, name, mode, *_):
        path = bytes(u.mem_read(name, 32)).split(b'\0')[0].decode()
        assert mode == 1
        if path not in data:
            return 1
        open_files[7] = path
        m.wq(out, 7)

    def get_size(out, handle, *_):
        m.wq(out, len(data[open_files[handle]]))

    def read(out, handle, at, dest, size):
        path = open_files[handle]
        assert (at, size) == (0, len(data[path]))
        m.w(dest, data[path])
        m.wq(out, size)
        file_reads.append(path)

    def close(handle, *_):
        del open_files[handle]

    def native_copy(out, src, size, *_):
        m.w(out, bytes(u.mem_read(src, size)))
        return out

    intercept(MAIN + 0x654810, open_file)
    intercept(MAIN + 0x654850, get_size)
    intercept(MAIN + 0x654820, read)
    intercept(MAIN + 0x654830, close)
    intercept(MAIN + 0x653c90, native_copy)
    sleeps = []
    intercept(MAIN + 0x653ec0, lambda ns, *_: sleeps.append(ns))

    def execute(address, end, args=()):
        u.reg_write(regs.UC_ARM64_REG_SP, sp)
        for i, value in enumerate(args):
            u.reg_write(x(i), value)
        u.reg_write(x(30), STOP)
        u.emu_start(address, end, count=1000000)
        assert u.reg_read(regs.UC_ARM64_REG_PC) == end
        assert u.reg_read(regs.UC_ARM64_REG_SP) == sp

    for frame in (1, 1, 2, 3, 4):
        m.ww(G + 0x5380, frame)
        execute(module + m.sym['crm_shortcut_asset_tick'], STOP, (MAIN,))
        assert not open_files and len(file_reads) == min(frame, 2)

    def request(file_id, expected, where=dest):
        args = (file_id, where, 0, 0, 0, 0x11, MAIN + 0x6cdd69, 0x7e2)
        u.reg_write(x(18), 0xdeadbeef)
        u.reg_write(x(19), arena)
        u.reg_write(x(20), where)
        u.reg_write(x(26), table + 2)
        m.ww(sp + 12, 0xdead)
        if expected:
            m.w(where, bytes([0xa5])*(len(expected)+1))
        execute(MAIN + 0x4952f0, MAIN + (0x495350 if expected else 0x89610), args)
        assert u.reg_read(x(18)) == 0xdeadbeef and u.reg_read(x(19)) == arena
        if expected:
            assert bytes(u.mem_read(where, len(expected)+1)) == expected + b'\xa5'
            assert struct.unpack('<I',u.mem_read(sp+12, 4))[0] == len(expected)
            assert u.reg_read(x(22)) == MAIN + 0xb28000
        else:
            assert [u.reg_read(x(i)) for i in range(8)] == list(args)
            assert u.reg_read(x(30)) == MAIN + 0x4952f4
            assert struct.unpack('<I',u.mem_read(sp+12, 4))[0] == 0xdead

    def observe(file_id, payload):
        m.w(table + 8*3, struct.pack('<H', file_id))
        u.reg_write(x(26), table + 8*3)
        u.reg_write(x(19), arena)
        u.reg_write(x(20), dest)
        m.ww(sp + 12, len(payload))
        m.w(dest, payload)
        execute(MAIN + 0x49534c, MAIN + 0x495350)
        assert u.reg_read(x(22)) == MAIN + 0xb28000

    quick_task(True)
    request(10, original)
    quick_task(False)
    request(10, None)
    quick_task(True)
    request(10, None, where=arena + 0x175800 - len(original) + 1)
    request(110, None)
    observe(110, replacement)
    request(110, replacement)
    observe(110, b'!' + replacement[1:])
    request(110, None)
    request(126, None)
    request(0xffff, None)
    print('PASS bounded official REL prefetch, native bytes, replacement validation, untouched fallback ABI and arena limits')

    job = P + 0x7000
    def io_sleep(ns, flags):
        m.ww(job, flags)
        u.reg_write(x(19), job)
        execute(MAIN + 0x8adbc, MAIN + 0x8adc0, (ns,))
        assert u.reg_read(x(19)) == job

    quick_task(False)
    io_sleep(1000000, 0x20)
    io_sleep(1000000, 0)
    assert sleeps == [1000000, 1000000]
    quick_task(True)
    sleeps.clear()
    io_sleep(1000000, 0x20)
    assert not sleeps
    for _ in range(8):
        io_sleep(1000000, 0)
    assert sleeps == [100000, 100000, 100000, 1000000] * 2
    io_sleep(250000, 0x20)
    assert sleeps[-1] == 250000
    print('PASS native sleep ABI, runnable requests, exact retry cadence and normal task scheduling')

if __name__ == '__main__':
    main()
