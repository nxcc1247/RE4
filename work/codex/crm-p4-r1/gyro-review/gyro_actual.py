"""Run the six-axis/weapon/camera release regression. No assembly in actual mode."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import hashlib
import json
import math
from pathlib import Path
import sys
sys.dont_write_bytecode=True

from gyro_case import one
from gyro_pipeline import HERE,R9,WORK,release,sha
from sixaxis_cases import check

GUNS=('wep01','wep07','wep11')
LONG=('rest','one_pulse','tiny_pulse')
PAIRS=[('wep01',k,1.,38 if k in LONG else 12) for k in ('rest','moving_before','on_press','one_pulse','tiny_pulse','after_beam','tiny','below','yaw','pitch','switch','room','inactive','switch_same_serial','same_poll')]
PAIRS.extend((key,kind,1.,38 if kind in LONG else 19) for key in GUNS[1:] for kind in ('rest','on_press','one_pulse','tiny_pulse','tiny'))
PAIRS.extend(('wep01',k,.5,19) for k in ('rest','on_press','tiny'))

def execute(version,spec):
    key,kind,dt,n=spec
    return one(version,kind,key,dt,n)

def first(case,field):return next(row for row in case['rows'] if row[field] is not None)
def screen_delta(row,empty):
    return [math.remainder(row['screen']['yaw']-empty['screen']['yaw'],2*math.pi),row['screen']['pitch']-empty['screen']['pitch']]

def ray_error(start,end,target):
    a=[x-y for x,y in zip(end,start)];b=[x-y for x,y in zip(target,start)]
    assert math.hypot(*a)>1. and math.hypot(*b)>1.
    cross=(a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]);dot=sum(x*y for x,y in zip(a,b))
    return math.degrees(math.atan2(math.hypot(*cross),dot))

def settled_trace(case):
    rows=case['rows'];first_hit=first(case,'first_or_later_contact')['tick']
    target=case['initial_selected'] if case['kind']=='rest' or not rows[0]['early']['owned'] else rows[0]['early']['target']
    traces=[]
    for row in rows[first_hit-1:]:
        if row['first_or_later_contact'] is None:continue
        physical=row['physical_ray'];model=row['model_bore']
        traces.append(dict(tick=row['tick'],phase=row['phase'],
            cast_error_degrees=ray_error(physical['start'],row['first_or_later_contact'],target),
            model_error_degrees=ray_error(model[0],model[1],target),
            target_motion=math.dist(row['early']['target'],target) if row['early']['owned'] else None))
    assert len(traces)>=19 and traces[-1]['tick']-first_hit>=18
    return traces

def evaluate(cases,version):
    by={(r['key'],r['kind'],r['dt']):r for r in cases};summary=[]
    for case in cases:
        key=case['key'];kind=case['kind'];dt=case['dt'];rows=case['rows']
        empty=by[key,'rest',dt]['rows'];assert len(rows)<=len(empty)
        first_ready=first(case,'ready_applied')['tick'];hit=first(case,'first_or_later_contact');n=hit['tick']
        for row in rows:
            assert all(math.isfinite(float(x)) for x in (row['screen']['pitch'],row['screen']['yaw'],row['control_pitch'],row['local_yaw']))
            if row['ready_applied'] is not None:
                assert max(abs(a-b) for a,b in zip(row['ready_applied'],row['raw']['yaw_pitch']))<5e-7
        screen=[screen_delta(row,z) for row,z in zip(rows,empty)]
        line_error=None;optical_error=None;handoff_error=None;hold_trace=None
        if version=='r9' and kind in ('moving_before','on_press','tiny','yaw','pitch'):
            assert all(abs(r['local_yaw']-z['local_yaw'])<2e-6 and abs(r['control_pitch']-z['control_pitch'])<2e-6 for r,z in zip(rows[:first_ready-1],empty)),(key,kind,first_ready)
        if kind in ('rest','inactive','below'):
            assert all(max(abs(x) for x in q['raw']['yaw_pitch'])==0 for q in rows)
            assert all(max(abs(v) for v in pair)<3e-6 for pair in screen),(key,kind,screen)
        if kind=='after_beam':
            assert all(max(abs(v) for v in pair)<3e-6 for pair in screen[:7])
            assert abs(rows[7]['control_pitch']-empty[7]['control_pitch'])>1e-4
        if kind=='room':
            assert rows[2]['held_session_owner'] and not any(r['held_session_owner'] for r in rows[3:]),(key,kind)
            if version=='p4r1':assert all(r['early']['ticket']==0 for r in rows[3:]),'native room commit did not clear new ticket'
        if version!='r9' and kind in ('moving_before','on_press','one_pulse','tiny_pulse','tiny','yaw','pitch','switch','switch_same_serial','same_poll'):
            assert rows[0]['early']['sample']==rows[0]['raw']['request_seq'] and rows[0]['early']['owned']
            assert max(abs(v) for v in screen[0])>1e-5,(key,kind,screen[0])
            if kind in ('one_pulse','tiny_pulse'):
                assert all(r['early']['sample']==3 and not any(r['raw']['yaw_pitch']) for r in rows[1:6])
                assert all(r['early']['target']==rows[0]['early']['target'] for r in rows[1:6])
            if kind=='switch':
                assert not any(any(r['raw']['yaw_pitch']) for r in rows[2:5]);assert all(r['early']['target']==rows[1]['early']['target'] for r in rows[2:5])
                assert rows[5]['raw']['id_style']==(32,2) and rows[5]['raw']['yaw_pitch'][0]<0
            if kind=='switch_same_serial':
                assert rows[0]['raw']['last_seq']==rows[2]['raw']['last_seq']==3
                assert rows[1]['raw']['yaw_pitch']==(0.,0.) or rows[1]['raw']['yaw_pitch']==[0.,0.]
                assert rows[2]['early']['used_epoch']==rows[2]['aim_epoch'],('new controller serial reused',rows[2])
                assert math.dist(rows[1]['early']['target'],rows[2]['early']['target'])>1.
            if kind=='same_poll':
                uninterrupted=by[key,'on_press',dt]['rows']
                assert all(math.dist(r['early']['target'],q['early']['target'])<.01 for r,q in zip(rows[:5],uninterrupted[:5]))
            if kind!='switch':
                line_error=math.dist(hit['first_or_later_contact'],hit['early']['target'])
                assert line_error<.2,(key,kind,n,line_error,hit['early'])
            errors=[]
            for r in rows:
                if not r['early']['owned'] or r['screen']['mode']!=2:continue
                camera=r['screen'];dx,dy,dz=[a-b for a,b in zip(r['early']['target'],camera['eye'])]
                err=[math.remainder(camera['yaw']-math.atan2(dx,dz),2*math.pi),camera['pitch']-math.atan2(dy,math.hypot(dx,dz))]
                errors.append(max(abs(a) for a in err))
            optical_error=max(errors);assert optical_error<.00005,(key,kind,n,optical_error)
            rel=[]
            for prev,r in zip(rows[n-1:],rows[n:]):
                a=prev['screen'];b=r['screen']
                if b['mode']!=3:continue
                rel.extend(abs(math.remainder((b[k]-a[k])-(b['native_'+k]-a['native_'+k]),2*math.pi)) for k in ('yaw','pitch'))
            if rel:
                handoff_error=max(rel);assert handoff_error<.0001,(key,kind,n,handoff_error)
            # The first native ready sample must not be applied twice. Pistol
            # raise has a direct per-frame proof from the actual localYaw in
            # addition to the native scalar before/after instruction taps.
            if key=='wep01' and kind in ('on_press','moving_before','yaw','one_pulse','tiny_pulse','tiny','same_poll','switch_same_serial'):
                total=sum(r['raw']['yaw_pitch'][0] for r in rows[:n])
                neutral_sway=empty[n-1]['local_yaw'] if not any(hit['raw']['yaw_pitch']) else 0.
                assert abs(hit['local_yaw']-neutral_sway-total)<3e-5,(key,kind,hit['local_yaw'],total)
            if key=='wep01' and kind in ('on_press','moving_before','pitch','one_pulse','tiny_pulse','tiny','switch_same_serial','same_poll'):
                pitch=sum(r['raw']['yaw_pitch'][1] for r in rows[:n])
                if not any(hit['raw']['yaw_pitch']):
                    # No fresh manual input: the native idle path retains the
                    # stored normalized pitch but does not write control+28.
                    for r,z in zip(rows[n-1:n+2],empty[n-1:n+2]):
                        diff=r['native_callers'][0]['normalized'][1]-z['native_callers'][0]['normalized'][1]
                        assert abs(diff-pitch)<3e-5,(key,kind,diff,pitch)
                else:assert abs(hit['control_pitch']-empty[n-1]['control_pitch']-pitch*math.pi/2)<3e-5,(key,kind,hit['control_pitch'],pitch)
            if key=='wep07' and kind in ('on_press','tiny'):
                for r,z in zip(rows[first_ready-1:n+2],empty[first_ready-1:n+2]):
                    expected=sum(x['raw']['yaw_pitch'][1] for x in rows[:r['tick']])*math.pi/2
                    assert abs(r['control_pitch']-z['control_pitch']-expected)<3e-5,('shotgun raise double-count',kind,r['tick'],r['control_pitch'],expected)
            if key in ('wep07','wep11') and kind in ('one_pulse','tiny_pulse'):
                pulse=rows[0]['raw']['yaw_pitch'][1]
                for r,z in zip(rows[first_ready-1:n+2],empty[first_ready-1:n+2]):
                    diff=r['native_callers'][0]['normalized'][1]-z['native_callers'][0]['normalized'][1]
                    assert abs(diff-pulse)<3e-5,(key,'single early pitch was lost',r['tick'],diff,pulse)
        if kind in LONG and dt==1.:
            hold_trace=settled_trace(case)
            if kind!='rest' and version!='r9':
                assert all(not any(row['raw']['yaw_pitch']) for row in rows[1:])
                assert all((r['target_motion'] or 0.)<.05 for r in hold_trace)
                neutral_trace=settled_trace(by[key,'rest',dt]);neutral={r['tick']:r for r in neutral_trace}
                for r in hold_trace:
                    z=neutral[r['tick']]
                    for metric in ('cast_error_degrees','model_error_degrees'):
                        # The original ready clip includes natural idle sway.
                        # Grant the matched neutral scene the same tolerance.
                        limit=max(1.,z[metric]+.4)
                        assert r[metric]<limit,('stationary beam drift',key,kind,r['tick'],metric,r[metric],z[metric],limit)
        summary.append(dict(gun=key,case=kind,dt=dt,first_native_consumer=first_ready,first_beam=n,
            frame1_input=rows[0]['raw']['yaw_pitch'],frame1_camera_yaw_pitch_difference=screen[0],
            first_beam_early_point_error=line_error,early_optical_error_rad=optical_error,post_beam_native_delta_error_rad=handoff_error,first_native_delta=rows[first_ready-1]['ready_applied'],
            frame_differences=screen,first_beam_world=hit['first_or_later_contact'],stationary_beam=hold_trace))
    return summary

def main():
    p=argparse.ArgumentParser();p.add_argument('--version',required=True,choices=('r9','p4r1','probe'));p.add_argument('--jobs',type=int,default=3);p.add_argument('--output');p.add_argument('--quick',action='store_true');p.add_argument('--manifest');p.add_argument('--rerate',help='Evaluate a previous trace without re-running instruction emulation')
    ns=p.parse_args();work=WORK if ns.version=='p4r1' else R9;pkg=release(work);cur=pkg.meta
    if ns.manifest:assert cur['manifest_sha256']==ns.manifest
    specs=PAIRS if not ns.quick else PAIRS[:3]
    output=(HERE/(ns.output or f'gyro-{ns.version}-actual-results.json')).resolve();assert output.parent==HERE
    if ns.rerate:
        prev=(HERE/ns.rerate).resolve();assert prev.parent==HERE
        saved=json.loads(prev.read_bytes());assert saved['actual_package']==cur;cases=saved['scenes'];samplechecks=saved['producer_cases']
        # JSON has no tuples; the style data has exactly two unsigned integers.
        for scene in cases:
            for row in scene['rows']:row['raw']['id_style']=tuple(row['raw']['id_style'])
    else:
        with ProcessPoolExecutor(max_workers=ns.jobs) as pool:cases=list(pool.map(partial(execute,ns.version),specs))
        samplechecks=check(work)
    assert all(c['actual_package']==cur for c in cases);pkg.assert_unchanged()
    data=dict(actual_ips=ns.version!='probe',version=ns.version,passed=False,actual_package=cur,producer_cases=samplechecks,script_sha256=sha(HERE/'gyro_actual.py'),
        abi='Every IPC callback clobbers x0-17 and volatile SIMD; every main poll preserved X18..X29, D8..D15, stack and returned the real pad result.',
        source_hashes={name:sha(HERE/name)for name in ('gyro_pipeline.py','gyro_case.py','gyro_paired.py','sixaxis_cases.py','gyro_actual.py','producer.py')},
        original_flat_hashes={row['name']:row['source_flat_sha256'] for row in pkg.manifest['modules']},
        island_map_sha256=sha(work/'r4-islands.json'),boundaries=['Five NN controller functions supply recorded-format state as controlled input; real gyro polls, SDK filtering, SUB, collision cast, laser, animated PL00 and Chase final matrix run.',
        'The ordinary pad input is neutral. Room geometry is one infinite plane at z=4000. The two relocated images exchange only observed actor outputs/tickets. Neither output angles nor expected ray is fed back.',
        'No physical Switch, display latency or real human motion was measured.'],scenes=cases)
    output.write_text(json.dumps(data,separators=(',',':'))+'\n',encoding='utf-8')
    data['summary']=evaluate(cases,ns.version);data['passed']=True
    output.write_text(json.dumps(data,separators=(',',':'))+'\n',encoding='utf-8');print('PASS',len(cases),'scenes,',len(samplechecks),'ABI/sample cases',cur['manifest_sha256'],sha(output),flush=True)

if __name__=='__main__':main()
