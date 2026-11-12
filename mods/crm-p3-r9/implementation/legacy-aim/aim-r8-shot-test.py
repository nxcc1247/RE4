"""Original equipped-gun ready -> trigger -> fire/ballistics with an explicit wall."""
from pathlib import Path
import importlib.util,json,math,struct,sys
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('r8_first_poses',HERE/'aim-r8-test.py');a=importlib.util.module_from_spec(s);s.loader.exec_module(a)
reg=a.reg;pack=a.pack

class F(a.Sim):
    def __init__(self,key,dt,view,look,wall):
        self.trigger=False;self.shots=[];self.damage_visits=[];self.fire_handoffs=0
        super().__init__(key,dt,view,look,wall)
        self.inv=0x20a4000;self.items=0x20a6000
        self.w(0xb25f60,pack('Q',self.inv))
        self.w(self.inv+0x10,pack('Q',self.items));self.w(self.inv+0x18,pack('H',self.real_item))
        self.w(self.inv+0x38,pack('Q',self.items+0x1000))
        self.w(self.items,pack('HH',self.real_item,1));self.w(self.items+6,pack('I',13<<19))
    def _extern(self,u,pc,size,data):
        if getattr(self,'track',False):
            if pc==a.syms['r8_fire_pose']:self.fire_handoffs+=1
            if pc==0x8d470 and u.reg_read(reg.UC_ARM64_REG_LR) in (0x1f7e14,0x1f6e74):
                # No optional hit/muzzle-flash material in the headless scene.
                u.reg_write(reg.UC_ARM64_REG_X0,0);u.reg_write(reg.UC_ARM64_REG_PC,u.reg_read(reg.UC_ARM64_REG_LR));return
            if pc==0x338110:
                u.reg_write(reg.UC_ARM64_REG_X0,int(self.trigger));u.reg_write(reg.UC_ARM64_REG_PC,u.reg_read(reg.UC_ARM64_REG_LR));return
            if pc==0x33b770:
                st,en=[struct.unpack('<3f',self.r(u.reg_read(reg.UC_ARM64_REG_X0+i),12))for i in (1,2)]
                delta=[y-x for x,y in zip(st,en)];t=(self.wall_z-st[2])/delta[2]
                self.shots.append(dict(frame=self.elapsed,start=st,end=en,point=[x+t*d for x,d in zip(st,delta)],
                                       caller=hex(u.reg_read(reg.UC_ARM64_REG_LR))))
            if pc in (0x1d05d0,0x1cfe20,0x1ce3d0):self.damage_visits.append(hex(pc))
        return super()._extern(u,pc,size,data)

def angle(sh,point):
    lhs=[x-y for x,y in zip(sh['end'],sh['start'])]
    rhs=[x-y for x,y in zip(point,sh['start'])]
    dot=sum(x*y for x,y in zip(lhs,rhs))/(math.hypot(*lhs)*math.hypot(*rhs))
    return math.degrees(math.acos(max(-1.,min(1.,dot))))

def run(key,wait,pitch=.3,wall=5000,side=250):
    eye=(side,1750,-2400);look=(0,math.sin(pitch),math.cos(pitch));f=F(key,1.,eye,look,wall)
    target=f.entry();first=None;last=None;rounds0=f.val(f.items+6)>>19
    for j in range(95):
        f.trigger=first is not None and j==first[0]+wait
        state,t,h=f.tick()
        if h:
            if first is None:first=(j,h['point'])
            if not f.shots:last=h['point']
        if f.shots:break
    assert first and f.shots,(key,first,f.r(f.p+0x114,4))
    after=f.val(f.items+6)>>19
    count=13 if key=='wep07' else 1
    caller={'wep01':'0x31dfe8','wep07':'0x3368e8','wep11':'0x3284ac'}[key]
    assert len(f.shots)==count and all(x['caller']==caller for x in f.shots),(key,f.shots)
    assert f.damage_visits.count('0x1cfe20')==count and rounds0==13 and after==12
    assert math.dist(first[1],target)<.1,(key,first,target)
    errors=[angle(sh,last)for sh in f.shots]
    assert errors[0]<.55,(key,wait,pitch,errors[0],last,f.shots[0])
    if count>1:assert 3<max(errors)<12,(key,wait,errors)
    if wait==1:assert f.fire_handoffs and f.visits['r8_quat_matrix']
    if wait>18:assert f.fire_handoffs,'held aim must maintain the shown bore across the native fire clip'
    return dict(weapon=key,delay=wait,pitch=pitch,wall=wall,target=target,first=first,last_laser=last,
                first_error_world=math.dist(first[1],target),shot_angle_to_last_laser_deg=errors,
                real_shots=f.shots,damage_visits=f.damage_visits,rounds_before=rounds0,rounds_after=after,
                early_fire_pose_calls=f.fire_handoffs)

if __name__=='__main__':
    rows=[]
    cases=[(k,w)for w in (1,22)for k in ('wep01','wep07','wep11')]
    cases.extend([('wep01',1,-.2,3400,-380),('wep07',1,-.17,6600,-125),('wep11',1,.08,1500,180)])
    for args in cases:
        row=run(*args);rows.append(row)
        print(row['weapon'],row['delay'],row['pitch'],'nominal/outer pellet angle',
              round(row['shot_angle_to_last_laser_deg'][0],4),round(max(row['shot_angle_to_last_laser_deg']),4),flush=True)
    a.rel.assert_unchanged()
    (HERE/('shot-r8-actual-results.json'if a.actual else'shot-r8-candidate-results.json')).write_text(
        json.dumps(dict(**a.provenance(__file__),case_count=len(rows),physical_trigger_and_scene_boundary=True,rows=rows),indent=2)+'\n',encoding='utf-8')
