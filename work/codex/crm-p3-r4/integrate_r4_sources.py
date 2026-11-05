"""Root-owned R4 assembly integration; no original/R3/package/device writes."""
from pathlib import Path
import json
O=Path(__file__).resolve().parent;P=O.parent/'crm-p3-r3'
def read(n,base=O):return(base/n).read_text(encoding='utf-8')
def write(n,s): (O/n).write_text(s,encoding='utf-8')
def replace(s,old,new):
 assert old in s,old
 return s.replace(old,new)

gate=read('reload-r4-gate-candidate.S').replace('reload_r4_gate:','crm_gate:')
wrap=read('shared-main.S',P).split('// Shared fixed-time angle reduction.')[1]
wrap='// Shared fixed-time angle reduction.'+wrap
wrap=wrap.replace('crm_flags_mask01: .word 0x14149060, 0x1064a002\n','').replace('crm_flags_mask23: .word 0x40008000, 0x00000800\n','')
write('shared-main.S',gate+'\n'+wrap)

inp=read('input-sdk.S',P)
inp=replace(inp,'MAIN x22, 0xB2C740, x25','MAIN x22, 0xB2C740, x25\nbl omni_normalize')
inp=replace(inp,'add x16, x25, #main_gate_hi, lsl #12\nadd x16, x16, #main_gate_lo\nblr x16','bl crm_gate')
start=inp.index('// Split B/KEY_RUN');end=inp.index('// Independent camera valid')
inp=inp[:start]+'''// Native B stays separate; owner-bound L3 latch survives unheld reload.
mov x0, x20
add x1, x22, #0x70
mov x2, x24
mov x3, x28
add x4, x22, #0x28
mov x5, x19
mov w6, #1
cbz x20, input_sprint_call
ldrb w8, [x20, #0x115]
cmp w8, #6
b.ne input_sprint_call
ldrb w8, [x20, #0x116]
cmp w8, #4
cset w6, eq
input_sprint_call:
bl sprint_r4_update
mov x28, x0
str x28, [x24, #0x18]
// Clear per-frame motion owner before publishing a newly validated amplitude.
adrp x8, 0xb2c000
str xzr, [x8, #0xc38]
'''+inp[end:]
inp=inp.replace('ldp w9, w10, [x19]','ldp w9, w10, [x22, #0x70]')
inp=replace(inp,'b.le input_unlock','b.le input_center')
inp=inp.replace('b.ne input_unlock','b.ne input_no_pin')
inp=inp.replace('MAIN x16, 0x654090, x25\nblr x16','bl 0x654090')
inp=replace(inp,'fmov s1, w23\nfsub s0, s0, s1','''// Manual input overrides automatic recentering. Left nonzero and gate are
// already established. Preserve the actual yaw S0 while checking right axes.
ldp w8, w9, [x22, #0x78]
cmp w8, #0
cneg w8, w8, lt
cmp w9, #0
cneg w9, w9, lt
cmp w8, #12
ccmp w9, #12, #2, ls
cset w0, ls
ubfx x8, x28, #6, #1
and w0, w0, w8
bl camera_r4_auto_reference
fmov s1, w23
fsub s0, s0, s1''')
inp=inp.replace('add x16, x25, #main_wrap_hi, lsl #12\nadd x16, x16, #main_wrap_lo\nblr x16','bl crm_wrap')
inp=replace(inp,'mov w9, #63\ncmp w23, #0\ncsel w9, w9, wzr, ne\nstp wzr, w9, [x19]','bl omni_forward')
inp=replace(inp,'input_invalidate:\n','''input_center:
mov w23, wzr
bl omni_forward
and x28, x28, #0xfffffffffffffff0
str x28, [x24, #0x18]
bl input_auto_clear
b input_unlock
input_invalidate:
bl input_auto_clear
''')
inp=replace(inp,'cbz w9, input_unlock','cbz w9, input_no_pin')
inp=replace(inp,'input_busy:\nclrex','''input_no_pin:
bl input_auto_clear
b input_unlock
input_busy:
clrex
bl input_auto_clear''')
inp=replace(inp,'cbnz w9, input_restore','cbnz w9, input_busy')
inp=replace(inp,'MAIN x16, 0x260aa0, x25\nbr x16','b 0x260aa0')
inp=replace(inp,'input_mag2: .word 0x44610000','''// Only our private recenter state; do not touch a lock owned by camera.
input_auto_clear:
adrp x8, 0xb2c000
str wzr, [x8, #0xc80]
str wzr, [x8, #0xc98]
ret
input_mag2: .word 0''')
write('input-main-islands.S',inp)

bridges=read('bridges-main.S',P)
bridges=replace(bridges,'    add x9, x9, #516\n    br x9','    b sdk_input')
a=bridges.index('physical_snapshot:');b=bridges.index('aim_pointer_legacy:')
bridges=bridges[:a]+bridges[b:]
write('bridges-main.S',bridges)

gyro=read('reload-r4-gyro-candidate.S')
gyro=replace(gyro,'    bl 0x25f680','''    // Reject stale capture/descriptor ownership when a native poll fails.
    adrp x19, 0xb2c000
    str xzr, [x19, #0xc00]
    str xzr, [x19, #0xc10]
    bl 0x25f680''')
gyro=replace(gyro,'    str x8, [x19, #0x20]','''    // R4 helpers moved in SDK: bind the exact revision before caching entry.
    ldr w9, [x8, #516]
    ldr w10, gyro_subsdk_signature
    cmp w9, w10
    b.ne gyro_poll_subsdk
    str x8, [x19, #0x20]''')
gyro=gyro.replace('0x334d5243','0x344d5243')
write('gyro-main.S',gyro)
write('reload-main.S',read('reload-r4-entry-candidate.S'))
write('sdk-r4-header.S','sdk_r4_magic: .word 0x344d5243\n')
write('rtld-resolver-sdk.S',read('rtld-resolver-sdk.S',P).replace('0x33525443','0x34525443'))

aim=read('reload-r4-aim-candidate.S').replace('0x334d5243','0x344d5243')
aim+='''
// Exact R4 SDK identity is verified by gyro_poll before this pointer is set.
// x19 still holds main base here; tail dispatch preserves aim_move's BL LR.
moving_aim:
    MAIN x16, 0xb2c7a0, x19
    ldr x16, [x16]
    cbz x16, moving_sdk_missing
    add x16, x16, #moving_sdk_delta
    br x16
moving_sdk_missing:
    ret
'''
write('aim-subsdk.S',aim)
write('moving-aim.S',read('reload-r4-movement-speed-candidate.S').replace('moving_aim:','moving_aim_sdk:'))
write('layer-rtld.S',read('reload-r4-layer-candidate.S'))
write('follow-subsdk.S',read('camera-r4-follow.S'))
camera=read('camera-p3.S',P)
camera=replace(camera,'camera_orbit:\n','camera_orbit:\n    bl camera_r4_auto_orbit\n')
camera=replace(camera,'camera_invalid:\n','''camera_invalid:
    adrp x8, 0xb2c000
    str wzr, [x8, #0xc80]
    str wzr, [x8, #0xc98]
''')
camera=replace(camera,'''    ldr x16, [x21, #0xA8]
    cbz x16, camera_pose_done
    add x16, x16, #follow_bridge_rtld_delta
    blr x16''','    bl rtld_follow_bridge')
write('camera-p3.S',camera)
print(json.dumps({'integrated_local_sources':True,'no_package_or_device':True}))
