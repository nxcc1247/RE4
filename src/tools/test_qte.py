from pathlib import Path
import struct
import sys
from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import *
from patch_qte import event_sites, SCENE_REACTIONS
from test_playable_roles import ROLES
from test_c6_special import G, M, MAIN, MODDELTA, P


def main(actor, flags):
    m = M(Path(sys.argv[1]), Path(sys.argv[2]))
    m.w(G + 0x503c, bytes([actor]))
    m.ww(G + 0x78, flags)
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
    def word(address):
        return int.from_bytes(u.mem_read(address, 4), 'little')

    def until_either(start, a, b):
        # A continuation can be immediately adjacent to the patched branch.
        hooks = [u.hook_add(UC_HOOK_CODE, lambda uc, *args: uc.emu_stop(), begin=MAIN+pc, end=MAIN+pc)
                 for pc in (a, b)]
        try:
            u.emu_start(MAIN + start, 0, count=1000)
            return u.reg_read(UC_ARM64_REG_PC) - MAIN
        finally:
            for hook in hooks:
                u.hook_del(hook)

    for kind, name, fields in event_sites():
        if kind == 'step':
            bit, site, advance, idle = (int(x, 0) for x in fields)
            assert word(MAIN + site - 4) == 0x94000000 | (((0x261390 - site + 4) // 4) & 0x3ffffff)
            for flags in range(16):
                for manual in (0, 0x80000):
                    m.wq(pad + 0x20, manual)
                    m.ww(settings, flags)
                    u.reg_write(UC_ARM64_REG_X0, 0x80000)
                    dest = until_either(site-4, advance, idle)
                    assert dest == (advance if manual or flags & (1 << bit) else idle), name
                    # Even when the event advances automatically the real input is zero.
                    assert u.reg_read(UC_ARM64_REG_W0) == (0xffffffff if manual else 0)
                    assert word(pad + 0x20) == manual
        else:
            site = int(fields[0], 0)
            for linked in (False, True):
                m.wq(enemy + 0x478, P if linked else 0)
                for state in (4, 6):
                    m.ww(P + 0x114, state)
                    for flags in (0, 2, 4, 8, 14):
                        m.ww(settings, flags)
                        auto = linked and state == 4 and flags & 4
                        # LT, EQ, GT from the real unsigned struggle comparison.
                        for nzcv, cmp in ((0x80000000, -1), (0x60000000, 0), (0x20000000, 1)):
                            u.reg_write(UC_ARM64_REG_NZCV, nzcv)
                            u.reg_write(UC_ARM64_REG_X0, 9)
                            u.reg_write(UC_ARM64_REG_X19, enemy)
                            if kind == 'escape':
                                _, cond, target, accept_taken = fields
                                target = int(target, 0)
                                take = {'hi':cmp > 0, 'hs':cmp >= 0, 'ls':cmp <= 0, 'lo':cmp < 0}[cond]
                                if auto:
                                    take = bool(int(accept_taken))
                                assert until_either(site, site+4, target) == (target if take else site+4), name
                            else:
                                dst, priority = [globals()['UC_ARM64_REG_W'+x[1:]] for x in fields[1:]]
                                u.reg_write(dst, 17)
                                u.reg_write(priority, 9999)
                                u.emu_start(MAIN + site, MAIN + site+4, count=100)
                                assert u.reg_read(dst) == (9999 if auto or cmp > 0 else 17)
                            assert u.reg_read(UC_ARM64_REG_W0) == 9 and word(P + 0x684) == 6
                            assert u.reg_read(UC_ARM64_REG_NZCV) == nzcv
        assert u.reg_read(UC_ARM64_REG_SP) == sp
    m.wq(enemy + 0x478, P)
    m.ww(P + 0x114, 4)
    print('PASS native input results and grab counts preserved through every automatic event decision')

    def run(site, flags):
        assert site == 0x6a04
        m.ww(settings, flags)
        u.reg_write(UC_ARM64_REG_X1, work)
        u.reg_write(UC_ARM64_REG_X20, work)
        dest = until_either(site, 0x6a0c, 0x68f8)
        assert dest in (0x6a0c, 0x68f8)
        return int(dest == 0x6a0c)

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

    queued_reactions = {
        2: {
            26: (0x2e74c0,),
            37: (0x1bcfa0, 0x1bd450, 0x2de670, 0x2deb10, 0x3724c0, 0x3f2f70, 0x4320b0, 0x470070),
            48: (0x3d1670, *range(0x420260, 0x420320, 0x20)),
            65: (0x485360,),
        },
        8: {
            19: (0x101c60, 0x150a30),
            37: (0x101760, 0x1514e0, 0x3934d0),
        },
        0: {
            19: (0x111fc0, 0x146d70),
            37: (0x111f80, 0x113550, 0x1374b0, 0x145c60, 0x1460a0, 0x146780,
                 0x168b50, 0x1690b0, 0x169600, 0x17c690, 0x17d350, 0x17dc30,
                 0x18b5b0, 0x19a480, 0x19a650, 0x19a6a0, 0x1a5c40, 0x1c8d40),
        },
    }
    m.wq(pad + 0x18, 0)
    m.wq(pad + 0x20, 0)
    m.wq(work + 0x10, enemy)
    for setting, kinds in queued_reactions.items():
        for kind, callbacks in kinds.items():
            for callback in callbacks:
                m.wq(work + 8, MAIN + callback)
                for actor_id in (0x2b, 0x10):
                    m.w(enemy + 0x118, bytes([actor_id]))
                    selection = setting or (8 if actor_id == 0x2b else 2)
                    for button in (3, 4, 17, 18, 1, 2, 11):
                        for flags in range(16):
                            m.w(work + 0x18, bytes((kind, 5, 0, button)))
                            want = bool(flags & selection) and button in (3, 4, 17, 18)
                            assert bool(run(0x6a04, flags)) == want, (hex(callback), actor_id, button, flags)
                m.w(work + 0x18, bytes((kind ^ 0x40, 5, 0, 3)))
                assert run(0x6a04, 14) == 0, hex(callback)
    m.wq(work + 8, MAIN + 0x111f80)
    m.wq(work + 0x10, 0)
    m.w(work + 0x18, bytes((37, 5, 0, 3)))
    assert run(0x6a04, 14) == 0

    # An input accepted by the original check always reaches the original caller.
    m.wq(work + 8, MAIN + 0x101760)
    m.wq(pad + 0x20, 1 << 48)
    m.w(work + 0x18, bytes((37, 11, 0, 18)))
    assert run(0x6a04, 0) == 1
    m.wq(pad + 0x20, 0)
    expected_callbacks = sorted(cb for kinds in queued_reactions.values() for callbacks in kinds.values()
                                for cb in callbacks)
    table = MAIN + MODDELTA + m.sym['reactions']
    native_callbacks = [word(table + i*8) for i in range(len(expected_callbacks))]
    assert native_callbacks == expected_callbacks and len(set(native_callbacks)) == len(native_callbacks)
    print(f'PASS {len(native_callbacks)} timed callback identities, boss IDs, settings and normal-action exclusions')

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

    # Enter the three original giant registrations and let native dispatch
    # invoke the verified success callbacks with the original enemy argument.
    giant_prompts = (
        (0xfc05c, 0xfc090, 37, 0x101760, (3, 18), UC_ARM64_REG_X19),
        (0x106100, 0x106134, 37, 0x101760, (3, 18), UC_ARM64_REG_X19),
        (0xfd5f0, 0xfd624, 19, 0x101c60, (3, 4), UC_ARM64_REG_X20),
    )
    for registration, resume, kind, callback, buttons, actor_register in giant_prompts:
        hook = u.hook_add(UC_HOOK_CODE, stop_at_result, {MAIN + callback, MAIN + 0x68f8})
        for style, button in enumerate(buttons):
            m.ww(styles, style)
            for flags in (0, 2, 4, 8, 14):
                for manual in (False, True):
                    m.w(action, bytes(0x208))
                    m.wq(pad + 0x18, 0x90 if manual and button == 3 else 0)
                    masks = {3: 0, 4: 0xc0000, 18: 1 << 48}
                    m.wq(pad + 0x20, masks[button] if manual else 0)
                    m.ww(settings, flags)
                    u.reg_write(actor_register, enemy)
                    u.emu_start(MAIN + registration, MAIN + resume, count=300)
                    queued = action + 0x88
                    assert tuple(u.mem_read(queued + 0x18, 4)) == (kind, 11, 0, button)
                    assert struct.unpack('<QQ', u.mem_read(queued + 8, 16)) == (MAIN + callback, enemy)
                    u.reg_write(UC_ARM64_REG_X1, queued)
                    u.reg_write(UC_ARM64_REG_X20, queued)
                    u.emu_start(MAIN + 0x6a04, 0, count=600)
                    dest = callback if manual or flags & 8 else 0x68f8
                    assert u.reg_read(UC_ARM64_REG_PC) == MAIN + dest, (hex(registration), style, flags, manual)
                    if dest == callback:
                        assert u.reg_read(UC_ARM64_REG_X0) == enemy
                    assert u.reg_read(UC_ARM64_REG_SP) == sp
        u.hook_del(hook)
    print('PASS El Gigante native tree swing and other reaction registrations, both layouts')

    escape_checks = (
        (0xbbdb4, 0xbbdc0, 0xbbf4c),
        (0xe3908, 0xe3928, 0xe3914),
        (0xebcc8, 0xebce8, 0xebcd4),
        (0x14cf54, 0x14cf60, 0x14d020),
        (0x197d60, 0x197d8c, 0x197d9c),
    )
    m.ww(P + 0x114, 4)
    for site, success, failure in escape_checks:
        hook = u.hook_add(UC_HOOK_CODE, stop_at_result, {MAIN + success, MAIN + failure})
        for flags in (0, 2, 4, 8, 14):
            for reciprocal in (False, True):
                for count in (0, 105):
                    m.ww(P + 0x684, count)
                    m.wq(enemy + 0x478, P if reciprocal else 0)
                    m.ww(settings, flags)
                    u.reg_write(UC_ARM64_REG_X19, enemy)
                    u.reg_write(UC_ARM64_REG_X20, MAIN + 0xb1ae08)
                    u.emu_start(MAIN + site, 0, count=300)
                    want = success if count or (reciprocal and flags & 4) else failure
                    assert u.reg_read(UC_ARM64_REG_PC) == MAIN + want, (hex(site), flags, reciprocal, count)
                    assert bytes(u.mem_read(P + 0x684, 4)) == struct.pack('<I', count)
        u.hook_del(hook)
    print('PASS real grab recovery branches, including native thresholds above 31')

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

    # r104 registers a type-zero callback; it writes the success bit directly.
    for style in (0, 1):
        m.ww(styles, style)
        for alternate in (0, 1):
            marker = 0x480 | (alternate << 26)
            button = (18 if style else 3) if alternate else 4
            for flags in (0, 2, 4, 8, 14):
                m.ww(settings, flags)
                m.ww(intro_result, marker)
                m.w(action, bytes(0x208))
                m.wq(pad + 0x18, 0)
                m.wq(pad + 0x20, 0)
                u.reg_write(UC_ARM64_REG_X20, MAIN + 0xb1ae08)
                u.emu_start(MAIN + 0x36fe98, MAIN + 0x36fee4, count=300)
                queued = action + 0x88
                assert tuple(u.mem_read(queued + 0x18, 4)) == (37, 5, 0, button)
                assert int.from_bytes(u.mem_read(queued + 8, 8), 'little') == MAIN + 0x3724c0
                u.reg_write(UC_ARM64_REG_X1, queued)
                u.reg_write(UC_ARM64_REG_X20, queued)
                result = until_either(0x6a04, 0x6a38, 0x68f8)
                assert result == (0x6a38 if flags & 2 else 0x68f8)
                assert word(intro_result) == (marker | (0x80000000 if flags & 2 else 0))
    print('PASS bound Leon and Luis axe dodge, real registration and event flag')

    # Run the original crank handlers through their actual accumulation branches.
    # A live register combination bypasses the unrelated sound call.
    crank_paths = (
        (0x39af48, 0x39afcc, UC_ARM64_REG_W22, UC_ARM64_REG_W24,
         UC_ARM64_REG_S8, UC_ARM64_REG_S11, UC_ARM64_REG_S15),
        (0x3adf2c, 0x3adc2c, UC_ARM64_REG_W26, UC_ARM64_REG_W20,
         UC_ARM64_REG_S8, UC_ARM64_REG_S11, UC_ARM64_REG_S12),
        (0x3bf0b4, 0x3bf138, UC_ARM64_REG_W19, UC_ARM64_REG_W24,
         UC_ARM64_REG_S10, UC_ARM64_REG_S13, UC_ARM64_REG_S15),
        (0x3e9efc, 0x3e9c0c, UC_ARM64_REG_W19, UC_ARM64_REG_W21,
         UC_ARM64_REG_S8, UC_ARM64_REG_S11, UC_ARM64_REG_S12),
    )

    def f32(v):
        return int.from_bytes(struct.pack('<f', v), 'little')

    for site, resume, prev, cur, progress, step, cap in crank_paths:
        for flags in range(16):
            for manual in (False, True):
                m.ww(settings, flags)
                m.wq(pad + 0x20, 0x80000 if manual else 0)
                for reg, value in ((prev, 1.), (cur, 1.), (progress, 20.),
                                   (step, 8.), (cap, 100.)):
                    u.reg_write(reg, f32(value))
                u.reg_write(UC_ARM64_REG_X0, 0x80000)
                u.reg_write(UC_ARM64_REG_X1, 0x4000000000000)
                u.emu_start(MAIN + site, MAIN + resume, count=300)
                assert u.reg_read(UC_ARM64_REG_PC) == MAIN + resume
                assert u.reg_read(progress) == f32(28. if manual or flags & 2 else 20.)
                assert u.reg_read(UC_ARM64_REG_SP) == sp
    print('PASS cannon and all four native one-way crank progress branches')

    # Follow the cannon's native accumulator-to-motion loop and final height clamp.
    cannon, linkage, barrel, platform, counterweight = (P + i for i in
        (0xb000, 0xc000, 0xd000, 0xe000, 0xf000))
    m.wq(cannon + 0x180, linkage)
    for offset, obj in ((0x1a8, platform), (0x1b0, barrel), (0x1c0, counterweight)):
        m.wq(linkage + offset, obj)
    for offset in (0x1d0, 0x1d4, 0x1d8):
        m.wf(linkage + offset, 480.)
    m.wf(game + 0xa4, 1.)
    hook = u.hook_add(UC_HOOK_CODE, stop_at_result, {MAIN + 0x39afcc, MAIN + 0x39b030})
    for flags in (0, 2, 4, 8):
        m.ww(settings, flags)
        m.wq(pad + 0x20, 0)
        for obj in (barrel, platform, counterweight):
            m.wf(obj + 0xa8, 0.)
        u.reg_write(UC_ARM64_REG_X25, cannon)
        u.reg_write(UC_ARM64_REG_X28, MAIN + 0xb1ae08)
        u.reg_write(UC_ARM64_REG_S8, f32(0.))
        for frame in range(80):
            u.reg_write(UC_ARM64_REG_S11, f32(8.))
            u.reg_write(UC_ARM64_REG_S14, f32(3.))
            u.reg_write(UC_ARM64_REG_S15, f32(160.))
            u.reg_write(UC_ARM64_REG_W22, f32(1.))
            u.reg_write(UC_ARM64_REG_W24, f32(1.))
            u.emu_start(MAIN + 0x39ac50, MAIN + 0x39ac68, count=30)
            u.emu_start(MAIN + 0x39ae98, MAIN + 0x39af24, count=150)
            u.emu_start(MAIN + 0x39af28, 0, count=300)
            dest = u.reg_read(UC_ARM64_REG_PC)
            assert dest in {MAIN + 0x39afcc, MAIN + 0x39b030}
            if dest == MAIN + 0x39b030:
                # Disable the breakpoint at the clamp block's entrance.
                u.hook_del(hook)
                u.emu_start(dest, MAIN + 0x39b05c, count=50)
                hook = u.hook_add(UC_HOOK_CODE, stop_at_result, {MAIN + 0x39afcc, MAIN + 0x39b030})
                break
        assert (dest == MAIN + 0x39b030) == bool(flags & 2)
        height = m.rf(barrel + 0xa8)
        assert height == (480. if flags & 2 else 240.), (flags, height)
    u.hook_del(hook)
    print('PASS cannon reaches and clamps to the final height with only Scene QTE enabled')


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


def check_statue_run(package, module):
    m = M(package, module)
    u = m.uc
    sp = u.reg_read(UC_ARM64_REG_SP)
    event, pad, motion = P + 0x4000, P + 0x2000, P + 0x6000
    settings = MAIN + MODDELTA + m.sym['crm_settings_word']
    m.wq(MAIN + 0x126a8e0, event)
    m.wq(MAIN + 0xb25da8, pad)
    m.wq(MAIN + 0xb25d78, MAIN + 0xb1ae08)
    m.wq(MAIN + 0xb25d88, MAIN + 0x113b398)
    m.wq(G + 0x50, motion)
    m.ww(P + 0x300, 30)
    m.ww(motion, 30)
    for tier in range(5):
        m.wq(sp + 0x10 + tier * 8, motion)

    # Run each retail caller through the pad read, timer, score and speed tier.
    # Only motion playback on a tier change is stubbed.
    m.ww(MAIN + 0x2b7080, 0xd65f03c0)
    for start, end in ((0x3edc58, 0x3edc9c), (0x3eecd0, 0x3eed14)):
        for deltas in ((0.25,), (0.5,), (1.,), (2.,), (0.25, 1.5, 0.5, 0.75)):
            m.w(event + 0x1b8, bytes(20))
            m.w(G + 0x500c, bytes([10]))  # shortest retail timeout
            m.ww(settings, 2)
            elapsed = 0.
            for frame in range(240):
                dt = deltas[frame % len(deltas)]
                m.wf(G + 0xa4, dt)
                # A genuine press during assistance must not throw away time.
                manual = len(deltas) > 1 and frame % 9 == 0
                m.wq(pad + 0x20, 0x80000 if manual else 0)
                u.reg_write(UC_ARM64_REG_X8, G)
                u.emu_start(MAIN + start, MAIN + end, count=160)
                assert u.reg_read(UC_ARM64_REG_PC) == MAIN + end
                assert u.reg_read(UC_ARM64_REG_SP) == sp
                score, _, tier, timer, previous = struct.unpack('<IIIff', u.mem_read(event + 0x1b8, 20))
                assert tier == min(int(elapsed), 49) // 10
                elapsed += dt
                expected = (min(int(elapsed), 49), elapsed % 1, 0.)
                assert (score, timer, previous) == expected, (hex(start), dt, frame, score, timer)

        # Other assists alone leave a fractional manual press and reset retail.
        for flags in (0, 4, 8, 12):
            m.ww(settings, flags)
            m.w(event + 0x1b8, bytes(20))
            m.wf(G + 0xa4, 0.75)
            for press, expected in ((False, (0, .75, 0.)), (True, (1, 0., 0.)), (False, (1, .75, 0.))):
                m.wq(pad + 0x20, 0x80000 if press else 0)
                u.reg_write(UC_ARM64_REG_X8, G)
                u.emu_start(MAIN + start, MAIN + end, count=160)
                assert u.reg_read(UC_ARM64_REG_PC) == MAIN + end
                score, _, _, timer, prior = struct.unpack('<IIIff', u.mem_read(event + 0x1b8, 20))
                assert (score, timer, prior) == expected
    print('PASS both statue chases reach retail top speed across fractional and whole ticks, manual resets preserved')


def check_grab_readers(package):
    # The remaining direct reader is El Gigante's animation blend weight.
    # It scales the count to 0..255 and never decides whether the player escapes.
    from patchdiff import TEXT_END, apply, flat
    def readers(game):
        return {pc * 4 for pc, (insn,) in enumerate(struct.iter_unpack('<I', game[:TEXT_END['main']]))
                if insn == (0x94000000 | ((0x337080 // 4 - pc) & 0x3ffffff))}
    callers = readers(flat('main'))
    assert readers(apply('main', package)) == callers
    for kind, name, fields in event_sites():
        if kind not in ('escape', 'select_escape'):
            continue
        decision = int(fields[0], 0)
        previous = max(pc for pc in callers if pc < decision)
        assert decision - previous <= 48, name
        callers.remove(previous)
    assert callers == {0x102c00}, sorted(map(hex, callers))
    print('PASS 22 native struggle decisions and one animation-only reader accounted for')


if __name__ == '__main__':
    check_statue_run(Path(sys.argv[1]), Path(sys.argv[2]))
    check_grab_readers(Path(sys.argv[1]))
    for role in ROLES:
        main(*role)
    print('PASS all nine playable contexts')
