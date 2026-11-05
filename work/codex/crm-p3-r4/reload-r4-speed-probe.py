"""Read-only original native locomotion/root resource speed evidence."""
from pathlib import Path
import importlib.util,json,math,struct,sys
O=Path(__file__).resolve().parent;R3=O.parent/'crm-p3-r3';sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
s=importlib.util.spec_from_file_location('speed_fixture',R3/'anim-r3-native-fixture.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes();cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
ranges=[(0x30d6e0,0x30de80),(0x315d00,0x315e08),(0x3186f0,0x318810),(0x2b6400,0x2b66c0),(0x2b7c60,0x2b8a80),(0x2b8f10,0x2b9060),(0x2b7080,0x2b72d0)]
(O/'reload-r4-speed-evidence.asm.txt').write_text('\n'.join(f'{i.address:08X} {i.bytes.hex()} {i.mnemonic} {i.op_str}' for a,z in ranges for i in cs.disasm(raw[a:z],a))+'\n')
rows=[]
for arc in (0x11,0x13,0x15):
 f=m.Fixture();f.init(arc);ctx=f.p+0x228
 fields={hex(o):f.val(ctx+o,'f') for o in (0x28,0x2c,0x30,0x34,0x74,0x78,0x7c,0xd4,0xd8,0xdc)}
 stride=math.hypot(fields['0x74'],fields['0x7c']);length=fields['0x28']
 steps=[]
 # Native initializers keep dc=0 until the ordinary player's frame-rate setup.
 # Inspect root channel with explicit 1.0 playback, not an inferred global rate.
 f.w(ctx+0xdc,m.pack('f',1.))
 def extern(u,pc,size,data):
  if pc==0x6542a0:
   u.reg_write(m.UC_ARM64_REG_S0,m.bits(math.acos(max(-1,min(1,m.fs(u.reg_read(m.UC_ARM64_REG_S0)))))))
   u.reg_write(m.UC_ARM64_REG_PC,u.reg_read(m.UC_ARM64_REG_LR));return
  m.Fixture._extern(f,u,pc,size,data)
 # The hook resolves bound instance method at construction; replace fixture
 # class for future instances below instead of stacking an order-dependent hook.
 f.u.hook_add(m.UC_HOOK_CODE,extern,begin=0x6542a0,end=0x6542a0)
 for j in range(40):
  before=struct.unpack('<3f',f.r(f.p+0xa4,12));oldframe=f.val(ctx+0xd4,'f')
  # Original root evaluator + original frame step, no IK/libm path required.
  f.call(0x2b8370,f.p,ctx,0,0x2040100,0x2040120)
  dz=f.val(0x2040108,'f');f.call(0x2b8f10,ctx)
  after=struct.unpack('<3f',f.r(f.p+0xa4,12));frame=f.val(ctx+0xd4,'f')
  steps.append({'tick':j,'oldframe':oldframe,'frame':frame,'dz':dz})
 rows.append({'arc':hex(arc),'fields':fields,'strideXZ':stride,'frames':length,'stride_per_frame':stride/length if length else None,'native_ticks':steps})
out={'resource_rows':rows,'mapping_limit':'WEP04 fixture arc selection; native run loads live P548 table+30, archive identity not yet traced'}
(O/'reload-r4-speed-resource.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
