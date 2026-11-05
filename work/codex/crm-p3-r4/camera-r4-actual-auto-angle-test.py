"""Actual scattered auto helper: shortest-arc/capture/vector checks over angles."""
from pathlib import Path
import importlib.util,math,struct,json,hashlib
O=Path(__file__).parent
sp=importlib.util.spec_from_file_location('actual_camera',O/'camera-r4-actual-test.py')
m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m);R=m.R

def call(s):
 s.seed_registers()
 for n,v in ((21,s.state),(25,s.g),(26,s.p)):s.u.reg_write(getattr(R,f'UC_ARM64_REG_X{n}'),v)
 s.stop_pc=s.b+0x1C30000;s.u.reg_write(R.UC_ARM64_REG_LR,s.stop_pc)
 saved={n:s.u.reg_read(getattr(R,f'UC_ARM64_REG_X{n}')) for n in range(18,30)}
 fp={n:s.u.reg_read(getattr(R,f'UC_ARM64_REG_D{n}')) for n in range(8,16)}
 s.u.emu_start(s.b+m.S['islands']['camera_r4_auto_orbit'],s.stop_pc,count=100000)
 assert s.u.reg_read(R.UC_ARM64_REG_SP)==s.stack
 assert saved=={n:s.u.reg_read(getattr(R,f'UC_ARM64_REG_X{n}')) for n in saved}
 assert fp=={n:s.u.reg_read(getattr(R,f'UC_ARM64_REG_D{n}')) for n in fp}

def run():
 s=m.Actual();m.prime(s);rows=[]
 for yaw in (-math.pi,-2.,-1.,0.,1.,2.,math.pi):
  for angle in (-math.pi,-3.1,-2.4,-2.1,2.1,2.4,3.1,math.pi):
   for dt in (.5,1.,3.):
    s.u.mem_write(s.autostate,bytes(48));s.put(s.autostate,'I',1);s.put(s.autostate+4,'f',75-dt)
    s.put(s.autostate+8,'Q',s.p);s.put(s.autostate+0x14,'f',angle);s.put(s.autostate+0x18,'I',1)
    s.put(s.autostate+0x1C,'f',yaw);s.put(s.g+0xA4,'f',dt)
    player=m.p.oracle.angle(yaw-angle);base=m.p.oracle.angle(yaw-.3)
    s.put(s.p+0xB4,'f',player);s.put(s.state+0x10,'f',yaw);s.put(s.state+0x14,'f',base)
    before=s.get(s.state+0x14,'f');maximum=0;last_error=None
    for k in range(int(90/dt)):
     call(s);assert s.get(s.autostate,'I')==2
     after=s.get(s.state+0x14,'f');target=s.get(s.autostate+0x10,'f')
     step=abs(m.p.oracle.angle(after-before));assert step<=.120001*dt
     error=abs(m.p.oracle.angle(target-after))
     if last_error is not None:assert error<=last_error+2e-6
     before=after;last_error=error;maximum=max(maximum,step)
    assert last_error<2e-5,(yaw,angle,dt,last_error)
    reference=s.get(s.autostate+0x14,'f')
    assert abs(m.p.oracle.angle(reference-angle-s.get(s.p+0xB4,'f')))<1e-6
    assert abs(s.get(s.autostate+0x20,'f')-math.sin(reference))<1e-7
    assert abs(s.get(s.autostate+0x24,'f')-math.cos(reference))<1e-7
    rows.append({'published_yaw':yaw,'left_angle':angle,'dt':dt,'max_step':maximum,'final_error':last_error,'reference_preserves_world_heading':True,'native_sincos_vector_correct':True,'ABI_preserved':True})
 result={'passed':True,'cases':len(rows),'rows':rows,'manifest_sha256':m.SHA(m.MANIFEST_BYTES),'module_patch_sha256':{n:m.M[n]['patch_sha256'] for n in m.M},
  'auto_source_sha256':m.SOURCE['camera-r4-auto.S'],'islands_sha256':m.SHA((O/'r4-islands.json').read_bytes()),'script_sha256':m.SHA(Path(__file__).read_bytes()),
  'limits':['Actual IPS islands and original libm API boundary execute; direct helper geometry is a math contract, not complete gameplay or room simulation.',
  'Timer is seeded one dt before activation here. Separate actual-camera test covers full2.5seconds at30/60Hz.']}
 (O/'camera-r4-actual-auto-angle-results.json').write_text(json.dumps(result,indent=2)+'\n')
 print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))
if __name__=='__main__':run()
