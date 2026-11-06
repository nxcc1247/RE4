"""Replay the real NN-to-gun publication into the relocated live game camera.

The actor and camera emulators use distinct original heap layouts. Only the
actor's produced values cross that boundary, never an expected display angle.
"""
import math
import runpy
import struct
import sys
import types

sys.dont_write_bytecode=True
from gyro_pipeline import Body,WORK,R9,pack,vec,pose

w=runpy.run_path(str(R9/'view-review/paired-view.py'))
HANDLERS={'wep01':0x31cc60,'wep07':0x3351a0,'wep11':0x3270f0}

def warm_camera(work,key):
    namespace=w['cameras'](work);factory=namespace['fixture']
    if work==WORK:
        # The current release's original-data write audit admits the two
        # documented P4 state records. Use its strict audit with the same
        # relocated actor/weapon binding as paired-view, not the old R8 cap.
        new=runpy.run_path(str(WORK/'view-entry-test.py'))['fixture']
        factory=types.FunctionType(new.__code__,namespace,'fixture',new.__defaults__,new.__closure__)
    s=factory(work,0x7100000000,0x7000000000,())
    for _ in range(8):q=s.draw(0)
    s.put(s.b+0x1265a28,'Q',s.b+HANDLERS[key])
    s.wall=4000.
    return s,tuple(q['point'][:3]),w['unit'](w['sub'](q['point'][3:6],q['point'][:3]))

def install_view_probe(s):
    sym=w['json'].loads((R9/'r4-islands.json').read_bytes())['symbols']
    aliases={n:sym[n] for n in ('crm_wrap','camera_r5_classify','right_camera_vector')}
    aliases.update(crm_cosf=0x654050,crm_sinf=0x654060,crm_atan2f=0x654090)
    asm=runpy.run_path(str(R9/'asm_util.py'))['assemble'];origin=0x2460000
    code,labels=asm([(WORK/'view-review/aim-view.S').read_text(encoding='utf-8')],origin,aliases)
    s.u.mem_map(s.b+origin,(len(code)+4095)&~4095);s.u.mem_write(s.b+origin,code)
    s.u.mem_write(s.b+0x12078,pose['branch'](0x12078,labels['r8_make_aim_view'],True));s.u.ctl_flush_tb()

class CameraPair:
    def __init__(self,s,f):
        self.s=s;self.f=f;self.prev_state=0;s.weapon=f
        self.bones=w['bound'](s,f);normal=s.input
        def mirror(this,*args,**kw):
            # The single sensor update and real gun producer already ran in
            # the actor image. The camera fixture builds its pad edge here.
            # Prevent its bookkeeping pass from consuming the physical
            # sample a second time in this separate relocated heap.
            this.u.mem_write(this.b+0xb2c780,bytes(8))
            result=normal(*args,**kw)
            # This is the post-weapon publication from the first emulator.
            # Translate only its two heap pointers, leave code/data RVAs alone.
            this.u.mem_write(this.b+0xb2c780,f.r(0xb2c780,0x20))
            this.u.mem_write(this.b+0xb2c7e0,f.r(0xb2c7e0,4))
            this.u.mem_write(this.b+0xb2cd30,f.r(0xb2cd30,0x40))
            live=f.val(0xb2cd20,'Q')
            this.put(this.b+0xb2cd20,'Q',this.p if live else 0)
            if live:
                assert live==f.p and f.val(0xb2cd28,'Q')==f.weapon
                this.put(this.b+0xb2cd28,'Q',this.get(this.control+0x38,'Q'))
            # The CF70 record contains a ticket, sample number, flags,
            # accumulated angles, a scene point and the acquisition eye.
            # All fields are pointer-free. Do not copy either camera's state.
            this.u.mem_write(this.b+0xb2cf70,f.r(0xb2cf70,0x40))
            return result
        s.input=types.MethodType(mirror,s)
    def draw(self,dt):
        s=self.s;f=self.f;state=f.val(f.p+0x114,'I');s.put(s.g+0x5034,'B',f.val(f.g+0x5034,'B'))
        q=s.draw(state,16,input_state=self.prev_state,dt=dt,anchor=vec(f.r(f.p+0xa4,12)));self.prev_state=state
        raw=s.raw_points[-1];native=w['v']['common']['orientation'](raw)
        assert q['point'][:3]==raw[:3] and q['point'][6:]==raw[6:]
        return dict(yaw=q['y'],pitch=q['p'],native_yaw=native[0],native_pitch=native[1],eye=q['point'][:3],
                    mode=s.get(s.b+0xb2cf2c,'I'),early_display=s.get(s.b+0xb2cf50,'I'),
                    displayed_target=q['point'][3:6],view_ticket=s.get(s.b+0xb2cf28,'I'))
