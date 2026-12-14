"""Exercise the compiled shortcut store against a per-user, transactional FS."""
from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import (UC_ARM64_REG_PC, UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X20, UC_ARM64_REG_X26,
                                 UC_ARM64_REG_X2, UC_ARM64_REG_X3, UC_ARM64_REG_X4, UC_ARM64_REG_X30)
from test_c6_special import MAIN, P, STOP


def check_quick_slots(m, module):
    regs = (UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2, UC_ARM64_REG_X3)
    mgr = P + 0x7600
    empty = 0xffff
    files = {}
    uid = 101
    paths = [b'crmopt:/shortcuts.bin',b'crmopt:/shortcuts1.bin',b'crmopt:/shortcuts2.bin']
    recovery_paths = [f'crmopt:/quickslots{i}.bin'.encode() for i in range(3)]
    current_path = paths[0]
    pending = None
    mounted = False
    fail_commit = False
    fail_read = False
    readonly_record = None
    write_blocked = rename_blocked = None
    missing_archive = False
    deny_create = deny_resize = None
    full_data = full_directory = False
    mounts = 0

    def path_at(address):
        return bytes(m.uc.mem_read(address, 32)).split(b'\0', 1)[0]

    def sdk(u, address, _size, _user):
        nonlocal pending, mounted, mounts, current_path, missing_archive
        a, b, c, d = (u.reg_read(reg) for reg in regs)
        op = address - MAIN
        result = 0
        if op == 0x21fd60:
            result = mgr
        elif op == 0x6547b0:
            assert not mounted and int.from_bytes(u.mem_read(a, 8), 'little') == uid
            missing_archive = False
        elif op == 0x6547c0:
            assert not mounted and path_at(a) == b'crmopt'
            assert int.from_bytes(u.mem_read(b, 8), 'little') == uid
            mounted, pending, current_path = not missing_archive, files.copy(), None
            result = 1 if missing_archive else 0
            mounts += 1
        else:
            assert mounted
            if op == 0x654810:
                requested = path_at(b)
                assert requested.startswith(b'crmopt:/crm_v1_') or requested in paths + recovery_paths or requested in (
                    b'crmopt:/buttons.bin', b'crmopt:/settings.bin', b'crmopt:/crm_options.bin')
                current_path = requested
                if (uid, current_path) not in pending:
                    result = 0x202
                elif c == 2 and pending[uid, current_path] == readonly_record:
                    result = 1
                else:
                    m.wq(a, 1)
            elif op == 0x654840:
                key = (uid, path_at(a))
                if key in pending:
                    result = 0x402
                elif full_directory or (full_data and b):
                    result = 0x3c02
                elif key == deny_create:
                    result = 0xe02
                else:
                    pending[key] = bytes(b)
            elif op == 0x654dd0:
                src, dst = (uid, path_at(a)), (uid, path_at(b))
                if src not in pending:
                    result = 0x202
                elif src == rename_blocked:
                    result = 1
                elif dst in pending:
                    result = 0x402
                else:
                    pending[dst] = pending.pop(src)
            elif op == 0x654850:
                m.wq(a, len(pending[uid, current_path]))
            elif op == 0x654860:
                key = (uid, current_path)
                if key == deny_resize:
                    result = 0x1a02
                else:
                    assert b >= len(pending[key])
                    pending[key] = pending[key].ljust(b, b'\0')
            elif op == 0x654820:
                if fail_read:
                    result = 1
                else:
                    data = pending[uid, current_path][c:c + u.reg_read(UC_ARM64_REG_X4)]
                    m.wq(a, len(data))
                    m.w(d, data)
            elif op == 0x654870:
                data = pending[uid, current_path]
                assert len(data) >= b + d
                if (uid, current_path) == write_blocked:
                    pending[uid, current_path] = bytes(4) + data[4:]
                    result = 1
                else:
                    pending[uid, current_path] = data[:b] + bytes(u.mem_read(c, d)) + data[b+d:]
            elif op == 0x6547f0:
                if fail_commit:
                    result = 1
                else:
                    files.clear()
                    files.update(pending)
            elif op == 0x654800:
                mounted, pending = False, None
        u.reg_write(UC_ARM64_REG_X0, result)
        u.reg_write(UC_ARM64_REG_PC, u.reg_read(UC_ARM64_REG_X30))

    def call(name, profile, slot, item=0):
        m.wq(mgr + 0x10, uid)
        m.wq(mgr + 0x18, 0)
        args = (profile,) if name in ('crm_button_error','crm_settings_notice') else (MAIN, profile, slot, item)
        for reg, value in zip(regs, args):
            m.uc.reg_write(reg, value)
        m.uc.reg_write(UC_ARM64_REG_X30, STOP)
        symbol = name if name.startswith('crm_') else 'crm_shortcut_' + name
        m.uc.emu_start(module + m.sym[symbol], STOP, count=12000)
        assert m.uc.reg_read(UC_ARM64_REG_PC) == STOP and not mounted
        return m.uc.reg_read(UC_ARM64_REG_X0)

    hooks = [m.uc.hook_add(UC_HOOK_CODE, sdk, begin=MAIN + off, end=MAIN + off)
             for off in (0x21fd60, 0x6547c0, 0x654800, 0x654810, 0x654840, 0x654850,
                         0x654820, 0x654830, 0x654860, 0x654870, 0x6547f0, 0x654dd0, 0x6547b0)]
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
        for bank, corrupt in enumerate((previous[:-1] + bytes([previous[-1] ^ 1]), b'', b'X' * 56)):
            key = (uid, paths[bank])
            prefix = f'crmopt:/shortcuts{bank}.bad'.encode()
            files[key] = corrupt
            files[uid,prefix+b'00'] = b'older backup'
            original = files.copy()
            assert call('get', bank*3, 7) == empty and files == original
            fail_commit = True
            assert not call('set', bank*3, 7, 1) and files == original
            fail_commit = False
            assert call('set', bank*3, 7, 1)
            assert files[uid,prefix+b'00'] == b'older backup'
            assert files[uid,prefix+b'01'] == corrupt and len(files[key]) == 56
            assert call('get', (bank*3+3)%9, 0) == empty
            assert call('get', bank*3, 7) == 1
        fail_read = True
        original = files.copy()
        assert not call('set', 0, 1, 8) and files == original
        fail_read = False
        assert call('set', 0, 1, 8) and call('get', 0, 7) == 1
        uid = 104
        missing_archive = True
        assert call('get', 0, 0) == empty and missing_archive
        assert call('set', 0, 0, 6) and not missing_archive and call('get', 0, 0) == 6
        # A restored file may contain extra bytes after a complete, checksummed record.
        # Accept it on first read and keep both neighbouring slots and the trailing data.
        suffix = bytes(range(32))
        for bank, path in enumerate(paths):
            uid = 110 + bank
            key = (uid, path)
            files[key] = previous + suffix
            profile = 3 * bank
            assert call('get', profile, 7) == 0x23
            assert call('set', profile, 0, 0x30)
            assert files[key][56:] == suffix
            uid = 100
            assert call('get', profile, 0) == empty
            uid = 110 + bank
            assert call('get', profile, 0) == 0x30 and call('get', profile, 7) == 0x23
        uid = 120
        key = uid, paths[1]
        files[key] = readonly_record = previous
        assert call('get', 4, 0) == 0x23
        before = files.copy()
        fail_commit = True
        assert not call('set', 4, 1, 0x27) and files == before
        fail_commit = False
        assert call('set', 4, 1, 0x27)
        assert files[uid, b'crmopt:/shortcuts1.bad00'] == previous
        uid = 121
        assert call('get', 4, 1) == empty
        uid = 120
        assert call('get', 4, 0) == 0x23 and call('get', 4, 1) == 0x27
        # Confirm on a restored bank can fail after OpenFile succeeds, or
        # because the original cannot be renamed. Preserve every original byte.
        for bank, path in enumerate(paths):
            uid = 130 + bank
            key = uid, path
            profile = 3 * bank
            files[key] = previous + suffix
            if bank == 1:
                readonly_record = files[key]
                rename_blocked = key
            else:
                write_blocked = key
            original = files.copy()
            fail_commit = True
            assert not call('set', profile, 2, 0x31) and files == original
            fail_commit = False
            assert call('set', profile, 2, 0x31), 'could not save shortcut on restored bank'
            assert files[key] == original[key] and (uid, recovery_paths[bank]) in files
            write_blocked = rename_blocked = readonly_record = None
            uid = 140
            assert call('get', profile, 2) == empty
            uid = 130 + bank
            assert call('get', profile, 2) == 0x31 and call('get', profile, 7) == 0x23
            assert call('get', profile + 1, 0) == 0x23
            assert call('set', profile, 2, 0x32) and files[key] == original[key]
            uid = 140
            assert call('get', profile, 2) == empty
            uid = 130 + bank
            assert call('get', profile, 2) == 0x32
        uid = 134
        key = uid, paths[0]
        files[key] = b'old truncated record'
        rename_blocked = key
        assert call('set', 0, 0, 0x23) and files[key] == b'old truncated record'
        write_blocked = uid, recovery_paths[0]
        original = files.copy()
        assert not call('set', 0, 1, 0x24) and files == original
        assert call('get', 0, 0) == 0x23 and call('get', 0, 1) == empty
        write_blocked = rename_blocked = None
        uid = 0
        assert call('get', 1, 0) == empty and not call('set', 0, 0, 1)
        # Exercise the button editor and the same account switch/load path as a reboot.
        uid = 150
        mapping = lambda: bytes(m.uc.mem_read(module + m.sym['crm_button_bindings'], 11))
        defaults = bytes([3,1,2,0,4,5,6,7,8,9,10])
        bpath = b'crmopt:/buttons.bin'
        key = uid, bpath
        call('crm_settings_load', 0, 0)
        assert mapping() == defaults
        # A saved choice of A stays A across upgrades, until Restore is used.
        files[key] = b'CRB\x02' + bytes(range(11)) + bytes(3)
        uid = 151
        call('crm_settings_load', 0, 0)
        uid = 150
        call('crm_settings_load', 0, 0)
        assert mapping()[0] == 0
        assert call('crm_change_button', 11, 0) and mapping() == defaults
        for i in (0,1,2,4,5,6,7,8,9,10):
            assert call('crm_change_button', i, (i+1)%11)
            before = mapping()
            assert sorted(before) == list(range(11)) and files[key] == b'CRB\x02' + before + bytes(3)
            uid = 151
            call('crm_settings_load', 0, 0)
            assert mapping() == defaults
            uid = 150
            call('crm_settings_load', 0, 0)
            assert mapping() == before
        assert call('crm_change_button', 11, 0) and mapping() == defaults
        # Opening Confirm and a locked D-pad key must never bind. Swap Attack and B.
        m.ww(module + m.sym['crm_controls_page'], 3)
        assert call('crm_custom_select', 1, 1 << 31)
        for raw in (0x200,0,8,2,4,1,0x600,0):
            assert call('crm_capture_button',raw,0) and mapping() == defaults
        assert call('crm_capture_button',0x100,0)
        assert mapping() == bytes([3,7,2,0,4,5,6,1,8,9,10])
        assert call('crm_capture_button',0x100,0) and call('crm_capture_button',0,0)
        assert not call('crm_capture_button',0x100,0)
        assert call('crm_custom_select', 2, 1 << 31)
        for raw in (0,0x2000,0): assert call('crm_capture_button',raw,0)
        assert mapping()[1] == 7
        assert not call('crm_custom_select',12,1<<31)
        assert not call('crm_change_button',3,1) and not call('crm_change_button',0,12)
        # Old A -> D-Up -> B -> A, plus an independent X/Y swap.
        legacy = bytearray(range(14))
        legacy[0],legacy[10],legacy[1],legacy[2],legacy[3] = 10,1,0,3,2
        files[key] = b'CRB\x01' + legacy
        uid = 151
        call('crm_settings_load',0,0)
        uid = 150
        call('crm_settings_load',0,0)
        assert mapping() == bytes([1,0,3,2,4,5,6,7,8,9,10])
        assert files[key] == b'CRB\x01' + legacy
        assert call('crm_change_button', 0, 9) and mapping()[0] == 9
        saved = mapping()
        fail_commit = True
        assert not call('crm_change_button', 0, 1) and mapping() == saved and files[key][4:15] == saved
        fail_commit = False
        bad = b'CRB\x01' + bytes(14)
        files[key] = bad
        assert call('crm_change_button', 11, 0) and mapping() == defaults
        assert files[uid,b'crmopt:/buttons.bad00'] == bad
        # A console with the pre-existing eight-byte settings file, whose save
        # cannot allocate a new buttons.bin entry. A real Switch supplied the prefix.
        for padding in (b'', b'untouched user padding' * 2):
            uid += 1
            key = (uid, bpath)
            deny_create = key
            skey = (uid, b'crmopt:/settings.bin')
            original = bytes.fromhex('43524d031fe008f7') + padding
            files[skey] = original
            assert call('crm_change_button', 7, 1)
            saved = mapping()
            assert saved[7] == 1 and saved[1] == 7 and key not in files
            trailer = files[skey][len(original):]
            assert files[skey] == original + b'CBT\x01CRB\x02' + saved + bytes(3)
            uid += 100
            call('crm_settings_load', 0, 0)
            assert mapping() == defaults
            uid -= 100
            call('crm_settings_load', 0, 0)
            assert mapping() == saved
            assert call('crm_settings_change', 5, 1)
            assert files[skey] == bytes.fromhex('43524d031fe009f6') + padding + trailer
            previous = files[skey]
            fail_commit = True
            assert not call('crm_change_button', 7, 2)
            assert mapping() == saved and files[skey] == previous
            fail_commit = False
            assert call('crm_change_button', 11, 0)
            assert mapping() == defaults and len(files[skey]) == len(previous)
            assert files[skey][8:len(original)] == padding
        uid += 1
        deny_create = (uid, bpath)
        deny_resize = (uid, b'crmopt:/settings.bin')
        files[deny_resize] = original
        assert not call('crm_change_button', 7, 1) and files[deny_resize] == original
        assert bytes(m.uc.mem_read(call('crm_button_error', 0, 0), 32)).split(b'\0')[0].endswith(b'S-00001A02')
        print('PASS console settings trailer, cold reload, opaque tail, gyro edit, commit rollback and resize diagnosis')
        print('PASS custom button swap, wrap, restore, account isolation, corrupt record and failed commit')

        uid = 250
        primary = uid, b'crmopt:/settings.bin'
        recovery = uid, b'crmopt:/crm_options.bin'
        files[primary] = bytes.fromhex('43524d031fe008f7') + trailer
        original = files[primary]
        write_blocked = primary
        # Exercise the actual menu dispatch with an accepted right/Confirm edge.
        pad, menu = P + 0x4800, P + 0x5000
        def select(page, row, edges):
            m.wq(mgr + 0x10, uid)
            m.ww(module + m.sym['crm_controls_page'], page)
            m.ww(menu + 0x1e8, row)
            m.ww(pad + 0x20, edges)
            m.uc.reg_write(UC_ARM64_REG_X20, menu)
            m.uc.reg_write(UC_ARM64_REG_X26, pad)
            m.uc.emu_start(MAIN + 0x2f13a0, MAIN + 0x2eb7e4, count=12000)
            assert m.uc.reg_read(UC_ARM64_REG_PC) == MAIN + 0x2eb7e4 and not mounted
        def word():
            return int.from_bytes(m.uc.mem_read(module + m.sym['crm_settings_word'],4), 'little')
        select(2, 1, 1 << 26)
        assert files[primary] == original and files[recovery] == bytes.fromhex('43524d031fe009f6')
        for row in range(3):
            select(1, row, (1 << 31) | (1 << 26))
        assert word() == 0x911 and not call('crm_settings_notice', 7, 0)
        uid += 1
        call('crm_settings_load', 0, 0)
        uid -= 1
        call('crm_settings_load', 0, 0)
        assert word() == 0x911 and mapping() == saved and files[primary] == original
        fail_commit = True
        committed = files[recovery]
        select(1, 1, 1 << 31)
        assert word() == 0x915 and files[recovery] == committed
        message = call('crm_settings_notice', 7, 0)
        assert bytes(m.uc.mem_read(message, 64)).split(b'\0')[0].decode().endswith('T-00000001')
        call('crm_settings_load', 0, 0)
        assert word() == 0x915
        fail_commit = False
        select(2, 1, 1 << 27)
        assert word() == 0x815 and files[recovery] == bytes.fromhex('43524d0315ea08f7')
        assert not call('crm_settings_notice', 7, 0) and files[primary] == original
        uid = 253
        missing_archive = True
        select(1, 2, 1 << 31)
        assert files[uid, primary[1]] == bytes.fromhex('43524d0319e605fa')
        uid = 254
        deny_create = uid, primary[1]
        select(2, 1, 1 << 31)
        assert files[uid, recovery[1]] == bytes.fromhex('43524d0311ee06f9')
        assert (uid, primary[1]) not in files
        # Match the reported deletion, both with and without settings.bin.
        for keep_settings in (True, False):
            uid += 1
            owner = uid
            files[uid, b'SAVEDATA000/progress'] = b'retail save bytes'
            assert call('crm_change_button', 0, 0) and call('set', 0, 0, 0x23)
            del files[uid, bpath], files[uid, paths[0]]
            if keep_settings:
                files[uid, primary[1]] = bytes.fromhex('43524d0311ee06f9')
            uid = 299
            call('crm_settings_load', 0, 0)
            assert call('get', 0, 0) == empty
            uid = owner
            call('crm_settings_load', 0, 0)
            assert mapping() == defaults and call('get', 0, 0) == empty
            select(2, 1, 1 << 26)
            select(1, 0, 1 << 31)
            expected = 0x713 if keep_settings else 0x613
            assert word() == expected and not call('crm_settings_notice', 7, 0)
            assert call('crm_change_button', 0, 1) and call('set', 0, 0, 0x24)
            uid = 299
            call('crm_settings_load', 0, 0)
            assert call('get', 0, 0) == empty
            uid = owner
            call('crm_settings_load', 0, 0)
            assert word() == expected and mapping()[0] == 1 and call('get', 0, 0) == 0x24
            assert files[uid, b'SAVEDATA000/progress'] == b'retail save bytes'
        print('PASS removed buttons.bin and shortcuts.bin, with/without settings.bin: '
              'Y default, first adjustment, recreated bindings/slots, cold reload')
        uid = 310
        progress = uid, b'SAVEDATA000/progress'
        files[progress] = b'retail save bytes'
        full_data = True
        prefix = b'crmopt:/crm_v1_'
        def records():
            return {path: data for (owner, path), data in files.items() if owner == uid and (owner, path) != progress}
        def notice():
            addr = call('crm_settings_notice', 7, 0)
            return bytes(m.uc.mem_read(addr, 64)).split(b'\0')[0].decode() if addr else ''
        # The exact console error also occurs when even an empty entry cannot fit.
        full_directory = True
        select(2, 1, 1 << 26)
        assert word() == 0x611 and notice().endswith('C-00003C02') and not records()
        full_directory = False
        deny_create = uid, prefix + b'q3'
        select(1, 0, 1 << 31)
        assert word() == 0x613 and notice().endswith('C-00000E02') and not records()
        deny_create = None
        select(1, 1, 1 << 31)
        assert records() == {prefix + b'g5': b'', prefix + b'q7': b''} and not notice()
        fail_commit = True
        select(1, 2, 1 << 31)
        assert word() == 0x61f and notice().endswith('T-00000001')
        assert records() == {prefix + b'g5': b'', prefix + b'q7': b''}
        fail_commit = False
        select(2, 1, 1 << 27)
        assert records() == {prefix + b'g4': b'', prefix + b'qf': b''} and not notice()
        uid += 1
        call('crm_settings_load', 0, 0)
        assert word() == 0x11
        uid -= 1
        call('crm_settings_load', 0, 0)
        assert word() == 0x51f and files[progress] == b'retail save bytes'
        # Exhausted directory entries cannot prevent renaming existing markers.
        full_directory = True
        select(2, 1, 1 << 26)
        assert records() == {prefix + b'g5': b'', prefix + b'qf': b''} and not notice()
        print('PASS C-00003C02 after both files were deleted, zero-byte fallback, '
              'partial create/commit rollback, profile reload and retry')
        print('PASS gyro and all three QTE rows on blocked legacy settings, archive creation, '
              'session-only edits, retry, cold reload and retained bindings')
    finally:
        for hook in hooks:
            m.uc.hook_del(hook)
    print('PASS eight shortcut slots, per-user banks, padded and write-blocked legacy records, '
          'recovery after partial write or denied rename, cold read, rollback and retry')
