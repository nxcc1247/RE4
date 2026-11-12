from pathlib import Path
import json,math,runpy,sys
HERE=Path(__file__).resolve().parent
knife=runpy.run_path(str(HERE/'knife-sequence.py'))
def metrics(rows):
    hits=[h for row in rows for h in row['hits']]
    vv=[[b-a for a,b in zip(*h['segments'])] for h in hits]
    lengths=[math.hypot(*a) for a in vv]
    summed=tuple(sum(x[i] for x in vv) for i in range(3))
    return dict(count=len(hits),centroid_yaw=math.degrees(math.atan2(summed[0],summed[2])),
                centroid_pitch=math.degrees(math.atan2(summed[1],math.hypot(summed[0],summed[2]))),lengths=lengths,
                min_len=min(lengths),max_len=max(lengths),mean_len=sum(lengths)/len(lengths),
                windows=sorted(set(h['n'] for h in hits)),callers=sorted(set(h['lr'] for h in hits)),
                first_axis=[r['axis'] for r in rows[:3]],ready_axis=rows[19]['axis'])
if __name__=='__main__':
    for param in sys.argv[1:]:
        s=None if param=='none' else float(param)
        rows=knife['action'](s,force=False);m=metrics(rows)
        (HERE/f'seed-{param}.json').write_text(json.dumps(dict(metrics=m,rows=rows),separators=(',',':'))+'\n')
        print(param,{k:v for k,v in m.items() if k not in ('lengths','callers')},flush=True)
