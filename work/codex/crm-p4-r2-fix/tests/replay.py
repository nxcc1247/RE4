from pathlib import Path
import runpy, importlib.util, struct, sys, math, json
D=Path('D:/RE4');W=D/'work/codex/crm-p4-r1'
sys.dont_write_bytecode=True
sys.path.insert(0,str(D/'work/codex/pydeps'))
def load(name,path):
 spec=importlib.util.spec_from_file_location(name,path)
 mod=importlib.util.module_from_spec(spec)
 spec.loader.exec_module(mod)
 return mod
driver=load('route_camera_fixture',W/'radial-review/right-r6-camera-actual-test.py')
release=load('route_camera_release',W/'release-loader.py')
check=runpy.run_path(str(D/'work/codex/crm-p4-r2-test/prepare_external.py'))
package=D/'mods/crm-p4-r2-test'
manifest=json.loads((package/'manifest.json').read_bytes())
patches={}
for row in manifest['modules']:
 n=row['name']; img=check['patched'](release.paths[n].read_bytes(),(package/row['patch_file']).read_bytes());patches[n]=bytes(img)
def run(version,planes=(),base=0x7100000000):
 s=driver.Camera(release,W,planes,address=base,rtld=0x7000000000 if base==0x7100000000 else 0x180000000)
 if version=='r2':
  for n,base in [('main',s.b),('sdk',s.sdk),('subsdk0',s.sub),('rtld',s.rtld)]:
   if n=='main':s.u.mem_write(base,patches[n][:0x656000])
   else:
    off=release.origins[n];end={'sdk':0x4e8000,'subsdk0':0x342000,'rtld':0x2000}[n]
    s.u.mem_write(base+off,patches[n][off:end])
  s.u.ctl_flush_tb()
 visits={}; valid={}
 from unicorn import UC_HOOK_CODE
 regs=driver.reg
 def hit(u,pc,size,data):
  where=hex(pc-s.b) if s.b<=pc<s.b+0x1000000 else hex(pc-s.sub)+'S'
  visits[where] = visits.get(where,0)+1
  if pc==s.sub+0x341f84:
   k='aim-valid' if u.reg_read(regs.UC_ARM64_REG_X0)==s.p else 'gate-zero';valid[k]=valid.get(k,0)+1
 for at in [s.b+0x290b1c,s.sub+0x341f54,s.sub+0x341f84,s.sdk+0x4e7f58]:
  s.u.hook_add(UC_HOOK_CODE,hit,begin=at,end=at)
 r=s.warm()
 snaps=[]
 for left,raw in [((0,0),(0,0))]*6+[((0,32767),(0,0))]*4+[((12345,26000),(27000,9000))]*4+[((-9000,-28000),(-17000,-4000))]*4+[((0,0),(0,0))]*4:
  q=s.render(left=left,raw=raw)
  snaps.append([tuple(left),tuple(raw),q['yaw'],q['pitch'],s.get(s.state+0x14,'f')])
 return dict(frames=snaps,trace=visits,gate=valid)
if __name__=='__main__':
 out=Path(__file__).resolve().parent
 for scene,planes in [('open',()),('corner',(((0,0,1),-300.),((1,0,0),-300.)))]:
  for main in (0x7100000000,0x100000000):
   both={str(v):run(v,planes,main) for v in ('r1','r2')}
   report={'scene':scene,'main_base':hex(main),'identical':both['r1']['frames']==both['r2']['frames'],'pipelines':both}
   (out/f'comparison-{scene}-{main:x}.json').write_text(json.dumps(report,indent=2))
   print(scene,hex(main),report['identical'],both['r2']['trace'],both['r2']['gate'], 'non-neutral',both['r2']['frames'][10],flush=True)

