"""Apply reviewed R3 candidates only inside this unfrozen R3 directory."""
from pathlib import Path
import json,hashlib
O=Path(__file__).parent
assert O.name=='crm-p3-r3' and not (O/'FROZEN.json').exists()
def read(n):return (O/n).read_text(encoding='utf-8')
def write(n,s):(O/n).write_text(s,encoding='utf-8')
def once(s,a,b):
 assert s.count(a)==1,(a,s.count(a))
 return s.replace(a,b)

camera=read('camera-p3.S')
start=camera.index('camera_rotate:');end=camera.index('    // Temporarily override',start)
camera=camera[:start]+read('camera-r3-upright.S')+'\n'+camera[end:]
camera=once(camera,'// INSERT_R1_FRAMING','''    // All four modules are identity-bound; absent RTLD keeps original pose.
    ldr x16, [x21, #0xA8]
    cbz x16, camera_pose_done
    blr x16
    cbz w0, camera_pose_done''')
camera=once(camera,'ldr x16, [x21, #0x60]','ldr x16, [x21, #0x68]')
camera=once(camera,'#follow_sdk_delta','#follow_bridge_subsdk_delta')
write('camera-p3.S',camera+'\n'+read('camera-r3-postcollision.S'))
write('follow-subsdk.S',read('camera-r3-follow.S'))
write('follow-subbridge.S',read('follow-sdk-bridge.S').replace('sdk_follow_bridge:','sub_follow_bridge:').replace('sdk_follow_missing','sub_follow_missing'))
write('orbit-rtld.S',read('orbit-r3-standalone.S'))
write('ground-rtld.S',read('ground-r3-heel-candidate.S'))
write('reload-main.S',read('reload-r3-entry-candidate.S').replace('bl main_crm_gate','bl crm_gate'))
sdk=read('reload-r3-input-sdk-compact-candidate.S')
sdk=once(sdk,'mov x21, x1','''mov x21, x1
// Split B/KEY_RUN before native pressed/released/repeat computation.
and x28, x28, #0xffffffffffffffbf
cbz x20, sprint_r3_done
ldp w8, w9, [x19]
mul w8, w8, w8
madd w8, w9, w9, w8
cmp w8, #900
b.le sprint_r3_done
ldp w8, w9, [x19, #0x10]
bic w9, w9, w8
tbnz w9, #15, sprint_r3_on
ldr x8, [x24, #0x10]
tbnz x8, #18, sprint_r3_done
tbz x8, #6, sprint_r3_done
sprint_r3_on:
orr x28, x28, #0x40
sprint_r3_done:
str x28, [x24, #0x18]''')
write('input-sdk.S',sdk)

gyro=read('gyro-main.S')
gyro=once(gyro,'gyro_poll_return:\n','''gyro_poll_return:
    // Permanent lazy-resolver slot, proven original RTLD+15D4.
    // Signature/version belongs to this four-module bundle; cache only on match.
    ldr x8, [x19, #0x68]
    cbnz x8, gyro_poll_finish
    adrp x8, 0xb24000
    ldr x8, [x8, #0xce0]
    cbz x8, gyro_poll_finish
    ldr w9, [x8, #0x3cc]
    ldr w10, gyro_rtld_signature
    cmp w9, w10
    b.ne gyro_poll_finish
    add x8, x8, #0x3d0
    str x8, [x19, #0x68]
gyro_poll_finish:
''')
gyro+='\ngyro_rtld_signature: .word 0x33525443 // CTR3\n'
write('gyro-main.S',gyro)

bridges=read('bridges-main.S')+'''
// Original IK query always retains its original fallback.
ground_mainbridge:
    adrp x16, 0xb2c000
    ldr x16, [x16, #0x7e8]
    cbz x16, ground_bridge_missing
    adrp x17, 0
    add x16, x16, #ground_rtld_delta
    br x16
ground_bridge_missing:
    b 0x82b0

// Called at original MotionMove2B8098, directly before its final leg IK.
// x19 remains native P and x0 is replayed for the original continuation.
layer_mainbridge:
    stp x29, x30, [sp, #-16]!
    adrp x1, 0
    mov x2, x19
    adrp x16, 0xb2c000
    ldr x16, [x16, #0x7a8]
    cbz x16, layer_bridge_done
    mov w0, #3
    blr x16
layer_bridge_done:
    mov x0, x19
    ldp x29, x30, [sp], #16
    ret
'''
write('bridges-main.S',bridges)

aim=read('aim-subsdk.S')
aim=once(aim,'aim_dispatch:\n','aim_dispatch:\n    cmp w0, #3\n    b.eq aim_move\n')
aim=once(aim,'aim_move:\n    stp x29, x30, [sp, #-0x40]!','aim_move:\n    stp x29, x30, [sp, #-0x40]!\n    str x23, [sp, #0x30]\n    mov w23, w0')
aim=once(aim,'    b.ne aim_move_done\n    ldp w8, w9, [x22, #0x60]','    b.ne aim_move_done\n    cmp w23, #3\n    b.eq aim_layer_call\n    ldp w8, w9, [x22, #0x60]')
aim=once(aim,'    bl moving_aim\naim_move_done:','''    bl moving_aim
    b aim_move_done
aim_layer_call:
    ldr x16, [x22, #0x68]
    cbz x16, aim_move_done
    add x16, x16, #layer_rtld_delta
    mov x0, x20
    mov x1, x19
    add x2, x22, #0x100
    blr x16
aim_move_done:
    ldr x23, [sp, #0x30]''')
write('aim-subsdk.S',aim)
identity=json.loads(read('gyro-modules.json'));identity['rtld']=json.loads(read('rtld-r3-audit.json'))['rtld']
write('modules-r3.json',json.dumps(identity,indent=2)+'\n')
print('R3 source scaffold integrated; build intentionally requires completed layer-rtld.S.')
