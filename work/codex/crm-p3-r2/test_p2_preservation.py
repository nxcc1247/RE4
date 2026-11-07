"""Execute the combined patched hooks, real shared gate/wrap, and shared state.

Original 18520 offset generation, matrix inverse/transform and vector helpers
execute. Only imported math/memcpy and room-category lookup are test doubles.
This verifies instructions/ABI/state flow, NOT Switch scheduling or visuals.
"""
from pathlib import Path
import json, math, struct, sys
from datetime import datetime
import hashlib,types
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
ROOT=Path(__file__).parent
LAYOUT=json.loads((ROOT/'layout.json').read_text())
assert all(v['remaining']>=0 for v in LAYOUT.values()),LAYOUT
SYMS=json.loads((ROOT/'integrated-main-symbols.json').read_text())
build=types.SimpleNamespace(CAVE=0x655850,STATE=0xb2c740,sha=lambda b:hashlib.sha256(b).hexdigest(),
    assemble=lambda:((ROOT/'integrated-main.bin').read_bytes(),SYMS,None),
    branch=lambda s,t,link=False:struct.pack('<I',(0x94000000 if link else 0x14000000)|(((t-s)//4)&0x3ffffff)))
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn import arm64_const as R

HERE=Path(__file__).resolve().parent
CODE,SYMBOLS,_=build.assemble()
f32=lambda x:struct.unpack('<f',struct.pack('<f',x))[0]
bits=lambda x:struct.unpack('<I',struct.pack('<f',x))[0]
angle_error=lambda a,b:abs((a-b+math.pi)%(2*math.pi)-math.pi)
COUNTS={'input_calls':0,'camera_calls':0,'math_calls':0,'bases':[]}
ORIGINAL=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
assert build.sha(ORIGINAL)=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'


class Scene:
    def __init__(self,base):
        self.b=base
        self.u=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
        self.u.mem_map(base,0x1D00000)
        self.u.mem_write(base,ORIGINAL)
        self.p=base+0x2000000; self.g=base+0x2100000; self.stack=base+0x3008000
        self.u.mem_map(self.p,0x2000); self.u.mem_map(self.g,0x6000)
        self.u.mem_map(base+0x3000000,0x10000)
        self.u.mem_write(base+build.CAVE,CODE)
        self.sdk=base+0x10000000;self.sub=base+0x20000000
        self.u.mem_map(self.sdk,0x500000);self.u.mem_map(self.sub,0x400000)
        self.u.mem_write(self.sdk+0x4e7960,(HERE/'integrated-sdk.bin').read_bytes())
        self.u.mem_write(self.sub+0x3418c8,(HERE/'integrated-subsdk0.bin').read_bytes())
        self.u.mem_write(base+0xb2c7a0,struct.pack('<QQ',self.sdk+0x4e7960,self.sub+0x3418cc))
        self.u.mem_write(base+0x260A9C,build.branch(0x260A9C,SYMBOLS['input_hook']))
        self.u.mem_write(base+0x19CCC,build.branch(0x19CCC,SYMBOLS['camera_hook'],True))
        # The BL wrapper returns here; stop before executing the real caller.
        self.mid=base+0x124E9C8; self.pad=base+0x124EC38
        self.state=base+build.STATE; self.q=base+0x1131718+0x2A8
        self.put(base+0x113B398,'Q',self.p); self.put(base+0xB1AE08,'Q',self.g)
        self.put(base+0x113176C,'B',0xA)
        self.put(base+0xB25DD0,'Q',base+0x11C7D68)
        self.put(base+0xB25DA8,'Q',self.pad)
        self.save=base+0x1B00000
        self.put(base+0xB25DA0,'Q',base+0xB1AE10)
        self.put(base+0xB1AE10,'Q',self.save)
        self.put(self.q+0x1B0,'Q',base+0xAE2AB0)
        self.put(self.q+0x280,'I',8)
        self.pitch_state=base+0xB2C800;self.follow_state=base+0xB2C820
        self.put(self.g+0xA4,'f',1); self.put(self.p+0xB4,'f',0.5)
        self.put(self.pad+0x10,'Q',0xA55A)
        self.live_camera(0.8)
        self.u.mem_write(self.state+40,bytes(range(24)))
        self.recording=False; self.camera_records=[]
        self.u.reg_write(R.UC_ARM64_REG_CPACR_EL1,3<<20)
        self.u.hook_add(UC_HOOK_CODE,self.import_call)
        self.u.hook_add(UC_HOOK_MEM_WRITE,self.memory_write)

    def put(self,address,fmt,value):self.u.mem_write(address,struct.pack('<'+fmt,value))
    def get(self,address,fmt):return struct.unpack('<'+fmt,self.u.mem_read(address,struct.calcsize('<'+fmt)))[0]
    def sf(self,reg):return struct.unpack('<f',struct.pack('<I',self.u.reg_read(reg)))[0]

    def live_camera(self,yaw):
        for offset,value in ((0x14C,10),(0x154,20),(0x158,10+math.sin(yaw)),(0x160,20+math.cos(yaw))):
            self.put(self.g+offset,'f',value)

    def memory_write(self,uc,access,address,size,value,data):
        if not self.recording:return
        allowed=[(self.stack-0x1000,self.stack+0x300),(self.state,self.state+40),(self.state+64,self.state+192),
                 (self.pitch_state,self.pitch_state+24),(self.follow_state,self.follow_state+40),
                 (self.p+0xB4,self.p+0xB8),(self.mid,self.mid+8),
                 (self.pad+0x18,self.pad+0x20),(self.q+0x270,self.q+0x278)]
        assert any(a<=address and address+size<=z for a,z in allowed),(hex(address),size)

    def import_call(self,uc,address,size,data):
        offset=address-self.b
        result=None;integer_result=None
        if offset==0x654090:result=math.atan2(self.sf(R.UC_ARM64_REG_S0),self.sf(R.UC_ARM64_REG_S1))
        elif offset==0x654050:result=math.cos(self.sf(R.UC_ARM64_REG_S0))
        elif offset==0x654060:result=math.sin(self.sf(R.UC_ARM64_REG_S0))
        elif offset==0x18520:
            assert uc.reg_read(R.UC_ARM64_REG_X0)==self.q
            assert uc.reg_read(R.UC_ARM64_REG_X1)==self.stack+0x28
            self.camera_records.append({'relative':self.get(self.q+0x274,'f'),
                                        'pitch':self.get(self.q+0x270,'f'),
                                        'matrix':struct.unpack('<12f',uc.mem_read(self.stack+0x58,48)),
                                        'lock':self.get(self.state,'I')})
            return # Execute the actual original function and all matrix helpers.
        elif offset==0x653C90:
            dst,src,n=(uc.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in range(3))
            uc.mem_write(dst,bytes(uc.mem_read(src,n)));integer_result=dst
        elif offset==0x337140:integer_result=0
        else:return
        # Deliberately hostile AAPCS64-conforming callees, including q8..15 highs.
        for i in range(18):uc.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),0xBAD00000+i)
        for i in range(32):
            reg=getattr(R,f'UC_ARM64_REG_Q{i}')
            lo=uc.reg_read(reg)&((1<<64)-1) if 8<=i<=15 else 0xBADC0DE
            uc.reg_write(reg,(0x123456789ABCDEF0<<64)|lo)
        uc.reg_write(R.UC_ARM64_REG_FPSR,0x9F)
        if result is not None:
            COUNTS['math_calls']+=1
            uc.reg_write(R.UC_ARM64_REG_S0,bits(result))
        if integer_result is not None:uc.reg_write(R.UC_ARM64_REG_X0,integer_result)
        uc.reg_write(R.UC_ARM64_REG_PC,uc.reg_read(R.UC_ARM64_REG_LR))

    def seed_registers(self):
        for i in range(31):self.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),0x1122334400000000+i)
        for i in range(32):self.u.reg_write(getattr(R,f'UC_ARM64_REG_Q{i}'),((0x12345678+i)<<64)|(0x3F000000+i))
        self.u.reg_write(R.UC_ARM64_REG_SP,self.stack)
        self.u.reg_write(R.UC_ARM64_REG_FPCR,0);self.u.reg_write(R.UC_ARM64_REG_FPSR,3)

    def execute(self,start,stop):
        self.recording=True
        try:self.u.emu_start(self.b+start,self.b+stop,count=5000)
        finally:self.recording=False
        assert self.u.reg_read(R.UC_ARM64_REG_PC)==self.b+stop
        assert self.u.reg_read(R.UC_ARM64_REG_SP)==self.stack
        assert bytes(self.u.mem_read(self.state+40,24))==bytes(range(24))

    def input(self,axes=(0,0),held=0,rx=0,mode=0,ry=0,invert=False):
        self.u.mem_write(self.mid,struct.pack('<ii',*axes)); self.put(self.pad+0x18,'Q',held)
        self.put(self.pad+8,'b',rx); self.put(self.pad+0xC0,'b',rx)
        self.put(self.pad+9,'b',ry); self.put(self.pad+0xC1,'b',ry)
        self.put(self.save,'I',0x80000000 if invert else 0)
        self.put(self.b+0x11C7D68,'I',mode)
        self.seed_registers()
        self.u.reg_write(R.UC_ARM64_REG_X8,held)
        self.u.reg_write(R.UC_ARM64_REG_X19,self.mid);self.u.reg_write(R.UC_ARM64_REG_X24,self.pad)
        gprs=[self.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in range(31)]
        qregs=[self.u.reg_read(getattr(R,f'UC_ARM64_REG_Q{i}')) for i in range(32)]
        self.execute(0x260A9C,0x260AA0)
        for i in range(31):
            if i in (18,19,24,29):assert self.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}'))==gprs[i],('input GPR',i)
        assert self.u.reg_read(R.UC_ARM64_REG_X9)==0xA55A
        assert [self.u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}')) for i in range(8,16)]==[qregs[i]&((1<<64)-1) for i in range(8,16)]
        assert self.u.reg_read(R.UC_ARM64_REG_FPCR)==0 and self.u.reg_read(R.UC_ARM64_REG_FPSR)==3
        assert self.u.reg_read(R.UC_ARM64_REG_X8)==self.get(self.pad+0x18,'Q')
        COUNTS['input_calls']+=1
        return self.get(self.p+0xB4,'f'),self.get(self.pad+0x18,'Q')

    def camera(self,yaw=None,relative=0.1,tilt=0.0,native_pitch=0.0,anchor=(12.,23.,34.)):
        if yaw is None:yaw=self.get(self.p+0xB4,'f')
        c,s=math.cos(yaw),math.sin(yaw);ct,st=math.cos(tilt),math.sin(tilt)
        matrix=[c,s*st,s*ct,anchor[0], 0,ct,-st,anchor[1], -s,c*st,c*ct,anchor[2]]
        self.u.mem_write(self.stack+0x58,struct.pack('<12f',*matrix))
        self.put(self.q+0x274,'f',relative)
        self.put(self.q+0x270,'f',native_pitch)
        self.seed_registers()
        self.u.reg_write(R.UC_ARM64_REG_X0,self.q);self.u.reg_write(R.UC_ARM64_REG_X1,self.stack+0x28)
        self.u.reg_write(R.UC_ARM64_REG_X19,self.q);self.u.reg_write(R.UC_ARM64_REG_X20,self.p)
        gprs=[self.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in range(31)]
        lowfp=[self.u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}')) for i in range(8,16)]
        before=len(self.camera_records)
        self.execute(0x19CCC,0x19CD0)
        assert len(self.camera_records)==before+1
        for i in range(18,30):assert self.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}'))==gprs[i],('camera GPR',i)
        assert self.u.reg_read(R.UC_ARM64_REG_LR)==self.b+0x19CD0
        assert [self.u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}')) for i in range(8,16)]==lowfp
        assert self.get(self.q+0x274,'f')==f32(relative)
        assert self.get(self.q+0x270,'f')==f32(native_pitch)
        output=self.camera_records[-1]['matrix']
        for i in (3,4,5,6,7,11):assert abs(output[i]-f32(matrix[i]))<2e-6
        # Rotations preserve orientation columns, including sloped bases.
        for i in range(3):
            for j in range(3):
                dot=sum(output[4*r+i]*output[4*r+j] for r in range(3))
                assert abs(dot-(1 if i==j else 0))<3e-6
        COUNTS['camera_calls']+=1
        return math.atan2(output[2],output[10])


def run():
    for base in (0x100000,0x7100000000):
        COUNTS['bases'].append(hex(base))
        # Collision/smoothing may change the rendered yaw without changing the
        # pinned orbit target. Exercise walk and run with both signs and wrap.
        for move_state,held in ((1,1),(3,0x41)):
            for axes in ((0,63),(45,45),(63,0),(45,-45),(0,-63),(-45,-45),(-63,0),(-45,45)):
                scene=Scene(base);scene.input();scene.camera()
                scene.put(scene.p+0x115,'B',move_state)
                pin=bytes(scene.u.mem_read(scene.state+0x10,12))
                for live_yaw in (1.25,-1.1,3.13,-3.13,0.8):
                    scene.live_camera(live_yaw)
                    target=(live_yaw-math.atan2(*axes)+math.pi)%(2*math.pi)-math.pi
                    for _ in range(40):
                        before=scene.get(scene.p+0xB4,'f')
                        yaw,keys=scene.input(axes,held=held)
                        assert angle_error(yaw,before)<=0.200002
                        assert keys&~15==held&~15
                        assert bytes(scene.u.mem_read(scene.state+0x10,12))==pin
                        scene.camera(tilt=0.1)
                        assert bytes(scene.u.mem_read(scene.state+0x10,12))==pin
                    assert angle_error(yaw,target)<0.001,(move_state,axes,live_yaw,yaw,target)
        for axes in ((0,63),(45,45),(63,0),(45,-45),(0,-63),(-45,-45),(-63,0),(-45,45)):
            scene=Scene(base)
            scene.input(); scene.camera()
            assert scene.get(scene.state+4,'I')==1
            captured=scene.get(scene.state+0x10,'f')
            target=(captured-math.atan2(*axes)+math.pi)%(2*math.pi)-math.pi
            for frame in range(40):
                old=scene.get(scene.p+0xB4,'f')
                yaw,held=scene.input(axes,held=0x41)
                assert angle_error(yaw,old)<=0.200002
                assert held&~15==0x40
                assert tuple(struct.unpack('<ii',scene.u.mem_read(scene.mid,8)))==(0,63 if held&1 else 0)
                pinned=scene.camera(tilt=0.1 if frame%2 else 0.0)
                assert angle_error(pinned,scene.get(scene.state+0x14,'f'))<2e-6
                assert scene.get(scene.state,'I')==0
                assert scene.get(scene.state+0x18,'f')==f32(0.1)
            assert angle_error(yaw,target)<0.001,(axes,yaw,target)
            oldyaw=yaw; epoch=scene.get(scene.state+0x1C,'I')
            scene.input(); scene.camera()
            assert scene.get(scene.p+0xB4,'f')==oldyaw
            assert scene.get(scene.state+0x1C,'I')==epoch+1

        scene=Scene(base);scene.input();scene.camera()
        camera_start=scene.get(scene.state+0x10,'f'); base_start=scene.get(scene.state+0x14,'f')
        for mode,rx in ((0,63),(1,-63)):
            scene.input(rx=rx,mode=mode); scene.camera()
        assert angle_error(scene.get(scene.state+0x10,'f'),camera_start)<2e-6
        assert angle_error(scene.get(scene.state+0x14,'f'),base_start)<2e-6
        # Exercise the REAL shared gate from both shims, not a success stub.
        for address,fmt,value in ((scene.g+0x1A8,'I',0xFFFFFFFF),(scene.g+0x5090,'I',0x40000),
                                  (scene.b+0x113176C,'B',0x11),(scene.p+0x114,'B',1)):
            original=scene.get(address,fmt); scene.put(address,fmt,value)
            oldyaw=scene.get(scene.p+0xB4,'f')
            result=scene.input((63,0),held=0x41)
            assert result==(oldyaw,0x41)
            assert scene.get(scene.state+4,'I')==0
            assert angle_error(scene.camera(),oldyaw)<2e-6
            scene.put(address,fmt,original)
            scene.input();scene.camera();assert scene.get(scene.state+4,'I')==1
        oldyaw=scene.get(scene.p+0xB4,'f')
        assert scene.input((63,0),held=0x51)==(oldyaw,0x51)
        scene.camera(); assert scene.get(scene.state+4,'I')==0
        scene.input();scene.camera()
        # Busy lock is never cleared by the nonowner; both paths remain bounded.
        scene.put(scene.state,'I',1)
        assert scene.input((63,0),held=0x41)==(oldyaw,0x41)
        scene.camera();assert scene.get(scene.state,'I')==1
        scene.put(scene.state,'I',0)
        for _ in range(9):scene.camera()
        assert scene.get(scene.state+4,'I')==0 and scene.get(scene.state+0x24,'I')==8
        scene.input();scene.camera();assert scene.get(scene.state+4,'I')==1
        # Initialization runs the original camera once, preserving its flag;
        # the next ordinary frame captures a fresh base/camera pair.
        scene.put(scene.q+0x222,'B',1)
        scene.input();assert angle_error(scene.camera(yaw=1.2),1.2)<2e-6
        assert scene.get(scene.state+4,'I')==0 and scene.get(scene.q+0x222,'B')==1
        scene.put(scene.q+0x222,'B',0)
        scene.input();scene.live_camera(1.5);scene.camera(yaw=1.2)
        assert scene.get(scene.state+4,'I')==1
        assert angle_error(scene.get(scene.state+0x10,'f'),1.5)<2e-6
        assert angle_error(scene.get(scene.state+0x14,'f'),1.2)<2e-6
        for invalid_dt in (float('nan'),float('inf'),-float('inf')):
            scene.put(scene.g+0xA4,'f',invalid_dt)
            oldyaw=scene.get(scene.p+0xB4,'f')
            assert scene.input((63,0),held=0x41,rx=63)==(oldyaw,0x41)
            scene.camera();assert scene.get(scene.state+4,'I')==0
            scene.put(scene.g+0xA4,'f',1)
            scene.input();scene.camera();assert scene.get(scene.state+4,'I')==1
            # With centered left stick, input need not integrate dt; camera
            # still rejects it independently when right-stick orbit needs it.
            scene.put(scene.g+0xA4,'f',invalid_dt)
            scene.input(rx=63);assert scene.get(scene.state+4,'I')==1
            scene.camera();assert scene.get(scene.state+4,'I')==0
            scene.put(scene.g+0xA4,'f',1)
            scene.input();scene.camera();assert scene.get(scene.state+4,'I')==1
        # A player swap invalidates input immediately and captures the new identity.
        scene.p+=0x1000
        scene.put(scene.b+0x113B398,'Q',scene.p);scene.put(scene.p+0xB4,'f',1.3)
        assert scene.input((63,0),held=0x41)==(f32(1.3),0x41)
        assert scene.get(scene.state+4,'I')==0
        scene.input();scene.live_camera(1.6);scene.camera()
        assert scene.get(scene.state+8,'Q')==scene.p and scene.get(scene.state+4,'I')==1

    result={'passed':True,'counts':COUNTS,'tested_at':datetime.now().astimezone().isoformat(),
            'code_sha256':build.sha(CODE),
            'module_sha256':{n:build.sha((HERE/f'integrated-{n}.bin').read_bytes()) for n in ('main','sdk','subsdk0')},
            'assembly_sha256':{n:build.sha((HERE/n).read_bytes()) for n in ('input-sdk.S','camera-p3.S','aim-subsdk.S','bridges-main.S','pitch-sdk.S','pitch-mainbridge.S','framing-main.S','follow-sdk-bridge.S','follow-subsdk.S')},
            'coverage':['both real patched entry branches','actual shared gate and wrap','two ASLR bases',
                        'all eight directions converge','walk/run follow changed rendered yaw despite stale private orbit target',
                        'both yaw signs and +/-pi transitions without recapture','input preserves all camera pin fields',
                        '40-frame player/camera coupling','zero-input release and epoch',
                        'positive/negative orbit and both control selectors','menu/stop/aim/player-state fallback',
                        'lock contention and stale latch','camera initialization reset and recapture',
                        'NaN and both infinite frame deltas','player identity change','sloped matrix orthogonality',
                        'audited live input registers and camera ABI (full original epilogue differential tested separately)','guarded memory-write ranges'],
            'test_doubles':['atan2f','sinf','cosf','memcpy with actual bytes','337140 room category=0'],
            'native_helpers':['18520 offset generation','2797A0 full affine inverse','native vector and matrix helpers'],
            'not_verified':['Switch game execution','visual camera smoothing/collision','all menu variants','all game modes']}
    (HERE/'p2-preservation-results.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))


if __name__=='__main__':run()
