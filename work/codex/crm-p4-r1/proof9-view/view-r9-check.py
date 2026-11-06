"""Frame-level R8 vs combined candidate / four-IPS R9 shoulder and bore check."""
from pathlib import Path
import argparse
import hashlib
import json
import math
import runpy
import struct
import sys

HERE=Path(__file__).resolve().parent
w=runpy.run_path(str(HERE/'paired-view.py'))
R9=HERE.parent
sha=lambda data:hashlib.sha256(data).hexdigest()
C=(256.,224.)

def metrics(frames):
    shots=[r for r in frames if r['pixels']['emitted_dot'] is not None and r['wall_hit'] is not None]
    assert shots,'real effect missing'
    def size(pair):return math.dist(pair,C) if pair else None
    def mismatch(row):
        pq=row['pixels']
        return math.dist(pq['emitted_dot'],pq['render_hit']) if pq['render_hit'] else None
    hit=shots[0]
    sample=[r for r in shots[:28] if r['pixels']['render_hit'] is not None]
    return dict(first_tick=hit['frame'],first_aim_mode=hit['view_mode'],first_dot=hit['pixels']['emitted_dot'],
                first_dot_to_center=size(hit['pixels']['emitted_dot']),first_picked_to_center=size(hit['pixels']['picked']),
                first_bore_mismatch=mismatch(hit),max_visible_bore_mismatch=max(mismatch(r) for r in sample),
                last_picked_to_center=size(shots[-1]['pixels']['picked']),
                through_first_target=max(size(r['pixels']['picked']) for r in frames[:hit['frame']]),
                peak_dot_move=max(math.dist(p['pixels']['emitted_dot'],n['pixels']['emitted_dot']) for p,n in zip(shots,shots[1:])),
                peak_dot_to_center=max(size(r['pixels']['emitted_dot']) for r in shots[:28]),
                first_fx_pc=hit['fx'][0][2],count_actual_fx=len(shots),
                max_world_muzzle_mismatch=max(r['rendered_bore_error'] for r in shots),
                model_hand_side=hit['pixels']['hand'],model_muzzle=hit['pixels']['muzzle'])

def gesture(which,at,axis):
    def sample(k,f,s):
        if k!=at:return (0,0)
        if which=='right':return axis
        if which in ('gyro','inactive gyro','unpublished gyro'):
            # Renderer consumes the latest published gyro output. Native SDK
            # HID producer coverage belongs to the separate controller tests.
            pc=s.b+0x12078
            hooks={}
            def publish(u,a,n,d):
                u.hook_del(hooks['publish'])
                prior=[(s.b+off,bytes(u.mem_read(s.b+off,size)))
                       for off,size in ((0xb2c794,4),(0xb2c780,4),(0xb2c798,8))]
                def restore(ucu,pc,size,ctx):
                    ucu.hook_del(hooks['restore'])
                    for address,data in prior:ucu.mem_write(address,data)
                hooks['restore']=u.hook_add(w['UC_HOOK_CODE'],restore,begin=s.b+0x19f60,end=s.b+0x19f60)
                s.put(s.b+0xb2c794,'I',int(which!='inactive gyro'))
                s.put(s.b+0xb2c798,'Q',0 if which=='unpublished gyro' else k+1)
                s.put(s.b+0xb2c780,'f',axis[0])
            hooks['publish']=s.u.hook_add(w['UC_HOOK_CODE'],publish,begin=pc,end=pc)
        return (0,0)
    return sample

def fixture_hashes():
    work=R9.parent
    paths=['crm-p3-r8/view-entry-test.py','crm-p3-r8/aim-review/aim-r8-test.py',
           'crm-p3-r8/aim-review/first-pitch-probe.py','crm-p3-r8/release-loader.py',
           'crm-p3-r7/camera-review/real-release-cases.py','crm-p3-r7/camera-review/aim-release-proof.py',
           'crm-p3-r6/transition-r6-actual-test.py','crm-p3-r6/preview-review/preview-r6-resource-probe.py',
           'crm-p3-r6/weapons-review/preview-support/weapon_beam.py','crm-p3-r4/hud-r4-native-test.py',
           'crm-p4-r1/release-loader.py']
    return {p:sha((work/p).read_bytes()) for p in paths}

def check_view_scene(task):
    name,key,wall,vert,horiz,dt,version,pose=task
    rows=w['run'](version,key,wall,vert,dt,40 if dt>=1 else 65,actor=pose,horizontal=horiz)
    m=metrics(rows)
    print(name,version,'first dot',m['first_dot'],'visible bore',m['first_bore_mismatch'],flush=True)
    return name,version,{'metrics':m,'frames':rows}

def run():
    ap=argparse.ArgumentParser()
    ap.add_argument('--actual',action='store_true');ap.add_argument('--expect',default='')
    ap.add_argument('--quick',action='store_true')
    args=ap.parse_args()
    if args.actual:
        release=runpy.run_path(str(R9/'release-loader.py'))
        assert release['meta']['manifest_sha256'].startswith(args.expect.lower()),(args.expect,release['meta'])
        assert release['manifest']['assembly_sha256']['aim-view.S']==sha((HERE/'aim-view.S').read_bytes())
        target,arm='r9','full'
    else:
        release=None;target,arm='candidate','candidate'
    cases=[('close shotgun','wep07',850.,0,0,1.),('shotgun right parallax','wep07',2200.,0,-19,1.),
           ('angled pistol','wep01',4000.,35,19,1.),('low pistol','wep01',4000.,-38,19,1.),
           ('compact SMG','wep11',1500.,15,19,1.),('half time shotgun','wep07',1500.,-12,19,.5)]
    if args.quick:cases=cases[:3]
    data={};checks={}
    linked_sha=sha((HERE/'paired-view.py').read_bytes())
    gun_path=(R9 if args.actual else R9/'aim-review')/'aim-r8-main.S'
    gun_sha=sha(gun_path.read_bytes())
    before=sha((HERE/'aim-view.S').read_bytes())
    runner=sha(Path(__file__).read_bytes());model=sha((R9/'proof9-aim/pose9.py').read_bytes());deps=fixture_hashes()
    path=HERE/('view-r9-actual.json' if args.actual else 'view-r9-candidate.json')
    if args.quick:path=path.with_name(path.stem+'-quick.json')
    pending=dict(passed=False,state='running',actual_package=release['meta'] if args.actual else None,runner_sha256=runner)
    path.write_text(json.dumps(pending,indent=2)+'\n',encoding='utf-8')
    if args.actual:assert release['manifest']['assembly_sha256']['aim-r8-main.S']==gun_sha
    import os
    from concurrent.futures import ProcessPoolExecutor
    tasks=[(*case,version,pose) for case in cases for version,pose in
           [('vanilla','full'),('coupled','full'),(target,arm)]
           if not (args.quick and version=='vanilla' and case[0]!='close shotgun')]
    with ProcessPoolExecutor(max_workers=max(1,min(3,int(os.getenv('RE4_TEST_JOBS','2'))))) as pool:
        for name,version,values in pool.map(check_view_scene,tasks):
            data.setdefault(name,{})[version]=values
    for name,*_ in cases:
        old=data[name]['coupled']['metrics'];fixed=data[name][target]['metrics']
        checks[name+'/first-pick']=fixed['first_aim_mode']==2 and fixed['through_first_target']<.15 and fixed['first_dot_to_center']<.20
        checks[name+'/actual-fx']=fixed['count_actual_fx']>=8 and fixed['first_fx_pc'] in ('0x2e8b08','0x2e8b14','0x2e8b84','0x2e8b90')
        checks[name+'/bore-agrees-with-dot']=fixed['max_visible_bore_mismatch']<6.5
        checks[name+'/ready-handoff-is-continuous']=fixed['peak_dot_move']<9. and fixed['peak_dot_to_center']<25.
    for mode,axis,when,expected in [('right',(35,-17),5,3),('right',(2,1),5,2),
                                    ('gyro',(.02,0.),5,3),('inactive gyro',(.02,0.),5,2),('unpublished gyro',(.02,0.),5,2)]:
        rows=w['run'](target,'wep07',1400.,-16,1.,when+4,actor=arm,activity=gesture(mode,when,axis))
        k=f'{mode}-{axis}'
        checks[k+'/edge']=rows[when-1]['view_mode']==2 and rows[when]['view_mode']==expected
        data[k]=rows
    rows=w['run'](target,'wep07',500.,0,1.,28,actor=arm,horizontal=0)
    contact=[r for r in rows if r['physics']]
    checks['obstructed barrel preserves true contact and native invisible-beam rule']=(
        len(contact)>=8 and sum(bool(r['fx']) for r in rows)==0 and
        contact[0]['view_mode']==2 and math.dist(contact[0]['pixels']['physics'],C)<.12 and
        math.dist(contact[0]['physics'],contact[0]['picked'])<.25)
    data['obstructed barrel']=rows
    checks['R8 negative optical / visual cases reproduced']=(
        data['close shotgun']['coupled']['metrics']['through_first_target']>3.
        and data['angled pistol']['coupled']['metrics']['first_bore_mismatch']>15.)
    checks['bound camera / matching gun source']=sha((HERE/'aim-view.S').read_bytes())==before and sha((HERE/'paired-view.py').read_bytes())==linked_sha
    assert sha(gun_path.read_bytes())==gun_sha and sha((R9/'proof9-aim/pose9.py').read_bytes())==model and fixture_hashes()==deps
    if args.actual:release['assert_unchanged']()
    w['a']['rel'].assert_unchanged()
    report=dict(passed=all(checks.values()),state='complete',scope='quick' if args.quick else 'full',actual_ips=args.actual,
                actual_package=release['meta'] if args.actual else None,r8_reference=w['a']['rel'].meta,
                runner_sha256=runner,view_candidate_sha256=before,
                paired_runner_sha256=linked_sha,full_frame_runner_sha256=model,
                gun_source_sha256=gun_sha,fixture_dependencies=deps,checks=checks,cases=data,
                limits=['Common initial free view is provided. Held vanilla executes the original whole camera code and the native gun/pose path; R8 controls provide its starting world yaw.',
                        'The room geometry is a controlled plane, physical samples and the OS schedule are fixtures. Equipped actor, FCV, 31167C..311780 and the native gun effect call arguments are executed.',
                        'Camera stages 19B20, wall solution, 12078/19F60 and FDF8 run. Actual G eye/target/up/FOV feed native 279F70, the retail 4/3 27A140 matrix and 4E10C0 projection. Coordinates are 512x448 logical units; the GPU and physical controller were not run.'])
    assert runner==sha(Path(__file__).read_bytes())
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(report,separators=(',',':'))+'\n',encoding='utf-8');tmp.replace(path)
    print('FAILED',[(k,v) for k,v in checks.items() if not v],flush=True)
    assert report['passed'],checks

if __name__=='__main__':run()
