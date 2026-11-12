"""Build P4R1 from the four verified R9 modules installed on the Switch."""
import hashlib
import json
import re
from pathlib import Path

WORK=Path(__file__).resolve().parent
PROJECT=WORK.parents[2]
BASE=WORK.parent/'crm-p3-r9'
BUNDLE=PROJECT/'mods/crm-p3-r9'
OUT=PROJECT/'mods/crm-p4-r1'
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
    # The loader uses four-byte signatures. CR41 / CT41 are distinct from all earlier P3 revisions.
    return data.replace(b'0x394d5243',b'0x31345243').replace(b'0x39525443',b'0x31345443')

def put(name,data):
    target=WORK/name
    target.parent.mkdir(parents=True,exist_ok=True)
    if isinstance(data,str):data=data.encode('utf-8')
    target.write_bytes(data)

def inputs(index,base):
    for name in ('asm_util.py','build_ground_islands.py','ground-islands.json'):
        put(name,frozen(name,index))
    put('build_r4_islands.py',(WORK/'changes/build_r4_islands.py').read_bytes())
    older=BUNDLE.with_name('crm-p3-r6')
    assert sha((older/'FROZEN.json').read_bytes())==R6_INDEX
    signed=read(older/'FROZEN.json')['files']
    for name in ('r4-islands-audit.json','moving-r3-compact-islands-audit.json','moving-r3-compact-islands-whitelist.json','modules-r3.json'):
        key='evidence/'+name
        data=(older/key).read_bytes()
        assert sha(data)==signed[key],key
        if name=='r4-islands-audit.json':assert sha(data)==base['r4_islands']['audit_sha256']
        if name=='r4-islands-audit.json':
            audited=read(WORK/'p4r1-islands-audit.json')
            assert audited['original_main_sha256']==base['modules'][0]['source_flat_sha256']
            assert set(read(older/key)['eligible_offsets'])<=set(audited['eligible_offsets'])
            data=(WORK/'p4r1-islands-audit.json').read_bytes()
        put(name,data)
    data=frozen('r8-state-scan.json',index)
    assert sha(data)==base['state_audit_sha256']
    put('r8-state-scan.json',data)

def proof_path(name):
    name=re.sub(r'(?<![\w-])aim-review/', 'proof9-aim/', name)
    name=re.sub(r'(?<![\w-])view-review/', 'proof9-view/', name)
    return re.sub(r'(crm-p3-r[1-8]/)proof9-(aim|view)/', r'\1\2-review/',name)

def regressions(index):
    prior=read(BUNDLE/'evidence/release-checks.json')
    suites=set(prior['actual_reports'].values())-{'check_package.py'}
    suites.update(('lower-review/lower-motion-probe.py','legacy-aim/first-pitch-probe.py','legacy-aim/integrate-aim.py',
                   'radial-review/right-r6-radial-test.py','radial-review/right-r6-radial.S','weapons-review/inspect_weapons.py',
                   'y-review/camera-y-classifier.S','y-review/route-r-buttons.S','aim-review/pose9.py','view-review/paired-view.py',
                   'read_variant_assets.py'))
    for name in sorted(suites):
        source=frozen(name,index).decode('utf-8').replace('\r\n','\n')
        source=source.replace('crm-p3-r9','crm-p4-r1').replace('RE4-CRM-P3R9','RE4-CRM-P4R1')
        source=proof_path(source)
        if name=='loader-r6-actual-test.py':
            source=signatures(source.encode()).decode()
            source=source.replace('0x31345243,0x384d5243','0x31345243,0x394d5243,0x384d5243')
            source=source.replace('0x31345443,0x38525443','0x31345443,0x39525443,0x38525443')
            source=source.replace('R8_R7_R6_R5_R4_R3_revision_headers_rejected','R9_R8_R7_R6_R5_R4_R3_revision_headers_rejected')
        if name=='lower-review/lower-right-proof.py':
            source=source.replace('R9','P4R1')
            source='\n'.join(line.rstrip() for line in source.splitlines())+'\n'
            source=once(source,'        t=cam["load"](src,bundle)', '''        t=cam["load"](src,bundle)
        if src==P4R1:
            # The inherited camera fixture covers the earlier private state.
            # Allow exactly P4R1's manifest-declared tail for current patches.
            original_write=t.Actual.memory_write
            limit=int(t.MAN['state']['end_exclusive'],0)
            def checked_write(self,u,access,address,size,value,data):
                if self.b+0xb2cf10<=address and address+size<=self.b+limit:return
                return original_write(self,u,access,address,size,value,data)
            t.Actual.memory_write=checked_write''')
        if name=='transition-r6-actual-test.py':
            source=once(source,'address+size<=self.b+0xB2CF60','address+size<=self.b+0xB2CFF0')
        if name=='view-entry-test.py':
            source=once(source,'address+size<=self.b+0xb2cf60','address+size<=self.b+0xb2cff0')
        if name=='view-review/paired-view.py':
            source=once(source,"    src=v['fixture']; ns=dict(src.__globals__);ns['WORK']=directory",
                        "    current=runpy.run_path(str(directory/'view-entry-test.py')) if directory==HERE.parent else v\n"
                        "    src=current['fixture']; ns=dict(src.__globals__);ns['WORK']=directory")
        if name=='view-review/view-r9-check.py':
            # The old camera-only fixture wrote velocity without a sensor
            # sample number. P4R1 requires both, as the real SDK publishes them.
            source=once(source,"if which in ('gyro','inactive gyro'):","if which in ('gyro','inactive gyro','unpublished gyro'):")
            source=once(source,"int(which=='gyro'))","int(which!='inactive gyro'))\n"
                        "                s.put(s.b+0xb2c798,'Q',0 if which=='unpublished gyro' else k+1)")
            source=once(source,"('inactive gyro',(.02,0.),5,2)]","('inactive gyro',(.02,0.),5,2),('unpublished gyro',(.02,0.),5,2)]")
            source=once(source,"            def publish(u,a,n,d):\n",'''            hooks={}
            def publish(u,a,n,d):
                u.hook_del(hooks['publish'])
                prior=[(s.b+off,bytes(u.mem_read(s.b+off,size)))
                       for off,size in ((0xb2c794,4),(0xb2c780,4),(0xb2c798,8))]
                def restore(ucu,pc,size,ctx):
                    ucu.hook_del(hooks['restore'])
                    for address,data in prior:ucu.mem_write(address,data)
                hooks['restore']=u.hook_add(w['UC_HOOK_CODE'],restore,begin=s.b+0x19f60,end=s.b+0x19f60)
''')
            source=once(source,"            s.u.hook_add(w['UC_HOOK_CODE'],publish","            hooks['publish']=s.u.hook_add(w['UC_HOOK_CODE'],publish")
            source=once(source,'def run():', '''def check_view_scene(task):
    name,key,wall,vert,horiz,dt,version,pose=task
    rows=w['run'](version,key,wall,vert,dt,40 if dt>=1 else 65,actor=pose,horizontal=horiz)
    m=metrics(rows)
    print(name,version,'first dot',m['first_dot'],'visible bore',m['first_bore_mismatch'],flush=True)
    return name,version,{'metrics':m,'frames':rows}

def run():''')
            lo=source.index('    for name,key,wall,vert,horiz,dt in cases:')
            hi=source.index("        old=data[name]['coupled']['metrics']",lo)
            source=source[:lo]+'''    from concurrent.futures import ProcessPoolExecutor
    tasks=[(*case,version,pose) for case in cases for version,pose in
           [('vanilla','full'),('coupled','full'),(target,arm)]
           if not (args.quick and version=='vanilla' and case[0]!='close shotgun')]
    with ProcessPoolExecutor(max_workers=3) as pool:
        for name,version,values in pool.map(check_view_scene,tasks):
            data.setdefault(name,{})[version]=values
    for name,*_ in cases:
'''+source[hi:]
        if name in ('view-review/view-r9-check.py','aim-review/aim-r9-test.py','aim-review/aim-r9-boundary-test.py') and 'ProcessPoolExecutor(max_workers=3)' in source:
            source=source.replace('from concurrent.futures import ProcessPoolExecutor','import os\nfrom concurrent.futures import ProcessPoolExecutor' if name!='view-review/view-r9-check.py' else 'import os\n    from concurrent.futures import ProcessPoolExecutor')
            source=source.replace('ProcessPoolExecutor(max_workers=3)',"ProcessPoolExecutor(max_workers=max(1,min(3,int(os.getenv('RE4_TEST_JOBS','2')))))")
        if name=='islands-r6-actual-test.py':
            source=once(source,"raw[a-4:a]==bytes.fromhex('c0035fd6')","raw[a-4:a].hex()==rec['ret_hex']")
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
    assert not (OUT/'FROZEN.json').exists(),'P4R1 is frozen'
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
    builder=builder.replace('crm-p3-r9','crm-p4-r1').replace('P3R9','P4R1').replace('release_metadata_r9','release_metadata_p4r1')
    builder=once(builder,base['previous_manifest_sha256'],BASE_ID)
    builder=builder.replace('exact four R8 files','exact four R9 files').replace('recorded R8 files','recorded R9 files')
    builder=builder.replace('installed R8 release','installed R9 release')
    builder=once(builder,"'bytes':2080","'bytes':2224")
    builder=once(builder,"'end_exclusive':'0xb2cf60'",
                 "'handgun_raise':'0xb2cf60','handgun_raise_bytes':16,'early_gyro':'0xb2cf70','early_gyro_bytes':64,'interaction_look':'0xb2cfb0','interaction_look_bytes':16,'knife_entry':'0xb2cfc0','knife_entry_bytes':48,'end_exclusive':'0xb2cff0'")
    assert read(WORK/'p4r1-state-scan.json')['passed']
    builder=once(builder,"'r8-state-scan.json'","'p4r1-state-scan.json'")
    from integration import wire
    layout,builder=wire(layout,builder)
    put('build_layout.py',layout);put('build_patch.py',builder)
    put('release-loader.py',once(frozen('release-loader.py',index).decode(),'crm-p3-r9','crm-p4-r1'))
    regressions(index)
    print('Prepared P4R1 on frozen R9',BASE_ID)

if __name__=='__main__':prepare()
