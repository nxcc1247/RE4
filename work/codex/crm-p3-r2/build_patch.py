"""Identity-bound multi-module IPS32 build; no device access or deployment."""
from pathlib import Path
from datetime import datetime,timezone,timedelta
import hashlib,json,struct,sys
from build_layout import layout
sys.path.insert(0,r'D:\RE4\tools')
import ips_patch
O=Path(__file__).parent;P=Path(r'D:\RE4');OUT=P/'mods/crm-p3-r2'
sha=lambda b:hashlib.sha256(b).hexdigest()
def branch(src,dst,link=False):
    delta=(dst-src)//4
    assert src%4==dst%4==0 and -(1<<25)<=delta<1<<25
    return struct.pack('<I',(0x94000000 if link else 0x14000000)|(delta&0x3ffffff))
HOOKS=[(0x260164,'physical_snapshot',False,'a80240b9'),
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
 (0x33e918,'gyro_alt_yaw',False,'62b600bd')]
def build():
    budget=layout();assert all(x['remaining']>=0 for x in budget.values()),budget
    identity=json.loads((O/'gyro-modules.json').read_text())
    sources={'main':P/'game/main_102_flat.bin','sdk':O.parent/'crm-p3/gyro-sdk-flat.bin','subsdk0':O.parent/'crm-p3/gyro-subsdk0-flat.bin'}
    caves={'main':(0x655850,0x656000),'sdk':(0x4e7960,0x4e8000),'subsdk0':(0x3418c8,0x342000)}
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
            for pc,label,link,expected in HOOKS:
                old=bytes.fromhex(expected);assert flat[pc:pc+4]==old,(hex(pc),flat[pc:pc+4].hex(),expected)
                changes.append((pc,old,branch(pc,sym[label],link)))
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
    assembly={n:sha((O/n).read_bytes()) for n in ('shared-main.S','camera-p3.S','pitch-mainbridge.S','framing-main.S','bridges-main.S','gyro-main.S','gyro-sdk.S','input-sdk.S','pitch-sdk.S','follow-sdk-bridge.S','aim-subsdk.S','moving-aim.S','follow-subsdk.S')}
    manifest={'schema_version':1,'id':'RE4-CRM-P3R2','title_id':'010099A00BC1E000','built_at':datetime.now(timezone(timedelta(hours=8))).isoformat(),
        'modules':modules,'assembly_sha256':assembly,'code_budget':budget,'offline_verified':False,'hardware_verified':False,
        'state':{'start':'0xb2c740','bytes':320,'sampler':'0xb2c780','pitch':'0xb2c800','pitch_bytes':24,'follow':'0xb2c820','follow_bytes':64,'end_exclusive':'0xb2c880'},
        'features':['P2 ordinary camera-relative walk/run','physical right-stick plus gyro normal aiming','camera-facing aim entry','eight-way aim displacement via native pre-collision helper',
          'Vertical camera position orbits a body pivot at local height 1050; horizontal shoulder offset and manual yaw retained',
          'Default horizontal depth 2700 versus R1 3000 (10% closer); default eye height about 2058.8 versus 1815, downward angle about 20.49 degrees',
          'Standard-gun aim movement in both native camera A and 11; native reload phase 4 substates 0..3 also allow movement after aim-button release',
          'Continuous vertical right-stick pitch, release holds; native vertical inversion setting respected',
          'Horizontal positional chase smoothing before native collision; keep=3/(3+dt), maximum lag 192 per axis; manual yaw retained'],
        'limits':['Hardware tests pending; no visual/IPC/device scheduling proof','Moving aim/reload limited to shared standard-gun ready/fire/reload states; scope/knife/special handlers preserve native behavior',
          'No new aim-strafe leg animation; feet may slide','Aim movement speed is a new tunable 30 world units per dt=1 frame',
          'Camera pose change is ordinary Chase only; aim camera calibration retained','Cross-thread camera/aim-entry timing requires hardware transition checks',
          'Full-body calculation uses assumed body bounds; actual running feet, slopes and dynamic camera rows need hardware confirmation',
          'Nominal no-lag body proxy fits the orbit sweep, but dynamic lag, real animated feet and slopes may crop it; no all-extreme full-body guarantee',
          'Walls may move the camera inward; original collision routine retained',
          'Native reload timing, ammunition updates and animations are not rewritten; full clip/ammunition behavior still requires hardware checks',
          'Follow resets on gate invalidation, player identity, initialization, stale input, bad dt or large anchor jumps; no proven independent scene id',
          'No claim to reproduce RE4 Remake internal camera parameters; local implementation targets requested feel'],
        'upgrade':'From installed P3R1: use its frozen installer/receipt Rollback, verify exact P2 baseline, then install this bundle in the same DBI connection',
        'fallback':'Restore exact pre-install P2 and helper patch state using transaction receipt','format':'IPS32/EEOF; records = flat VA + 0x100'}
    (OUT/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    return manifest
if __name__=='__main__':
    m=build();print(json.dumps({'modules':[{k:x[k] for k in ('name','patch_size','patch_sha256')} for x in m['modules']],'budget':m['code_budget'],'offline_verified':False},indent=2))
