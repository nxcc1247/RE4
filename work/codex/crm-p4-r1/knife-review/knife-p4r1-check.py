"""Released Switch instructions: press, draw, real swipe, published view, sheath."""
from pathlib import Path
import argparse,hashlib,json,math,os,runpy
from concurrent.futures import ProcessPoolExecutor
HERE=Path(__file__).resolve().parent;WORK=HERE.parent;R9=WORK.parent/'crm-p3-r9'
v=runpy.run_path(str(HERE/'knife-view-sequence.py'));k=v['k'];C=(256.,224.)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def deps():
    return {str(x):sha(x)for x in (Path(__file__),HERE/'knife-view-sequence.py',HERE/'knife-sequence.py',HERE/'knife-room-cuts.py',HERE/'sheath-study.py',
       WORK/'view-review/framing-study.py',WORK/'aim-review/hand10.py',WORK/'knife-camera.S',
       WORK/'aim-subsdk.S',WORK/'aim-view.S',WORK/'camera-transition-wrappers.S',WORK/'release-loader.py',
       R9/'view-review/paired-view.py',R9/'aim-review/pose9.py')}
def compare_segments(reference,observed):
    a=reference['contacts'];b=observed['contacts']
    assert len(a)==len(b) and a
    reach0=[math.dist(*h['segments']) for h in a];reach1=[math.dist(*h['segments']) for h in b]
    return dict(same_original_windows_and_damage=all((x['n'],x['lr'],x['mode'],x['flags'])==(y['n'],y['lr'],y['mode'],y['flags'])for x,y in zip(a,b)),
                largest_endpoint_error=max(math.dist(x['segments'][i],y['segments'][i])for x,y in zip(a,b)for i in (0,1)),
                max_reach_difference=max(abs(x-y) for x,y in zip(reach0,reach1)),max_reach=max(reach1),min_reach=min(reach1))
def measure(data):
    rows=data['rows'];hits=data['contacts']
    first=next(r for r in rows if r['state']=='0x1000b00')
    ordinary=next((i for i,r in enumerate(rows) if i>40 and (int(r['state'],16)>>8&255)==0),None)
    low=[r for r in rows if (int(r['state'],16)&0xffffff)==0x030b00]
    ranges=[]
    for h in hits:
        a,b=h['segments'];d=[y-x for x,y in zip(a,b)];p=[y-x for x,y in zip(a,data['selected'])]
        t=min(1.,max(0.,sum(x*y for x,y in zip(d,p))/sum(x*x for x in d)))
        ranges.append(math.dist([x+t*y for x,y in zip(a,d)],data['selected']))
    return dict(ready_seed=first['axis'],body_bearing=first['body'],picked=data['selected'],
                first_optical_error=math.dist(first['opt'],C),first_optical=first['opt'],
                first_damage_tick=hits[0]['n'],last_damage_tick=hits[-1]['n'],real_attack_count=len(hits),
                closest_attack_angle=data['nearest_attack_deg'],closest_point_on_finite_sweep=min(ranges),
                sheath_peak_pixels=max(math.dist(r['opt'],C)for r in low),native_fcvs=[r['stages']for r in rows],
                ordinary_restored=ordinary,release_first_eye_step=math.dist(rows[ordinary-1]['eye'],rows[ordinary]['eye']) if ordinary else None,
                release_first_yaw_step=math.degrees(math.atan2(math.sin(rows[ordinary]['yaw']-rows[ordinary-1]['yaw']),
                                                         math.cos(rows[ordinary]['yaw']-rows[ordinary-1]['yaw']))) if ordinary else None)
def protective_cases(sy):
    f=k['Knife'](.4,.15,'p4r1')
    f.live_input=True;f.pad(2048);f.w(f.p+0x114,k['pack']('I',0));f.w(0xb2c7e0,k['pack']('I',36))
    out={}
    def run(label,p,fmt,old,new):
        f.w(p,k['pack'](fmt,new));ret=f.call(sy['p4r1_knife_capture'],f.p,f.g)
        out[label]=ret==0 and f.val(0xb2cfc0,'Q')==0
        f.w(p,k['pack'](fmt,old))
    assert f.call(sy['p4r1_knife_capture'],f.p,f.g)==1
    for label,p,fmt,new in [('non-Leon',f.g+0x503c,'B',1),('inventory',f.g+0x1a8,'I',1<<28),
        ('map',f.g+0x1a8,'I',1<<31),('hurt',f.p+0x544,'I',2),('vault',f.p+0x114,'I',0xc00),
        ('scope/cutscene',0x113176c,'B',5),('non-knife gun',f.p+0x114,'I',0x600),
        ('foreign player',0x113b398,'Q',f.p+0x100),('released',0x124ec50,'Q',0)]:
        old=f.val(p,fmt);run(label,p,fmt,old,new)
    return out
def pair(sample):
    name,vert,hor,z=sample
    ref=v['sequence']('r9',vert,hor,z);now=v['sequence']('p4r1',vert,hor,z)
    rm=measure(ref);nm=measure(now)
    oracle=v['sequence']('r9',vert,hor,z,oracle=(nm['body_bearing'],nm['ready_seed']))
    return name,rm,nm,compare_segments(oracle,now),now
def sheath():
    sg=runpy.run_path(str(HERE/'sheath-study.py'))
    return sg['stickcase'](v['sequence'],'p4r1')
def room():
    return runpy.run_path(str(HERE/'knife-room-cuts.py'))['run']()
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--actual',action='store_true');ap.add_argument('--expected',dest='expect',default='')
    ap.add_argument('--expect',dest='expect');ap.add_argument('--quick',action='store_true');args=ap.parse_args();assert args.actual
    loader=runpy.run_path(str(WORK/'release-loader.py'));meta=loader['meta'];assert meta['manifest_sha256'].startswith((args.expect or '').lower())
    hashes=deps();sy=json.loads((WORK/'r4-islands.json').read_bytes())['symbols']
    report=dict(state='running',passed=False,actual_ips=True,scope='quick'if args.quick else'full',actual_package=meta,
                r9_manifest_sha256=v['st']['HAVE'],runner_sha256=sha(Path(__file__)),dependencies=hashes)
    path=HERE/('knife-p4r1-quick.json'if args.quick else'knife-p4r1-actual.json')
    def write(d):
        tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(d,separators=(',',':'))+'\n',encoding='utf-8');tmp.replace(path)
    write(report);checks={};cases={}
    samples=[('left up',34,19,2700.),('right down',-34,-16,2700.),('level close',0,0,1200.)]
    if not args.quick:samples+= [('level far',0,14,4500.),('raised from right',45,-14,3200.)]
    workers=min(2,max(1,int(os.environ.get('P4R1_REPLAY_WORKERS','2'))))
    paired=[]
    for begin in range(0,len(samples),workers):
        with ProcessPoolExecutor(max_workers=workers) as pool:
            paired.extend(pool.map(pair,samples[begin:begin+workers],chunksize=1))
        print('knife matched cases complete',len(paired),'/',len(samples),flush=True)
    if not args.quick:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            sheath_job=pool.submit(sheath)
            room_job=pool.submit(room)
            sheath_result=sheath_job.result()
            cases['manual sheath']=sheath_result
            checks.update({'sheath/'+key:value for key,value in sheath_result['checks'].items()})
            cuts=room_job.result()
            cases['room commit']=cuts;checks['native room commit between split XY/Z writes and post-store check']=len(cuts)==3
    for name,rm,nm,matched,now in paired:
        checks[name+'/genuine knife input and complete state sequence']=(
            any('0x30d540' in r['stages'] for r in now['rows']) and
            set((int(r['state'],16)>>16)&255 for r in now['rows'] if (int(r['state'],16)&0xffff)==0xb00)>={0,1,2,3}
            and nm['ordinary_restored'] is not None)
        # A finite blade segment from the original hand has real parallax at
        # melee distance; keep a separate near bound and require improvement
        # against the exact unmodified R9 same-target swipe in every case.
        checks[name+'/initial view and correct physical sweep']=(nm['first_optical_error']<.12 and
           nm['closest_attack_angle']<(11. if name=='level close' else 8.) and nm['closest_attack_angle']<rm['closest_attack_angle']*.5)
        checks[name+'/original hit windows, distances and attack arguments']=(nm['real_attack_count']==31 and
                 matched['same_original_windows_and_damage'] and matched['largest_endpoint_error']<1.0 and matched['max_reach_difference']<.8)
        checks[name+'/continuous return to ordinary view']=(nm['release_first_eye_step']<260 and
                       abs(nm['release_first_yaw_step'])<6 and nm['sheath_peak_pixels']<.25)
        cases[name]=dict(r9=rm,p4r1=nm,same_pose_original=matched,frames=now['rows'])
        print(name,rm['ready_seed'],nm['ready_seed'],'entry error',rm['first_optical_error'],nm['first_optical_error'],
              'actual knife angles',rm['closest_attack_angle'],nm['closest_attack_angle'],'matched',matched,flush=True)
    protects=protective_cases(sy);checks.update({'gate/'+n:r for n,r in protects.items()})
    assert deps()==hashes
    loader['assert_unchanged']()
    result={**report,'state':'complete','passed':all(checks.values()),'checks':checks,'cases':cases,
       'limits':['A room plane, no dynamic enemy and native hand/attack samples are controlled. The 31 original 33B770 segment arguments are measured from the real pl00 actor/knife FCV; the distant selected point is never reported as a melee hit.',
                 'The original 19B20/18990, 138B0, 12078/19F60, FDF8 and 4E10C0 run. Device video/feel remain separate from this headless replay.']}
    write(result);print('failed',[n for n,r in checks.items()if not r],flush=True);assert result['passed'],checks
if __name__=='__main__':main()
