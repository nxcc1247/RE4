"""Run the proposed assembly instead of injecting the arithmetic at the solver."""
from pathlib import Path
import argparse
import hashlib
import json
import math
import runpy
import struct

HERE=Path(__file__).resolve().parent
p=runpy.run_path(str(HERE/'framing-study.py'))
R9=p['R9'];R=p['R'];asm=runpy.run_path(str(R9/'asm_util.py'))['assemble']
ORIGIN=0x2460000
native=json.loads((R9/'integrated-main-symbols.json').read_bytes())
islands=json.loads((R9/'r4-islands.json').read_bytes())['symbols']
wrapper='''candidate_dispatch:
    str x30,[sp,#-16]!
    bl pitch_mainbridge
    bl p4r1_held_frame_eye
    ldr x30,[sp],#16
    ret
'''
code,sym=asm([wrapper,(HERE/'held-framing.S').read_text(encoding='utf-8')],ORIGIN,
             {'r8_view_identity':islands['r8_view_identity'],'pitch_mainbridge':native['pitch_mainbridge']})
def branch(pc,dest,link=True):
    return struct.pack('<I',(0x94000000 if link else 0x14000000)|((dest-pc)//4&0x3ffffff))
def install(s):
    # Equivalent to inserting BL p4r1_held_frame_eye after pitch_mainbridge.
    pc=native['camera_original']+12
    assert bytes(s.u.mem_read(s.b+pc,4))==branch(pc,native['pitch_mainbridge'])
    s.u.mem_map(s.b+ORIGIN,0x2000);s.u.mem_write(s.b+ORIGIN,code)
    s.u.mem_write(s.b+pc,branch(pc,ORIGIN))
    s.u.ctl_flush_tb()
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--key',default='wep01');ap.add_argument('--vert',type=int,default=0)
    ap.add_argument('--horiz',type=int,default=0);ap.add_argument('--rear',type=float);ap.add_argument('--long',action='store_true')
    ap.add_argument('--weapon',default='r9');args=ap.parse_args()
    planes=(((0.,0.,1.),args.rear),) if args.rear is not None else ()
    data=p['cached'](args.key,args.vert,args.horiz,3000.,1.,planes,version=args.weapon,long_pitch=args.long)
    native_rows=p['play'](data);test=p['play'](data,install=install)
    assert math.dist(test[-1]['local']['after'][:3],native_rows[-1]['local']['after'][:3])>10
    for x,y in zip(native_rows,test):
        assert x['local']['before'][3:]==y['local']['before'][3:],(x['n'],x['local'],y['local'])
    print(args.key,args.vert,planes,'old/new',[(q[-1]['eye'],q[-1]['pixels'])for q in (native_rows,test)],flush=True)
    path=HERE/f'assembly-{args.key}-{args.vert}-{args.horiz}-{args.rear}-{args.long}.json'
    path.write_text(json.dumps(dict(private=True,baseline=native_rows,candidate=test),separators=(',',':'))+'\n')
if __name__=='__main__':main()
