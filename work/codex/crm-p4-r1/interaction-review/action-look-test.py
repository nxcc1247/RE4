"""Compare retail controller publication and resumption in installed R9 and P4R1.

The action producer's native interface is supplied with a moving world pose.
11F30/19B20, collision, the two filters, FDF8 display, and normal stick/return
code execute from each version's four IPS. An override on the final action
frame makes pre-filter guesses observably wrong.
"""
import argparse
import hashlib
import json
import math
import runpy
import struct
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
R9 = WORK.parent / 'crm-p3-r9'
PROJECT = WORK.parents[2]
sha = lambda data: hashlib.sha256(data).hexdigest()
camera = runpy.run_path(str(WORK.parent/'crm-p3-r7/camera-review/aim-release-proof.py'))

def fixture(code):
    path = code/'transition-r6-actual-test.py'
    src = path.read_text(encoding='utf-8').split('\ndef run():')[0]
    t = types.ModuleType('action_camera')
    t.__file__ = str(path)
    exec(compile(src,str(path),'exec'),t.__dict__)
    parent = camera['scene_type'](t)
    class Scene(parent):
        event = 0
        suppressed = False
        def memory_write(self,u,access,address,size,value,data):
            if self.g+0x5020<=address and address+size<=self.g+0x5024:
                return
            return super().memory_write(u,access,address,size,value,data)
        def input(self,*args,**kwargs):
            if self.event:
                self.put(self.g+0x5090,'I',0x100|self.event)
            if not self.suppressed:
                return super().input(*args,**kwargs)
            # Replay the game's explicit suppression immediately before the
            # final MID producer. The physical descriptor is still current.
            at=self.b+0x260a9c
            def suppress(u,pc,size,ctx):
                mid=u.reg_read(t.R.UC_ARM64_REG_X19)
                self.put(mid+8,'H',0)
                self.put(self.b+0xb2ccc4,'I',3)
            hook=self.u.hook_add(t.t.UC_HOOK_CODE,suppress,begin=at,end=at)
            try:return super().input(*args,**kwargs)
            finally:self.u.hook_del(hook)
    return Scene,t

def ang(a,b):
    return math.degrees(camera['wrap'](a-b))

def point(yaw,pitch,i):
    eye=(110.+3*i,1580.+2*i,-930.+2*i)
    c=math.cos(pitch)
    vec=(c*math.sin(yaw), math.sin(pitch), c*math.cos(yaw))
    return (*eye,*(v+1500*d for v,d in zip(eye,vec)),0.,48.)

def run_case(Scene,kind,stick,exit_stick,base,commit=False,suppressed=False,manual_pose=True):
    s=Scene(base=base,rtld_base=base-0x1000000)
    s.put(s.g+0x5028,'h',900)
    for i in range(14):
        stand=s.draw(0,right=(31,-12) if 2<=i<=7 else (0,0))
    state,flags,mode={'reaction':(1,0,17),'reaction2':(2,0,10),
                      'melee_callback':(3,0,17),'door':(0,0x1000,10)}[kind]
    s.event=flags
    s.suppressed=suppressed
    for i in range(8):
        # Native actions can set the player's yaw as the reaction/attack turns.
        s.put(s.p+0xb4,'f',.25+.13*i)
        pose=point(stand['y']-.22-.095*i,stand['p']+.05+.028*i,i)
        p=s.draw(state,mode=mode,right=stick if i in (2,3,4,5) else (0,0),
                 shoulder=pose if mode==17 else None,override=pose if manual_pose else None)
    if manual_pose:assert max(abs(p['point'][j]-pose[j]) for j in range(8))<.001
    active=s.get(s.b+0xb2cfb0,'Q')==s.p
    if commit:
        s.seed_registers()
        s.u.reg_write(camera_regs.UC_ARM64_REG_X8,s.g)
        s.put(s.g+0x30,'H',0x101);s.put(s.g+0x32,'B',0)
        s.execute(0x4e8b04,0x4e8b20)
        assert s.get(s.b+0xb2cfb0,'Q')==0
    s.event=0
    s.suppressed=False
    seq=[s.draw(0,right=exit_stick if i<8 else (0,0)) for i in range(21)]
    before=p['point']; now=seq[0]
    return dict(kind=kind,base=hex(base),stick=stick,exit=exit_stick,room_commit=commit,
                suppressed=suppressed,display_override=manual_pose,
                armed=active,first_yaw=ang(now['y'],p['y']),first_pitch=ang(now['p'],p['p']),
                first_eye=math.dist(before[:3],now['point'][:3]),
                first_fov=now['point'][7]-before[7],
                settled=not (seq[-1]['flags'] & 0x110), first_flags=now['flags'],
                ticks=[(round(ang(r['y'],p['y']),4),round(ang(r['p'],p['p']),4)) for r in seq],
                controller_collision_calls=s.native_camera_hits.count(0x18990))

def run(args):
    global camera_regs
    results={}
    package={}
    for key,code in [('R9',R9),('P4R1',WORK)]:
        if args.only and args.only!=key:continue
        Scene,t=fixture(code)
        camera_regs=t.R
        package[key]=dict(manifest_sha256=sha(t.MB),patch_sha256={k:sha(v) for k,v in t.PATCH.items()})
        rows=[]
        for k in ['reaction','reaction2','melee_callback','door']:
            for inp,out in [((55,-18),(0,0)),((-56,21),(-35,13)),((0,0),(0,0))]:
                rows.append(run_case(Scene,k,inp,out,0x7100000000))
        rows.append(run_case(Scene,'melee_callback',(50,30),(0,0),0x100000000,True))
        rows.append(run_case(Scene,'reaction',(-49,22),(-35,13),0x100000000))
        rows.append(run_case(Scene,'melee_callback',(-49,22),(0,0),0x100000000,suppressed=True))
        rows.append(run_case(Scene,'reaction',(55,-18),(0,0),0x7100000000,manual_pose=False))
        for r in rows:
            print(key,r['kind'],r['stick'],r['exit'],r['armed'],tuple(round(r[i],3) for i in ('first_yaw','first_pitch','first_eye','first_fov')),hex(r['first_flags']),flush=True)
        results[key]=rows
    if not args.only:
        old,new=results['R9'],results['P4R1']
        for a,b in zip(old,new):
            assert b['settled'] and b['controller_collision_calls']>0,b
            if b['room_commit'] or b['stick']==(0,0):
                assert not b['first_flags']&0x100,b
                assert abs(a['first_yaw']-b['first_yaw'])<0.001,b
            else:
                assert b['armed'] and b['first_flags']&0x100,b
                if b['display_override']:assert abs(a['first_yaw'])+abs(a['first_pitch'])>10,a
                assert abs(b['first_yaw'])<5 and abs(b['first_pitch'])<3 and b['first_eye']<180,b
                assert abs(b['first_fov'])<1,b
                if b['exit']!=(0,0):assert b['ticks'][7][0]>b['ticks'][0][0]+1,b
        obj=dict(passed=True,actual_package=package['P4R1'],baseline=package['R9'],
                 script_sha256=sha(Path(__file__).read_bytes()),cases=results,
                 limits=['The action poses and room-query geometry are fixture inputs. The retail dispatcher, collision and display execute. Physical kicks, hits, and doors still require an in-game check.'])
        (HERE/'action-look-results.json').write_text(json.dumps(obj,indent=2)+'\n',encoding='utf-8')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--only',choices=['R9','P4R1']);run(p.parse_args())
