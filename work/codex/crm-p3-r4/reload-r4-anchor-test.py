"""R4 speed/dt cross-frame original lock-foot/sync/history; no native stubs."""
from pathlib import Path
import hashlib,json,math,struct
O=Path(__file__).resolve().parent;R3=O.parent/'crm-p3-r3'
src=(R3/'aim-anchor-test.py').read_text().split('\nresults=[]')[0]
src=src.replace("O/'moving-aim.S'","O/'reload-r4-movement-speed-candidate.S'")
src=src.replace('def __init__(self,base,yaw,axes):','def __init__(self,base,yaw,axes,speed=30.,dt=1.):\n  self.speed=speed')
src=src.replace("struct.pack('<f',1));u.mem_write(self.g", "struct.pack('<f',dt));u.mem_write(self.g")
src=src.replace('self.call(0x500000,self.g,self.pad,self.b+0x2B86A0)',"self.call(0x500000,self.g,self.pad,self.b+0x2B86A0,struct.unpack('<I',struct.pack('<f',self.speed))[0],0)")
ns={'__file__':str(O/'reload-r4-anchor-fixture.py'),'__name__':'r4_anchor_fixture'}
exec(compile(src,str(O/'reload-r4-anchor-fixture.py'),'exec'),ns)
rows=[];frames=30
for base in (0x10000000,0x130000000):
 for speed in (30.,58.,140.):
  for dt in (.5,1.,3.):
   for yaw,axes in ((0.,(0,4096)),(.8,(-1800,2500)),(-2.4,(0,-2048))):
    for capture in ('every','first','never'):
     control=ns['Model'](base,yaw,axes,speed,dt);moving=ns['Model'](base+0x1000000,yaw,axes,speed,dt)
     mag=max(4096,math.hypot(*axes));dx=-axes[0]*speed*dt/mag;dz=axes[1]*speed*dt/mag;worst=0.
     for ep in range(frames):
      cap=capture=='every' or capture=='first' and ep==0
      a=control.frame(ep,cap,False);b=moving.frame(ep,cap,True)
      err=max(abs(b[i]-a[i]-(dx*(ep+1),0,dz*(ep+1))[i]) for i in range(3));worst=max(worst,err)
      assert err<.1,(speed,dt,yaw,axes,capture,ep,a,b,err)
     assert moving.counts['0x2b86a0']==frames
     rows.append([hex(base),speed,dt,yaw,axes,capture,worst])
out={'status':'PASS','series':len(rows),'frames_per_series':frames,'paired_frames':len(rows)*frames,'code_sha256':hashlib.sha256(ns['code']).hexdigest(),
 'native_stubs':False,'native':['2B56C0','2B4D70','2B5760','2B86A0','2B6DB0','2B5650'],'speeds':[30,58,140],'dt':[.5,1,3],
 'max_error':max(r[-1] for r in rows),'limits':['Synthetic ankle trajectory, one native linked part','No world collision geometry; collision gates separately tested']}
(O/'reload-r4-anchor-results.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
