"""Derive the R4 assembly sources from a pristine copy of the R3 sources."""
import shutil, sys
from pathlib import Path

r3, r4 = Path(sys.argv[1]), Path(sys.argv[2])
if r4.exists():
    shutil.rmtree(r4)
shutil.copytree(r3, r4)


def edit(name, pairs):
    path = r4 / name
    text = path.read_text(encoding='utf-8').replace('\r\n', '\n')
    for old, new in pairs:
        assert text.count(old) == 1, (name, old)
        text = text.replace(old, new)
    path.write_text(text, encoding='utf-8', newline='\n')


edit('input-sdk.S', [
    ('''cbz x20, sprint_r3_done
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
str x28, [x24, #0x18]
''', '''// R4: sprint intent moved to main (sprint-main.S); B no longer touches it.
add x16, x25, #main_sprint_hi, lsl #12
add x16, x16, #main_sprint_lo
blr x16
str x28, [x24, #0x18]
'''),
    # Turn faster and start walking earlier, so reversing the stick does not
    # stand still for about a third of a second.
    ('fmov s1, #0.25\nfmul s4, s0, s1\n', 'fmov s1, #0.375\nfmul s4, s0, s1\n'),
    ('input_turn_rate: .word 0x3e4ccccd', 'input_turn_rate: .word 0x3eb33333'),
    ('input_forward_limit: .word 0x3f9c28f6', 'input_forward_limit: .word 0x3ff5c28f'),
])

edit('moving-aim.S', [
    ('''    fmov s6, #30.0
    fmul s3, s3, s6
''', '''    // R4: sprint intent (main+B2C7F8, next to the left-stick pair) doubles the
    // speed, so reloading while sprinting moves at 60 instead of 30 units/frame.
    ldr w8, [x2, #8]
    cbz w8, moving_speed_ready
    fadd s3, s3, s3
moving_speed_ready:
    fmov s6, #30.0
    fmul s3, s3, s6
'''),
])

(r4 / 'sprint-main.S').write_text('''// R4 sprint intent. Called from sdk_input with KEY_RUN already cleared in x28.
// In: x19=pad, x20=crm_gate result (0 = not ordinary gameplay), x22=main+B2C740.
// State: main+B2C7F8 = latch frames left, 0 = no intent. Loader-zeroed, was reserved.
// Clobbers x8,x9,x10 and NZCV only. No FP, no stack.
//
// Ends on: stick centered for 8 frames, aim, or any gate failure except reload.
// Survives: B, a refused reload, a real reload, a quick flick through center.
sprint_r4:
    ldr w10, [x22, #0xb8]
    cbz x20, sprint_r4_gatefail
    ldp w8, w9, [x19, #0x10]
    bic w9, w9, w8
    tbz w9, #15, sprint_r4_noedge
    mov w10, #8
sprint_r4_noedge:
    cbz w10, sprint_r4_ret
    ldp w8, w9, [x19]
    mul w8, w8, w8
    madd w8, w9, w9, w8
    cmp w8, #900
    sub w10, w10, #1
    b.le sprint_r4_store
    mov w10, #8
    orr x28, x28, #0x40
sprint_r4_store:
    str w10, [x22, #0xb8]
sprint_r4_ret:
    ret
sprint_r4_gatefail:
    // crm_gate also fails during reload (move 06, phase 04): keep intent there only.
    adrp x8, 0x113b000
    ldr x8, [x8, #0x398]
    cbz x8, sprint_r4_clear
    ldr w8, [x8, #0x114]
    ubfx w8, w8, #8, #16
    cmp w8, #0x406
    b.eq sprint_r4_ret
sprint_r4_clear:
    str wzr, [x22, #0xb8]
    ret
''', encoding='utf-8', newline='\n')
print('R4 sources written to', r4)
