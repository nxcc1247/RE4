"""Build R8 on the exact R7 four-module release installed on the console."""
import hashlib
import json
from pathlib import Path

WORK=Path(__file__).resolve().parent
PROJECT=WORK.parents[2]
BASE=WORK.parent/'crm-p3-r7'
BUNDLE=PROJECT/'mods/crm-p3-r7'
OUT=PROJECT/'mods/crm-p3-r8'
BASE_ID='188aca52aa2d3d02678887cbb32861c459c727312667df14c72338384d069acf'
BASE_INDEX='b17990c7d7c64c76a9e7939bd345dd23555f15c76279db4d588a856b9bcf59c9'
R6_INDEX='6fdb73fcaef766f262e251d525b51efbdfe5f87fe96356e5561eeef3bb53ec59'
REMOVED={'reticle-main.S','preview-r6-main.S','camera-r4-auto.S'}
sha=lambda data:hashlib.sha256(data).hexdigest()
read=lambda path:json.loads(path.read_text(encoding='utf-8-sig'))

def once(source,old,new):
    assert source.count(old)==1,old
    return source.replace(old,new)

def frozen(name,index):
    for prefix in ('implementation/','evidence/'):
        key=prefix+name
        if key in index:
            data=(BUNDLE/key).read_bytes()
            assert sha(data)==index[key],name
            return data
    raise KeyError(name)

def text_file(name,index):
    return frozen(name,index).decode('utf-8').replace('\r\n','\n')

def replace_section(src,start,end,body):
    assert src.count(start)==src.count(end)==1,(start,end)
    a=src.index(start); b=src.index(end,a)
    return src[:a]+body+src[b:]

def prepare():
    assert not (OUT/'FROZEN.json').exists(),'The R8 release is already frozen.'
    assert sha((BUNDLE/'manifest.json').read_bytes())==BASE_ID
    assert sha((BUNDLE/'FROZEN.json').read_bytes())==BASE_INDEX
    base=read(BUNDLE/'manifest.json')
    index=read(BUNDLE/'FROZEN.json')['files']
    for row in base['modules']:
        assert sha((BUNDLE/row['patch_file']).read_bytes())==row['patch_sha256']
    changes=WORK/'changes'
    for name,identity in base['assembly_sha256'].items():
        if name in REMOVED:
            continue
        data=frozen(name,index)
        assert sha(data)==identity,name
        if (changes/name).is_file():data=(changes/name).read_bytes()
        if name in ('aim-subsdk.S','gyro-main.S','sdk-r4-header.S','rtld-resolver-sdk.S'):
            data=data.replace(b'0x374d5243',b'0x384d5243').replace(b'0x37525443',b'0x38525443')
            assert b'0x384d5243' in data or b'0x38525443' in data
        (WORK/name).write_bytes(data)
    extra=sorted(p.name for p in changes.glob('*.S') if p.name not in base['assembly_sha256'])
    for name in extra:(WORK/name).write_bytes((changes/name).read_bytes())
    for name in ('asm_util.py','build_ground_islands.py','build_r4_islands.py','ground-islands.json'):
        (WORK/name).write_bytes(frozen(name,index))
    # R7 reused these audited read-only inputs from R6; the game-image and
    # original island audit hashes are also bound by the R7 manifest.
    older=BUNDLE.with_name('crm-p3-r6')
    assert sha((older/'FROZEN.json').read_bytes())==R6_INDEX
    older_index=read(older/'FROZEN.json')['files']
    for name in ('r4-islands-audit.json','moving-r3-compact-islands-audit.json','moving-r3-compact-islands-whitelist.json','modules-r3.json'):
        key='evidence/'+name
        data=(older/key).read_bytes()
        assert sha(data)==older_index[key],name
        if name=='r4-islands-audit.json':assert sha(data)==base['r4_islands']['audit_sha256']
        (WORK/name).write_bytes(data)
    layout=text_file('build_layout.py',index)
    for name in REMOVED:
        layout=once(layout,repr(name)+',','') if repr(name)+',' in layout else once(layout,','+repr(name)+']',']')
    layout=once(layout,"ISLAND_FILES += ['aim-release.S']", 'ISLAND_FILES += '+repr(['aim-release.S']+extra))
    layout=layout.replace('0x37525443','0x38525443').replace('R7 ','R8 ')
    builder=text_file('build_patch.py',index).replace('mods/crm-p3-r7','mods/crm-p3-r8').replace('P3R7','P3R8').replace('release_metadata_r7','release_metadata_r8')
    builder=once(builder," (0x21d278,'reticle_camera_tail',True,branch(0x21d278,0xfdb0,True).hex()),\n",'')
    builder=once(builder,'7ae7cc5c46e33e281b60107b9581e0f386c7839acbe835d05dbf02625b931f3d',BASE_ID)
    builder=once(builder,"'r7-state-scan.json'","'r8-state-scan.json'")
    builder=once(builder,"'auto_recenter':'0xb2cc80','auto_recenter_bytes':48,",'')
    builder=once(builder,"'preview_state':'0xb2cd20','preview_reserved_bytes':192","'aim_entry_state':'0xb2cd20','aim_entry_reserved_bytes':192")
    builder=once(builder,"'hud_extension':'0xb2cea0','hud_reserved_bytes':32","'lower_motion_state':'0xb2cea0','lower_motion_reserved_bytes':96")
    builder=once(builder,"'bytes':2000","'bytes':2080")
    builder=once(builder,"'end_exclusive':'0xb2cf10'","'aim_display':'0xb2cf10','aim_display_bytes':80,'end_exclusive':'0xb2cf60'")
    builder=once(builder,'Upgrade the four installed R6 modules as one transaction. Restore their exact files from the R7 receipt for a direct R6 rollback.','Install directly over the exact four R7 files. Rollback restores the recorded R7 files.')
    builder=once(builder,'Rollback restores the four R6 modules. Original restores the earlier five-file baseline using the R6 receipt.','Rollback returns to the installed R7 release and its four verified files.')
    from integration import wire
    layout,builder=wire(layout,builder)
    (WORK/'build_layout.py').write_text(layout,encoding='utf-8')
    (WORK/'build_patch.py').write_text(builder,encoding='utf-8')
    (WORK/'release-loader.py').write_text(once(text_file('release-loader.py',index),'crm-p3-r7','crm-p3-r8'),encoding='utf-8')
    from regression_setup import prepare_regressions
    prepare_regressions(index)
    print('Prepared R8 from installed R7',BASE_ID)

if __name__=='__main__':
    prepare()
