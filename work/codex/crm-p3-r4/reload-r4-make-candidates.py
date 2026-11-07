"""Generate owned R4 extensions from frozen R3, never edit shared sources."""
from pathlib import Path
import hashlib,json
O=Path(__file__).resolve().parent;R3=O.parent/'crm-p3-r3'
moving=(R3/'moving-aim.S').read_text()
assert 'fmov s6, #30.0' in moving
moving=moving.replace('fmov s6, #30.0','fmov s6, w4')
moving=moving.replace('moving_deadzone2:   .word 0x44610000','moving_deadzone2:   .word 0x00000000')
moving=moving.replace('moving_fullscale:   .word 0x427c0000','moving_fullscale:   .word 0x45800000')
moving=moving.replace('    fmov s7, #16.0\n    fmul s7, s7, s7','    mov w8, #0x44000000\n    fmov s7, w8')
moving=moving.replace('// New tunable speed remains 30 world units/frame at dt=1 (not native speed).','// Speed policy: held aim30; unheld walk58/RUN140 are caller-selected WEP04 reference values.')
old='    ldr s4, [x1, #0x14c]'
assert moving.count(old)==1
moving=moving.replace(old,'''    // Optional frozen horizontal view vector, published before auto phase2.
    // x5 is always initialized by the caller; zero means actual G eye/target.
    cbz x5, moving_actual_view
    ldp s4, s5, [x5]
    b moving_view_ready
moving_actual_view:
    ldr s4, [x1, #0x14c]''')
old='    fsub s5, s7, s5\n    fmul s6, s4, s4'
assert moving.count(old)==1
moving=moving.replace(old,'    fsub s5, s7, s5\nmoving_view_ready:\n    fmul s6, s4, s4')
assert '0x44610000' not in moving and '0x427c0000' not in moving
moving='''// R4 interface extension: x4/w4 is a trusted finite positive float32 speed
// bit-pattern supplied by the caller (normal/aim/walk/run policy is external).
// x2 points to canonical radial-deadzoned signed axes fullscale4096; zero is
// stopped. Matrix/dt/camera/pose guards unchanged; finite local delta bound512.
// Parent MUST initialize w4 on every caller; this is not old ABI compatible.
// x5=optional readable {float viewX,viewZ};0 uses actual G. Frozen vector is
// used only for eligible owned auto-phase2 unheld reload; held aim always0.
'''+moving
(O/'reload-r4-movement-speed-candidate.S').write_text(moving)
layer=(R3/'layer-rtld.S').read_text()
layer=layer.replace('anim_max_distance: .word 0x43800000 // 256 world units/frame; teleports reset','anim_max_distance: .word 0x44000000 // finite512 world units/frame; teleports reset')
old='    add x22, x21, #0x40\n'
assert layer.count(old)==1
layer=layer.replace(old,old+'    str w3, [sp, #0x5f4]\n')
old='    csel x10, x10, x11, eq\n    ldr x23, [x8, x10]\n'
assert layer.count(old)==1
layer=layer.replace(old,'''    csel x10, x10, x11, eq
    // RUN bit2 supplied only by the qualified caller. Native run uses+30.
    // Keep existing backward clip/orientation while travel is still backward.
    ldr w11, [sp, #0x5f4]
    tbz w11, #2, anim_r4_clip_ready
    cbnz w9, anim_r4_clip_ready
    mov w10, #0x30
anim_r4_clip_ready:
    ldr x23, [x8, x10]
''')
layer='''// R4 extension: w3 = gate | analog_nonzero<<1 | qualified_RUN<<2.
// All original upper-body isolation, phase scaling, caches and native decoder
// remain unchanged. A forward RUN selects P+548 table offset30, exactly the
// original run handler30DB04..20; back mode retains existing backward40.
// Caller owns positive analog intent and never passes a RUN-only invalid gate.
'''+layer
(O/'reload-r4-layer-candidate.S').write_text(layer)
aim=(R3/'aim-subsdk.S').read_text()
old='''    cmp w9, w10
    b.ne aim_fail
aim_held_ok:'''
assert aim.count(old)==1
aim=aim.replace(old,'''    cmp w9, w10
    b.eq aim_held_ok
    // Native reload completion: exact 00/06/01/00, same last-free player.
    // Reload/ready consumers retain their original collision/weapon gate.
    ldr w9, [x2, #0x114]
    mov w10, #0x600
    movk w10, #1, lsl #16
    cmp w9, w10
    b.ne aim_fail
    MAIN x8, 0xb2c768, x1
    ldr x8, [x8]
    cmp x8, x2
    b.ne aim_fail
aim_held_ok:''')
old='''    ldr x8, [x22, #0x38]
    str x8, [x22, #0x40]'''
assert aim.count(old)==1
aim=aim.replace(old,'''    ldr x8, [x22, #0x38]
    // Ordinary reload camera owns right stick; native reload aim consumer
    // still gets our private zero vector instead of physical-left fallback.
    MAIN x9, 0x124ec50, x19
    ldr x9, [x9]
    tst x9, #0x10
    csel x8, x8, xzr, ne
    str x8, [x22, #0x40]''')
old='''    MAIN x3, 0x2b86a0, x19
    bl moving_aim'''
assert aim.count(old)==1
aim=aim.replace(old,'''    MAIN x3, 0x2b86a0, x19
    MAIN x8, 0x124ec50, x19
    ldr x8, [x8]
    mov x5, xzr // Every call initializes the optional frozen vector pointer.
    mov w4, #0x41f00000 // held aiming remains30
    tbnz x8, #4, aim_r4_speed_ready
    mov w4, #0x42680000 // unheld walk58, WEP04 reference
    tbz x8, #6, aim_r4_choose_view
    mov w4, #0x430c0000 // unheld RUN140, WEP04 reference
aim_r4_choose_view:
    // aim_gate already restricts unheld to reload4/sub0..3 or owned ready0.
    MAIN x9, 0xb2cc80, x19
    ldar w10, [x9] // Pairs camera phase2 release publication.
    cmp w10, #2
    b.ne aim_r4_speed_ready
    ldr x10, [x9, #8]
    cmp x10, x20
    b.ne aim_r4_speed_ready
    ldr w10, [x9, #0x18]
    cbz w10, aim_r4_speed_ready
    // Snapshot into unused caller stack slot; never pass a mutable live vector.
    ldr x10, [x9, #0x20]
    str x10, [sp, #0x38]
    ldar w10, [x9]
    cmp w10, #2
    b.ne aim_r4_speed_ready
    ldr x10, [x9, #8]
    cmp x10, x20
    b.ne aim_r4_speed_ready
    ldr w10, [x9, #0x18]
    cbz w10, aim_r4_speed_ready
    add x5, sp, #0x38
aim_r4_speed_ready:
    bl moving_aim''')
aim=aim.replace('    cmp w8, #900','    cmp w8, #0')
old='''    orr w3, w3, #1
    blr x16'''
assert aim.count(old)==1
aim=aim.replace(old,'''    orr w3, w3, #1
    MAIN x8, 0x124ec50, x19
    ldr x8, [x8]
    tbz x8, #6, aim_r4_layer_flags_ready
    tbnz x8, #4, aim_r4_layer_flags_ready
    orr w3, w3, #4
aim_r4_layer_flags_ready:
    blr x16''')
aim='''// Independent R4 dispatcher candidate based on frozenR3; root integrates.
// Root must stage canonical4096 private-left into state+30 before producer.
// New moving_aim ABI w4=float speed bits; layer gate bit2=unheld RUN.
// x5 optional frozen view vector only for unheld +owned eligible auto phase2.
// Exact owned unheld reload-ending ready0 allowed; other unheld ready rejected.
// Synthetic aim axes zero when unheld. Gyro consumers must use companion gate.
'''+aim
(O/'reload-r4-aim-candidate.S').write_text(aim)
gyro=(R3/'gyro-main.S').read_text()
old='gyro_load_check:\n    fabs s30, s31'
assert gyro.count(old)==1
gyro=gyro.replace(old,'''gyro_load_check:
    // Sampling may stay active outside aim; consumer is held-aim only.
    // Both common/alternate paths share this pure branch-only check.
    adrp x16, 0x124e000
    ldr x16, [x16, #0xc50]
    ubfx w16, w16, #4, #1
    cbz w16, gyro_load_return
    fabs s30, s31''')
(O/'reload-r4-gyro-candidate.S').write_text(gyro)
entry=(R3/'reload-main.S').read_text()
old='''    cmp x0, x19
    b.ne reload_r3_fallback'''
assert entry.count(old)==1
entry=entry.replace(old,old+'''
    // Shared R4 free gate also accepts active reload; entry remains ordinary.
    ldrb w8, [x19, #0x115]
    cmp w8, #3
    b.hi reload_r3_fallback''')
(O/'reload-r4-entry-candidate.S').write_text(entry)
out={'frozen_sources':{n:hashlib.sha256((R3/n).read_bytes()).hexdigest() for n in ('moving-aim.S','layer-rtld.S')},
     'generated':[p.name for p in (O/'reload-r4-movement-speed-candidate.S',O/'reload-r4-layer-candidate.S',O/'reload-r4-aim-candidate.S',O/'reload-r4-gyro-candidate.S',O/'reload-r4-entry-candidate.S')],
     'shared_edits':False}
(O/'reload-r4-extension-sources.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out,indent=2))
