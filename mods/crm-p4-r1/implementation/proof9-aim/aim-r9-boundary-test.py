"""Installed failure, intact native animation control, and stale cast boundaries."""
from pathlib import Path
import os
from concurrent.futures import ProcessPoolExecutor
import hashlib,json,math,sys
import pose9 as p

VERSION='r9' if '--actual' in sys.argv else 'candidate'
def measure(case):
    v,key,z,angle=case
    result=p.simulate(v,key,z,angle,n=32)
    rows=[x for x in result['rows']if x.get('laser_render_bore_deg') is not None]
    assert len(rows)>=18
    first=rows[0]
    return dict(weapon=key,version=v,wall=z,pitch=angle,first=first['tick'],
                earliest_render_error=first['laser_render_bore_deg'],
                worst_visible_error=max(x['laser_render_bore_deg']for x in rows),
                last_target_error=rows[-1]['target_deg'],
                rows=[dict(frame=x['tick'],state=x['state'],phase=x['phase'],effect_render=x['laser_render_bore_deg'],
                            muzzle=x['muzzle_delta'],hand=x['hand_step'],aim=x['target_deg'],
                            true_muzzle=x['fired_ray']['start'],render_muzzle=x['final']['ray'][0],
                            true_hand=x['effective']['hand_pos'],render_hand=x['final']['hand_pos'])for x in rows])

def returns():
    f=p.Frame('wep07',1.,(250.,1750.,-2400.),(0.,math.sin(.03),math.cos(.03)),500.,VERSION)
    f.entry()
    for i in range(16):
        f.tick()
        if f.val(p.PVT+0xac):break
    assert f.val(p.PVT+0xac)==f.val(0xb2c7e0)
    assert f.frames[-1]['fired_ray']['hit'] and f.frames[-1]['contact'] is None
    origin=f.frames[-1]['fired_ray']['start'];end=f.frames[-1]['fired_ray']['end'];d=p.delta(end,origin)
    expected=[a+(500-origin[2])/d[2]*b for a,b in zip(origin,d)]
    assert p.dist(expected,p.read3(f,p.PVT+0x30))<.015
    buffer=0x2098500;observation=(111.,222.,333.);mark=(-222.,-333.,-444.)
    f.w(buffer+0x10,p.pack('3f',*observation))
    u=f.u;reg=p.reg
    from unicorn import UC_HOOK_CODE
    u.hook_add(UC_HOOK_CODE,lambda cpu,pc,size,data:cpu.emu_stop(),begin=0x2e87e8,end=0x2e87e8)
    u.ctl_flush_tb()
    def run(impact,gun):
        u.reg_write(reg.UC_ARM64_REG_SP,f.top);u.reg_write(reg.UC_ARM64_REG_LR,f.stop)
        u.reg_write(reg.UC_ARM64_REG_X19,gun);u.reg_write(reg.UC_ARM64_REG_X24,buffer)
        u.reg_write(reg.UC_ARM64_REG_X0,impact);u.reg_write(reg.UC_ARM64_REG_NZCV,0x60000000)
        keep=[0x300008+i for i in range(4)]
        for i,n in enumerate(keep,8):u.reg_write(reg.UC_ARM64_REG_X0+i,n)
        u.emu_start(0x2e87e4,f.stop,count=700)
        assert u.reg_read(reg.UC_ARM64_REG_PC)==0x2e87e8 and u.reg_read(reg.UC_ARM64_REG_W22)==impact
        assert u.reg_read(reg.UC_ARM64_REG_NZCV)==0x60000000
        assert [u.reg_read(reg.UC_ARM64_REG_X0+i)for i in range(8,12)]==keep
    cases=[('valid-terrain',None,None,1,f.weapon,True),('empty-sky',None,None,0,f.weapon,True),
           ('wrong-gun-argument',None,None,1,f.weapon+0x10,False),
           ('invalid-hit-class',None,None,4,f.weapon,False),('released',0x124ec50,bytes(8),1,f.weapon,False),
           ('changed-room',f.g+0x5020,p.pack('I',0xf0),1,f.weapon,False),
           ('new-generation',0xb2cc4c,p.pack('I',0xe1),1,f.weapon,False),
           ('old-epoch',0xb2c7e0,p.pack('I',0xe3),1,f.weapon,False),
           ('new-player',0x113b398,bytes(8),1,f.weapon,False),
           ('replaced-weapon',f.control+0x38,bytes(8),1,f.weapon,False),
           ('detached-weapon',f.weapon+0x3f8,bytes(8),1,f.weapon,False),
           ('inactive-owner',p.PVT,bytes(8),1,f.weapon,False)]
    out=[]
    for name,addr,change,impact,gun,writes in cases:
        f.w(p.PVT+0x30,p.pack('3f',*mark));f.w(p.PVT+0xac,bytes(4))
        if addr is not None:old=f.r(addr,len(change));f.w(addr,change)
        run(impact,gun)
        assert p.read3(f,p.PVT+0x30)==(observation if writes else mark),name
        assert f.val(p.PVT+0xac)==(f.val(0xb2c7e0) if writes else 0),name
        if addr is not None:f.w(addr,old)
        out.append(dict(case=name,published=writes))
    return dict(hidden_true_distance=p.dist(expected,origin),hidden_real_contact=expected,cases=out)

def eyes():
    out=[];eye=(250.,1750.,-2400.);pitch=.03;direction=(0.,math.sin(pitch),math.cos(pitch))
    for distance in (500,800,1200,1500,2500):
        point=tuple(v+distance*d for v,d in zip(eye,direction))
        f=p.Frame('wep07',1.,eye,direction,point[2],VERSION)
        selected=f.entry();active=f.val(p.PVT,'Q')==f.p
        axial=sum(d*(v-c)for d,v,c in zip(direction,point,(0.,1450.,0.)))
        if axial<16:
            assert not active and f.val(p.PVT+0x1c)==0
        if active:
            # Elevation clipping can apply to barrel overlap; in no case is
            # the genuine near contact relabelled as a distant 50,000 ray.
            assert f.val(p.PVT+0x2c)==1 and abs(selected[2]-point[2])<.02
        out.append(dict(distance_from_view_eye=distance,actual_world_point=point,active=active,
                        selected_if_active=selected if active else None))
    return out

def main():
    variants=[(k,z,a)for k,z,a in [('wep01',5000.,.35),('wep07',1500.,.08),('wep11',1500.,.08)]]
    cases=[(v,*c)for c in variants for v in ('base','r8',VERSION)]
    with ProcessPoolExecutor(max_workers=max(1,min(3,int(os.getenv('RE4_TEST_JOBS','2'))))) as pool:r=list(pool.map(measure,cases))
    for i in range(0,len(r),3):
        native,old,new=r[i:i+3]
        assert old['earliest_render_error']>10.
        assert new['worst_visible_error']<=native['worst_visible_error']+.22
        assert new['earliest_render_error']<.75 and new['last_target_error']<2.
        print(old['weapon'],'R8->new first render error',round(old['earliest_render_error'],3),
              round(new['earliest_render_error'],3),flush=True)
    check=returns();near=eyes()
    p.a.rel.assert_unchanged();release=p.actual_r9() if VERSION=='r9' else None
    if release:release.assert_unchanged()
    sha=lambda q:hashlib.sha256(Path(q).read_bytes()).hexdigest()
    result=dict(passed=True,actual_ips=bool(release),actual_package=release.meta if release else None,
                r8_frozen=p.a.rel.meta,script_sha256=sha(__file__),frame_fixture_sha256=sha(p.HERE/'pose9.py'),
                source_sha256=sha(p.HERE/'aim-r8-main.S'),poses=r,returns=check,eye_obstruction=near)
    (p.HERE/('aim-r9-boundary-actual-results.json'if release else'aim-r9-boundary-candidate-results.json')).write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')

if __name__=='__main__':main()
