"""Identity-bound multi-module IPS32 build; no device access or deployment."""
from pathlib import Path
from datetime import datetime,timezone,timedelta
import hashlib,json,struct,sys
from build_layout import layout,SOURCE_FILES
from release_metadata_p4r1 import FEATURES, LIMITS, CONTROLS
from build_ground_islands import build as build_islands
sys.path.insert(0,r'D:\RE4\tools')
import ips_patch
O=Path(__file__).parent;P=Path(r'D:\RE4');OUT=P/'mods/crm-p4-r1'
sha=lambda b:hashlib.sha256(b).hexdigest()
def branch(src,dst,link=False):
    delta=(dst-src)//4
    assert src%4==dst%4==0 and -(1<<25)<=delta<1<<25
    return struct.pack('<I',(0x94000000 if link else 0x14000000)|(delta&0x3ffffff))
HOOKS=[(0x260164,'omni_physical_snapshot',False,'a80240b9'),
 (0x260a9c,'input_hook',False,'090b40f9'),
 (0x19ccc,'camera_hook',True,branch(0x19ccc,0x18520,True).hex()),
 (0x311778,'movement_hook',True,'e00313aa'),
 (0x33e0f8,'aim_pointer_legacy',False,'94e246f9'),
 (0x33e7b8,'aim_pointer_alternate',False,'b5e246f9'),
 (0x25fb78,'gyro_poll',True,branch(0x25fb78,0x25f680,True).hex()),
 (0x33e304,'gyro_pitch',False,'a428231e'),
 (0x33e3c0,'gyro_yaw',False,'672645bd'),
 (0x33e3d8,'gyro_overflow',False,'612605bd'),
 (0x33e888,'gyro_alt_pitch',False,'e528251e'),
 (0x33e918,'gyro_alt_yaw',False,'62b600bd'),
 (0x19ce0,'camera_r3_postcollision',True,'e10b40bd'),
 (0x315f0c,'reload_r3_entry',True,branch(0x315f0c,0x338230,True).hex()),
 (0x2b8098,'layer_mainbridge',True,'e00313aa'),
 (0x292a68,'ground_heel',True,branch(0x292a68,0x82b0,True).hex()),
 (0x22149c,'omni_hid_capture',True,'9a1a0079'),
 (0x22193c,'omni_hid_capture',True,'9a1a0079'),
 (0x221df0,'omni_hid_capture',True,'9a1a0079'),
 (0x25f7e4,'omni_raw_commit',True,'880a40b9'),
 (0x2b8f38,'omni_motion_rate',False,'01dc40bd'),
 (0x12040,'camera_r4_final_publish',True,branch(0x12040,0x138b0,True).hex()),
 (0x19b70,'reload_r4_camera_predicate',True,'b0f60b94'),
 (0x19bd4,'reload_r4_camera_predicate',True,'97f60b94'),
 *[(pc,'camera_r5_native_reset',True,branch(pc,0x19a80,True).hex()) for pc in (0x111d4,0x11320,0x11348,0x115f8,0x11d70)],
 (0x4e8b1c,'camera_r5_room_commit',True,'e0030032'),
 (0x11f70,'r7_controller_join',False,'c80240f9'),
 (0x260270,'r6_look_swap_left',False,'482400b0'),
 (0x2602d4,'r6_look_suppress_swap',False,'7f120079'),
 (0x2607d8,'r6_look_suppress_input',False,'7f7e00a9')]
HOOKS += [(pc,'r6_weapon_held_reload',True,branch(pc,0x316b00,True).hex()) for pc in (0x3271d0,0x32747c,0x335264,0x3354e8)]

HOOKS += [(73848, 'r8_make_aim_view', True, 'ba1f0094'), (3247952, 'r8_aim_pose_init', False, 'f70f1cf8'), (3245100, 'r8_aim_weapon_world', True, '5172fe97'), (3049444, 'r9_aim_laser_result', False, 'f603002a'), (2838368, 'r8_aim_fire_end', False, '68ae40b9')]

HOOKS += [(3248160, 'p4r1_hand_layer', False, 'e80f1dfc'), (3276636, 'p4r1_knife_init', True, '0dcff397')]

def build():
    assert not (OUT/'PREPARED.json').exists() and not (OUT/'FROZEN.json').exists(), 'Release already prepared/frozen; do not rebuild in place'
    budget=layout();assert all(x['remaining']>=0 for x in budget.values() if 'remaining' in x),budget
    islands=build_islands()
    r4_islands=json.loads((O/'r4-islands.json').read_text())
    identity=json.loads((O/'modules-r3.json').read_text())
    sources={'main':P/'game/main_102_flat.bin','sdk':O.parent/'crm-p3/gyro-sdk-flat.bin','subsdk0':O.parent/'crm-p3/gyro-subsdk0-flat.bin','rtld':O.parent/'crm-p3-r5/rtld-r3-flat.bin'}
    caves={'main':(0x655850,0x656000),'sdk':(0x4e7960,0x4e8000),'subsdk0':(0x3418c8,0x342000),'rtld':(0x19a0,0x2000)}
    modules=[];OUT.mkdir(exist_ok=True,parents=True)
    for name,path in sources.items():
        flat=path.read_bytes();nso=(P/'game/upd_exefs'/name).read_bytes();idt=identity[name]
        assert sha(flat)==idt['flat_sha256'] and sha(nso)==idt['nso_sha256'],name
        bid=nso[0x40:0x60].hex().upper();assert bid==idt['header']['build_id'],name
        start,end=caves[name];assert flat[start:end]==bytes(end-start),name
        code=(O/f'integrated-{name}.bin').read_bytes();sym=json.loads((O/f'integrated-{name}-symbols.json').read_text())
        assert len(code)<=end-start
        changes=[(start,bytes(len(code)),code)]
        if name=='main':
            sym.update(islands['symbols'])
            for c in islands['chunks']:
                changes.append((c['offset'],bytes.fromhex(c['original_hex']),bytes.fromhex(c['new_hex'])))
            for c in r4_islands['chunks']:
                changes.append((c['offset'],bytes.fromhex(c['original_hex']),bytes.fromhex(c['new_hex'])))
            for pc,label,link,expected in HOOKS:
                old=bytes.fromhex(expected);assert flat[pc:pc+4]==old,(hex(pc),flat[pc:pc+4].hex(),expected)
                changes.append((pc,old,branch(pc,sym[label],link)))
        intervals=sorted((off,off+len(new))for off,old,new in changes)
        assert all(a[1]<=b[0]for a,b in zip(intervals,intervals[1:])),('overlapping writes',name)
        modified=bytearray(flat)
        for off,old,new in changes:
            assert flat[off:off+len(old)]==old
            modified[off:off+len(new)]=new
        patch,records=ips_patch.make_ips(bytes(256)+flat,bytes(256)+modified,ips32=True)
        kind,parsed=ips_patch.parse_ips(patch);assert kind=='IPS32' and parsed==records and patch.endswith(b'EEOF')
        applied=bytearray(flat)
        for offset,data in records:
            a=offset-256;assert any(off<=a and a+len(data)<=off+len(new) for off,old,new in changes)
            applied[a:a+len(data)]=data
        assert applied==modified
        filename=bid.rstrip('0')
        if len(filename)%2:filename+='0'
        filename+='.ips'
        (OUT/filename).write_bytes(patch)
        modules.append({'name':name,'module_id':bid,'patch_file':filename,'patch_size':len(patch),'patch_sha256':sha(patch),
            'source_flat_sha256':sha(flat),'source_nso_sha256':sha(nso),'code_sha256':sha(code),'code_start':hex(start),'code_end':hex(start+len(code)),
            'changes':[{'flat':hex(off),'bytes':len(new),'original_sha256':sha(old),'new_sha256':sha(new)} for off,old,new in changes]})
    assembly={n:sha((O/n).read_bytes()) for n in SOURCE_FILES}
    manifest={'schema_version':1,'id':'RE4-CRM-P4R1','title_id':'010099A00BC1E000','built_at':datetime.now(timezone(timedelta(hours=8))).isoformat(),
        'modules':modules,'assembly_sha256':assembly,'code_budget':budget,'offline_verified':False,'hardware_verified':False,
        'state':{'start':'0xb2c740','bytes':2224,'sampler':'0xb2c780','pitch':'0xb2c800','pitch_bytes':24,'follow':'0xb2c820','follow_bytes':64,'rtld_pointer':'0xb2c7e8','leg_layer':'0xb2c880','leg_layer_bytes':896,'raw_left':'0xb2cc00','raw_left_bytes':48,'ordinary_amplitude':'0xb2cc30','ordinary_amplitude_bytes':16,'camera_transition':'0xb2cc40','camera_transition_bytes':64,'right_raw':'0xb2ccc0','right_raw_reserved_bytes':96,'aim_entry_state':'0xb2cd20','aim_entry_reserved_bytes':192,'camera_action_state':'0xb2cde0','camera_action_bytes':192,'lower_motion_state':'0xb2cea0','lower_motion_reserved_bytes':96,'lowering_owner':'0xb2cf00','lowering_owner_bytes':16,'aim_display':'0xb2cf10','aim_display_bytes':80,'handgun_raise':'0xb2cf60','handgun_raise_bytes':16,'early_gyro':'0xb2cf70','early_gyro_bytes':64,'interaction_look':'0xb2cfb0','interaction_look_bytes':16,'knife_entry':'0xb2cfc0','knife_entry_bytes':48,'end_exclusive':'0xb2cff0'},
        'ground_islands':{'count':islands['island_count'],'patch_bytes':islands['patch_bytes'],'map_sha256':sha((O/'ground-islands.json').read_bytes()),'audit_sha256':islands['audit_sha256'],'entry':hex(islands['symbols']['ground_heel'])},
        'r4_islands':{'count':r4_islands['island_count'],'patch_bytes':r4_islands['patch_bytes'],'map_sha256':sha((O/'r4-islands.json').read_bytes()),'audit_sha256':r4_islands['audit_sha256']},
        'features':FEATURES, 'limits':LIMITS, 'controls':CONTROLS,
        'upgrade':'Install directly over the exact four R9 files. Rollback restores the recorded R9 files.',
        'fallback':'Rollback returns to the installed R9 release and its four verified files.','format':'IPS32/EEOF; records = flat VA + 0x100'}
    manifest['previous_manifest_sha256']='81b70fe8ef4d3aa8378e2053b07a1e6beba321eabc9ac690b0fed940ad68319b'
    manifest['state_audit_sha256']=sha((O/'p4r1-state-scan.json').read_bytes())
    (OUT/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    return manifest
if __name__=='__main__':
    m=build();print(json.dumps({'modules':[{k:x[k] for k in ('name','patch_size','patch_sha256')} for x in m['modules']],'budget':m['code_budget'],'offline_verified':False},indent=2))
