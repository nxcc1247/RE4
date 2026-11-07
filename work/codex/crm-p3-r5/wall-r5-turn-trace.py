from pathlib import Path
import importlib.util,math,json,sys
O=Path(__file__).parent;R4=O.parent/'crm-p3-r4';sys.path.insert(0,str(R4))
s=importlib.util.spec_from_file_location('wall_actual_r4',R4/'camera-r4-actual-test.py');a=importlib.util.module_from_spec(s);s.loader.exec_module(a);o=a.p.oracle;R=a.R
class Trace(a.Actual):
 def __init__(self,*args):self.trace=[];super().__init__(*args)
 def import_call(self,u,pc,size,data):
  off=pc-self.b
  if off in (0x18DB4,0x18E60,0x18E9C,0x18EC8,0x18EF4,0x18F04):
   sp=u.reg_read(R.UC_ARM64_REG_SP);out=u.reg_read(R.UC_ARM64_REG_X19)
   self.trace.append({'pc':hex(off),'center_flag':u.reg_read(R.UC_ARM64_REG_W25),'side1_flag':u.reg_read(R.UC_ARM64_REG_W26),'side2_flag':u.reg_read(R.UC_ARM64_REG_W22),'center':o.vec(u.mem_read(sp+0x80,12)),'side1':o.vec(u.mem_read(sp+0x70,12)),'side2':o.vec(u.mem_read(sp+0x60,12)),'nearplane':o.vec(u.mem_read(sp+8,12)),'out':o.vec(u.mem_read(out,32))})
  return super().import_call(u,pc,size,data)
z=Trace((((0,0,1),-300),));bad=[]
for k in range(115):
 z.trace=[];r=z.frame(rx=63 if k>=5 else 0,init=k==0)
 if abs(r['yaw_error_deg'])>1:bad.append({'frame':k,'r':r,'trace':z.trace,'casts':z.casts,'lower':z.lower})
(O/'wall-r5-turn-trace.json').write_text(json.dumps(bad,indent=2));print(json.dumps(bad[:1],indent=2))
