from pathlib import Path
import struct
import sys
from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import *
from patch_qte import EDITS, SCENE_REACTIONS
from test_c6_special import M, MAIN, MODDELTA, P


def main():
    m = M(Path(sys.argv[1]), Path(sys.argv[2]))
    settings = MAIN + MODDELTA + m.sym['crm_settings_word']
    u = m.uc
    sp = u.reg_read(UC_ARM64_REG_SP)
    pad, work, checkpoint = P + 0x2000, P + 0x4000, P + 0x6000
    m.wq(MAIN + 0xb25da8, pad)
    m.wq(MAIN + 0xb25d88, MAIN + 0x113b398)
    m.wq(MAIN + 0xb25d78, MAIN + 0xb1ae08)
    m.wq(MAIN + 0xb25db0, checkpoint)
    m.wq(MAIN + 0xb25db8, checkpoint + 8)
    m.wq(MAIN + 0xb25dc0, pad)
    m.ww(P + 0x684, 6)
    enemy = P + 0x9000
    m.ww(P + 0x114, 4)
    m.wq(P + 0x478, enemy)
    m.wq(enemy + 0x478, P)
    # Controls, real data, and original native predicates are exercised on all inactive paths.
    bit_by_symbol = {'crm_scene_mash': 1, 'crm_grab_count': 2, 'crm_boss_mash': 3}

    def run(site, flags, mask=0x80000):
        m.ww(settings, flags)
        for reg, value in ((UC_ARM64_REG_X0, mask), (UC_ARM64_REG_X1, work),
                           (UC_ARM64_REG_X19, enemy), (UC_ARM64_REG_X20, work)):
            u.reg_write(reg, value)
        u.emu_start(MAIN + site, MAIN + site + 4, count=4000)
        assert u.reg_read(UC_ARM64_REG_PC) == MAIN + site + 4
        assert u.reg_read(UC_ARM64_REG_SP) == sp
        assert u.reg_read(UC_ARM64_REG_X19) == enemy and u.reg_read(UC_ARM64_REG_X20) == work
        assert int.from_bytes(u.mem_read(P + 0x684, 4), 'little') == 6
        return u.reg_read(UC_ARM64_REG_X0) & 0xffffffff

    for site, native, name in EDITS:
        if name == 'crm_scene_quick':
            continue
        for flags in range(16):
            for manual in (0, 0x80000):
                m.wq(pad + 0x20, manual)
                active = bool(flags & (1 << bit_by_symbol[name]))
                want = (31 if active else 9) if name == 'crm_grab_count' else (0xffffffff if active or manual else 0)
                assert run(site, flags) == want, (hex(site), flags, manual, want)
                assert bytes(u.mem_read(pad + 0x20, 8)) == struct.pack('<Q', manual)
    m.wq(enemy + 0x478, 0)
    assert run(0xfe468, 4) == 9
    m.wq(enemy + 0x478, P)
    m.ww(P + 0x114, 6)
    assert run(0xfe468, 4) == 9
    print('PASS all three independent QTE bits, input forwarding and manual fallback')

    # Both events use the native reaction handler. An unrelated callback stays manual.
    quick_cases = [(37, 3, 0x1bcfa0, True),
                   (37, 3, 0x1bcfa4, False),
                   (1, 3, 0x1bcfa0, False),
                   (7, 1, 0x1bcfa0, False),
                   (37, 11, 0x1bcfa0, False),
                   (37, 3, 0x420260, False),
                   (48, 3, 0x1bcfa0, False),
                   (48, 11, 0x420260, False),
                   (19, 3, 0x1514e0, False),
                   (37, 11, 0x1514e0, False),
                   (37, 3, 0x1514e4, False),
                   (37, 3, 0x150a30, False),
                   (19, 3, 0x150a34, False),
                   (48, 3, 0x420240, False),
                   (48, 3, 0x420264, False),
                   (48, 3, 0x420320, False)]
    quick_cases.extend((48, button, callback, True)
                       for callback in range(0x420260, 0x420320, 0x20)
                       for button in (3, 4, 18))
    for flags in range(16):
        for kind, button, callback, automatic in quick_cases:
            m.wq(pad + 0x18, 0)
            m.wq(pad + 0x20, 0)
            m.ww(checkpoint, 0)
            m.wq(work + 8, MAIN + callback)
            m.w(work + 0x18, bytes((kind, 5, 0, button)))
            result = run(0x6a04, flags)
            assert bool(result & 1) == (automatic and bool(flags & 2)), (kind, button, flags, result)
            if button == 3:
                assert u.mem_read(checkpoint, 1)[0] == 1
    print('PASS boulder and Krauser native checks, callback identity and unrelated actions')

    general_regs = tuple(globals()[f'UC_ARM64_REG_X{i}'] for i in range(30))
    for site, _, _, success in SCENE_REACTIONS:
        for flags in range(16):
            m.ww(settings, flags)
            for i, reg in enumerate(general_regs):
                u.reg_write(reg, 0x56780000 + i)
            u.reg_write(UC_ARM64_REG_NZCV, 0xa0000000)
            active = bool(flags & 2)
            destination = MAIN + (success if active else site + 4)
            u.emu_start(MAIN + site, destination, count=40)
            assert u.reg_read(UC_ARM64_REG_PC) == destination, (hex(site), flags)
            assert u.reg_read(UC_ARM64_REG_SP) == sp
            assert u.reg_read(UC_ARM64_REG_NZCV) == 0xa0000000
            assert u.reg_read(UC_ARM64_REG_X30) == destination
            for i, reg in enumerate(general_regs):
                want = MAIN + 0xb25000 if i == 8 and not active else 0x56780000 + i
                assert u.reg_read(reg) == want, (hex(site), flags, i)
    print('PASS statue and laser reactions, native continuations and live register preservation')

    styles = P + 0x7000
    m.wq(MAIN + 0xb25dd0, styles)
    failures = (
        0x3edccc, 0x3edccc, 0x3edccc, 0x3eed60,
        0x422404, 0x422710, 0x42339c,
    )

    def stop_at_result(uc, address, size, targets):
        if address in targets:
            uc.emu_stop()

    # Use the boss's actual prompt registrations and the original action dispatch.
    action = P + 0xa000
    m.wq(MAIN + 0xb25dc8, action)
    boss_prompts = (
        (0x14c808, 0x14c83c, 37, 0x1514e0, (3, 18)),
        (0x14d630, 0x14d664, 37, 0x1514e0, (3, 18)),
        (0x14c4d0, 0x14c504, 19, 0x150a30, (3, 4)),
        (0x14cd40, 0x14cd80, 19, 0x150a30, (4, 18)),
    )
    for registration, resume, kind, callback, buttons in boss_prompts:
        hook = u.hook_add(UC_HOOK_CODE, stop_at_result, {MAIN + callback, MAIN + 0x68f8})
        for style, button in enumerate(buttons):
            m.ww(styles, style)
            for flags in range(16):
                for manual in (False, True):
                    m.w(action, bytes(0x208))
                    m.wq(pad + 0x18, 0x90 if manual and button == 3 else 0)
                    keys = {3: 0, 4: 0xc0000, 18: 1 << 48}
                    mask = keys[button] if manual else 0
                    m.wq(pad + 0x20, mask)
                    m.ww(settings, flags)
                    u.reg_write(UC_ARM64_REG_X19, enemy)
                    u.emu_start(MAIN + registration, MAIN + resume, count=300)
                    assert u.reg_read(UC_ARM64_REG_PC) == MAIN + resume
                    assert u.mem_read(action + 0x80, 1)[0] == 1
                    queued = action + 0x88
                    assert struct.unpack('<QQ', u.mem_read(queued + 8, 16)) == (MAIN + callback, enemy)
                    assert tuple(u.mem_read(queued + 0x18, 4)) == (kind, 11, 0, button)
                    u.reg_write(UC_ARM64_REG_X1, queued)
                    u.reg_write(UC_ARM64_REG_X20, queued)
                    u.emu_start(MAIN + 0x6a04, 0, count=300)
                    dest = callback if manual or flags & 8 else 0x68f8
                    assert u.reg_read(UC_ARM64_REG_PC) == MAIN + dest, (hex(registration), style, flags, manual)
                    if dest == callback:
                        assert u.reg_read(UC_ARM64_REG_X0) == enemy
                    assert u.reg_read(UC_ARM64_REG_SP) == sp
                    assert bytes(u.mem_read(pad + 0x20, 8)) == struct.pack('<Q', mask)
        u.hook_del(hook)
    print('PASS Mendez native dodge and duck registration, dispatch and manual fallback in both layouts')

    # The barn intro uses an EVD callback scheduled by cActionButton type 1.
    game = struct.unpack('<Q', u.mem_read(MAIN + 0xb1ae08, 8))[0]
    intro_result = game + 0x1ac
    scheduler = MAIN + 0x4a64e0
    intro_callback = MAIN + 0x3934d0
    hook = u.hook_add(UC_HOOK_CODE, stop_at_result, {scheduler, MAIN + 0x68f8})
    for style in (0, 1):
        m.ww(styles, style)
        for prompt in (3, 4):
            m.ww(MAIN + 0x126a154, prompt)
            button = (18 if prompt == 3 else 4) if style else prompt
            for flags in range(16):
                for manual in (False, True):
                    m.w(action, bytes(0x208))
                    m.ww(settings, flags)
                    m.ww(intro_result, 0x480)
                    m.wq(pad + 0x18, 0x90 if manual and button == 3 else 0)
                    mask = {3: 0, 4: 0xc0000, 18: 1 << 48}[button] if manual else 0
                    m.wq(pad + 0x20, mask)
                    u.emu_start(MAIN + 0x3927fc, MAIN + 0x392848, count=300)
                    assert u.reg_read(UC_ARM64_REG_PC) == MAIN + 0x392848
                    queued = action + 0x88
                    assert tuple(u.mem_read(queued + 0x18, 4)) == (37, 5, 1, button)
                    u.reg_write(UC_ARM64_REG_X1, queued)
                    u.reg_write(UC_ARM64_REG_X20, queued)
                    u.emu_start(MAIN + 0x6a04, 0, count=300)
                    success = bool(manual or flags & 8)
                    assert u.reg_read(UC_ARM64_REG_PC) == (scheduler if success else MAIN + 0x68f8)
                    if success:
                        assert u.reg_read(UC_ARM64_REG_X0) == 0x14
                        assert u.reg_read(UC_ARM64_REG_X1) == intro_callback
                        assert u.reg_read(UC_ARM64_REG_X3) == 2
                        assert u.reg_read(UC_ARM64_REG_X4) == 5
                        u.reg_write(UC_ARM64_REG_X30, MAIN + 0x3934ec)
                        u.emu_start(intro_callback, MAIN + 0x3934ec, count=16)
                    actual, = struct.unpack('<I', u.mem_read(intro_result, 4))
                    assert actual == (0x80000480 if success else 0x480)
    u.hook_del(hook)
    print('PASS barn intro EVD prompt scheduling and native success flag in both layouts')

    for (site, _, _, success), failure in zip(SCENE_REACTIONS, failures, strict=True):
        hook = u.hook_add(UC_HOOK_CODE, stop_at_result, {MAIN + success, MAIN + failure})
        for style in (0, 1):
            m.ww(styles, style)
            for flags in (0, 2, 4, 8, 12):
                for manual in (False, True):
                    m.ww(settings, flags)
                    m.w(pad + 0xa, bytes((int(manual), int(manual))))
                    m.wq(pad + 0x18, 0x40000 if manual else 0)
                    m.wq(pad + 0x20, (1 << 48) | 0x80000 if manual else 0)
                    want = success if flags & 2 or manual else failure
                    u.emu_start(MAIN + site, 0, count=80)
                    assert u.reg_read(UC_ARM64_REG_PC) == MAIN + want, (hex(site), style, flags, manual)
        u.hook_del(hook)
    print('PASS native manual success and failure in both controller layouts')


if __name__ == '__main__':
    main()
