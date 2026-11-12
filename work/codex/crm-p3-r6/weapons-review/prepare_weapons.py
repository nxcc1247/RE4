"""Produce reviewed source overlays for R6; only write inside weapons-review."""
from pathlib import Path
import json,hashlib,difflib
O=Path(__file__).resolve().parent
R6=O.parent
sha=lambda b:hashlib.sha256(b).hexdigest()
def replace(s,a,b):
    assert s.count(a)==1, a[:60]
    return s.replace(a,b)
def build():
    names=['aim-subsdk.S','shared-main.S','reload-main.S','camera-transition-wrappers.S']
    before={name:sha((R6/name).read_bytes()) for name in names}
    s=(R6/names[0]).read_text(encoding='utf-8')
    s=replace(s,'    cmp w8, #0x600\n    b.ne aim_fail\n    ldrb w8, [x2, #0x116]', '''    cmp w8, #0x600
    b.eq aim_r6_phase
    cmp w8, #0xb00
    b.ne aim_fail
    // The knife classifier below checks its native held predicate and substate.
aim_r6_phase:
    ldrb w8, [x2, #0x116]''')
    s=replace(s,'''aim_reload_phase:
    cmp w9, #3
    b.hi aim_fail''','''aim_reload_phase:
    cmp w9, #3
    b.ls aim_phase_ok
    cmp w9, #4
    b.ne aim_fail
    MAIN x8, 0x1265a28, x1
    ldr x8, [x8]
    MAIN x10, 0x3270f0, x1
    cmp x8, x10
    b.ne aim_fail''')
    # R5 pistol accepts ready sub4. MG's table has only two valid entries.
    s=replace(s,'    cmp w9, #4\n    b.eq aim_phase_ok\n    cmp w9, #1', '''    cmp w9, #4
    b.ne aim_r6_ready_normal
    MAIN x8, 0x1265a28, x1
    ldr x8, [x8]
    MAIN x10, 0x3270f0, x1
    cmp x8, x10
    b.eq aim_fail
    b aim_phase_ok
aim_r6_ready_normal:
    cmp w9, #1''')
    start=s.index('    MAIN x8, 0x124ec50, x1',s.index('aim_common:'))
    end=s.index('    mov w8, #0x5090',start)
    s=s[:start]+'''    stp x17, x30, [sp, #-16]!
    ldr w16, aim_r6_intent_delta
    add x16, x1, x16
    blr x16
    ldp x17, x30, [sp], #16
    cbz w11, aim_fail
'''+s[end:]
    s=replace(s,'aim_pointer:\n','aim_r6_intent_delta: .word r6_weapon_intent_delta\n\naim_pointer:\n')
    s=replace(s,'''    tst x9, #0x10
    csel x8, x8, xzr, ne''','''    cmp w11, #3
    csel x8, x8, xzr, ne''')
    s=replace(s,'    tbnz x8, #4, aim_publish\n    ldr s0, [x21, #0x158]', '''    cmp w11, #2
    b.ne aim_r6_original_edge
    tbz x9, #11, aim_r6_original_edge
    tbnz x8, #11, aim_publish
    b aim_r6_seed_view
aim_r6_original_edge:
    tbnz x8, #4, aim_publish
aim_r6_seed_view:
    ldr s0, [x21, #0x158]''')
    s=replace(s,'    tbnz x8, #4, aim_r4_speed_ready','    cmp w11, #3\n    b.ne aim_r4_speed_ready')
    s=replace(s,'    tbnz x8, #4, aim_r4_layer_flags_ready','    cmp w11, #3\n    b.ne aim_r4_layer_flags_ready')
    (O/names[0]).write_text(s,encoding='utf-8')
    for name,src,success,failure in [
      ('shared-main.S','    b.ne reload_r4_fail\n    ldr x8, [x0, #0x938]','r6_unheld_gun_ok','reload_r4_fail'),
      ('reload-main.S','    b.ne reload_r3_fallback\n    ldr x8, [x19, #0x938]','r6_entry_gun_ok','reload_r3_fallback'),
      ('camera-transition-wrappers.S','    b.ne camera_r5_class_hard\n    ldr x8, [x1, #0x938]','r6_camera_gun_ok','camera_r5_class_hard')]:
        s=(R6/name).read_text(encoding='utf-8')
        old_end=src.split('\n')[1]
        s=replace(s,src,f'''    b.eq {success}
    adrp x9, 0x335000
    add x9, x9, #0x1a0
    cmp x8, x9
    b.eq {success}
    adrp x9, 0x327000
    add x9, x9, #0xf0
    cmp x8, x9
    b.ne {failure}
{success}:
{old_end}''')
        if name=='shared-main.S':
            s=replace(s,'    cmp w2, #1\n    b.ne reload_r4_fail', '''    cmp w2, #0x404
    b.ne r6_unheld_check_ready
    adrp x8, 0x1265000
    ldr x8, [x8, #0xa28]
    adrp x9, 0x327000
    add x9, x9, #0xf0
    cmp x8, x9
    b.eq r6_unheld_gun_ok
    b reload_r4_fail
r6_unheld_check_ready:
    cmp w2, #1
    b.ne reload_r4_fail''')
        if name=='camera-transition-wrappers.S':
            s=replace(s,'    cmp w8, #6\n    b.ne camera_r5_class_hard', '''    cmp w8, #0xb
    b.eq camera_r6_knife
    cmp w8, #6
    b.ne camera_r5_class_hard''')
            s=replace(s,'    csel w13, w13, w14, eq\n    cmp w8, w13','''    csel w13, w13, w14, eq
    cmp w9, #4
    b.ne camera_r6_ordinary_limit
    cmp w8, #4
    b.ne camera_r6_ordinary_limit
    adrp x9, 0x1265000
    ldr x9, [x9, #0xA28]
    adrp x8, 0x327000
    add x8, x8, #0xF0
    cmp x9, x8
    b.eq camera_r5_class_held
    b camera_r5_class_hard
camera_r6_ordinary_limit:
    cmp w8, w13''')
            s=replace(s,'camera_r5_class_held:\n', '''    b camera_r5_class_held
camera_r6_knife:
    // Non-ordinary quick strike/attack/lower use their original action camera.
    ldr x8, [x1, #0x938]
    cbz x8, camera_r5_class_hard
    ldrsb w9, [x8, #0x4e]
    cmp w9, #0
    b.gt camera_r5_class_soft
    ldrb w8, [x1, #0x116]
    cmp w8, #1
    b.ne camera_r5_class_soft
    ldrb w8, [x1, #0x117]
    cmp w8, #1
    b.hi camera_r5_class_soft
    stp x16, x30, [sp, #-16]!
    bl 0x338330
    ldp x16, x30, [sp], #16
    cbz w0, camera_r5_class_soft
camera_r5_class_held:
''')
        (O/name).write_text(s,encoding='utf-8')
    after={name:sha((O/name).read_bytes()) for name in names+['weapon-main.S']}
    patch=[]
    for name in names:
        patch.extend(difflib.unified_diff((R6/name).read_text(encoding='utf-8').splitlines(True),(O/name).read_text(encoding='utf-8').splitlines(True),fromfile='a/'+name,tofile='b/'+name,n=3))
    (O/'weapon-overlay.patch').write_text(''.join(patch),encoding='utf-8')
    hooks={hex(pc):'r6_weapon_held_reload' for pc in (0x3271d0,0x32747c,0x335264,0x3354e8)}
    (O/'weapons-integration.json').write_text(json.dumps(dict(before=before,after=after,main_island='weapon-main.S',subsdk_alias={'r6_weapon_intent_delta':'isym[r6_weapon_intent]'},hooks=hooks,old_call_target='0x316b00'),indent=2)+'\n',encoding='utf-8')
    print(json.dumps(after))
if __name__=='__main__':build()
