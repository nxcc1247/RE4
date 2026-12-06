"""Build and verify the fixed-right-shoulder package.

Requires zig on PATH, CRM_NSO_DIR pointing at the user's RE4 1.0.2 ExeFS,
and lz4/capstone/unicorn. Set Zig caches and TEMP to the desired work drive.
Usage: python tools/build_right.py <output directory> [--telemetry] [--fire-a]
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--build-only', action='store_true',
                        help='build and check the install files without running gameplay or regression tests')
    parser.add_argument('--telemetry', action='store_true')
    parser.add_argument('--stack-999', action='store_true', help='include the optional Switch 1.0.2 Stack 999 item limits')
    parser.add_argument('--candidate-c', action='store_true',
                        help='candidate C: knife classifier, fire bridge, explicit special seed, camera smoothing')
    parser.add_argument('--candidate4', action='store_true',
                        help='candidate C4: knife classifier, native-follow camera smoothing')
    parser.add_argument('--candidate5', action='store_true',
                        help='candidate C5: C4 plus native special aim-vector seeding')
    parser.add_argument('--candidate6', action='store_true',
                        help='candidate C6: C4 plus special controller init call-boundary seed')
    parser.add_argument('--candidate7', action='store_true',
                        help='candidate C7: C6 plus confirmed post-clear one-shot restore')
    parser.add_argument('--candidate8', action='store_true',
                        help='candidate C8: C7 plus one-shot native weapon+0x28 control init')
    parser.add_argument('--candidate9', action='store_true',
                        help='candidate C9: C8 plus independent special display/body prepress session')
    parser.add_argument('--gyro-aim', action='store_true',
                        help='development: gyro-aim poll patch (requires --candidate9)')
    parser.add_argument('--settings-menu', action='store_true',
                        help='development: settings-menu patch (requires --gyro-aim)')
    parser.add_argument('--auto-qte', action='store_true',
                        help='development: automatic QTE patch (requires --settings-menu)')
    parser.add_argument('--direct-pickup', action='store_true',
                        help='skip ground-item pickup confirmations')
    parser.add_argument('--fire-a', action='store_true',
                        help='FireA build preparation: one exact NOP at main+0x5597A4 after NoGyro')
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    zig = shutil.which('zig')
    if not zig or not os.environ.get('CRM_NSO_DIR'):
        raise SystemExit('Set zig on PATH and CRM_NSO_DIR before building.')
    if args.gyro_aim and not args.candidate9:
        raise SystemExit('--gyro-aim is only usable with --candidate9.')
    if args.settings_menu and not args.gyro_aim:
        raise SystemExit('--settings-menu is only usable with --gyro-aim.')
    if args.stack_999 and not args.settings_menu:
        raise SystemExit('--stack-999 requires --settings-menu.')
    if args.auto_qte and not args.settings_menu:
        raise SystemExit('--auto-qte is only usable with --settings-menu.')
    candidate = (args.candidate_c or args.candidate4 or args.candidate5
                 or args.candidate6 or args.candidate7 or args.candidate8 or args.candidate9)
    bridge = args.candidate_c
    hold = (args.candidate4 or args.candidate5 or args.candidate6
            or args.candidate7 or args.candidate8 or args.candidate9)
    special = (args.candidate5 or args.candidate6 or args.candidate7
               or args.candidate8 or args.candidate9)
    diagnostic = (args.candidate6 or args.candidate7 or args.candidate8
                  or args.candidate9)
    c7 = args.candidate7 or args.candidate8 or args.candidate9
    c8 = args.candidate8 or args.candidate9
    special_view = args.candidate9
    gyro_aim = args.gyro_aim
    settings_menu = args.settings_menu
    version = ('RE4-CRM-P4R26-C9-Gyro' if (special_view and gyro_aim) else
               ('RE4-CRM-P4R26-C9' if special_view else
                ('RE4-CRM-P4R25-C8' if c8 else
                 ('RE4-CRM-P4R24-C7' if c7 else
                  ('RE4-CRM-P4R23-C6' if diagnostic else
                   ('RE4-CRM-P4R22-C5' if special else
                    ('RE4-CRM-P4R21-C4' if hold else ('RE4-CRM-P4R20-C3C' if args.candidate_c else 'RE4-CRM-P4R18'))))))))
    build_id = ('CRM-C9-Gyro' if (special_view and gyro_aim) else
                ('CRM-C9' if special_view else
                 ('CRM-C8' if c8 else
                  ('CRM-C7' if c7 else
                   ('CRM-C6' if diagnostic else
                    ('CRM-C5' if special else
                     ('CRM-C4' if hold else
                      ('CRM-C3-C' if args.candidate_c else 'CRM-P4R18-RIGHT-V6'))))))))

    if settings_menu:
        version = 'RE4-CRM-P4R26-C9-Settings'
        build_id = 'CRM-C9-Settings'

    def run(name, command):
        if args.build_only and (name.startswith('compile-') or name.endswith('-tests')):
            return
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                                encoding='utf-8', errors='replace')
        (out / (name + '.txt')).write_text(result.stdout + result.stderr, encoding='utf-8')
        if result.returncode:
            raise SystemExit(f'{name} failed; see {out / (name + ".txt")}')
        print(name + ': PASS')

    camdef = f'-DCRM_V11_CAMERA={int(candidate)}'
    exe = out / 'test_camera.exe'
    run('compile-tests', [zig, 'cc', '-O2', '-std=c11', '-Wall', '-Wextra', '-Werror', camdef,
                         '-o', str(exe), 'module/test/test_camera.c', 'module/src/camera.c', '-lm'])
    run('camera-tests', [str(exe)])
    safety = out / 'test_camera_safety.exe'
    run('compile-safety-tests', [zig, 'cc', '-O2', '-std=c11', '-Wall', '-Wextra', '-Werror', camdef,
                                '-o', str(safety), 'module/test/test_camera_safety.c', 'module/src/camera.c', '-lm'])
    run('camera-safety-tests', [str(safety)])
    if special_view:
        svex = out / 'test_special_view.exe'
        run('compile-special-view-tests',
            [zig, 'cc', '-O2', '-std=c11', '-Wall', '-Wextra', '-Werror', camdef,
             '-o', str(svex), 'module/test/test_special_view.c',
             'module/src/special_view.c', 'module/src/camera.c', '-lm'])
        run('special-view-host-tests', [str(svex)])
    os.environ['CRM_DEFINES'] = f'-DCRM_TELEMETRY={int(args.telemetry)}'
    if args.telemetry:
        os.environ['CRM_DEFINES'] += ' -DCRM_TELEMETRY_ALL=1'
    os.environ['CRM_DEFINES'] += (f' -DCRM_SPECIAL_SEED={int(special or args.candidate_c)}'
                                  f' -DCRM_SPECIAL_POSE={int(diagnostic)}'
                                  f' -DCRM_C7_CLEAR={int(c7)}'
                                  f' -DCRM_C8_CONTROL={int(c8)}'
                                  f' -DCRM_SPECIAL_VIEW={int(special_view)} {camdef}')
    if gyro_aim:
        os.environ['CRM_DEFINES'] += ' -DCRM_V11_GYRO=1'
    if settings_menu:
        os.environ['CRM_DEFINES'] += ' -DCRM_V11_MENU=1'
    if args.auto_qte:
        os.environ['CRM_DEFINES'] += ' -DCRM_V11_QTE=1'
        build_id = 'CRM-C9-QTE'
    if args.direct_pickup:
        os.environ['CRM_DEFINES'] += ' -DCRM_DIRECT_PICKUP=1'
    os.environ['CRM_BUILD_ID'] = build_id
    module, base, package = out / 'module', out / 'base', out / 'package'
    run('module-build', [sys.executable, 'module/build_module.py', str(module)])
    run('package-base', [sys.executable, 'p4r5-test/build_p4r5.py', 'p4r3-test/out', str(module),
                         str(base), version, 'Fixed right shoulder; compressed side clearance; candidate C'
                         if candidate else 'Fixed right shoulder; compressed side clearance; baseline B'])
    run('module-path-tests', [sys.executable, 'p4r4-test/test_p4r4.py', 'p4r3-test/out', str(base),
                              str(module / 'subsdk1.elf'), build_id])
    if candidate:
        run('knife-classifier-patches', [sys.executable, 'tools/patch_v11.py', str(base)])
        run('knife-classifier-check', [sys.executable, 'tools/patch_v11.py', str(base), '--check'])
    if hold:
        run('knife-phase0-patch', [sys.executable, 'tools/patch_knife_phase0.py', str(base),
                                   str(module / 'subsdk1.elf')])
        run('knife-phase0-check', [sys.executable, 'tools/patch_knife_phase0.py', str(base),
                                   str(module / 'subsdk1.elf'), '--check'])
    if diagnostic:
        run('special-pose-patch', [sys.executable, 'tools/patch_special_pose.py', str(base),
                                   str(module / 'subsdk1.elf')])
        run('special-pose-check', [sys.executable, 'tools/patch_special_pose.py', str(base),
                                   str(module / 'subsdk1.elf'), '--check'])
        if c7:
            run('special-clear-patch', [sys.executable, 'tools/patch_special_clear.py', str(base),
                                        str(module / 'subsdk1.elf')])
            run('special-clear-check', [sys.executable, 'tools/patch_special_clear.py', str(base),
                                        str(module / 'subsdk1.elf'), '--check'])
            if not special_view:
                run('special-clear-tests', [sys.executable, 'tools/test_c7_clear.py', str(base),
                                            str(module / 'subsdk1.elf')])
            if c8:
                if not special_view:
                    run('special-control-tests', [sys.executable, 'tools/test_c8_control.py', str(base),
                                                  str(module / 'subsdk1.elf')])
                if special_view and not args.build_only:
                    run('special-view-wrapper-tests', [sys.executable, 'tools/test_c9_special_view.py',
                                               str(base), str(module / 'subsdk1.elf')])
                    run('special-view-takeover-tests',
                        [sys.executable, 'tools/test_c9_anchor_takeover.py',
                         str(base), str(module / 'subsdk1.elf')])
                    # Independent specialview=0 regression: the old C8 tests must
                    # still pass against a module with no special-view code.
                    reg = out / 'c9-regression'
                    reg.mkdir(parents=True, exist_ok=True)
                    regbase = reg / 'base'
                    regbase.mkdir(parents=True, exist_ok=True)
                    shutil.copytree(ROOT / 'p4r3-test' / 'out', regbase, dirs_exist_ok=True)
                    old_def = os.environ.get('CRM_DEFINES')
                    old_id = os.environ.get('CRM_BUILD_ID')
                    os.environ['CRM_DEFINES'] = old_def.replace('-DCRM_SPECIAL_VIEW=1',
                                                                '-DCRM_SPECIAL_VIEW=0').replace(
                                                                    '-DCRM_TELEMETRY=1', '-DCRM_TELEMETRY=0').replace(
                                                                    ' -DCRM_TELEMETRY_ALL=1', '')
                    os.environ['CRM_BUILD_ID'] = 'CRM-C8-REGRESSION'
                    run('special-view-off-module-build',
                        [sys.executable, 'module/build_module.py', str(reg / 'module')])
                    os.environ['CRM_DEFINES'] = old_def
                    os.environ['CRM_BUILD_ID'] = old_id
                    run('special-view-off-pose-patch',
                        [sys.executable, 'tools/patch_special_pose.py', str(regbase),
                         str(reg / 'module' / 'subsdk1.elf')])
                    run('special-view-off-clear-patch',
                        [sys.executable, 'tools/patch_special_clear.py', str(regbase),
                         str(reg / 'module' / 'subsdk1.elf')])
                    run('special-clear-regression',
                        [sys.executable, 'tools/test_c7_clear.py', str(regbase),
                         str(reg / 'module' / 'subsdk1.elf')])
                    run('special-control-regression',
                        [sys.executable, 'tools/test_c8_control.py', str(regbase),
                         str(reg / 'module' / 'subsdk1.elf')])
    elif special:
        run('special-aim-patch', [sys.executable, 'tools/patch_special_aim.py', str(base),
                                  str(module / 'subsdk1.elf')])
        run('special-aim-check', [sys.executable, 'tools/patch_special_aim.py', str(base),
                                  str(module / 'subsdk1.elf'), '--check'])
    if bridge:
        run('fire-bridge-patch', [sys.executable, 'tools/patch_fire_bridge.py', str(base),
                                  str(module / 'subsdk1.elf')])
        run('fire-bridge-check', [sys.executable, 'tools/patch_fire_bridge.py', str(base),
                                  str(module / 'subsdk1.elf'), '--check'])
    if gyro_aim:
        gyro_package = out / 'gyro' if args.settings_menu else package
        run('gyro-poll-patch', [sys.executable, 'tools/patch_gyro_poll.py', str(base),
                                str(gyro_package), str(module / 'subsdk1.elf')])
        # Verify the modified program images before layering menu patches.
        run('gyro-poll-check', [sys.executable, 'tools/patch_gyro_poll.py', str(base),
                                str(gyro_package), str(module / 'subsdk1.elf'), '--check'])
        run('gyro-poll-tests', [sys.executable, 'tools/test_gyro_poll.py', str(gyro_package),
                                str(module / 'subsdk1.elf')])
        run('machine-shoulder-tests', [sys.executable, 'tools/test_machine_shoulder.py', str(gyro_package),
                                       str(module / 'subsdk1.elf')])
        run('hit-pose-tests', [sys.executable, 'tools/test_hit_pose.py', str(gyro_package),
                               str(module / 'subsdk1.elf')])
        run('special-shoulder-tests', [sys.executable, 'tools/test_special_shoulder.py', str(gyro_package),
                                      str(module / 'subsdk1.elf')])
        run('handgun-draw-tests', [sys.executable, 'tools/test_handgun_draw.py', str(gyro_package),
                                   str(module / 'subsdk1.elf')])
        run('opening-corpse-tests', [sys.executable, 'tools/test_opening_corpse.py', str(gyro_package),
                                     str(module / 'subsdk1.elf')])
        if not settings_menu:
            run('vehicle-controls-tests', [sys.executable, 'tools/test_vehicle_controls.py', str(gyro_package),
                                           str(module / 'subsdk1.elf')])
        run('aim-entry-tests', [sys.executable, 'tools/test_aim_entry.py', str(gyro_package),
                                str(module / 'subsdk1.elf')])
        run('walk-turn-tests', [sys.executable, 'tools/test_walk_turn.py', str(gyro_package),
                                str(module / 'subsdk1.elf')])
        run('walking-strafe-tests', [sys.executable, 'tools/test_walking_strafe.py',
                                    str(gyro_package), str(module / 'subsdk1.elf')])
        run('sacrifice-ramp-tests', [sys.executable, 'tools/test_sacrifice_ramp.py',
                                     str(gyro_package), str(module / 'subsdk1.elf')])
        run('walk-gait-tests', [sys.executable, 'tools/test_walk_gait.py',
                                str(gyro_package), str(module / 'subsdk1.elf')])
        if settings_menu:
            menu_package = out / 'settings' if args.auto_qte else package
            stack_option = ['--stack-999'] if args.stack_999 else []
            run('settings-menu-patch', [sys.executable, 'tools/patch_settings_menu.py', str(gyro_package),
                                        str(menu_package), str(module / 'subsdk1.elf'), *stack_option])
            run('settings-menu-check', [sys.executable, 'tools/patch_settings_menu.py', str(gyro_package),
                                        str(menu_package), str(module / 'subsdk1.elf'), '--check', *stack_option])
            run('vehicle-controls-tests', [sys.executable, 'tools/test_vehicle_controls.py', str(menu_package),
                                           str(module / 'subsdk1.elf')])
            run('settings-menu-tests', [sys.executable, 'tools/test_settings_menu.py', str(menu_package),
                                        str(module / 'subsdk1.elf')])
            for test in ('quick_equip', 'shortcut_asset_io', 'case_sort', 'case_assignment', 'case_font',
                         'playable_roles', 'reload_strafe'):
                run(test + '-tests', [sys.executable, 'tools/test_' + test + '.py', str(menu_package),
                                      str(module / 'subsdk1.elf')])
            if args.auto_qte:
                run('qte-patch', [sys.executable, 'tools/patch_qte.py', str(menu_package),
                                  str(package), str(module / 'subsdk1.elf')])
                run('qte-check', [sys.executable, 'tools/patch_qte.py', str(menu_package),
                                  str(package), str(module / 'subsdk1.elf'), '--check'])
                run('qte-tests', [sys.executable, 'tools/test_qte.py', str(package),
                                  str(module / 'subsdk1.elf')])
        import patchdiff as pd
        for f in package.iterdir():
            if f.suffix == '.ips' and f.stem in (pd.MODULES['subsdk0'], pd.MODULES['rtld']):
                assert f.read_bytes() == (gyro_package / f.name).read_bytes()
            elif (f.suffix == '.ips' and f.stem != pd.MODULES['main']) or f.name == 'subsdk1':
                assert f.read_bytes() == (base / f.name).read_bytes()
    else:
        run('remove-gyro', [sys.executable, 'tools/nogyro.py', str(base), str(package), version + '-NoGyro'])
        import patchdiff as pd
        before, after = pd.apply('main', base), pd.apply('main', package)
        expected = bytearray(before)
        for address, words in ((0x655D6C, [0xD503201F]),
                               (0x655E70, [0x2A1F03F0, 0xD61F0220]),
                               (0x655E88, [0x2A1F03F0, 0xD61F0220])):
            struct.pack_into('<' + 'I' * len(words), expected, address, *words)
        assert after == expected, 'NoGyro changed unexpected instructions'
        for f in package.iterdir():
            if f.suffix == '.ips' and f.stem != pd.MODULES['main'] or f.name == 'subsdk1':
                assert f.read_bytes() == (base / f.name).read_bytes()
    module_bytes = (package / 'subsdk1').read_bytes()
    if not args.telemetry:
        start, _, size = struct.unpack_from('<III', module_bytes, 0x10)
        assert all((word[0] & 0xffe0001f) != 0xd4000001 for word in
                   struct.iter_unpack('<I', module_bytes[start:start + size])), 'Release contains SVC'
    if args.direct_pickup:
        pickup = out / 'pickup'
        run('direct-pickup-patch', [sys.executable, 'tools/patch_pickup.py', str(package), str(pickup),
                                    str(module / 'subsdk1.elf')])
        run('direct-pickup-tests', [sys.executable, 'tools/test_pickup_feedback.py', str(pickup),
                                    str(module / 'subsdk1.elf')])
        shutil.copyfile(pickup / f'{pd.MODULES["main"]}.ips', package / f'{pd.MODULES["main"]}.ips')
    if args.fire_a:
        run('fire-a-patch', [sys.executable, 'tools/patch_fire_a.py', str(package)])
        run('fire-a-check', [sys.executable, 'tools/patch_fire_a.py', str(package), '--check'])
    if settings_menu and not args.build_only:
        run('stack-compat-tests', [sys.executable, 'tools/test_stack_999.py', str(package),
                                   str(module / 'subsdk1.elf'), *stack_option])
    manifest = {'version': ('C9-Gyro' if (special_view and gyro_aim) else
                            ('C9' if special_view else
                            ('C8' if c8 else ('C7' if c7 else ('C6' if diagnostic else
                             ('C5' if special else ('C4' if hold else
                              ('C3-C' if args.candidate_c else 'P4R18')))))))),
                'build_id': build_id,
                'shoulder': 'right', 'gyro': bool(args.gyro_aim),
                'direct_pickup': args.direct_pickup,
                'knife_classifier_patch': bool(candidate),
                'knife_draw_blend': gyro_aim,
                'fire_a': bool(args.fire_a), 'fire_bridge': bool(bridge),
                'special_aim_seed': bool(args.candidate5),
                'special_pose_seed': bool(diagnostic), 'special_clear': bool(c7),
                'special_control_seed': bool(c8),
                'special_view': bool(special_view),
                'special_receiver_probe': False,
                'camera_smoothing': bool(candidate),
                'telemetry': args.telemetry,
                'runtime_status': ('FireA build preparation only; requires emulator testing'
                                   if args.fire_a else 'requires emulator testing'),
                'sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                           for p in package.iterdir() if p.suffix == '.ips' or p.name == 'subsdk1'}}
    if gyro_aim:
        manifest['gyro_default'] = True
    if settings_menu:
        manifest['version'] = 'C9-Settings'
        manifest['settings_menu'] = 'development'
        manifest['settings_defaults'] = {'gyro': True, 'scene_qte': False, 'grab_escape': False, 'boss_qte': False}
        manifest['settings_defaults']['button_preset'] = 'custom-modern'
    if args.auto_qte:
        manifest['version'] = 'C9-QTE'
        manifest['qte_support'] = 'development candidate, verified call sites only'
    if args.stack_999:
        manifest['stack_999'] = True
    (package / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    if args.gyro_aim:
        print('GyroAim poll edits and module payload: PASS')
    else:
        print('NoGyro exact edits and module payload: PASS')


if __name__ == '__main__':
    main()
