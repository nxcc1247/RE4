"""Validate chest rotation on original bones/the real emitted laser. Diagnostic only."""
from pathlib import Path
import importlib.util,json,math,struct,sys
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
def load(n,p):
    s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
a=load('real_wep_probe',HERE/'first-pitch-probe.py');m=load('geometry_ref',HERE/'pose-reference.py')
pack=a.beam.pack

def run(key,view_pitch,world_z,side=0.,yaw=0.,dt=1.,model=0):
    f=a.beam.Equipped(key,model);f.wall_z=world_z
    f.w(f.g+0xa4,pack('f',dt));f.w(f.p+0xb4,pack('f',yaw))
    f.w(f.p+0x18,pack('12f',*a.beam.compare.body_matrix(yaw,[0,0,0])))
    view=(side,1800.,-2400.);direction=(math.sin(yaw)*math.cos(view_pitch),math.sin(view_pitch),math.cos(yaw)*math.cos(view_pitch))
    target=m.add(view,m.scale(direction,(world_z-view[2])/direction[2]))
    seed=math.atan2(target[1]-1450,math.hypot(target[0],target[2]))*1.34
    seed=max(-1.5,min(1.5,seed))
    def seed_native(u,pc,n,d):
        u.reg_write(a.reg.UC_ARM64_REG_S0,a.bits(seed))
    for pc in (0x33f1a8,0x335c1c,0x327c5c):f.u.hook_add(a.UC_HOOK_CODE,seed_native,begin=pc,end=pc)
    upper=set([2]);upper.update(i for i,b in enumerate(f.skeleton) if b['parent'] in upper)
    # add/update comprehension above would defer traversal until result delivery.
    for i,b in enumerate(f.skeleton):
        if b['parent'] in upper:upper.add(i)
    epochs=[]
    def pose(u,pc,n,d):
        hand=struct.unpack('<12f',f.r(f.bone(10)+0x18,48))
        local=struct.unpack('<12f',f.r(f.wbone+0x48,48))
        marker=struct.unpack('<3f',f.r(0xa09b00+f.info['number']*12,12))
        origin=m.transform(hand,m.transform(local,marker,1),1)
        ray=m.transform(hand,m.transform(local,(-50000.,0,0),0),0)
        center=struct.unpack('<3f',f.r(f.bone(2)+0x80,12))
        q=m.target_from_ray(origin,ray,center,target)
        if q is None:return
        # All affected world matrices and world position caches match one rigid
        # native upper-body pose. No local animation, raycast result, global
        # weapon laser coordinate, bullet or original target point is written.
        for i in upper:
            part=f.bone(i);mat=struct.unpack('<12f',f.r(part+0x18,48))
            v=m.rotate_matrix(mat,center,q);f.w(part+0x18,pack('12f',*v));f.w(part+0x80,pack('3f',v[3],v[7],v[11]))
        epochs.append((q,origin,ray,center))
    f.u.hook_add(a.UC_HOOK_CODE,pose,begin=0x318424,end=0x318424)
    result=None
    for k in range(80):
        state,frame,hit=f.hold()
        if hit:
            result=dict(key=key,dt=dt,yaw=yaw,view_pitch=view_pitch,wall=world_z,side=side,first_tick=k+1,
                        state=state,proper_hit=hit['point'],target=target,error=math.dist(hit['point'],target),seed=seed,
                        quaternion=epochs[-1][0]);break
    assert result and result['error']<.1,(key,view_pitch,world_z,result)
    return result

if __name__=='__main__':
    out=[]
    for weapon in ('wep01','wep07','wep11'):
        for p,z,x,yaw,dt in ((.35,5000,350,0.,1.),(-.23,8000,-250,.16,.5),(.08,1500,180.,-.1,1.)):
            ans=run(weapon,p,z,x,yaw,dt);out.append(ans);print(weapon,p,z,ans['first_tick'],ans['error'],flush=True)
    (HERE/'native-pose-probe-results.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
