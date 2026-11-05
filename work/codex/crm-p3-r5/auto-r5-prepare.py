"""Create owned R5 candidates only; root integrates and allocates."""
from pathlib import Path
import hashlib,json,difflib,sys
O=Path(__file__).parent;R4=O.parent/'crm-p3-r4'
sys.path[:0]=[str(O),r'D:\RE4\work\codex\pydeps']
from asm_util import assemble
auto=(R4/'camera-r4-auto.S').read_text()
auto=auto.replace('// +20 sin(referenceYaw), +24 cos(referenceYaw), +28..2F reserved.', '// +20 sin(referenceYaw), +24 cos(referenceYaw), +28 active entry left angle,\n// +2C input-owned consecutive transient-gap count (max8).')
auto=auto.replace('    str w0, [x8, #0x18]', '    str wzr, [x8, #0x2C]\n    str w0, [x8, #0x18]')
auto=auto.replace('camera_r4_ref_reset:\n    str wzr, [x8]', 'camera_r4_ref_reset:\n    str xzr, [x8, #0x28]\n    str wzr, [x8]')
auto=auto.replace('camera_r4_auto_reset:\n    str wzr, [x3]', 'camera_r4_auto_reset:\n    str xzr, [x3, #0x28]\n    str wzr, [x3]')
old='''    ldr s0, [x8, #0x14]
    ret
camera_r4_ref_owner:'''
new='''    // Same stick keeps its pre-orbit world intent. A deliberate angular
    // change uses the CURRENT published screen basis without a neutral step.
    // Compare to the entry angle, not previous frame, so slow steering counts.
    mrs x9, fpsr
    stp x9, x30, [sp, #-16]!
    fmov s0, w23
    ldr s1, [x8, #0x28]
    fsub s0, s0, s1
    bl crm_wrap
    fabs s0, s0
    ldr s1, auto_r5_steer_threshold
    fcmp s0, s1
    ldp x9, x30, [sp], #16
    msr fpsr, x9
    b.hi auto_r5_reference_steer
    ldr s0, [x8, #0x14]
    ret
auto_r5_reference_steer:
    ldr s0, [x8, #0x1C]
    b camera_r4_ref_reset
camera_r4_ref_owner:'''
assert old in auto;auto=auto.replace(old,new)
auto=auto.replace('    ldr s0, [x3, #0x14]\n    ldr s1, [x26, #0xB4]', '    ldr s0, [x3, #0x14]\n    str s0, [x3, #0x28]\n    ldr s1, [x26, #0xB4]')
auto=auto.replace('75 units are 2.5 seconds','30 units are 1 second').replace('camera_r4_delay: .word 0x42960000','camera_r4_delay: .word 0x41F00000')
auto+='\n// 0.08 rad (4.58 deg) cumulative angular change; amplitude-only noise keeps intent.\nauto_r5_steer_threshold: .word 0x3DA3D70A\n'
inp=(R4/'input-main-islands.S').read_text()
old='''input_no_pin:
bl input_auto_clear
b input_unlock
input_busy:
clrex
bl input_auto_clear
input_restore:'''
new='''input_no_pin:
// A transient pin/snapshot gap must not turn a fixed stick into tank steering.
bl input_r5_hold_heading
cbnz w0, input_unlock
bl input_auto_clear
b input_unlock
input_busy:
clrex
bl input_r5_hold_heading
cbnz w0, input_restore
bl input_auto_clear
input_restore:'''
assert old in inp;inp=inp.replace(old,new)
inp=inp.replace('str wzr, [x8, #0xc98]\nret', 'str wzr, [x8, #0xc98]\nstr xzr, [x8, #0xca8]\nret')
inp+='''
// Transient-gap fallback, existing active episode only. Do not touch phase,
// camera targets, epoch or a lock held by another thread. Input wrapper already
// owns complete caller-save/FP protection. x20=P iff current common gate passed.
// Return w0=1 if native direction was made safe; w0=0 requests normal hard reset.
// Clobbers x0,x8..10,x17,s0..3,NZCV; sets w23 forward and x28 held output.
// x23/x28 belong to the already-saved enclosing input wrapper, not AAPCS calls.
input_r5_hold_heading:
    mov w0, wzr
    cbz x20, auto_r5_hold_return
    tbz x28, #6, auto_r5_hold_return
    adrp x8, 0xB2C000
    add x8, x8, #0xC80
    ldar w9, [x8]
    cmp w9, #2
    b.ne auto_r5_hold_return
    ldr x9, [x8, #8]
    cmp x9, x20
    b.ne auto_r5_hold_return
    ldr w9, [x8, #0x18]
    cbz w9, auto_r5_hold_return
    ldp w9, w10, [x22, #0x70]
    orr w9, w9, w10
    cbz w9, auto_r5_hold_return
    ldp w9, w10, [x22, #0x78]
    cmp w9, #0
    cneg w9, w9, lt
    cmp w10, #0
    cneg w10, w10, lt
    cmp w9, #12
    ccmp w10, #12, #2, ls
    b.hi auto_r5_hold_return
    // Input owns this diagnostic counter; it is not a camera target or lock.
    // At most8 consecutive input gaps. A successful reference read clears it.
    ldr w9, [x8, #0x2C]
    cmp w9, #8
    b.hs auto_r5_hold_return
    add w9, w9, #1
    str w9, [x8, #0x2C]
    mov x17, x30
    and x28, x28, #0xfffffffffffffff0
    orr x28, x28, #1
    str x28, [x24, #0x18]
    mov w23, #1
    bl omni_forward
    mov x30, x17
    mov w0, #1
auto_r5_hold_return:
    ret
'''
# Ordinary movement's previous gain .25 and cap .2 could not track rapid turns.
# Keep the original neutral-until-facing threshold, with a time-scaled filter.
# Deliberately keep MUL+FMADD order explicit; these are the exact tested words.
gain='''// Padé [2/2] for 1-exp(-ln(2)*dt): half error at dt=1, zero at dt=0.
// Finite dt has already been clamped to [0,3]. No new libm call or FP mode.
ldr s1, movement_r5_ln2
fmul s2, s5, s1
fmov s1, #6.0
fmul s6, s2, s1
fmadd s6, s2, s2, s6
fmov s1, #12.0
fadd s6, s6, s1
fmul s1, s2, s1
fdiv s1, s1, s6
fmul s4, s0, s1
'''
assert 'fmov s1, #0.25\nfmul s4, s0, s1\n' in inp
inp=inp.replace('fmov s1, #0.25\nfmul s4, s0, s1\n','')
inp=inp.replace('ldr s1, input_turn_rate',gain+'ldr s1, input_turn_rate')
inp=inp.replace('input_turn_rate: .word 0x3e4ccccd','input_turn_rate: .word 0x3f19999a')
inp+='\nmovement_r5_ln2: .word 0x3f317218\n'
for name,old,new in [('auto-r5-candidate.S',(R4/'camera-r4-auto.S').read_text(),auto),('movement-r5-input-candidate.S',(R4/'input-main-islands.S').read_text(),inp)]:
    (O/name).write_text(new,encoding='utf-8')
    (O/(name+'.diff')).write_text(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='frozen-R4',tofile=name)),encoding='utf-8')
aliases=json.loads((R4/'integrated-main-symbols.json').read_text())
aliases.update(json.loads((R4/'r4-islands.json').read_text())['symbols'])
aliases.update(crm_atan2f=0x654090,crm_sinf=0x654060,crm_cosf=0x654050)
for n,a in [('auto-r5-candidate.S',0x1c40000),('movement-r5-input-candidate.S',0x1c41000)]:
    source=(O/n).read_text()
    labels={line.split(':',1)[0].strip() for raw in source.splitlines() if ':' in (line:=raw.split('//')[0].strip())}
    code,sym=assemble([source],a,{k:v for k,v in aliases.items() if k not in labels})
    aliases.update({k:sym[k] for k in labels})
    (O/(n+'.bin')).write_bytes(code)
    (O/(n+'.symbols.json')).write_text(json.dumps(sym,indent=2)+'\n')
    print(n,len(code),hashlib.sha256((O/n).read_bytes()).hexdigest())
