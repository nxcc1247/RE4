"""Execute frozen R2 / private R3 candidates through real17F40,18520,18990,
10940 and19CE0..19E10. Only lower geometry query families use analytic planes.
No shared R3 implementation, frozen R2 artifacts or device writes.
"""
from pathlib import Path
import sys,json,math,struct,hashlib,importlib.util
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from keystone import Ks,KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
O=Path(__file__).parent;R2=O.parent/'crm-p3-r2'
spec=importlib.util.spec_from_file_location('camera_r3_frozen_r2',R2/'test_p2_preservation.py')
old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
Scene,R,bits=old.Scene,old.R,old.bits
flat=old.ORIGINAL
def vec(b):return struct.unpack('<'+'f'*(len(b)//4),b)
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def norm(a):return math.sqrt(dot(a,a))
def unit(a):return [x/norm(a) for x in a]
def sub(a,b):return [x-y for x,y in zip(a,b)]
def transform(m,p):return tuple(sum(m[i*4+j]*p[j] for j in range(3))+m[i*4+3] for i in range(3))
def yaw(a,b):return math.atan2(b[0]-a[0],b[2]-a[2])
def angle(a):return (a+math.pi)%math.tau-math.pi
orig_symbols=json.loads((R2/'integrated-main-symbols.json').read_text())
sdk_symbols=json.loads((R2/'integrated-sdk-symbols.json').read_text())
aliases={k:orig_symbols[k] for k in ('crm_atan2f','crm_cosf','crm_sinf','crm_calc_offset','pitch_sdk_delta','follow_sdk_delta','follow_subsdk_delta')}
def assemble(sources,origin,aliases):
    symbols=dict(aliases);lines=[f'.equ {k},{v}' for k,v in aliases.items()];pc=origin
    for source in sources:
        for raw in source.splitlines():
            s=raw.split('//')[0].strip()
            if not s or s.startswith(('.text','.global','.p2align')):continue
            if ':' in s:
                label,s=s.split(':',1);symbols[label]=pc;lines.append(label+':');s=s.strip()
            if not s:continue
            if s.startswith('MAIN '):
                reg,offset,base=[v.strip() for v in s[5:].split(',')];offset=int(offset,0)
                if 0<=offset<=0xffffff and reg!=base:
                    lines.extend([f'add {reg},{base},#{offset>>12},lsl#12',f'add {reg},{reg},#{offset&4095}']);pc+=8
                else:
                    lines.extend([f'movz {reg},#{offset&65535}',f'movk {reg},#{offset>>16},lsl#16',f'add {reg},{base},{reg}']);pc+=12
                continue
            lines.append(s);pc+=4*(len(s[6:].split(',')) if s.startswith('.word ') else 1)
    code=bytes(Ks(KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN).asm('\n'.join(lines),addr=origin)[0])
    assert len(code)==pc-origin
    return code,symbols
def candidate(name):
    camera=(R2/'camera-p3.S').read_text()
    frame=(R2/'framing-main.S').read_text() if name=='r2' else (O/'orbit-r3-framing.S').read_text()
    if name in ('r3_upright','r3_full'):
        start=camera.index('camera_rotate:\n');end=camera.index('    // Temporarily override only the offset consumer.',start)
        camera=camera[:start]+(O/'camera-r3-upright.S').read_text()+'\n'+camera[end:]
    camera=camera.replace('// INSERT_R1_FRAMING',frame)
    sources=[(R2/'shared-main.S').read_text(),camera]+[(R2/n).read_text() for n in ('pitch-mainbridge.S','bridges-main.S','gyro-main.S')]
    if name=='r3_full':sources.append((O/'camera-r3-postcollision.S').read_text())
    code,symbols=assemble(sources,0x655850,aliases)
    assert len(code)<=1968,(name,len(code))
    if name=='r2':assert code==(R2/'integrated-main.bin').read_bytes()
    (O/f'camera-r3-{name}-main.bin').write_bytes(code)
    return code,symbols
CANDIDATES={name:candidate(name) for name in ('r2','r3_orbit','r3_upright','r3_full')}
SUBCODE,SUBSYMS=assemble([(R2/n).read_text() for n in ('aim-subsdk.S','moving-aim.S')]+[(O/'camera-r3-follow.S').read_text()],0x3418C8,{})
assert len(SUBCODE)<=1848
assert SUBSYMS['follow_camera']-SUBSYMS['aim_dispatch']==aliases['follow_subsdk_delta']
(O/'camera-r3-sub-candidate.bin').write_bytes(SUBCODE)

class Sim(Scene):
    def __init__(self,variant,planes=(),base=0x7100000000):
        self.variant=variant;self.planes=planes;self.casts=[];self.lower=[];self.native_counts={};self.resolved=None
        self.stop_pc=None
        super().__init__(base)
        code,self.symbols=CANDIDATES[variant]
        self.u.mem_write(base+0x655850,code)
        self.u.mem_write(base+0x260A9C,old.build.branch(0x260A9C,self.symbols['input_hook']))
        self.u.mem_write(base+0x19CCC,old.build.branch(0x19CCC,self.symbols['camera_hook'],True))
        if variant!='r2':self.u.mem_write(self.sub+0x3418C8,SUBCODE)
        if variant=='r3_full':self.u.mem_write(base+0x19CE0,old.build.branch(0x19CE0,self.symbols['camera_r3_postcollision'],True))
        self.put(base+0xB25E48,'Q',self.save+0x100);self.put(self.save+0x100,'f',100)
        self.put(base+0xB25E08,'Q',self.save+0x108);self.put(self.save+0x108,'Q',0)
        self.put(base+0xB25E70,'Q',base+0x1131718)
        self.put(base+0xB25D88,'Q',base+0x113B398)
        self.put(base+0xB25D78,'Q',base+0xB1AE08)
        self.frames=0
    def api_return(self,integer=None,fp=None):
        u=self.u;lr=u.reg_read(R.UC_ARM64_REG_LR)
        for i in range(18):u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),0xBAD00000+i)
        for i in list(range(8))+list(range(16,32)):u.reg_write(getattr(R,f'UC_ARM64_REG_Q{i}'),0xBADF00D)
        if integer is not None:u.reg_write(R.UC_ARM64_REG_X0,integer)
        if fp is not None:u.reg_write(R.UC_ARM64_REG_S0,bits(fp))
        u.reg_write(R.UC_ARM64_REG_PC,lr)
    def import_call(self,u,pc,size,data):
        if pc==self.stop_pc:u.emu_stop();return
        off=pc-self.b
        if off in (0x17F40,0x18520,0x18990,0x10940,0x2797A0,0x2A58B0):self.native_counts[hex(off)]=self.native_counts.get(hex(off),0)+1
        if off==0x10940:
            self.casts.append({'start':[self.sf(getattr(R,f'UC_ARM64_REG_S{i}')) for i in range(3)],
                               'end':[self.sf(getattr(R,f'UC_ARM64_REG_S{i}')) for i in range(3,6)]})
        if off==0x19CE0:self.resolved=vec(u.mem_read(self.stack+8,32))
        if off==0x317630:self.api_return(integer=0);return
        if off==0x6542A0:self.api_return(fp=math.acos(max(-1,min(1,self.sf(R.UC_ARM64_REG_S0)))));return
        if off in (0xC870,0x8330):self.api_return(integer=0);return
        if off==0xC4A0:
            hitptr,normalptr,startptr,endptr=[u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in range(4)]
            a,b=vec(u.mem_read(startptr,12)),vec(u.mem_read(endptr,12));hits=[]
            for n,d in self.planes:
                da=dot(n,a)-d;db=dot(n,b)-d
                # One-sided plane; starts outside the solid, end crosses inside.
                if da>=0 and db<0:hits.append((da/(da-db),n))
            hit=min(hits,key=lambda p:p[0]) if hits else None
            if hit:
                t,n=hit;point=[a[i]+t*(b[i]-a[i]) for i in range(3)]
                u.mem_write(hitptr,struct.pack('<3f',*point));u.mem_write(normalptr,struct.pack('<3f',*n))
            self.lower.append({'hit':bool(hit),'start':a,'end':b,'t':hit[0] if hit else None})
            self.api_return(integer=int(bool(hit)));return
        return super().import_call(u,pc,size,data)
    def execute(self,start,stop):
        # Explicit PC stop also works when a previous longer native continuation
        # translated a Unicorn block containing this intermediate address.
        self.stop_pc=self.b+stop
        return super().execute(start,stop)
    def native_base(self,yaw_,normal,anchor=(0,0,0)):
        c,s=math.cos(yaw_),math.sin(yaw_)
        matrix=[c,0,s,anchor[0],0,1,0,anchor[1],-s,0,c,anchor[2]]
        self.u.mem_write(self.q+0x1E0,struct.pack('<12f',*matrix))
        self.put(self.q+0x27C,'h',0);self.put(self.q+0x27E,'h',0);self.put(self.q+0x280,'I',8)
        self.put(self.q+0x210,'Q',self.save+0x200);self.u.mem_write(self.save+0x200,struct.pack('<3f',*normal))
        self.put(self.q+0x278,'f',1);self.put(self.b+0xAE4370,'f',1)
        self.seed_registers();self.u.reg_write(R.UC_ARM64_REG_X0,self.q);self.u.reg_write(R.UC_ARM64_REG_X1,self.stack+0x58)
        self.u.reg_write(R.UC_ARM64_REG_LR,self.b+0x17F3C)
        self.stop_pc=self.b+0x17F3C
        self.u.emu_start(self.b+0x17F40,self.b+0x17F3C,count=20000)
        assert self.u.reg_read(R.UC_ARM64_REG_SP)==self.stack
        result=vec(self.u.mem_read(self.stack+0x58,48))
        return result
    def frame(self,*,ry=0,rx=0,axes=(0,0),held=0,normal=(0,1,0),anchor=(0,0,0),init=False):
        self.casts=[];self.lower=[]
        self.input(axes=axes,held=held,rx=rx,ry=ry)
        native_matrix=self.native_base(self.get(self.p+0xB4,'f'),normal,anchor)
        self.put(self.q+0x274,'f',.1);self.put(self.q+0x270,'f',0)
        self.seed_registers();self.u.reg_write(R.UC_ARM64_REG_X0,self.q);self.u.reg_write(R.UC_ARM64_REG_X1,self.stack+0x28)
        self.u.reg_write(R.UC_ARM64_REG_X19,self.q);self.u.reg_write(R.UC_ARM64_REG_X20,self.p)
        saved={i:self.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in range(18,30)}
        self.execute(0x19CCC,0x19CD0)
        for i,value in saved.items():assert self.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}'))==value
        matrix=vec(self.u.mem_read(self.stack+0x58,48));offset=vec(self.u.mem_read(self.stack+0x28,44))
        desired_eye=transform(matrix,offset[:3]);desired_target=transform(matrix,offset[6:9])
        if self.variant in ('r3_upright','r3_full') and not held:
            assert abs(matrix[1])+abs(matrix[9])+abs(matrix[4])+abs(matrix[6])<1e-7
            assert matrix[5]==1 and tuple(matrix[i] for i in (3,7,11))==tuple(native_matrix[i] for i in (3,7,11))
        if init:self.put(self.q+0x222,'B',1)
        self.seed_registers();self.u.reg_write(R.UC_ARM64_REG_X19,self.q);self.u.reg_write(R.UC_ARM64_REG_X20,self.p)
        self.stop_pc=self.b+0x19E10
        self.u.emu_start(self.b+0x19CD0,self.b+0x19E10,count=100000)
        assert self.u.reg_read(R.UC_ARM64_REG_PC)==self.b+0x19E10
        eye=vec(self.u.mem_read(self.q+0xA4,12));target=vec(self.u.mem_read(self.q+0xB0,12))
        assert all(math.isfinite(v) for v in eye+target)
        self.u.mem_write(self.g+0x14C,struct.pack('<3f',*eye));self.u.mem_write(self.g+0x158,struct.pack('<3f',*target))
        self.frames+=1
        resolved_eye=transform(matrix,self.resolved[:3]);resolved_target=transform(matrix,self.resolved[3:6])
        commanded_yaw=self.get(self.state+0x14,'f')+yaw(offset[:3],offset[6:9])
        return {'desired_yaw':yaw(desired_eye,desired_target),'resolved_yaw':yaw(resolved_eye,resolved_target),
                'published_yaw':yaw(eye,target),'desired_eye':desired_eye,'desired_target':desired_target,
                'published_eye':eye,'published_target':target,'native_matrix':native_matrix,'matrix':matrix,
                'offset':offset,'cast_count':len(self.casts),'hit_count':sum(v['hit'] for v in self.lower),
                'yaw_error_deg':math.degrees(angle(yaw(eye,target)-yaw(desired_eye,desired_target))),
                'post_x_filter_error_deg':math.degrees(angle(yaw(eye,target)-yaw(resolved_eye,resolved_target))),
                'precollision_heading_error_deg':math.degrees(angle(yaw(desired_eye,desired_target)-commanded_yaw)),
                'player_yaw':self.get(self.p+0xB4,'f'),'held_base_yaw':self.get(self.state+0x14,'f'),
                'held_pitch':self.get(self.pitch_state,'f')}

def run():
    (O/'camera-r3-simulation-results.json').write_text(json.dumps({'passed':False,'status':'running'})+'\n')
    records=[]
    scenarios=[('open',()),('back_wall',(((0,0,1),-700),)),('oblique_wall',((unit((.6,0,.8)),-700),)),
               ('up_slope',((unit((0,1,.4)),0),)),('up_slope_look_up',((unit((0,1,.4)),0),)),
               ('side_slope_look_up',((unit((.4,1,0)),0),)),('changing_base_normal_walk',()),
               ('back_wall_walk',(((0,0,1),-700),))]
    for variant in CANDIDATES:
        for scenario,planes in scenarios:
            s=Sim(variant,planes)
            normal=unit((0,1,.4)) if scenario.startswith('up_slope') else unit((.4,1,0)) if scenario=='side_slope_look_up' else (0,1,0)
            frames=[]
            warmup=40 if scenario.endswith('look_up') else 10
            for k in range(120):
                currentnormal=unit((.3*math.sin(k*.047),1,.4*math.sin(k*.061))) if scenario=='changing_base_normal_walk' else normal
                anchor=(k*12.,0,k*8.) if scenario=='changing_base_normal_walk' else (k*12.,0,0) if scenario=='back_wall_walk' else (0,0,0)
                axes=(0,63) if scenario.endswith('walk') else (0,0)
                frames.append(s.frame(rx=0 if k<warmup else 40,ry=63 if scenario.endswith('look_up') and k<30 else 0,
                    axes=axes,normal=currentnormal,anchor=anchor,init=k==0))
            if variant=='r3_full':assert max(abs(f['yaw_error_deg']) for f in frames[warmup:])<.001,(variant,scenario)
            records.append({'variant':variant,'scenario':scenario,'frames':frames,'native_counts':s.native_counts})
    # Gate-failed post-collision hook must reproduce unmodified original output,
    # including native X smoothing; these paired runs use the same geometry.
    fallback=[]
    for held in (16,0x51):
        a=Sim('r2',(((0,0,1),-700),));b=Sim('r3_full',(((0,0,1),-700),))
        for k in range(12):
            ra=a.frame(held=held,init=k==0);rb=b.frame(held=held,init=k==0)
            assert ra['published_eye']==rb['published_eye'] and ra['published_target']==rb['published_target']
        fallback.append({'held':held,'frames':12,'published_points_identical':True})
    output={'passed':True,'scope':'Actual17F40/18520/18990/10940/19CE0 publication; analytic lower geometry-family doubles',
            'main_candidate_bytes':{n:len(c[0]) for n,c in CANDIDATES.items()},'sub_candidate_bytes':len(SUBCODE),
            'records':records,'fallback_cases':fallback,
            'candidate_source_sha256':{n:hashlib.sha256((O/n).read_bytes()).hexdigest() for n in
                ('camera-r3-upright.S','orbit-r3-framing.S','camera-r3-postcollision.S','camera-r3-follow.S','camera-r3-simulation.py')},
            'original_sha256':hashlib.sha256(flat).hexdigest(),
            'limits':['Planes replace first lower query family C4A0; C870/8330 report no hit; not actual room meshes.',
                      '317630 returns0;337140 room category0;math/memcpy imports are API doubles.',
                      'Published QFPS eye/target is copied to G by the harness instead of full outer camera dispatcher.',
                      'No Switch scheduling, occluder mesh, collision-face edge/corner or display cropping emulated.']}
    summary=[]
    for r in records:
        f=r['frames'][40 if r['scenario'].endswith('look_up') else 10:]
        summary.append({'variant':r['variant'],'scenario':r['scenario'],
            'max_yaw_error_deg':max(abs(a['yaw_error_deg']) for a in f),
            'max_post_x_filter_error_deg':max(abs(a['post_x_filter_error_deg']) for a in f),
            'max_precollision_heading_error_deg':max(abs(a['precollision_heading_error_deg']) for a in f),
            'hit_frames':sum(a['hit_count']>0 for a in f),
            'max_published_yaw_step_deg':max(abs(math.degrees(angle(b['published_yaw']-a['published_yaw']))) for a,b in zip(f,f[1:]))})
    output['summary']=summary
    (O/'camera-r3-simulation-results.json').write_text(json.dumps(output,indent=2)+'\n')
    print(json.dumps({'passed':True,'main_candidate_bytes':output['main_candidate_bytes'],'summary':summary},indent=2))
if __name__=='__main__':run()
