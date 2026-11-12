"""Read-only bounded CFG/liveness audit for the current pad hook continuation."""
from pathlib import Path
import sys,struct,json
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from capstone.arm64 import ARM64_OP_IMM
d=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
out=Path(__file__).parent
md=Cs(CS_ARCH_ARM64,CS_MODE_ARM);md.detail=True
start,end=0x260A9C,0x260CE0
insns={i.address:i for i in md.disasm(d[start:end],start)}
(out/'input-continuation.asm.txt').write_text('\n'.join(f'{i.address:08x} {i.bytes.hex()} {i.mnemonic} {i.op_str}' for i in insns.values())+'\n')
def reg(n):
    if n=='lr':return 'x30'
    if n=='fp':return 'x29'
    if n.startswith('w') and n[1:].isdigit():return 'x'+n[1:]
    if n[:1] in ('b','h','s','d','v','q') and n[1:].isdigit():return 'v'+n[1:]
    return n
reads={};writes={};edges={}
caller={f'x{i}' for i in range(18)}|{f'v{i}' for i in list(range(8))+list(range(16,32))}|{'nzcv','x30'}
external=[]
for pc,i in insns.items():
    r,w=i.regs_access();reads[pc]={reg(i.reg_name(x)) for x in r};writes[pc]={reg(i.reg_name(x)) for x in w}
    nxt=[pc+4]
    if i.mnemonic=='bl':
        dest=i.operands[0].imm
        assert dest in (0x240A00,0x4F7730)
        # Both exact callees are global getters: ADRP x8; LDR w0; RET.
        # Neither consumes any incoming argument or FP register.
        assert d[dest+8:dest+12]==bytes.fromhex('c0035fd6')
        reads[pc]=set();writes[pc]={'x0','x8','x30'}
    elif i.mnemonic in ('ret','br'):nxt=[]
    elif i.mnemonic=='b' or i.mnemonic.startswith('b.') or i.mnemonic in ('cbz','cbnz','tbz','tbnz'):
        dest=i.operands[-1].imm
        nxt=[dest] if i.mnemonic=='b' else [pc+4,dest]
    edges[pc]=nxt
    external.extend((pc,x) for x in nxt if x not in insns)
live={pc:set() for pc in insns}
for _ in range(1000):
    changed=False
    for pc in reversed(insns):
        # Sole external edge is the no-argument rumble routine after the
        # original complete caller-save frame epilogue. Its incoming scratch
        # values are not arguments; original callee-saves are restored by then.
        after=set().union(*(live[x] if x in live else set() if x==0x260D70 else {'EXTERNAL'} for x in edges[pc]))
        value=reads[pc]|(after-writes[pc])
        if value!=live[pc]:live[pc]=value;changed=True
    if not changed:break
report={'range':[hex(start),hex(end)],'hook_live_in':sorted(live[start]),
        'external_edges':[[hex(a),hex(b)] for a,b in external],
        'limits':['Bounded hook-to-epilogue continuation; only external edge is no-argument rumble tailcall 260D70',
                  'Two exact getter callees summarized from their three original instructions',
                  'SIMD aliases merged into full vector; non-argument callee-saved FP preservation must be maintained separately']}
(out/'input-live-audit.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
