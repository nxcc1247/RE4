"""Validate actual-IPS evidence and freeze local acceptance; hardware remains pending."""
from pathlib import Path
import json,hashlib,shutil,math
HERE=Path(__file__).resolve().parent;OUT=HERE.parent/'crm-p4-ds4'
BUNDLE=Path('D:/RE4/mods/crm-p4-ds4');TRACE=Path('D:/CodexWork/RE4DS/ds4-traces')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_text('utf-8-sig'))
def save(p,d):p.write_text(json.dumps(d,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf-8')
def main():
    man=read(BUNDLE/'manifest.json');mh=sha(BUNDLE/'manifest.json')
    hashes={x['name']:x['patch_sha256'] for x in man['modules']}
    for x in man['modules']:assert sha(BUNDLE/x['patch_file'])==x['patch_sha256']
    layout=read(BUNDLE/'layout.json');assert layout['source_sha256']==sha(HERE/'raise-gate.S')
    assert layout['new_state_bytes']==0 and layout['animation_rate_changed'] is False
    summary=dict(passed=True,manifest_sha256=mh,hardware_verified=False,raw_traces={},cases={},unmodified_weapons=[])
    def trace(n,candidate=False):
        p=TRACE/(n+'.json');d=read(p);summary['raw_traces'][n]=dict(path=str(p),sha256=sha(p),script_sha256=d['meta']['script_sha256'])
        if candidate:assert d['meta']['manifest_sha256']==mh and d['meta']['pkg_meta']['patch_sha256']==hashes
        return d
    quiet=trace('quiet')['rows'];reference=trace('short7')['rows']
    for n,expected in [('actual-up',8),('actual-down',8),('actual-right',8),('actual-quiet',8),
                       ('actual-dt05',15),('actual-dt2',5),('actual-wep02',8),('actual-wep04',8)]:
        d=trace(n,True);a=d['rows'];ready=next(q['frame'] for q in a if q['state_after'][2:] in ([1,0],[1,1]))
        assert ready==expected,(n,ready)
        for q in a[:ready]:assert q['mapped_after']==q['published_right']==[0,0]
        for q in a[ready:]:assert q['mapped_after']==q['published_right']==q['requested']
        if n in ('actual-up','actual-down','actual-right','actual-quiet'):
            for q,b in zip(a[:8],quiet[:8]):
                assert q['tf']==b['tf'] and q['raw_300']==b['raw_300'] and q['raw_304']==b['raw_304']
                assert q['joints']==b['joints'],(n,q['frame'],'raise path changed')
        if n=='actual-up':assert [q['joints'] for q in a]==[q['joints'] for q in reference]
        accel=[]
        for j in range(2,len(a)):
            b,c,e=[q['joints']['right_hand'] for q in a[j-2:j+1]]
            accel.append((a[j]['frame'],math.sqrt(sum((e[k]-2*c[k]+b[k])**2 for k in range(3)))))
        # Exclude initial draw motion; characterize only the handoff window.
        peak=max(v for f,v in accel if ready<=f<=ready+4)
        summary['cases'][n]=dict(ready_frame=ready,first_beam=d['first_beam'],handoff_right_hand_accel_peak=peak,
                                clock_at_ready=a[ready-1]['tf'],no_input_backlog=True)
    for name in ('sg','smg'):
        assert trace(name+'-old')['rows']==trace(name+'-new',True)['rows']
        summary['unmodified_weapons'].append(name)
    summary['baseline_ready_frame']=next(q['frame'] for q in quiet if q['state_after'][2:] in ([1,0],[1,1]))
    summary['limitations']=['Synthetic mapped input with real native functions under Unicorn; physical Npad/rendering still need user test.',
        'First eight dt=1 frames match the unaccelerated quiet trajectory; the latter tail is deliberately skipped.',
        'No unconditional no-bug claim; current camera-wall issue remains unresolved.',
        'DeepSeek drafts required corrections for field addresses, ABI, missing branches and placeholder code.']
    ev=OUT/'evidence';ev.mkdir(exist_ok=True)
    for name in ('gate-abi.json','firing-63.json','firing--63.json'):
        d=read(HERE/name);assert d['passed'] and d['modules']['patch_sha256']==hashes
        if name.startswith('firing'):assert d['reentry']['early_state_cleared'] and d['reentry']['hand_frame_reset']
        shutil.copyfile(HERE/name,ev/name)
    save(ev/'transition-summary.json',summary)
    names=['gate-abi.json','firing-63.json','firing--63.json','transition-summary.json']
    installer=ev/'installer.json'
    if installer.exists():
        d=read(installer);assert d['passed'] and not d['real_device_accessed']
        assert d['manager_sha256']==sha(OUT/'manage-ds4.ps1') and d['operator_sha256']==sha(OUT/'deploy-ds4.ps1')
        names.append('installer.json')
    save(OUT/'acceptance.json',dict(passed=True,ready_for_hardware_test=installer.exists(),hardware_verified=False,
        wall_fix_included=False,manifest_sha256=mh,evidence={'evidence/'+n:sha(ev/n) for n in names}))
    print('Acceptance frozen; installer checks:',installer.exists())
if __name__=='__main__':main()
