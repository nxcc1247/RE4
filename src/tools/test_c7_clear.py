"""C7 tests from the real clear sites.

Covers: exact B decode/target, LR preserved, full FP/flags context, pending
one-shot restore, original clear on miss/release, non-clear sites creating no
token, and same-held-session no reseed.
"""
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_c6_special as C6
from test_c6_special import M, MAIN, MODDELTA, P, G, RIFLE, GRENADE, check

AIM = MAIN + 0x1265A08
AIM2 = MAIN + 0x12661C4
GRENADE_CLEAR, RIFLE_CLEAR = 0x31BFE4, 0x33449C
GRENADE_RESUME, RIFLE_RESUME = 0x31BFEC, 0x3344A4
LR_SENTINEL = 0xDEADBEEF


def run(m, start, stop):
    u = m.uc
    const = __import__('unicorn.arm64_const', fromlist=['x'])
    for i in range(0, 30):
        u.reg_write(getattr(const, f'UC_ARM64_REG_X{i}'), 0x11110000 + i)
    u.reg_write(C6.UC_ARM64_REG_X21, AIM)
    u.reg_write(C6.UC_ARM64_REG_X22, AIM)
    u.reg_write(C6.UC_ARM64_REG_X30, LR_SENTINEL)
    q0 = (0x13579BDF2468ACE0 << 64) | 0x0123456789ABCDEF
    q16 = (0xFEDCBA9876543210 << 64) | 0x0F1E2D3C4B5A6978
    q31 = (0x8877665544332211 << 64) | 0x99AABBCCDDEEFF00
    u.reg_write(C6.UC_ARM64_REG_Q0, q0)
    u.reg_write(C6.UC_ARM64_REG_Q16, q16)
    u.reg_write(C6.UC_ARM64_REG_Q31, q31)
    u.reg_write(C6.UC_ARM64_REG_NZCV, 0xA0000000)
    u.reg_write(C6.UC_ARM64_REG_FPSR, 0x08000000)
    u.reg_write(C6.UC_ARM64_REG_FPCR, 0x00400000)
    want_nzcv = u.reg_read(C6.UC_ARM64_REG_NZCV)
    want_fpsr = u.reg_read(C6.UC_ARM64_REG_FPSR)
    want_fpcr = u.reg_read(C6.UC_ARM64_REG_FPCR)
    u.emu_start(MAIN + start, MAIN + stop, count=20000)
    assert u.reg_read(C6.UC_ARM64_REG_PC) == MAIN + stop, hex(u.reg_read(C6.UC_ARM64_REG_PC))
    assert u.reg_read(C6.UC_ARM64_REG_SP) == C6.STACK + 0x80000
    assert u.reg_read(C6.UC_ARM64_REG_X30) == LR_SENTINEL, 'LR changed'
    for i in list(range(0, 16)) + list(range(18, 30)):
        if i in (21, 22):
            continue
        got = u.reg_read(getattr(const, f'UC_ARM64_REG_X{i}'))
        assert got == 0x11110000 + i, f'x{i} changed: {got:#x}'
    assert u.reg_read(C6.UC_ARM64_REG_X21) == AIM
    assert u.reg_read(C6.UC_ARM64_REG_X22) == AIM
    assert u.reg_read(C6.UC_ARM64_REG_X20) == 0x11110014
    assert u.reg_read(C6.UC_ARM64_REG_Q0) == q0
    assert u.reg_read(C6.UC_ARM64_REG_Q16) == q16
    assert u.reg_read(C6.UC_ARM64_REG_Q31) == q31
    assert u.reg_read(C6.UC_ARM64_REG_NZCV) == want_nzcv
    assert u.reg_read(C6.UC_ARM64_REG_FPSR) == want_fpsr
    assert u.reg_read(C6.UC_ARM64_REG_FPCR) == want_fpcr


def seed(m, site):
    m.call(site)
    assert m.uc.reg_read(C6.UC_ARM64_REG_X0) == 0xBEEF


def main():
    base = Path(sys.argv[1]).resolve()
    module = Path(sys.argv[2]).resolve()
    if '--negative' in sys.argv[3:]:
        C6.FAILS.clear()
        C6.check('controlled negative sample', False)
        return 1 if C6.FAILS else 0
    m = M(base, module)

    # Exact opcode: middle-of-function hooks are B, never BL.
    for site, name in ((GRENADE_CLEAR, 'crm_c7_clear_grenade'),
                       (RIFLE_CLEAR, 'crm_c7_clear_rifle')):
        w = struct.unpack_from('<I', m.uc.mem_read(MAIN + site, 4))[0]
        imm = w & 0x3FFFFFF
        if imm & 0x2000000:
            imm -= 0x4000000
        want = MAIN + MODDELTA + m.sym[name]
        check(f'{site:#x} is B to {name}', (w & 0xFC000000) == 0x14000000 and
              MAIN + site + imm * 4 == want, hex(w))

    # Matched grenade: seed then clear restores AIM_VERT/+4, native +8 remains zero.
    # Read the actual seed so the same test covers C7 (view pitch) and C8 (the
    # target-torso control angle normalized by 2/pi).
    m = M(base, module); seed(m, 0x31BFD4)
    seed_pitch = m.rf(AIM)
    check('grenade seed is finite/nonzero', seed_pitch == seed_pitch and abs(seed_pitch) > 1e-4)
    m.wf(AIM, 0.3); m.wf(AIM + 4, 0.3); m.wf(AIM + 8, 0.7)
    run(m, GRENADE_CLEAR, GRENADE_RESUME)
    check('grenade pending restore', abs(m.rf(AIM) - seed_pitch) < 2e-4 and
          abs(m.rf(AIM + 4) - seed_pitch) < 2e-4, str(m.rf(AIM)))
    check('grenade +8 native clear preserved', m.rf(AIM + 8) == 0.0)

    # Matched rifle.
    m = M(base, module); m.wq(MAIN + 0x1265A28, MAIN + RIFLE)
    seed(m, 0x33448C)
    seed_pitch = m.rf(AIM)
    check('rifle seed is finite/nonzero', seed_pitch == seed_pitch and abs(seed_pitch) > 1e-4)
    m.wf(AIM, 0.3); m.wf(AIM + 4, 0.3); m.wf(AIM + 8, 0.7)
    run(m, RIFLE_CLEAR, RIFLE_RESUME)
    check('rifle pending restore', abs(m.rf(AIM) - seed_pitch) < 2e-4 and
          abs(m.rf(AIM + 4) - seed_pitch) < 2e-4, str(m.rf(AIM)))
    check('rifle +8 native clear preserved', m.rf(AIM + 8) == 0.0)

    # No token: both sites execute the original clear.
    for site, resume in ((GRENADE_CLEAR, GRENADE_RESUME), (RIFLE_CLEAR, RIFLE_RESUME)):
        m = M(base, module)
        m.wf(AIM, 0.3); m.wf(AIM + 4, 0.4); m.wf(AIM + 8, 0.7)
        run(m, site, resume)
        check(f'{site:#x} no-pending original clear', m.rf(AIM) == 0.0 and m.rf(AIM + 4) == 0.0)

    # Released/incorrect owner clears the old token and executes native clear.
    for label, change in (
        ('release', lambda x: x.wq(MAIN + 0x124EC50, 0)),
        ('owner', lambda x: x.wq(MAIN + 0x113B398, P + 8)),
        ('controller', lambda x: x.wq(MAIN + 0x1265A28, MAIN + GRENADE)),
    ):
        m = M(base, module); m.wq(MAIN + 0x1265A28, MAIN + RIFLE)
        seed(m, 0x33448C)
        change(m)
        m.wf(AIM, 0.3); m.wf(AIM + 4, 0.4); m.wf(AIM + 8, 0.7)
        run(m, RIFLE_CLEAR, RIFLE_RESUME)
        check(f'{label} miss original clear', m.rf(AIM) == 0.0 and m.rf(AIM + 4) == 0.0)

    # A non-clear rifle site must not create a stale token.
    m = M(base, module); m.wq(MAIN + 0x1265A28, MAIN + RIFLE)
    seed(m, 0x3336FC)
    m.wf(AIM, 0.25); m.wf(AIM + 4, 0.25); m.wf(AIM + 8, 0.7)
    run(m, RIFLE_CLEAR, RIFLE_RESUME)
    check('non-clear site creates no stale token', m.rf(AIM) == 0.0 and m.rf(AIM + 4) == 0.0)

    # Same held session: after clear, armed stays set; another callsite does not
    # reseed the camera/view. The token stays absent, so a later clear is native.
    m = M(base, module); seed(m, 0x31BFD4)
    run(m, GRENADE_CLEAR, GRENADE_RESUME)
    m.wf(AIM, 0.25); m.wf(AIM + 4, 0.25); m.wf(AIM + 8, 0.7)
    m.call(0x31BFD4)  # armed -> no new gz seed
    run(m, GRENADE_CLEAR, GRENADE_RESUME)
    check('same held session no reseed', m.rf(AIM) == 0.0 and m.rf(AIM + 4) == 0.0)

    print('RESULT', 'FAIL ' + str(C6.FAILS) if C6.FAILS else 'ALL PASS')
    return 1 if C6.FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
