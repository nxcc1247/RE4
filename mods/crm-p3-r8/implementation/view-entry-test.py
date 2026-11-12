"""Free camera -> real SUB input edge -> weapon pose and displayed shoulder camera.

Run the weapon and camera fixtures on the same sequence of original actor states,
control values, selected scene plane and update order. The two memory images have
different bases. Transfer scalar weapon outputs, never a computed camera Target.
"""
import hashlib
import json
import math
import runpy
import struct
import sys
from pathlib import Path

WORK=Path(__file__).resolve().parent
R7=WORK.parent/'crm-p3-r7'
PROOFS=runpy.run_path(str(R7/'camera-review/real-release-cases.py'))
common=PROOFS['common']
sha=lambda data:hashlib.sha256(data).hexdigest()
def xyz(data):
    return struct.unpack('<3f',data)

def fixture(directory,base,rtld,planes=()):
    t=common['load'](directory,WORK.parents[2]/'mods'/directory.name)
    R=t.R
    class Scene(common['scene_type'](t)):
        def __init__(self):
            self.wall=4000.
            self.weapon=None
            self.raw_points=[]
            self.entry_casts=0
            self.native_modes=[]
            super().__init__(planes,base,rtld)
            self.control=self.get(self.p+0x938,'Q')
            gun=self.get(self.control+0x38,'Q')
            self.put(gun+0x3f8,'Q',self.p)
            self.put(self.p+0x11a,'B',119)
            self.put(self.g+0x5034,'B',1)
            self.put(self.b+0xb1ae10,'Q',self.save)
            self.put(self.b+0xb25e00,'Q',self.b+0xae6ef8)
        def memory_write(self,u,access,address,size,value,data):
            if self.b+0xb2cd20<=address and address+size<=self.b+0xb2cf60:
                return
            return super().memory_write(u,access,address,size,value,data)
        def input(self,*args,**kwargs):
            out=super().input(*args,**kwargs)
            if self.weapon is not None and kwargs.get('held')==16:
                f=self.weapon
                sim_pitch=f.val(f.control+0x28,'f')
                self.put(self.control+0x28,'f',sim_pitch)
                if directory==WORK:
                    # Actual FCV, ready and input results from this same
                    # weapon/time, after the current pad sample.
                    for offset in (0x18,0x40,0x44,0x4c):
                        self.u.mem_write(self.b+0xb2cd20+offset,f.r(0xb2cd20+offset,4))
                    if not f.val(0xb2cd20,'Q'):
                        self.put(self.b+0xb2cd20,'Q',0)
                self.u.mem_write(self.save+0xa00,f.r(f.val(0xb27d00,'Q'),8))
            return out
        def import_call(self,u,pc,size,data):
            off=pc-self.b
            if off==0x1d1980:
                a=u.reg_read(R.UC_ARM64_REG_X0);b=u.reg_read(R.UC_ARM64_REG_X1)
                eye=xyz(bytes(u.mem_read(a,12)));end=xyz(bytes(u.mem_read(b,12)))
                k=(self.wall-eye[2])/(end[2]-eye[2])
                assert 0<k<1,(eye,end)
                point=tuple(v+k*(w-v) for v,w in zip(eye,end))
                u.mem_write(b,struct.pack('<3f',*point))
                self.entry_casts+=1
                self.api_return(integer=1)
                return
            if off==0x12078:
                a=u.reg_read(R.UC_ARM64_REG_X0)
                self.raw_points.append(struct.unpack('<8f',bytes(u.mem_read(a+0xa4,32))))
            if getattr(self,'controller',False) and off==0x19f60:
                self.native_modes.append(self.get(self.b+0xb2cf2c,'I'))
            return super().import_call(u,pc,size,data)
    return Scene()

def target(eye,ray,wall):
    return tuple(v+(wall-eye[2])/ray[2]*d for v,d in zip(eye,ray))

def angles(q,t):
    d=[v-w for v,w in zip(t,q['point'][:3])]
    return math.atan2(d[0],d[2]),math.atan2(d[1],math.hypot(d[0],d[2]))

def optical_error(q,t):
    y,p=angles(q,t)
    return math.degrees(math.hypot(common['wrap'](y-q['y']),p-q['p']))

def start(directory,base,rtld,vertical,gun,planes):
    s=fixture(directory,base,rtld,planes)
    for i in range(28):
        q=s.draw(0,right=(19 if 3<=i<13 else 0,vertical if 5<=i<27 else 0))
    eye=q['point'][:3]
    vec=tuple(a-b for a,b in zip(q['point'][3:6],eye))
    ray=tuple(v/math.hypot(*vec) for v in vec)
    s.put(s.b+0x1265a28,'Q',s.b+{'wep01':0x31cc60,'wep07':0x3351a0,'wep11':0x3270f0}[gun])
    return s,q,eye,ray

def sequence(directory,base,rtld,vertical,gun,planes,actor,dt=1.,mode=10):
    s,q,eye,ray=start(directory,base,rtld,vertical,gun,planes)
    expected=target(eye,ray,s.wall)
    f=actor['Sim'](gun,dt,eye,ray,s.wall)
    equipped_point=f.entry()
    assert math.dist(equipped_point,expected)<.03,(equipped_point,expected)
    s.weapon=f if directory==WORK else None
    previous=0
    rows=[]
    first_beam=None
    for k in range(30):
        state,motion,beam=f.tick()
        state_code=f.val(f.p+0x114,'I')
        view=s.draw(state_code,16,input_state=previous,dt=dt,mode=10 if not k else mode,
                    shoulder=q['point'] if mode==17 and k else None)
        raw=s.raw_points[-1]
        assert view['point'][:3]==raw[:3] and view['point'][6:]==raw[6:],(k,view,raw)
        rows.append(dict(tick=k+1,mode=s.native_modes[-1],camera_error_deg=optical_error(view,expected),
                         view_pitch_deg=math.degrees(view['p']),native_pitch_deg=math.degrees(common['orientation'](raw)[1]),
                         phase=f.val(0xb2cd38),beam=bool(beam)))
        if beam and first_beam is None:
            first_beam=dict(tick=k+1,distance_from_marker=math.dist(expected,beam['point']),
                            screen=PROOFS['screen'](view,beam['point']))
        if k==0 and directory==WORK:
            cap=xyz(bytes(s.u.mem_read(s.b+0xb2cd40,12)))
            assert s.entry_casts==1 and math.dist(expected,cap)<.04 and s.get(s.b+0xb2cd3c,'I')!=0,(s.entry_casts,expected,cap)
        q=view;previous=state_code
    if directory==WORK:
        assert rows[0]['mode']==2 and first_beam,rows
        assert max(v['camera_error_deg'] for v in rows[:first_beam['tick']])<.025,(rows,first_beam)
        assert first_beam['distance_from_marker']<.18 and math.dist(first_beam['screen'],(256.,224.))<.08,first_beam
    return s,q,rows,first_beam

def actor_module():
    # This existing runner exposes actual released gun transforms and FCV rigs.
    saved=sys.argv[:]
    try:
        sys.argv=['aim-r8-test.py','--actual']
        return runpy.run_path(str(WORK/'aim-review/aim-r8-test.py'))
    finally:sys.argv=saved

def display_boundaries(s,view):
    """Use the actual render entry with the last native Eye/Target and matrix."""
    raw=s.raw_points[-1]
    addr=s.ctrl+0x88
    state=s.b+0xb2cf10
    t=common['load'](WORK,WORK.parents[2]/'mods'/WORK.name)
    saved=bytes(s.u.mem_read(state,80))
    assert s.get(state,'Q')==s.p
    def call():
        s.u.mem_write(addr+0xa4,struct.pack('<8f',*raw))
        s.call('r8_make_aim_view',(addr,))
        return struct.unpack('<8f',bytes(s.u.mem_read(addr+0xa4,32)))
    assert math.dist(call()[3:6],raw[3:6])>1.
    checked=[]
    for name,ptr,fmt,value in (
            ('released',s.pad+0x18,'Q',0),('new room',s.g+0x5020,'I',0x20202),
            ('new generation',s.b+0xb2cc4c,'I',s.get(s.b+0xb2cc4c,'I')+1),
            ('scoped rifle',s.b+0x1265a28,'Q',s.b+0x33f680),
            ('menu',s.g+0x1a8,'I',1<<28),('scripted',s.g+0x5090,'I',1<<18),
            ('different gun',s.control+0x38,'Q',0),('new press',s.b+0xb2cd3c,'I',0),
            ('player replaced',s.b+0x113b398,'Q',0)):
        previous=s.get(ptr,fmt);s.put(ptr,fmt,value)
        try:
            assert call()==raw and not s.get(state,'Q'),name
            checked.append(name)
        finally:
            s.put(ptr,fmt,previous);s.u.mem_write(state,saved)
    # Execute the original room-commit while the corrected target is being
    # stored, including after the first coordinate pair has already changed.
    rows=t.IS['listing']
    cuts=[r['pc'] for r in rows if r.get('file')=='aim-view.S' and r.get('source') in
          ('str d0,[x19,#0xb0]','str w8,[x19,#0xb8]','dmb ish')][:3]
    assert len(cuts)==3
    gun_session=s.b+0xb2cd20
    gun_before=bytes(s.u.mem_read(gun_session,192))
    for cut in cuts:
        # Recreate a held native gun entry that has a live chest and ticket
        # when the room changes between two input ticks on the same player.
        s.put(gun_session,'Q',s.p);s.put(gun_session+0x18,'I',3)
        s.put(gun_session+0x50,'Q',s.bones+2*0x1f0)
        fired={'saved':None,'done':False}
        s.put(s.g+0x30,'H',0x202);s.put(s.g+0x32,'B',2)
        def reset(u,pc,size,data):
            if pc==s.b+cut and not fired['done'] and fired['saved'] is None:
                fired['saved']=u.context_save();u.reg_write(t.R.UC_ARM64_REG_X8,s.g)
                u.reg_write(t.R.UC_ARM64_REG_PC,s.b+0x4e8b04)
            elif pc==s.b+0x4e8b20 and fired['saved'] is not None:
                u.context_restore(fired['saved']);fired.update(saved=None,done=True)
                u.reg_write(t.R.UC_ARM64_REG_PC,s.b+cut)
        hook=s.u.hook_add(t.t.UC_HOOK_CODE,reset)
        oldroom=s.get(s.g+0x5020,'I');oldgen=s.get(s.b+0xb2cc4c,'I')
        try:
            assert call()==raw and fired['done'] and not s.get(state,'Q'),hex(cut)
            assert all(s.get(gun_session+off,'Q')==0 for off in (0,0x18,0x50)),hex(cut)
        finally:
            s.u.hook_del(hook);s.put(s.g+0x5020,'I',oldroom);s.put(s.b+0xb2cc4c,'I',oldgen)
            s.u.mem_write(gun_session,gun_before)
            s.u.mem_write(state,saved)
    return dict(native_fallbacks=checked,actual_room_commit_cuts=[hex(v) for v in cuts])

def handoff(s,q):
    s.weapon=None
    pstate=s.get(s.p+0x114,'I')
    # A native aim change affects the game control and its actual shoulder
    # filter. Native yaw/pitch increments must still pass through once aimed.
    s.put(s.p+0xb4,'f',s.get(s.p+0xb4,'f')+.18)
    s.put(s.control+0x28,'f',s.get(s.control+0x28,'f')+.14)
    s.put(s.save+0xa00,'f',s.get(s.save+0xa00,'f')+.18)
    start=q;before=common['orientation'](s.raw_points[-1])
    for _ in range(7):q=s.draw(pstate,16,right=(31,18))
    native=common['orientation'](s.raw_points[-1])
    errors=[abs(common['wrap'](q[k]-start[k]-(n-o))) for k,n,o in zip(('y','p'),native,before)]
    assert s.get(s.b+0xb2cf2c,'I')==3 and max(errors)<.002,(q,start,errors)
    assert abs(common['wrap'](q['y']-start['y']))+abs(q['p']-start['p'])>.015
    aimed=q
    for k in range(12):q=s.draw(0x01000000,0,input_state=pstate if k==0 else 0x01000000)
    after=s.draw(0x01000000,0,right=(36,0))
    yaw=math.degrees(common['wrap'](after['y']-q['y']))
    pitch=math.degrees(after['p']-q['p'])
    assert abs(yaw)>.35 and abs(pitch)<.09,(yaw,pitch)
    assert not s.get(s.b+0xb2cf10,'Q')
    return dict(held_native_delta_error_deg=[math.degrees(e) for e in errors],
                before_lower_pitch_deg=math.degrees(aimed['p']),takeover_yaw_deg=yaw,takeover_pitch_deg=pitch)

def run():
    actor=actor_module()
    release=actor['rel']
    cases=[]
    for i,(base,rtld,vertical,gun,planes,dt,mode) in enumerate((
            (0x7100000000,0x7000000000,58,'wep01',(),1.,10),
            (0x100000000,0x180000000,-45,'wep01',(),1.,10),
            (0x7100000000,0x7000000000,45,'wep07',(((0,0,1),-800),),1.,10),
            (0x100000000,0x180000000,-26,'wep11',(),.5,17))):
        old=sequence(R7,base,rtld,vertical,gun,planes,actor,dt,mode)[2]
        s,q,new,beam=sequence(WORK,base,rtld,vertical,gun,planes,actor,dt,mode)
        bounds={}
        if i==0:
            bounds=display_boundaries(s,q)
        transfer=handoff(s,q) if mode==10 else {}
        cases.append(dict(gun=gun,base=hex(base),vertical=vertical,dt=dt,mode=mode,obstacles=len(planes),
                          r7=old,r8=new,first_actual_beam=beam,boundaries=bounds,manual_handoff=transfer))
        print(gun,vertical,'R7/R8 first screen error degrees',old[0]['camera_error_deg'],new[0]['camera_error_deg'],
              'first beam projected to',beam['screen'],flush=True)
    release.assert_unchanged()
    report=dict(passed=True,actual_ips=True,actual_package=release.meta,
                script_sha256=sha(Path(__file__).read_bytes()),cases=cases)
    (WORK/'view-entry-results.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':run()
