"""Build a LOCAL handgun-only DS3 candidate; wall code remains the installed DS2 code."""
import argparse, hashlib, importlib.util, json, struct, tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=Path('D:/RE4')
BASE=ROOT/'mods/crm-p4-ds2'
P4=ROOT/'work/codex/crm-p4-r1'
def load(path):
    s=importlib.util.spec_from_file_location('ds2_builder',path)
    m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
b=load(HERE.parent/'crm-p4-ds2/build_candidate.py')
sha=lambda v:hashlib.sha256(v).hexdigest()
read=lambda p:json.loads(p.read_bytes())
def save(path,obj):path.write_text(json.dumps(obj,indent=2)+'\n',encoding='utf-8')

def build(out):
    assert not out.exists() and not out.with_suffix('.building').exists()
    man=read(BASE/'manifest.json')
    assert sha((BASE/'manifest.json').read_bytes())=='580a896922a59c873eeb2041a794860df99d77289ece59f2f704261f23735666'
    audit=read(HERE/'state-audit.json')
    assert audit['passed']
    assert audit['main']['ranges']['ds3_hand_consumer']['end_exclusive']=='0xb2d000'
    original=(ROOT/'game/main_102_flat.bin').read_bytes()
    assert sha(original)==audit['main']['source_sha256']
    mm=next(m for m in man['modules'] if m['name']=='main')
    assert sha((BASE/mm['patch_file']).read_bytes())==mm['patch_sha256']
    baseline=b.apply(original,(BASE/mm['patch_file']).read_bytes())
    occupied=set(read(BASE/'layout.json')['used_slots'])
    for name in ('r4-islands.json','ground-islands.json'):
        occupied.update(c['offset'] for c in read(P4/name)['chunks'])
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='ds3-link-',dir=out.parent) as td:
        t=Path(td)
        (t/'consumer-smooth.S').write_bytes((HERE/'consumer-smooth.S').read_bytes())
        (t/'r4-islands-audit.json').write_bytes((P4/'r4-islands-audit.json').read_bytes())
        save(t/'ground-islands.json',{'chunks':[{'offset':x} for x in sorted(occupied)]})
        b.islands.O=t
        linked=b.islands.build(['consumer-smooth.S'],write=False)
    candidate=baseline.copy();allowed=set()
    for chunk in linked['chunks']:
        at=chunk['offset'];code=bytes.fromhex(chunk['new_hex'])
        assert at not in occupied and not any(candidate[at:at+len(code)])
        candidate[at:at+len(code)]=code;allowed.update(range(at,at+len(code)))
    hooks=[]
    for pc,label,ins in ((0x2b7e38,'ds3_weight_first','ldr s0,[x1,#0xe4]'),
                         (0x2b7ec4,'ds3_weight_second','ldr s0,[x8,#0xe4]')):
        code=bytes(b.islands.Ks(b.islands.KS_ARCH_ARM64,b.islands.KS_MODE_LITTLE_ENDIAN).asm(ins,addr=pc)[0])
        assert baseline[pc:pc+4]==code
        replacement=b.branch(pc,linked['symbols'][label])
        candidate[pc:pc+4]=replacement;allowed.update(range(pc,pc+4))
        hooks.append(dict(pc=hex(pc),before=code.hex(),after=replacement.hex(),label=label))
    changes=[i for i,(x,y) in enumerate(zip(baseline,candidate)) if x!=y]
    assert changes and all(i in allowed for i in changes)
    raw,_=b.ips_patch.make_ips(bytes(0x100)+original,bytes(0x100)+candidate,ips32=True)
    assert b.apply(original,raw)==candidate
    stage=out.with_suffix('.building');stage.mkdir()
    rows=[]
    for m in man['modules']:
        data=(BASE/m['patch_file']).read_bytes()
        assert sha(data)==m['patch_sha256']
        if m['name']=='main':data=raw
        (stage/m['patch_file']).write_bytes(data)
        rows.append(dict(m,patch_size=len(data),patch_sha256=sha(data)))
    save(stage/'manifest.json',dict(schema_version=1,id='RE4-CRM-P4-DS3-HAND',
        title_id=man['title_id'],base=man['id'],test_build=True,payload_verified=True,
        hardware_verified=False,wall_fix_included=False,modules=rows))
    save(stage/'layout.json',dict(symbols=linked['symbols'],chunks=linked['chunks'],
        used_slots=[c['offset'] for c in linked['chunks']],hooks=hooks,
        source_sha256=sha((HERE/'consumer-smooth.S').read_bytes()),
        state_audit_sha256=sha((HERE/'state-audit.json').read_bytes()),
        state={'start':'0xb2cff0','end_exclusive':'0xb2d000','borrowed_phase4_epoch':'0xb2cf64'},
        base_manifest_sha256=sha((BASE/'manifest.json').read_bytes()),
        changed_byte_count=len(changes),allowed_byte_count=len(allowed)))
    stage.rename(out)
    print('Built local candidate',out,'new slots',len(linked['chunks']),'changed bytes',len(changes),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);build(p.parse_args().output.resolve())
