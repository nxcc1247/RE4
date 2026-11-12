from pathlib import Path
import argparse
import json
import math
import runpy
import struct

HERE=Path(__file__).resolve().parent
p=runpy.run_path(str(HERE/'framing-study.py'))
flat=p['binary']
pts=tuple(struct.unpack_from('<3f',flat,0xae2bb8+i*44) for i in range(3))

def change(s,f,m,old,o):
    h=f['bones']['head'][1]-f['pos'][1]
    factor=max(.8,min(1.12,h/1550.))
    pitch=max(-1.,min(1.,s.get(s.q+0x270,'f')))
    side=pts[0] if pitch>=0 else pts[2]
    pos=[a+(b-a)*abs(pitch) for a,b in zip(pts[1],side)]
    candidate=(pos[0]*.64*factor,(pos[1]+124.)*factor,(pos[2]-245.)*factor)
    # Bound extremes against the original near-side anchor. Keep true E1,
    # Target and FOV bit-identical. The normal engine still resolves its Eye.
    s.u.mem_write(o,struct.pack('<3f',*candidate))

def run(key,vert,horiz=0,wall=3000.,dt=1.,planes=(),f=change):
    a=p['cached'](key,vert,horiz,wall,dt,planes)
    rows=p['play'](a,f)
    fn=HERE/f'tune-{key}-{vert}-{horiz}-{repr(planes)}.json'
    fn.write_text(json.dumps(rows,separators=(',',':'))+'\n')
    r=rows[-1];print(key,vert,horiz,planes,'eye',*(round(a) for a in r['eye']),'pixel',
               [(k,tuple(round(x) for x in coord) if coord else None) for k,coord in r['pixels'].items()],
               'hits',sum(x['collision_hits'] for x in rows),flush=True)
    return rows

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('key');ap.add_argument('vert',type=int);ap.add_argument('--horiz',type=int,default=0)
    ap.add_argument('--wall',type=float,default=3000.);ap.add_argument('--rear',type=float)
    a=ap.parse_args();planes=(((0.,0.,1.),a.rear),) if a.rear is not None else ()
    run(a.key,a.vert,a.horiz,a.wall,planes=planes)
