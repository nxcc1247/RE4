"""Replace the old gyro paths with the module's own six-axis input."""
import argparse
import shutil
import struct
from pathlib import Path

import crm_build as cb
import patchdiff as pd

MOD_DELTA = 0x23B8000
NOP = 0xD503201F


def symbol(elf, name):
    data = Path(elf).read_bytes()
    table, = struct.unpack_from('<Q', data, 0x28)
    size, count = struct.unpack_from('<HH', data, 0x3a)
    sections = [struct.unpack_from('<IIQQQQIIQQ', data, table + i * size)
                for i in range(count)]
    for section in sections:
        if section[1] != 2:
            continue
        strings = sections[section[6]][4]
        for offset in range(section[4], section[4] + section[5], 24):
            index, _, _, _, value, _ = struct.unpack_from('<IBBHQQ', data, offset)
            start = strings + index
            if data[start:data.index(b'\0', start)].decode() == name:
                return value
    raise ValueError(f'{name} missing from {elf}')


def _bl(site, target):
    delta = target - site
    assert delta % 4 == 0 and -(1 << 27) <= delta < (1 << 27), hex(delta)
    return 0x94000000 | ((delta >> 2) & 0x3ffffff)


# Insert Red9 into the valid slot table. The generic failure return is shared
# by null-game and incompatible-controller branches and must stay unconditional.
RED9_GRIP_SITE = 0x55B9A4
RED9_HAND_LAYER = (
    (0x56B9A4, 0x5100114A, 0x51000D4A),
    (0x56B9A8, 0x7100095F, 0x71000D5F),
)


LEGACY = (
    (0x33e3c0, 0x140c5e86, 0xbd452667),
    (0x33e3d8, 0x140c5e86, 0xbd052661),
    (0x33e918, 0x140c5d50, 0xbd00b662),
    (0x655d6c, 0xd63f0100, NOP),
)

CAMERA_HANDOFF = (
    # Keep the selected hit height in the shoulder solver. Its pose still
    # uses the native control range and the forward-contact check.
    (0x4085b4, 0x1e254884, NOP),  # fmax s4, s4, lower slope
    (0x4085b8, 0x1e265884, NOP),  # fmin s4, s4, upper slope
    (0x568a58, 0x528a0788, NOP),  # the next island checks the live rig
    (0x269918, 0x71000d1f, 0x7100111f),  # keep the view on an aim press during a standing turn
    (0x3372a4, 0x71000d1f, 0x7100111f),  # ordinary gun/knife input intent, move byte 0..4
    (0x33b178, 0x71000d1f, 0x7100111f),  # shotgun and TMP entry use a separate intent check
    (0x5d3164, 0x37200048, 0xb5000048),  # identity below validates the held weapon
    # The shoulder solver already produced the blade view. The old optical
    # anchor rotates that view towards a near wall again as the eye moves.
    # Exit after the knife identity check, keeping the native hit/pose ticket.
    (0x63e888, 0x54007300, 0x14000000 | ((0x650238 - 0x63e888) >> 2)),
    (0x588c98, 0x54008102, NOP),  # neutral timeout falls through to the current-frame anchor
)

HOOKS = (
    (0x346f3c, _bl(0x346f3c, 0x279ab0), 'crm_matilda_spread'),
    (0x345f3c, _bl(0x345f3c, 0x13b90), 'crm_matilda_raise'),
    (0x315f94, 0x71000d1f, 'crm_choose_walk_action'),
    (0x30d828, 0x36300088, 'crm_start_running'),
    (0x30dd30, 0x52800829, 'crm_run_stride'),
    (0x30de10, 0x2a2803e9, 'crm_run_continue'),
    (0x30d838, 0x370000a8, 'crm_keep_forward_clip'),
    (0x30d9c8, 0x370800a8, 'crm_keep_backward_clip'),
    (0xfe3c, 0x94190f95, 'crm_hook_display'),  # optional second CameraMain publication
    (0x1dfe18, 0x940257b3, 'crm_pause_orbit'),
    (0x1b9a48, 0x97ffa31b, 'crm_walk_gate'),  # pad movement and sprint latch
    (0x345044, 0x97f9759c, 'crm_walk_gate'),  # Chase orbit, pitch and publication
    (0x6559cc, 0x97fd8633, 'crm_walk_turn_orbit_hook'),  # preserve the orbit during a manual 180
    (0x1c3564, 0x340e7c29, 'crm_walk_pin'),
    (0x1e0db4, 0x9404fab1, 'crm_walk_busy'),
    (0x1dce34, 0x1e210804, 'crm_walk_turn_rate'),
    (0x1de0e4, 0x1a9f27f7, 'crm_sprint_forward'),
    (0xa658, 0x94000d12, 'crm_wall_contact'),  # native wall solve with a contact normal
    (0xa704, 0x94000ce7, 'crm_wall_contact'),  # same solve without a normal output
    (0x655cc4, 0xd63f0200, 'crm_walk_motion'),  # player motion and pre-IK layer
    (0x2b7dac, 0x97ff4df1, 'crm_walk_root_hook'),
    (0x311778, 0x940d114a, 'crm_notify_player_motion'),
    (0x3d95c8, 0x3cc5c3e1, 'crm_gun_capture_view'),
    (0x3f5728, _bl(0x3f5728, 0x1d1980), 'crm_hit_capture_contact'),
    (0x499fc4, _bl(0x499fc4, 0x1d1980), 'crm_hit_collect_contact'),
    (0x569554, 0x38686848, 'crm_gun_rig_gate'),  # hand layer for the accepted capture
    (0x4015b4, 0x1400e71c, 'crm_gun_near_contact'),
    (0x1067c, 0x94001c15, 'crm_camera_lookat_start'),
    (0x1200c, 0x940005d9, 'crm_camera_lookat_transition'),
    (0x12078, 0x94159cd8, 'crm_camera_render_view'),
    (0x655ce8, 0x97f02666, 'crm_motion_after_pad'),
    (0x33e0fc, 0x29402a89, 'crm_motion_moving'),
    (0x33e7bc, 0x29402aa9, 'crm_motion_standing'),
    (0x33e304, 0x140c5eaf, 'crm_pitch_moving'),
    (0x33e888, 0x140c5d6e, 'crm_pitch_standing'),
    (0x155f4, 0xf946e16b, 'crm_motion_scope'),
    *((site, _bl(site, 0x14380), 'crm_weapon_draw_turn') for site in (
        0x313b60, 0x315250, 0x31bf00, 0x31d4c8, 0x31d5b8, 0x3219d4,
        0x327aec, 0x33368c, 0x33441c, 0x335b48, 0x335c80, 0x343a24)),
    *((site, _bl(site, 0x13b90), 'crm_special_shoulder_draw') for site in
      (0x313b10, 0x315200, 0x31bf10, 0x3439c0)),
    (0x343b70, 0xf90002bf, 'crm_mine_clear_pitch'),
    (0x2d9204, _bl(0x2d9204, 0x279a30), 'crm_prl_flash_cone'),
    (0x2d9300, _bl(0x2d9300, 0x279ab0), 'crm_prl_beam_axis'),
    (0x1513c, 0xb9011a7f, 'crm_rifle_scope_entry'),
    (0x335d44, _bl(0x335d44, 0x318f50), 'crm_gun_raise_mixer'),
    (0x335dd4, _bl(0x335dd4, 0x318f50), 'crm_gun_raise_mixer'),
    (0x327da8, 0x97ffc46a, 'crm_gun_raise_mixer'),
    (0x327dfc, 0x97ffc455, 'crm_gun_raise_mixer'),
    (0x19b48, 0x97fff8fe, 'crm_aim_camera_horizontal'),
    (0x5b2398, 0x97f40db4, 'crm_motion_manual'),
    (0x50eda8, 0x97f69b30, 'crm_motion_calibration_manual'),
    (0x586bb8, 0x97f4bbac, 'crm_motion_view_manual'),
    (0x2e87b4, 0x940001cf, 'crm_handgun_laser'),
    (0x2b4f64, 0xb902b268, 'crm_flash_gun_update'),
    (0x1f7e10, 0x97fa5598, 'crm_weapon_effect_sequence'),
    (0x31dfe4, 0x940075e3, 'crm_handgun_fire'),
    (0x3282c4, 0x97fd45fb, 'crm_tmp_spread_repeat'),
    (0x3283f8, 0x97fd45ae, 'crm_tmp_spread_first'),
    (0x655fb4, 0x97fbe7e0, 'crm_tmp_fire_pose'),
    (0x3200bc, 0xaa0203e4, 'crm_knife_draw_tracks'),
    (0x3200d0, 0xbd4002a0, 'crm_knife_draw_clock'),
    (0x320784, 0x97fe5d37, 'crm_knife_draw_end_hook'),
    (0x31dc70, 0x97fe61e4, 'crm_handgun_draw_end_hook'),
    (0x31d6a8, 0x97ffee2a, 'crm_gun_raise_mixer'),
    (0x31d738, 0x97ffee06, 'crm_gun_raise_mixer'),
    (0x539a54, _bl(0x539a54, 0x51ea14), 'crm_raise_grip_solve'),
    (0x540818, 0x1e202801, 'crm_handgun_warm_weight'),
    (0x320360, 0x320007e6, 'crm_knife_ready_blend'),
    (0x216738, 0x940f16f3, 'crm_action_observe_hook'),
    (0x27e454, 0x940dc01c, 'crm_action_resume_hook'),
    (0x5cccd4, 0x97f20044, 'crm_action_ease_hook'),
    (0x589c84, 0x52800048, 'crm_aim_settle_phase'),
    (0x4e9ae8, 0x910003e0, 'crm_raise_sway_target'),
    (0x5ff4d8, 0x3d800be0, 'crm_knife_capture_point'),
    (0x600e44, 0x94014c93, 'crm_knife_capture_yaw'),
    (0x5d3638, 0x97ff393c, 'crm_held_frame_identity'),
    (0x5da058, 0x97ff1eb4, 'crm_held_frame_identity'),
)


def patch_opening_corpse_rule(image):
    # The stock death handler excludes every villager in r100 from fading.
    # Only ESL entries 3/4/5 are the ambush party. EmSetFromList2 stores the
    # actual list index at actor+0x458. The house victim and all other entries
    # keep the room exemption. Per-actor flags are tested after this block.
    site = 0xa6548
    stock, _ = cb.assemble(['''cmp w9, #1
b.ne 0xa6560
ldrb w10, [x8]
cmp w10, #0
cset w10, eq
b 0xa6564
mov w10, wzr'''], site, {})
    code, _ = cb.assemble(['''ldrh w10, [x8]
cmp w10, #0x100
ldrb w10, [x19, #0x458]
sub w10, w10, #3
ccmp w10, #2, #0, eq
cset w10, hi
nop'''], site, {})
    assert len(code) == len(stock) and image[site:site+len(stock)] == stock
    image[site:site+len(code)] = code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('src', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('elf', type=Path)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    if args.src.resolve() == args.out.resolve():
        parser.error('source and output packages must differ')

    vanilla = pd.flat('main')
    expected = pd.apply('main', args.src)
    patch_opening_corpse_rule(expected)
    edits = [*LEGACY, *CAMERA_HANDOFF]
    edits.extend((site, old, _bl(site, MOD_DELTA + symbol(args.elf, name)))
                 for site, old, name in HOOKS)
    # Tail branch keeps the native layer caller in LR for the route check.
    fire_layer = 0x571504
    edits.append((fire_layer, 0x5403d721,
                  _bl(fire_layer, MOD_DELTA + symbol(args.elf, 'crm_handgun_fire_layer')) ^ 0x80000000))
    ease_tail = 0x5d2a24
    ease_hook = MOD_DELTA + symbol(args.elf, 'crm_action_ease_hook')
    edits.append((ease_tail, 0x17f1e8f0, _bl(ease_tail, ease_hook) ^ 0x80000000))
    for site, old, name in (
        (0x26b998, 0xeb09011f, 'crm_matilda_camera_class'),
        (0x349518, 0xeb09011f, 'crm_matilda_press_class'),
        (0x34f474, 0xeb0a011f, 'crm_matilda_lower_class'),
        (0x3ccca4, 0xeb09011f, 'crm_matilda_capture_class'),
    ):
        edits.append((site, old, _bl(site, MOD_DELTA + symbol(args.elf, name)) ^ 0x80000000))
    # PlMachineMove enters ready/4 after its real draw (327f28) before
    # returning to ready/0. Give it the same accepted 0,1,4 bounds as shotguns.
    edits.append((0x33f908, 0x35000470, 0xd503201f))
    camera_limit = 0x26e0c4
    target = MOD_DELTA + symbol(args.elf, 'crm_matilda_sight_camera')
    edits.append((camera_limit, 0x6b0d011f, _bl(camera_limit,target) ^ 0x80000000))
    edits.extend(RED9_HAND_LAYER)
    for site, old, name in ((0x1b2864, 0xf9400043, 'crm_ride_walk'),
                            (0x259828, 0x29402909, 'crm_ride_camera'),
                            (0x34aee4, 0x29400d02, 'crm_ride_lower'),
                            (0x612284, 0x29402909, 'crm_ride_knife'),
                            (0x5e2734, 0x29402d0a, 'crm_ride_interaction'),
                            (0x4fc914, 0xf9402823, 'crm_aim_chest'),
                            (0x501d74, 0xf9408484, 'crm_aim_next_joint'),
                            (0x5472b8, 0xf9402aa8, 'crm_recoil_chest'),
                            (0x5527c4, 0xf9402a96, 'crm_fire_chest'),
                            (0x55a244, 0x528a0789, 'crm_ready_grip_source'),
                            (0x586e64, 0x528a078c, 'crm_gun_view_measure_rig'),
                            (0x5ae788, 0x528a0788, 'crm_gun_early_view_rig'),
                            (0x60df28, 0x38686a88, 'crm_knife_capture_rig'),
                            (0x619cb8, 0x38696909, 'crm_knife_bound_rig'),
                            (0x632958, 0x38696909, 'crm_knife_press_rig'),
                            (0x5d3e14, 0x38686828, 'crm_frame_role'),
                            (0x5dac64, 0x38686828, 'crm_frame_role_again'),
                            (0x5df948, 0x38686928, 'crm_interaction_role'),
                            (0x5f12e8, 0x38696909, 'crm_restore_role'),
                            (0x24254, 0x14135c04, 'crm_ready_blend_first_beam'),
                            (0x519d14, 0xb9004d0c, 'crm_machine_draw_manual'),
                            (0x51dbb4, 0x3500310d, 'crm_ready_blend_handoff'),
                            (0x51d1c4, 0x710c01bf, 'crm_turn_gun_wait'),
                            (0x6162b4, 0x710c011f, 'crm_turn_knife_entry')):
        edits.append((site, old, _bl(site, MOD_DELTA + symbol(args.elf, name)) ^ 0x80000000))
    grip = MOD_DELTA + symbol(args.elf, 'crm_red9_grip')
    edits.append((RED9_GRIP_SITE, 0x540057A0, _bl(RED9_GRIP_SITE, grip) ^ 0x80000000))
    for site, old, new in edits:
        actual, = struct.unpack_from('<I', expected, site)
        assert actual == old, (hex(site), hex(actual), hex(old))
        if (site, old, new) in LEGACY and new != NOP:
            assert struct.unpack_from('<I', vanilla, site)[0] == new, hex(site)
        struct.pack_into('<I', expected, site, new)

    # The pad producer in subsdk0 seeds both weapons from the rendered view
    # on the press edge. Its common guard already checked primary action 0.
    sub = pd.apply('subsdk0', args.src)
    # The same Wep11 ready/4 check in the movement consumer precedes the
    # classifier above. Other routines/handlers still pass their own gates.
    assert struct.unpack_from('<I', sub, 0x3419ac)[0] == 0x54000800
    struct.pack_into('<I', sub, 0x3419ac, 0xd503201f)
    ready_site = 0x3419b4
    assert struct.unpack_from('<II', sub, ready_site) == (0x7100053f, 0x540007a8)
    ready_target = MOD_DELTA + symbol(args.elf, 'crm_sight_ready_step')
    struct.pack_into('<I', sub, ready_site, _bl(0x1cc0000 + ready_site, ready_target) ^ 0x80000000)
    ride_site = 0x341a84
    assert struct.unpack_from('<III', sub, ride_site) == (0xf9400109, 0x58fff30a, 0xea0a013f)
    ride_target = MOD_DELTA + symbol(args.elf, 'crm_ride_aim')
    struct.pack_into('<I', sub, ride_site, _bl(0x1cc0000 + ride_site, ride_target) ^ 0x80000000)
    assert struct.unpack_from('<III', sub, 0x341b6c) == (0x39445688, 0x71000d1f, 0x540007a8)
    struct.pack_into('<I', sub, 0x341b70, 0x7100111f)
    # Admit compatible playable rigs after the weapon-state and owner gates.
    # Movement speed, run/step selection and the upper-body reload stay native
    # to the existing dispatcher and the current player's motion bank.
    gait_site = 0x341d38
    assert struct.unpack_from('<III', sub, gait_site - 4) == (0x528a0788, 0x38686aa8, 0x350002e8)
    gait_target = MOD_DELTA + symbol(args.elf, 'crm_weapon_gait_hook')
    struct.pack_into('<I', sub, gait_site, _bl(0x1cc0000 + gait_site, gait_target))
    for site, old, name in ((0x341d2c, 0x94000021, 'crm_reload_step_hook'),
                            (0x341d94, 0xd63f0200, 'crm_reload_layer_hook')):
        assert struct.unpack_from('<I', sub, site)[0] == old
        struct.pack_into('<I', sub, site, _bl(0x1cc0000 + site, MOD_DELTA + symbol(args.elf, name)))

    # The private leg decoder visits bones 17..25. Only 20 and 24 are
    # multiples of four. A shared reload stride already steers its ankles,
    # so bypass the old pelvis/ankle rotation while still blending the clip.
    rtld = pd.apply('rtld', args.src)
    site = 0x1e84
    assert struct.unpack_from('<6I', rtld, site) == (
        0x7100471f, 0x540001c0, 0x7100531f, 0x54000060, 0x7100631f, 0x540001c1)
    rotation, _ = cb.assemble(['''ldr w8, [sp, #0x5f4]
tbnz w8, #3, 0x1ed0
cmp w24, #17
b.eq 0x1ec0
tst w24, #3
b.ne 0x1ed0'''], site, {})
    assert len(rotation) == 24
    rtld[site:site + 24] = rotation
    # The same decoder saves each joint before touching it. Packed costumes
    # address consecutive joints by stride and may leave the next link null.
    next_joint = 0x1fc4
    advance, _ = cb.assemble(['''ldrb w8, [x19, #9]
tbz w8, #5, linked
add x25, x25, #0x1f0
b 0x1e48
linked:
ldr x25, [x25, #0x108]
b 0x1e48'''], next_joint, {})
    assert struct.unpack_from('<I', rtld, 0x1e44)[0] == 0xf9408739
    assert next_joint + len(advance) <= cb.CAVES['rtld'][1]
    assert rtld[next_joint:next_joint + len(advance)] == bytes(len(advance))
    rtld[next_joint:next_joint + len(advance)] = advance
    struct.pack_into('<I', rtld, 0x1e44, _bl(0x1e44, next_joint) ^ 0x80000000)
    # A shared sprint keeps its forward running clip through a stick reversal.
    # During the turn its first few steps can point behind the torso.
    select_clip = next_joint + len(advance)
    select, _ = cb.assemble(['''ldr w10, [sp, #0x5f4]
and w10, w10, #12
cmp w10, #12
csel w8, wzr, w8, eq
str w8, [x21, #0xc]
b 0x1bf0'''], select_clip, {})
    assert struct.unpack_from('<I', rtld, 0x1bec)[0] == 0xb9000ea8
    assert select_clip + len(select) <= cb.CAVES['rtld'][1]
    assert rtld[select_clip:select_clip+len(select)] == bytes(len(select))
    rtld[select_clip:select_clip+len(select)] = select
    struct.pack_into('<I', rtld, 0x1bec, _bl(0x1bec, select_clip) ^ 0x80000000)
    changed = {'main': (vanilla, expected), 'subsdk0': (pd.flat('subsdk0'), sub),
               'rtld': (pd.flat('rtld'), rtld)}
    other_files = [f'{stem}.ips' for name, stem in pd.MODULES.items()
                   if name not in changed] + ['subsdk1']
    if not args.check:
        args.out.mkdir(parents=True, exist_ok=True)
        for name, (base, image) in changed.items():
            records = []
            for start, end in pd.diff_ranges(base, image, gap=0):
                for pos in range(start, end, 0xffff):
                    records.append((pos + 0x100, bytes(image[pos:min(pos + 0xffff, end)])))
            cb.write_ips(args.out / f'{pd.MODULES[name]}.ips', records)
        for filename in other_files:
            shutil.copy2(args.src / filename, args.out / filename)
    for name, (_, image) in changed.items():
        assert pd.apply(name, args.out) == image, name
    for filename in other_files:
        assert (args.out / filename).read_bytes() == (args.src / filename).read_bytes(), filename
    print('Independent six-axis aim patch: PASS')


if __name__ == '__main__':
    main()
