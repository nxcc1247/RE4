"""Measure the original settled draw grip in model space, not the holstered gun."""
from concurrent.futures import ProcessPoolExecutor
import json,math,struct
import hand10 as h
def sample(case):
    key,dt,pitch,yaw=case
    f,data=h.trace(key,'native',pitch=pitch,yaw=yaw,dt=dt,steps=26 if dt==.5 else 16)
    for row in data['frames']:
        if not row['fired_ray'] or not row['fired_ray']['hit']:continue
        live=row['fired_ray'];origin=live['start'];direction=h.difference(live['end'],origin)
        chest=next(k['joints']['chest'] for k in row['joint_publications'] if k['pc']=='2E87E0')
        # Free->held publishes body yaw from the same true camera ray.
        theta=f.val(f.p+0xb4,'f');co=math.cos(theta);si=math.sin(theta)
        def local(v):return [co*v[0]-si*v[2],v[1],si*v[0]+co*v[2]]
        return dict(key=key,dt=dt,pitch=pitch,yaw=yaw,first=row['tick'],chest=local(chest),
                    origin=local(origin),direction=local(direction),body=theta)
    raise AssertionError(case)
if __name__=='__main__':
    cases=[(key,dt,pitch,yaw) for key in('wep01','wep02','wep04','wep05','wep06')
           for dt,pitch,yaw in ((1.,0.,0.),(.5,0.,0.),(1.,.35,.3),(1.,-.25,-.2))]
    with ProcessPoolExecutor(max_workers=3)as pool:rows=list(pool.map(sample,cases))
    (h.HERE/'neutral-handgun-results.json').write_text(json.dumps(dict(r9_frozen=h.FROZEN,rows=rows),indent=2)+'\n')
    for row in rows:print(row['key'],row['dt'],row['pitch'],row['first'],[round(v,1)for v in row['origin']],flush=True)
