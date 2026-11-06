"""Compare unprompted native sheath table and deliberate right-stick takeover."""
from pathlib import Path
import argparse,hashlib,json,math,runpy
from concurrent.futures import ProcessPoolExecutor
HERE=Path(__file__).resolve().parent
k=runpy.run_path(str(HERE/'knife-view-sequence.py'))
C=(256.,224.)
def wrap(v):return math.atan2(math.sin(v),math.cos(v))
def read(rows,start=0):
    lower=[i for i,r in enumerate(rows) if (int(r['state'],16)>>16)&255==3 and int(r['state'],16)&65535==0xb00]
    end=lower[-1]+1
    return dict(sheath=[lower[0],end-1],ordinary=end,first_free_yaw=wrap(rows[end]['yaw']-rows[end-1]['yaw']),
                first_free_pitch=rows[end]['pitch']-rows[end-1]['pitch'],
                peak_during_lower=max(math.dist(rows[i]['opt'],C) for i in lower),peak_from_draw=max(math.dist(r['opt'],C)for r in rows[2:end]),
                peak_zero_input_pitch_step=max(abs(rows[i]['pitch']-rows[i-1]['pitch'])for i in lower),
                rows=[(i,r['state'],r['mask'],r['drawing'],r['eye'],r['yaw'],r['pitch'],r['opt'])for i,r in enumerate(rows) if i>=start])
LABELS=('neutral','release input','look while drawn')
def single(arg):
    version,label=arg
    schedule={'neutral':lambda i:(0,0),'release input':lambda i:(40,-20) if 43<=i<47 else (0,0),
              'look while drawn':lambda i:(-35,11) if 28<=i<33 else (0,0)}
    a=k['sequence'](version,-34,-16,2300.,84,manual=schedule[label])
    m=read(a['rows'])
    print(version,label,m['sheath'],'silence peak',round(m['peak_during_lower'],3),'initial free y/p',
          round(m['first_free_yaw'],3),round(m['first_free_pitch'],3),flush=True)
    return m
def compare(runs):
    n=runs['neutral'];man=runs['release input'];drawn=runs['look while drawn']
    def sample(m,i):return m['rows'][i]
    d=[(wrap(sample(man,i)[5]-sample(n,i)[5]),sample(man,i)[6]-sample(n,i)[6]) for i in range(len(man['rows']))]
    checks={'selected point through stationary draw/swing/sheath':n['peak_from_draw']<.2,
       'first manual poll changes chosen heading':abs(d[43][0])>.008 and abs(d[43][1])>.001,
       'released look retains heading during sheath':math.hypot(*d[51])>math.hypot(*d[43])*2. and
          max(abs(wrap(sample(man,i)[axis]-sample(man,46)[axis]))for i in range(47,54) for axis in (5,6))<.001,
       'previously panned view is retained on sheath onset':abs(wrap(sample(drawn,39)[5]-sample(drawn,38)[5]))<.15,
       'first ordinary frame has no pitch or yaw jump':abs(n['first_free_yaw'])<.1 and abs(n['first_free_pitch'])<.1}
    return dict(cases=runs,checks=checks,deltas=d)
def stickcase(seq,version):
    return compare({label:single((version,label))for label in LABELS})
if __name__=='__main__':
    q=argparse.ArgumentParser();q.add_argument('which',choices=('candidate','p4r1','r9'));q.add_argument('--one',action='store_true')
    args=q.parse_args()
    if args.one:
        d=k['sequence'](args.which,-34,-16,2300,84,manual=lambda i:(40,-20) if 43<=i<47 else (0,0))
        out=read(d['rows'])
        print([(r[0],r[1],r[3],round(r[5],3),round(r[6],3),[round(v,1)for v in r[7]]) for r in out['rows'] if 37<=r[0]<=55],flush=True)
    else:
        with ProcessPoolExecutor(max_workers=3) as pool:
            runs=dict(zip(LABELS,pool.map(single,[(args.which,label)for label in LABELS])))
        out=compare(runs);print('checks',out['checks'],flush=True)
    (HERE/f'sheath-{args.which}.json').write_text(json.dumps(out,separators=(',',':'))+'\n')
