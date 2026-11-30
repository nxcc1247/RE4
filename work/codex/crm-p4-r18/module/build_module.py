"""Build the CRM code module (subsdk1) with Zig and pack it as an NSO.

  py build_module.py [out dir]      (needs zig on PATH)

Then checks the result the way the loader and rtld will see it: segment layout, MOD0,
dynamic table, imports (only nnMain), exports (none), and DT_INIT present.
"""
import os, shutil, struct, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tools'))
import elf2nso

BUILD_ID = os.environ.get('CRM_BUILD_ID', 'CRM-P4R18-RIGHT-V6').encode()
MAGIC_OFF, MAGIC = 0x30, 0x000C3000
CFLAGS = ['-target', 'aarch64-linux-gnu', '-O2', '-fPIC', '-ffreestanding', '-nostdlib', '-fno-builtin',
          '-fvisibility=hidden', '-fno-stack-protector', '-fno-asynchronous-unwind-tables', '-fno-unwind-tables',
          '-mno-outline-atomics', '-fno-math-errno', '-Wall', '-Werror']
LDFLAGS = ['-shared', '-Wl,-T,' + str(HERE / 'link.ld'), '-Wl,--hash-style=both',
           '-Wl,-z,max-page-size=0x1000', '-Wl,-z,noexecstack', '-Wl,--build-id=none', '-Wl,-z,norelro',
           '-Wl,--no-undefined-version']
DT = {1: 'NEEDED', 4: 'HASH', 5: 'STRTAB', 6: 'SYMTAB', 7: 'RELA', 8: 'RELASZ', 10: 'STRSZ', 12: 'INIT', 0x17: 'JMPREL', 0x6ffffef5: 'GNU_HASH'}


def build(out):
    zig = shutil.which('zig')
    assert zig, 'zig not on PATH'
    out.mkdir(parents=True, exist_ok=True)
    elf = out / 'subsdk1.elf'
    extra = os.environ.get('CRM_DEFINES', '').split()        # e.g. CRM_DEFINES=-DCRM_PASSTHROUGH=1 (diagnostic builds)
    srcs = [str(HERE / 'src' / 'crt0.S'), str(HERE / 'src' / 'crm.c'),
            str(HERE / 'src' / 'camera.c')]
    if '-DCRM_C7_CLEAR=1' in extra:
        srcs.insert(1, str(HERE / 'src' / 'c7_clear.S'))
    if '-DCRM_SPECIAL_VIEW=1' in extra:
        srcs.insert(2, str(HERE / 'src' / 'special_view.c'))
    if '-DCRM_V11_GYRO=1' in extra:
        srcs.append(str(HERE / 'src' / 'gyro.c'))
        srcs.append(str(HERE / 'src' / 'gyro_hooks.S'))
        srcs.extend(str(HERE / 'src' / n) for n in
                    ('walk_turn.c', 'walk_turn.S', 'walk_gait.c', 'walk_gait.S', 'vehicle_controls.S', 'locomotion.c', 'sacrifice_ramp.c'))
        srcs.append(str(HERE / 'src' / 'red9_grip.S'))
        srcs.append(str(HERE / 'src' / 'handgun_ray.c'))
        srcs.append(str(HERE / 'src' / 'camera_lookat.c'))
        srcs.append(str(HERE / 'src' / 'knife_draw.S'))
        srcs.append(str(HERE / 'src' / 'action_camera.S'))
        srcs.append(str(HERE / 'src' / 'action_camera.c'))
    if '-DCRM_V11_MENU=1' in extra:
        if '-DCRM_V11_GYRO=1' not in extra:
            raise SystemExit('CRM_V11_MENU requires CRM_V11_GYRO')
        srcs.append(str(HERE / 'src' / 'settings_menu.c'))
        srcs.append(str(HERE / 'src' / 'settings_menu.S'))
        srcs.append(str(HERE / 'src' / 'control_layout.S'))
        srcs.append(str(HERE / 'src' / 'control_prompt.c'))
        srcs.append(str(HERE / 'src' / 'settings_store.c'))
        srcs.extend(str(HERE / 'src' / name) for name in (
            'quick_equip.c', 'quick_icons.c', 'shortcut_models.c', 'quick_equip_hooks.S',
            'shortcut_asset_io.c', 'shortcut_asset_io.S',
            'case_sort.c', 'case_input.c', 'case_assignment.c', 'case_font.c'))
    if '-DCRM_V11_QTE=1' in extra:
        if '-DCRM_V11_MENU=1' not in extra:
            raise SystemExit('CRM_V11_QTE requires CRM_V11_MENU')
        srcs.append(str(HERE / 'src' / 'qte.S'))
        srcs.append(str(HERE / 'src' / 'qte_reactions.c'))
    if '-DCRM_DIRECT_PICKUP=1' in extra:
        srcs.append(str(HERE / 'src' / 'pickup_feedback.c'))
        srcs.append(str(HERE / 'src' / 'pickup_hooks.S'))
    r = subprocess.run([zig, 'cc', *CFLAGS, *extra, *LDFLAGS, *srcs, '-o', str(elf)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode:
        raise SystemExit(((r.stderr or '') + (r.stdout or '') or f'zig failed ({r.returncode})')[:4000])
    nso = elf2nso.pack(elf, BUILD_ID)
    (out / 'subsdk1').write_bytes(nso)
    return elf, nso


def check(elf, nso):
    b = elf.read_bytes()
    loads, dyn = elf2nso.load_segments(b)
    tags = elf2nso.dyn_tags(dyn)
    names = {DT.get(t, hex(t)): hex(v) for t, v in tags.items()}
    assert 12 in tags, 'no DT_INIT'
    assert 1 not in tags, 'module must not need other libraries'
    assert 0x17 not in tags, 'no PLT expected'
    assert 0x16 not in tags and not (tags.get(0x1e, 0) & 4), 'text relocations would fault: text is read-only'
    # symbols
    nsyms = struct.unpack_from('<I', elf2nso._vread(loads, tags[4], 8), 4)[0]
    strtab = elf2nso._vread(loads, tags[5], tags[10])
    imports, exports = [], []
    for k in range(1, nsyms):
        name, info, other, shndx, value, size = struct.unpack('<IBBHQQ', elf2nso._vread(loads, tags[6] + k * 24, 24))
        s = strtab[name:strtab.index(b'\0', name)].decode()
        (imports if shndx == 0 else exports).append(s)
    assert imports == ['nnMain'], imports
    assert not exports, f'exports leak: {exports}'
    # MOD0 inside the image
    text = loads[0][2]
    assert struct.unpack_from('<I', text, MAGIC_OFF)[0] == MAGIC, 'magic not at +0x30'
    assert text[3] == 0x14, 'offset 0 must be a b (entry for main)'
    mod0 = struct.unpack_from('<I', text, 4)[0]
    assert text[mod0:mod0 + 4] == b'MOD0'
    dyn_off, bss_s, bss_e, eh_s, eh_e, mobj = struct.unpack_from('<6i', text, mod0 + 4)
    dv = loads[2][0]
    assert mod0 + dyn_off == dyn[0], 'MOD0 dynamic offset'
    assert mod0 + mobj >= dv + len(loads[2][2]) and mod0 + bss_e <= dv + loads[2][3], 'module object must sit in bss'
    # rela kinds
    kinds = set()
    if 7 in tags:
        rela = elf2nso._vread(loads, tags[7], tags[8])
        kinds = {struct.unpack_from('<QQq', rela, i)[1] & 0xFFFFFFFF for i in range(0, len(rela), 24)}
    assert kinds <= {1025, 1027}, f'unexpected relocation types {kinds}'   # GLOB_DAT, RELATIVE
    print('dynamic:', names)
    print('segments:', [(hex(v), f, len(d), hex(m)) for v, f, d, m in loads])
    print('imports:', imports, 'exports:', exports, 'relocation types:', sorted(kinds))
    print('MOD0 at', hex(mod0), 'bss', hex(mod0 + bss_s), '..', hex(mod0 + bss_e), 'module object', hex(mod0 + mobj))
    print('NSO', len(nso), 'bytes')


if __name__ == '__main__':
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / 'out'
    elf, nso = build(out)
    check(elf, nso)
