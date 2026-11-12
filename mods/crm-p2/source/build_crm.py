"""Assemble both CRM shims and create an identity-bound IPS32 (no deployment)."""
from pathlib import Path
import hashlib
import json
import re
import struct
import sys
from datetime import datetime

HERE=Path(__file__).resolve().parent
PROJECT=Path(r'D:\RE4')
sys.path[:0]=[str(HERE.parent/'pydeps'),str(PROJECT/'tools')]
from keystone import Ks,KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
import ips_patch

BUILD='82C2A04A21D3E0B850F273D4149C9003'
SOURCE_SHA='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
CAVE=0x655850
CAVE_END=0x656000
STATE=0xB2C740
ALIASES={'crm_atan2f':0x654090,'crm_cosf':0x654050,'crm_sinf':0x654060,'crm_calc_offset':0x18520}
sha=lambda data:hashlib.sha256(data).hexdigest()


def assemble():
    lines=[f'.equ {name}, {hex(value)}' for name,value in ALIASES.items()]
    symbols=dict(ALIASES)
    locations=[]
    pc=CAVE
    for filename in ('input.S','camera.S'):
        for number,raw in enumerate((HERE/filename).read_text(encoding='utf-8-sig').splitlines(),1):
            line=raw.split('//',1)[0].strip()
            if not line or line.startswith(('.text','.global','.p2align')):
                continue
            label=re.match(r'^([A-Za-z_.$][\w.$]*):\s*(.*)$',line)
            if label:
                name,rest=label.groups()
                assert name not in symbols, f'Duplicate symbol {name}'
                symbols[name]=pc
                lines.append(name+':')
                line=rest
                if not line:
                    continue
            assert not line.startswith('.') or line.startswith('.word '), f'Unaccounted directive: {line}'
            size=4*len(line[6:].split(',')) if line.startswith('.word ') else 4
            locations.append({'address':pc,'source':filename,'line':number,'text':line,'data':line.startswith('.word ')})
            pc+=size
            lines.append(line)
    code,count=Ks(KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN).asm('\n'.join(lines),addr=CAVE)
    code=bytes(code)
    assert len(code)==pc-CAVE, 'Assembler length does not match symbol map'
    assert pc<=CAVE_END, f'Cave overflow by {pc-CAVE_END} bytes'
    decoder=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    decoded=[]
    for location in locations:
        address=location['address']
        word=code[address-CAVE:address-CAVE+4]
        if location['data']:
            decoded.append(f'{address:08x} {word.hex()} .word {struct.unpack("<I",word)[0]:#x}')
            continue
        instructions=list(decoder.disasm(word,address))
        assert len(instructions)==1, location
        instruction=instructions[0]
        decoded.append(f'{address:08x} {word.hex()} {instruction.mnemonic} {instruction.op_str}')
        if instruction.mnemonic in ('b','bl') or instruction.mnemonic.startswith('b.') or instruction.mnemonic in ('cbz','cbnz','tbz','tbnz'):
            target=int(instruction.op_str.split(',')[-1].strip().lstrip('#'),16)
            assert CAVE<=target<pc or target in (*ALIASES.values(),0x260AA0), (location,target)
    return code,symbols,decoded


def branch(source,target,link=False):
    assert source%4==target%4==0
    delta=(target-source)//4
    assert -(1<<25)<=delta<(1<<25)
    return struct.pack('<I',(0x94000000 if link else 0x14000000)|(delta&0x03FFFFFF))


def build():
    flat=(PROJECT/'game/main_102_flat.bin').read_bytes()
    nso=(PROJECT/'game/upd_exefs/main').read_bytes()
    assert sha(flat)==SOURCE_SHA
    assert nso[:4]==b'NSO0' and nso[0x40:0x50].hex().upper()==BUILD
    audit=json.loads((HERE/'storage-audit.json').read_text(encoding='utf-8'))
    assert audit['source_sha256']==SOURCE_SHA and audit['nso_sha256']==sha(nso)
    assert audit['state_inside_rw_tail_page'] and audit['code_inside_rx_tail_page']
    assert flat[CAVE:CAVE_END]==bytes(CAVE_END-CAVE)
    assert not audit['relocation_hits']['state'] and not audit['relocation_hits']['code']
    code,symbols,decoded=assemble()
    changes=[(0x260A9C,bytes.fromhex('090b40f9'),branch(0x260A9C,symbols['input_hook'])),
             (0x19CCC,branch(0x19CCC,0x18520,True),branch(0x19CCC,symbols['camera_hook'],True)),
             (CAVE,bytes(len(code)),code)]
    changed=bytearray(flat)
    for offset,original,replacement in changes:
        assert flat[offset:offset+len(original)]==original, hex(offset)
        changed[offset:offset+len(replacement)]=replacement
    patch,records=ips_patch.make_ips(bytes(0x100)+flat,bytes(0x100)+changed,ips32=True)
    kind,parsed=ips_patch.parse_ips(patch)
    assert kind=='IPS32' and parsed==records and patch.endswith(b'EEOF')
    loaded=bytearray(flat)
    for offset,data in records:
        off=offset-0x100
        assert any(start<=off and off+len(data)<=start+len(old) for start,old,new in changes)
        loaded[off:off+len(data)]=data
    assert loaded==changed
    roundtrip,_=ips_patch.apply_ips(bytes(0x100)+flat,patch)
    assert roundtrip==bytes(0x100)+changed
    out=PROJECT/'mods/crm-p2'
    out.mkdir(parents=True,exist_ok=True)
    (out/f'{BUILD}.ips').write_bytes(patch)
    (HERE/'crm-code.bin').write_bytes(code)
    (HERE/'crm-symbols.json').write_text(json.dumps(symbols,indent=2)+'\n',encoding='utf-8')
    (HERE/'crm-disassembly.txt').write_text('\n'.join(decoded)+'\n',encoding='utf-8')
    manifest={'id':'RE4-CRM-P2','status':'assembled; integration validation required',
              'built_at':datetime.now().astimezone().isoformat(),'build_id':BUILD,
              'patch_file':f'{BUILD}.ips','patch_size':len(patch),'patch_sha256':sha(patch),
              'source_sha256':SOURCE_SHA,'nso_sha256':sha(nso),'code_sha256':sha(code),
              'assembly_sha256':{n:sha((HERE/n).read_bytes()) for n in ('input.S','camera.S')},
              'code':{'start':hex(CAVE),'used_end_exclusive':hex(CAVE+len(code)),'bytes':len(code),'capacity':CAVE_END-CAVE},
              'state':{'start':hex(STATE),'bytes':64,'initialization':'loader-zeroed RW page padding; no IPS writes to BSS'},
              'hooks':[{'flat':hex(offset),'ips':hex(offset+0x100),'original_hex':old.hex(),'replacement_hex':new.hex()}
                       for offset,old,new in changes[:2]],
              'symbols':symbols,'format':'IPS32/EEOF','loader_subtracts':'0x100',
              'requires_disabled':['gyro','C1','C2','C3','CRM-P1'],
              'change':'Movement uses published view yaw instead of cached orbit target; camera pin logic unchanged',
              'offline_verified':False,'hardware_verified':False,
              'limits':['Only normal Chase camera and ordinary stand/walk/back/run states are enabled',
                        'Aim/menu/scene gating is conservative; full scenario coverage requires hardware tests',
                        'Camera/player update timing, shoulder offset transients and collisions require hardware tests']}
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    return manifest


if __name__=='__main__':
    result=build()
    print(json.dumps({k:result[k] for k in ('id','patch_size','patch_sha256','code','offline_verified')},indent=2))
