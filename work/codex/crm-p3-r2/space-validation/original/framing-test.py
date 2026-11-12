"""Execute framing-main.S and evaluate an explicitly assumed running envelope."""
from pathlib import Path
import hashlib,json,math,struct,sys
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from keystone import Ks,KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_MEM_WRITE
from unicorn.arm64_const import *
O=Path(__file__).parent; ENTRY=0x100000; STOP=0x100800; DATA=0x200000
source=(O/'framing-main.S').read_text()
asm=f'.equ camera_pose_done,{STOP:#x}\n'+'\n'.join(l.split('//')[0] for l in source.splitlines())
code=bytes(Ks(KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN).asm(asm,addr=ENTRY)[0]);assert len(code)==180
(O/'framing-main.bin').write_bytes(code)
(O/'framing-main.asm.txt').write_text('\n'.join(f'{i.address:08X} {i.mnemonic} {i.op_str}' for i in Cs(CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN).disasm(code,ENTRY))+'\n')
orig=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes(); assert hashlib.sha256(orig).hexdigest()=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
def f32(x):return struct.unpack('<f',struct.pack('<f',x))[0]
def bits(x):return struct.unpack('<I',struct.pack('<f',x))[0]
def add(a,b):return [x+y for x,y in zip(a,b)]
def sub(a,b):return [x-y for x,y in zip(a,b)]
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def unit(a):return [x/math.sqrt(dot(a,a)) for x in a]
def cross(a,b):return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
def reference(row,p):
    ex,ey,ez=row[:3];tx,ty,tz=row[6:9]
    dx,dz=tx-ex,tz-ez;h=math.hypot(dx,dz);nx,nz=dx/h,dz/h
    d0=-(ex*nx+ez*nz);delta=max(0,3000-d0);new=row.copy()
    new[:3]=[ex-delta*nx,ey+100,ez-delta*nz]
    new[7]=ey+100+((900-(ey+100))/(d0+delta)+p)*(h+delta)
    return new
def rotate(row,angle):
    out=row.copy();s,c=math.sin(angle),math.cos(angle)
    for i in (0,3,6):out[i],out[i+2]=f32(row[i]*c+row[i+2]*s),f32(-row[i]*s+row[i+2]*c)
    return out
class Runner:
    def __init__(self):
        self.u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);self.u.mem_map(ENTRY,0x1000);self.u.mem_map(DATA,0x1000)
        self.u.mem_write(ENTRY,code);self.writes=[];self.u.hook_add(UC_HOOK_MEM_WRITE,self.write)
    def write(self,u,access,a,n,v,data):self.writes.append((a,n))
    def run(self,row,p,unchanged=False):
        u=self.u;payload=struct.pack('<11f',*row);u.mem_write(DATA,payload);self.writes=[]
        before={}
        for i in range(31):
            v=DATA if i==23 else 0x1111000000000000+i;u.reg_write(globals()[f'UC_ARM64_REG_X{i}'],v);before[i]=v
        for i in range(32):u.reg_write(UC_ARM64_REG_Q0+i,0xAAAABBBBCCCCDDDD0000000000000000+i)
        u.reg_write(UC_ARM64_REG_S0,bits(p));u.reg_write(UC_ARM64_REG_SP,0x300000)
        u.emu_start(ENTRY,STOP,count=200)
        assert u.reg_read(UC_ARM64_REG_PC)==STOP
        for i,v in before.items():
            if i not in (9,16,17):assert u.reg_read(globals()[f'UC_ARM64_REG_X{i}'])==v,('x',i)
        for i in range(8,32):assert u.reg_read(UC_ARM64_REG_Q0+i)==0xAAAABBBBCCCCDDDD0000000000000000+i,('v',i)
        assert u.reg_read(UC_ARM64_REG_SP)==0x300000
        out=bytes(u.mem_read(DATA,44));res=list(struct.unpack('<11f',out))
        if unchanged:assert out==payload and not self.writes
        else:
            assert out[12:28]==payload[12:28] and out[32:]==payload[32:]
            assert all((DATA<=a and a+n<=DATA+12) or (a==DATA+28 and n==4) for a,n in self.writes)
            ref=reference(row,p)
            for a,b in zip(res,ref):assert math.isclose(a,b,rel_tol=2e-6,abs_tol=0.004),(a,b,row,p)
            assert all(math.isfinite(v) for v in res)
            old_h=unit([row[6]-row[0],row[8]-row[2]])
            new_h=unit([res[6]-res[0],res[8]-res[2]])
            assert max(abs(a-b) for a,b in zip(old_h,new_h))<2e-6
            assert -(res[0]*new_h[0]+res[2]*new_h[1])>=2999.99
        return res
runner=Runner();tested=0;geometry=[];pitch_ranges=[]
def projection(row,foot_y,head_y,foot_radius,head_radius,lag=0):
    eye=row[:3];target=row[6:9];forward=unit(sub(target,eye));right=unit(cross(forward,[0,1,0]));up=cross(right,forward)
    t=math.tan(math.radians(row[10]/2));projs=[]
    for y,r in ((foot_y,foot_radius+lag),(head_y,head_radius+lag)):
        for a in range(720):
            point=[r*math.cos(a*math.tau/720),y,r*math.sin(a*math.tau/720)]
            delta=sub(point,eye);z=dot(delta,forward)
            projs.append((dot(delta,right)/(z*t*4/3),dot(delta,up)/(z*t)))
    ymin,ymax=min(p[1] for p in projs),max(p[1] for p in projs)
    xmin,xmax=min(p[0] for p in projs),max(p[0] for p in projs)
    return dict(bottom=(1+ymin)/2,top=(1-ymax)/2,left=(1+xmin)/2,right=(1-xmax)/2,height_fraction=(ymax-ymin)/2)
for base,n in ((0xAE2AB0,15),(0xAE3C38,5)):
    for g in range(n):
        rows=[list(struct.unpack_from('<11f',orig,base+g*0x108+i*44)) for i in range(3)]
        angles=[]
        for step in range(-10,11):
            p=f32(step/10);edge=rows[0 if p>0 else 2]
            row=[f32(a*(1-abs(p))+b*abs(p)) for a,b in zip(rows[1],edge)]
            for angle in (0,0.37,math.pi/2,math.pi):
                out=runner.run(rotate(row,angle),p);tested+=1
                if angle==0:angles.append(math.degrees(math.atan2(out[7]-out[1],math.hypot(out[6]-out[0],out[8]-out[2]))))
        assert all(a<b for a,b in zip(angles,angles[1:])),(hex(base+g*0x108),angles)
        pitch_ranges.append({'neutral_address':hex(base+g*0x108+44),'pitch_degrees':angles})
        neutral=runner.run(rows[1],0);tested+=1
        geometry.append({'neutral_address':hex(base+g*0x108+44),'original':rows[1],'framed':neutral,
                         'assumed_nominal_no_lag':projection(neutral,0,1900,300,150),
                         'assumed_nominal_lag272':projection(neutral,0,1900,300,150,272),
                         'stress_lag272':projection(neutral,-100,1950,350,150,272)})
nominal=list(struct.unpack_from('<11f',orig,0xAE2ADC))
for p in (float('nan'),float('inf'),float('-inf'),1.0001,-1.0001):runner.run(nominal,p,True);tested+=1
for row in (nominal[:6]+nominal[:3]+nominal[9:],
            [float('nan')]+nominal[1:], [float('inf')]+nominal[1:],
            [1e30]+nominal[1:], [0,1700,0]+nominal[3:6]+[0,1000,0]+nominal[9:]):
    runner.run(row,0,True);tested+=1
for p in (-0.0,1e-20,-1e-20):runner.run(nominal,p);tested+=1
summary={}
for k in ('assumed_nominal_no_lag','assumed_nominal_lag272','stress_lag272'):
    summary[k]={m:min(r[k][m] for r in geometry) for m in ('bottom','top','left','right')}
result={'code_bytes':len(code),'code_sha256':hashlib.sha256(code).hexdigest(),'source_sha256':hashlib.sha256(source.encode()).hexdigest(),
        'executed_cases':tested,'real_instructions':True,'native18520_not_executed_here':True,
        'test_scope':'native table interpolation modeled; actual framing instructions executed; gate/18520/collision/pitch token contract integrated by root',
        'passed':True,'nominal_envelope_assumed':{'foot_y':0,'head_y':1900,'foot_radius':300,'head_radius':150},
        'lag_bound':'movement_gate confirmed +/-192 each world X/Z; rounded Euclidean bound272',
        'stress_envelope_assumed':{'foot_y':-100,'head_y':1950,'foot_radius':350,'head_radius':150},
        'minimum_margin_summary':summary,'geometry':geometry,'pitch_ranges':pitch_ranges}
(O/'framing-results.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in result.items() if k not in ('geometry','pitch_ranges')},indent=2))
