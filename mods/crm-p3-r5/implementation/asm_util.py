from pathlib import Path
import sys,re,struct
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from keystone import Ks,KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
def assemble(sources,origin,aliases=None):
    aliases=aliases or {}; lines=[f'.equ {k}, {v:#x}' for k,v in aliases.items()];syms=dict(aliases);pc=origin
    for source in sources:
        expanded=[]
        for raw in source.splitlines():
            stripped=raw.split('//',1)[0].strip()
            if stripped.startswith('MAIN '):
                reg,offset,base=[v.strip() for v in stripped[5:].split(',')]
                expanded.extend(absolute(reg,int(offset,0),base).splitlines())
            else:expanded.append(raw)
        for raw in expanded:
            line=raw.split('//',1)[0].strip()
            if not line or line.startswith(('.text','.global','.p2align')):continue
            if ':' in line:
                label,line=line.split(':',1);assert label not in syms,label
                syms[label]=pc;lines.append(label+':');line=line.strip()
            if not line:continue
            assert not line.startswith('.') or line.startswith('.word '),line
            pc+=4*(len(line[6:].split(',')) if line.startswith('.word ') else 1)
            lines.append(line)
    try: code=bytes(Ks(KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN).asm('\n'.join(lines),addr=origin)[0])
    except Exception:
        Path(__file__).with_name('failed-assembly.txt').write_text('\n'.join(lines));raise
    assert len(code)==pc-origin,(len(code),pc-origin)
    return code,syms
def absolute(reg,offset,base='x25'):
    # Equivalent modulo-2^64 address formation, no NZCV changes. Each ADD's
    # immediate is independently encodable. Preserve the legacy fallback for
    # aliased source/destination registers; all seven current uses are distinct.
    if 0 <= offset <= 0xffffff and reg != base:
        return f'add {reg}, {base}, #{offset>>12}, lsl #12\nadd {reg}, {reg}, #{offset&4095}'
    return f'movz {reg}, #{offset&65535}\nmovk {reg}, #{offset>>16}, lsl #16\nadd {reg}, {base}, {reg}'
