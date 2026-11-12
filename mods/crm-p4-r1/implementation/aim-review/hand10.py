"""Trace real posed hands, both forearms, and gun at each frame publication."""
from functools import lru_cache
from pathlib import Path
import hashlib,json,math,runpy,struct,sys
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent;R10=HERE.parent;R9=R10.parent/'crm-p3-r9'
p=runpy.run_path(str(R9/'aim-review/pose9.py'));a=p['a'];pack=p['pack'];reg=p['reg'];S0=p['PVT']
PUBLISHED=p['actual_r9']();FROZEN='81b70fe8ef4d3aa8378e2053b07a1e6beba321eabc9ac690b0fed940ad68319b'
assert PUBLISHED.meta['manifest_sha256']==FROZEN
sha=lambda path:hashlib.sha256(Path(path).read_bytes()).hexdigest()
SY9=json.loads((R9/'r4-islands.json').read_bytes())['symbols']
ORIGIN=p['ORIGIN']
HOOKS=p['HOOKS']+[(0x319020,'p4r1_hand_layer',False,'e80f1dfc')]
JOINTS={'chest':2,'head':4,'right_upper':7,'right_forearm':8,'right_elbow':9,'right_hand':10,
        'left_upper':13,'left_forearm':14,'left_elbow':15,'left_hand':16}
def difference(x,y):return tuple(i-j for i,j in zip(x,y))
def measure(f):return {k:p['read3'](f,f.bone(i)+0x80) for k,i in JOINTS.items()}
def register(key):
    if key in ('wep04','wep08','wep33','wep48'):
        old=sys.path[:];sys.path.insert(0,str(R9))
        try:v=runpy.run_path(str(R9/'variant-full-test.py'))
        finally:sys.path[:]=old
        v['register'](a.beam);return v['ASSETS']
def make(key,dt,eye,ray,wall,version):
    assets=register(key);prev=a.beam.HERE
    try:
        if assets:a.beam.HERE=assets
        return Trace(key,dt,eye,ray,wall,version)
    finally:a.beam.HERE=prev
@lru_cache(maxsize=1)
def official10():return p['load']('released_ten',R10/'release-loader.py')

class Trace(p['Frame']):
    def __init__(self,key,dt,eye,ray,wall,version):
        self.tap=False;self.publications=[];self.kind=version
        super().__init__(key,dt,eye,ray,wall,'r9')
        if version=='native':
            # Keep R9's identical target, body and native control seed, but all
            # subsequent firearm, FCV, IK and world updates are original.
            for pc,sym,link,orig in p['HOOKS']:
                if sym!='r8_aim_pose_init':self.w(pc,bytes.fromhex(orig))
        if version=='candidate':
            source=(HERE/'aim-r8-main.S').read_text(encoding='utf-8')
            code,sy=a.asm.assemble([source],ORIGIN,dict(right_camera_vector=SY9['right_camera_vector']))
            self.u.mem_map(ORIGIN,0x12000);self.w(ORIGIN,code)
            for pc,label,link,orig in HOOKS:self.w(pc,p['branch'](pc,sy[label],link))
            for name in ('r8_aim_capture','r8_aim_tick'):self.w(SY9[name],p['branch'](SY9[name],sy[name]))
            self.cs=sy
        if version in ('p4r1','r10'):
            pkg=official10()
            original=PUBLISHED.paths['main'].read_bytes()
            for offset,blob in PUBLISHED.patches['main']: self.w(offset,original[offset:offset+len(blob)])
            for offset,blob in pkg.patches['main']:self.w(offset,blob)
            for module,addr in [('sdk',a.SDKBASE),('rtld',a.RTBASE),('subsdk0',a.SUBBASE)]:self.w(addr,pkg.patched[module])
            self.dispatch=a.SUBBASE+pkg.symbols['subsdk0']['aim_dispatch']
            self.w(0xb2c7a8,pack('Q',self.dispatch));self.cs=json.loads((R10/'r4-islands.json').read_bytes())['symbols']
        self.u.ctl_flush_tb()
        self.tap=True
    def _extern(self,u,pc,size,data):
        if self.tap and pc in (0x318420,0x31842c,0x2e87e0,0x31176c,0x311770,0x311774):
            self.publications.append(dict(pc=f'{pc:X}',actor=self.elapsed,joints=measure(self)))
        return super()._extern(u,pc,size,data)
    def hold(self):
        self.publications=[];state,t,hit=super().hold();row=self.frames[-1]
        row['joints']=measure(self);row['joint_publications']=self.publications.copy()
        row['quaternion']=struct.unpack('<4f',self.r(S0+0x58,16))
        row['warm_matrix']=tuple(self.val(S0+i,'f')for i in (0x70,0x74,0x78,0x80,0x84,0x88,0x90,0x94,0x98))
        return state,t,hit

def trace(key,version,pitch=.25,yaw=.12,wall=4800.,dt=1.,steps=25,side=300.):
    eye=(side,1750.,-2400.);direction=(math.sin(yaw)*math.cos(pitch),math.sin(pitch),math.cos(yaw)*math.cos(pitch))
    f=make(key,dt,eye,direction,wall,version)
    expected=tuple(x+((wall-eye[2])/direction[2])*y for x,y in zip(eye,direction))
    chosen=f.entry();initial=measure(f)
    for _ in range(steps):f.tick()
    return f,dict(key=key,version=version,dt=dt,pitch=pitch,yaw=yaw,wall=wall,eye=eye,ray=direction,
                  chosen=chosen,target=expected,initial=initial,frames=f.frames)

def pulse(pos):
    ds=[difference(b,a)for a,b in zip(pos,pos[1:])]
    dv=[difference(b,a)for a,b in zip(ds,ds[1:])]
    # Changes in direction and per-frame velocity, explicitly distinct from
    # the natural distance the hand travels when it raises the firearm.
    rev=[i+2 for i,(a,b)in enumerate(zip(ds,ds[1:]))if math.hypot(*a)>1 and math.hypot(*b)>1 and sum(v*w for v,w in zip(a,b))<0]
    return dict(speed=[math.hypot(*a)for a in ds],acc=[math.hypot(*a)for a in dv],reversals=rev)

if __name__=='__main__':
    key=sys.argv[1];version=sys.argv[2];pitch=float(sys.argv[3])if len(sys.argv)>3 else .25
    f,out=trace(key,version,pitch)
    path=HERE/f'trace-{version}-{key}-{pitch:g}.json';path.write_text(json.dumps(out,separators=(',',':')),encoding='utf-8')
    for name in ('right_hand','left_hand','right_elbow','left_elbow'):
        r=pulse([out['initial'][name]]+[q['joints'][name]for q in out['frames'][:18]])
        print(name,'speeds',[round(i)for i in r['speed']],'acc',[round(i)for i in r['acc']],'reversed',r['reversals'])
