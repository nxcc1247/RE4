"""R6 actual dispatch and lower-body layer with native FCV skeleton checks."""
from pathlib import Path
import hashlib,itertools,json,math,struct
O=Path(__file__).resolve().parent;R6=O.parent;R5=R6.parent/'crm-p3-r5';R3=R6.parent/'crm-p3-r3'
support=R5/'reload-r5-layer-ips-test.py'
src=support.read_text(encoding='utf-8').split('original=(R3/')[0].replace("'release-r5-loader.py'","'release-loader.py'").replace("rel.meta['script_sha256']=rel.sha(Path(__file__).read_bytes())",'')
env={'__file__':str(R6/'weapon-frame-fixture.py'),'__name__':'r6_weapon_fcv'}
exec(compile(src,str(support),'exec'),env)
rel=env['rel'];UC=env['m'];pack=UC.pack
class F(env['F']):
 def __init__(self,h,move,phase,held):
  super().__init__(0x2a);self.held=held
  self.w(0x1265a28,pack('Q',h));self.w(self.p+0x114,bytes((0,move,phase,1)))
  self.w(0xb1ae10,pack('Q',0x2046000));self.w(0x2046003,b'\0')
 def dispatch_layer(self,gate):
  self.w(0xb2c7d8,pack('Q',self.p));self.w(0xb2c7f0,pack('ii',1 if gate&2 else 0,0))
  self.w(0x124ec50,pack('Q',self.held));self.call(self.ub+rel.symbols['subsdk0']['aim_dispatch'],3,0,self.p)
orig=(R3/'anim-r3-asm-test.py').read_text(encoding='utf-8')
defs=orig[orig.index('def native_pose'):orig.index('\nrows=[]')].replace('f.call(CODE,f.p,0,f.state,gate)','f.dispatch_layer(gate)')
fn={'UC':UC,'pack':pack,'struct':struct};exec(compile(defs,str(R3/'anim-r3-asm-test.py'),'exec'),fn)
rows=[]
for (handler,move,phase,held),direction,run in itertools.product(((0x3351a0,6,1,16),(0x3351a0,6,4,16),(0x3270f0,6,1,16),(0x3270f0,6,4,16),(0x31cc60,11,1,2048)),(0,.8,2.8),(0,64)):
 f=F(handler,move,phase,held|run); selected=[]
 def clip(u,pc,n,d):
  if u.reg_read(UC.UC_ARM64_REG_X0)!=f.p:selected.append(u.reg_read(UC.UC_ARM64_REG_X2))
 f.u.hook_add(UC.UC_HOOK_CODE,clip,begin=0x2b7080,end=0x2b7080)
 fn['native_pose'](f);fn['layer'](f,1,(0,0),3)
 x,z=30*math.sin(direction),30*math.cos(direction)
 for ep in range(2,6):
  fn['native_pose'](f);r=fn['layer'](f,ep,(x*(ep-1),z*(ep-1)),3)
 assert r['owner']==f.p and r['alpha']==1
 chosen=0x13 if r['back'] else 0x11
 assert selected and all(p==f.clip(chosen) for p in selected)
 rows.append(dict(handler=hex(handler),move=move,phase=phase,held=held|run,direction=direction,clip=hex(chosen),frames=5))
rel.assert_unchanged()
binding={**rel.meta,'island_map_sha256':rel.sha((R6/'r4-islands.json').read_bytes()),'source_sha256':rel.manifest['assembly_sha256']}
report=dict(passed=True,actual_ips=True,actual_package=binding,cases=len(rows),frames=sum(r['frames'] for r in rows),rows=rows,
 runner_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),support_sha256=hashlib.sha256(support.read_bytes()).hexdigest(),
 limits='Uses existing PL00/WEP04 FCV/skeleton fixtures, real current SUB/RTLD and upper-bone/cache/ABI checks. Does not establish visual quality of each actual equipped weapon clip.')
(O/'weapon-layer-actual-results.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');print(report['cases'],report['frames'])
