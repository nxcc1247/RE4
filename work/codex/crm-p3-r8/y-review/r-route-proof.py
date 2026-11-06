"""R and R3 transition cases on native default maps and the actual edge builder."""
from pathlib import Path
import hashlib
import importlib.util
import json
import struct
import sys

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('y_button_support',HERE/'y-camera-proof.py')
s=importlib.util.module_from_spec(spec);spec.loader.exec_module(s)
from unicorn import UC_HOOK_CODE
R=s.R
ACTUAL='--actual' in sys.argv
ENTRY=0x1900000
QUEUE=0x1902000
def camera_paths(maps):
    """Queue a real physical R through the in-frame input hook and camera."""
    result=[]
    class Camera(s.Camera):
        def __init__(self,layout):
            self.layout=layout;self.bits=();self.previous_raw=0;self.previous_final=0;self.active_feed=False
            super().__init__()
            self.active_feed=True
            def raw_edge(u,pc,size,data):
                current=0
                for bit in self.bits:current|=int(maps[(self.layout,bit)]['middle'],16)
                self.put(self.mid+0x10,'I',self.previous_raw);self.put(self.mid+0x14,'I',current)
                self.put(self.pad+0x10,'Q',self.previous_final);self.previous_raw=current
            self.u.hook_add(UC_HOOK_CODE,raw_edge,begin=self.b+0x260a9c,end=self.b+0x260a9c)
        def input(self,*a,**kw):
            if not self.active_feed:return super().input(*a,**kw)
            held=kw.get('held',0)
            for bit in self.bits:held|=maps[(self.layout,bit)]['actions']
            self.put(self.save+0xb,'B',self.layout);kw['held']=held
            ret=super().input(*a,**kw)
            self.u.reg_write(R.UC_ARM64_REG_X24,self.pad);self.u.reg_write(R.UC_ARM64_REG_X9,self.previous_final)
            self.y_processing=True
            self.execute(0x260aa0,0x260ad0)
            self.y_processing=False
            self.previous_final=self.get(self.pad+0x18,'Q')
            return ret
    def shortest(a,b):return abs(s.math.remainder(a-b,2*s.math.pi))
    for layout in range(3):
        cam=Camera(layout);s.m.n.warm(cam)
        body=1.8;cam.put(cam.p+0xb4,'f',body);base=cam.frame()
        old_yaw=cam.get(cam.state+0x10,'f')
        rows=[]
        for i in range(32):
            cam.bits=(7,) if i<4 else ()
            shot=cam.frame();world=cam.get(cam.state+0x10,'f')
            rows.append({'frame':i,'world_yaw':world,'drawn_yaw':shot['yaw'],'body_error':shortest(world,body),'epoch':cam.get(cam.b+0xb2ce30,'I'),'held':cam.get(cam.pad+0x18,'Q')})
        if layout==0:
            assert all(r['epoch']==0 for r in rows)
            assert rows[0]['held']&16
        else:
            assert rows[0]['epoch']==1 and all(r['epoch']==1 for r in rows)
            assert rows[0]['body_error']<shortest(old_yaw,body)-.01,(layout,old_yaw,rows[:2])
            assert rows[-1]['body_error']<.004,(layout,rows[-1])
            assert not rows[0]['held']&512
        cam.bits=(5,);cam.frame();ashley_pressed=cam.get(cam.pad+0x20,'Q')
        cam.frame();ashley_held=cam.get(cam.pad+0x18,'Q');ashley_repeat=cam.get(cam.pad+0x20,'Q')
        cam.bits=();cam.frame();ashley_release=cam.get(cam.pad+0x28,'Q')
        if layout:
            assert ashley_pressed&512 and ashley_held&512 and not ashley_repeat&512 and ashley_release&512
        else:
            assert (ashley_pressed|ashley_held|ashley_release)&512==0
        # The unchanged native consumer reads KEY_ASHLEY from PAD+21 bit 1,
        # checks actor/environment availability, and accepts eligible commands
        # at 31EDD0. Supply its allowed actor preconditions, retaining the real
        # pressed mask captured from the actual input edge calculation.
        cam.put(cam.pad+0x20,'Q',ashley_pressed)
        cam.put(cam.p+0x114,'I',0);cam.put(cam.p+0xabc,'f',0);cam.put(cam.p+0xac0,'f',0)
        cam.put(cam.g+0x509e,'B',0);cam.seed_registers();cam.recording=False
        cam.stop_pc=cam.b+0x1c1fff0;cam.u.reg_write(R.UC_ARM64_REG_LR,cam.stop_pc)
        cam.u.reg_write(R.UC_ARM64_REG_X0,cam.p)
        cam.u.emu_start(cam.b+0x31ed40,cam.stop_pc,count=300)
        accepted=cam.u.reg_read(R.UC_ARM64_REG_W0)
        assert accepted==int(layout!=0)
        assert cam.get(cam.p+0x114,'I')==(0xa00 if layout else 0)
        if layout:assert cam.get(cam.p+0x8d8,'Q')==cam.b+0x31ee00
        result.append({'layout':layout,'starting_yaw':old_yaw,'body_target':body,'frames':rows,
                       'r3_ashley_pressed':ashley_pressed,'r3_ashley_held':ashley_held,'r3_ashley_release':ashley_release,
                       'native_actor_command_31ed40_accepted':bool(accepted)})
    return result
def run():
    data=s.button_maps((1,3,5,7,9))
    source=(HERE/'route-r-buttons.S').read_text(encoding='utf-8')
    if ACTUAL:
        entry=s.m.S['r6_route_r_buttons'];queue_entry=s.m.S['r6_queue_rear']
        assert s.SHA((s.R6/'route-r-buttons.S').read_bytes())==s.SHA((HERE/'route-r-buttons.S').read_bytes())
    else:
        entry,queue_entry=ENTRY,QUEUE
        asm=f'.equ camera_r5_classify,{s.m.S["camera_r5_classify"]}\n.equ r6_queue_rear,{queue_entry}\n'
        asm+='\n'.join(l.split('//',1)[0] for l in source.splitlines())
        code=bytes(s.ks.asm(asm,addr=entry)[0])
    maps={(i,row['nn_bit']):row for i,k in enumerate(('0x48','0x60','0x78'))
          for row in data if row['layout']==k and row['style']==0}
    rows=[]
    for bases in ((0x7100000000,0x7140000000,0x7120000000,0x7102800000),
                  (0x7203400000,0x7251200000,0x7237000000,0x7201000000)):
        m=s.f['Model'](*bases)
        if not ACTUAL:
            m.u.mem_write(m.b+entry,code);m.u.mem_write(m.b+queue_entry,bytes.fromhex('c0035fd6'))
        m.u.ctl_flush_tb()
        que=[]
        def onqueue(u,pc,size,data):
            que.append((u.reg_read(R.UC_ARM64_REG_X0),u.reg_read(R.UC_ARM64_REG_X1)))
            assert m.get(m.ps,'I')==0
            if not ACTUAL:
                for i in (8,9,10,11):u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),0xab00+i)
        m.u.hook_add(UC_HOOK_CODE,onqueue,begin=m.b+queue_entry,end=m.b+queue_entry)
        for layout in range(3):
            chains={'idle_R':[(),(7,),(7,),(),(7,),()],
                    'R3':[(),(5,),(5,),(),(5,),()],
                    'both':[(),(7,5),(7,5),(5,),(),(7,5),()],
                    'ZR':[(),(9,),(9,),(7,9),(),(5,9),()],
                    'menu_held_across_close':[(),(5,),(5,),(5,),(),(5,),()],
                    'held_aim':[(),(7,),(7,),(),(5,),(5,),()],
                    'gated':[(),(7,),(),(5,),(),(7,5),()]}
            for label,chain in chains.items():
                prior_mask=prior_raw=0
                for frame,bits in enumerate(chain):
                    native=0;raw=0
                    for bit in bits:
                        native|=maps[(layout,bit)]['actions'];raw|=int(maps[(layout,bit)]['middle'],16)
                    menu=label=='menu_held_across_close' and frame in (1,2)
                    heldaim=label=='held_aim'
                    hard=label=='gated'
                    if heldaim:native|=16
                    m.state(move=6 if heldaim else 0,phase=1 if heldaim else 0,sub=1 if heldaim else 0,held=bool(native&16),cam=0x11 if heldaim else 0xa)
                    m.put(m.g+0x28,'B',2 if hard else 3);m.put(m.g+0x1a8,'I',(1<<31) if menu else 0)
                    m.put(m.save+0xb,'B',layout);m.put(m.pad+0x18,'Q',native);m.put(m.pad+0x10,'Q',prior_mask)
                    m.put(m.mid+0x10,'I',prior_raw);m.put(m.mid+0x14,'I',raw);m.put(m.ps,'I',0)
                    m.u.reg_write(R.UC_ARM64_REG_SP,m.stack);m.u.reg_write(R.UC_ARM64_REG_LR,m.stop)
                    m.bounded(s.m.S['crm_gate'],m.stop-m.b);gatedp=m.u.reg_read(R.UC_ARM64_REG_X0)
                    for i,v in ((17,0xc0ffee),(19,m.mid),(20,gatedp),(21,m.g),(24,m.pad),(28,native)):
                        m.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),v)
                    saved=[m.u.reg_read(getattr(R,f'UC_ARM64_REG_Q{i}')) for i in range(32)]
                    m.u.reg_write(R.UC_ARM64_REG_LR,m.stop);before=len(que);m.bounded(entry,m.stop-m.b)
                    assert m.u.reg_read(R.UC_ARM64_REG_X17)==0xc0ffee and m.u.reg_read(R.UC_ARM64_REG_SP)==m.stack
                    assert saved==[m.u.reg_read(getattr(R,f'UC_ARM64_REG_Q{i}')) for i in range(32)]
                    actual=m.u.reg_read(R.UC_ARM64_REG_X28);wanted=native
                    eligible=layout in (1,2) and not menu and not hard
                    if eligible and 7 in bits:wanted &=~512
                    if eligible and 5 in bits and (not prior_raw&0x4000 or prior_mask&512):wanted|=512
                    queue=eligible and not heldaim and 7 in bits and not prior_raw&0x20
                    assert actual==wanted and m.get(m.pad+0x18,'Q')==actual,(layout,label,frame,native,wanted,actual)
                    assert len(que)-before==int(queue),(layout,label,frame,que)
                    if queue:assert que[-1]==(m.p,m.g)
                    m.u.reg_write(R.UC_ARM64_REG_X8,actual);m.u.reg_write(R.UC_ARM64_REG_X9,prior_mask)
                    m.u.reg_write(R.UC_ARM64_REG_X24,m.pad);m.bounded(0x260aa0,0x260ad0)
                    assert m.get(m.pad+0x20,'Q')==actual & ~prior_mask and m.get(m.pad+0x28,'Q')==prior_mask & ~actual
                    rows.append(dict(base=hex(m.b),layout=layout,chain=label,frame=frame,physical=list(bits),native=native,
                                     final=actual,queue=bool(queue),pressed=m.get(m.pad+0x20,'Q'),released=m.get(m.pad+0x28,'Q')))
                    prior_raw,prior_mask=raw,actual
    out=dict(passed=True,manifest=s.m.SHA(s.m.MB),source_sha256=s.SHA((HERE/'route-r-buttons.S').read_bytes()),
             runner_sha256=s.SHA(Path(__file__).read_bytes()),frames=len(rows),physical_maps=data,cases=rows,
             limits=['R6 current actual gate and classifier, private key-route candidate. Queue stub records calls and owner/G arguments without executing camera orbit.','Native HID and default mapping replay, no physical console or GPU.'])
    if ACTUAL:
        out['input_to_camera']=camera_paths(maps)
        out['actual_package']={'manifest_sha256':s.m.SHA(s.m.MB),'patch_sha256':{k:s.m.SHA(v) for k,v in s.m.PATCH.items()},'islands_sha256':s.m.SHA(s.m.IB),'source_sha256':s.m.MAN['assembly_sha256']}
        out['script_sha256']=out['runner_sha256']
        out['limits'][0]='All four R6 IPS loaded; actual button routing and actual camera request queue execute, no private implementation bytes or queue stub injected.'
    (HERE/('r-route-actual-results.json' if ACTUAL else 'r-route-results.json')).write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
    print('PASS',len(rows),'R / R3 routing frames and',len(data),'native maps')
if __name__=='__main__':run()
