"""Test re4_inv_locate.py against a synthetic image at the real 1.0.2 layout.

No game data is involved: every function and table below is invented here, then
assembled with Zig. The real game may look different, so a pass shows the script
works, not that it will find the inventory on the first try.
"""
import os, random, re, struct, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'inv-locate'))
import crm_build as cb
import re4_inv_locate as loc
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

SCRIPT = HERE.parent / 'inv-locate' / 're4_inv_locate.py'
L = loc.LAYOUT
SIZE = L['data'][0] + L['data'][1]
G_MGR = 0x113E7A0
G_OTHER = 0x113F010
G_ITEM = 0x1140000
PIECES = 0xAF0000
SLOT_ITEM, SLOT_KEYS, SLOT_PIECES = 0xB25F60, 0xB25E00, 0xB25F70
PIECE_ROWS = [(3, 5, 2), (0x38, 1, 3), (0x43, 2, 2), (0x97, 2, 6), (0x2E, 9, 1), (0x34, 7, 3), (8, 1, 1)]
RO_STR, RO_INFO, RO_PIECE, RO_GRID, RO_SYM, RO_STRTAB, RO_EH = 0xA20000, 0xA30000, 0xA40000, 0xA50000, 0xA60000, 0xA61000, 0xA62000
DYN, RELA, JMPREL, VT, GOT = 0xAE3000, 0xAE3800, 0xAE3C00, 0xAE4000, 0xB24D00
fails = []


def check(name, ok, extra=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  {extra}' if not ok and extra else ''))
    if not ok:
        fails.append(name)


FUNCS = {
    0x299110: '''
        mov x8, x0
        ldrh w9, [x8]
    loop_a:
        ldrb w10, [x8, #4]
        add x8, x8, #0xe
        cbnz w10, loop_a
        ret''',
    0x298B40: 'mov w0, #1\nret',
    0x2970D0: f'''
        stp x29, x30, [sp, #-0x10]!
        adrp x8, {G_OTHER & ~0xFFF:#x}
        ldr x0, [x8, #{G_OTHER & 0xFFF:#x}]
        bl 0x2a1000
        ldp x29, x30, [sp], #0x10
        ret''',
    0x293C90: 'mov w0, #3\nret',
    0x2A1000: 'mov w0, #4\nret',
    0x300000: f'''
        stp x29, x30, [sp, #-0x20]!
        str x19, [sp, #0x10]
        adrp x8, {G_MGR & ~0xFFF:#x}
        ldr x0, [x8, #{G_MGR & 0xFFF:#x}]
        mov w1, #5
        bl 0x299110
        adrp x8, {G_MGR & ~0xFFF:#x}
        ldr x19, [x8, #{G_MGR & 0xFFF:#x}]
        bl 0x2A1000
        mov x0, x19
        bl 0x298b40
        mov x0, x19
        bl 0x2a1000
        ldr x19, [sp, #0x10]
        ldp x29, x30, [sp], #0x20
        ret''',
    0x2B0000: '''
        ldrh w9, [x8]
        ldrb w10, [x8, #4]
        ldrb w11, [x8, #5]
        strb w1, [x8, #0xa]
        strb w2, [x8, #0xb]
        strb w3, [x8, #0xc]
        add x8, x8, #0xe
        ret''',
    0x2B1000: '''
        ldrsb w1, [x8, #0xa]
        ldrsb w2, [x8, #0xb]
        ldrsb w3, [x8, #0xc]
        ldrh w9, [x8, #2]
        ret''',
    0x2B2000: 'ldrh w1, [x8, #0xa]\nldrb w2, [x8, #0xd]\nret',
    0x2B3000: 'ldrb w1, [x8, #0xa]\nldrb w2, [x9, #0xb]\nldrb w3, [x10, #0xc]\nret',  # different bases: no match
    0x2B4000: 'ldrb w1, [sp, #0xa]\nldrb w2, [sp, #0xb]\nldrb w3, [sp, #0xc]\nret',  # stack: no match
    0x2C0000: 'mov w0, #6\nnop\nret',  # reached only through eh_frame_hdr
    0x2D0000: '''
        sub w8, w0, #0x7c
        cmp w8, #3
        b.hi out_d
        mov w9, #0x7d
        cmp w0, #0x7e
    out_d:
        ret''',
    0x2E0000: '''
        stp x29, x30, [sp, #-0x10]!
        adrp x8, 0x124e000
        ldr x8, [x8, #0xc58]
        tst x8, #0x300000
        b.ne go_e
        tst x8, #0xc00000
        tbnz x8, #21, go_e
        tbnz x8, #20, go_e
    go_e:
        bl 0x2b0000
        ldp x29, x30, [sp], #0x10
        ret''',
    0x2E8000: 'tbnz w0, #22, end_f\ntbz w0, #23, end_f\nend_f:\nret',
    0x2F0000: 'mov w8, #15\ncmp w0, #10\nmov w9, #12\ncmp w1, #11\nmov w2, #0x79\nret',
    0x2F8000: f'''
        stp x29, x30, [sp, #-0x10]!
        adrp x0, {RO_STR:#x}
        add x0, x0, #0x10
        bl 0x653c60
        ldp x29, x30, [sp], #0x10
        ret''',
    0x2F9000: f'''
        adrp x8, {RO_INFO:#x}
        add x8, x8, #0
        ldr x0, [x8]
        ret''',
    0x2FA000: f'''
        adrp x8, {RO_PIECE:#x}
        ldp x0, x1, [x8]
        adrp x9, {RO_GRID:#x}
        add x9, x9, #0
        ret''',
    0x2E8EE0: f'''
        adrp x0, {SLOT_ITEM & ~0xFFF:#x}
        ldr x0, [x0, #{SLOT_ITEM & 0xFFF:#x}]
        b 0x299110''',
    0x2E9000: f'''
        adrp x8, {SLOT_KEYS & ~0xFFF:#x}
        ldr x8, [x8, #{SLOT_KEYS & 0xFFF:#x}]
        ldr x9, [x8, #0x20]
        tbnz x9, #31, k_end
        tbnz x9, #17, k_end
        tbnz x9, #30, k_end
        tst x9, #0x100000
    k_end:
        ret''',
    0x2B8000: f'''
        adrp x8, {SLOT_PIECES & ~0xFFF:#x}
        ldr x8, [x8, #{SLOT_PIECES & 0xFFF:#x}]
        ldrh w9, [x8]
        ret''',
    0x2BA000: 'ldrb w0, [x1]\nret',
    0x2BC000: 'mov w0, #1\nret',
    0x2B9000: '''
        stp x29, x30, [sp, #-0x10]!
        mov w1, #10
        mov w2, #6
        mov w3, #0x79
        bl 0x2bc000
        mov w1, #15
        bl 0x2b8000
        bl 0x2ba000
        ldp x29, x30, [sp], #0x10
        ret''',
    0x2BB000: 'stp x29, x30, [sp, #-0x10]!\nbl 0x2b9000\nldp x29, x30, [sp], #0x10\nret',
    0x2BD000: 'stp x29, x30, [sp, #-0x10]!\nbl 0x2bb000\nldp x29, x30, [sp], #0x10\nret',
    0x2D8000: 'nop\n' * 64 + 'ret',
    0x2D9000: 'nop\n' * 64 + 'ret',
    0x2DA000: 'adrp x0, 0x2d9000\nadd x0, x0, #0\nret',
    0x653C60: f'''
        adrp x16, {GOT & ~0xFFF:#x}
        ldr x17, [x16, #{GOT & 0xFFF:#x}]
        add x16, x16, #{GOT & 0xFFF:#x}
        br x17''',
}


def build_flat():
    flat = bytearray(SIZE)
    def put(addr, data):
        flat[addr:addr + len(data)] = data
    for addr, src in FUNCS.items():
        put(addr, cb.assemble([src], addr)[0])
    # Real instruction mix from the mod's own source, to check global tracking.
    shared = (HERE.parent / 'src-r3' / 'shared-main.S').read_text(encoding='utf-8')
    put(0x2A8000, cb.assemble([shared], 0x2A8000)[0])
    FUNCS_EXTRA = 0x2A8000
    # MOD0 and module metadata
    put(0, struct.pack('<II', 0x14000040, 8))
    ehlen = 12 + 8
    put(8, b'MOD0' + struct.pack('<6i', DYN - 8, 0xB2D000 - 8, 0x1CBF000 - 8, RO_EH - 8, RO_EH + ehlen - 8, 0xB2D000 - 8))
    put(RO_EH, bytes([1, 0x1B, 0x03, 0x3B]) + struct.pack('<iI', 0, 1) + struct.pack('<ii', 0x2C0000 - RO_EH, 0))
    names = b'\0memcpy\0'
    put(RO_STRTAB, names)
    put(RO_SYM + 24, struct.pack('<IBBHQQ', 1, 0x12, 0, 0, 0, 0))
    dyn = [(7, RELA), (8, 5 * 24), (9, 24), (6, RO_SYM), (5, RO_STRTAB), (23, JMPREL), (2, 24), (0, 0)]
    put(DYN, b''.join(struct.pack('<QQ', *d) for d in dyn))
    relative = ((VT, 0x2A1000), (VT + 8, RO_STR + 0x10), (SLOT_ITEM, G_ITEM), (SLOT_KEYS, 0x124EC38), (SLOT_PIECES, PIECES))
    put(RELA, b''.join(struct.pack('<QQq', d, 0x403, a) for d, a in relative))
    put(JMPREL, struct.pack('<QQq', GOT, (1 << 32) | 0x402, 0))
    # Strings and tables
    put(RO_STR + 0x10, b'ss_pzzl.dat\0')
    put(RO_STR + 0x20, b'attache_case_test\0')
    put(RO_STR + 0x40, b'unrelated text\0')
    rnd = random.Random(4)
    put(RO_INFO, b''.join(struct.pack('<HBBH', i, rnd.randint(1, 14), 1, rnd.randint(1, 99)) for i in range(0x110)))
    put(RO_INFO + 0x110 * 6, b'\xff' * 16)
    put(RO_PIECE, b''.join(struct.pack('<HBBI', i * 2, rnd.randint(1, 6), rnd.randint(1, 8), 0) for i in range(100)))
    put(RO_PIECE + 800, b'\xff' * 16)
    put(RO_GRID, bytes([10, 6, 11, 7, 12, 8, 15, 8]))
    for i, (item, w, h) in enumerate(PIECE_ROWS):
        row = struct.pack('<HHBBH', item, 0, w, h, 0) + struct.pack('<ff', (w - 1) / 2, (h - 1) / 2) + b'1' * (w * h)
        put(PIECES + i * 0x78, row)
    put(PIECES + len(PIECE_ROWS) * 0x78, struct.pack('<H', 0xFFFF))
    return bytes(flat), FUNCS_EXTRA


def lz4_literals(data):
    """Valid LZ4 block holding one literal run (no compression)."""
    n = len(data)
    out = bytearray()
    if n >= 15:
        out.append(0xF0)
        rest = n - 15
        while rest >= 255:
            out.append(255)
            rest -= 255
        out.append(rest)
    else:
        out.append(n << 4)
    return bytes(out + data)


def build_nso(flat):
    segs = [(flat[:L['text'][1]], L['text']), (flat[L['rodata'][0]:L['rodata'][0] + L['rodata'][1]], L['rodata']),
            (flat[L['data'][0]:L['data'][0] + L['data'][1]], L['data'])]
    header = bytearray(0x100)
    header[:4] = b'NSO0'
    struct.pack_into('<I', header, 0xC, 7)
    blobs, off = [], 0x100
    for i, (blob, (mo, ds)) in enumerate(segs):
        comp = lz4_literals(blob)
        struct.pack_into('<III', header, 0x10 + i * 0x10, off, mo, ds)
        struct.pack_into('<I', header, 0x60 + i * 4, len(comp))
        blobs.append(comp)
        off += len(comp)
    return bytes(header) + b''.join(blobs)


def run(*args, py=sys.executable):
    r = subprocess.run([py, '-I', str(SCRIPT), *args], capture_output=True, text=True, encoding='utf-8', errors='replace')
    return r.returncode, r.stdout + r.stderr


def section(text, number):
    m = re.search(r'={8} %d\. .*?(?=\n={8} |\Z)' % number, text, re.S)
    return m.group() if m else ''


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    flat, shared_at = build_flat()
    img = tmp / 'fixture_flat.bin'
    img.write_bytes(flat)
    before = cb.sha(flat)
    out = tmp / 'report.txt'

    code, log = run('auto', str(img), '-o', str(out))
    check('refuses an unknown input without --allow-unknown', code != 0 and not out.exists(), log)

    code, log = run('auto', str(img), '-o', str(out), '--allow-unknown')
    check('auto mode finishes', code == 0, log[-1500:])
    text = out.read_text(encoding='utf-8')
    check('input file untouched', cb.sha(img.read_bytes()) == before)
    check('only the report was written', sorted(p.name for p in tmp.iterdir()) == ['fixture_flat.bin', 'report.txt'])

    s = section(text, 1)
    check('strings: ss_pzzl.dat with its function', re.search(r"ss_pzzl\.dat' refs=1 fn_2f8000", s) is not None, s[:400])
    check('strings: attache string found, unrelated text dropped', 'attache_case_test' in s and 'unrelated' not in s)
    s = section(text, 2)
    check('anchors: caller and x0 global', 'fn_300000' in s and f'*{G_MGR:x}:1' in s, s[:400])
    check('anchors: global passed inside the anchor', f'its own calls: *{G_OTHER:x}:1' in s, s[:600])
    s = section(text, 3)
    # Two calls reach 2a1000; x0 is only known on the second, restored from x19 after a call.
    check('methods: x0 tracked through x19 across a call', f'*{G_MGR:x} votes=2' in s and re.search(r'fn_2a1000\s+calls=1', s) is not None, s[:500])
    s = section(text, 4)
    check('cItem: writer listed first', re.search(r'rows; writers of position fields first\nfn_2b0000 ', s) is not None, s[:500])
    check('cItem: writer fields and stride', re.search(r'fn_2b0000.*read=id,be,chr write=x,y,rot add0xE=1', s) is not None, s[:500])
    check('cItem: reader listed', re.search(r'fn_2b1000.*read=num,x,y,rot write= ', s) is not None)
    check('cItem: halfword xy read listed', re.search(r'fn_2b2000.*read=xy,onb', s) is not None)
    check('cItem: mixed base registers rejected', 'fn_2b3000' not in s)
    check('cItem: stack accesses rejected', 'fn_2b4000' not in s)
    s = section(text, 5)
    check('attache ids', re.search(r'fn_2d0000.*ids=7d,7e sub_0x7c=True', s) is not None, s[:300])
    s = section(text, 6)
    check('grid data', f'data {RO_GRID:x} pairs x,y elem=B' in s, s[:300])
    check('grid function', 'fn_2f0000' in s)
    check('pzlPlayer::init candidate ranks by board values', re.search(r'fn_2b9000\s+size=\S+\s+board_values=\[6, 10, 15\]', s) is not None, s[:600])
    s = section(text, 7)
    check('input masks', re.search(r'fn_2e0000.*masks=300000,c00000 tbz_bits=\[20, 21\]', s) is not None, s[:300])
    check('key block read through a GOT slot, with button bits', re.search(r'fn_2e9000.*keys=key_pressed bits=\[17, 20, 30, 31\]', s) is not None, s[:900])
    check('direct key global read', re.search(r'fn_2e0000.*keys=key_pressed', s) is not None)
    check('direction bits', re.search(r'fn_2e8000.*bits=\[22, 23\]', s) is not None)
    s = section(text, 8)
    check('id table stride 6', f'table {RO_INFO:x} stride=6 records=272 distinct=272 refs=2 fn_2f9000' in s, s[:500])
    check('id table stride 8', f'table {RO_PIECE:x} stride=8 records=100' in s, s[:500])
    s = section(text, 9)
    check('shape table', f'table {RO_PIECE + 2:x} stride=8 records=100' in s, s[:500])
    s = section(text, 10)
    check('piece table found through its rows', f'piece table base {PIECES:x} rows=7' in s and 'stride=120' in s, s[:500])
    check('piece table rows listed', 'id=0x97   2x6' in s and 'after the last row: id=0xffff' in s, s[:800])
    check('piece table user reached through GOT slot', 'functions addressing the table: fn_2b8000' in s, s[:900])
    check('piece table callers two levels', 'their callers: fn_2b9000' in s and 'callers of those: fn_2bb000' in s, s[:900])
    s = section(text, 11)
    check('unreferenced function listed', 'fn_2d8000' in s, s[:500])
    check('function whose address is taken is not listed', 'fn_2d9000' not in s, s[:500])
    check('called function is not listed', 'fn_2b9000' not in s)
    s = section(text, 2)
    check('ItemMgr slot resolved', f'ItemMgr slot {SLOT_ITEM:x} -> {G_ITEM:x}' in s, s[:300])
    check('x0 from a GOT slot on a tail call', f'&{G_ITEM:x}:1' in s, s[:400])
    s = section(text, 3)
    check('ItemMgr methods listed first', s.split('\n')[1].startswith(f'&{G_ITEM:x}'), s[:300])
    s = section(text, 12)
    check('dump: chain from piece table', '--- fn_2b8000' in s and '--- fn_2b9000' in s and '--- fn_2bb000' in s)
    check('dump: callee of the init candidate', '--- fn_2ba000' in s and 'callee of 2b9000' in s, s[:300])
    check('dump: GOT slot annotated', f'b25f70 -> {PIECES:x}' in s, s[:200])
    check('no section failed', 'SECTION FAILED' not in text, text[text.find('SECTION FAILED'):][:800])
    check('dump: writer present', '--- fn_2b0000' in s and 'writes cItem position fields' in s)
    check('dump: capstone text', 'strb w1, [x8, #0xa]' in s)
    check('dump: import label', 'import:memcpy' in s)
    check('dump: string annotation', "'ss_pzzl.dat'" in s)
    check('dump: global through x19', f'x0=*{G_MGR:x}' in s)
    check('report has no local paths', str(tmp) not in text)

    q = tmp / 'q.txt'
    code, log = run('q', str(img), f'dump 0x2c0004, 0x299110; callers 299110; ctx 0x298b40; refs 0x124ec50; this {G_MGR:#x}; '
                    f'hex {VT:#x} 0x20; vt {VT:#x} 3; ptrs 0x2a1000; imm 0x300000; imm 0xc; offs 0xa 1; str pzzl; callees 0x2b9000; users {PIECES:#x}; bogus; hex zz',
                    '-o', str(q), '--allow-unknown')
    assert q.exists(), log[-1500:]
    t = q.read_text(encoding='utf-8')
    check('q: dump finds an eh_frame-only function from a mid address', '--- fn_2c0000' in t and 'nop' in t, log[-500:])
    check('q: callers', re.search(r'300014 in fn_300000', t) is not None)
    check('q: ctx shows preceding instructions', 'ldr x19, [x8, #0x7a0]' in t)
    check('q: refs from the real mod source (crm_gate)', f'in fn_{shared_at:x}' in t and 'key_held' in t, t[:300])
    check('q: this', re.search(r'fn_2a1000\s+calls=1', t) is not None)
    check('q: hex marks relocated pointer', 'ptr fn_2a1000' in t)
    check('q: vt', f'{VT:x} fn_2a1000' in t and f'{VT + 8:x} {RO_STR + 0x10:x}' in t)
    check('q: ptrs', f'  {VT:x}' in t)
    check('q: imm logical', re.search(r"fn_2e0000.*'logical': 1", t) is not None)
    check('q: imm mov and cmp', re.search(r"fn_2f0000.*'mov': 1", t) is not None)
    check('q: offs', re.search(r"fn_2b0000.*'w1': 1", t) is not None)
    check('q: callees', 'fn_2bc000' in t and 'fn_2ba000' in t)
    check('q: users through GOT slot', re.search(r'users 0xaf0000\n\s+fn_2b8000', t) is not None, t[-900:])
    check('q: str', "ss_pzzl.dat" in t)
    check('q: bad input reported, no crash', 'unknown query' in t and 'bad query' in t)

    nc = tmp / 'nc.txt'
    code, log = run('auto', str(img), '-o', str(nc), '--allow-unknown', '--no-capstone')
    t = nc.read_text(encoding='utf-8')
    check('no capstone: falls back to .word and still finds things', code == 0 and '.word 0x' in t and 'fn_2b0000' in t, log[-300:])

    other = Path(os.environ['APPDATA']) / 'uv/python/cpython-3.12.14-windows-x86_64-none/python.exe'
    if other.exists():
        o = tmp / 'py312.txt'
        code, log = run('auto', str(img), '-o', str(o), '--allow-unknown', py=str(other))
        t = o.read_text(encoding='utf-8') if o.exists() else ''
        check('another Python without capstone: runs and says so', code == 0 and 'capstone not found' in t and 'fn_2b0000' in t, log[-400:])

    nso = tmp / 'fixture.nso'
    nso.write_bytes(build_nso(flat))
    nout = tmp / 'nso.txt'
    code, log = run('auto', str(nso), '-o', str(nout), '--allow-unknown')
    t = nout.read_text(encoding='utf-8')
    strip = lambda s: [x for x in s.splitlines() if not x.startswith(('input ', 'functions=', 'python '))]
    check('NSO input gives the same report as the flat image', code == 0 and strip(t) == strip(text), log[-400:])

    # LZ4 matches, including an overlapping copy
    check('lz4 matches', loc.lz4_block(bytes([0x31]) + b'abc' + struct.pack('<H', 3) + bytes([0x20]) + b'zz', 3 + 5 + 2) == b'abcabcabzz')

    # Bit-mask decoding against capstone
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    rnd = random.Random(9)
    tested = bad = 0
    for _ in range(40000):
        w = (rnd.getrandbits(1) << 31) | 0x12000000 | (rnd.getrandbits(1) << 22) | (rnd.getrandbits(12) << 10) | (1 << 5) | 2
        is64 = w >> 31
        if not is64 and (w >> 22) & 1:
            continue
        got = loc.bitmask_imm((w >> 22) & 1, (w >> 16) & 63, (w >> 10) & 63, is64)
        ins = list(md.disasm(struct.pack('<I', w), 0))
        if not ins:
            bad += got is not None
            continue
        tested += 1
        want = int(ins[0].op_str.split('#')[1], 0) & ((1 << 64) - 1 if is64 else (1 << 32) - 1)
        bad += got != want
    check(f'logical immediates match capstone ({tested} cases)', bad == 0 and tested > 5000, str(bad))

    # Worst-case speed: every text word is real code
    body = b''.join(cb.assemble([FUNCS[0x2B0000]], 0)[0] + cb.assemble([FUNCS[0x2E0000].replace('bl 0x2b0000', 'nop')], 0)[0] for _ in range(1))
    dense = bytearray(flat)
    n = L['text'][1] // len(body)
    dense[:n * len(body)] = body * n
    dense[0:8] = flat[0:8]
    dense[8:36] = flat[8:36]
    (tmp / 'dense.bin').write_bytes(dense)
    t0 = time.time()
    code, log = run('auto', str(tmp / 'dense.bin'), '-o', str(tmp / 'dense.txt'), '--allow-unknown')
    took = time.time() - t0
    size = (tmp / 'dense.txt').stat().st_size
    print(f'dense 6.6 MB of code: {took:.0f} s, report {size // 1024} KB')
    check('dense image finishes and stays bounded', code == 0 and took < 600 and size < 3_000_000, log[-500:])

print('\nRESULT', 'FAIL ' + str(fails) if fails else 'ALL PASS')
sys.exit(1 if fails else 0)
