"""Owner/ticket races, native input handoff and actual gun casts against slopes.

Runs actual distributed four-module code with --actual. USB, render queues,
physical control sample, and world terrain intersection are fixture boundaries.
The scene aim query, native motion states/FCVs, gun world, marker, impact and
projectile paths are not mocked.
"""
from pathlib import Path
import importlib.util,json,math,struct,sys
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('r8_equipped_gun',HERE/'aim-r8-test.py')
a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a)
reg=a.reg
pack=a.pack
PVT=0xb2cd20

class Guard(a.Sim):
    action=None
    plane=None
    def _extern(self,u,pc,size,data):
        if getattr(self,'track',False):
            if self.action:self.action(self,u,pc)
            if self.plane and pc==0x8330:
                p0,p1,out=[u.reg_read(reg.UC_ARM64_REG_X0+i)for i in (1,2,3)]
                start,end=[struct.unpack('<3f',self.r(p,12))for p in(p0,p1)]
                n,k=self.plane
                d=[v-w for v,w in zip(end,start)]
                dot=lambda x,y:sum(m*n for m,n in zip(x,y))
                den=dot(n,d)
                t=(k-dot(n,start))/den if den else math.inf
                hit=0<=t<=1
                if hit:self.w(out,pack('3f',*(s+t*r for s,r in zip(start,d))))
                ray=dict(start=start,end=end,hit=hit)
                self.rays.append(ray)
                if u.reg_read(reg.UC_ARM64_REG_LR)==0x1d19ec:self.last_laser=ray
                u.reg_write(reg.UC_ARM64_REG_X0,int(hit))
                u.reg_write(reg.UC_ARM64_REG_PC,u.reg_read(reg.UC_ARM64_REG_LR))
                return
        return super()._extern(u,pc,size,data)

def make(pitch=.25,key='wep01'):
    return Guard(key,1.,(230.,1680.,-2180.),(0.,math.sin(pitch),math.cos(pitch)),4300.)

def capture_checks():
    f=make()
    # First enter through the public rising-edge producer. Every subsequent
    # injected race uses the same entry target with an explicitly armed key.
    f.entry()
    assert f.val(PVT,'Q')==f.p and f.val(PVT+0x1c)==f.val(0xb2c7e0)>0
    patches={
        'room':(f.g+0x5020,pack('I',0x220)),
        'generation':(0xb2cc4c,pack('I',0x86)),
        'epoch':(0xb2c7e0,pack('I',0x84)),
        'replacement-gun':(f.control+0x38,pack('Q',0)),
        'detached-gun':(f.weapon+0x3f8,pack('Q',0)),
        'player':(0x113b398,pack('Q',0)),
        'world':(0xb1ae08,pack('Q',0)),
        'aim-released':(0x124ec50,pack('Q',0)),
        'rendered-view':(f.g+0x158,pack('f',773.)),
    }
    out=[]
    for label,(addr,new) in patches.items():
        before=f.r(addr,len(new))
        for trigger in ('during-ray','during-atan','after-publication'):
            seen=[0];fired=[False]
            def change(obj,u,pc):
                if pc==a.syms['r8_capture_valid']:seen[0]+=1
                where={'during-ray':pc==0x1d19ec,'during-atan':pc==0x654090,
                       'after-publication':pc==a.syms['r8_capture_valid'] and seen[0]==3}
                if where[trigger] and not fired[0]:
                    obj.w(addr,new);fired[0]=True
            f.action=change
            f.call(a.syms['r8_aim_capture'],f.p,f.g)
            f.action=None
            assert fired[0] and (f.val(PVT,'Q'),f.val(PVT+0x18),f.val(PVT+0x1c))==(0,0,0),(label,trigger,seen)
            f.w(addr,before)
            f.call(a.syms['r8_aim_capture'],f.p,f.g)
            assert f.val(PVT,'Q')==f.p and f.val(PVT+0x1c)>0
            out.append(dict(change=label,timing=trigger,owner_and_ticket_cleared=True))
    save_got=0xb25da0
    initial=[('no-save-owner',save_got,bytes(8)),('no-save',f.val(save_got,'Q'),bytes(8)),
             ('no-gun',f.control+0x38,bytes(8)),('non-standard-handler',0x1265a28,pack('Q',0x332cc0)),
             ('released',0x124ec50,bytes(8))]
    for label,addr,new in initial:
        before=f.r(addr,len(new));f.w(addr,new)
        f.call(a.syms['r8_aim_capture'],f.p,f.g)
        assert (f.val(PVT,'Q'),f.val(PVT+0x18),f.val(PVT+0x1c))==(0,0,0)
        f.w(addr,before)
        out.append(dict(change=label,timing='new edge',owner_and_ticket_cleared=True))
    flags=f.r(f.save+3,1)
    f.w(f.save+3,bytes([flags[0]|0x20]));f.w(f.p+0x668,pack('Q',f.p+0x3000))
    f.call(a.syms['r8_aim_capture'],f.p,f.g)
    assert f.val(PVT,'Q')==f.val(PVT+0x1c)==0
    f.w(f.save+3,flags);f.w(f.p+0x668,bytes(8))
    out.append(dict(change='original-assisted-target',timing='new edge',owner_and_ticket_cleared=True))
    for label,addr,new in [('room',f.g+0x5020,pack('I',0x321)),('generation',0xb2cc4c,pack('I',2)),
                           ('release',0x124ec50,bytes(8)),('weapon',f.control+0x38,bytes(8)),
                           ('menu',f.g+0x1a8,pack('I',0x80000000)),('event',f.g+0x1a8,pack('I',0x10000000))]:
        f.call(a.syms['r8_aim_capture'],f.p,f.g);ticket=f.val(PVT+0x1c);assert ticket>0
        before=f.r(addr,len(new));f.w(addr,new);f.call(a.syms['r8_aim_tick'])
        assert f.val(PVT,'Q')==f.val(PVT+0x18)==0 and f.val(PVT+0x50,'Q')==0
        assert f.val(PVT+0x1c)==ticket
        f.w(addr,before);out.append(dict(change=label,timing='next input tick',owner_cleared=True))
    return out

def slopes():
    out=[]
    for key,pitch,slope,height in [('wep01',-.29,.12,20.),('wep07',-.17,.05,100.),('wep11',-.23,.1,0.)]:
        f=make(pitch,key);normal=(.03,1.,-slope)
        f.plane=(normal,height)
        origin=f.view;direction=f.direction
        dot=lambda x,y:sum(m*n for m,n in zip(x,y))
        t=(height-dot(normal,origin))/dot(normal,direction)
        expected=[x+t*d for x,d in zip(origin,direction)]
        result=f.play()
        capture_error=math.dist(expected,result['selected'])
        beam_error=math.dist(expected,result['first']['point'])
        assert capture_error<.1 and beam_error<.2,(key,expected,result['first'])
        out.append(dict(weapon=key,slope=slope,pitch=pitch,point=expected,capture_error=capture_error,
                        physical_first_error=beam_error,first_tick=result['first']['tick']))
    return out

def range_cases():
    out=[]
    for name,pitch,wall,expect in [('sky',.37,1e7,0),('surface-behind-muzzle',-.1,-1600.,0),
                                    ('upper-gun-limit',1.25,1e7,0),('lower-gun-limit',-1.12,1e7,0)]:
        f=make(pitch);f.wall_z=wall;selected=f.entry()
        if name=='surface-behind-muzzle':
            assert not f.val(PVT,'Q') and not f.val(PVT+0x1c)
            out.append(dict(case=name,original_blocked_aim=True))
            continue
        assert f.val(PVT,'Q')==f.p and f.val(PVT+0x2c)==expect
        dx,dy,dz=selected;dy-=1450.
        elevation=math.atan2(dy,math.hypot(dx,dz))
        assert -.90001<=elevation<=1.00001
        ctrl=f.val(PVT+0x3c,'f')
        assert math.isfinite(ctrl) and abs(ctrl)<=math.pi/2+.0001
        if 'upper' in name:assert abs(elevation-1.)<.0001
        if 'lower' in name:assert abs(elevation+.9)<.0001
        if name=='sky':
            # The original laser routine still produces a physical ray in an
            # empty sky. The range policy must keep its true direction.
            for i in range(32):
                f.tick()
                if f.visible and f.last_laser:
                    assert not f.last_laser['hit']
                    point=f.last_laser['end'];start=f.last_laser['start']
                    seen=[e-s for e,s in zip(point,start)];want=[e-s for e,s in zip(selected,start)]
                    cos=sum(x*y for x,y in zip(seen,want))/(math.hypot(*seen)*math.hypot(*want))
                    err=math.degrees(math.acos(max(-1.,min(1.,cos))))
                    assert err<.01,(err,start,point,selected)
                    break
            else:raise AssertionError('no original sky beam')
        out.append(dict(case=name,selected=selected,ctrl=ctrl,elevation=elevation,kind=expect,
                        physical_first_direction_error_deg=err if name=='sky' else None))
    return out

def manual(mode,when):
    f=make();f.entry()
    normalized=f.val(0xb27d00,'Q');first=None;switch=None;trace=[];observed=[]
    def watch(obj,u,pc):
        if pc in (0x33e308,0x33e3c4):observed.append(pc)
    f.action=watch
    for i in range(36):
        press=(when=='early' and i==1) or (when=='held' and first is not None and i==first+1)
        if press:
            switch=i
            if mode=='stick':f.w(0xb2c7b8,pack('ii',35,-17))
            if mode=='gyro':
                f.w(0xb2c780,pack('ff',.10,-.13));f.w(0xb2c794,pack('I',1))
        state,t,hit=f.tick()
        if first is None and hit:first=i
        trace.append(dict(tick=i,phase=f.val(PVT+0x18),manual=f.val(PVT+0x4c),
                          current=f.val(normalized,'f'),target=f.val(normalized+4,'f'),yaw=f.val(f.p+0x524,'f')))
    assert first is not None and (0x33e308 in observed) and (0x33e3c4 in observed)
    if mode!='neutral':
        assert switch is not None and trace[switch]['manual']==1
        assert all(x['phase'] in (0,4) for x in trace[switch+5:]),(mode,when,switch,trace)
        if when=='held':
            assert trace[switch+1]['phase']==4 and trace[switch+1]['manual'],(mode,switch)
    return dict(mode=mode,when=when,first=first,switch=switch,trace=trace,
                original_pitch_calls=observed.count(0x33e308),original_yaw_calls=observed.count(0x33e3c4))

def main():
    out=dict(capture=capture_checks(),terrain=slopes(),range=range_cases())
    control=[manual('neutral','baseline')]
    for mode,when in [('stick','early'),('gyro','early'),('stick','held'),('gyro','held')]:
        control.append(manual(mode,when))
        new=control[-1]['trace'][-1];old=control[0]['trace'][-1]
        delta_pitch=abs(new['target']-old['target']);delta_yaw=abs(new['yaw']-old['yaw'])
        assert delta_pitch>.02 and delta_yaw>.02,(mode,when,new,old)
        control[-1].update(delta_from_neutral_pitch=delta_pitch,delta_from_neutral_yaw=delta_yaw)
    out['manual']=control
    a.rel.assert_unchanged()
    kind='actual' if a.actual else 'candidate'
    result=dict(**a.provenance(__file__),**out)
    (HERE/f'aim-guard-r8-{kind}-results.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(kind,len(out['capture']),'ownership/edge cases',len(out['terrain']),'real sloped gun casts',
          len(out['range']),'range limits',len(control),'native control traces',flush=True)

if __name__=='__main__':main()
