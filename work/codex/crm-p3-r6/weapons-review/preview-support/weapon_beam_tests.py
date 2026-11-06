"""Cross-check gun-specific first-visible pose templates against new native runs."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import hashlib
import json
import math
import struct
import sys

sys.dont_write_bytecode = True
from weapon_beam import GUNS,HERE,PREVIEW,compare,run


def prediction(hand, mount, marker, yaw, pos, wall):
    local_start=compare.vector(hand, compare.vector(mount, marker, True), True)
    local_dir=compare.vector(hand, compare.vector(mount, (-50000.,0,0), False), False)
    s,c=math.sin(yaw),math.cos(yaw)
    rotate=lambda p:(c*p[0]+s*p[2],p[1],-s*p[0]+c*p[2])
    start=tuple(x+y for x,y in zip(rotate(local_start),pos))
    direction=rotate(local_dir)
    param=(wall-start[2])/direction[2]
    return tuple(x+param*y for x,y in zip(start,direction))


def worker(spec):
    key,model,dt,arc,frame,wall,yaw,pos=spec
    result=run(key,model,dt,arc,frame,wall,yaw,pos)
    result['initial_frame']=frame
    return result


def main():
    cases=[]
    for k,info in GUNS.items():
        idle,walk=info['idle'],info['walk']
        for dt in (1.,.5,.625,.75):
            cases.append((k,0,dt,idle,0.,5000.,0.,(0.,0.,0.)))
        for dt in (1.,.5):
            cases.extend([(k,0,dt,idle,17.,920.,0.,(0.,0.,0.)),
                          (k,0,dt,walk,7.,11200.,.35,(200.,50.,-70.)),
                          (k,0,dt,idle,6.,3400.,-.4,(-160.,80.,60.))])
            for model in info['models'][1:]:
                cases.append((k,model,dt,idle,10.,4800.,0.,(0.,0.,0.)))
    with ProcessPoolExecutor(max_workers=3) as pool:
        rows=list(pool.map(worker,cases))
    templates={}
    for r in rows:
        if r['model']==0 and r['initial_frame']==0 and r['yaw']==0:
            assert r['first'] is not None,(r['weapon'],r['dt'])
            templates[(r['weapon'],r['dt'])]=r['first']
    h=compare.hud.Fixture()
    reports=[]
    for r in rows:
        proj=h.project
        weapon,dt,yaw,pos=r['weapon'],r['dt'],r['yaw'],r['pos']
        si,co=math.sin(yaw),math.cos(yaw)
        h.camera(eye=(pos[0]-si*2400,pos[1]+1750,pos[2]-co*2400),yaw=math.pi-yaw,pitch=-.08)
        f=r['first']
        if f is None:
            reports.append(dict(weapon=weapon,model=r['model'],item=r['item'],dt=dt,frame=r['initial_frame'],start=r['start'],yaw=yaw,wall=r['floor_wall'],first_tick=None,first_error_px=None,first_to_later_px=None))
            continue
        assert set(['0x2e8750','0x2e8ef0','0x2e89f0','0x1d1980','0x3183f0']) <= set(r['native_boundaries'])
        assert f['marker_bone']==0 and math.isclose(f['point'][2],r['floor_wall'],abs_tol=.005)
        expected = prediction(templates[(weapon,dt)]['hand'],f['mount'],f['marker'],yaw,pos,r['floor_wall'])
        actual=f['point']
        screen=proj(expected)[1];true=proj(actual)[1];later=proj(r['later']['point'])[1]
        reports.append(dict(weapon=weapon,model=r['model'],item=r['item'],dt=dt,frame=r['initial_frame'],start=r['start'],yaw=yaw,wall=r['floor_wall'],
            first_tick=f['tick'],first_state=f['state'],first_frame=f['frame'],later_tick=r['later']['tick'],
            first_error_world=math.dist(expected,actual),first_error_px=math.dist(screen[:2],true[:2]),
            first_to_later_px=math.dist(true[:2],later[:2]),start_point=actual,screen_point=true[:2]))
    for row in reports:
        print(row['weapon'],row['model'],row['dt'],row['frame'],row['yaw'],row['first_error_px'] if row['first_error_px'] is None else round(row['first_error_px'],3),flush=True)
    out=dict(hardware_verified=False,source_sha256={n:hashlib.sha256((HERE/n).read_bytes()).hexdigest()for n in ('weapon_beam.py','weapon_beam_tests.py')},
             templates=[dict(weapon=k,dt=dt,hand_words=struct.unpack('<12I',struct.pack('<12f',*row['hand'])),marker_bone=row['marker_bone'],marker=row['marker'],tick=row['tick'],frame=row['frame'])for (k,dt),row in templates.items()],
             reports=reports,runs=rows,
             limits=['Original weapon-specific models, bind, native ready, gun task and visible laser on analytic static walls. No hardware or dynamic actor/room proof.',
                     'All runs use quiet controls, eligible PL00, a level, upright neutral aim. A model/pose/timing must pass its own world and projection comparisons to support a preview.'])
    (HERE/'weapon-beam-results.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':main()
