"""Read-only full-main reference audit of RET/12-zero/function alignment gaps.
No patch allocation or shared writes. Candidate/evidence, not a proof against
unknown computed control flow. Uses full text Capstone with skipdata enabled.
"""
from pathlib import Path
import bisect, hashlib, json, re, struct, sys
sys.path[:0]=[r'D:\RE4\work\codex\pydeps',r'D:\RE4\tools']
import nso_tool
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM,CS_OP_REG,CS_OP_IMM,CS_OP_MEM
O=Path(__file__).resolve().parent
raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
assert hashlib.sha256(raw).hexdigest()=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
h,img,rep=nso_tool.unpack(Path(r'D:\RE4\game\upd_exefs\main').read_bytes())
assert img==raw
textend=h['segments'][0]['mem_size']
def terminal(pc):
    op=struct.unpack_from('<I',raw,pc)[0]
    if op==0xd65f03c0:return True
    if op>>26 != 0b000101:return False
    imm=op&0x3ffffff
    if imm&0x2000000:imm-=0x4000000
    target=pc+4*imm
    return 0<=target<textend and target%16==0 and not pc<target<=pc+12

gaps=[a for a in range(0x1004,textend-12,16)
      if raw[a:a+12]==bytes(12) and terminal(a-4)]
entries={a+12:a for a in gaps}
records={a:{'start':a,'end':a+12,'size':12,'original_hex':raw[a:a+12].hex(),
            'ret_pc':a-4,'ret_hex':raw[a-4:a].hex(),'next_entry':a+12,
            'hits':[],'entry_refs':[]} for a in gaps}

def overlaps(target,size=1):
    # At most two gaps can be touched by these short fixed-size memory operations.
    i=max(0,bisect.bisect_right(gaps,target)-1)
    while i<len(gaps) and gaps[i]<target+max(1,size):
        a=gaps[i]
        if a+12>target:yield a
        i+=1
def ref(kind,pc,target,size=1,description=''):
    for a in overlaps(target,size):
        records[a]['hits'].append(dict(kind=kind,source=pc,target=target,size=size,description=description))
    if target in entries:
        r=records[entries[target]]
        r['entry_refs'].append(dict(kind=kind,source=pc,description=description))

mod=struct.unpack_from('<I',raw,4)[0]
assert raw[mod:mod+4]==b'MOD0'
dynoff=mod+struct.unpack_from('<i',raw,mod+4)[0]
dynamic={}
for a in range(dynoff,len(raw)-16,16):
    tag,value=struct.unpack_from('<qQ',raw,a)
    if tag==0:break
    dynamic[tag]=value
count=struct.unpack_from('<I',raw,dynamic[4]+4)[0]
symbols=[]
for i in range(count):
    p=dynamic[6]+i*dynamic[11]
    no,info,other,shndx,value,size=struct.unpack_from('<IBBHQQ',raw,p)
    n=dynamic[5]+no;name=raw[n:raw.index(0,n)].decode(errors='replace')
    symbols.append((shndx,value,size,name))
    if shndx:ref('defined_dynsym',p,value,max(1,size),name)
relocations=0
for start,size in ((dynamic.get(7,0),dynamic.get(8,0)),(dynamic.get(23,0),dynamic.get(2,0))):
    for p in range(start,start+size,24):
        dest,info,addend=struct.unpack_from('<QQq',raw,p)
        kind=info&0xffffffff;symbol=info>>32;relocations+=1
        ref('relocation_destination',p,dest,8,f'type={kind}')
        ref('relocation_addend',p,addend,1,f'type={kind}')
        if symbol<len(symbols) and symbols[symbol][0]:
            ref('defined_symbol_plus_addend',p,symbols[symbol][1]+addend,1,symbols[symbol][3])

# Scan all flat-image aligned pointer values, including text/literal pools and data.
for p in range(0,len(raw)-7,8):
    value=struct.unpack_from('<Q',raw,p)[0]
    if 0x200000<=value<0x500010:ref('aligned_u64_pointer',p,value)
# Extra conservative absolute-u32 scan; relative computed tables remain unknown.
for p in range(0,len(raw)-3,4):
    value=struct.unpack_from('<I',raw,p)[0]
    if 0x200000<=value<0x500010:ref('aligned_u32_value',p,value)

c=Cs(CS_ARCH_ARM64,CS_MODE_ARM);c.detail=True;c.skipdata=True
known={};instructions=0;skipped=0;lastend=0;bounded_window=96
def key(reg):
    name=c.reg_name(reg)
    return 'x'+name[1:] if name.startswith('w') else name
def width(ins):
    # Conservatively bound all loads/stores/prefetches to at least16 bytes;
    # paired/SIMD-structure operations to64. False positives exclude candidates.
    return 64 if ins.mnemonic.startswith(('ldp','stp','ld1','ld2','ld3','ld4','st1','st2','st3','st4')) else 16
for ins in c.disasm(raw[:textend],0):
    lastend=ins.address+ins.size;instructions+=1
    if ins.id==0:skipped+=1;known.clear();continue
    known={k:v for k,v in known.items() if ins.address-v[1]<=bounded_window}
    mnemonic=ins.mnemonic;ops=ins.operands
    desc=f'{mnemonic} {ins.op_str}'
    # Last immediate operand is the target for conditional test/compare branches.
    if mnemonic in ('b','bl','adr') or mnemonic.startswith(('b.','cb','tb')):
        immediates=[o.imm for o in ops if o.type==CS_OP_IMM]
        if immediates:ref('direct_branch_or_adr',ins.address,immediates[-1],1,desc)
    if mnemonic.startswith(('ldr','ldrsw','prfm')) and len(ops)>1 and ops[-1].type==CS_OP_IMM:
        ref('literal_load',ins.address,ops[-1].imm,width(ins),desc)
    for op in ops:
        if op.type==CS_OP_MEM:
            k=key(op.mem.base)
            if k in known and not op.mem.index:
                ref('bounded_adrp_memory',ins.address,known[k][0]+op.mem.disp,width(ins),desc)
    assigned={}
    if len(ops)>1 and ops[0].type==CS_OP_REG:
        dst=key(ops[0].reg)
        if mnemonic in ('adr','adrp') and ops[1].type==CS_OP_IMM:
            assigned[dst]=(ops[1].imm,ins.address)
        elif mnemonic in ('add','sub') and len(ops)==3 and ops[1].type==CS_OP_REG and ops[2].type==CS_OP_IMM:
            src=key(ops[1].reg)
            if src in known:
                value=ops[2].imm<<ops[2].shift.value
                assigned[dst]=(known[src][0]+(value if mnemonic=='add' else -value),known[src][1])
        elif mnemonic=='mov' and ops[1].type==CS_OP_REG and key(ops[1].reg) in known:
            assigned[dst]=known[key(ops[1].reg)]
    for reg in ins.regs_access()[1]:known.pop(key(reg),None)
    known.update(assigned)
    for target,origin in assigned.values():
        # ADRP is just a page base, not by itself an object reference.
        if mnemonic!='adrp':ref('bounded_adrp_address',ins.address,target,1,desc)
    if mnemonic in ('b','br','blr','bl','ret','eret'):known.clear()
assert lastend==textend,(hex(lastend),hex(textend))

c.detail=False
contexts=[]
for a,r in records.items():
    following=list(c.disasm(raw[a+12:a+44],a+12))
    valid=bool(following and following[0].id and following[0].mnemonic!='udf')
    r['next_instructions']=[f'{i.address:08X} {i.bytes.hex()} {i.mnemonic} {i.op_str}' for i in following]
    strong_refs=[v for v in r['entry_refs'] if v['kind'] in ('direct_branch_or_adr','defined_dynsym','relocation_addend','defined_symbol_plus_addend','aligned_u64_pointer')]
    r['next_entry_valid_instruction']=valid
    r['next_entry_reference_confirmed']=bool(strong_refs)
    r['eligible']=not r['hits'] and valid and bool(strong_refs)
    contexts.append(f'GAP {a:08X}..{a+12:08X} eligible={r["eligible"]} hits={len(r["hits"])} entryrefs={len(r["entry_refs"])}')
    contexts.extend(f'{i.address:08X} {i.bytes.hex()} {i.mnemonic} {i.op_str}' for i in c.disasm(raw[a-32:a+44],a-32))
    contexts.append('')
eligible=[a for a,r in records.items() if r['eligible']]
out={'original_main_sha256':hashlib.sha256(raw).hexdigest(),'text_size':textend,
     'build_id':h['build_id'],'region':[0x1000,textend],
     'full_text_capstone_instructions_or_data':instructions,'skipdata_items':skipped,
     'last_capstone_end':lastend,'dynsym_count':count,'relocation_count':relocations,
     'candidate_count':len(gaps),'eligible_count':len(eligible),'eligible_bytes':len(eligible)*12,
     'eligible_offsets':eligible,'candidates':list(records.values()),
     'bounded_adrp_window_bytes':bounded_window,
     'criteria':'RET or an unconditional branch to an aligned native text entry immediately precedes exactly12 zero bytes; next16-aligned instruction is valid and has independent direct/symbol/pointer reference; no audited reference intersects gap',
     'no_allocation':True,'no_patches_built':True,
     'limits':['Bounded96-byte straight-line ADRP/ADR constant propagation, not whole-program dataflow',
               'Computed indirect branches/relative table semantics and runtime-generated pointers not exhaustively proven',
               'No dynamic execution trace of every original function or hardware memory permission measurement',
               'Fixed memory widths conservatively16 or64 bytes can exclude benign candidates']}
(O/'p4r1-islands-audit.json').write_text(json.dumps(out,indent=2)+'\n')

print(json.dumps({k:v for k,v in out.items() if k not in ('candidates','eligible_offsets')},indent=2))
