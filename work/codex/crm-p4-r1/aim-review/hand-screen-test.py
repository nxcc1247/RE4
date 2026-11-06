"""Project all three actors through the same real R9 view, isolating hand motion."""
from pathlib import Path
import json,math,runpy,sys
import hand10 as h
from serial_cases import run_cases
NEW='p4r1'if '--actual' in sys.argv else 'candidate'
V=runpy.run_path(str(h.R9/'view-review/paired-view.py'))
J=('right_hand','left_hand','right_elbow','left_elbow')
def one(args):
    key,vertical,wall=args
    cam=V['cameras'](h.R9)
    s,warm,eye,ray=cam['start'](h.R9,0x7100000000,0x7000000000,vertical,'wep01',())
    s.wall=wall
    actors=[h.make(key,1.,eye,ray,wall,name)for name in ('native','r9',NEW)]
    for f in actors:f.entry()
    baseline=actors[1];s.weapon=baseline;s.put(s.g+0x5034,'B',baseline.val(baseline.g+0x5034,'B'))
    handle=V['bound'](s,baseline);proj=V['Projection']();previous=0;rows=[]
    for k in range(27):
        for f in actors:f.tick()
        st=baseline.val(baseline.p+0x114)
        q=s.draw(st,16,input_state=previous,dt=1.,anchor=h.p['read3'](baseline,baseline.p+0xa4))
        previous=st;proj.begin(s)
        points=[]
        for f in actors:
            r=f.frames[-1];world=r['joints']
            pix={name:proj.project(world[name])for name in ('chest',*J)}
            pix['muzzle']=proj.project(r['final']['ray'][0])
            rel={name:h.difference(pix[name],pix['chest']) if pix[name] and pix['chest'] else None for name in J}
            points.append(dict(version=f.kind,pixels=pix,chest_relative=rel))
        rows.append(dict(tick=k+1,fov=q['point'][7],eye=q['point'][:3],at=q['point'][3:6],points=points))
    s.u.hook_del(handle)
    clip=next(q['tick']for q in baseline.frames if q['state'][2:] in ([1,0],[1,1]))
    first=next(q['tick']for q in baseline.frames if q['contact'])
    metrics={}
    for joint in J:
        vel={v:{}for v in range(3)};acc={v:{}for v in range(3)}
        for i in range(1,len(rows)):
            for version in range(3):
                current=rows[i]['points'][version]['chest_relative'][joint]
                old=rows[i-1]['points'][version]['chest_relative'][joint]
                if current and old:
                    vel[version][i+1]=h.difference(current,old)
                    if i in vel[version]:acc[version][i+1]=h.difference(vel[version][i+1],vel[version][i])
        common=set.intersection(*(set(acc[n])for n in range(3)))
        early=sorted(i for i in common if i<=first+1)
        late=sorted(i for i in common if clip-1<=i<=clip+5)
        assert len(early)>=2 and len(late)>=4,(key,vertical,joint,early,late)
        ex=[sum(math.dist(acc[v][i],acc[0][i]) for i in early)/len(early) for v in range(3)]
        peak=[max(math.hypot(*acc[v][i]) for i in late) for v in range(3)]
        metrics[joint]=dict(early_extra_mean_px=ex,late_peak_acc_px=peak,comparable_early=early,comparable_late=late)
    early_old=sum(m['early_extra_mean_px'][1]for m in metrics.values())
    early_new=sum(m['early_extra_mean_px'][2]for m in metrics.values())
    late_old=sum(m['late_peak_acc_px'][1]for m in metrics.values())
    late_new=sum(m['late_peak_acc_px'][2]for m in metrics.values())
    assert early_new<early_old and late_new<late_old,(key,vertical,metrics)
    return dict(weapon=key,vertical=vertical,wall=wall,actual_manifest=h.official10().meta['manifest_sha256']if NEW=='p4r1'else None,
                early_old=early_old,early_new=early_new,late_old=late_old,late_new=late_new,
                first=first,clip=clip,metrics=metrics,rows=rows)
def main():
    release=h.official10() if NEW=='p4r1' else None
    fixture_hash=h.sha(h.HERE/'hand10.py');script_hash=h.sha(__file__);source_hash=h.sha(h.HERE/'aim-r8-main.S')
    serial_hash=h.sha(h.HERE/'serial_cases.py')
    rows=run_cases(one,[('wep01',0,4800.),('wep04',24,5300.)])
    h.PUBLISHED.assert_unchanged()
    assert fixture_hash==h.sha(h.HERE/'hand10.py') and script_hash==h.sha(__file__) and source_hash==h.sha(h.HERE/'aim-r8-main.S')
    if release:
        assert all(r['actual_manifest']==release.meta['manifest_sha256']for r in rows)
        assert source_hash==h.sha(h.R10/'aim-r8-main.S')
    if release:release.assert_unchanged()
    for r in rows:print(r['weapon'],r['vertical'],round(r['early_old'],2),round(r['early_new'],2),round(r['late_old'],2),round(r['late_new'],2),flush=True)
    assert serial_hash==h.sha(h.HERE/'serial_cases.py')
    out=dict(passed=True,actual_ips=bool(release),actual_package=release.meta if release else None,baseline=h.PUBLISHED.meta,
             serial_helper_sha256=serial_hash,
             script_sha256=h.sha(__file__),fixture_sha256=h.sha(h.HERE/'hand10.py'),source_sha256=h.sha(h.HERE/'aim-r8-main.S'),
             controlled_view='same R9 original view/projection at every frame for all three poses, 512 x 448',rows=rows)
    (h.HERE/('hand-screen-actual-results.json'if release else'hand-screen-candidate-results.json')).write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':main()
