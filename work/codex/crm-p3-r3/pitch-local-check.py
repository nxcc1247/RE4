"""R1 persistent pitch: real ARM64 18520, vector blend and yaw matrix path.
Only memcpy, room lookup, sinf/cosf imports are stubbed. No device access.
"""
from pathlib import Path
import json, hashlib, math, struct, sys
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from keystone import Ks,KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm64_const import *

ROOT=Path(__file__).parent
P3=ROOT.parent/'crm-p3'
ORIGINAL=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
assert hashlib.sha256(ORIGINAL).hexdigest()=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
GATE=0x655850
SDK=0x4E7DC0
SDK_ORIGIN=0x4E7960
BRIDGE=0x655F64
ks=Ks(KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN)
def asm(src,addr,aliases={}):
    clean='\n'.join(x.split('//')[0] for x in src.splitlines())
    return bytes(ks.asm('\n'.join(f'.equ {k},{v}' for k,v in aliases.items())+'\n'+clean,addr=addr)[0])
pitch=asm((ROOT/'pitch-sdk.S').read_text(),SDK,{'main_crm_gate':GATE})
assert struct.pack('<f',.035/(63*63))==bytes.fromhex('7ef21337')
bridge=asm((ROOT/'pitch-mainbridge.S').read_text(),BRIDGE,{'pitch_sdk_delta':SDK-SDK_ORIGIN})
gate=asm((P3/'shared-main.S').read_text().split('// Shared fixed-time')[0],GATE)
assert len(pitch)<=556,(len(pitch),556)
(ROOT/'pitch-sdk.bin').write_bytes(pitch)
(ROOT/'pitch-mainbridge.bin').write_bytes(bridge)
cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
(ROOT/'pitch-evidence.asm.txt').write_text('\n'.join(f'{i.address:08X} {i.bytes.hex()} {i.mnemonic} {i.op_str}' for i in cs.disasm(pitch,SDK))+'\n')

def f32(v):return struct.unpack('<f',struct.pack('<f',v))[0]
def bits(v):return struct.unpack('<I',struct.pack('<f',v))[0]
cases=[]
class Run:
    def __init__(self,base=0x7100000000):
        self.b=base;self.sdk=base+0x3000000;self.u=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
        self.u.mem_map(base,0x2000000);self.u.mem_map(self.sdk+0x4E7000,0x2000)
        self.u.mem_write(base,ORIGINAL);self.u.mem_write(base+GATE,gate)
        self.u.mem_write(base+BRIDGE,bridge);self.u.mem_write(self.sdk+SDK,pitch)
        self.q=base+0x1800000;self.p=base+0x1810000;self.g=base+0x1820000
        self.input=base+0x124EC38;self.mode=base+0x11C7D68
        self.state=base+0xB2C800;self.stack=base+0x1E00000;self.out=self.stack+0x28
        self.end=base+0x1F00000;self.save=base+0x1830000
        self.w64(base+0x113B398,self.p);self.w64(base+0xB1AE08,self.g)
        self.w64(base+0xB25DD0,self.mode);self.w64(base+0xB25DA8,self.input)
        self.w64(base+0xB25DA0,base+0xB1AE10);self.w64(base+0xB1AE10,self.save)
        self.w64(base+0xB2C7A0,self.sdk+SDK_ORIGIN)
        self.u.mem_write(base+0x113176C,b'\x0a')
        self.w64(self.q+0x1B0,base+0xAE2AB0);self.w32(self.q+0x280,8)
        self.w32(base+0xB2C75C,1);self.wf(self.g+0xA4,1)
        self.wf(self.q+0x270,.27);self.wf(self.q+0x274,0)
        self.u.mem_write(self.state-8,b'PITCHPRE');self.u.mem_write(self.state+24,b'POSTST8!')
        self.u.mem_write(self.out-8,b'OUT_PRE!');self.u.mem_write(self.out+44,b'OUTPOST!')
        self.calls=[];self.native_instructions=0;self.writes=[];self.phase=''
        self.invalidate_after_native=False
        self.u.hook_add(UC_HOOK_CODE,self.hook)
        self.u.hook_add(UC_HOOK_MEM_WRITE,self.write_hook)
    def w32(self,a,v):self.u.mem_write(a,struct.pack('<I',v&0xffffffff))
    def w64(self,a,v):self.u.mem_write(a,struct.pack('<Q',v))
    def r32(self,a):return struct.unpack('<I',self.u.mem_read(a,4))[0]
    def wf(self,a,v):self.w32(a,bits(v))
    def rf(self,a):return struct.unpack('<f',self.u.mem_read(a,4))[0]
    def fs(self,r):return struct.unpack('<f',struct.pack('<I',self.u.reg_read(r)))[0]
    def write_hook(self,u,access,a,size,value,data):
        if self.b+0xB2C740<=a<self.b+0xB2C880:self.writes.append((a-self.b,size))
    def hook(self,u,pc,size,data):
        off=pc-self.b
        if pc==self.end:u.emu_stop();return
        if off==0x18520:
            assert u.reg_read(UC_ARM64_REG_X0)==self.q
            assert u.reg_read(UC_ARM64_REG_X1)==self.out
            self.calls.append({'phase':self.phase,'blend':self.rf(self.q+0x270),'yaw':self.rf(self.q+0x274)})
        if off==0x18988 and self.invalidate_after_native:
            # Simulate the input thread clearing valid after the camera used p.
            # The returned token must still describe this invocation's p.
            self.w32(self.state+4,0)
        if 0x18520<=off<0x1898C or 0x279AB0<=off<0x279E98 or 0x2A5850<=off<0x2A58AC:self.native_instructions+=1
        if off==0x653C90:
            dst,src,n=[u.reg_read(r) for r in (UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_X2)]
            u.mem_write(dst,bytes(u.mem_read(src,n)));result=dst
        elif off==0x337140:result=0
        elif off in (0x654050,0x654060):
            angle=self.fs(UC_ARM64_REG_S0)
            result=0
            fp=math.cos(angle) if off==0x654050 else math.sin(angle)
        else:return
        # API calls may clobber all caller-saved GPR/FP lanes. Preserve x18 platform.
        lr=u.reg_read(UC_ARM64_REG_LR)
        for n in range(18):u.reg_write(globals()[f'UC_ARM64_REG_X{n}'],0xDEAD0000+n)
        for n in list(range(8))+list(range(16,32)):u.reg_write(globals()[f'UC_ARM64_REG_Q{n}'],0)
        u.reg_write(UC_ARM64_REG_X0,result)
        if off in (0x654050,0x654060):u.reg_write(UC_ARM64_REG_S0,bits(fp))
        u.reg_write(UC_ARM64_REG_PC,lr)
    def call(self,*,raw=0,alternate=0,mode=0,invert=False,dt=1,native=.27,yaw=0,epoch=True,missing=False,entry_player=None):
        self.u.mem_write(self.input+9,bytes([raw&255]));self.u.mem_write(self.input+0xC1,bytes([alternate&255]))
        self.w32(self.mode,mode);self.w32(self.save,0x80000000 if invert else 0)
        self.wf(self.g+0xA4,dt);self.wf(self.q+0x270,native);self.wf(self.q+0x274,yaw)
        if epoch:self.w32(self.b+0xB2C75C,self.r32(self.b+0xB2C75C)+1)
        self.w64(self.b+0xB2C7A0,0 if missing else self.sdk+SDK_ORIGIN)
        saved={globals()[f'UC_ARM64_REG_X{n}']:self.b+0xAA0000+n for n in range(18,30)}
        saved[UC_ARM64_REG_X20]=entry_player or self.p
        saved.update({globals()[f'UC_ARM64_REG_D{n}']:0x3FF0000000000000+n for n in range(8,16)})
        for r,v in saved.items():self.u.reg_write(r,v)
        self.u.reg_write(UC_ARM64_REG_X0,self.q);self.u.reg_write(UC_ARM64_REG_X1,self.out)
        self.u.reg_write(UC_ARM64_REG_SP,self.stack);self.u.reg_write(UC_ARM64_REG_LR,self.end)
        oldcalls=len(self.calls);self.phase='wrapper'
        self.u.emu_start(self.b+BRIDGE,self.end,count=50000)
        assert self.u.reg_read(UC_ARM64_REG_PC)==self.end
        assert len(self.calls)==oldcalls+1
        for r,v in saved.items():assert self.u.reg_read(r)==v,(r,hex(v),hex(self.u.reg_read(r)))
        assert self.u.reg_read(UC_ARM64_REG_SP)==self.stack
        assert self.u.reg_read(UC_ARM64_REG_LR)==self.end
        assert self.r32(self.q+0x270)==bits(native)
        assert self.r32(self.q+0x274)==bits(yaw)
        assert self.u.mem_read(self.state-8,8)==b'PITCHPRE' and self.u.mem_read(self.state+24,8)==b'POSTST8!'
        assert self.u.mem_read(self.out-8,8)==b'OUT_PRE!' and self.u.mem_read(self.out+44,8)==b'OUTPOST!'
        assert all(0xB2C800<=a and a+n<=0xB2C818 for a,n in self.writes),self.writes
        output=bytes(self.u.mem_read(self.out,44))
        used=self.calls[-1]['blend']
        assert self.u.reg_read(UC_ARM64_REG_S0)==bits(used),('usedBlend return',used,self.fs(UC_ARM64_REG_S0))
        # Independent expected pose: actual original table, 3 vector interpolation,
        # native yaw Y matrix; roll and FOV always middle record.
        table=[struct.unpack_from('<11f',ORIGINAL,0xAE2AB0+i*44) for i in range(3)]
        row=table[0] if used>0 else table[2];t=abs(used)
        expected=[f32(f32(row[i]*t)+f32(table[1][i]*f32(1-t))) for i in range(9)]+list(table[1][9:11])
        if yaw:
            c,s=f32(math.cos(f32(yaw))),f32(math.sin(f32(yaw)))
            for i in (0,3,6):
                x,z=expected[i],expected[i+2]
                expected[i]=f32(f32(x*c)+f32(z*s));expected[i+2]=f32(f32(-x*s)+f32(z*c))
        actual=struct.unpack('<11f',output)
        assert all(abs(a-e)<0.001 for a,e in zip(actual,expected)),(actual,expected,used)
        assert output[36:44]==ORIGINAL[0xAE2AB0+44+36:0xAE2AB0+44+44]
        return self.rf(self.state),used,actual

def check(name,fn,base=0x7100000000):
    r=Run(base);fn(r);cases.append({'name':name,'calls':len(r.calls),'real_native_instructions':r.native_instructions})

def holds(r):
    for i in range(10):p,used,out=r.call(raw=63,native=1)
    assert abs(p-.35)<1e-6
    before=out
    for i in range(240):p,used,out=r.call(native=.9**min(i+1,80))
    assert out==before and abs(p-.35)<1e-6
    for i in range(20):p,used,out=r.call(raw=-63,native=-1)
    assert abs(p+.35)<1e-6
    for i in range(100):p,used,out=r.call(raw=-127)
    assert p==-1
    for i in range(100):p,used,out=r.call(raw=127)
    assert p==1
check('hold_center_240_frames_native_decay_and_both_bounds',holds)
check('same_path_relocated_main_sdk',holds,0x10000000)
for raw in (-12,0,12):
    def dead(r,raw=raw):
        r.call(raw=63);p=r.rf(r.state)
        for i in range(10):assert r.call(raw=raw)[0]==p
    check('deadzone_'+str(raw),dead)
for raw in (-13,13):
    def dead_exit(r,raw=raw):
        p,_,_=r.call(raw=raw)
        assert p*raw>0
    check('deadzone_exit_'+str(raw),dead_exit)
def selector(r):
    p,_,_=r.call(raw=-63,alternate=63,mode=1);assert abs(p-.035)<1e-6
    p,_,_=r.call(raw=63,alternate=-63,mode=0,invert=True);assert abs(p)<1e-6
check('mode1_and_invert_bit31',selector)
for dt,delta in [(0,0),(-1,0),(3,.105),(100,.105),(.5,.0175)]:
    def scale(r,dt=dt,delta=delta):assert abs(r.call(raw=63,dt=dt)[0]-delta)<1e-6
    check('dt_'+str(dt),scale)
for dt in (math.nan,math.inf,-math.inf):
    def invalid_dt(r,dt=dt):
        p,used,_=r.call(raw=63,dt=dt);assert r.r32(r.state+4)==0 and used==f32(.27)
    check('dt_nonfinite_'+str(dt),invalid_dt)
for value in (math.nan,math.inf,-math.inf,1.001,-1.001):
    def invalid_state(r,value=value):
        r.call();r.wf(r.state,value);p,used,_=r.call();assert r.r32(r.state+4)==0 and used==f32(.27)
    check('state_invalid_'+str(value),invalid_state)
def states(r):
    r.call(raw=63);r.u.mem_write(r.q+0x222,b'\x01');assert r.call()[1]==f32(.27) and r.r32(r.state+4)==0
    r.u.mem_write(r.q+0x222,b'\0');assert r.call()[0]==0
    r.call(raw=63);r.w64(r.state+8,r.p+0x1000);assert r.call()[0]==0
    r.call(raw=63);r.w32(r.state+4,0);assert r.call()[0]==0
check('init_identity_and_input_invalidation_reset',states)
def stale(r):
    r.call(raw=63)
    for i in range(7):assert r.call(epoch=False)[1]!=f32(.27)
    for i in range(10):assert r.call(epoch=False)[1]==f32(.27) and r.r32(r.state+4)==0
    assert r.call()[0]==0
check('stale_eight_frames_latches_until_new_epoch',stale)
for which in ('aim','menu','mode11','player_mismatch','epoch_zero','sdk_missing'):
    def reject(r,which=which):
        r.call(raw=63)
        kwargs={}
        if which=='aim':r.w64(r.input+0x18,16)
        if which=='menu':r.w32(r.g+0x5090,1<<18)
        if which=='mode11':r.u.mem_write(r.b+0x113176C,b'\x11')
        if which=='player_mismatch':kwargs['entry_player']=r.p+0x1000
        if which=='epoch_zero':r.w32(r.b+0xB2C75C,0);kwargs['epoch']=False
        if which=='sdk_missing':kwargs['missing']=True
        assert r.call(**kwargs)[1]==f32(.27)
        if which!='sdk_missing':assert r.r32(r.state+4)==0
    check(which,reject)
def yaw(r):
    for raw in (-63,0,63):
        for y in (-2.7,.2,2.9):r.call(raw=raw,yaw=y)
check('native_18520_y_rotation_preserved',yaw)
def concurrent_invalidate(r):
    r.call(raw=63)
    r.invalidate_after_native=True
    p,used,_=r.call(raw=63,native=-.42,yaw=.7)
    assert abs(used-.07)<1e-6 and r.r32(r.state+4)==0
    assert r.fs(UC_ARM64_REG_S0)==used
check('return_token_survives_valid_clear_after_native',concurrent_invalidate)
def missing_native_token(r):
    r.call(raw=63)
    for native in (-.83,0,.54):
        p,used,_=r.call(missing=True,native=native,yaw=.37)
        assert used==f32(native) and r.fs(UC_ARM64_REG_S0)==f32(native)
check('missing_sdk_returns_actual_native_token_with_old_valid',missing_native_token)
result={'pitch_bytes':len(pitch),'bridge_bytes':len(bridge),'standalone_pitch_budget_bytes':556,'standalone_pitch_budget_unused':556-len(pitch),
        'cases':cases,'case_count':len(cases),'game_calls':sum(x['calls'] for x in cases),
        'real_native_instructions':sum(x['real_native_instructions'] for x in cases),
        'source_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [ROOT/'pitch-sdk.S',ROOT/'pitch-mainbridge.S']},
        'standalone_code_sha256':{'pitch':hashlib.sha256(pitch).hexdigest(),'bridge':hashlib.sha256(bridge).hexdigest()},
        'return_contract':'s0 bit-identical to +270 supplied to actual18520 on every path; temporary +270 restored separately',
        'stubs':['653C90 memcpy with real bytes','337140 room ID=0','654050 cosf','654060 sinf'],
        'limits':'No collision/rendering/thread scheduler, stage transition bit2=0 table only; actual 18520 and vector helpers execute.'}
(ROOT/'pitch-local-check.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items() if k not in ('cases','source_sha256')},indent=2))
