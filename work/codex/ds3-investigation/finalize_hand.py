"""Freeze local candidate evidence, without asserting real-device success."""
import hashlib, json, shutil
from pathlib import Path
HERE=Path(__file__).resolve().parent
OUT=HERE.parent/'crm-p4-ds3-hand'
TRACES=Path('D:/CodexWork/RE4DS/ds3-traces')
BUNDLE=Path('D:/RE4/mods/crm-p4-ds3-hand')
read=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):p.write_text(json.dumps(x,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')

def main():
    manifest=read(BUNDLE/'manifest.json'); mh=sha(BUNDLE/'manifest.json')
    hashes={m['name']:m['patch_sha256'] for m in manifest['modules']}
    assert mh==read(OUT/'deployment-binding.json')['manifest_sha256']
    for m in manifest['modules']:
        assert sha(BUNDLE/m['patch_file'])==m['patch_sha256']
    assert sha(HERE/'consumer-smooth.S')==read(BUNDLE/'layout.json')['source_sha256']
    evidence=OUT/'evidence'; evidence.mkdir(exist_ok=True)
    summary={'passed':True,'hardware_verified':False,'wall_fix_included':False,
             'manifest_sha256':mh,'vertical':{},'unchanged_controls':[], 'raw_traces':{}}
    def trace(n):
        path=TRACES/(n+'.json');d=read(path)
        summary['raw_traces'][n]={'path':str(path),'sha256':sha(path)}
        return d
    for direction in ('up','down'):
        a,b=(trace('verified-'+direction+'-'+suffix) for suffix in ('base','bundle'))
        assert b['meta']['bundle_manifest_sha256']==mh
        assert b['package_meta']['patch_sha256']==hashes
        assert a['ready']==b['ready']==16
        assert [(e['frame'],e['pc'],e['control28']) for e in a['events']]==[(e['frame'],e['pc'],e['control28']) for e in b['events']]
        final=max(abs(x-y) for j in a['rows'][-1]['joints'] for x,y in zip(a['rows'][-1]['joints'][j],b['rows'][-1]['joints'][j]))
        pa,pb=(x['joint_vector_accel']['right_hand']['peak'] for x in (a,b))
        assert pb<pa*.4 and final<.001
        summary['vertical'][direction]={'baseline_peak':pa,'candidate_peak':pb,'window':b['joint_vector_accel']['right_hand']['window_frames'],'final_joint_max_error':final,'native_control_unchanged':True}
    for a,b in [('quiet','quiet-bundle'),('right','right-bundle'),('shotgun-up','sg-bundle'),('smg-up','smg-bundle'),('after-ready-base','after-ready-bundle')]:
        assert trace(a)['rows']==trace(b)['rows'],a
        summary['unchanged_controls'].append(a)
    summary['limitations']=['Synthetic input with native game execution, not full physical Npad replay or hardware rendering.',
        'Earlier comparison traces omit full package hash metadata; ABI, firing and final vertical runs are hash-bound.',
        'dt=2 reduces onset discontinuity but later catch-up acceleration is not uniformly lower.',
        'Wall experiments did not meet framing acceptance. Wall code remains DS2.']
    for name in ('consumer-abi.json','firing-63.json','firing--63.json','state-audit.json'):
        d=read(HERE/name); assert d['passed']
        if 'modules' in d:assert d['modules']['patch_sha256']==hashes
        shutil.copyfile(HERE/name,evidence/name)
    save(evidence/'transition-summary.json',summary)
    files=['consumer-abi.json','firing-63.json','firing--63.json','state-audit.json','transition-summary.json']
    installer=evidence/'installer.json'
    if installer.exists():
        d=read(installer);assert d['passed'] and not d['real_device_accessed']
        assert d['manager_sha256']==sha(OUT/'manage-ds3-hand.ps1')
        assert d['operator_sha256']==sha(OUT/'deploy-ds3-hand.ps1')
        files.append('installer.json')
    wall=read(evidence/'wall-diagnostic.json')
    assert wall['passed'] and not wall['real_device_accessed']
    assert wall['script_sha256']==sha(OUT/'wall_diagnostic.py')
    files.append('wall-diagnostic.json')
    bound={'evidence/'+n:sha(evidence/n) for n in files}
    bound.update({n:sha(OUT/n) for n in ['wall_diagnostic.py','wall-schema.json','82C2A04A21D3E0B8.txt']})
    save(OUT/'acceptance.json',dict(passed=True,stage='local-tests-complete' if installer.exists() else 'functional-tests-complete',
         ready_for_hardware_test=installer.exists(),hardware_verified=False,wall_fix_included=False,
         manifest_sha256=mh,evidence=bound))
    print('Evidence frozen; installer verified:',installer.exists())
if __name__=='__main__':main()
