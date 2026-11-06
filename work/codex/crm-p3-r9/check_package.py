"""Verify R9 against the game, R8, its original HUD and its recorded change set."""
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
    assert m['id']=='RE4-CRM-P3R9' and m['previous_manifest_sha256']==BASE_ID
    assert {n['name'] for n in m['modules']}=={'main','sdk','subsdk0','rtld'}
    for module in m['modules']:check_module(module)
    for n,h in m['assembly_sha256'].items():assert sha((WORK/n).read_bytes())==h,n
    for n in ('sprint-r4-owner-candidate.S','ground-main-islands.S','right-radial.S','route-r-buttons.S','layer-rtld.S'):
        assert m['assembly_sha256'][n]==expected['assembly_sha256'][n],n
    scope={'aim-r8-main.S','aim-view.S'}
    base_files=read(BUNDLE/'FROZEN.json')['files']
    assert m['assembly_sha256'].keys()==expected['assembly_sha256'].keys()
    for name,identity in m['assembly_sha256'].items():
        old=signatures(frozen(name,base_files))
        if name in scope:
            assert sha(old)!=identity and (WORK/'changes'/name).is_file(),name
        else:
            assert sha(old)==identity,name
    assert REMOVED.isdisjoint(m['assembly_sha256'])
    mapping=read(WORK/'r4-islands.json')
    assert sha((WORK/'r4-islands.json').read_bytes())==m['r4_islands']['map_sha256']
    assert not any(n.startswith(('reticle_','preview_r','camera_r4_auto','camera_r4_ref','auto_r5_')) for n in mapping['symbols'])
    assert r.patched['main'][0x21d278:0x21d27c]==bytes.fromhex('cecaf797')
    entry_points=((0x12078,'r8_make_aim_view',True),(0x318f50,'r8_aim_pose_init',False),
                  (0x31842c,'r8_aim_weapon_world',True),(0x2e87e4,'r9_aim_laser_result',False),
                  (0x2b4f60,'r8_aim_fire_end',False))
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
    assert struct.unpack_from('<I',r.bins['rtld'])[0]==0x39525443
    assert struct.unpack_from('<I',r.bins['subsdk0'])[0]==0x394d5243 and struct.unpack_from('<I',r.bins['sdk'],516)[0]==0x394d5243
    assert r.bins['rtld'][4:]==(BASE/'integrated-rtld.bin').read_bytes()[4:]
    assert r.bins['sdk'][:516]==(BASE/'integrated-sdk.bin').read_bytes()[:516]
    state=read(WORK/'r8-state-scan.json')
    assert state['passed'] and state['main']['ranges']['r8_combined_state']['end_exclusive']==m['state']['end_exclusive']
    r.assert_unchanged()
    out=dict(passed=True,actual_package=r.meta,script_sha256=sha(Path(__file__).read_bytes()),preserved_ground=True,
             original_hud_bl=True,original_site_entry_points={hex(a):label for a,label,_ in entry_points},
             removed_sources=sorted(REMOVED),outside_declared_changes_original=True,
             limits=['In-game visual behavior and controller feel require a physical test.'])
    (WORK/'package-check.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
    print('Verified four R9 IPS, original HUD bytes, removed implementations, movement controls and retained ground support.')

if __name__=='__main__':run()
