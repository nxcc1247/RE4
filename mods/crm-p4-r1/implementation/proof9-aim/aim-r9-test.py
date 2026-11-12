"""Real player-world, physical sights, fire, mapped input and native close obstruction."""
from pathlib import Path
import hashlib,json,math,struct,sys
import os
from concurrent.futures import ProcessPoolExecutor
import pose9 as p

VERSION='r9' if '--actual' in sys.argv else 'candidate'
pack=p.pack
def shot_angle(bore,point):
    return p.angle(p.delta(bore[1],bore[0]),p.delta(point,bore[0]))

class Shot(p.Frame):
    def __init__(self,key,dt,eye,look,wall,version):
        self.trigger=False;self.shots=[];self.damage=[];self.fire_count=0
        super().__init__(key,dt,eye,look,wall,version)
        self.inv=0x20a4000;self.items=0x20a6000
        self.w(0xb25f60,pack('Q',self.inv))
        self.w(self.inv+0x10,pack('Q',self.items));self.w(self.inv+0x18,pack('H',self.real_item))
        self.w(self.inv+0x38,pack('Q',self.items+0x1000))
        self.w(self.items,pack('HH',self.real_item,1));self.w(self.items+6,pack('I',13<<19))
    def _extern(self,u,pc,size,data):
        if getattr(self,'record',False):
            lr=u.reg_read(p.reg.UC_ARM64_REG_LR)
            if pc==0x8d470 and lr in (0x1f7e14,0x1f6e74):
                u.reg_write(p.reg.UC_ARM64_REG_X0,0);u.reg_write(p.reg.UC_ARM64_REG_PC,lr);return
            if pc==0x338110:
                u.reg_write(p.reg.UC_ARM64_REG_X0,int(self.trigger));u.reg_write(p.reg.UC_ARM64_REG_PC,lr);return
            if pc==0x33b770:
                ray=tuple(p.read3(self,u.reg_read(p.reg.UC_ARM64_REG_X0+i))for i in (1,2))
                self.shots.append(dict(ray=ray,caller=hex(lr),tick=self.elapsed))
            if pc==0x1cfe20:self.damage.append(hex(pc))
            if self.version!='r8' and pc==self.cs['r8_fire_pose']:self.fire_count+=1
        return super()._extern(u,pc,size,data)

def collision_frame(q):
    ray=q['fired_ray']
    if ray is None or not ray['hit']:return None
    a,b=ray['start'],ray['end']
    return (a,b)

def genuine_contact(q,z):
    ray=collision_frame(q)
    if not ray:return None
    a,b=ray;d=p.delta(b,a);t=(z-a[2])/d[2]
    return tuple(x+t*y for x,y in zip(a,d))

def drive(f,mode):
    if mode=='stick':f.w(0xb2c7b8,pack('ii',35,-17))
    elif mode=='shallow':f.w(0xb2c7b8,pack('ii',9,2))
    elif mode=='gyro':
        f.w(0xb2c780,pack('ff',.035,-.055));f.w(0xb2c794,pack('I',1))

def native_control_comparison(key,dt,eye,direction,wall,mode,press,seed,rows):
    class Matched(p.Frame):
        def _extern(self,u,pc,size,data):
            if getattr(self,'record',False) and getattr(self,'match_pending',False) and pc==0x318f50:
                # Give the unmodified native skeleton/animation and gyro
                # consumers the identical initial native control state as R9.
                self.match_pending=False
                self.w(self.control+0x28,pack('f',seed))
                self.w(self.val(0xb27d00,'Q'),pack('ff',seed*2/math.pi,seed*2/math.pi))
            return super()._extern(u,pc,size,data)
    f=Matched(key,dt,eye,direction,wall,'base');f.entry();f.match_pending=True
    old=[];new=[];speeds=[];last_native=None;last_new=None
    for row in rows:
        if row['tick']==press:drive(f,mode)
        f.tick();q=f.frames[-1];ray=q['fired_ray']
        if q.get('laser_render_bore_deg') is not None and row['real_vs_render_deg'] is not None:
            old.append(q['laser_render_bore_deg']);new.append(row['real_vs_render_deg'])
        if ray and row['bore_direction']:
            nd=p.delta(ray['end'],ray['start']);rd=row['bore_direction']
            if row['tick']>press and last_native and last_new:
                speeds.append(dict(tick=row['tick'],native=p.angle(nd,last_native),r9=p.angle(rd,last_new)))
            last_native=nd;last_new=rd
    assert not f.match_pending and old and speeds
    # Compare the simultaneous physical ray/render difference without
    # treating the player's own angular motion as a stationary error.
    native_max=max(old);new_max=max(new)
    assert new_max<=native_max+.12,(mode,'matched native',native_max,new_max)
    rate_error=max(abs(x['r9']-x['native']) for x in speeds)
    return dict(native_pitch_seed=seed,native_visual_difference_deg=native_max,
                r9_visual_difference_deg=new_max,extra_difference_deg=new_max-native_max,
                native_max_bore_degrees_per_tick=max(x['native']for x in speeds),
                r9_max_bore_degrees_per_tick=max(x['r9']for x in speeds),
                max_bore_rate_delta_deg_per_tick=rate_error,angular_rates=speeds,
                active_input=({'mapped_stick':[35,-17]}if mode=='stick'else
                              {'mapped_stick':[9,2]}if mode=='shallow'else
                              {'gyro_yaw_pitch_radians_per_tick':[.035,-.055]}))

def scenario(args):
    tag,key,wall,pitch,wait,mode,dt,side=args
    eye=(side,1750.,-2400.)
    direction=(0.,math.sin(pitch),math.cos(pitch))
    cls=Shot if wait else p.Frame
    f=cls(key,dt,eye,direction,wall,VERSION)
    target=f.entry()
    seed=f.val(p.PVT+0x3c,'f')
    expected=tuple(x+(wall-eye[2])/direction[2]*y for x,y in zip(eye,direction))
    controller=f.val(0xb27d00,'Q')
    first=last=first_visible=press=None;rows=[];last_before_shot=None;first_contact_dist=None
    shot_tick=None
    for i in range(56):
        held=i+1
        if mode in ('stick','shallow','gyro') and first and press is None and held>=first+2:
            press=held;drive(f,mode)
        if mode=='dead':f.w(0xb2c7b8,pack('ii',3,2))
        if wait:f.trigger=bool(first and held==first+wait)
        f.tick();q=f.frames[-1];hit=genuine_contact(q,wall)
        if hit is not None:
            ray=q['fired_ray'];start=ray['start']
            if first is None:first=held;first_contact_dist=p.dist(start,hit)
            if first_visible is None and q['contact'] is not None:first_visible=held
            if not wait or not f.shots:last=hit
            err=shot_angle((start,ray['end']),expected)
        else:err=None
        rows.append(dict(tick=held,state=q['state'],phase=q['phase'],physics=hit,visible=q['contact'] is not None,
                         target_error_deg=err,real_vs_render_deg=q.get('laser_render_bore_deg'),
                         hand=q['final']['hand_pos'],physical_start=q['fired_ray']['start'] if q['fired_ray'] else None,
                         render_start=q['final']['ray'][0],right_delta=f.val(f.p+0x524,'f'),
                         bore_direction=p.delta(q['fired_ray']['end'],q['fired_ray']['start']) if q['fired_ray'] else None,
                         pitch_delta=f.val(controller+4,'f'),manual=f.val(p.PVT+0x4c),
                         cast_epoch=f.val(p.PVT+0xac),input_epoch=f.val(0xb2c7e0),steps=q['steps']))
        if wait and f.shots:
            if shot_tick is None:shot_tick=held;last_before_shot=last
            if mode!='recoil' or held>=shot_tick+18:break
        if not wait and held>=44:break
    assert first and first_contact_dist is not None,(tag,'no real ray')
    assert rows[first-1]['phase']==3,(tag,'first did not use true acquisition')
    first_error=p.dist(rows[first-1]['physics'],expected)
    assert first_error<.12,(tag,first_error,expected,rows[first-1])
    assert rows[first-1]['steps'].index('0x2e87e0')<rows[first-1]['steps'].index('0x31176c')
    aligned=[v['target_error_deg']for v in rows if v['target_error_deg'] is not None and
             v['phase']==3 and (shot_tick is None or v['tick']<=shot_tick)]
    assert all(v<.012 for v in aligned),(tag,aligned)
    optics=[v['real_vs_render_deg']for v in rows if v['real_vs_render_deg'] is not None]
    comparison=None
    if mode in ('stick','shallow','gyro'):
        comparison=native_control_comparison(key,dt,eye,direction,wall,mode,press,seed,rows)
        assert rows[press-1]['phase']==4 and rows[press-1]['manual']==1
        base=rows[press-2];tail=rows[-1]
        assert abs(tail['right_delta']-base['right_delta'])>.003 and abs(tail['pitch_delta']-base['pitch_delta'])>.007
    else:
        assert not optics or max(optics)<1.15,(tag,max(optics))
        assert all(not v['manual'] for v in rows)
        if not wait:
            assert rows[-1]['phase']==4
            tail=[v['target_error_deg'] for v in rows if v['phase']==4 and v['target_error_deg'] is not None]
            assert max(tail,default=0.)<2.5,(tag,tail)
    shot=None
    if wait:
        assert f.shots and last_before_shot is not None and f.fire_count
        count=13 if key=='wep07' else 1
        assert len(f.shots)==len(f.damage)==count and f.val(f.items+6)>>19==12
        angles=[shot_angle(sh['ray'],last_before_shot)for sh in f.shots]
        assert angles[0]<.58,(tag,angles,last_before_shot,f.shots[0])
        directions=[p.delta(sh['ray'][1],sh['ray'][0])for sh in f.shots]
        native_spread=[p.angle(directions[0],d)for d in directions]
        # Native pellets originate at different points. At half a metre,
        # parallax to one world point can exceed the actual angular spread.
        if count>1:assert 3.<max(native_spread)<13.,(tag,native_spread)
        shot=dict(rays=f.shots,original_damage_queries=len(f.damage),rounds_before=13,rounds_after=12,
                  center_angle_to_previous_physical_contact=angles[0],pellet_angles=angles,
                  native_direction_spread_degrees=native_spread)
        if mode=='recoil':
            assert rows[-1]['tick']==shot_tick+18 and any(x['state'][2]==2 for x in rows)
            shot['tracked_recoil_ticks']=18
    return dict(tag=tag,weapon=key,wall_z=wall,expected=expected,selected=target,first=first,
                first_visible=first_visible,first_contact_distance=first_contact_dist,first_error_world=first_error,
                max_render_ray_error_deg=max(optics,default=0),shot=shot,press=press,rows=rows,
                matched_native_control_comparison=comparison)

CASES=[
 ('punisher-high','wep01',5000,.35,0,'still',1.,250),('punisher-low','wep01',3400,-.2,0,'still',1.,-300),
 ('tmp-near','wep11',1500,.08,0,'still',1.,250),('tmp-dt-half','wep11',5400,.24,0,'still',.5,100),
 ('sg-half','wep07',530,.03,1,'still',1.,250),('sg-0.8','wep07',880,.03,0,'still',1.,250),
 ('sg-1.2','wep07',1280,.03,0,'still',1.,250),('sg-1.5','wep07',1590,.08,0,'still',1.,250),
 ('sg-2.5','wep07',2580,.08,1,'still',1.,250),('sg-settled','wep07',4300,.2,24,'still',1.,50),
 ('sg-hidden-near','wep07',500,.03,1,'still',1.,250),('punisher-early-shot','wep01',4200,.31,1,'still',1.,250),
 ('tmp-shot','wep11',1800,.08,1,'recoil',1.,100),('punisher-stick','wep01',4200,.24,0,'stick',1.,200),
 ('punisher-shallow','wep01',4200,.24,0,'shallow',1.,200),('punisher-gyro','wep01',4200,.24,0,'gyro',1.,200),
 ('punisher-center','wep01',4200,.24,0,'dead',1.,200)]

def main():
    requested=[x for x in sys.argv[1:]if x!='--actual']
    cases=[c for c in CASES if not requested or c[0] in requested]
    assert cases
    with ProcessPoolExecutor(max_workers=max(1,min(3,int(os.getenv('RE4_TEST_JOBS','2'))))) as pool:
        results=[]
        for row in pool.map(scenario,cases):
            print(row['tag'],'physical range',round(row['first_contact_distance'],2),
                  'first',row['first'],'visible',row['first_visible'],'render angle',round(row['max_render_ray_error_deg'],3),flush=True)
            results.append(row)
    if requested:return
    p.a.rel.assert_unchanged();release=p.actual_r9() if VERSION=='r9' else None
    if release:release.assert_unchanged()
    sha=lambda x:hashlib.sha256(Path(x).read_bytes()).hexdigest()
    doc=dict(passed=True,actual_ips=release is not None,actual_package=release.meta if release else None,
             r8_frozen=p.a.rel.meta,script_sha256=sha(__file__),frame_fixture_sha256=sha(p.HERE/'pose9.py'),
             source_sha256=sha(p.HERE/'aim-r8-main.S'),rows=results)
    (p.HERE/('aim-r9-actual-results.json'if release else'aim-r9-candidate-results.json')).write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8')

if __name__=='__main__':main()
