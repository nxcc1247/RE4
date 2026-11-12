"""Compare R7/R8 sprint camera policy and the actual native HUD call site."""
import hashlib
import importlib.util
import json
import math
import struct
from pathlib import Path

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('r8_sprint_driver',HERE/'radial-review/right-r6-camera-actual-test.py')
d=importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)
R=d.reg
from unicorn import UC_HOOK_CODE, Uc, UC_ARCH_ARM64, UC_MODE_ARM

def load(directory):
    return d.load('sprint_'+directory.name,directory/'release-loader.py')

def run_hold(directory,dt,older,planes=()):
    release=load(directory)
    s=d.Camera(release,directory,planes=planes)
    before=s.warm()
    s.put(s.p+0xb4,'f',d.step(before['yaw']-math.pi))
    s.put(s.g+0xa4,'f',dt)
    anchor=[0.,0.,0.]
    previous=0
    counter=0
    def l3_edge(u,pc,size,data):
        nonlocal counter
        # One physical L3 press, released on frame 2. Only the actual game
        # latch decides whether RUN persists after that first rising edge.
        u.mem_write(s.mid+0x10,struct.pack('<II',1<<15 if counter==1 else 0,1<<15 if counter==0 else 0))
        s.put(s.pad+0x10,'Q',previous)
        counter+=1
    hook=s.u.hook_add(UC_HOOK_CODE,l3_edge,begin=s.b+0x260a9c,end=s.b+0x260a9c)
    trigger=None; yaw_drift=0.; body_error=0.; last=before; elapsed=0.
    def frame(axes,raw=(0,0)):
        nonlocal previous
        s.command=dict(raw=raw,left=axes,style=0,invert=False,selector=0,alt=(0,0),stale=None,route='right')
        q=d.regression.Full.frame(s,anchor=tuple(anchor))
        assert q['lock']==0
        previous=s.get(s.pad+0x18,'Q')
        return q
    try:
        while elapsed<150:
            last=frame((0,-32767))
            elapsed+=dt
            assert previous&64
            if trigger is None and s.get(s.autostate,'I')==2:
                trigger=elapsed/30
            body=s.get(s.p+0xb4,'f')
            body_error=max(body_error,abs(d.step(body-before['yaw']+math.pi)))
            yaw_drift=max(yaw_drift,abs(d.step(last['yaw']-before['yaw'])))
            anchor[0]+=5*dt*math.sin(body);anchor[2]+=5*dt*math.cos(body)
        if older:
            assert trigger==1 and yaw_drift>.4,(trigger,yaw_drift)
        else:
            assert trigger is None and yaw_drift<.0003 and body_error<.001,(trigger,yaw_drift,body_error)
            # Deliberate steering adopts the current screen basis even on a
            # latched sprint. Each cardinal/oblique direction converges.
            for x,y in ((32767,0),(-17500,23000),(-32767,0),(0,32767)):
                for _ in range(math.ceil(24/dt)):
                    last=frame((x,y))
                    assert previous&64 and abs(d.step(last['yaw']-before['yaw']))<.0003
                goal=d.step(before['yaw']-math.atan2(x,y))
                assert abs(d.step(s.get(s.p+0xb4,'f')-goal))<.011
            manual=frame((0,-32767),(28000,3000))
            assert abs(d.step(manual['yaw']-last['yaw']))>.005
        frame((0,0))
        assert not previous&64
    finally:s.u.hook_del(hook)
    release.assert_unchanged()
    return dict(dt=dt,collision_faces=len(planes),held_seconds=elapsed/30,auto_trigger_seconds=trigger,
                max_no_input_view_change_deg=math.degrees(yaw_drift),fixed_stick_body_error_deg=math.degrees(body_error),center_stops_sprint=True)

def check_hud(release):
    pc=0x21d278; target=0xfdb0
    word=release.patched['main'][pc:pc+4]
    assert word==release.paths['main'].read_bytes()[pc:pc+4]
    for base in (0x7100000000,0x100000000):
        u=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
        u.mem_map(base,0x656000);u.mem_write(base,release.patched['main'][:0x656000])
        u.emu_start(base+pc,base+target,count=1)
        assert u.reg_read(R.UC_ARM64_REG_PC)==base+target and u.reg_read(R.UC_ARM64_REG_LR)==base+pc+4
    return word.hex()

if __name__=='__main__':
    old=HERE.parent/'crm-p3-r7'
    baseline=[run_hold(old,1.,True)]
    cases=[run_hold(HERE,dt,False,wall) for dt in (.5,1.,2.) for wall in ((),(((0.,0.,1.),-325.),))]
    release=load(HERE)
    hud=check_hud(release)
    symbols=json.loads((HERE/'r4-islands.json').read_bytes())['symbols']
    assert not any(n.startswith(('reticle_','preview_r','camera_r4_auto','camera_r4_ref','auto_r5_')) for n in symbols)
    assert load(old).patched['main'][0x21d278:0x21d27c]!=bytes.fromhex(hud)
    result=dict(passed=True,actual_package=release.meta,baseline=baseline,cases=cases,hud_original_bl=hud,
                runner_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                limits=['Npad packets, analytic collision surfaces and a moving camera anchor are controlled. Button latching, analog movement direction and final camera publication execute the actual IPS.'])
    (HERE/'sprint-hud-results.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print('Sprint cases',len(cases),'; restored game HUD instruction',hud)
