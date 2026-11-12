"""Assemble R9 sources from the exact four-module R8 release installed on Switch."""
from pathlib import Path
import hashlib
import json

WORK=Path(__file__).resolve().parent
PROJECT=WORK.parents[2]
BASE=WORK.parent/'crm-p3-r8'
BUNDLE=PROJECT/'mods/crm-p3-r8'
OUT=PROJECT/'mods/crm-p3-r9'
BASE_ID='d9b6b7ac0488c753e76721f4881929a01fa77c10bf9adbc51339cd139482885b'
BASE_INDEX='c3e1ea18c6c6530e21c3adf6be575166547ba32ee3c3884088abc793b49d3518'
R6_INDEX='6fdb73fcaef766f262e251d525b51efbdfe5f87fe96356e5561eeef3bb53ec59'
REMOVED={'reticle-main.S','preview-r6-main.S','camera-r4-auto.S'}
sha=lambda data:hashlib.sha256(data).hexdigest()
read=lambda path:json.loads(path.read_bytes())

def once(source,old,new):
    assert source.count(old)==1,old
    return source.replace(old,new)

def frozen(name,index):
    for prefix in ('implementation/','evidence/'):
        key=prefix+name
        if key in index:
            data=(BUNDLE/key).read_bytes()
            assert sha(data)==index[key],key
            return data
    raise KeyError(name)

def signatures(data):
    return data.replace(b'0x384d5243',b'0x394d5243').replace(b'0x38525443',b'0x39525443')

def put(name,data):
    target=WORK/name
    target.parent.mkdir(parents=True,exist_ok=True)
    if isinstance(data,str):data=data.encode('utf-8')
    target.write_bytes(data)

def build_inputs(index):
    for name in ('asm_util.py','build_ground_islands.py','build_r4_islands.py','ground-islands.json'):
        put(name,frozen(name,index))
    previous=read(BUNDLE/'manifest.json')
    older=BUNDLE.with_name('crm-p3-r6')
    assert sha((older/'FROZEN.json').read_bytes())==R6_INDEX
    source_index=read(older/'FROZEN.json')['files']
    for name in ('r4-islands-audit.json','moving-r3-compact-islands-audit.json','moving-r3-compact-islands-whitelist.json','modules-r3.json'):
        key='evidence/'+name
        data=(older/key).read_bytes()
        assert sha(data)==source_index[key],name
        if name=='r4-islands-audit.json':assert sha(data)==previous['r4_islands']['audit_sha256']
        put(name,data)
    # The original-image writable-state audit remains applicable at identical
    # addresses. A revision with a larger allocation needs a new audit here.
    audit=frozen('r8-state-scan.json',index)
    assert sha(audit)==previous['state_audit_sha256'] and json.loads(audit)['passed']
    put('r8-state-scan.json',audit)

def prepare_regressions(index,assembly_name):
    # Reuse the frozen R8 runners. Adapt the changed near-contact, true-input
    # and held-aim rules; retain the original R7 behavioral controls.
    old_checks=read(BUNDLE/'evidence/release-checks.json')
    helpers=['lower-review/lower-motion-probe.py','aim-review/first-pitch-probe.py',
             'aim-review/integrate-aim.py','radial-review/right-r6-radial-test.py',
             'radial-review/right-r6-radial.S','weapons-review/inspect_weapons.py',
             'y-review/camera-y-classifier.S','y-review/route-r-buttons.S']
    for name in sorted(set(old_checks['actual_reports'].values())|set(helpers)):
        if name=='check_package.py':continue
        source=frozen(name,index).decode('utf-8').replace('\r\n','\n')
        source=source.replace('crm-p3-r8','crm-p3-r9').replace('RE4-CRM-P3R8','RE4-CRM-P3R9')
        dest=name.replace('aim-review/','legacy-aim/')
        if name=='view-entry-test.py':
            source=source.replace("WORK/'aim-review/aim-r8-test.py'","WORK/'legacy-aim/aim-r8-test.py'")
        if name=='loader-r6-actual-test.py':
            source=signatures(source.encode()).decode()
            source=source.replace('0x394d5243,0x374d5243','0x394d5243,0x384d5243,0x374d5243')
            source=source.replace('0x39525443,0x37525443','0x39525443,0x38525443,0x37525443')
            source=source.replace('R7_R6_R5_R4_R3_revision_headers_rejected','R8_R7_R6_R5_R4_R3_revision_headers_rejected')
        if name=='lower-review/lower-right-proof.py':
            source=source.replace('R8','R9')
        if name=='aim-review/integrate-aim.py':
            source=once(source,"(0x2b4f20,'r8_aim_bone_world',False,'e00317aa')",
                        "(0x2e87e4,'r9_aim_laser_result',False,'f603002a')")
        if name=='aim-review/aim-r8-test.py':
            source=once(source,"'r8_aim_bone_world'","'r9_aim_laser_result'")
            # Native relative tracking remains active until the player lowers
            # the gun. Bound the original first-beam test to the same 22 ticks.
            source=once(source,"if first and k+1-first['tick']>=22 and self.val(0xb2cd38)==0:",
                        "if first and k+1-first['tick']>=22:")
        if name=='aim-review/aim-r8-shot-test.py':
            source=once(source,"if wait>18:assert not f.fire_handoffs,'settled shooting should use the original path'",
                        "if wait>18:assert f.fire_handoffs,'held aim must maintain the shown bore across the native fire clip'")
        if name=='aim-review/aim-r8-guards-test.py':
            source=once(source,"        assert f.val(PVT,'Q')==f.p and f.val(PVT+0x2c)==expect",
                        """        if name=='surface-behind-muzzle':
            assert not f.val(PVT,'Q') and not f.val(PVT+0x1c)
            out.append(dict(case=name,original_blocked_aim=True))
            continue
        assert f.val(PVT,'Q')==f.p and f.val(PVT+0x2c)==expect""")
            source=once(source,"pack('ii',10000,-12000)","pack('ii',35,-17)")
            source=once(source,"assert all(x['phase']==0 for x in trace[switch+5:]),(mode,when,switch,trace)",
                        """assert all(x['phase'] in (0,4) for x in trace[switch+5:]),(mode,when,switch,trace)
        if when=='held':
            assert trace[switch+1]['phase']==4 and trace[switch+1]['manual'],(mode,switch)""")
        # Legacy test builders locate their own package by the runner folder.
        # Keep them away from the new independent measurements in aim-review.
        put(dest,source)
    put('legacy-aim/'+assembly_name,(WORK/assembly_name).read_bytes())

def prepare():
    assert not (OUT/'FROZEN.json').exists(),'R9 is frozen'
    assert sha((BUNDLE/'manifest.json').read_bytes())==BASE_ID
    assert sha((BUNDLE/'FROZEN.json').read_bytes())==BASE_INDEX
    base=read(BUNDLE/'manifest.json')
    index=read(BUNDLE/'FROZEN.json')['files']
    for row in base['modules']:
        assert sha((BUNDLE/row['patch_file']).read_bytes())==row['patch_sha256']
    changes=WORK/'changes'
    for name,digest in base['assembly_sha256'].items():
        data=frozen(name,index)
        assert sha(data)==digest,name
        if (changes/name).is_file():data=(changes/name).read_bytes()
        put(name,signatures(data))
    build_inputs(index)
    layout=signatures(frozen('build_layout.py',index)).decode().replace('\r\n','\n')
    builder=frozen('build_patch.py',index).decode().replace('\r\n','\n')
    builder=builder.replace('crm-p3-r8','crm-p3-r9').replace('P3R8','P3R9').replace('release_metadata_r8','release_metadata_r9')
    builder=once(builder,base['previous_manifest_sha256'],BASE_ID)
    builder=builder.replace('exact four R7 files','exact four R8 files').replace('recorded R7 files','recorded R8 files')
    builder=builder.replace('installed R7 release','installed R8 release')
    from integration import wire
    layout,builder=wire(layout,builder)
    put('build_layout.py',layout)
    put('build_patch.py',builder)
    put('release-loader.py',once(frozen('release-loader.py',index).decode(),'crm-p3-r8','crm-p3-r9'))
    prepare_regressions(index,'aim-r8-main.S')
    print('R9 sources verified against installed R8',BASE_ID)

if __name__=='__main__':prepare()
