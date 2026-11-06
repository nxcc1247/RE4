"""Compare a first-use, resource-derived WEP04 hand pose to real raised-gun queries."""
from pathlib import Path
import hashlib
import importlib.util
import json
import math
import struct
import sys

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
def module(name,path):
    sp=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m);return m
probe=module('preview_ready_resource',HERE/'preview-r6-resource-probe.py')
hud=module('preview_native_projection',ROOT/'crm-p3-r4/hud-r4-native-test.py')
sha=lambda b:hashlib.sha256(b).hexdigest()

# First level frame after the original three-frame 31DBB0 aim-idle blend.
# Local hand10 matrix, not a last-shot point; actual marker/attachment and
# current world scene are used for each independent comparison.
HAND=(0.005228085909038782,-0.9983429908752441,-0.05729218199849129,-186.11325073242188,
      -0.002907811664044857,-0.05730782449245453,0.9983519315719604,1408.2557373046875,
      -0.9999820590019226,-0.005052950233221054,-0.0032025850377976894,440.43524169921875)

def vector(mat,p,translate):
    return tuple(sum(row[i]*p[i] for i in range(3)) + (row[3] if translate else 0.)
                 for row in (mat[:4],mat[4:8],mat[8:12]))

def predict(f,head_yaw,position):
    local=struct.unpack('<12f',f.r(f.wbone+0x48,48))
    ofs=struct.unpack('<3f',f.r(0xa09b00+4*12,12))
    start=vector(HAND,vector(local,ofs,True),True)
    direction=vector(HAND,vector(local,(-50000.,0.,0.),False),False)
    c,s=math.cos(head_yaw),math.sin(head_yaw)
    def turn(p):
        x,y,z=p
        return (c*x+s*z,y,-s*x+c*z)
    start=tuple(a+b for a,b in zip(turn(start),position)); direction=turn(direction)
    return start,tuple(a+b for a,b in zip(start,direction))

def raycast(f,ray):
    f.w(0x2098100,probe.pack('3f',*ray[0]));f.w(0x2098120,probe.pack('3f',*ray[1]))
    kind=f.call(0x1d1980,0x2098100,0x2098120,0,4,0x2098140,0x2098150)
    point=struct.unpack('<3f',f.r(0x2098120,12))
    return kind,point

def body_matrix(theta,pos):
    c,s=math.cos(theta),math.sin(theta)
    return (c,0,s,pos[0],0,1,0,pos[1],-s,0,c,pos[2])

def simulate(initial_arc,initial_frame,dt,theta,pos,wall,attachment,h):
    f=probe.Ready(initial_arc,initial_frame,attachment)
    f.wall_z=wall
    f.w(f.g+0xa4,probe.pack('f',dt))
    f.w(f.p+0xa4,probe.pack('3f',*pos))
    f.w(f.p+0xb4,probe.pack('f',theta))
    f.w(f.p+0x18,probe.pack('12f',*body_matrix(theta,pos)))
    free_ray=f.ray()
    pred=predict(f,theta,pos)
    kind,point=raycast(f,pred)
    _,wrong=raycast(f,free_ray)
    # This is the free view used to project both predictions and future true
    # shot points, independent of the native aim camera's later screen origin.
    co,si=math.cos(theta),math.sin(theta)
    h.camera(eye=(pos[0]-si*2400,pos[1]+1750,pos[2]-co*2400),yaw=math.pi-theta,pitch=-.08)
    screen=h.project(point)[1]
    first=None;steady=None
    for tick in range(1,111):
        row=f.native_hold()
        if row['shot'] is not None and row['ray'] is not None:
            p=row['shot']; distance=math.dist(row['ray']['start'],p)
            if distance>=500:
                sx=h.project(p)[1]
                check=dict(tick=tick,state=row['state'],frame=row['frame'],world=p,
                           world_error=math.dist(point,p),pixel_error=math.hypot(sx[0]-screen[0],sx[1]-screen[1]))
                if first is None:first=check
                if row['state']==[0,6,1,1] and row['frame']>=3:
                    steady=check;break
        if row['state']==[0,6,1,1] and row['frame']>=4 and first is None:
            break
    return dict(initial_arc=hex(initial_arc),initial_frame=initial_frame,dt=dt,yaw=theta,position=pos,wall=wall,
                attachment=attachment,native_query_kind=kind,prediction=point,screen=screen,
                naive_idle_ray_error=math.dist(wrong,point),first_visible=first,first_stable=steady,
                visited=sorted(set(f.boundaries)))

def main():
    h=hud.Fixture()
    attaches=[((0.,0.,0.),(0.,0.,0.)),((21.,-5.,8.),(.1,.2,-.06))]
    profiles=[(0xb,0,1.,0.,(0.,0.,0.),5000,0),(0xb,16,1.,0.,(0.,0.,0.),900,0),
              (0x15,5,1.,0.,(100.,0.,100.),4000,0),(0x15,10,.5,.35,(200.,0.,150.),1800,1),
              (0xb,7,.5,-.4,(-150.,100.,20.),12000,1),(0x15,2,1.5,.25,(0.,0.,0.),4000,0),
              (0xb,18,1.,0.,(0.,0.,0.),450,0)]
    rows=[]
    for arc,frame,dt,yaw,pos,wall,a in profiles:
        r=simulate(arc,frame,dt,yaw,pos,wall,attaches[a],h);rows.append(r)
        print(hex(arc),dt,wall,'first',r['first_visible'] and r['first_visible']['pixel_error'],
              'stable',r['first_stable'] and r['first_stable']['pixel_error'],flush=True)
    r3=ROOT/'crm-p3-r3/animation-assets'
    report=dict(status='bounded resource and entry-path comparison',hand=HAND,rows=rows,
        source_sha256=sha(Path(__file__).read_bytes()),fixture_sha256=sha((HERE/'preview-r6-resource-probe.py').read_bytes()),
        wep04_resource_sha256=sha((r3/'anim-r3-wep04.udas').read_bytes()),
        pl00_skeleton_sha256=sha((r3/'anim-r3-pl00-skeleton.json').read_bytes()),
        limits=['Actual Switch 31CC60/31D440/31D7C0/31CE30/31DBB0/31DC50/3183F0/2E8750/2E8EF0/1D1980, bone transforms and WEP04 FCV are executed.',
                'No enemies, neutral aim, held aim button; no fire/reload or moving R6 aim. Sound, substrate collision plane and missing material are supplied fixture boundaries.',
                'The two weapon mount transforms are declared inputs, not captured from a Switch; a real feature must validate the live mount and model.',
                'Moving actor displacement, nonneutral lock, slopes, other weapons, different arm rigs and dynamic scene changes are outside this experiment.',
                'First stable means the first aimmotion state 00/06/01/01 with native Motion.frame>=3 after the three-frame blend. First visible can differ.'])
    (HERE/'preview-r6-resource-results.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')

if __name__=='__main__':main()
