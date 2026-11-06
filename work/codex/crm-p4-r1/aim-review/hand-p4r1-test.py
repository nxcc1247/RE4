"""Matched-input native, installed R9 and P4R1 upper-body trajectories."""
from pathlib import Path
import json,math,sys
import hand10 as h
from serial_cases import run_cases
NEW='p4r1' if '--actual' in sys.argv else 'candidate'
CASES=[('wep01',.25,1.),('wep02',-.22,1.),('wep04',.32,1.),('wep05',.25,1.),
       ('wep06',-.25,1.),('wep01',-.25,.5),('wep04',.05,.75),
       ('wep07',.10,1.),('wep11',.08,1.)]
JOINTS=('right_hand','left_hand','right_elbow','left_elbow')

def run(arg):
    key,pitch,dt,version=arg
    n=math.ceil(29/dt)
    f,data=h.trace(key,version,pitch=pitch,dt=dt,steps=n,wall=4300. if key not in ('wep07','wep11') else 1500.)
    rows=data['frames'];hit=next(r for r in rows if r['contact'] is not None)
    release=next(r['tick']for r in rows if r['state'][2:]==[1,0] or r['state'][2:]==[1,1])
    sample=dict(version=version,actual_manifest=h.official10().meta['manifest_sha256'] if version=='p4r1' else h.FROZEN,
                seed=f.val(h.S0+0x3c,'f'),initial=data['initial'],first=hit['tick'],clip=release,
                first_physical_error=math.dist(hit['contact'],data['target']),
                freeze=h.FROZEN,rows=[])
    for r in rows:
        sample['rows'].append(dict(frame=r['tick'],state=r['state'],motion=r['tf'],phase=r['phase'],
                                   joints=r['joints'],gun_start=r['final']['ray'][0],
                                   true_beam_start=r['fired_ray']['start'] if r['fired_ray']else None,
                                   physical=r['contact'],published=r['joint_publications']))
    return sample

def vecvel(s,key):
    pos=[s['initial'][key]]+[r['joints'][key] for r in s['rows']]
    v=[h.difference(b,a)for a,b in zip(pos,pos[1:])]
    accel=[(0.,0.,0.)]+[h.difference(b,a)for a,b in zip(v,v[1:])]
    return v,accel

def metrics(group,joint):
    native,old,new=group
    vs=[vecvel(s,joint)for s in group]
    first=old['first'];clip=old['clip']
    early=range(1,first) # after the initial no-motion sample through first real beam
    late=range(max(0,clip-2),min(len(vs[0][0]),clip+5))
    rows=[]
    for idx,(velocity,acceleration) in enumerate(vs):
        mean_excess=sum(math.dist(acceleration[i],vs[0][1][i])for i in early)/len(early)
        late_v=max(math.hypot(*velocity[i])for i in late)
        late_a=max(math.hypot(*acceleration[i])for i in late)
        large_turns=[]
        for i in early:
            prev,curr=velocity[i-1],velocity[i]
            if min(math.hypot(*prev),math.hypot(*curr))>5 and sum(x*y for x,y in zip(prev,curr))<0:
                large_turns.append(i+1)
        rows.append(dict(version=group[idx]['version'],mean_extra_early_acceleration=mean_excess,
                         peak_late_speed=late_v,peak_late_acceleration=late_a,
                         early_reversal_frames=large_turns))
    return rows

def main():
    pkg=h.official10() if NEW=='p4r1' else None
    fixture_hash=h.sha(h.HERE/'hand10.py');script_hash=h.sha(__file__);source_hash=h.sha(h.HERE/'aim-r8-main.S')
    args=[(k,p,d,v)for k,p,d in CASES for v in ('native','r9',NEW)]
    serial_hash=h.sha(h.HERE/'serial_cases.py')
    r=run_cases(run,args)
    result=[]
    for i,(key,pitch,dt) in enumerate(CASES):
        group=r[i*3:i*3+3]
        assert group[2]['first']==group[1]['first'] and group[2]['first_physical_error']<.15
        measured={j:metrics(group,j)for j in JOINTS}
        if key in ('wep07','wep11'):
            for j in JOINTS:
                assert all(math.dist(a['joints'][j],b['joints'][j])<.003 for a,b in zip(group[1]['rows'],group[2]['rows'])),(key,j)
        else:
            early_old=sum(v[1]['mean_extra_early_acceleration']for v in measured.values())
            early_new=sum(v[2]['mean_extra_early_acceleration']for v in measured.values())
            late_old=sum(v[1]['peak_late_acceleration'] for v in measured.values())
            late_new=sum(v[2]['peak_late_acceleration'] for v in measured.values())
            print(key,dt,'extra early acceleration',round(early_old,1),'->',round(early_new,1),
                  'late peak sum',round(late_old,1),'->',round(late_new,1),flush=True)
            assert early_new<early_old and late_new<late_old,(key,dt,measured)
        result.append(dict(weapon=key,pitch=pitch,dt=dt,joint_metrics=measured,cases=group))
    h.PUBLISHED.assert_unchanged()
    assert fixture_hash==h.sha(h.HERE/'hand10.py') and script_hash==h.sha(__file__) and source_hash==h.sha(h.HERE/'aim-r8-main.S')
    if pkg:assert all(g['actual_manifest']==pkg.meta['manifest_sha256'] for g in r if g['version']==NEW)
    if pkg:pkg.assert_unchanged();assert h.sha(h.HERE/'aim-r8-main.S')==h.sha(h.R10/'aim-r8-main.S')
    assert serial_hash==h.sha(h.HERE/'serial_cases.py')
    doc=dict(passed=True,actual_ips=bool(pkg),actual_package=pkg.meta if pkg else None,source_sha256=h.sha(h.HERE/'aim-r8-main.S'),
             serial_helper_sha256=serial_hash,
             script_sha256=h.sha(__file__),fixture_sha256=h.sha(h.HERE/'hand10.py'),baseline_package=h.PUBLISHED.meta,rows=result)
    (h.HERE/('hand-actual-results.json'if pkg else'hand-candidate-results.json')).write_text(json.dumps(doc,separators=(',',':'))+'\n',encoding='utf-8')

if __name__=='__main__':main()
