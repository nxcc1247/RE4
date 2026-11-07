from pathlib import Path
import importlib.util,json,struct,math,hashlib,sys
O=Path(__file__).parent;sys.path.insert(0,str(O))
from asm_util import assemble
s=importlib.util.spec_from_file_location('anim_fixture',O/'anim-r3-native-fixture.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
F=m.Fixture;pack=m.pack;UC=m
CODE=0x2301000
code,sy=assemble([(O/'anim-r3-layer.S').read_text()],CODE)
(O/'anim-r3-layer.bin').write_bytes(code)
def setup(arc=0x26):
 f=F();f.u.mem_map(0x2300000,0x10000);f.w(CODE,code);f.state=0x2050000
 f.w(f.p+0x548,pack('Q',0x2040000));f.w(0x2040010,pack('Q',f.clip(0x11)));f.w(0x2040040,pack('Q',f.clip(0x13)))
 f.init(arc);return f
def native_pose(f):
 f.sample(frame=2.5);f.call(0x2b4d10,f.p)
def layer(f,epoch,pos,gate=3):
 f.w(0xb2c7e0,pack('I',epoch));f.w(f.p+0xa4,pack('f',pos[0]));f.w(f.p+0xac,pack('f',pos[1]))
 beforep=f.r(f.p,0xa00);before=[f.r(f.bone(i),0x1f0) for i in range(len(f.skeleton))]
 # Check real AAPCS and explicit FP-environment preservation.
 regs={n:0xabc0000000000000+n for n in range(19,30)}
 for n,v in regs.items():f.u.reg_write(getattr(UC,'UC_ARM64_REG_X'+str(n)),v)
 f.u.reg_write(UC.UC_ARM64_REG_FPCR,0);f.u.reg_write(UC.UC_ARM64_REG_FPSR,0x8000000)
 f.call(CODE,f.p,0,f.state,gate)
 for n,v in regs.items():assert f.u.reg_read(getattr(UC,'UC_ARM64_REG_X'+str(n)))==v,('ABI',n)
 assert f.u.reg_read(UC.UC_ARM64_REG_SP)==f.top
 assert f.u.reg_read(UC.UC_ARM64_REG_FPCR)==0 and f.u.reg_read(UC.UC_ARM64_REG_FPSR)==0x8000000
 assert f.r(f.p,0xa00)==beforep,'live P bytes changed'
 for i in list(range(17))+list(range(26,len(f.skeleton))):assert f.r(f.bone(i),0x1f0)==before[i],('upper bone changed',i)
 for i in range(17,26):assert f.r(f.bone(i)+0x1b4,18)==before[i][0x1b4:0x1c6],('native cache changed',i)
 return dict(phase=f.val(f.state+0x18,'f'),alpha=f.val(f.state+0x1c,'f'),theta=f.val(f.state+0x28,'f'),back=f.val(f.state+0xc),owner=f.val(f.state,'Q'))
rows=[]
for arc in (0x26,0x27,0x28,0x29,0x2a,0x2b,0x2d,0x2e,0x2f):
 for yaw in (0,.7,-2.5):
  for direction in range(8):
   f=setup(arc);f.w(f.p+0xb4,pack('f',yaw));native_pose(f);layer(f,1,(0,0))
   theta=direction*math.pi/4+yaw;dx,dz=30*math.sin(theta),30*math.cos(theta)
   for n in range(2,7):
    native_pose(f);r=layer(f,n,((n-1)*dx,(n-1)*dz));assert r['owner']==f.p and 0<=r['phase']<1 and 0<r['alpha']<=1,r
   assert abs(r['alpha']-1)<1e-6
   # Independently decode the selected full native walk and rotate its model-space
   # foot IK targets. Check travel sign / body-yaw conversion, not only isolation.
   ref=F();ref.init(0x13 if r['back'] else 0x11);ref.sample(frame=f.val(f.state+0x40+0xd4,'f'))
   co,si=struct.unpack('<2f',f.r(f.state+0x30,8))
   travel=math.atan2(dx,dz)-yaw
   expected_heading=travel-(math.pi if travel>0 else -math.pi) if r['back'] else travel
   assert abs(math.atan2(math.sin(r['theta']-expected_heading),math.cos(r['theta']-expected_heading)))<2e-6,(direction,yaw,r)
   for bone in range(17,26):
    expected=list(struct.unpack('<6f',ref.r(ref.bone(bone)+0xa4,24)))
    if bone in (20,24):x,z=expected[0],expected[2];expected[0]=co*x+si*z;expected[2]=co*z-si*x
    if bone in (17,20,24):expected[4]+=r['theta']
    actual=struct.unpack('<6f',f.r(f.bone(bone)+0xa4,24))
    for component,(a,b) in enumerate(zip(actual,expected)):
     error=a-b if component<3 else math.atan2(math.sin(a-b),math.cos(a-b))
     assert abs(error)<0.0002,('direction/native pose mismatch',arc,yaw,direction,bone,component,a,b)
   native_pose(f);dup=layer(f,6,(5*dx,5*dz));assert dup['phase']==r['phase'] and dup['alpha']==r['alpha'],'duplicate advanced'
   for n in range(7,11):native_pose(f);r=layer(f,n,(5*dx,5*dz))
   assert r['alpha']==0,r
   rows.append((hex(arc),yaw,direction))
for problem in ('epoch_gap','gate_off','owner','teleport','nan_position','inf_angle','no_table','no_clip','no_stride','few_bones'):
 f=setup();native_pose(f);layer(f,1,(0,0));native_pose(f);layer(f,2,(0,30));native_pose(f)
 epoch=3;pos=(0,60);gate=3
 if problem=='epoch_gap':epoch=8
 if problem=='gate_off':gate=0
 if problem=='owner':f.w(f.state,pack('Q',1))
 if problem=='teleport':pos=(9000,9000)
 if problem=='nan_position':pos=(float('nan'),60)
 if problem=='inf_angle':f.w(f.p+0xb4,pack('f',float('inf')))
 if problem=='no_table':f.w(f.p+0x548,pack('Q',0))
 if problem=='no_clip':f.w(0x2040010,pack('Q',0))
 if problem=='no_stride':f.w(0x2040010,pack('Q',f.clip(0xb)))
 if problem=='few_bones':f.w(f.p+0x11a,bytes([20]))
 r=layer(f,epoch,pos,gate)
 assert r['owner']==0 or r['alpha']==0,(problem,r)
 rows.append(problem)
# A centered stick may coexist with native foot-lock/collision root movement.
# Keep capturing position, freeze phase, and fade instead of stepping or resetting.
f=setup();native_pose(f);layer(f,1,(0,0))
for epoch in range(2,6):native_pose(f);r=layer(f,epoch,(0,30*(epoch-1)))
phase=r['phase']
for epoch in range(6,10):
 native_pose(f);r=layer(f,epoch,(0,30*(epoch-1)),gate=1)
 assert r['owner']==f.p and r['phase']==phase
 assert abs(r['alpha']-max(0,1-.25*(epoch-5)))<1e-6
 assert f.val(f.state+0x14,'f')==30*(epoch-1)
rows.append('centered_stick_with_native_displacement')
out=dict(passed=True,cases=len(rows),size=len(code),source_sha256=hashlib.sha256((O/'anim-r3-layer.S').read_bytes()).hexdigest(),bin_sha256=hashlib.sha256(code).hexdigest(),
 scope=['Actual ASM + original Switch FCV/decoder/initializer/matrix arithmetic','9 aim/fire/reload clips, 8 travel directions, 3 body yaws','Input-epoch duplicate/gap; stationary fade; invalid data fail-closed','All upper bone bytes and all live P/context bytes preserved; primary leg caches restored; ABI/FP environment preserved'],
 limits=['Caller game/input/snapshot/character gate is not part of this standalone core test','No native floor IK integration or hardware visuals in this test','PL00/WEP04 assets only'])
(O/'anim-r3-asm-results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
