"""Owned R4 movement ABI extension; original native motion helpers, no stubs."""
from pathlib import Path
import hashlib,json,math,random,struct
O=Path(__file__).resolve().parent;R3=O.parent/'crm-p3-r3'
src=(R3/'aim-movement-test.py').read_text().split('\nresults=[]')[0]
src=src.replace("ROOT/'moving-aim.S'","ROOT/'reload-r4-movement-speed-candidate.S'")
src=src.replace('code[:-20]','code[:-16]').replace('len(code)-20','len(code)-16')
src=src.replace('aim-movement-code.bin','reload-r4-movement.bin').replace('aim-movement-disassembly.txt','reload-r4-movement-disassembly.txt')
src=src.replace('fallback=False,fpcr=0','fallback=False,speed=30.,fpcr=0')
src=src.replace("(UC_ARM64_REG_X2,self.pad),(UC_ARM64_REG_X3,self.base+0x2B86A0)","(UC_ARM64_REG_X2,self.pad),(UC_ARM64_REG_X3,self.base+0x2B86A0),(UC_ARM64_REG_X4,struct.unpack('<I',packf(speed))[0]),(UC_ARM64_REG_X5,0)")
src=src.replace('k=30*','k=speed*').replace('max(mag,63)','max(mag,4096)')
src=src.replace('<=90.001','<=speed*3+.001')
ns={'__file__':str(O/'reload-r4-movement-fixture.py'),'__name__':'r4_moving_fixture'}
exec(compile(src,str(O/'reload-r4-movement-fixture.py'),'exec'),ns)
I=ns['I'];rot=ns['rotation'];rows=[];rng=random.Random(0x52344D)
for base in (0x10000000,0x130000000):
 m=ns['Machine'](base)
 mats=[I,rot(.7,.3,-.4),[[.5,0,0],[0,1.2,0],[0,0,2.]],[[1,.2,.1],[.1,1,-.3],[.2,.1,1.]]]
 for speed in (30.,58.,140.):
  for matrix in mats:
   for axes in ((1,0),(0,1),(1,7),(61,512),(4096,0),(-2169,3473),(4096,4096)):
    for dt in (.01,.5,1.,3.,4.):
     # The unchanged per-component local bound intentionally rejects a heavily
     # scaled root at high speed*dt. Exercise it as a fallback, not as success.
     local_limit=(matrix is mats[2] and speed*min(dt,3)*min(1,math.hypot(*axes)/4096)*abs(axes[0])/math.hypot(*axes)/.5>512)
     rows.append(m.run(f'analog/{speed}/{matrix}/{axes}/{dt}',speed=speed,matrix=matrix,axes=axes,dt=dt,fallback=local_limit))
  rows.append(m.run('center',speed=speed,axes=(0,0),fallback=True))
 for j in range(300):
  angle=rng.uniform(-math.pi,math.pi);mag=rng.randint(1,4096)
  axes=(round(mag*math.sin(angle)),round(mag*math.cos(angle)))
  yaw=rng.uniform(-math.pi,math.pi)
  rows.append(m.run('full360',axes=axes,speed=rng.choice((30.,58.,140.)),matrix=rot(yaw,.2,-.3),
                    cam=(3,-7,3+100*math.sin(yaw),-7+100*math.cos(yaw)),dt=rng.uniform(.01,3)))
 for mode in (0,0x400000,0x800000,0xc00000,0x1000000,0x2000000,0x3000000):
  rows.append(m.run('FP environment',axes=(-3129,317),matrix=rot(.8,.2,-.3),fpcr=mode,fpsr=0x800009f))
 for v in (0.,-1.,float('nan'),float('inf'),-float('inf')):
  rows.append(m.run('dt guard',axes=(0,4096),dt=v,fallback=True))
 for index in range(9):
  for v in (float('nan'),float('inf'),-float('inf'),4.01,-4.01):
   matrix=[r[:] for r in I];matrix[index//3][index%3]=v
   rows.append(m.run('matrix bound',axes=(0,4096),matrix=matrix,fallback=True))
 for matrix in ([[0,0,0]]*3,[[1,1,0],[2,2,0],[0,0,1]],[[.00001,0,0],[0,1,0],[0,0,1]],[[.001,0,0],[0,1,0],[0,0,1]]):
  rows.append(m.run('singular/local bound',axes=(4096,0),matrix=matrix,fallback=True))
 for index in range(4):
  for v in (float('nan'),float('inf'),-float('inf')):
   cam=[0.,0.,0.,100.];cam[index]=v
   rows.append(m.run('camera guard',cam=cam,fallback=True))
 for index in range(6):
  for v in (float('nan'),float('inf'),-float('inf')):
   pose=[100.,20.,-80.,.11,-.7,.31];pose[index]=v
   rows.append(m.run('pose guard',pose=pose,fallback=True))
out={'status':'PASS','cases':len(rows),'code_bytes':len(ns['code']),'code_sha256':hashlib.sha256(ns['code']).hexdigest(),
 'original_main_sha256':hashlib.sha256(ns['original']).hexdigest(),'native_helpers':['2B86A0','279AB0','28B570'],'native_stubs':False,
 'contract':'x2 signed canonical4096, zero-only stop; w4 caller-selected finite positive speed bits; x0=P returned',
 'tested_speeds':[30,58,140],'aslr_bases':['10000000','130000000'],'maximum_instructions':max(r['instructions'] for r in rows),
 'preserved':['x18/callee GPR','v8..15 full128','FPCR/FPSR','nonposition player bytes','input and G'],
 'limits':['58/140 reference WEP04 walk/run stride, not claimed all-weapon equivalence','Finite local-vector <=512 guard; large speed*dt with scaled matrix may reject motion','Collision pass and hardware feel are outside standalone helper scope']}
(O/'reload-r4-movement-results.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
