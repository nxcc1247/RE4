"""Exercise the compiled shortcut store against a per-user, transactional FS."""
from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import (UC_ARM64_REG_PC, UC_ARM64_REG_X0, UC_ARM64_REG_X1,
                                 UC_ARM64_REG_X2, UC_ARM64_REG_X3, UC_ARM64_REG_X30)
from test_c6_special import MAIN, P, STOP


def check_quick_slots(m, module):
    regs = (UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2, UC_ARM64_REG_X3)
    mgr = P + 0x7600
    empty = 0xffff
    files = {}
    uid = 101
    paths = [b'crmopt:/shortcuts.bin',b'crmopt:/shortcuts1.bin',b'crmopt:/shortcuts2.bin']
    current_path = paths[0]
    pending = None
    mounted = False
    fail_commit = False
    mounts = 0

    def path_at(address):
        return bytes(m.uc.mem_read(address, 32)).split(b'\0', 1)[0]

    def sdk(u, address, _size, _user):
        nonlocal pending, mounted, mounts, current_path
        a, b, c, d = (u.reg_read(reg) for reg in regs)
        op = address - MAIN
        result = 0
        if op == 0x21fd60:
            result = mgr
        elif op == 0x6547c0:
            assert not mounted and path_at(a) == b'crmopt'
            assert int.from_bytes(u.mem_read(b, 8), 'little') == uid
            mounted, pending, current_path = True, None, None
            mounts += 1
        else:
            assert mounted
            if op == 0x654810:
                requested = path_at(b)
                assert requested in paths
                if current_path != requested:
                    current_path = requested
                    pending = files.get((uid,current_path))
                if pending is None:
                    result = 0x202
                else:
                    m.wq(a, 1)
            elif op == 0x654840:
                assert path_at(a) == current_path and pending is None
                pending = bytes(b)
            elif op == 0x654850:
                m.wq(a, len(pending))
            elif op == 0x654820:
                m.wq(a, len(pending))
                m.w(d, pending)
            elif op == 0x654870:
                assert len(pending) == d
                pending = bytes(u.mem_read(c, d))
            elif op == 0x6547f0:
                if fail_commit:
                    result = 1
                else:
                    files[uid,current_path] = pending
            elif op == 0x654800:
                mounted, pending = False, None
        u.reg_write(UC_ARM64_REG_X0, result)
        u.reg_write(UC_ARM64_REG_PC, u.reg_read(UC_ARM64_REG_X30))

    def call(name, profile, slot, item=0):
        m.wq(mgr + 0x10, uid)
        m.wq(mgr + 0x18, 0)
        for reg, value in zip(regs, (MAIN, profile, slot, item)):
            m.uc.reg_write(reg, value)
        m.uc.reg_write(UC_ARM64_REG_X30, STOP)
        m.uc.emu_start(module + m.sym['crm_shortcut_' + name], STOP, count=12000)
        assert m.uc.reg_read(UC_ARM64_REG_PC) == STOP and not mounted
        return m.uc.reg_read(UC_ARM64_REG_X0)

    hooks = [m.uc.hook_add(UC_HOOK_CODE, sdk, begin=MAIN + off, end=MAIN + off)
             for off in (0x21fd60, 0x6547c0, 0x654800, 0x654810, 0x654840, 0x654850,
                         0x654820, 0x654830, 0x654870, 0x6547f0)]
    try:
        assert call('get', 0, 7) == empty and not files
        before = mounts
        assert call('get', 0, 1) == empty and mounts == before
        assert call('set', 0, 3, 0x23) and call('set', 1, 0, 0x23)
        assert call('set', 0, 7, 0x23) and call('get', 0, 3) == empty
        assert call('get', 0, 7) == 0x23 and call('get', 1, 0) == 0x23
        assert call('get', 2, 0) == empty and call('set', 2, 0, 0)
        assert call('get', 2, 0) == 0
        assert not call('set', 9, 0, 1) and not call('set', 0, 8, 1)
        previous = files[uid,paths[0]]
        for profile in range(3,9):
            assert call('get', profile, 7) == empty
            assert call('set', profile, 7, profile+16)
        assert files[uid,paths[0]] == previous and len(previous)==56
        for profile in reversed(range(3,9)):
            assert call('get',profile,7) == profile+16
        fail_commit = True
        assert not call('set', 0, 7, 0x20) and files[uid,paths[0]] == previous
        fail_commit = False
        assert call('get', 0, 7) == 0x23
        uid = 102
        assert call('get', 0, 7) == empty and call('set', 0, 7, 0x26)
        uid = 101
        assert call('get', 0, 7) == 0x23 and call('set', 0, 7, empty)
        assert call('get', 0, 7) == empty and call('get', 1, 0) == 0x23
        uid = 103
        files[uid,paths[0]] = previous[:-1] + bytes([previous[-1] ^ 1])
        corrupt = files[uid,paths[0]]
        assert call('get', 0, 7) == empty and not call('set', 0, 7, 1)
        assert files[uid,paths[0]] == corrupt
        uid = 0
        assert call('get', 1, 0) == empty and not call('set', 0, 0, 1)
    finally:
        for hook in hooks:
            m.uc.hook_del(hook)
    print('PASS eight shortcut slots, campaign/user isolation, remap, no repeat reads and commit failure')
