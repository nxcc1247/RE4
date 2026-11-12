"""v1.1: make the authored gyro chain switchable at runtime instead of NoGyro-disabled.

The published P4R18 package always runs tools/nogyro.py, which NOPs the authored cave's
sampler call (main+0x655D6C `blr x8`) and rewrites both gate entries
(main+0x655E70, main+0x655E88) to `mov w16,wzr; br x17`. That is a build-time off switch:
gyro can never come back at runtime and the gates no longer read the authored state.

This tool keeps the authored cave byte-identical except for two call sites:

  main 0x655D6C  blr x8            ->  bl <subsdk1::crm_gyro_poll>
  main 0x15818   adrp x24, <page>   ->  bl <subsdk1::crm_gyro_scope>

`crm_gyro_poll` (module/src/gyro_poll.S) is a call-boundary stub:
  * crm_settings_word bit0 = 1 (default): forward x0/w1/s0 and x8 to the sampler unchanged;
  * bit0 = 0: OFF still always runs the sampler, then clears only the yaw/pitch outputs
    (main+0xB2C780, +0xB2C784 rate words and +0xB2C794 active) via the SDK output path.
    The active +0x14 and sample identity +0x18 outputs are preserved, so sample identity
    stays intact. Both authored gates then add nothing while the rest of the authored
    state stays intact.

`crm_gyro_scope` (subsdk1 hidden symbol) replaces an ADRP x24 whose original target page is
0x1132000, verified by exact AArch64 decoding or the expected word.

Both gates and every other instruction of the authored gyro code stay untouched, so the
C9 scope/display handoff and the right-stick path are unaffected by this patch.

src main is modified only at these two 4-byte instructions, and verification compares the
exact whole flat image plus all non-main payloads.

Usage: patch_gyro_poll.py <src package dir> <out package dir> <subsdk1.elf> [--check]
"""
import hashlib
import json
import shutil
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import crm_build as cb
import patchdiff as pd

MOD_DELTA = 0x23B8000       # subsdk1 load delta from main, as in patch_special_pose.py
POLL_SITE = 0x655D6C        # authored cave: blr x8 (SDK sampler call)
BLR_X8 = 0xD63F0100
GYRO_STATE = 0xB2C780

SCOPE_SITE = 0x15818        # authored: adrp x24 targeting page 0x1132000
SCOPE_PAGE = 0x1132000
# adrp x24, 0x1132000 at va 0x15818: immhi=0x1132-0x1000>>12? decode below; expected word:
# pages differ: target page 0x1132000, pc page 0x15000 -> delta = (0x1132000-0x15000)>>12
_SCOPE_EXPECTED = None


def _adrp_rd_imm(word):
    """Exact AArch64 ADRP decode. Returns (rd, imm) where imm is the page delta (bytes)."""
    if (word & 0x9F000000) != 0x90000000:
        return None
    rd = word & 0x1F
    immlo = (word >> 29) & 0x3
    immhi = (word >> 5) & 0x7FFFF
    imm = ((immhi << 2) | immlo) << 12
    if imm & (1 << 32):
        imm -= 1 << 33
    return rd, imm


def _expected_scope_word():
    global _SCOPE_EXPECTED
    if _SCOPE_EXPECTED is None:
        pc_page = SCOPE_SITE & ~0xFFF
        delta = SCOPE_PAGE - pc_page
        assert delta % 0x1000 == 0
        p = (delta >> 12) & ((1 << 21) - 1)
        immlo = p & 0x3
        immhi = (p >> 2) & 0x7FFFF
        _SCOPE_EXPECTED = 0x90000018 | (immlo << 29) | (immhi << 5)
    return _SCOPE_EXPECTED


def symbol(elf, name):
    b = Path(elf).read_bytes()
    shoff, = struct.unpack_from('<Q', b, 0x28)
    es, n = struct.unpack_from('<HH', b, 0x3A)
    secs = [struct.unpack_from('<IIQQQQIIQQ', b, shoff + i * es) for i in range(n)]
    for s in secs:
        if s[1] == 2:
            st = secs[s[6]]
            for k in range(s[5] // 24):
                nn, _, _, _, v, _ = struct.unpack_from('<IBBHQQ', b, s[4] + k * 24)
                nm = b[st[4] + nn:b.index(b'\0', st[4] + nn)].decode()
                if nm == name:
                    return v
    raise SystemExit(f'{name} missing from {elf}')


def _bl(site, target):
    delta = target - site
    assert delta % 4 == 0 and -(1 << 27) <= delta < (1 << 27), hex(delta)
    return 0x94000000 | ((delta >> 2) & 0x3FFFFFF)


def _check_scope_word(image, where):
    have = struct.unpack_from('<I', image, SCOPE_SITE)[0]
    exp = _expected_scope_word()
    dec = _adrp_rd_imm(have)
    assert dec is not None, f'{SCOPE_SITE:#x}: not adrp: {have:#010x}'
    rd, imm = dec
    assert rd == 24, f'{SCOPE_SITE:#x}: adrp rd=x{rd}, want x24'
    target_page = (SCOPE_SITE & ~0xFFF) + imm
    assert target_page == SCOPE_PAGE, f'{SCOPE_SITE:#x}: adrp page {target_page:#x} != {SCOPE_PAGE:#x}'
    assert have == exp, f'{SCOPE_SITE:#x}: {have:#010x} != expected {exp:#010x} ({where})'


def main():
    src, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    elf = Path(sys.argv[3]).resolve()
    check = '--check' in sys.argv[4:]
    poll_target = MOD_DELTA + symbol(elf, 'crm_gyro_poll')
    scope_target = MOD_DELTA + symbol(elf, 'crm_gyro_scope')
    new_poll = _bl(POLL_SITE, poll_target)
    new_scope = _bl(SCOPE_SITE, scope_target)
    if check:
        # Verify the produced package, not the input: out must be src plus these two calls.
        src_image = bytearray(pd.apply('main', src))
        image = bytearray(pd.apply('main', out))
        # Patched main must equal source main with exactly those 4-byte differences.
        expected = bytearray(src_image)
        struct.pack_into('<I', expected, POLL_SITE, new_poll)
        struct.pack_into('<I', expected, SCOPE_SITE, new_scope)
        assert image == expected, 'patched main differs from source main beyond the two BL sites'
        have = struct.unpack_from('<I', image, POLL_SITE)[0]
        assert have == new_poll, f'{POLL_SITE:#x}: {have:#010x} != {new_poll:#010x}'
        have = struct.unpack_from('<I', image, SCOPE_SITE)[0]
        assert have == new_scope, f'{SCOPE_SITE:#x}: {have:#010x} != {new_scope:#010x}'
        for gate in (0x655E70, 0x655E88):
            w0, w1 = (struct.unpack_from('<I', image, gate + 4 * i)[0] for i in range(2))
            assert (w0 & 0x9F00001F) == 0x90000010, f'{gate:#x}: not adrp x16: {w0:#010x}'
            assert w1 == 0xB9479610, f'{gate:#x}: gate no longer reads 0xB2C794: {w1:#010x}'
        # Output package module and non-main IPS bytes must match source (relevant files).
        for name, other_stem in pd.MODULES.items():
            src_ips = src / f'{other_stem}.ips'
            out_ips = out / f'{other_stem}.ips'
            if name == 'main':
                continue
            if src_ips.exists() or out_ips.exists():
                assert out_ips.exists() and src_ips.exists(), f'{other_stem}.ips presence mismatch'
                assert out_ips.read_bytes() == src_ips.read_bytes(), f'{other_stem}.ips differs'
        print(json.dumps({'patches': [
            {'site': hex(POLL_SITE), 'word': hex(new_poll), 'target': hex(poll_target),
             'symbol': 'crm_gyro_poll'},
            {'site': hex(SCOPE_SITE), 'word': hex(new_scope), 'target': hex(scope_target),
             'symbol': 'crm_gyro_scope'}],
            'gates': 'authored', 'main': 'two-bl'}, indent=2))
        return
    image = bytearray(pd.apply('main', src))
    have = struct.unpack_from('<I', image, POLL_SITE)[0]
    assert have == BLR_X8, f'{POLL_SITE:#x}: expected blr x8, have {have:#010x}'
    # The authored gates must still read the authored state (main+0xB2C794); a NoGyro build
    # would carry mov w16,wzr; br x17 here, so this also rejects stacking on top of it.
    for gate in (0x655E70, 0x655E88):
        w0, w1 = (struct.unpack_from('<I', image, gate + 4 * i)[0] for i in range(2))
        assert (w0 & 0x9F00001F) == 0x90000010, f'{gate:#x}: not adrp x16: {w0:#010x}'
        assert w1 == 0xB9479610, f'{gate:#x}: gate no longer reads 0xB2C794: {w1:#010x}'
    _check_scope_word(image, 'input')
    struct.pack_into('<I', image, POLL_SITE, new_poll)
    struct.pack_into('<I', image, SCOPE_SITE, new_scope)

    orig = pd.flat('main')
    recs = []
    for s, e in pd.diff_ranges(orig, image, gap=0):
        while s < e:
            n = min(e - s, 0xFFFF)
            recs.append((s + 0x100, bytes(image[s:s + n])))
            s += n
    stem = pd.MODULES['main']
    out.mkdir(parents=True, exist_ok=True)
    cb.write_ips(out / f'{stem}.ips', recs)
    assert pd.apply('main', out) == image, 'IPS round trip failed'
    for f in src.iterdir():
        if f.is_file() and f.name != f'{stem}.ips' and not f.name.endswith('.json'):
            shutil.copy2(f, out / f.name)
    doc = {'patches': [
               {'site': hex(POLL_SITE), 'was': hex(BLR_X8), 'now': hex(new_poll),
                'target': hex(poll_target), 'symbol': 'crm_gyro_poll'},
               {'site': hex(SCOPE_SITE), 'was': hex(_expected_scope_word()),
                'now': hex(new_scope), 'target': hex(scope_target),
                'symbol': 'crm_gyro_scope'}],
           'settings_word_symbol': 'crm_settings_word',
           'gyro_state': hex(GYRO_STATE),
           'default': 'on',
           'sha256': hashlib.sha256((out / f'{stem}.ips').read_bytes()).hexdigest()}
    (out / 'gyro-poll.json').write_text(json.dumps(doc, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(doc, indent=2))


if __name__ == '__main__':
    main()
