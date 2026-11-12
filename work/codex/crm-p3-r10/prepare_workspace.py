"""Build R10 from the four verified R9 modules installed on the Switch."""
import hashlib
import json
from pathlib import Path

WORK=Path(__file__).resolve().parent
PROJECT=WORK.parents[2]
BASE=WORK.parent/'crm-p3-r9'
BUNDLE=PROJECT/'mods/crm-p3-r9'
OUT=PROJECT/'mods/crm-p3-r10'
BASE_ID='81b70fe8ef4d3aa8378e2053b07a1e6beba321eabc9ac690b0fed940ad68319b'
BASE_INDEX='37c25a3e841ec25300145f4c98f0b1b72762fb934a4e9b890eb729e29651a11c'
R6_INDEX='6fdb73fcaef766f262e251d525b51efbdfe5f87fe96356e5561eeef3bb53ec59'
R8_ID='d9b6b7ac0488c753e76721f4881929a01fa77c10bf9adbc51339cd139482885b'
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
    # The loader uses four-byte signatures. A denotes revision ten.
    return data.replace(b'0x394d5243',b'0x414d5243').replace(b'0x39525443',b'0x41525443')

def put(name,data):
    target=WORK/name
    target.parent.mkdir(parents=True,exist_ok=True)
    if isinstance(data,str):data=data.encode('utf-8')
    target.write_bytes(data)

def inputs(index,base):
    for name in ('asm_util.py','build_ground_islands.py','build_r4_islands.py','ground-islands.json'):
        put(name,frozen(name,index))
    older=BUNDLE.with_name('crm-p3-r6')
    assert sha((older/'FROZEN.json').read_bytes())==R6_INDEX
    signed=read(older/'FROZEN.json')['files']
    for name in ('r4-islands-audit.json','moving-r3-compact-islands-audit.json','moving-r3-compact-islands-whitelist.json','modules-r3.json'):
        key='evidence/'+name
        data=(older/key).read_bytes()
        assert sha(data)==signed[key],key
        if name=='r4-islands-audit.json':assert sha(data)==base['r4_islands']['audit_sha256']
        put(name,data)
    data=frozen('r8-state-scan.json',index)
    assert sha(data)==base['state_audit_sha256']
    put('r8-state-scan.json',data)

def proof_path(name):
    return name.replace('aim-review/','proof9-aim/').replace('view-review/','proof9-view/')

def regressions(index):
    prior=read(BUNDLE/'evidence/release-checks.json')
    suites=set(prior['actual_reports'].values())-{'check_package.py'}
    suites.update(('lower-review/lower-motion-probe.py','legacy-aim/first-pitch-probe.py','legacy-aim/integrate-aim.py',
                   'radial-review/right-r6-radial-test.py','radial-review/right-r6-radial.S','weapons-review/inspect_weapons.py',
                   'y-review/camera-y-classifier.S','y-review/route-r-buttons.S','aim-review/pose9.py','view-review/paired-view.py',
                   'read_variant_assets.py'))
    for name in sorted(suites):
        source=frozen(name,index).decode('utf-8').replace('\r\n','\n')
        source=source.replace('crm-p3-r9','crm-p3-r10').replace('RE4-CRM-P3R9','RE4-CRM-P3R10')
        source=proof_path(source)
        if name=='loader-r6-actual-test.py':
            source=signatures(source.encode()).decode()
            source=source.replace('0x414d5243,0x384d5243','0x414d5243,0x394d5243,0x384d5243')
            source=source.replace('0x41525443,0x38525443','0x41525443,0x39525443,0x38525443')
            source=source.replace('R8_R7_R6_R5_R4_R3_revision_headers_rejected','R9_R8_R7_R6_R5_R4_R3_revision_headers_rejected')
        if name=='lower-review/lower-right-proof.py':source=source.replace('R9','R10')
        if name=='variant-full-test.py':
            source=once(source,'from prepare_workspace import WORK,BUNDLE,BASE_ID,read,sha',
                        "from prepare_workspace import WORK,PROJECT,R8_ID,read,sha\nBUNDLE=PROJECT/'mods/crm-p3-r8';BASE_ID=R8_ID")
        # R8 is a frozen comparison target. Its fixture still owns aim-review.
        source=source.replace("R8/'proof9-aim/","R8/'aim-review/").replace("R8/'proof9-view/","R8/'view-review/")
        put(proof_path(name),source)
    for folder in ('legacy-aim','proof9-aim'):
        put(folder+'/aim-r8-main.S',(WORK/'aim-r8-main.S').read_bytes())
    put('proof9-view/aim-view.S',(WORK/'aim-view.S').read_bytes())
    cert=frozen('variant-review/assets/weapon-resource-verification.json',index)
    for item in json.loads(cert)['files']:
        name='variant-review/assets/private-'+item['name']+'.udas'
        data=(BASE/name).read_bytes()
        assert sha(data)==item['sha256']
        put(name,data)
    put('variant-review/assets/weapon-resource-verification.json',cert)

def prepare():
    assert not (OUT/'FROZEN.json').exists(),'R10 is frozen'
    assert sha((BUNDLE/'manifest.json').read_bytes())==BASE_ID and sha((BUNDLE/'FROZEN.json').read_bytes())==BASE_INDEX
    base=read(BUNDLE/'manifest.json')
    index=read(BUNDLE/'FROZEN.json')['files']
    for row in base['modules']:assert sha((BUNDLE/row['patch_file']).read_bytes())==row['patch_sha256']
    changes=WORK/'changes'
    for name,digest in base['assembly_sha256'].items():
        data=frozen(name,index)
        assert sha(data)==digest,name
        if (changes/name).is_file():data=(changes/name).read_bytes()
        put(name,signatures(data))
    extra=sorted(p.name for p in changes.glob('*.S') if p.name not in base['assembly_sha256'])
    for name in extra:put(name,(changes/name).read_bytes())
    inputs(index,base)
    layout=signatures(frozen('build_layout.py',index)).decode().replace('\r\n','\n')
    if extra:layout=once(layout,'SOURCE_FILES=MAIN_FILES','ISLAND_FILES += '+repr(extra)+'\nSOURCE_FILES=MAIN_FILES')
    builder=frozen('build_patch.py',index).decode().replace('\r\n','\n')
    builder=builder.replace('crm-p3-r9','crm-p3-r10').replace('P3R9','P3R10').replace('release_metadata_r9','release_metadata_r10')
    builder=once(builder,base['previous_manifest_sha256'],BASE_ID)
    builder=builder.replace('exact four R8 files','exact four R9 files').replace('recorded R8 files','recorded R9 files')
    builder=builder.replace('installed R8 release','installed R9 release')
    from integration import wire
    layout,builder=wire(layout,builder)
    put('build_layout.py',layout);put('build_patch.py',builder)
    put('release-loader.py',once(frozen('release-loader.py',index).decode(),'crm-p3-r9','crm-p3-r10'))
    regressions(index)
    print('Prepared R10 on frozen R9',BASE_ID)

if __name__=='__main__':prepare()
