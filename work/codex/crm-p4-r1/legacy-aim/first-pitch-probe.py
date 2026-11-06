"""Explore native gun-control pitch versus the first actual visible laser.
In diagnostic mode ONLY: inject the documented control initializer scalar
before its native store. All gun model, poses, ray and terrain math run.
"""
from pathlib import Path
import importlib.util,json,math,struct,sys
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
R6=HERE.parents[1]/'crm-p3-r6'
def load(name,p):
    spec=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m);return m
beam=load('pitch_weapon_models',R6/'weapons-review/preview-support/weapon_beam.py')
reg=beam.reg
from unicorn import UC_HOOK_CODE
bits=lambda v:struct.unpack('<I',struct.pack('<f',v))[0]

def first(key,angle,dt=1.,yaw=0.,wall=5000.,model=0,frame=0,motion_slots=None):
    f=beam.Equipped(key,model,None,frame)
    f.wall_z=wall;f.w(f.g+0xa4,beam.pack('f',dt))
    f.w(f.p+0xb4,beam.pack('f',yaw));f.w(f.p+0x18,beam.pack('12f',*beam.compare.body_matrix(yaw,(0,0,0))))
    seeds=[]
    def enter(u,pc,n,data):
        seeds.append(pc)
        if angle is not None:u.reg_write(reg.UC_ARM64_REG_S0,bits(angle))
    for address in (0x33f1a8,0x335c1c,0x327c5c):
        f.u.hook_add(UC_HOOK_CODE,enter,begin=address,end=address)
    if motion_slots:
        def set_motion(u,pc,n,d):
            if f.r(f.p+0x116,1)!=b'\0':return
            for index,offset in enumerate(motion_slots, start=3):
                u.reg_write(reg.UC_ARM64_REG_X0+index,f.arc+f.val(f.arc+offset))
        f.u.hook_add(UC_HOOK_CODE,set_motion,begin=0x318f50,end=0x318f50)
    first_ray=None;trace=[]
    for tick in range(76):
        state,t,hit=f.hold()
        if hit:
            a,b=hit['ray']['start'],hit['ray']['end'];dv=[v-u for u,v in zip(a,b)]
            pitch=math.atan2(dv[1],math.hypot(dv[0],dv[2]));hd=math.atan2(dv[0],dv[2])
            row=dict(tick=tick+1,state=state,motion=t,start=a,point=hit['point'],ray_pitch=pitch,ray_yaw=hd,
                     ctrl=f.val(f.control+0x28,'f'),arm=f.val(f.p+0x508,'f'))
            if not first_ray:first_ray=row
            trace.append(row)
            if state==[0,6,1,1] and t>=3 and tick+1>=first_ray['tick']+4:break
    return dict(key=key,seed=angle,dt=dt,wall=wall,init_count=len(seeds),first=first_ray,trace=trace)

if __name__=='__main__':
    rows=[]
    for key in ('wep01','wep07','wep11'):
        for angle in (0.,-.35,.35):
            r=first(key,angle);rows.append(r);a=r['first'];b=r['trace'][-1]
            print(key,angle,r['init_count'], a and (a['tick'],round(a['ctrl'],4),round(a['ray_pitch'],4),[round(x,2)for x in a['point']]),
                  b and (b['tick'],round(b['ctrl'],4),round(b['ray_pitch'],4)),flush=True)
    (HERE/'first-pitch-probe-results.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
