"""Validate visible ranges, collision, joint motion, first gyro and release."""
from pathlib import Path
import argparse,hashlib,json,math,os,runpy,struct
from concurrent.futures import ProcessPoolExecutor

HERE=Path(__file__).resolve().parent;WORK=HERE.parent;R9=WORK.parent/'crm-p3-r9'
p=runpy.run_path(str(HERE/'framing-study.py'));C=(256.,224.)
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def angle(d):return math.atan2(math.sin(d),math.cos(d))
def hands(rows):
    result={}
    for name in ('hand','left_hand'):
        q=[tuple(a-b for a,b in zip(r['pixels'][name],r['pixels']['chest'])) for r in rows if 'release' not in r]
        v=[tuple(y-x for x,y in zip(a,b))for a,b in zip(q,q[1:])]
        acc=[math.dist(a,b) for a,b in zip(v,v[1:])]
        result[name]=dict(relative_px=q,speed=[math.hypot(*a) for a in v],acc=acc,
             early_peak=max(acc[:6]),late_peak=max(acc[13:20]),
             reversals=[j+3 for j,(a,b) in enumerate(zip(v,v[1:])) if min(math.hypot(*a),math.hypot(*b))>1 and sum(x*y for x,y in zip(a,b))<0])
    return result
def summary(rows):
    held=[r for r in rows if 'release' not in r];steady=held[-8:]
    regions={k:tuple(min(r['pixels'][k][j] for r in steady) if i==0 else max(r['pixels'][k][j] for r in steady)
                      for j in (0,1) for i in (0,1)) for k in ('head','chest','shoulder_r','shoulder_l','hips')}
    on=next(r for r in held if r['pixels']['beam'])
    preserve=all(r['local'] and tuple(r['local'].get('proposal',r['local']['after']))[3:]==tuple(r['local']['after'])[3:]
                 for r in held)
    return dict(steady_visible=regions,first_beam=on['pixels']['beam'],first_beam_error=math.dist(on['pixels']['beam'],C),
                last_eye=held[-1]['eye'],cast_hits=sum(r['collision_hits'] for r in held),original_e1_target_fov=preserve,
                hands=hands(rows))
def contact_summary(data,a,b):
    ta=next(r for r in a if r['pixels']['beam']);tb=next(r for r in b if r['pixels']['beam'])
    return dict(first_frame=(ta['n'],tb['n']),pixels_p4r1=tb['pixels']['beam'],pixels_r9=ta['pixels']['beam'])
def inputs():
    paths=[HERE/'framing-p4r1-check.py',HERE/'framing-study.py',WORK/'aim-review/hand10.py',WORK/'aim-review/aim-r8-main.S',
           WORK/'aim-view.S',WORK/'camera-p3.S',WORK/'held-framing.S',WORK/'release-loader.py',
           R9/'view-review/paired-view.py',R9/'view-entry-test.py',R9/'aim-review/pose9.py']
    return {str(f):sha(f) for f in paths}
def core(key,v=0,h=0,wall=3000,dt=1.,planes=(),n=36,which='p4r1',long=False,gyro=(),retreat=False):
    return p['cached'](key,v,h,float(wall),dt,planes,n,which,long,gyro,retreat)
def paired_configuration(config):
    title,key,v,h,z,planes,long=config
    ref=core(key,v,h,z,planes=planes,which='r9',long=long)
    now=core(key,v,h,z,planes=planes,long=long)
    old=p['play'](ref,directory=R9);new=p['play'](now,directory=WORK,release=title=='pistol level')
    peers={}
    if title=='pistol level':
        peers['R9_hands_same_new_camera']=hands(p['play'](ref,directory=WORK))
        native=core(key,v,h,z,which='native',long=long)
        peers['native_hands_same_new_camera']=hands(p['play'](native,directory=WORK))
    return title,summary(old),summary(new),contact_summary(now,old,new),peers,new

def main():
    a=argparse.ArgumentParser();a.add_argument('--actual',action='store_true');a.add_argument('--quick',action='store_true');a.add_argument('--expect',default='');args=a.parse_args()
    assert args.actual,'requires actual P4R1 IPS'
    release=runpy.run_path(str(WORK/'release-loader.py')); before=inputs();meta=release['meta']
    assert meta['manifest_sha256'].startswith(args.expect.lower())
    path=HERE/('framing-p4r1-quick.json' if args.quick else 'framing-p4r1-actual.json')
    def write(report):
        temp=path.with_suffix('.tmp');temp.write_text(json.dumps(report,separators=(',',':'))+'\n',encoding='utf-8');temp.replace(path)
    record=dict(passed=False,state='running',scope='quick' if args.quick else 'full',actual_ips=True,actual_package=meta,
                r9_manifest_sha256=p['HAVE'],runner_sha256=before[str(Path(__file__))],dependencies=before)
    write(record);cases={};tests={}
    configs=[('pistol level','wep01',0,0,3000.,(),False),('shotgun near','wep07',0,-16,1050.,(),False),
             ('TMP reference','wep11',0,0,3000.,(),False),('raised pistol','wep01',63,0,3000.,(),True),
             ('lowered shotgun','wep07',-63,0,3000.,(),True),
             ('TMP rear wall','wep11',0,0,3000.,(((0.,0.,1.),-620.),),False)]
    if not args.quick:
        configs += [(k,k,12,4,3000.,(),False) for k in ('wep02','wep04','wep05','wep06','wep08','wep33','wep48')]
    else:configs=configs[:3]
    workers=min(2,max(1,int(os.environ.get('P4R1_REPLAY_WORKERS','2'))))
    # A fresh child releases native VM pages after each equipped actor replay.
    measured=[]
    for begin in range(0,len(configs),workers):
        with ProcessPoolExecutor(max_workers=workers) as pool:
            measured.extend(pool.map(paired_configuration,configs[begin:begin+workers],chunksize=1))
        print('framing complete',len(measured),'/',len(configs),flush=True)
    for config,(title,o,n,contact,peers,new) in zip(configs,measured):
        planes=config[5]
        tests[title+'/body in frame']=all(0<=r[0]<=r[1]<270 and 0<=r[2]<=r[3]<448 for name,r in n['steady_visible'].items() if name!='hips')
        tests[title+'/native collision target and FOV']=n['original_e1_target_fov'] and (not planes or n['cast_hits']>0)
        tests[title+'/real first beam stays at selected point']=n['first_beam_error']<.22
        cases[title]=dict(reference=o,current=n,first_contact=contact,frames=new,**peers)
        if title=='pistol level':
            # Compare each hand relative to the chest through the exact same
            # camera, including the true final native skeleton publication.
            for side,current in n['hands'].items():
                old_hand=peers['R9_hands_same_new_camera'][side]
                stock_hand=peers['native_hands_same_new_camera'][side]
                tests[side+'/early local hand acceleration and direction change']=(
                    current['early_peak']<old_hand['early_peak'] and current['early_peak']<stock_hand['early_peak']*1.15
                    and 5 not in current['reversals'])
                tests[side+'/late local hand acceleration']=(
                    current['late_peak']<old_hand['late_peak']*.25 and current['late_peak']<stock_hand['late_peak'])
            # A new release starts from the previous displayed shoulder. The
            # right-stick takeover still has no unrelated pitch step.
            drop=[r for r in new if 'release'in r]
            last=next(r for r in reversed(new) if 'release' not in r)
            tests['lower starts continuously, then hands off horizontally']=(
               math.dist(last['eye'],drop[0]['eye'])<260 and abs(angle(drop[11]['yaw']-drop[10]['yaw']))>.008
               and abs(drop[11]['pitch']-drop[10]['pitch'])<.002)
        print(title,n['steady_visible']['head'],n['steady_visible']['chest'],n['first_beam_error'],flush=True)
    # Hard, menu, cutscene, unsupported weapon and non-Leon switch only affect
    # this injection; original 18520..18990 still runs and retains the full E0.
    checks={}
    def protect(s,cur,kw):
        i=cur['i']
        if i==6:s.put(s.p+0x544,'I',s.get(s.p+0x544,'I')|2)
        if i==9:s.put(s.g+0x1a8,'I',1<<28)
        if i==12:s.put(s.g+0x5090,'I',s.get(s.g+0x5090,'I')|1<<18)
        if i in (15,16):s.put(s.g+0x503c,'B',1 if i==15 else 0)
        if i in (20,21):s.put(s.b+0x1265a28,'Q',s.b+(0x33f680 if i==20 else 0x31cc60))
    current=p['play'](core('wep01'),directory=WORK,status=protect)
    for i,key in ((6,'hurt'),(9,'inventory'),(12,'event'),(15,'non-Leon'),(20,'scoped')):
        loc=current[i]['local']
        checks[key]=bool(loc and loc['proposal']==loc['after'])
    tests.update(checks);cases['protection']=checks
    # Native kneeled/standing shoulder filtering is still free to pull in when
    # Leon backs along a normal incline: no direct final Eye is published.
    if not args.quick:
        normal=(0.,.98,.199);length=math.hypot(*normal);normal=tuple(x/length for x in normal)
        planes=(((0.,0.,1.),-620.),(normal,-30.))
        move=core('wep07',0,0,3000.,planes=planes,retreat=True)
        sample=p['play'](move,directory=WORK);walk=[r['pos'] for r in sample]
        tests['backward movement and nearby terrain keep the selected actor']=(
            math.dist(walk[7],walk[23])>20. and sum(r['collision_hits'] for r in sample)>0
            and all(r['pixels']['head'] and r['local']['proposal'][3:]==r['local']['after'][3:] for r in sample))
        cases['retreat']={'frames':sample,'displacement':math.dist(walk[7],walk[23])}
    # A small fresh yaw/pitch register is published by the SDK. The gun
    # module actually consumes these samples and publishes the world target;
    # the camera never synthesizes a dot or adds a second angular delta.
    zero=[(100+i,0.,0.,1) for i in range(32)]
    small=[(100+i,.00085 if i<4 else 0.,-.00055 if i<4 else 0.,1) for i in range(32)]
    steady=p['play'](core('wep01',n=32,gyro=tuple(zero)),directory=WORK)
    moved=p['play'](core('wep01',n=32,gyro=tuple(small)),directory=WORK)
    differences=[(angle(b['yaw']-a['yaw']),b['pitch']-a['pitch']) for a,b in zip(steady,moved)]
    tests['fresh tiny gyro changes first visible ray and tracks the real gun point']=(
        abs(differences[0][0])>.00023 and abs(differences[0][1])>.00010
        and moved[0]['early_mode']==1 and moved[0]['pub'][5]&1 and moved[0]['pub'][3]!=0.)
    cases['early gyro']=dict(deltas=differences,rows=moved)
    assert inputs()==before
    release['assert_unchanged']()
    done={**record,'state':'complete','passed':all(tests.values()),'checks':tests,'cases':cases,
      'limits':['Original loaded FCV, gun controls and attacks, the shifted Chase request, native clearance/collision/filter, and the published FDF8 view all execute. Room geometry, input and scheduling are controlled. Screen coordinates are in 512x448 native logical units.',
                'Stock / R9 body landmarks use the same actual P4R1 camera in the matched-hand comparisons; cropped depth-tested points are explicitly distinguished. No physical Switch or retail room mesh is rendered here.']}
    write(done);print('failures',[k for k,v in tests.items() if not v],flush=True)
    assert done['passed'],tests
if __name__=='__main__':main()
