"""Materialize the R7 build and test inputs from the byte-locked R6 release."""
from pathlib import Path
import hashlib
import json

WORK = Path(__file__).resolve().parent
BASE = WORK.parent/'crm-p3-r6'
BUNDLE = WORK.parents[2]/'mods/crm-p3-r6'
OUT = BUNDLE.with_name('crm-p3-r7')
BASE_ID = '7ae7cc5c46e33e281b60107b9581e0f386c7839acbe835d05dbf02625b931f3d'
BASE_INDEX = '6fdb73fcaef766f262e251d525b51efbdfe5f87fe96356e5561eeef3bb53ec59'
sha = lambda data: hashlib.sha256(data).hexdigest()
read = lambda path: json.loads(path.read_text(encoding='utf-8-sig'))


def frozen_file(name, index):
    archived = next((p for p in ('implementation/'+name,'evidence/'+name) if p in index), None)
    assert archived, name
    data = (BUNDLE/archived).read_bytes()
    assert sha(data)==index[archived], name
    return data


def replace_one(source, old, new):
    assert source.count(old)==1, old
    return source.replace(old,new)


def frozen_text(name, index):
    return frozen_file(name,index).decode('utf-8').replace('\r\n','\n')


def prepare():
    assert not (OUT/'FROZEN.json').exists(), 'The verified R7 package is immutable.'
    assert sha((BUNDLE/'manifest.json').read_bytes())==BASE_ID
    assert sha((BUNDLE/'FROZEN.json').read_bytes())==BASE_INDEX
    prev=read(BUNDLE/'manifest.json')
    index=read(BUNDLE/'FROZEN.json')['files']
    for item in prev['modules']:
        assert sha((BUNDLE/item['patch_file']).read_bytes())==item['patch_sha256']
    overrides=WORK/'changes'
    extra=[]
    for name,identity in prev['assembly_sha256'].items():
        data=frozen_file(name,index)
        assert sha(data)==identity,name
        if (overrides/name).is_file():
            data=(overrides/name).read_bytes()
        if name in ('aim-subsdk.S','gyro-main.S','sdk-r4-header.S','rtld-resolver-sdk.S'):
            data=data.replace(b'0x364d5243',b'0x374d5243').replace(b'0x36525443',b'0x37525443')
            assert b'0x374d5243' in data or b'0x37525443' in data
        (WORK/name).write_bytes(data)
    for path in sorted(overrides.glob('*.S')):
        if path.name not in prev['assembly_sha256']:
            (WORK/path.name).write_bytes(path.read_bytes())
            extra.append(path.name)
    for name in ('asm_util.py','build_ground_islands.py','build_r4_islands.py','r4-islands-audit.json',
                 'moving-r3-compact-islands-audit.json','moving-r3-compact-islands-whitelist.json',
                 'modules-r3.json','ground-islands.json'):
        (WORK/name).write_bytes(frozen_file(name,index))
    # The renderer obtains an ASLR-safe callback from main base + this RVA.
    # Resolve its word after final island placement, using the same symbol map
    # already used to check branches and literal loads.
    linker=frozen_text('build_r4_islands.py',index)
    linker=replace_one(linker,"int(line[6:],0)","(plan['symbols'][line[6:]] if line[6:] in plan['symbols'] else int(line[6:],0))")
    (WORK/'build_r4_islands.py').write_text(linker,encoding='utf-8')
    layout=frozen_text('build_layout.py',index).replace('0x36525443','0x37525443').replace('R6 ','R7 ')
    layout=replace_one(layout,'SOURCE_FILES=','ISLAND_FILES += '+repr(extra)+'\nSOURCE_FILES=')
    if 'aim-release.S' in extra:
        layout=replace_one(layout,"sa={'gyro_sdk_style'", "sa={'main_r7_camera_gate':isym['r7_camera_gate'],'gyro_sdk_style'")
        layout=replace_one(layout,"ua={'r6_reload_ref_delta'", "ua={'r7_reentry_offset':isym['r7_reentry_heading'],'r6_reload_ref_delta'")
    (WORK/'build_layout.py').write_text(layout,encoding='utf-8')
    builder=frozen_text('build_patch.py',index)
    builder=builder.replace('crm-p3-r6','crm-p3-r7').replace('P3R6','P3R7').replace('release_metadata_r6','release_metadata_r7')
    builder=replace_one(builder,'9ac541bb765070344140bcbf96d6fed3fcd52cf5546e106f423130863c28b4fb',BASE_ID)
    builder=replace_one(builder,"'bytes':1888","'bytes':2000")
    builder=replace_one(builder,"'end_exclusive':'0xb2cea0'","'hud_extension':'0xb2cea0','hud_reserved_bytes':32,'lowering_owner':'0xb2cf00','lowering_owner_bytes':16,'end_exclusive':'0xb2cf10'")
    builder=replace_one(builder,"'r6-state-scan.json'","'r7-state-scan.json'")
    if 'aim-release.S' in extra:
        builder=replace_one(builder,"(0x11f70,'r6_vault_controller_join'", "(0x11f70,'r7_controller_join'")
    builder=replace_one(builder,'From installed R5: verify the R5 receipt and roll back to its exact five-file baseline, then install and verify all four R6 modules. Use the active-file operator for short MTP sessions.',
                        'Upgrade the four installed R6 modules as one transaction. Restore their exact files from the R7 receipt for a direct R6 rollback.')
    builder=replace_one(builder,'Restore exact pre-install P2 and helper patch state using transaction receipt',
                        'Rollback restores the four R6 modules. Original restores the earlier five-file baseline using the R6 receipt.')
    (WORK/'build_patch.py').write_text(builder,encoding='utf-8')
    loader=replace_one(frozen_text('release-loader.py',index),'crm-p3-r6','crm-p3-r7')
    (WORK/'release-loader.py').write_text(loader,encoding='utf-8')

    # The shared read-only fixtures below execute bytes from this build.
    # Keep the R3/R4/R5 origins and report them as test boundaries.
    for name in ('input-r6-actual-test.py','loader-r6-actual-test.py','islands-r6-actual-test.py',
                 'transition-r6-actual-test.py','camera-actions-test.py','clutter-r6-test.py','sprint-timer-test.py',
                 'radial-review/right-r6-camera-actual-test.py','radial-review/right-r6-radial-test.py',
                 'radial-review/right-r6-radial.S','y-review/y-camera-proof.py','y-review/camera-y-classifier.S',
                 'y-review/r-route-proof.py','y-review/route-r-buttons.S','y-review/camera-actions-audit.py',
                 'y-review/vault-room-race-proof.py','weapons-review/test_weapon_candidate.py','weapons-review/inspect_weapons.py',
                 'weapons-review/test_weapon_ammo.py','weapons-review/test_weapon_layer.py'):
        target=WORK/name
        target.parent.mkdir(exist_ok=True,parents=True)
        if target.suffix=='.S':
            target.write_bytes(frozen_file(name,index))
            continue
        source=frozen_text(name,index).replace('crm-p3-r6','crm-p3-r7').replace('P3R6','P3R7')
        if name=='loader-r6-actual-test.py':
            source=source.replace('0x364d5243','0x374d5243').replace('0x36525443','0x37525443')
            source=source.replace('0x374d5243,0x354d5243','0x374d5243,0x364d5243,0x354d5243')
            source=source.replace('0x37525443,0x35525443','0x37525443,0x36525443,0x35525443')
            source=source.replace('R5_R4_R3_revision_headers_rejected','R6_R5_R4_R3_revision_headers_rejected')
        if name=='transition-r6-actual-test.py':
            source=source.replace('bytes(0x760)',"bytes(int(MAN['state']['end_exclusive'],0)-0xB2C740)")
            source=source.replace('addr+size<=self.b+0xB2CEA0','addr+size<=self.b+0xB2CF10')
            source=source.replace('0xB2CEA0','0xB2CF10')
        if name=='y-review/y-camera-proof.py':
            source=replace_one(source,"source.split('camera_r5_class_not_vault:',1)[1]", "source.split('// Native KEY_A/Y sets',1)[1].partition(chr(10))[2]")
        if name=='y-review/camera-actions-audit.py':
            # R7 starts the handoff on the first lowering frame. Interleave
            # the same room reset inside the actual rear episode on that frame.
            source=replace_one(source,'    scene.frame(action="lower")\n    assert scene.get(scene.transition','    assert scene.get(scene.transition')
            source=replace_one(source,'rejected=scene.frame()','rejected=scene.frame(action="lower")')
        target.write_text(source,encoding='utf-8')
    print('Prepared from R6',BASE_ID,'with',len(extra),'additional assembly sources.')


if __name__=='__main__':
    prepare()
