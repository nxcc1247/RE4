"""Read-only original-table evidence and geometric framing candidates; no device IO."""
from pathlib import Path
import hashlib, json, math, struct, sys
sys.path.insert(0, r'D:\RE4\work\codex\pydeps')
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
ROOT=Path(__file__).parent
B=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
SHA=hashlib.sha256(B).hexdigest()
assert SHA=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
def add(a,b): return [x+y for x,y in zip(a,b)]
def sub(a,b): return [x-y for x,y in zip(a,b)]
def mul(a,k): return [x*k for x in a]
def dot(a,b): return sum(x*y for x,y in zip(a,b))
def cross(a,b): return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
def norm(a): return math.sqrt(dot(a,a))
def unit(a): return mul(a,1/norm(a))
def project(eye,target,point,fovy):
    forward=unit(sub(target,eye)); right=unit(cross(forward,[0,1,0])); up=cross(right,forward)
    delta=sub(point,eye); z=dot(delta,forward)
    return [dot(delta,right)/(z*math.tan(math.radians(fovy/2))*4/3),dot(delta,up)/(z*math.tan(math.radians(fovy/2))),z]
def envelope(foot_y=-100,head_y=1950,foot_radius=350,head_radius=150):
    # Explicit assumed body/animation bounds, not recovered skeleton limits.
    points=[]
    for y,r in ((foot_y,foot_radius),(head_y,head_radius)):
        points += [[r*math.cos(a*math.tau/72),y,r*math.sin(a*math.tau/72)] for a in range(72)]
    return points
ENV=envelope()
def evaluate(eye,target,fovy,points=ENV):
    pts=[project(eye,target,p,fovy) for p in points]
    ymin=min(p[1] for p in pts); ymax=max(p[1] for p in pts)
    xmin=min(p[0] for p in pts); xmax=max(p[0] for p in pts)
    return dict(bottom_margin=(1+ymin)/2,top_margin=(1-ymax)/2,left_margin=(1+xmin)/2,right_margin=(1-xmax)/2,
                body_height_fraction=(ymax-ymin)/2,min_depth=min(p[2] for p in pts),pitch_deg=math.degrees(math.atan2(target[1]-eye[1],math.hypot(target[0]-eye[0],target[2]-eye[2]))))
def p3(row):
    e0,e1,t=row['eye0'],row['eye1'],row['target']
    return add(e1,mul(sub(e0,e1),1.125))[:1]+[e1[1]+1.125*(e0[1]-e1[1])+100,e1[2]+1.125*(e0[2]-e1[2])], add(t,[0,100,0])
def horizontal_min(row,dmin,lower=900,lift=100):
    # Extend horizontal E0-E1 only. Do not move above-ground eye down through floor.
    e0,e1,t=row['eye0'],row['eye1'],row['target']
    dx,dz=e0[0]-e1[0],e0[2]-e1[2]; length=math.hypot(dx,dz)
    scale=max(1,dmin/length)
    eye=[e1[0]+dx*scale,e0[1]+lift,e1[2]+dz*scale]
    target=[t[0],t[1]-lower,t[2]]
    return eye,target
def radial_min(row,dmin,lower=900,lift=100):
    e0,e1,t=row['eye0'],row['eye1'],row['target']
    scale=max(1,dmin/math.hypot(e0[0],e0[2]))
    return [e0[0]*scale,e0[1]+lift,e0[2]*scale],[t[0],t[1]-lower,t[2]]
def centered(row,dmin,lift=100,center_y=1050):
    # Retain eye's shoulder/radial direction, center vertical ray on body center.
    e0,e1,t=row['eye0'],row['eye1'],row['target']
    scale=max(1,dmin/math.hypot(e0[0],e0[2]))
    eye=[e0[0]*scale,e0[1]+lift,e0[2]*scale]
    dh=math.hypot(t[0]-eye[0],t[2]-eye[2])
    # Signed distance from eye to origin along horizontal camera ray.
    body_distance=-(eye[0]*(t[0]-eye[0])+eye[2]*(t[2]-eye[2]))/dh
    target=[t[0],eye[1]+(center_y-eye[1])*dh/body_distance,t[2]]
    return eye,target
def ray_centered(row,dmin,lift=100,center_y=900,pitch=0,gain=1):
    # Preserve original view yaw. Retreat along its horizontal ray until root
    # has at least dmin horizontal depth; shoulder offset stays constant.
    e0,t=row['eye0'],row['target']
    dx,dz=t[0]-e0[0],t[2]-e0[2]; h=math.hypot(dx,dz)
    nx,nz=dx/h,dz/h
    d0=-(e0[0]*nx+e0[2]*nz); delta=max(0,dmin-d0)
    eye=[e0[0]-delta*nx,e0[1]+lift,e0[2]-delta*nz]
    target=[t[0],eye[1]+((center_y-eye[1])/(d0+delta)+pitch*gain)*(h+delta),t[2]]
    return eye,target
def record(base,g,r):
    a=base+g*0x108+r*0x2c; f=list(struct.unpack_from('<11f',B,a))
    return dict(address=f'{a:08X}',table=f'{base:08X}',group=g,row=r,raw=B[a:a+44].hex(),eye0=f[:3],eye1=f[3:6],target=f[6:9],roll=f[9],fovy=f[10])
rows=[record(base,g,r) for base,n in ((0xAE2AB0,16),(0xAE3C38,6)) for g in range(n) for r in range(6)]
neutral=[r for r in rows if r['row']==1 and r['fovy']>0]
for r in neutral:
    r['original_projection']=evaluate(r['eye0'],r['target'],r['fovy'])
    eye,t=p3(r);r['p3_projection']=evaluate(eye,t,r['fovy'])
    r['candidate_results']={}
    for d in (2100,2300,2500,2700,2900):
        for cy in (950,1000,1050,1100):
            eye,t=centered(r,d,center_y=cy)
            r['candidate_results'][f'centered_d{d}_c{cy}']={'eye':eye,'target':t,**evaluate(eye,t,r['fovy'])}
        for lower in (700,900,1100):
            eye,t=horizontal_min(r,d,lower=lower)
            r['candidate_results'][f'boom_d{d}_l{lower}']={'eye':eye,'target':t,**evaluate(eye,t,r['fovy'])}
meta={'original_sha256':SHA,'angles':'degrees','projection':'NDC Y up; margin as fraction of image height; native 27A140 matrix M11=cot(FOV/2), M00=M11/(4/3); later display crop/stretch not modeled',
      'assumed_envelope':{'foot_y':-100,'head_y':1950,'foot_horizontal_radius':350,'head_horizontal_radius':150,'rings':72,'limits_not_mesh_proven':True},
      'table_rows':rows,'neutral':neutral}
(ROOT/'framing-evidence.json').write_text(json.dumps(meta,indent=2)+'\n',encoding='utf-8')
cs=Cs(CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN)
spans=[('Camera base and table selector',0x17F40,0x18520),('Runtime scratch tables',0x18F30,0x19228),('Table initialization',0x19670,0x19A10),('Camera table choice and dispatch',0x19B20,0x19CE4),('View basis',0x19F40,0x1A020),('Projection dispatch: FOV G+168, aspect const6E8948=4/3',0xFE88,0xFF14),('Projection builder: M11=cot(FOV/2); M00=M11/aspect',0x27A140,0x27A1D0),('Selector helper 338A50',0x338A50,0x338B50)]
asm=['Original SHA256 '+SHA,'All addresses flat/module relative; IPS adds 0x100.']
for title,start,end in spans:
    asm+=['',title]
    asm += [f'{i.address:08X} {i.bytes.hex(" "):11} {i.mnemonic:8} {i.op_str}' for i in cs.disasm(B[start:end],start)]
(ROOT/'framing-original.asm.txt').write_text('\n'.join(asm)+'\n',encoding='utf-8')
for r in neutral:
    print(r['address'],r['eye0'],r['target'],r['fovy'],'original',round(r['original_projection']['bottom_margin'],3),'P3',round(r['p3_projection']['bottom_margin'],3))
for key in neutral[0]['candidate_results']:
    res=[r['candidate_results'][key] for r in neutral]
    print(key,'worstbottom',round(min(r['bottom_margin'] for r in res),3),'worsttop',round(min(r['top_margin'] for r in res),3),'default',[round(neutral[0]['candidate_results'][key][k],3) for k in ('bottom_margin','top_margin','body_height_fraction')])
