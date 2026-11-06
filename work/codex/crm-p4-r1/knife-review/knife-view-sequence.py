"""Original knife PAD edge, full PL00 actor, damage segments and displayed view."""
from pathlib import Path
import json,math,runpy,struct
import types
HERE=Path(__file__).resolve().parent;WORK=HERE.parent;R9=WORK.parent/'crm-p3-r9'
k=runpy.run_path(str(HERE/'knife-sequence.py'));st=runpy.run_path(str(WORK/'view-review/framing-study.py'))
w=st['w'];R=st['R'];pack=k['pack']; UC=st['UC_HOOK_CODE']
def v3(a):return struct.unpack('<3f',a)
def state(f):return f.val(f.p+0x114,'I')
def angular(a,b):
    return math.degrees(math.acos(min(1.,max(-1.,sum(x*y for x,y in zip(a,b))/(math.hypot(*a)*math.hypot(*b))))))
def sequence(version='r9',vert=0,horiz=0,wall=2300.,n=84,impulse=None,manual=None,oracle=None,room=None):
    actual=version in ('p4r1','candidate');directory=WORK if actual else R9
    s,opening=st['scene']('wep01',vert,horiz,directory=directory)
    s.wall=wall
    e0=opening['point'][:3]
    direction=w['unit'](w['sub'](opening['point'][3:6],e0))
    picked=w['v']['target'](e0,direction,wall)
    f=k['Knife'](opening['y'],opening['p'],'p4r1' if actual else 'r9')
    f.live_input=True;f.wall_z=wall
    # Sheathing's 3176B0 calls the actual equipped-gun held predicate.
    # Relocate the real Punisher slot+0xA8, which reads the original PAD.
    gun=s.get(s.control+0x38,'Q');vt=f.val(f.weapon,'Q')
    s.put(gun,'Q',s.b+vt);s.put(s.b+vt+0xa8,'Q',s.b+f.val(vt+0xa8,'Q'))
    pvt=0xb2cfc0
    if version=='candidate':
        prv=runpy.run_path(str(HERE/'private-check.py'))
        prv['install_over_p4r1'](f.u,0);prv['install_over_p4r1'](s.u,s.b)
    if oracle:
        f.seed_override=oracle[1]/2. if oracle[1]>0 else oracle[1]
        site=0x6000000+json.loads((R9/'integrated-subsdk0-symbols.json').read_bytes())['aim_r7_seed_ready']
        f.u.hook_add(UC,lambda u,pc,z,d:u.reg_write(R.UC_ARM64_REG_S0,struct.unpack('<I',pack('f',oracle[0]))[0]),begin=site,end=site)
    f.w(f.g+0x14c,pack('8f',*opening['point']))
    # Both isolated actors start with the same actual heading and coordinate.
    theta=s.get(s.p+0xb4,'f')
    f.w(f.p+0xb4,pack('f',theta));f.w(f.p+0x18,pack('12f',*k['pose']['a'].beam.compare.body_matrix(theta,(0,0,0))))
    f.call(0x2b4d70,f.p)
    proj=w['Projection']();data={};original=s.input
    def feed(this,*args,**kw):
        out=original(*args,**kw)
        for off in (0xa4,0xa8,0xac,0xb4,0x520,0x524,0x528,0x544):
            this.u.mem_write(this.p+off,f.r(f.p+off,4))
        this.u.mem_write(this.control+0x24,f.r(f.control+0x24,12))
        this.u.mem_write(this.control+0x4e,f.r(f.control+0x4e,2))
        this.u.mem_write(this.save+0xa00,f.r(f.val(0xb27d00,'Q'),12))
        if version in ('candidate','p4r1') and (state(f)&0xffff)==0xb00 and f.val(pvt,'Q')==f.p and not data.get('room_changed'):
            # 31FF5C runs in the actor's address space. Keep the camera's
            # own anchor/relative phase when translating that actor publication.
            if not this.get(this.b+pvt,'Q'):
                this.put(this.b+pvt,'Q',this.p)
                this.put(this.b+pvt+8,'I',this.get(this.g+0x5020,'I'))
                this.put(this.b+pvt+12,'I',this.get(this.transition+12,'I'))
                this.u.mem_write(this.b+pvt+0x10,f.r(pvt+0x10,36))
            elif this.get(this.b+pvt+0x14,'I')==1 and f.val(pvt+0x14)>=2:
                this.put(this.b+pvt+0x14,'I',2)
        return out
    s.input=types.MethodType(feed,s)
    def body(u,pc,n,d):
        for i in range(20):
            ptr=s.bones+i*0x1f0;u.mem_write(ptr+0x18,f.r(f.bone(i)+0x18,48));u.mem_write(ptr+0x80,f.r(f.bone(i)+0x80,12))
    s.u.hook_add(UC,body,begin=s.b+0x1220c,end=s.b+0x1220c)
    rows=[];previous=0;finished=False
    if room is not None:room(s,f,data)
    for i in range(n):
        mask=(2048 if i<39 else 0)|(128 if i==14 else 0)
        before=state(f);data['i']=i
        if impulse:impulse(i,f)
        if finished:
            # The full native sheath has already returned to the ordinary
            # player state. Keep the last actual standing pose while the
            # original input and final camera complete their release filter.
            f.pad(mask);f.kframe+=1
            r=dict(frame=f.kframe,state=hex(state(f)),axis=f.val(f.control+0x28,'f'),body=f.val(f.p+0xb4,'f'),stages=[],hits=[])
        else:
            r=f.tick_knife(mask)
            if i>39 and (state(f)&0xffff)==0:finished=True
        look=manual(i) if manual else (0,0)
        q=s.draw(state(f),mask,mode=10,right=look,dt=1.,input_state=before,anchor=v3(f.r(f.p+0xa4,12)))
        if version in ('p4r1','candidate'):
            owner=f.val(pvt,'Q')
            cf=v3(f.r(pvt+0x18,12)) if owner else None
        else:cf=None
        proj.begin(s)
        r.update(mask=mask,eye=q['point'][:3],point=q['point'],raw=s.raw_points[-1],yaw=q['y'],pitch=q['p'],flags=q['flags'],
                 opt=proj.project(picked),capture=cf,drawing=s.get(s.b+pvt+0x14,'I'),owner=bool(s.get(s.b+pvt,'Q')),current_pos=v3(f.r(f.p+0xa4,12)))
        f.w(f.g+0x14c,pack('8f',*q['point']))
        rows.append(r);previous=state(f)
    hits=f.contacts
    return dict(version=version,selected=picked,free=opening['point'],rows=rows,
                contacts=hits,nearest_attack_deg=min(angular(w['sub'](h['segments'][1],h['segments'][0]),
                               w['sub'](picked,h['segments'][0])) for h in hits) if hits else None)
if __name__=='__main__':
    import sys
    tag,iv,ih=sys.argv[1],int(sys.argv[2]),int(sys.argv[3])
    output=sequence(tag,iv,ih)
    (HERE/f'view-{tag}-{iv}-{ih}.json').write_text(json.dumps(output,separators=(',',':'))+'\n')
    print(tag,iv,ih,'selected',output['selected'],'hit count',len(output['contacts']),'nearest',output['nearest_attack_deg'])
    print([(r['frame'],r['state'],r['axis'],r['opt'],r['drawing'],r['flags']) for r in output['rows'] if r['frame'] in (0,1,2,9,14,21,30,39,46,55,68,82)])
