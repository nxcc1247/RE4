"""Generate only owned R5 candidate from the immutable R4 draw primitive."""
from pathlib import Path
import hashlib,json,sys
O=Path(__file__).parent;sys.path.insert(0,str(O))
from asm_util import assemble
r4=(O/'reticle-r4-main.S').read_text()
draw=r4[r4.index('// x0=G, x1=world point'):]
prefix='''// R5 ordinary center reference only; root owns final placement.
// Keep main+21D278 BL reticle_camera_tail, original BL FDB0 (CE CA F7 97).
// Remove R4 main+2E89F0 laser capture hook; restore original 00 43 00 91.
// No private state, laser endpoint, weapon/aim dispatcher, or epoch dependency.
reticle_camera_tail:
    stp x29, x30, [sp, #-16]!
    bl 0xfdb0
    bl reticle_update
    ldp x29, x30, [sp], #16
    ret

reticle_update:
    stp x29, x30, [sp, #-16]!
    adrp x8, 0x124e000
    ldr x8, [x8, #0xc50]
    tbnz x8, #4, reticle_done // hide on aim press even before native state changes
    tbnz x8, #6, reticle_done // actual final KEY_RUN / sprint
    bl crm_gate
    cbz x0, reticle_done
    ldrb w8, [x0, #0x115]
    cmp w8, #3 // no native aim state even after release; no unheld reload bridge
    b.hi reticle_done
    mov x0, x1
    add x1, x0, #0x158 // final native camera target projects to center
    bl reticle_draw
reticle_done:
    ldp x29, x30, [sp], #16
    ret

'''
source=prefix+draw;(O/'reticle-r5-main.S').write_text(source)
code,syms=assemble([source],0x2300000,{'crm_gate':0x2370000})
out={'source_sha256':hashlib.sha256((O/'reticle-r5-main.S').read_bytes()).hexdigest(),'code_bytes':len(code),'previous_bytes':728,'saved_contiguous_bytes':728-len(code),'private_state_bytes':0,'freed_state':['main+B2CC40','main+B2CC70'],'remove_hook':{'flat':'0x2E89F0','ips':'0x2E8AF0','restore_original':'00430091'},'keep_hook':{'flat':'0x21D278','ips':'0x21D378','original':'cecaf797','target':'reticle_camera_tail','kind':'BL'},'primitive_unchanged':True}
(O/'hud-r5-candidate.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
