"""Rebuild the CRM cave code without any game file, using Zig's LLVM assembler.

The caves are all-zero in the original modules, so the code bytes can be taken
straight from a released IPS. That gives a reference to check this toolchain
against: `baseline` must reproduce the code_sha256 values in the R3 manifest.

Usage:
  crm_build.py baseline <R3 dir> <src dir>
  crm_build.py build    <R3 dir> <src dir> <out dir>
"""
import hashlib, json, os, re, shutil, struct, subprocess, sys, tempfile
from pathlib import Path

MAIN, SDK, SUB, RTLD = 0x655850, 0x4E7960, 0x3418C8, 0x19A0
CAVES = {'main': (MAIN, 0x656000), 'sdk': (SDK, 0x4E8000),
         'subsdk0': (SUB, 0x342000), 'rtld': (RTLD, 0x2000)}
MAIN_FILES = ['shared-main.S', 'camera-p3.S', 'pitch-mainbridge.S', 'bridges-main.S', 'gyro-main.S', 'reload-main.S']
SDK_FILES = ['gyro-sdk.S', 'input-sdk.S', 'pitch-sdk.S', 'rtld-resolver-sdk.S']
SUB_FILES = ['aim-subsdk.S', 'moving-aim.S', 'follow-subsdk.S']
RTLD_FILES = ['orbit-rtld.S', 'layer-rtld.S', 'follow-rtld-bridge.S']

BRANCH = {'b', 'bl', 'cbz', 'cbnz', 'tbz', 'tbnz'}
sha = lambda b: hashlib.sha256(b).hexdigest()


def absolute(reg, offset, base):
    if 0 <= offset <= 0xFFFFFF and reg != base:
        return [f'add {reg}, {base}, #{offset >> 12}, lsl #12', f'add {reg}, {reg}, #{offset & 4095}']
    return [f'movz {reg}, #{offset & 65535}', f'movk {reg}, #{offset >> 16}, lsl #16', f'add {reg}, {base}, {reg}']


def encode_adrp(rd, pc, target):
    delta = ((target & ~0xFFF) - (pc & ~0xFFF)) >> 12
    assert -(1 << 20) <= delta < (1 << 20), hex(target)
    imm = delta & 0x1FFFFF
    return 0x90000000 | ((imm & 3) << 29) | ((imm >> 2) << 5) | rd


def to_int(token, aliases):
    token = token.strip().lstrip('#')
    if token in aliases:
        return aliases[token]
    if re.fullmatch(r'-?(0x[0-9a-fA-F]+|\d+)', token):
        return int(token, 0)
    return None


def preprocess(sources, origin, aliases):
    """Expand MAIN, record labels, turn absolute targets into PC-relative ones."""
    out, syms, pc = [f'.equ {k}, {v:#x}' for k, v in aliases.items()], dict(aliases), origin
    for source in sources:
        for raw in source.splitlines():
            line = raw.split('//', 1)[0].strip()
            if line.startswith('MAIN '):
                reg, off, base = [v.strip() for v in line[5:].split(',')]
                lines = absolute(reg, int(off, 0), base)
            else:
                lines = [line]
            for line in lines:
                if not line or line.startswith(('.text', '.global', '.p2align')):
                    continue
                if ':' in line:
                    label, line = line.split(':', 1)
                    assert label not in syms, label
                    syms[label] = pc
                    out.append(label + ':')
                    line = line.strip()
                    if not line:
                        continue
                assert not line.startswith('.') or line.startswith('.word '), line
                if line.startswith('.word '):
                    out.append(line)
                    pc += 4 * len(line[6:].split(','))
                    continue
                mnemonic = line.split()[0]
                ops = [o.strip() for o in line[len(mnemonic):].split(',')]
                if mnemonic == 'adrp':
                    target = to_int(ops[1], aliases)
                    assert target is not None, line
                    rd = int(ops[0][1:])
                    line = f'.word {encode_adrp(rd, pc, target):#x}'
                elif mnemonic in BRANCH or mnemonic.startswith('b.'):
                    target = to_int(ops[-1], aliases)
                    if target is not None:
                        delta = target - pc
                        ops[-1] = f'.{delta:+#x}' if delta else '.'
                        line = mnemonic + ' ' + ', '.join(ops)
                out.append(line)
                pc += 4
    return '\n'.join(out) + '\n', syms, pc


def elf_text(path):
    data = Path(path).read_bytes()
    shoff = struct.unpack_from('<Q', data, 0x28)[0]
    shentsize, shnum, shstrndx = struct.unpack_from('<HHH', data, 0x3A)
    sections = [struct.unpack_from('<IIQQQQIIQQ', data, shoff + i * shentsize) for i in range(shnum)]
    strtab = sections[shstrndx]
    name = lambda s: data[strtab[4] + s[0]:data.index(b'\0', strtab[4] + s[0])].decode()
    text = None
    for s in sections:
        if name(s) == '.text':
            text = data[s[4]:s[4] + s[5]]
        if name(s) == '.rela.text' and s[5]:
            raise RuntimeError(f'unresolved relocations: {s[5] // 24}')
    return text


def assemble(sources, origin, aliases=None):
    text, syms, pc = preprocess(sources, origin, aliases or {})
    zig = shutil.which('zig')
    assert zig, 'zig not on PATH'
    with tempfile.TemporaryDirectory() as tmp:
        src, obj = os.path.join(tmp, 'in.s'), os.path.join(tmp, 'in.o')
        Path(src).write_text(text, encoding='utf-8')
        r = subprocess.run([zig, 'cc', '-target', 'aarch64-linux-gnu', '-c', '-x', 'assembler', src, '-o', obj],
                           capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(r.stderr[:3000])
        code = elf_text(obj)
    assert len(code) == pc - origin, (len(code), pc - origin)
    return code, syms


def layout(src, extra_main=None):
    read = lambda names: [(src / n).read_text(encoding='utf-8') for n in names]
    # Appended last so that no R3 main symbol moves and every hook stays valid.
    MAIN_FILES = globals()['MAIN_FILES'] + (['sprint-main.S'] if (src / 'sprint-main.S').exists() else [])
    rtld_src = ['rtld_r3_magic: .word 0x33525443'] + read(RTLD_FILES)
    _, rs = assemble(rtld_src, RTLD, {'follow_subsdk_delta': 0})
    sub, us = assemble(read(SUB_FILES), SUB, {'layer_rtld_delta': rs['anim_r3_layer'] - (RTLD + 4)})
    rtld, rs = assemble(rtld_src, RTLD, {'follow_subsdk_delta': us['follow_camera'] - us['aim_dispatch']})
    ma = {'crm_atan2f': 0x654090, 'crm_cosf': 0x654050, 'crm_sinf': 0x654060, 'crm_calc_offset': 0x18520,
          'pitch_sdk_delta': 0, 'rtld_resolver_sdk_delta': 0,
          'follow_bridge_rtld_delta': rs['rtld_follow_bridge'] - (RTLD + 4)}
    main, ms = assemble(read(MAIN_FILES), MAIN, ma)
    sa = {'gyro_sdk_style': 0x2D1BD0, 'gyro_sdk_handles': 0x2D4620, 'gyro_sdk_start': 0x2D4680,
          'gyro_sdk_stop': 0x2D46D0, 'gyro_sdk_state': 0x2D4B90,
          'main_crm_gate': ms['crm_gate'], 'main_crm_wrap': ms['crm_wrap'],
          'main_gate_hi': ms['crm_gate'] >> 12, 'main_gate_lo': ms['crm_gate'] & 4095,
          'main_wrap_hi': ms['crm_wrap'] >> 12, 'main_wrap_lo': ms['crm_wrap'] & 4095}
    if 'sprint_r4' in ms:
        sa['main_sprint_hi'], sa['main_sprint_lo'] = ms['sprint_r4'] >> 12, ms['sprint_r4'] & 4095
    sdk, ss = assemble(read(SDK_FILES), SDK, sa)
    ma['pitch_sdk_delta'], ma['rtld_resolver_sdk_delta'] = ss['pitch_sdk'] - SDK, ss['sdk_rtld_resolve'] - SDK
    main, ms = assemble(read(MAIN_FILES), MAIN, ma)
    assert ss['sdk_input'] == SDK + 516 and us['aim_dispatch'] == SUB + 4
    return {'main': (main, ms), 'sdk': (sdk, ss), 'subsdk0': (sub, us), 'rtld': (rtld, rs)}


def parse_ips(path):
    b = Path(path).read_bytes()
    assert b[:5] == b'IPS32'
    i, recs = 5, []
    while b[i:i + 4] != b'EEOF':
        off = int.from_bytes(b[i:i + 4], 'big')
        n = int.from_bytes(b[i + 4:i + 6], 'big')
        assert n, 'RLE record not expected'
        recs.append((off, b[i + 6:i + 6 + n]))
        i += 6 + n
    assert i + 4 == len(b)
    return recs


def write_ips(path, records):
    out = bytearray(b'IPS32')
    for off, data in sorted(records):
        assert 0 < len(data) <= 0xFFFF
        out += off.to_bytes(4, 'big') + len(data).to_bytes(2, 'big') + data
    Path(path).write_bytes(bytes(out + b'EEOF'))


def split_cave(records, cave):
    """Return (cave bytes rebuilt on zeroes, records outside the cave)."""
    start, end = cave
    buf, rest = bytearray(end - start), []
    for off, data in records:
        flat = off - 0x100
        if start <= flat and flat + len(data) <= end:
            buf[flat - start:flat - start + len(data)] = data
        else:
            assert flat + len(data) <= start or flat >= end, hex(flat)
            rest.append((off, data))
    return bytes(buf), rest


def nonzero_records(code, start):
    recs, i = [], 0
    while i < len(code):
        if code[i] == 0:
            i += 1
            continue
        j = i
        while j < len(code) and code[j]:
            j += 1
        recs.append((start + i + 0x100, code[i:j]))
        i = j
    return recs


def load_r3(r3):
    m = json.loads((r3 / 'manifest.json').read_text(encoding='utf-8'))
    return {x['name']: x for x in m['modules']}


def baseline(r3, src):
    mods, built, ok = load_r3(r3), layout(src), True
    for name, (code, _) in built.items():
        m = mods[name]
        want = m['code_sha256']
        start = int(m['code_start'], 16)
        n = int(m['code_end'], 16) - start
        ips_code = split_cave(parse_ips(r3 / m['patch_file']), CAVES[name])[0][:n]
        same = sha(code) == want and sha(ips_code) == want and code == ips_code
        ok &= same
        print(f'{name:8} {len(code):5} bytes  built==manifest {sha(code) == want}  ips==manifest {sha(ips_code) == want}')
        if not same and len(code) == len(ips_code):
            diffs = [i for i in range(0, len(code), 4) if code[i:i + 4] != ips_code[i:i + 4]]
            print('  differing words:', len(diffs), [hex(start + d) for d in diffs[:12]])
    print('BASELINE', 'PASS' if ok else 'FAIL')
    return ok


def build(r3, src, out):
    mods, built = load_r3(r3), layout(src)
    out.mkdir(parents=True, exist_ok=True)
    report = {}
    for name, (code, syms) in built.items():
        m, cave = mods[name], CAVES[name]
        assert len(code) <= cave[1] - cave[0], (name, len(code))
        _, rest = split_cave(parse_ips(r3 / m['patch_file']), cave)
        write_ips(out / m['patch_file'], rest + nonzero_records(code, cave[0]))
        report[name] = {'patch_file': m['patch_file'], 'module_id': m['module_id'], 'bytes': len(code),
                        'capacity': cave[1] - cave[0], 'remaining': cave[1] - cave[0] - len(code),
                        'code_sha256': sha(code), 'patch_sha256': sha((out / m['patch_file']).read_bytes())}
        (out / f'{name}-symbols.json').write_text(json.dumps(syms, indent=1), encoding='utf-8')
        (out / f'{name}-code.bin').write_bytes(code)
    (out / 'build-report.json').write_text(json.dumps(report, indent=1), encoding='utf-8')
    print(json.dumps({k: {x: v[x] for x in ('bytes', 'capacity', 'remaining')} for k, v in report.items()}, indent=1))


if __name__ == '__main__':
    cmd, r3, src = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    if cmd == 'baseline':
        sys.exit(0 if baseline(r3, src) else 1)
    build(r3, src, Path(sys.argv[4]))
