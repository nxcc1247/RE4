"""Exercise two original Leon body archives selected by the shipped loader."""
from pathlib import Path
from contextlib import contextmanager
import argparse
import hashlib
import json
import math
import struct
import sys
import tempfile
sys.dont_write_bytecode=True

from gyro_pipeline import Body,HERE,R9,WORK,pack,release,sha,vec
from gyro_paired import CameraPair,warm_camera,w
from producer import RAW,R
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM

R3=WORK.parent/'crm-p3-r3';R6=WORK.parent/'crm-p3-r6';MOD6=Path(r'D:\RE4\mods\crm-p3-r6')
NAMES=('pl00','pl08');uq=lambda b,p:struct.unpack_from('<Q',b,p)[0]
uw=lambda b,p:struct.unpack_from('<I',b,p)[0]
digest=lambda b:hashlib.sha256(b).hexdigest()

def select(costume):
    u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);u.mem_map(0,0x2200000);u.mem_write(0,RAW);owner=0x2000000
    u.mem_write(owner+0x503c,bytes((0,costume)));u.reg_write(R.UC_ARM64_REG_X8,owner)
    u.emu_start(0x336ea0,0x336eb0,count=16)
    typ=u.reg_read(R.UC_ARM64_REG_X0);actual=u.reg_read(R.UC_ARM64_REG_X1);assert (typ,actual)==(0,costume)
    # 494B38/B3C save exactly these two selector inputs in w22 and w20.
    u.reg_write(R.UC_ARM64_REG_X20,typ);u.reg_write(R.UC_ARM64_REG_X22,actual)
    u.reg_write(R.UC_ARM64_REG_X25,0xb1ae08);u.mem_write(0xb1ae08,pack('Q',owner));u.mem_write(uq(RAW,0xb26dd8),pack('Q',owner+0x8000))
    u.emu_start(0x494b8c,0x494c94,count=64);assert u.reg_read(R.UC_ARM64_REG_PC)==0x494c94
    regid=u.reg_read(R.UC_ARM64_REG_X20);ptr=u.reg_read(R.UC_ARM64_REG_X0);name=bytes(u.mem_read(ptr,36)).split(b'\0',1)[0].decode()
    assert name=='em/'+NAMES[costume]+'.das';return dict(player_type=typ,costume=actual,file_id=hex(regid),registered=name)

def assets(root):
    frozen=json.loads((MOD6/'FROZEN.json').read_bytes());key='implementation/weapons-review/preview-support/read_weapon_assets.py';reader=(MOD6/key).read_bytes()
    assert digest(reader)==frozen['files'][key]
    src=reader.decode().replace('\r\n','\n');old="('wep01','wep02','wep05','wep06','wep07','wep11','wep15','wep38')"
    assert src.count(old)==1;src=src.replace(old,repr(NAMES)).replace("R3=HERE.parents[2]/'crm-p3-r3'",f'R3=Path({str(R3)!r})')
    prev=sys.argv[:]
    try:
        sys.argv=['verify-original-body',*NAMES];exec(compile(src,'verified-body-reader','exec'),{'__file__':str(root/'reader.py'),'__name__':'__main__'})
    finally:sys.argv=prev
    result=json.loads((root/'weapon-resource-verification.json').read_bytes());result['published_reader_sha256']=digest(reader);return result

def body_resource(raw):
    arc=raw[uw(raw,0x2c):];entries=uw(arc,0);assert 4<entries<512
    a,b=struct.unpack_from('<II',arc,0x10);model=arc[a:b];n=model[0x29];offset=uq(model,0);assert offset+16*n<=len(model)
    bones=[]
    for i in range(n):
        p=offset+16*i;part,parent=model[p:p+2];assert parent==255 if i==0 else parent<i
        pos=struct.unpack_from('<3f',model,p+4);assert all(math.isfinite(x) for x in pos)
        bones.append(dict(id=i,parent=parent,part=part,pos=list(pos)))
    return model,bones

@contextmanager
def use_bones(bones):
    # The existing decoded PL00 fixture opens its skeleton once at the very
    # beginning of actor creation. Supply this selected archive's hierarchy
    # there, before the first weapon/FCV update. No posed bones are fabricated.
    routine=next(k.__init__ for k in Body.mro() if k.__name__=='Fixture');ns=routine.__globals__;original=ns['AS']
    class Source:
        def __truediv__(self,key):return self if key=='anim-r3-pl00-skeleton.json' else original/key
        def read_text(self):return json.dumps(bones)
    try:ns['AS']=Source();yield
    finally:ns['AS']=original

def scene(work,idx,blob):
    model,bones=body_resource(blob);n=len(bones);tag=select(idx);s,eye,ray=warm_camera(work,'wep01');dt=1.
    with use_bones(bones):f=Body('wep01',dt,eye,ray,4000.,work)
    assert f.skeleton==bones and f.val(f.p+0x11a,'B')==n
    for i,bone in enumerate(bones):
        assert f.val(f.bone(i)+0x78,'Q')==(f.p if bone['parent']==255 else f.bone(bone['parent']))
    f.w(f.g+0x503c,bytes((0,idx)));s.put(s.g+0x503c,'B',0);s.put(s.g+0x503d,'B',idx);s.put(s.p+0x11a,'B',n)
    f.w(f.g+0x5020,pack('I',s.get(s.g+0x5020,'I')));f.w(0xb2cc4c,pack('I',s.get(s.b+0xb2cc4c,'I')))
    pair=CameraPair(s,f);projection=w['Projection']();rows=[];f.device.poll(1);f.device.poll(2)
    joints={'head':4,'shoulder_r':7,'elbow_r':9,'hand_r':10,'shoulder_l':13,'elbow_l':15,'hand_l':16}
    for t in range(1,15):
        src=f.device.poll(t+2,(.0007,0.,.0007));r=f.one_tick(0 if t==1 else 16);q=pair.draw(dt);projection.begin(s)
        pose={k:vec(f.r(f.bone(i)+0x80,12)) for k,i in joints.items()};px={k:projection.project(p) for k,p in pose.items()}
        assert all(all(math.isfinite(x) for x in p) for p in pose.values());assert all(p is not None for p in px.values())
        assert f.val(f.wbone+0x78,'Q')==f.bone(10)
        rows.append(dict(frame=t,state=r['state'],native_pose=r['native'],joints=pose,pixels=px,camera=q,contact=r['point'],
                         early_target=vec(f.r(0xb2cf90,12)),native_steps=f.frames[-1]['steps']))
    s.u.hook_del(pair.bones);hit=next(r for r in rows if r['contact'] is not None);assert hit['frame']==6
    error=math.dist(hit['contact'],hit['early_target']);assert error<.15
    for name in ('hand_r','hand_l','head'):
        assert math.dist(rows[0]['joints'][name],rows[-1]['joints'][name])>.01
    assert all(0<rows[-1]['pixels'][joint][0]<512 and 0<rows[-1]['pixels'][joint][1]<448 for joint in ('head','hand_r','hand_l'))
    return dict(**tag,archive_sha256=digest(blob),body_slot=4,body_mdl_sha256=digest(model),body_mdl_bytes=len(model),bone_count=n,
                hierarchy_sha256=digest(json.dumps(bones,separators=(',',':')).encode()),first_beam_frame=hit['frame'],first_beam_error=error,rows=rows)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--manifest',required=True);ap.add_argument('--output',default='costume-p4r1-actual-results.json');a=ap.parse_args();pkg=release(WORK);assert pkg.meta['manifest_sha256']==a.manifest
    path=(HERE/a.output).resolve();assert path.parent==HERE
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        tmp=Path(tmp);ivfc=assets(tmp)
        rows=[scene(WORK,i,(tmp/('private-'+name+'.udas')).read_bytes()) for i,name in enumerate(NAMES)]
    assert rows[0]['body_mdl_sha256']!=rows[1]['body_mdl_sha256'];pkg.assert_unchanged()
    result=dict(passed=True,actual_ips=True,actual_package=pkg.meta,script_sha256=sha(Path(__file__)),ivfc=ivfc,models=rows,
        limits=['Gamepad-neutral deterministic plane and original single handgun WEP01. Both original body data and the native model table differ. No raw archives retained.',
                'The evidence identifies two genuine Leon model states. The clips alone do not establish which archive any frame used, and mesh rendering is outside this test.'])
    path.write_text(json.dumps(result,separators=(',',':'))+'\n',encoding='utf-8');print('PASS',[(r['registered'],r['bone_count'],r['first_beam_error']) for r in rows],sha(path))

if __name__=='__main__':main()
