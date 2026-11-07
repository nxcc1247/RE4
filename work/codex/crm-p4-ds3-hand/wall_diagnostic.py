"""Read-only camera snapshots; reuse the reviewed, reversible SD transaction."""
import argparse, hashlib, importlib.util, json, math, struct, sys
from pathlib import Path
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
DONOR=HERE.parent/'crm-p4-r2-diag'
BUNDLE=Path('D:/RE4/mods/crm-p4-ds3-hand')
PINS={'diagnostic.py':'4eb8c44b47aeb8e114610a2a53d99b1f4d69096b3411ad634f49a2741e5d7726',
      'diag_operator.py':'bb882258671721221788bc7586bdcb5dec4fbf1f62c739b5cf95b672d4fecbab',
      'sd_transport.py':'c76d08df5ef659d1dec1d71d7f6c809a7d9f95593622b21ab7e502f728224e81'}
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
for n,h in PINS.items():
    if sha(DONOR/n)!=h:raise ValueError('Diagnostic dependency changed: '+n)
sys.path.insert(0,str(DONOR))
import diagnostic as d
import diag_operator as op
MASTER='RE4 DS3 Camera Readback v1'
BEGIN=int.from_bytes(b'RE4D3SM1','big');END=int.from_bytes(b'RE4D3EN1','big')
CORE=['epoch_start','player_ptr','game_ptr','eye_xy','eye_z_target_x','target_yz','player_xy','player_z','player_yaw','player_state','epoch_end']
STATIC=[('wall_hook',0x28b048,4),('weight_hook_1',0x2b7e38,4),('weight_hook_2',0x2b7ec4,4),
        ('aim_owner',0xb2cd20,8),('aim_phase_ticket',0xb2cd38,8),('aim_manual',0xb2cd6c,4),
        ('hand_ticket_epoch',0xb2cf60,8),('hand_blend_ready',0xb2cf68,8),
        ('smooth_ticket_clip',0xb2cff0,8),('smooth_backlog_age',0xb2cff8,8),
        ('held_pitch_valid',0xb2c800,8),('private_right',0xb2c7b8,8),('secondary_epoch_end',0xb2c7e0,4)]
FIELDS=CORE+[n for n,_,_ in STATIC]
NAME=d.NAME
op.MASTER=MASTER.encode();op.BEGIN=BEGIN;op.END=END

def lines():
    p=[[0xc4000000,0,0x2000],d.imm(15,BEGIN),d.flog(15),d.load_main(0,4,0xb2c7e0),
       d.load_main(1,8,0x113b398),d.load_main(2,8,0xb1ae08)]
    p += [d.imm(r,d.MISSING) for r in range(3,10)]
    p += [d.reg_nonzero(2)]+[d.deref(r,8,2,o) for r,o in [(3,0x14c),(4,0x154),(5,0x15c)]]+[[0x20000000]]
    p += [d.reg_nonzero(1)]+[d.deref(r,w,1,o) for r,w,o in [(6,8,0xa4),(7,4,0xac),(8,4,0xb4),(9,4,0x114)]]+[[0x20000000]]
    p += [d.load_main(10,4,0xb2c7e0)]+[d.flog(r) for r in range(11)]
    p += [d.fmain(w,a) for _,a,w in STATIC]
    p += [d.imm(15,END),d.flog(15),[0x20000000],[0xc230ffff]]
    assert sum(map(len,p))<=256
    return p

def code():return ('{'+MASTER+'}\n'+'\n'.join(' '.join(f'{w:08X}' for w in row) for row in lines())+'\n').encode('ascii')
def save(p,x):p.write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf-8')
def schema():
    layout=json.loads((BUNDLE/'layout.json').read_bytes())
    hooks={'weight_hook_'+str(i+1):int.from_bytes(bytes.fromhex(h['after']),'little') for i,h in enumerate(layout['hooks'])}
    # Read the wall instruction from the unchanged DS2 payload through its audited IPS parser.
    spec=importlib.util.spec_from_file_location('ds2_builder',HERE.parent/'crm-p4-ds2/build_candidate.py')
    b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
    man=json.loads((BUNDLE/'manifest.json').read_bytes());m=next(m for m in man['modules'] if m['name']=='main')
    assert sha(BUNDLE/m['patch_file'])==m['patch_sha256']
    image=b.apply(Path('D:/RE4/game/main_102_flat.bin').read_bytes(),(BUNDLE/m['patch_file']).read_bytes())
    hooks['wall_hook']=struct.unpack_from('<I',image,0x28b048)[0]
    return dict(code_sha256=hashlib.sha256(code()).hexdigest(),script_sha256=sha(Path(__file__)),dependencies=PINS,
                manifest_sha256=sha(BUNDLE/'manifest.json'),fields=FIELDS,record_lines=len(FIELDS)+2,
                hooks=hooks,begin=f'{BEGIN:016x}',end=f'{END:016x}',read_only=True,
                limitations=['Snapshot while game runs; epoch equality is a consistency check, not an atomic lock.',
                             'Published eye/target and actor position only; no live wall geometry or near-plane capture.'])
def verified():
    s=json.loads((HERE/'wall-schema.json').read_bytes())
    assert s['script_sha256']==sha(Path(__file__)) and s['dependencies']==PINS
    assert s['code_sha256']==hashlib.sha256(code()).hexdigest()
    assert (HERE/NAME).read_bytes()==code()
    return s

def interpret(values,s):
    r=dict(zip(FIELDS,values,strict=True))
    def pair(n):return [None,None] if r[n]==d.MISSING else d.fpair(r[n])
    def single(n):return None if r[n]==d.MISSING else d.flt(r[n])
    eye_target=pair('eye_xy')+pair('eye_z_target_x')+pair('target_yz')
    return dict(raw={k:f'{v:016x}' for k,v in r.items()},
        core_same_epoch=r['epoch_start']==r['epoch_end'],all_same_epoch=r['epoch_start']==r['epoch_end']==r['secondary_epoch_end'],
        hooks_match=all(r[n]==v for n,v in s['hooks'].items()),
        published_eye=eye_target[:3],published_target=eye_target[3:],
        player_position=pair('player_xy')+[single('player_z')],player_yaw=single('player_yaw'),
        player_state=None if r['player_state']==d.MISSING else list(r['player_state'].to_bytes(4,'little')))
def decode(blob,s):
    frames=[];warnings=[];body=None
    for i,line in enumerate(blob.splitlines(),1):
        if len(line)!=16 or any(c not in b'0123456789abcdefABCDEF' for c in line):
            warnings.append(f'Invalid line {i}');body=None;continue
        n=int(line,16)
        if n==BEGIN:
            if body is not None:warnings.append('Incomplete previous frame')
            body=[]
        elif n==END:
            if body is not None and len(body)==len(FIELDS):frames.append(interpret(body,s))
            else:warnings.append('Wrong frame length')
            body=None
        elif body is not None:body.append(n)
    if body is not None:warnings.append('Incomplete trailing frame')
    return dict(records=len(frames),frames=frames,warnings=warnings)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['Build','Verify','Install','Collect','Decode'])
    p.add_argument('--session',type=Path);p.add_argument('--dbi',action='store_true');p.add_argument('--log',type=Path)
    a=p.parse_args()
    if a.action=='Build':
        (HERE/NAME).write_bytes(code());save(HERE/'wall-schema.json',schema());print('Built read-only camera capture');return
    s=verified()
    if a.action=='Verify':print(json.dumps({'verified':True,'transport_opened':False,'words':sum(map(len,lines()))}));return
    if a.action=='Decode':
        assert a.log is not None
        result=decode(a.log.read_bytes(),s);save(a.log.with_suffix('.decoded.json'),result)
        print(json.dumps({'records':result['records'],'warnings':result['warnings']}));return
    assert a.dbi and a.session is not None and a.session.resolve().drive.upper()=='D:'
    if a.action=='Install':
        acceptance=json.loads((HERE/'acceptance.json').read_bytes())
        validation=json.loads((HERE/'evidence/wall-diagnostic.json').read_bytes())
        assert acceptance['ready_for_hardware_test'] and validation['passed']
        assert validation['code_sha256']==s['code_sha256']
        assert sha(BUNDLE/'manifest.json')==s['manifest_sha256']
    work=a.session.resolve();work.mkdir(parents=True,exist_ok=True)
    with op.operator_lock():
        sd=op.ShellSD(work,None)
        if a.action=='Install':r=op.install(sd,work,code(),s['code_sha256'],BEGIN,len(FIELDS)+2)
        else:r=op.collect_remove(sd,work)
    print(json.dumps({k:r.get(k) for k in ('state','transaction','loading','collected')},ensure_ascii=True))
if __name__=='__main__':main()
