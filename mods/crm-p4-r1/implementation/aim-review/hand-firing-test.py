"""Real shot, pellet, collision and held-input handoff after the revised draw."""
import json,math,sys
import hand10 as h
from serial_cases import run_cases
V='p4r1' if '--actual' in sys.argv else 'candidate'
G=0xb2cf70
class Fire(h.Trace):
    def __init__(self,key,dt,eye,ray,wall):
        self.trigger=False;self.held=True;self.shots=[];self.damage=0
        self.steps=[];self.collecting=False
        super().__init__(key,dt,eye,ray,wall,V)
        self.inv=0x20a4000;self.items=0x20a6000
        self.w(0xb25f60,h.pack('Q',self.inv));self.w(self.inv+0x10,h.pack('Q',self.items))
        self.w(self.inv+0x18,h.pack('H',self.real_item));self.w(self.inv+0x38,h.pack('Q',self.items+4096))
        self.w(self.items,h.pack('HH',self.real_item,1));self.w(self.items+6,h.pack('I',13<<19))
        self.collecting=True
    def _extern(self,u,pc,n,d):
        if self.collecting:
            lr=u.reg_read(h.reg.UC_ARM64_REG_LR)
            if pc==0x338230 or pc==0x338110 or pc==0x8d470 and lr in (0x1f7e14,0x1f6e74):
                value=int(self.held)if pc==0x338230 else int(self.trigger)if pc==0x338110 else 0
                u.reg_write(h.reg.UC_ARM64_REG_X0,value);u.reg_write(h.reg.UC_ARM64_REG_PC,lr);return
            if pc==0x33b770:
                a,b=[h.p['read3'](self,u.reg_read(h.reg.UC_ARM64_REG_X0+i))for i in (1,2)]
                self.shots.append(dict(tick=self.elapsed,origin=a,end=b,caller=hex(lr)))
            if pc==0x1cfe20:self.damage+=1
            if pc in (0x33e304,0x33e3c0):self.steps.append((self.elapsed,hex(pc)))
        return super()._extern(u,pc,n,d)
    def sensor(self,num,x,y):
        self.w(0xb2c794,h.pack('I',1));self.w(0xb2c780,h.pack('ff',x,y));self.w(0xb2c798,h.pack('Q',num))
    def input_step(self,held=True,previous=True):
        self.held=held;self.w(0x124ec48,h.pack('Q',16 if previous else 0))
        self.w(0x124ec50,h.pack('Q',16 if held else 0));self.w(0xb2ccc0,h.pack('I',100+self.elapsed))
        self.call(self.dispatch,0,0,0);self.elapsed+=1
        return self.hold()

def cast(q,wall):
    ray=q['fired_ray']
    if not ray or not ray['hit']:return None
    a,b=ray['start'],ray['end'];d=h.difference(b,a);t=(wall-a[2])/d[2]
    return tuple(x+t*v for x,v in zip(a,d))

def case(args):
    name,key,wall,tilt,wait,gyro=args
    eye=(150.,1750.,-2400.);ray=(0.,math.sin(tilt),math.cos(tilt))
    f=Fire(key,1.,eye,ray,wall);base=f.entry();first=None;prev=None;rows=[]
    for i in range(58):
        frame=i+1
        x,y=(.00042,-.00028)if gyro and frame in (2,3) else (0.,0.)
        f.sensor(200+i,x,y)
        f.trigger=first is not None and frame==first+wait
        state,time,visible=f.input_step()
        row=f.frames[-1];impact=cast(row,wall)
        if impact is not None and first is None:first=frame
        target=h.p['read3'](f,G+0x20)if f.val(G+0x18)&1 else base
        rows.append(dict(tick=frame,state=state,phase=f.val(h.S0+0x18),target=target,capture_ticket=f.val(h.S0+0x1c),
                         early_valid=f.val(G+0x18),hand=f.frames[-1]['joints']['right_hand'],physical=impact,
                         visible=visible is not None,render_error=row.get('laser_render_bore_deg')))
        if f.shots:break
        if impact is not None:prev=impact
    assert first and prev and f.shots,name
    count=13 if key=='wep07' else 1
    assert len(f.shots)==f.damage==count and f.val(f.items+6)>>19==12
    first_row=rows[first-1];assert math.dist(first_row['target'],first_row['physical'])<.12
    assert bool(first_row['early_valid'])==gyro
    a,b=f.shots[0]['origin'],f.shots[0]['end'];center=h.p['angle'](h.difference(b,a),h.difference(prev,a))
    assert center<.60,(name,center)
    if name=='sg-close':assert not first_row['visible']
    return dict(name=name,weapon=key,first=first,actual_manifest=h.official10().meta['manifest_sha256'] if V=='p4r1' else None,
                shots=f.shots,damage_queries=f.damage,center_to_last_real_contact_deg=center,
                native_ammo_before=13,native_ammo_after=f.val(f.items+6)>>19,rows=rows)

def rep():
    f=Fire('wep01',1.,(150.,1750.,-2400.),(0.,0.,1.),4600.)
    f.sensor(101,.010,-.008);f.entry();old=f.val(h.S0+0x1c)
    for k in range(5):
        f.sensor(102+k,0.,0.);f.input_step()
    assert f.val(G+0x18)
    f.sensor(112,0.,0.);f.input_step(False,True)
    assert f.val(h.S0,'Q')==0 and f.val(h.S0+0x50,'Q')==0
    # Normal movement dispatch becomes the next public entry after release.
    f.w(f.p+0x114,bytes(4));f.w(0x124ec48,bytes(8));f.w(0x124ec50,h.pack('Q',16))
    f.w(0xb2ccc0,h.pack('I',200));f.sensor(113,0.,0.);f.held=True;f.entry()
    assert f.val(h.S0+0x1c)!=old and f.val(G)==f.val(h.S0+0x1c) and f.val(G+0x18)==0
    assert f.val(0xb2cf60)==f.val(h.S0+0x1c) and f.val(0xb2cf68,'f')==0
    return dict(previous_ticket=old,current_ticket=f.val(G),early_state_cleared=True,hand_frame_reset=True)

def admission():
    f=Fire('wep01',1.,(150.,1750.,-2400.),(0.,0.,1.),4600.)
    f.sensor(101,0.,0.);f.entry();out=[]
    # This is an admission check, not an emulated new character: the same
    # real gun is presented with different original character/costume bytes.
    for who,clothes,allow in ((0,0,True),(0,1,True),(0,2,True),(1,0,False),(2,1,False),(3,0,False)):
        f.w(f.g+0x503c,bytes((who,clothes)))
        f.call(f.cs['r8_aim_capture'],f.p,f.g)
        assert bool(f.val(0xb2cf60))==allow and bool(f.val(G))==allow
        assert not f.val(G+0x18) or allow
        out.append(dict(native_player=who,native_costume=clothes,new_hand_and_gyro_admitted=allow))
    return out

def pulse(args):
    key,mode=args
    wall={'wep01':5000.,'wep07':1500.,'wep11':1800.}[key]
    pitch=.25 if key=='wep01'else .08
    f=Fire(key,1.,(220.,1700.,-2400.),(0.,math.sin(pitch),math.cos(pitch)),wall)
    incoming=(.0005,.001) if mode in ('single','right','sustain') else (0.,0.)
    f.sensor(100,*incoming)
    original=f.entry();rows=[];first=None;right_down=None
    for i in range(38):
        frame=i+1
        gx,gy=(.002,-.0015)if mode=='sustain' and 2<=frame<=16 else (0.,0.)
        f.sensor(101+i,gx,gy)
        right=18 if mode=='right' and first and first+2<=frame<first+5 else 0
        if right and right_down is None:right_down=frame
        f.w(0xb2c7b8,h.pack('ii',right,0))
        f.input_step();q=f.frames[-1];hit=cast(q,wall)
        if hit is not None and first is None:first=frame
        goal=h.p['read3'](f,G+0x20) if f.val(G+0x18)&1 else original
        physical=render=pitch_miss=None
        if hit is not None:
            s,e=q['fired_ray']['start'],q['fired_ray']['end'];desired=h.difference(goal,s)
            physical=h.p['angle'](h.difference(e,s),desired)
            s,e=q['final']['ray'];render=h.p['angle'](h.difference(e,s),h.difference(goal,s))
            vector=q['fired_ray'];v=h.difference(vector['end'],vector['start'])
            pitch_miss=math.degrees(math.atan2(v[1],math.hypot(v[0],v[2]))-math.atan2(desired[1],math.hypot(desired[0],desired[2])))
        rows.append(dict(frame=frame,state=q['state'],phase=q['phase'],target=goal,impact=hit,visible=q['contact'] is not None,
                         ray_error_deg=physical,render_error_deg=render,vertical_error_deg=pitch_miss,
                         right_x=right,gyro=[gx,gy],handoff=f.val(G+0x1c),player_yaw=f.val(f.p+0x524,'f')))
    assert first and rows[first-1]['ray_error_deg']<.02
    recent=[r for r in rows if r['frame']>=first and r['ray_error_deg'] is not None]
    if mode=='right':
        assert right_down and rows[right_down-1]['phase']==4 and rows[right_down-1]['handoff']==1
        assert abs(rows[right_down+1]['player_yaw']-rows[right_down-2]['player_yaw'])>.001
        assert max(abs(r['vertical_error_deg'])for r in recent)<3.,(key,mode,recent)
    else:
        assert all(r['ray_error_deg']<.02 for r in recent if r['phase']==3),(key,mode,recent)
        assert max(r['ray_error_deg']for r in recent)<2.6 and max(r['render_error_deg']for r in recent)<2.8,(key,mode,recent)
        if mode!='quiet':assert all(r['handoff']==int(r['phase']==4)for r in recent)
    return dict(weapon=key,mode=mode,first=first,right_start=right_down,
                actual_manifest=h.official10().meta['manifest_sha256'] if V=='p4r1'else None,
                peak_ray=max(r['ray_error_deg']for r in recent),peak_render=max(r['render_error_deg']for r in recent),rows=rows)

def main():
    pkg=h.official10()if V=='p4r1' else None
    fixture_hash=h.sha(h.HERE/'hand10.py');script_hash=h.sha(__file__);source_hash=h.sha(h.HERE/'aim-r8-main.S')
    fail_path=h.HERE/'early-pulse-development-failure.json'
    failed=json.loads(fail_path.read_bytes())
    assert failed['actual_ips'] and failed['expected_issue']
    assert failed['source_sha256']=='83afbfe4b17ca112550a78d418d603f33b420bce3a636ff4bd35cf9e497724ef'
    bad_24=next(r for r in failed['rows'] if r['frame']==24)
    assert failed['rows'][0]['physical_deg']<.02 and bad_24['physical_deg']>20.
    cases=[('punisher-early','wep01',4800.,.25,1,False),('punisher-gyro','wep01',4800.,-.22,1,True),
           ('punisher-settled','wep01',3800.,.18,22,False),('sg-close','wep07',500.,.03,1,False),
           ('tmp-gyro','wep11',1800.,.08,1,True)]
    serial_hash=h.sha(h.HERE/'serial_cases.py')
    rows=run_cases(case,cases)
    long=run_cases(pulse,[(k,mode)for k in ('wep01','wep07','wep11')for mode in ('quiet','single')]+
                     [('wep01','right'),('wep01','sustain')])
    for i in range(0,6,2):
        quiet,active=long[i:i+2]
        assert active['peak_ray']<=quiet['peak_ray']+.18 and active['peak_render']<=quiet['peak_render']+.18,(quiet,active)
    fixed_24=long[1]['rows'][23];assert fixed_24['frame']==24 and fixed_24['ray_error_deg']<.02 and fixed_24['render_error_deg']<.25
    for row in rows:print(row['name'],row['damage_queries'],round(row['center_to_last_real_contact_deg'],4),flush=True)
    repeated=rep();actors=admission();h.PUBLISHED.assert_unchanged()
    assert fixture_hash==h.sha(h.HERE/'hand10.py') and script_hash==h.sha(__file__) and source_hash==h.sha(h.HERE/'aim-r8-main.S')
    if pkg:assert all(r['actual_manifest']==pkg.meta['manifest_sha256']for r in rows+long)
    if pkg:pkg.assert_unchanged();assert h.sha(h.R10/'aim-r8-main.S')==h.sha(h.HERE/'aim-r8-main.S')
    assert serial_hash==h.sha(h.HERE/'serial_cases.py')
    doc=dict(passed=True,actual_ips=bool(pkg),actual_package=pkg.meta if pkg else None,serial_helper_sha256=serial_hash,
             source_sha256=h.sha(h.HERE/'aim-r8-main.S'),script_sha256=h.sha(__file__),
             fixture_sha256=h.sha(h.HERE/'hand10.py'),rows=rows,repeated=repeated,actor_admission=actors,long_holds=long,
             short_pulse_regression=dict(development_report_sha256=h.sha(fail_path),
                  failed_actual_manifest=failed['actual_package']['manifest_sha256'],
                  frame_24_before=bad_24,frame_24_after=fixed_24))
    (h.HERE/('hand-firing-actual-results.json'if pkg else'hand-firing-candidate-results.json')).write_text(json.dumps(doc,indent=2)+'\n')
if __name__=='__main__':main()
