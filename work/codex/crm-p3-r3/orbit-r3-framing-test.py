"""Execute orbit-r3-framing.S over original 20 pose tables and document geometry.
No native/game API calls or collision/rendering are simulated by this test.
"""
from pathlib import Path
import hashlib,json,math,struct,sys
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from keystone import Ks,KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_MEM_WRITE
from unicorn.arm64_const import *
O=Path(__file__).parent;ENTRY=0x100000;STOP=0x100800;DATA=0x200000
source=(O/'orbit-r3-framing.S').read_text()
assembly=f'.equ camera_pose_done,{STOP}\n.equ camera_follow,{STOP}\n'+'\n'.join(x.split('//')[0] for x in source.splitlines())
code=bytes(Ks(KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN).asm(assembly,addr=ENTRY)[0])
(O/'orbit-r3-framing.bin').write_bytes(code)
(O/'orbit-r3-framing.asm.txt').write_text('\n'.join(f'{i.address:08X} {i.bytes.hex()} {i.mnemonic} {i.op_str}' for i in Cs(CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN).disasm(code,ENTRY))+'\n')
raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
assert hashlib.sha256(raw).hexdigest()=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
def f32(x):return struct.unpack('<f',struct.pack('<f',x))[0]
def bits(x):return struct.unpack('<I',struct.pack('<f',x))[0]
RADIUS=f32(2400/math.sqrt(1-.35**2));PIVOT=1450.0
assert bits(RADIUS)==0x452020CF
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def sub(a,b):return [x-y for x,y in zip(a,b)]
def unit(v):
    r=math.sqrt(dot(v,v));return [x/r for x in v]
def cross(a,b):return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
def rotate(row,a):
    out=row.copy();s,c=math.sin(a),math.cos(a)
    for i in (0,3,6):out[i],out[i+2]=f32(row[i]*c+row[i+2]*s),f32(-row[i]*s+row[i+2]*c)
    return out
def interpolated(rows,p):
    edge=rows[0 if p>=0 else 2]
    # Native18520 interpolates the vectors; middle row owns roll and FOV.
    return [f32(a*(1-abs(p))+b*abs(p)) for a,b in zip(rows[1][:9],edge[:9])]+rows[1][9:]
def reference(row,p):
    n=unit([row[6]-row[0],row[8]-row[2]])
    axial=row[0]*n[0]+row[2]*n[1]
    lateral=[row[0]-axial*n[0],row[2]-axial*n[1]]
    s=(f32(.65) if p>=0 else .5)*p+f32(-.35)
    d=RADIUS*math.sqrt(1-s*s)
    out=row.copy();out[:3]=[lateral[0]-n[0]*d,PIVOT-RADIUS*s,lateral[1]-n[1]*d]
    out[6:9]=[lateral[0],PIVOT,lateral[1]];out[3:6]=out[6:9]
    return out
class Runner:
    def __init__(self):
        self.u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);self.u.mem_map(ENTRY,0x1000);self.u.mem_map(DATA,0x1000)
        self.u.mem_write(ENTRY,code);self.writes=[];self.calls=0
        self.u.hook_add(UC_HOOK_MEM_WRITE,self.write)
    def write(self,u,access,a,n,v,data):self.writes.append((a,n))
    def run(self,row,p,unchanged=False):
        self.calls+=1;u=self.u;payload=struct.pack('<11f',*row)
        u.mem_write(DATA,payload);u.mem_write(DATA+44,b'POSTMARK');self.writes=[]
        saved={}
        for i in range(31):
            val=DATA if i==23 else 0x1111000000000000+i
            u.reg_write(globals()[f'UC_ARM64_REG_X{i}'],val);saved[i]=val
        for i in range(32):u.reg_write(globals()[f'UC_ARM64_REG_Q{i}'],0xAAAABBBBCCCCDDDD0000000000000000+i)
        u.reg_write(UC_ARM64_REG_S0,bits(p));u.reg_write(UC_ARM64_REG_SP,0x300000)
        u.emu_start(ENTRY,STOP,count=200)
        assert u.reg_read(UC_ARM64_REG_PC)==STOP
        for i,val in saved.items():
            if i not in (9,16,17):assert u.reg_read(globals()[f'UC_ARM64_REG_X{i}'])==val,('x',i)
        for i in range(8,32):assert u.reg_read(globals()[f'UC_ARM64_REG_Q{i}'])==0xAAAABBBBCCCCDDDD0000000000000000+i,('v',i)
        assert u.reg_read(UC_ARM64_REG_SP)==0x300000
        out=bytes(u.mem_read(DATA,44));values=list(struct.unpack('<11f',out))
        assert u.mem_read(DATA+44,8)==b'POSTMARK'
        if unchanged:
            assert out==payload and not self.writes
            return values
        assert out[12:24]==out[24:36] and out[36:44]==payload[36:44]
        assert all(DATA<=a and a+n<=DATA+36 for a,n in self.writes)
        expected=reference(row,p)
        assert all(math.isclose(a,b,rel_tol=2e-6,abs_tol=.003) for a,b in zip(values,expected)),(row,p,values,expected)
        assert all(math.isfinite(v) for v in values)
        oldn=unit([row[6]-row[0],row[8]-row[2]])
        newn=unit([values[6]-values[0],values[8]-values[2]])
        assert max(abs(a-b) for a,b in zip(oldn,newn))<2e-6
        oldside=row[0]*oldn[1]-row[2]*oldn[0]
        newside=values[0]*newn[1]-values[2]*newn[0]
        assert abs(oldside-newside)<.003
        assert abs(dot(values[6:9:2],oldn))<.003
        assert abs(math.sqrt(dot(sub(values[6:9],values[:3]),sub(values[6:9],values[:3])))-RADIUS)<.003
        assert values[7]==PIVOT
        return values

def project(row,point):
    eye=row[:3];target=row[6:9];fwd=unit(sub(target,eye));right=unit(cross(fwd,[0,1,0]));up=cross(right,fwd)
    delta=sub(point,eye);z=dot(delta,fwd);t=math.tan(math.radians(row[10]/2))
    return [dot(delta,right)/(z*t*4/3),dot(delta,up)/(z*t),z]
def envelope(row,foot=0,head=1900,fr=300,hr=150,lag=0):
    eye=row[:3];fwd=unit(sub(row[6:9],eye));right=unit(cross(fwd,[0,1,0]));up=cross(right,fwd)
    t=math.tan(math.radians(row[10]/2));xs=[];ys=[];depths=[]
    for y,r in ((foot,fr+lag),(head,hr+lag)):
        for a in range(72):
            x=r*math.cos(a*math.tau/72)-eye[0];dy=y-eye[1];z=r*math.sin(a*math.tau/72)-eye[2]
            depth=x*fwd[0]+dy*fwd[1]+z*fwd[2]
            xs.append((x*right[0]+dy*right[1]+z*right[2])/(depth*t*4/3))
            ys.append((x*up[0]+dy*up[1]+z*up[2])/(depth*t));depths.append(depth)
    return {'bottom':(1+min(ys))/2,'top':(1-max(ys))/2,'left':(1+min(xs))/2,'right':(1-max(xs))/2,'min_depth':min(depths)}
runner=Runner();geometry=[];neutral_heights=[];worststep=0;centermax=[0,0];miny=math.inf;maxy=-math.inf
summary={kind:{m:math.inf for m in ('bottom','top','left','right','min_depth')}
         for kind in ('nominal','nominal_lag272','stress_lag272')}
table_addresses=[];pitches=[f32(i/100) for i in range(-100,101)]
yaws=[-math.pi,-2.1,-.7,0,.37,math.pi/2,2.7,math.pi]
for table,count in ((0xAE2AB0,15),(0xAE3C38,5)):
    for group in range(count):
        addr=table+group*0x108;table_addresses.append(hex(addr))
        rows=[list(struct.unpack_from('<11f',raw,addr+i*44)) for i in range(3)]
        previous=None;angles=[]
        for p in pitches:
            row=interpolated(rows,p)
            for yaw in yaws:
                out=runner.run(rotate(row,yaw),p)
                pivot_screen=project(out,[0,PIVOT,0])
                assert abs(pivot_screen[1])<2e-6 and abs(pivot_screen[0])<1
                centermax[0]=max(centermax[0],abs(pivot_screen[0]));centermax[1]=max(centermax[1],abs(pivot_screen[1]))
                miny=min(miny,out[1]);maxy=max(maxy,out[1])
                if yaw==0:
                    angles.append(math.degrees(math.atan2(out[7]-out[1],math.hypot(out[6]-out[0],out[8]-out[2]))))
                    if previous is not None:
                        worststep=max(worststep,math.sqrt(dot(sub(out[:3],previous[:3]),sub(out[:3],previous[:3]))))
                    previous=out
                    envelopes={'nominal':envelope(out),'nominal_lag272':envelope(out,lag=272),
                               'stress_lag272':envelope(out,-100,1950,350,150,272)}
                    for kind,metrics in envelopes.items():
                        for metric,v in metrics.items():summary[kind][metric]=min(summary[kind][metric],v)
                    if abs(round(p*10)-p*10)<1e-5:
                        geometry.append({'table':hex(addr),'p':p,'eye':out[:3],'anchor':out[3:6],'target':out[6:9],
                            'pivot_screen_ndc':pivot_screen[:2],'head_center_ndc':project(out,[0,1900,0])[:2],
                            'feet_center_ndc':project(out,[0,0,0])[:2],
                            'collision_segment_length':math.sqrt(dot(sub(out[:3],out[3:6]),sub(out[:3],out[3:6]))),
                            **envelopes})
        assert all(a<b for a,b in zip(angles,angles[1:])),(addr,angles)
        neutral=runner.run(rows[1],0)
        n=unit([neutral[6]-neutral[0],neutral[8]-neutral[2]])
        assert abs(-(neutral[0]*n[0]+neutral[2]*n[1])-2400)<.003
        oldn=unit([rows[1][6]-rows[1][0],rows[1][8]-rows[1][2]])
        olddepth=max(3000,-(rows[1][0]*oldn[0]+rows[1][2]*oldn[1]))
        assert abs(2400/olddepth-.8)<1e-9
        neutral_heights.append({'table':hex(addr),'r2_neutral_eye':2058.807373046875,
                               'r3_eye':neutral[1],'difference':neutral[1]-2058.807373046875})
        assert neutral[1]>2058.807373046875
        # Actual held-input trajectory including direction reversal and release.
        p=0.;last=None
        for velocity in [.035]*40+[0.]*120+[-.035]*70+[0.]*120:
            p=f32(max(-1,min(1,p+velocity)));out=runner.run(interpolated(rows,p),p)
            if velocity==0 and last is not None:assert out==last
            last=out
nominal=list(struct.unpack_from('<11f',raw,0xAE2ADC))
for p in (math.nan,math.inf,-math.inf,1.0001,-1.0001):runner.run(nominal,p,True)
for row in (nominal[:6]+nominal[:3]+nominal[9:],
            [math.nan]+nominal[1:],[math.inf]+nominal[1:],[1e30]+nominal[1:]):runner.run(row,0,True)
for p in (-0.,1e-20,-1e-20):runner.run(nominal,p)
neutral_summary={kind:{m:min(q[kind][m] for q in geometry if q['p']==0) for m in ('bottom','top','left','right')}
                 for kind in summary}
result={'passed':True,'source_sha256':hashlib.sha256(source.encode()).hexdigest(),'binary_sha256':hashlib.sha256(code).hexdigest(),
        'code_bytes':len(code),'delta_vs_r2_204':len(code)-204,'executed_cases':runner.calls,
        'tables':table_addresses,'pitch_samples':201,'yaw_samples':yaws,'held_path_frames_per_table':350,
        'envelope_sampling':{'pitch_samples_per_table':201,'ring_samples':72,'compact_geometry_records_pitch_step':.1},
        'dependencies':'Only scalar AArch64 arithmetic, two FSQRT; no external BL, state or stack.',
        'radius':RADIUS,'pivot_y':PIVOT,'neutral_depth':2400,'r2_reference_neutral_depth':2700,
        'neutral_depth_ratio':2400/2700,'neutral_eye_y':PIVOT-RADIUS*f32(-.35),
        'neutral_height_comparison_by_table':neutral_heights,
        'eye_y_range':[miny,maxy],'angle_range_degrees':[math.degrees(math.asin(-.85)),math.degrees(math.asin(.3))],
        'max_body_pivot_abs_ndc':centermax,'max_eye_step_for_pitch_0_01':worststep,
        'all_pitch_minimum_margin_summary':summary,'neutral_minimum_margin_summary':neutral_summary,
        'geometry':geometry,
        'assumptions':{'nominal_envelope':[0,1900,300,150],'stress_envelope':[-100,1950,350,150],
            'projection_aspect':4/3,'fovy':'unchanged original row','follow_lag_radius_stress':272},
        'limits':['Original18520 interpolation modeled, not executed here; parent owns integrated actual-native test.',
                  'No mesh bounds, final display crop/stretch, terrain, occlusion or collision solver simulated.',
                  'Target body pivot stays onscreen; that is not a guarantee that all shoes/head/extremities fit every pitch or lag.',
                  'E1 is intentionally equal to Target; native collision still shortens the boom; collision geometry is tested separately.',
                  'Only 20 static original pose tables and upright yaw rotation modeled; dynamic stage tables/base tilt are not exhaustive.']}
(O/'orbit-r3-framing-results.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items() if k not in ('geometry','tables')},indent=2))
