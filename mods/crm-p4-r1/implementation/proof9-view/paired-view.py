"""Project the held weapon, not just its first cast, against the displayed camera.

The capture and gun run on independent relocated fixtures. Mirror real scalar
state / animated bones at the native camera boundary. The controlled scene
has one plane. The effect and rendered muzzle are independent measurements.
"""
from pathlib import Path
import argparse
import hashlib
import json
import math
import runpy
import struct
import sys
import types

HERE=Path(__file__).resolve().parent
R8=HERE.parents[1]/'crm-p3-r8'
FLAT=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
v=runpy.run_path(str(R8/'view-entry-test.py'))
a=v['actor_module']()
argv=sys.argv[:]
try:full=runpy.run_path(str(HERE.parent/'proof9-aim/pose9.py'))
finally:sys.argv[:]=argv
from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as reg
pack=lambda fmt,*args:struct.pack('<'+fmt,*args)
def vec(data):return struct.unpack('<3f',data)
def matrix(data):return struct.unpack('<12f',data)
def where(mat):return (mat[3],mat[7],mat[11])
def unit(a):return tuple(x/math.hypot(*a) for x in a)
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def sha(data):return hashlib.sha256(data).hexdigest()
FROZEN='d9b6b7ac0488c753e76721f4881929a01fa77c10bf9adbc51339cd139482885b'
assert a['rel'].meta['manifest_sha256']==FROZEN

class Projection:
    def __init__(self):self.native=v['PROOFS']['hud'].Fixture()
    def begin(self,s):
        h=self.native
        packet=bytes(s.u.mem_read(s.g+0x14c,44))
        eye=vec(packet[:12]);look=vec(packet[12:24]);up=vec(packet[32:44])
        assert .9<math.hypot(*up)<1.1,(eye,look,up)
        h.w(h.g+0x14c,packet)
        h.call(0x279f70,h.g+0xd8,h.g+0x14c,h.g+0x16c,h.g+0x158)
        fov=struct.unpack_from('<f',packet,28)[0]
        h.call(0x27a140,h.g+0x10c,fp=(fov,struct.unpack_from('<f',FLAT,0x6e8948)[0],100,100000))
        h.w(0x124ed58,pack('4f',0,0,512,448))
    def project(self,p):
        visible,xy=self.native.project(p)
        return xy[:2] if visible and all(math.isfinite(x) for x in xy[:2]) else None

def actual_bore(actor):
    # The genuine 2E8EF0 returns the currently attached weapon's marker.
    # No intervening bone rebuild, raycast or write to the gun.
    actor.call(0x2e8ef0,actor.weapon,0x2098100,0x2098120)
    return vec(actor.r(0x2098100,12)),vec(actor.r(0x2098120,12))

def bound(s,f,held=16):
    """Install actor scalars after this pad sample, not before weapon update."""
    previous=s.input
    def inputs(this,*argv,**kw):
        res=previous(*argv,**kw)
        if kw.get('held')==held:
            for off in (0xa4,0xa8,0xac,0xb4,0x520,0x524,0x528,0x544):
                this.u.mem_write(this.p+off,f.r(f.p+off,4))
            this.u.mem_write(this.control+0x28,f.r(f.control+0x28,4))
            this.u.mem_write(this.save+0xa00,f.r(f.val(0xb27d00,'Q'),8))
        return res
    s.input=types.MethodType(inputs,s)
    def bones(u,pc,n,d):
        for i in range(f.val(f.p+0x11a,'B')):
            real=f.bone(i);target=s.bones+i*0x1f0
            u.mem_write(target+0x18,f.r(real+0x18,0x60))
            u.mem_write(target+0x80,f.r(real+0x80,12))
    return s.u.hook_add(UC_HOOK_CODE,bones,begin=s.b+0x1220c,end=s.b+0x1220c)

def native_actor(key,dt,eye,ray,wall):
    f=a['beam'].Equipped(key)
    theta=math.atan2(ray[0],ray[2]);pos=vec(f.r(f.p+0xa4,12))
    f.wall_z=wall;f.w(f.g+0xa4,pack('f',dt))
    f.w(f.p+0xb4,pack('f',theta))
    f.w(f.p+0x18,pack('12f',*a['beam'].compare.body_matrix(theta,pos)))
    f.call(0x2b4d70,f.p)
    return f

def native_view(s):
    # Actor begins from the same world point and pose. After establishing this
    # common start use the complete original executable for the held scene.
    s.u.mem_write(s.b,FLAT[:0x656000]);s.u.ctl_flush_tb()
    def pad(this,*args,**kw):
        raw=kw.get('held',0);this.put(this.pad+0x10,'Q',this.raw_prev)
        this.put(this.pad+0x18,'Q',raw);this.raw_prev=raw
        return this.get(this.p+0xb4,'f'),raw
    s.input=types.MethodType(pad,s)

def clip_actor(f,label='post'):
    hand=where(matrix(f.r(f.bone(10)+0x18,48)))
    elbow=where(matrix(f.r(f.bone(9)+0x18,48)))
    head=where(matrix(f.r(f.bone(4)+0x18,48)))
    bore=actual_bore(f)
    return dict(label=label,hand=hand,elbow=elbow,head=head,bore=bore)

def swap_candidate(s):
    asm=runpy.run_path(str(R8/'asm_util.py'))['assemble']
    symbols=json.loads((R8/'r4-islands.json').read_bytes())['symbols']
    aliases={n:symbols[n] for n in ('crm_wrap','camera_r5_classify','right_camera_vector')}
    aliases.update(crm_cosf=0x654050,crm_sinf=0x654060,crm_atan2f=0x654090)
    origin=0x2460000
    code,_=asm([(HERE/'aim-view.S').read_text(encoding='utf-8')],origin,aliases)
    s.u.mem_map(s.b+origin,0x1000);s.u.mem_write(s.b+origin,code)
    s.u.mem_write(s.b+0x12078,pack('I',0x94000000|(((origin-0x12078)//4)&0x3ffffff)))
    s.u.ctl_flush_tb()

def emitted(f):
    dest=[]
    def effect(u,pc,size,data):
        coords=[struct.unpack('<f',pack('I',u.reg_read(reg.UC_ARM64_REG_S0+i)))[0] for i in range(6)]
        dest.append((list(coords[:3]),list(coords[3:]),hex(pc)))
    for pc in (0x2e8b08,0x2e8b14,0x2e8b84,0x2e8b90):
        f.u.hook_add(UC_HOOK_CODE,effect,begin=pc,end=pc)
    return dest

def cameras(directory):
    # Use the same original camera and shot boundary in both comparisons.
    # Its private source/IPS loader must bind to the selected revision.
    current=runpy.run_path(str(directory/'view-entry-test.py')) if directory==HERE.parent else v
    src=current['fixture']; ns=dict(src.__globals__);ns['WORK']=directory
    parent=ns['common']['scene_type']
    def live_type(t):
        class Camera(parent(t)):
            def __init__(self,*args,**kwargs):
                super().__init__(*args,**kwargs)
                for got in (0xb25e08,0xb25e30,0xb25d88,0xb25d78):
                    self.put(self.b+got,'Q',self.b+struct.unpack_from('<Q',FLAT,got)[0])
            def import_call(self,u,pc,size,data):
                if getattr(self,'controller',False) and pc-self.b in (0x331a30,0x338a50):
                    return # execute the two real scene/held selector bodies
                return super().import_call(u,pc,size,data)
        return Camera
    ns['common']=dict(ns['common'],scene_type=live_type)
    for name in ('fixture','start'):
        old=ns[name]
        ns[name]=types.FunctionType(old.__code__,ns,name,old.__defaults__,old.__closure__)
    return ns

def run(kind='coupled',key='wep07',wall=1400.,vertical=-16,dt=1.,steps=32,actor='full',activity=None,horizontal=19):
    actual=kind!='vanilla'
    directory=HERE.parent if kind=='r9' else R8
    cam=cameras(directory)
    base=0x7100000000;rtld=0x7000000000
    if horizontal==19:
        s,warm,eye,ray=cam['start'](directory,base,rtld,vertical,key,())
    else:
        s=cam['fixture'](directory,base,rtld)
        for k in range(28):
            warm=s.draw(0,right=(horizontal if 3<=k<13 else 0,vertical if 5<=k<27 else 0))
        eye=warm['point'][:3];ray=unit(sub(warm['point'][3:6],eye))
        s.put(s.b+0x1265a28,'Q',s.b+{'wep01':0x31cc60,'wep07':0x3351a0,'wep11':0x3270f0}[key])
    s.wall=wall
    expected=v['target'](eye,ray,wall)
    if actor=='short' or kind=='legacy':
        f=a['Sim'](key,dt,eye,ray,wall) if actual else native_actor(key,dt,eye,ray,wall)
    else:
        revision='base' if not actual else 'r9' if kind=='r9' else 'candidate' if actor=='candidate' else 'r8'
        f=full['Frame'](key,dt,eye,ray,wall,revision)
    s.put(s.g+0x5034,'B',f.val(f.g+0x5034,'B'))
    if actual:
        target=f.entry();s.weapon=f
        if kind=='candidate':swap_candidate(s)
    else:
        if hasattr(f,'entry'):f.entry()
        native_view(s);target=None
    if kind!='legacy':b=bound(s,f)
    proj=Projection();previous=0;rows=[];effects=emitted(f)
    for k in range(steps):
        effects.clear()
        state,motion,beam=f.tick() if hasattr(f,'tick') else f.hold()
        state_code=f.val(f.p+0x114,'I')
        last=f.frames[-1].get('fired_ray') if hasattr(f,'frames') and f.frames else f.last_laser
        physical=v['target'](last['start'],unit(sub(last['end'],last['start'])),wall) if last and last['hit'] else None
        fmodel=clip_actor(f)
        right=activity(k,f,s) if activity else (0,0)
        q=s.draw(state_code,16,input_state=previous,dt=dt,right=right,
                 anchor=vec(f.r(f.p+0xa4,12)));previous=state_code
        proj.begin(s); pixels={n:proj.project(fmodel[n]) for n in ('hand','elbow','head')}
        muzzle,end=fmodel['bore']
        length=end[2]-muzzle[2]
        u=(wall-muzzle[2])/length if abs(length)>1e-6 else -1.
        render_hit=v['target'](muzzle,unit(sub(end,muzzle)),wall) if 0<=u<=1. else None
        pixels.update(muzzle=proj.project(muzzle),picked=proj.project(expected),target=proj.project(target) if target is not None else None,
                      render_hit=proj.project(render_hit) if render_hit else None,
                      physics=proj.project(physical) if physical else None,
                      laser=proj.project(beam['point']) if beam else None,laser_start=proj.project(beam['ray']['start']) if beam else None,
                      emitted_start=proj.project(effects[0][0]) if effects else None,
                      emitted_dot=proj.project(effects[0][1]) if effects else None)
        raw=s.raw_points[-1];dy,dp=v['common']['orientation'](raw)
        assert q['point'][:3]==raw[:3] and q['point'][6:]==raw[6:]
        rows.append(dict(frame=k+1,state=state,motion=motion,body=f.val(f.p+0xb4,'f'),aim_control=f.val(f.control+0x28,'f'),
                         fov=q['point'][7],opt=(q['y'],q['p']),raw=(dy,dp),actual_eye=q['point'][:3],
                         view_mode=s.get(s.b+0xb2cf2c,'I') if actual else 0,
                         picked=expected,selected=target,pixels=pixels,weapon_phase=f.val(0xb2cd38) if actual else 0,
                         raw_aim_yaw=f.val(f.p+0x524,'f'),hand_world=fmodel['hand'],muzzle_world=muzzle,
                         camera_manual=s.get(s.b+0xb2cd6c,'I'),mapped_aim=struct.unpack('<ii',bytes(s.u.mem_read(s.b+0xb2c7b8,8))),
                         gyro=struct.unpack('<2f',bytes(s.u.mem_read(s.b+0xb2c780,8))),
                         wall_hit=beam['point'] if beam else None,physics=physical,fx=effects[:],screen_muzzle_hit=render_hit,
                         rendered_bore_error=math.dist(muzzle,beam['ray']['start']) if beam else None))
    if kind!='legacy':s.u.hook_del(b)
    return rows

def main():
    parser=argparse.ArgumentParser();parser.add_argument('kind',nargs='?',default='coupled')
    parser.add_argument('--gun',default='wep07');parser.add_argument('--wall',type=float,default=1400.)
    parser.add_argument('--vertical',type=int,default=-16);parser.add_argument('--dt',type=float,default=1.)
    parser.add_argument('--actor',default='full',choices=('short','full','candidate'))
    parser.add_argument('--horizontal',type=int,default=19)
    ns=parser.parse_args()
    out=run(ns.kind,ns.gun,ns.wall,ns.vertical,ns.dt,actor=ns.actor,horizontal=ns.horizontal)
    for v0 in out:
        def pt(name):
            pos=v0['pixels'][name]
            return tuple(round(q,2) for q in pos) if pos else None
        print(v0['frame'],v0['view_mode'],v0['weapon_phase'],round(v0['body'],3),pt('hand'),pt('target'),pt('laser'),pt('render_hit'),flush=True)
    path=HERE/f'{ns.kind}-{ns.actor}-{ns.gun}-{ns.wall:g}-{ns.vertical}-{ns.horizontal}.json'
    path.write_text(json.dumps(dict(frozen=FROZEN,runner=sha(Path(__file__).read_bytes()),rows=out),indent=2)+'\n')

if __name__=='__main__':main()
