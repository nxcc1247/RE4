"""Rebuild the friend's CRM-P3R4 cave code with Zig, without any game file.

Same layout as his build_layout_r4.py. The RET-padding islands are not rebuilt:
their symbols come from his r4-islands.json and their IPS records are reused
verbatim, which stays valid as long as no island symbol moves.

Usage: crm_build_r4.py baseline <R4 mod dir> <impl dir> <r4-islands.json>
"""
import json, sys
from pathlib import Path
import crm_build as cb

MAIN_FILES = ['camera-p3.S', 'pitch-mainbridge.S', 'bridges-main.S', 'gyro-main.S', 'reload-main.S', 'follow-rtld-bridge.S']
SDK_FILES = ['gyro-sdk.S', 'sdk-r4-header.S', 'pitch-sdk.S', 'rtld-resolver-sdk.S', 'moving-aim.S']
SUB_FILES = ['aim-subsdk.S', 'follow-subsdk.S']
RTLD_FILES = ['orbit-rtld.S', 'layer-rtld.S']


def layout(impl, islands, extra_main=()):
    read = lambda names: [(impl / n).read_text(encoding='utf-8') for n in names]
    isym = islands['symbols']
    rtld, rs = cb.assemble(['rtld_r4_magic: .word 0x34525443'] + read(RTLD_FILES), cb.RTLD)
    sa = {'gyro_sdk_style': 0x2D1BD0, 'gyro_sdk_handles': 0x2D4620, 'gyro_sdk_start': 0x2D4680,
          'gyro_sdk_stop': 0x2D46D0, 'gyro_sdk_state': 0x2D4B90, 'main_crm_gate': isym['crm_gate']}
    sdk, ss = cb.assemble(read(SDK_FILES), cb.SDK, sa)
    ua = {'layer_rtld_delta': rs['anim_r3_layer'] - (cb.RTLD + 4), 'moving_sdk_delta': ss['moving_aim_sdk'] - cb.SDK}
    sub, us = cb.assemble(read(SUB_FILES), cb.SUB, ua)
    ma = dict(isym, crm_atan2f=0x654090, crm_cosf=0x654050, crm_sinf=0x654060, crm_calc_offset=0x18520,
              pitch_sdk_delta=ss['pitch_sdk'] - cb.SDK, rtld_resolver_sdk_delta=ss['sdk_rtld_resolve'] - cb.SDK,
              follow_subsdk_delta=us['follow_camera'] - us['aim_dispatch'])
    main, ms = cb.assemble(read(MAIN_FILES + list(extra_main)), cb.MAIN, ma)
    assert ss['sdk_r4_magic'] == cb.SDK + 516 and us['aim_dispatch'] == cb.SUB + 4
    return {'main': (main, ms), 'sdk': (sdk, ss), 'subsdk0': (sub, us), 'rtld': (rtld, rs)}


if __name__ == '__main__':
    mod, impl, islands_path = Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
    manifest = json.loads((mod / 'manifest.json').read_text(encoding='utf-8'))
    islands = json.loads(islands_path.read_text(encoding='utf-8'))
    built, ok = layout(impl, islands), True
    for m in manifest['modules']:
        code, _ = built[m['name']]
        start, end = int(m['code_start'], 16), int(m['code_end'], 16)
        cave = cb.CAVES[m['name']]
        ips_code = cb.split_cave(cb.parse_ips(mod / m['patch_file']), cave)[0][:end - start]
        same = cb.sha(code) == m['code_sha256'] and code == ips_code
        ok &= same
        print(f"{m['name']:8} {len(code):5} bytes  built==manifest {cb.sha(code) == m['code_sha256']}  ips==manifest {cb.sha(ips_code) == m['code_sha256']}  free {cave[1] - cave[0] - len(code)}")
        if not same and len(code) == len(ips_code):
            d = [i for i in range(0, len(code), 4) if code[i:i + 4] != ips_code[i:i + 4]]
            print('  differing words:', len(d), [hex(start + i) for i in d[:10]])
    print('R4 BASELINE', 'PASS' if ok else 'FAIL')
    sys.exit(0 if ok else 1)
