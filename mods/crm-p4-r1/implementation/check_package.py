"""Verify P4R1 against the game, R9, its original HUD and its recorded change set."""
import importlib.util
import json
import struct
from pathlib import Path
from prepare_workspace import WORK, BASE, BUNDLE, BASE_ID, read, sha, REMOVED, frozen, signatures

spec=importlib.util.spec_from_file_location('r9_release',WORK/'release-loader.py')
r=importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)

def check_module(module):
    original=r.paths[module['name']].read_bytes()
    patched=r.patched[module['name']]
    header=(WORK.parents[2]/'game/upd_exefs'/module['name']).read_bytes()
    assert sha(header)==module['source_nso_sha256'] and header[0x40:0x60].hex().upper()==module['module_id']
    start=0
    for change in sorted(module['changes'],key=lambda c:int(c['flat'],16)):
        off=int(change['flat'],16);end=off+change['bytes']
        assert start<=off<end<=len(original)
        assert original[start:off]==patched[start:off]
        assert sha(original[off:end])==change['original_sha256'] and sha(patched[off:end])==change['new_sha256']
        start=end
    assert original[start:]==patched[start:]

def run():
    m=r.manifest
    expected=read(BUNDLE/'manifest.json')
    assert m['id']=='RE4-CRM-P4R1' and m['previous_manifest_sha256']==BASE_ID
    assert {n['name'] for n in m['modules']}=={'main','sdk','subsdk0','rtld'}
    for module in m['modules']:check_module(module)
    for n,h in m['assembly_sha256'].items():assert sha((WORK/n).read_bytes())==h,n
    for n in ('sprint-r4-owner-candidate.S','ground-main-islands.S','right-radial.S','route-r-buttons.S','layer-rtld.S'):
        assert m['assembly_sha256'][n]==expected['assembly_sha256'][n],n
    scope={p.name for p in (WORK/'changes').glob('*.S')}
    known={'aim-r8-main.S','aim-subsdk.S','aim-view.S','aim-release.S','camera-p3.S',
           'camera-transition-core.S','camera-transition-wrappers.S','lower-manual.S',
           'held-framing.S','interaction-look.S','knife-camera.S'}
    assert scope<=known,scope-known
    base_files=read(BUNDLE/'FROZEN.json')['files']
    assert set(m['assembly_sha256'])==set(expected['assembly_sha256'])|scope
    for name,identity in m['assembly_sha256'].items():
        if name in scope:
            assert sha((WORK/'changes'/name).read_bytes())==identity,name
            if name in expected['assembly_sha256']:assert sha(signatures(frozen(name,base_files)))!=identity,name
        else:
            assert sha(signatures(frozen(name,base_files)))==identity,name
    assert REMOVED.isdisjoint(m['assembly_sha256'])
    mapping=read(WORK/'r4-islands.json')
    for item in mapping['listing']:
        if not item.get('copied_literal'):continue
        line=(WORK/item['file']).read_text(encoding='utf-8').splitlines()[item['line']-1]
        target=line.split('//',1)[0].rsplit(',',1)[-1].strip()
        load=next(row for row in mapping['listing'] if row.get('file')==item['file'] and
                  row.get('line')==item['line'] and row['source'].startswith('ldr '))
        copy_label=load['source'].rsplit(',',1)[-1].strip()
        offset=item['pc']-mapping['symbols'][copy_label]
        src=mapping['symbols'][target]+offset
        assert r.patched['main'][item['pc']:item['pc']+4]==r.patched['main'][src:src+4],target
    assert sha((WORK/'r4-islands.json').read_bytes())==m['r4_islands']['map_sha256']
    assert not any(n.startswith(('reticle_','preview_r','camera_r4_auto','camera_r4_ref','auto_r5_')) for n in mapping['symbols'])
    assert r.patched['main'][0x21d278:0x21d27c]==bytes.fromhex('cecaf797')
    entry_points=((0x12078,'r8_make_aim_view',True),(0x318f50,'r8_aim_pose_init',False),
                  (0x31842c,'r8_aim_weapon_world',True),(0x2e87e4,'r9_aim_laser_result',False),
                  (0x2b4f60,'r8_aim_fire_end',False))
    from integration import NEW_HOOKS
    entry_points+=tuple((pc,label,link) for pc,label,link,_ in NEW_HOOKS)
    # Each real knife swing still computes its original blade segments and calls
    # the original hit routine, including its distance/flags arguments.
    original=r.paths['main'].read_bytes()
    assert r.patched['main'][0x320a9c:0x320ca8]==original[0x320a9c:0x320ca8]
    assert r.patched['main'][0x33b770:0x33b774]==original[0x33b770:0x33b774]
    assert r.patched['main'][0x2b4f20:0x2b4f24]==bytes.fromhex('e00317aa')
    for addr,label,link in entry_points:
        target=mapping['symbols'][label]
        op=(0x94000000 if link else 0x14000000)|(((target-addr)//4)&0x3ffffff)
        assert struct.unpack_from('<I',r.patched['main'],addr)[0]==op,label
    assert {'r8_lower_manual_step','r8_lower_manual_ease','r8_aim_capture','r8_aim_tick'}<=mapping['symbols'].keys()
    ground=read(WORK/'ground-islands.json')
    assert sha((WORK/'ground-islands.json').read_bytes())==expected['ground_islands']['map_sha256']
    pc=0x292a68;target=ground['symbols']['ground_heel']
    assert struct.unpack_from('<I',r.patched['main'],pc)[0]==0x94000000|(((target-pc)//4)&0x03ffffff)
    assert struct.unpack_from('<I',r.bins['rtld'])[0]==0x31345443
    assert struct.unpack_from('<I',r.bins['subsdk0'])[0]==0x31345243 and struct.unpack_from('<I',r.bins['sdk'],516)[0]==0x31345243
    assert r.bins['rtld'][4:]==(BASE/'integrated-rtld.bin').read_bytes()[4:]
    assert r.bins['sdk'][:516]==(BASE/'integrated-sdk.bin').read_bytes()[:516]
    state=read(WORK/'p4r1-state-scan.json')
    assert state['passed'] and state['main']['ranges']['p4r1_combined_state']['end_exclusive']==m['state']['end_exclusive']
    assert 'p4_action_restore' in mapping['symbols']
    audit=read(WORK/'r4-islands-audit.json')
    assert audit['last_capstone_end']==audit['text_size'] and sha((WORK/'r4-islands-audit.json').read_bytes())==m['r4_islands']['audit_sha256']
    r.assert_unchanged()
    out=dict(passed=True,actual_package=r.meta,script_sha256=sha(Path(__file__).read_bytes()),preserved_ground=True,
             original_hud_bl=True,original_site_entry_points={hex(a):label for a,label,_ in entry_points},
             removed_sources=sorted(REMOVED),outside_declared_changes_original=True,
             limits=['In-game visual behavior and controller feel require a physical test.'])
    (WORK/'package-check.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
    print('Verified four P4R1 IPS, original HUD bytes, removed implementations, movement controls and retained ground support.')

if __name__=='__main__':run()
