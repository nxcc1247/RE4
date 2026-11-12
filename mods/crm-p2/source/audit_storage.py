"""Read-only storage audit for the exact RE4 1.0.2 source image."""
from pathlib import Path
import struct, json, hashlib, sys
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from capstone.arm64 import ARM64_OP_REG,ARM64_OP_IMM,ARM64_OP_MEM
ROOT=Path(r'D:\RE4')
OUT=ROOT/'work/codex/crm-batch'
OUT.mkdir(exist_ok=True,parents=True)
d=(ROOT/'game/main_102_flat.bin').read_bytes()
n=(ROOT/'game/upd_exefs/main').read_bytes()
assert hashlib.sha256(d).hexdigest()=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
u32=lambda b,o:struct.unpack_from('<I',b,o)[0]
u64=lambda b,o:struct.unpack_from('<Q',b,o)[0]
align=lambda x:(x+0xfff)&~0xfff
segs={name:{'file_offset':u32(n,0x10+i*16),'memory_offset':u32(n,0x14+i*16),'memory_size':u32(n,0x18+i*16)} for i,name in enumerate(('text','rodata','data'))}
mod=u32(d,4)
assert d[mod:mod+4]==b'MOD0'
relative=lambda off:mod+struct.unpack_from('<i',d,mod+off)[0]
bss_start,bss_end,module_object=relative(8),relative(12),relative(24)
data_end=segs['data']['memory_offset']+segs['data']['memory_size']
text_end=segs['text']['memory_offset']+segs['text']['memory_size']
ranges={'code':(0x655850,0x656000),'state':(0xB2C740,0xB2C780),'data_tail_padding':(data_end,bss_start)}
dyn={}
for pc in range(relative(4),len(d)-16,16):
    tag,value=struct.unpack_from('<qQ',d,pc)
    if tag==0:break
    dyn[tag]=value
relocs=[]
for start,size in ((dyn[7],dyn[8]),(dyn[23],dyn[2])):
    for pc in range(start,start+size,24):
        offset,info,addend=struct.unpack_from('<QQq',d,pc)
        relocs.append((pc,offset,info,addend))
intersects=lambda addr,size,start,end:addr<end and addr+size>start
reloc_hits={name:[{'record':hex(pc),'destination':hex(off),'info':hex(info),'addend':hex(add)} for pc,off,info,add in relocs if intersects(off,8,lo,hi) or lo<=add<hi] for name,(lo,hi) in ranges.items()}
pointer_hits={name:[] for name in ranges}
for pc in range(0,len(d)-7,8):
    val=u64(d,pc)
    for name,(lo,hi) in ranges.items():
        if lo<=val<hi:pointer_hits[name].append({'file_offset':hex(pc),'raw_u64':hex(val)})
# SysV hash's nchain is the dynamic symbol count in this image.
symbol_count=u32(d,dyn[4]+4) if 4 in dyn else (dyn[5]-dyn[6])//dyn[11]
symbol_hits={name:[] for name in ranges}
for idx in range(symbol_count):
    p=dyn[6]+idx*dyn[11]
    nameoff,info,other,shndx,val,size=struct.unpack_from('<IBBHQQ',d,p)
    if not shndx:continue
    no=dyn[5]+nameoff
    name=d[no:d.index(0,no)].decode('utf-8',errors='replace')
    for range_name,(lo,hi) in ranges.items():
        if intersects(val,max(size,1),lo,hi):symbol_hits[range_name].append({'index':idx,'name':name,'value':hex(val),'size':size})

decoder=Cs(CS_ARCH_ARM64,CS_MODE_ARM);decoder.detail=True
def sign(v,b):return v-(1<<b) if v&(1<<(b-1)) else v
def regname(ins,reg):
    name=ins.reg_name(reg)
    return 'x'+name[1:] if name.startswith('w') else name
direct=[];pages=[];branch_hits=[]
for pc in range(0,text_end,4):
    w=u32(d,pc)
    # Direct branch targets (including conditional/test/compare branches).
    target=None
    if w&0x7c000000==0x14000000:target=pc+sign(w&0x3ffffff,26)*4
    elif w&0xff000010==0x54000000 or w&0x7e000000==0x34000000:target=pc+sign((w>>5)&0x7ffff,19)*4
    elif w&0x7e000000==0x36000000:target=pc+sign((w>>5)&0x3fff,14)*4
    if target is not None and ranges['code'][0]<=target<ranges['code'][1]:branch_hits.append({'source':hex(pc),'target':hex(target)})
    if w&0x9f000000!=0x90000000:continue
    page=(pc&~0xfff)+(sign((((w>>5)&0x7ffff)<<2)|((w>>29)&3),21)<<12)
    # Scalar/FP unsigned-offset loads reach up to 0x7ff8; vector loads 0xfff0.
    if not (0xB1C000<=page<=0xB2D000 or 0x645000<=page<=0x656000):continue
    if page==0xB2C000:pages.append(hex(pc))
    known={'x'+str(w&31):page}
    for ins in decoder.disasm(d[pc+4:pc+4+4*24],pc+4):
        if ins.mnemonic.startswith('b') or ins.mnemonic.startswith(('ret','cb','tb')):break
        ops=ins.operands
        derived=None
        if ins.mnemonic=='add' and len(ops)==3 and ops[0].type==ARM64_OP_REG and ops[1].type==ARM64_OP_REG and ops[2].type==ARM64_OP_IMM:
            rn=regname(ins,ops[1].reg)
            if rn in known:derived=(regname(ins,ops[0].reg),known[rn]+(ops[2].imm<<ops[2].shift.value))
        for op in ops:
            if op.type==ARM64_OP_MEM and op.mem.index==0:
                rn=regname(ins,op.mem.base)
                if rn in known:
                    address=known[rn]+op.mem.disp
                    # Conservatively allow a complete 32-byte pair/vector transfer.
                    for name,(lo,hi) in ranges.items():
                        if intersects(address,32,lo,hi):direct.append({'range':name,'adrp':hex(pc),'site':hex(ins.address),'address':hex(address),'instruction':ins.mnemonic+' '+ins.op_str,'transfer_bound':32})
        if derived:
            for name,(lo,hi) in ranges.items():
                if lo<=derived[1]<hi:direct.append({'range':name,'adrp':hex(pc),'site':hex(ins.address),'address':hex(derived[1]),'instruction':ins.mnemonic+' '+ins.op_str,'kind':'formed_address'})
        _,writes=ins.regs_access()
        for reg in writes:known.pop(regname(ins,reg),None)
        if derived:known[derived[0]]=derived[1]
        if not known:break

report={'source_sha256':hashlib.sha256(d).hexdigest(),'nso_sha256':hashlib.sha256(n).hexdigest(),
        'segments':segs,'nso_bss_size':u32(n,0x3c),'nso_allocation_end':align(data_end+u32(n,0x3c)),
        'mod0':{'base':mod,'bss_start':bss_start,'bss_end':bss_end,'module_runtime_object':module_object},
        'ranges':{k:{'start':hex(lo),'end_exclusive':hex(hi),'size':hi-lo} for k,(lo,hi) in ranges.items()},
        'text_tail_all_zero':not any(d[text_end:segs['rodata']['memory_offset']]),
        'state_inside_rw_tail_page':data_end<=ranges['state'][0]<ranges['state'][1]<=bss_start==align(data_end),
        'code_inside_rx_tail_page':text_end==ranges['code'][0] and ranges['code'][1]==align(text_end)==segs['rodata']['memory_offset'],
        'relocation_count':len(relocs),'relocation_hits':reloc_hits,'symbol_count':symbol_count,'symbol_hits':symbol_hits,
        'raw_aligned_64bit_pointer_hits':pointer_hits,'direct_branch_targets_into_code':branch_hits,
        'adrp_exact_rw_tail_page':pages,'bounded_direct_reference_candidates':direct,
        'scan_limits':['ADRP window limited to 24 following instructions, stops at control flow; no whole-program pointer data flow',
                       'Memory range overlap uses conservative 32-byte transfer bound; candidates require exact instruction-size review',
                       'Raw pointer scan only covers aligned 64-bit file words; runtime-computed accesses remain unknown',
                       'No hardware memory-map capture; permissions derived from official Atmosphere loader plus this NSO header'],
        'loader_source':'https://raw.githubusercontent.com/Atmosphere-NX/Atmosphere/master/stratosphere/loader/source/ldr_process_creation.cpp',
        'loader_relevant_lines':{'zero_fill':[646,652],'permissions':[663,675],'layout':[506,520]}}
(OUT/'storage-audit.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'ranges':report['ranges'],'reloc_hits':reloc_hits,'symbol_hits':symbol_hits,'pointer_hits':pointer_hits,
                  'adrp_exact_rw_tail_page':pages,'direct_candidates':direct,'branch_hits':branch_hits},indent=2))
