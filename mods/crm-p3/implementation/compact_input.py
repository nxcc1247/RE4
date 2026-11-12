"""Derive an equivalent smaller P2 input shim after original-continuation audit."""
from pathlib import Path
import hashlib
here=Path(__file__).parent
source=here.parent/'crm-p2/input.S'
assert hashlib.sha256(source.read_bytes()).hexdigest()=='6cc859858d391fcb9b15082ceff55fe5ea7776ab042d00017b05b5d0936641b8'
s=source.read_text()
a=s.index('input_hook:\n'); b=s.index('    bl crm_gate',a)
s=s[:a]+'''// Internal hook contract: only x8/x19/x24/SP and original caller frame are
// live at 260A9C. Exact downstream getters take no arguments, and the original
// epilogue restores x19..28/x29/LR/d8/d9 before the no-argument rumble tailcall.
// All our calls preserve x18/x19/x24/x29 and d8..15 by AAPCS64. See live audit.
// x26/x27 keep FP state and x28 keeps intentional held input across BL calls.
input_hook:
    mov x28, x8
    mrs x26, fpcr
    mrs x27, fpsr

'''+s[b:]
s=s.replace('ldr x8, [sp, #0x40]','mov x8, x28').replace('str x8, [sp, #0x40]','mov x28, x8')
a=s.index('input_restore:\n');b=s.index('    ldr x9, [x24, #0x10]',a)
s=s[:a]+'''input_restore:
    msr fpcr, x26
    msr fpsr, x27
    mov x8, x28
'''+s[b:]
s=s.replace('// Exit: all GPR/SIMD/FP control/status state preserved except intentional x8;',
            '// Exit: live input registers and FP control/status preserved except intentional x8;')
s=s.replace('// x19/x24 are never modified; x20..x23 are private, saved temporaries.',
            '// x19/x24 are never modified; x20..x23/x26..x28 are dead-at-hook scratch.')
s=s.replace('// x18 is saved/restored, never used as a scratch register. All q0..q31 are\n// saved because AAPCS64 preserves only the LOW 64 bits of v8..v15 across BL.',
            '// x18 is never used as a scratch register. Callee-saved d8..15 are never modified;\n// no incoming FP scratch value is live in the audited continuation.')
(here/'input-compact.S').write_text(s,encoding='utf-8')
print('Generated input-compact.S; P2 unchanged')
