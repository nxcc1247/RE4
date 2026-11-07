"""R2 composed orbit camera: real patched input/camera + SDK/subSDK bridges.
Executes original18520, matrix/vector routines and original18990 until the
FIRST native10940 collision query. Only math/memcpy/room lookup are doubles.
No game room geometry, full collision response or hardware rendering claimed.
"""
from pathlib import Path
import hashlib,json,math,struct
from test_p2_preservation import Scene,R,HERE,ORIGINAL,bits,f32,SYMBOLS

LAYOUT=json.loads((HERE/'layout.json').read_text())
assert all(v['remaining']>=0 for v in LAYOUT.values()),LAYOUT
SDK_SYMBOLS=json.loads((HERE/'integrated-sdk-symbols.json').read_text())
SUB_SYMBOLS=json.loads((HERE/'integrated-subsdk0-symbols.json').read_text())
def vec(b):return struct.unpack('<'+'f'*(len(b)//4),b)
def close(a,b,tol=.004):assert max(abs(x-y) for x,y in zip(a,b))<tol,(a,b)
def transform(m,v):return tuple(sum(m[4*i+j]*v[j] for j in range(3))+m[4*i+3] for i in range(3))
def framed(native,p):
    a=list(native);h=math.hypot(a[6]-a[0],a[8]-a[2]);nx=(a[6]-a[0])/h;nz=(a[8]-a[2])/h
    axial=a[0]*nx+a[2]*nz;lx=a[0]-axial*nx;lz=a[2]-axial*nz
    radius=struct.unpack('<f',struct.pack('<I',0x453424e9))[0]
    sine=p*(f32(.65) if p>=0 else .5)+f32(-.35)
    depth=radius*math.sqrt(1-sine*sine)
    a[0]=lx-depth*nx;a[1]=1050-radius*sine;a[2]=lz-depth*nz
    a[6]=lx;a[7]=1050.;a[8]=lz
    return a

class Integrated(Scene):
    def __init__(self,base):
        self.native_offsets=[];self.native_instructions=0;self.inverse_calls=0
        self.follow_calls=[];self.follow_bridge_calls=0;self.ray=None;self.clear_after_native=False
        self.native_pitch=0
        super().__init__(base)
        self.put(base+0xB25E48,'Q',self.save+0x100)
        self.put(self.save+0x100,'f',100)
    def import_call(self,u,a,size,data):
        off=a-self.b
        if off==0x18988:
            self.native_offsets.append(bytes(u.mem_read(self.stack+0x28,44)))
            if self.clear_after_native:
                self.put(self.pitch_state+4,'I',0);self.put(self.follow_state+12,'I',0)
        if off==0x2797A0:self.inverse_calls+=1
        if 0x18520<=off<0x18990 or 0x2797A0<=off<0x279E98 or 0x2A5850<=off<0x2A58AC:
            self.native_instructions+=1
        if a==self.sdk+SDK_SYMBOLS['sdk_follow_bridge']:self.follow_bridge_calls+=1
        if a==self.sub+SUB_SYMBOLS['follow_camera']:
            args=[u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in range(7)]
            assert args[:5]==[self.stack+0x58,self.stack+0x28,self.follow_state,self.b+0x2797A0,self.p],args
            assert args[5]==0
            self.follow_calls.append({'reset':args[6],'dt':self.sf(R.UC_ARM64_REG_S0)})
        if off==0x10940:
            self.ray=tuple(self.sf(getattr(R,f'UC_ARM64_REG_S{i}')) for i in range(6))
            u.emu_stop();return
        return super().import_call(u,a,size,data)
    def frame(self,*,anchor=(12.,23.,34.),ry=0,rx=0,mode=0,invert=False,dt=1.,
              yaw=.5,tilt=0.,native_pitch=0.,relative=.1,produce=True,held=0,check=True,ray=True):
        self.put(self.g+0xA4,'f',dt)
        if produce:self.input(rx=rx,ry=ry,mode=mode,invert=invert,held=held)
        before=bytes(self.u.mem_read(self.follow_state,40))
        prior_calls=len(self.follow_calls);prior_offsets=len(self.native_offsets)
        self.camera(yaw=yaw,tilt=tilt,native_pitch=native_pitch,relative=relative,anchor=anchor)
        assert len(self.native_offsets)==prior_offsets+1
        native=vec(self.native_offsets[-1]);actual=vec(self.u.mem_read(self.stack+0x28,44))
        matrix=vec(self.u.mem_read(self.stack+0x58,48));p=self.camera_records[-1]['pitch']
        self.last={'native':native,'actual':actual,'matrix':matrix,'used_pitch':p,'before':before}
        if check:
            model=framed(native,p)
            assert actual[3:6]==native[3:6] and actual[9:11]==native[9:11]
            assert len(self.follow_calls)==prior_calls+1
            call=self.follow_calls[-1]
            prev_player,prev_scene,valid=struct.unpack_from('<QII',before)
            prevXZ=vec(before[16:24]);prevY=vec(before[24:28])[0];oldF=vec(before[32:40])
            reset=call['reset'] or not valid or prev_player!=self.p or prev_scene!=0
            reset=reset or not (0<dt<=3) or max(abs(anchor[0]-prevXZ[0]),abs(anchor[1]-prevY),abs(anchor[2]-prevXZ[1]))>1024
            lag=(0.,0.) if reset else tuple(max(-192.,min(192.,(oldF[i]-anchor[2*i])*3/(3+dt))) for i in range(2))
            close(vec(self.u.mem_read(self.follow_state+32,8)),(anchor[0]+lag[0],anchor[2]+lag[1]),.002)
            for point in (0,6):
                expected=transform(matrix,model[point:point+3]);actualworld=transform(matrix,actual[point:point+3])
                close(actualworld,(expected[0]+lag[0],expected[1],expected[2]+lag[1]),.008)
            close(transform(matrix,actual[3:6]),transform(matrix,native[3:6]),1e-6)
            assert math.hypot(*lag)<=192*math.sqrt(2)+.0001
        if ray:
            self.ray=None;self.seed_registers();self.u.reg_write(R.UC_ARM64_REG_X19,self.q)
            self.u.reg_write(R.UC_ARM64_REG_X20,self.p)
            # Resume the ACTUAL original caller: 19CD0 loads base/offset/output,
            # 19CDC calls actual18990. Stop at native10940 before world queries.
            self.u.emu_start(self.b+0x19CD0,self.b+0x19CE0,count=20000)
            assert self.ray is not None
            close(self.ray[:3],transform(matrix,actual[3:6]),.004)
            close(self.ray[3:],transform(matrix,actual[:3]),.004)
        return self.last

results=[];frames=0;rays=0;total_native=0
for base in (0x100000,0x7100000000):
    s=Integrated(base)
    # Full composition: moving anchor, turn/orbit, persistent pitch, dt variation,
    # control mode selector and tilted base. Every frame reaches native collision.
    for k in range(120):
        phase=k%40;ry=63 if phase<10 else -63 if 20<=phase<30 else 0
        anchor=(k*38.,23.+15*math.sin(k*.15),200.*math.sin(k*.13))
        s.frame(anchor=anchor,ry=ry,rx=31 if 20<k<35 else 0,mode=k%2,
                yaw=.5+k*.01,tilt=.12*math.sin(k*.05),dt=(.5,1.,2.)[k%3],native_pitch=.9**(k+1))
        frames+=1;rays+=1
    assert s.follow_bridge_calls==120 and len(s.follow_calls)==120 and s.inverse_calls>100
    results.append({'base':hex(base),'case':'120 frame composed path','native_inverse_calls':s.inverse_calls})
    total_native+=s.native_instructions

    # Centered stick retains pitch while vanilla producer's +270 decays.
    s=Integrated(base)
    for k in range(8):s.frame(ry=63);frames+=1;rays+=1
    held=s.get(s.pitch_state,'f');last=s.last['actual']
    for k in range(90):
        r=s.frame(native_pitch=.9**(k+1));frames+=1;rays+=1
        assert r['used_pitch']==held and r['actual']==last
    assert abs(held-.28)<1e-6
    # Both pitch directions are monotonic after integrating real input.
    previous=-math.inf
    for k in range(40):
        r=s.frame(ry=-63);frames+=1;rays+=1
        v=(r['actual'][6]-r['actual'][0],r['actual'][7]-r['actual'][1],r['actual'][8]-r['actual'][2])
        elevation=math.atan2(v[1],math.hypot(v[0],v[2]))
        if k:assert elevation<=old_elevation+1e-6
        old_elevation=elevation
    results.append({'base':hex(base),'case':'hold/release/monotonic pitch','held':held})
    total_native+=s.native_instructions

    for reject in ('aim','menu','stop','mode11','player_state'):
        s=Integrated(base);s.frame(ry=63);s.frame(anchor=(100.,23.,100.),ry=63);frames+=2;rays+=2
        addr=None;held=0
        if reject=='aim':held=16
        elif reject=='menu':addr,fmt,value=s.g+0x5090,'I',1<<18
        elif reject=='stop':addr,fmt,value=s.g+0x1A8,'I',1<<31
        elif reject=='mode11':addr,fmt,value=s.b+0x113176C,'B',0x11
        else:addr,fmt,value=s.p+0x114,'B',1
        if addr is not None:old=s.get(addr,fmt);s.put(addr,fmt,value)
        s.input(held=held)
        # Must invalidate even though camera could be absent throughout menu/aim.
        assert s.get(s.pitch_state+4,'I')==0 and s.get(s.follow_state+12,'I')==0
        calls=len(s.follow_calls)
        r=s.frame(produce=False,check=False,native_pitch=.37,anchor=(150.,23.,150.));frames+=1;rays+=1
        assert r['actual']==r['native'] and len(s.follow_calls)==calls
        if addr is not None:s.put(addr,fmt,old)
        r=s.frame(anchor=(200.,23.,200.));frames+=1;rays+=1
        assert r['used_pitch']==0 and s.follow_calls[-1]['reset']==0
        close(vec(s.u.mem_read(s.follow_state+32,8)),(200.,200.),1e-6)
        results.append({'base':hex(base),'case':reject+' rejects and resets without camera invocation'})
        total_native+=s.native_instructions

    for reject in ('aim','menu'):
        s=Integrated(base);s.frame(ry=63);s.frame(anchor=(100.,23.,100.),ry=63);frames+=2;rays+=2
        s.put(s.state,'I',1) # Another owner holds the old P2 lock.
        if reject=='menu':s.put(s.g+0x5090,'I',1<<18)
        s.input(held=16 if reject=='aim' else 0)
        assert s.get(s.state,'I')==1
        assert s.get(s.pitch_state+4,'I')==0 and s.get(s.follow_state+12,'I')==0
        r=s.frame(produce=False,check=False,native_pitch=.2);frames+=1;rays+=1
        assert s.get(s.state,'I')==1 and r['actual']==r['native']
        assert s.get(s.pitch_state+4,'I')==0 and s.get(s.follow_state+12,'I')==0
        s.put(s.state,'I',0);s.put(s.g+0x5090,'I',0)
        r=s.frame(anchor=(200.,23.,200.));frames+=1;rays+=1
        assert r['used_pitch']==0
        close(vec(s.u.mem_read(s.follow_state+32,8)),(200.,200.),1e-6)
        results.append({'base':hex(base),'case':'lockbusy '+reject+' still invalidates both new states'})
        total_native+=s.native_instructions

    s=Integrated(base);s.frame();s.frame(ry=63,anchor=(100.,23.,100.));frames+=2;rays+=2
    for k in range(1,11):
        r=s.frame(produce=False,anchor=(100.+30*k,23.,100.+20*k));frames+=1;rays+=1
        if k<8:assert s.get(s.pitch_state+4,'I')==1
        else:
            assert s.get(s.pitch_state+4,'I')==0 and s.get(s.state+4,'I')==0
            assert s.follow_calls[-1]['reset']!=0
            close(vec(s.u.mem_read(s.follow_state+32,8)),(100.+30*k,100.+20*k),1e-6)
    s.frame(anchor=(400.,23.,300.));frames+=1;rays+=1
    assert s.get(s.pitch_state+4,'I')==1 and s.get(s.pitch_state,'f')==0
    results.append({'base':hex(base),'case':'eight-frame stale latch forces zero-lag follow until new input'})
    total_native+=s.native_instructions

    s=Integrated(base);s.frame();s.frame(anchor=(100.,23.,100.),ry=63);frames+=2;rays+=2
    s.put(s.q+0x222,'B',1)
    s.frame(anchor=(150.,23.,150.),native_pitch=-.2);frames+=1;rays+=1
    assert s.follow_calls[-1]['reset']!=0
    s.put(s.q+0x222,'B',0)
    s.frame(anchor=(2000.,23.,2000.));frames+=1;rays+=1
    close(vec(s.u.mem_read(s.follow_state+32,8)),(2000.,2000.),1e-6)
    s.p+=0x1000;s.put(s.b+0x113B398,'Q',s.p);s.put(s.p+0xB4,'f',1.2)
    s.frame(anchor=(2010.,23.,2010.));frames+=1;rays+=1
    assert s.get(s.follow_state,'Q')==s.p and s.get(s.pitch_state+8,'Q')==s.p
    close(vec(s.u.mem_read(s.follow_state+32,8)),(2010.,2010.),1e-6)
    results.append({'base':hex(base),'case':'QFPS init, teleport, player swap reset'})
    total_native+=s.native_instructions

    # Same-call pitch token survives an input clear AFTER native18520 consumed it.
    s=Integrated(base);s.frame(ry=63);s.clear_after_native=True
    r=s.frame(ry=63,native_pitch=-.83,anchor=(100.,23.,100.));frames+=2;rays+=2
    assert abs(r['used_pitch']-.07)<1e-6 and s.get(s.pitch_state+4,'I')==0
    # helper sees invalid state and resets; framing still used .07, not -.83/zero.
    close(r['actual'],framed(r['native'],r['used_pitch']),.002)
    results.append({'base':hex(base),'case':'concurrent valid clear preserves same-call pitch token'})
    total_native+=s.native_instructions

    s=Integrated(base);s.frame(ry=63);s.frame(anchor=(100.,23.,100.));frames+=2;rays+=2
    s.put(s.b+0xB2C7A0,'Q',0);calls=len(s.follow_calls)
    r=s.frame(native_pitch=-.37,anchor=(150.,23.,150.),check=False);frames+=1;rays+=1
    assert r['used_pitch']==f32(-.37) and len(s.follow_calls)==calls
    close(r['actual'],framed(r['native'],r['used_pitch']),.002)
    results.append({'base':hex(base),'case':'missing SDK native token and no follow tail call'})
    total_native+=s.native_instructions

    s=Integrated(base);s.frame();s.frame(anchor=(100.,23.,100.));frames+=2;rays+=2
    s.put(s.b+0xB2C7A8,'Q',0);calls=len(s.follow_calls)
    r=s.frame(ry=63,anchor=(150.,23.,150.),check=False);frames+=1;rays+=1
    assert len(s.follow_calls)==calls
    close(r['actual'],framed(r['native'],r['used_pitch']),.002)
    results.append({'base':hex(base),'case':'missing subSDK tail dispatcher returns to main safely'})
    total_native+=s.native_instructions

    # Native +270 invalid for framing: guard must skip follow and every pose write.
    s=Integrated(base);s.put(s.q+0x222,'B',1)
    r=s.frame(native_pitch=1.2,check=False);frames+=1;rays+=1
    assert r['actual']==r['native'] and not s.follow_calls
    results.append({'base':hex(base),'case':'framing guard retains native offset and skips follow'})
    total_native+=s.native_instructions

out={'passed':True,'scenarios':len(results),'composed_frames':frames,'original18990_first_query_cases':rays,
     'native_offset_matrix_instructions':total_native,'layout':LAYOUT,
     'module_sha256':{n:hashlib.sha256((HERE/f'integrated-{n}.bin').read_bytes()).hexdigest() for n in ('main','sdk','subsdk0')},
     'coverage':['real260A9C input and19CCC camera hooks','SDK pitch bridge + actual18520 + same-call token',
                 'main framing + SDK tail bridge + subSDK follow + actual2797A0 inverse',
                 'real19CD0 continuation and18990 to first10940 query','two ASLR placements and inherited ABI assertions',
                 'pitch hold/monotonicity and moving/turning follow','aim/menu/stop gate invalidation before camera',
                 'lockbusy aim/menu still clear pitch/follow','eight-frame stale input forces follow reset',
                 'QFPS init/teleport/player swap resets','concurrent valid clear after native consumer',
                 'missing SDK/subSDK fallbacks','framing reject skips follow'],
     'test_doubles':['atan2f','sinf','cosf','memcpy with actual bytes','337140 category=0'],
     'limits':['No room collision mesh, hit resolution, renderer, hardware feel or thread scheduler',
               'scene tag remains zero; QFPS init/gate/player/jump reset evidence only',
               'Static default AE2AB0 table fixture; other table geometry independently covered by framing-test'],
     'cases':results}
(HERE/'camera-r2-integration-results.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps({k:v for k,v in out.items() if k!='cases'},indent=2))
