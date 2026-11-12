"""Real R6 IPS regression for the duration of vaults, aim exit and rear centering."""
from pathlib import Path
import hashlib
import importlib.util
import json
import math
import struct

HERE=Path(__file__).resolve().parent
sp=importlib.util.spec_from_file_location('r6_camera_fixture',HERE/'transition-r6-actual-test.py')
t=importlib.util.module_from_spec(sp)
sp.loader.exec_module(t)
from unicorn import UC_HOOK_CODE
R=t.R
wrap=lambda v: math.atan2(math.sin(v),math.cos(v))
sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()

def xyz(scene,address):
    return struct.unpack('<3f',scene.u.mem_read(address,12))

def facing(point):
    x,y,z=(point[3+i]-point[i] for i in range(3))
    return math.atan2(x,z),math.atan2(y,math.hypot(x,z))

def pose(scene):
    return struct.unpack('<8f',scene.u.mem_read(scene.ctrl+0x12c,32))

def poly_vault_frame(scene,anchor):
    # Original case 17 does polymorphic View::move(), then submits its CAMERA
    # POINT. Supply a close shoulder pose for that producer; the real dispatcher,
    # Chase solver, 18990 collision, final filter and publication all run.
    scene.nativeprefix=True
    scene.full_vault_stack=True
    scene.put(scene.ctrl+0x54,'B',17)
    scene.put(scene.p+0x114,'I',0x03010c00)
    scene.u.mem_write(scene.p+0xa4,struct.pack('<3f',*anchor))
    scene.put(scene.g+0x5091,'B',16) # the terrain-height service is not modeled in this fixture
    obj=scene.b+0x1b66000
    scene.put(scene.ctrl+0x7b0,'Q',obj)
    scene.put(obj,'Q',obj+0x400)
    scene.put(obj+0x410,'Q',scene.b+0x1e314) # original RET, only for supplied producer
    shoulder=(20.,1400.,-150.,0.,1350.,250.,0.,25.)
    scene.u.mem_write(obj+0xac,struct.pack('<8f',*shoulder))
    entries={scene.b+t.S['r6_vault_controller_join']:'join',scene.b+t.S['r6_vault_offsets']:'offset',
             scene.b+0x19b20:'chase',scene.b+0x18990:'collision',scene.b+0x138b0:'final'}
    hits=[]
    hook=scene.u.hook_add(UC_HOOK_CODE,lambda u,pc,size,data: hits.append(entries[pc]) if pc in entries else None)
    scene.seed_registers()
    scene.u.reg_write(R.UC_ARM64_REG_X19,scene.ctrl)
    scene.u.reg_write(R.UC_ARM64_REG_X22,scene.b+0xb1ae08)
    scene.stop_pc=scene.b+0x1207c
    try:
        scene.u.emu_start(scene.b+0x11f30,scene.stop_pc,count=300000)
    finally:
        scene.u.hook_del(hook)
        scene.nativeprefix=False
        scene.full_vault_stack=False
    assert scene.u.reg_read(R.UC_ARM64_REG_PC)==scene.stop_pc
    assert scene.u.reg_read(R.UC_ARM64_REG_SP)==scene.stack
    assert hits==['join','chase','offset','collision','final'],hits
    point=pose(scene)
    scene.u.mem_write(scene.g+0x14c,struct.pack('<8f',*point))
    return point

def vault(base,rtld,planes,name,mode):
    s=t.Actual(planes,base,rtld)
    t.prime(s)
    before=t.n.warm(s)
    start=pose(s)
    origin=xyz(s,s.p+0xa4)
    worst=0.
    for frame in range(1,10):
        delta=(frame*20.,math.sin(frame*math.pi/10)*72.,frame*19.)
        anchor=tuple(origin[i]+delta[i] for i in range(3))
        s.u.mem_write(s.p+0xa4,struct.pack('<3f',*anchor))
        if mode==17:
            point=poly_vault_frame(s,anchor)
        else:
            s.frame(action='vault',anchor=anchor)
            point=pose(s)
        yaw,pitch=facing(point)
        worst=max(worst,abs(wrap(yaw-before['yaw'])),abs(pitch-before['pitch']))
        assert all(math.isfinite(v) for v in point)
        assert abs(point[7]-start[7])<.001 and not s.get(s.state,'I')
        if not planes:
            expected=[start[i]+delta[i%3] for i in range(6)]
            assert max(abs(a-b) for a,b in zip(point,expected))<.04,(name,point,expected)
    assert worst<.001,(name,mode,worst)
    s.put(s.ctrl+0x54,'B',10)
    s.put(s.g+0x5091,'B',0)
    s.put(s.p+0x114,'I',0)
    last=pose(s)
    first=s.frame(anchor=anchor)
    assert abs(wrap(first['yaw']-facing(last)[0]))<.002 and abs(first['pitch']-facing(last)[1])<.002
    return dict(base=hex(base),scene=name,mode=mode,frames=9,max_error_deg=math.degrees(worst))

def lower(base,rtld,planes,name,body,dt):
    s=t.Actual(planes,base,rtld)
    t.prime(s)
    standing=t.n.warm(s)
    s.put(s.g+0xa4,'f',dt)
    s.put(s.p+0xb4,'f',body)
    for _ in range(8):
        aimed=s.frame(action='aim')
    assert s.get(s.transition+0x10,'I')&2
    s.frame(action='lower')
    count=math.ceil(100/dt)
    points=[s.frame() for _ in range(count)]
    assert all(math.isfinite(p['yaw']) and math.isfinite(p['pitch']) and not p['lock'] for p in points)
    first=points[0];last=points[-1]
    assert abs(last['held_pitch']-min(.375,max(-.375,standing['held_pitch'])))<1e-5
    assert abs(wrap(last['yaw']-body))<.004,(name,body,last['yaw'])
    assert not s.get(s.b+0xb2cde0+0x68,'I')
    first_yaw=abs(wrap(first['yaw']-aimed['yaw']))
    first_pitch=abs(first['pitch']-aimed['pitch'])
    assert first_yaw<.13 and first_pitch<.1,(name,dt,first_yaw,first_pitch)
    return dict(base=hex(base),scene=name,dt=dt,body=body,frames=count,
                first_yaw_change_deg=math.degrees(first_yaw),first_pitch_change_deg=math.degrees(first_pitch),
                last_yaw_error_deg=math.degrees(abs(wrap(last['yaw']-body))),standing_pitch=standing['held_pitch'])

def rear(base,rtld,body,manual=False):
    s=t.Actual(base=base,rtld_base=rtld)
    t.prime(s)
    before=t.n.warm(s)
    s.put(s.p+0xb4,'f',body)
    s.call('r6_queue_rear',(s.p,s.g))
    frames=[s.frame() for _ in range(3)]
    first=abs(wrap(frames[0]['yaw']-before['yaw']))
    assert first>.025 and first<.26
    if manual:
        s.frame(rx=-50)
        assert s.get(s.b+0xb2cde0+0x68,'I')==0
        p=s.frame()
        q=s.frame()
        assert abs(wrap(p['yaw']-q['yaw']))<.001
    else:
        frames.extend(s.frame() for _ in range(35))
        assert abs(wrap(frames[-1]['yaw']-body))<.004,(body,frames[-1]['yaw'])
    return dict(base=hex(base),target=body,first_step_deg=math.degrees(first),manual_cancel=manual)

def run():
    vaults=[];lowers=[];manuals=[]
    for base,rtld in ((0x7100000000,0x7000000000),(0x100000000,0x180000000)):
        for name,planes in [('open',()),('wall',(((0.,0.,1.),-300.),))]:
            for mode in (10,17):
                vaults.append(vault(base,rtld,planes,name,mode))
            for body,dt in [(-.8,1.),(2.6,.5),(-2.7,2.)]:
                lowers.append(lower(base,rtld,planes,name,body,dt))
        for body in (-2.8,2.8):
            for manual in (False,True):
                manuals.append(rear(base,rtld,body,manual))
    report=dict(passed=True,manifest_sha256=t.SHA(t.MB),patch_sha256={n:t.SHA(p) for n,p in t.PATCH.items()},
                script_sha256=sha(Path(__file__)),vaults=vaults,aim_exit=lowers,manual_rear=manuals,
                limits=['Physical NN and game geometry are represented by fixtures. Case 17 uses a supplied polymorphic shoulder pose before executing the original controller join.',
                        'The original native collision and head-clearance code run against analytic room fixtures.'])
    (HERE/'camera-actions-results.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('Camera cases:',len(vaults),'vaults,',len(lowers),'aim releases,',len(manuals),'R recenter/cancel.')

if __name__=='__main__':
    run()
