"""Original MotionMove full root/decoder path with original WEP04 fixtures."""
from pathlib import Path
import importlib.util,json,math,struct,sys
O=Path(__file__).resolve().parent;R3=O.parent/'crm-p3-r3';sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
s=importlib.util.spec_from_file_location('rate_fixture',R3/'anim-r3-native-fixture.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class F(m.Fixture):
 def _extern(self,u,pc,size,data):
  if pc==0x6542a0:
   u.reg_write(m.UC_ARM64_REG_S0,m.bits(math.acos(max(-1,min(1,m.fs(u.reg_read(m.UC_ARM64_REG_S0)))))))
   u.reg_write(m.UC_ARM64_REG_PC,u.reg_read(m.UC_ARM64_REG_LR));return
  return super()._extern(u,pc,size,data)
rows=[]
for arc in (0x11,0x15):
 for scale in (.25,.5,1.):
  f=F();ctx=f.p+0x228
  f.w(f.p+0x304,m.pack('f',1.))
  f.call(0x2b7080,f.p,ctx,f.clip(arc),0,0,5,0,s0=0)
  assert f.val(ctx+0xdc,'f')==1.
  stride=f.val(ctx+0x7c,'f');frames=f.val(ctx+0x28,'f')
  # Exact root hook instruction stream replaces only LDR S1. The transient
  # scaled S1 is consumed by original G+A4 multiply; persistent DC unchanged.
  from keystone import Ks,KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN
  entry=0x2040100
  bits=m.bits(scale)
  helper=bytes(Ks(KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN).asm(f'ldr s1,[x0,#0xdc]; mov w16,#{bits}; fmov s31,w16; fmul s1,s1,s31; b 0x2b8f3c',addr=entry)[0])
  f.w(entry,helper);f.w(0x2b8f38,struct.pack('<I',0x14000000|(((entry-0x2b8f38)//4)&0x3ffffff)))
  n=round(frames/scale)*2+1;path=[]
  for tick in range(n):
   f.call(0x2b6400,f.p)
   assert f.val(ctx+0xdc,'f')==1.
   path.append((f.val(ctx+0xd4,'f'),f.val(f.p+0xac,'f')))
  # Root sampling precedes frame advancement; final extra tick completes2cycles.
  distance=path[-1][1];expected=2*stride
  assert abs(distance-expected)<.02,(arc,scale,distance,expected,path[-4:])
  rows.append({'arc':hex(arc),'scale':scale,'ticks':n,'stride':stride,'root_distance':distance,'expected_two_cycles':expected,'mean_u_per_dt_tick':distance/(n-1)})
out={'status':'PASS','series':len(rows),'rows':rows,'native':['2B6400->2B7C60','2B8370 root FCV evaluator','2B8700 bone decoder','2B8F10 original frame advance'],
 'scope':'Actual ordinary loop flag5 and original root displacement, scaled transient S1 at2B8F38; full scale preserves original rate, .25/.5 proportionate mean motion, DC remains1',
 'limits':['Owned rate fixture does not implement root final eligibility/owner/scale cache gate','PL00/WEP04 two clips; imported libm modeled','No original world collision geometry']}
(O/'reload-r4-motion-rate-results.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
