"""Behavioral checks of sample numbers, ID/style transitions, room and ABI."""
import argparse,json,struct,sys
from pathlib import Path
sys.dont_write_bytecode=True
from gyro_pipeline import HERE,WORK,R9,actor,sha,pack

def check(work):
    f=actor(work);sensor=f.device
    # Consume a completely fresh provider sequence. These assertions refer to
    # external input and the real producer result, never to synthetic deltas.
    rows=[]
    def sample(tag,n,axes=(.05,0.,.1),expected=(0.,0.),**kw):
        row=sensor.poll(n,axes,**kw);row['case']=tag
        assert all(abs(a-b)<4e-7 for a,b in zip(row['yaw_pitch'],expected)),(tag,row['yaw_pitch'],expected)
        rows.append(row);return row
    y=.1*.20943951606750488*1.5;p=.05*.13333334028720856
    sample('initial active sample is a baseline',1)
    sample('first fresh motion',2,expected=(y,p))
    sample('same sample number with changed axes publishes zero',2,(-1,0.,1))
    sample('slight positive movement',3,(.0007,0.,.0007),(.0007*.20943951606750488*1.5,.0007*.13333334028720856))
    sample('below deadzone',4,(.0005,0.,.0005))
    sample('signed yaw only',5,(0.,0.,-.1),(-y,0))
    sample('signed pitch only',6,(-.05,0.,0.),(0,-p))
    sample('inactive returned state attribute',7,attrs=0)
    sample('valid next sample with half frame time',8,expected=(y*.5,p*.5),dt=.5)
    x=sample('no active controller style',9,styles={});assert x['active']==0 and x['last_seq']==0
    x=sample('handheld reconnect initializes',1,styles={32:2},preferred=32);assert x['id_style']==(32,2)
    sample('handheld uses vertical Y axis',2,(.05,.025,-.5),(.025*.20943951606750488,p),preferred=32)
    x=sample('style and ID switch starts a new baseline even with same sequence',2,styles={0:4},preferred=0);assert x['id_style']==(0,4) and any(q==['start',257]for q in x['ipc'])
    sample('JoyDual right-hand sensor',3,expected=(y,p));sample('JoyDual repeated sample',3)
    sample('zero serial',0);sample('invalid dt',4,dt=0.)
    x=sample('disconnected record',4,styles={});assert not x['active']
    x=sample('no sensor handle',5,styles={0:1},count=0);assert not x['active']
    sample('successful handle after failure initializes first sample',6,styles={0:1})
    sample('valid pre-room motion',7,expected=(y,p));f.w(f.g+0x5020,pack('I',0x22a));f.w(0xb2cc4c,pack('I',5))
    sample('new room same sample does not replay previous motion',7,axes=(-.1,0.,-.1))
    sample('new valid sample in new room',8,axes=(-.05,0.,-.1),expected=(-y,-p))
    return rows

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--version',choices=('r9','p4r1'),default='r9');args=p.parse_args();work=R9 if args.version=='r9' else WORK
    z=check(work);print(len(z),[r['yaw_pitch'] for r in z[:8]])
