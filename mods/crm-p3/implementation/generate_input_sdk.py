from pathlib import Path
import re
from asm_util import absolute
O=Path(__file__).parent
s=(O/'input-compact.S').read_text()
gate=s[s.index('crm_gate:\n'):s.index('// Required differential')]
(O/'shared-main.S').write_text(gate)
s=s[s.index('    bl crm_gate',s.index('input_hook:')):s.index('// Side-effect-free shared gate')]
# x25 is the ASLR main base established by the tiny main input gateway.
# Registers x20..28 are dead at this hook; x18/x19/x24/x29 and low d8..15 live.
calls={'crm_gate':'main_gate_offset','crm_wrap':'main_wrap_offset'}
out=['// Main input continuation relocated into SDK RX padding.','sdk_input:']
out += [absolute('x9',0xB2C780),'ldr x16, [x9, #0x28]','cbz x16, sdk_no_aim',
        'mov w0, #0','mov x1, x25','blr x16','cbz x0, sdk_no_aim',
        'and x28, x28, #0xfffffffffffffff0','str x28, [x24, #0x18]', 'sdk_no_aim:']
for raw in s.splitlines():
    line=raw.split('//',1)[0].strip()
    if not line:continue
    m=re.fullmatch(r'adrp (x\d+), (0x[0-9a-fA-F]+)',line)
    if m:out.append(absolute(m[1],int(m[2],16)));continue
    if line in ('bl crm_gate','bl crm_wrap'):
        out.extend([f'ldr w16, {calls[line[3:]]}','add x16, x25, x16','blr x16']);continue
    if line=='bl 0x654090':out.extend([absolute('x16',0x654090),'blr x16']);continue
    if line=='b 0x260aa0':out.extend([absolute('x16',0x260AA0),'br x16']);continue
    out.append(line)
out += ['input_mag2: .word 0x44610000','input_turn_rate: .word 0x3e4ccccd',
        'input_forward_limit: .word 0x3f9c28f6',
        'main_gate_offset: .word main_crm_gate', 'main_wrap_offset: .word main_crm_wrap']
(O/'input-sdk.S').write_text('\n'.join(out)+'\n')
print('Generated SDK input body and unchanged main gate/wrap; no patch emitted')
