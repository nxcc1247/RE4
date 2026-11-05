"""Exact candidate assembly intent, ABI, timer and hard-reset boundaries."""
from pathlib import Path
import importlib.util,itertools,json,math,struct,hashlib
O=Path(__file__).parent
s=importlib.util.spec_from_file_location('r5_loop',O/'auto-r5-loop-test.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
a=m.a;R=m.R;counts={'reference':0,'timer':0,'transient_gates':0,'ordinary_faster_turn':0,'unchanged_heldaim':0}
class Direct(a.Actual):
 def __init__(self,base):
  super().__init__((),base,0x7000000000 if base==0x7100000000 else 0x180000000)
  for name,off in [('auto-r5-candidate.S',0x1c40000),('movement-r5-input-candidate.S',0x1c41000)]:self.u.mem_write(base+off,(O/(name+'.bin')).read_bytes())
  for label,dest in [('camera_r4_auto_reference',m.AS['camera_r4_auto_reference']),('camera_r4_auto_orbit',m.AS['camera_r4_auto_orbit']),('sdk_input',m.IS['sdk_input'])]:
   old=a.S['islands'][label];self.u.mem_write(base+old,a.p.oracle.old.build.branch(old,dest))
 def ref(self,angle,actual,eligible=1):
  self.seed_registers();self.u.reg_write(R.UC_ARM64_REG_X20,self.p);self.u.reg_write(R.UC_ARM64_REG_W23,a.p.oracle.bits(angle))
  self.u.reg_write(R.UC_ARM64_REG_W0,eligible);self.u.reg_write(R.UC_ARM64_REG_S0,a.p.oracle.bits(actual))
  self.u.reg_write(R.UC_ARM64_REG_LR,self.b+0x1c30000)
  keep={i:self.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in range(18,30)}
  fp={i:self.u.reg_read(getattr(R,f'UC_ARM64_REG_Q{i}')) for i in range(8,32)}
  self.execute(m.AS['camera_r4_auto_reference'],0x1c30000)
  assert keep=={i:self.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in keep}
  assert fp=={i:self.u.reg_read(getattr(R,f'UC_ARM64_REG_Q{i}')) for i in fp}
  assert self.u.reg_read(R.UC_ARM64_REG_FPCR)==0 and self.u.reg_read(R.UC_ARM64_REG_FPSR)==3
  return self.sf(R.UC_ARM64_REG_S0)

for base in (0x7100000000,0x100000000):
 d=Direct(base);a.prime(d)
 for phase,owner,eligible,entry,delta in itertools.product((0,1,2),(0,1),(0,1),(-math.pi,-2.,0.,2.,math.pi),(-.081,-.079,-.02,0.,.02,.079,.081,.3)):
  d.put(d.autostate,'I',phase);d.put(d.autostate+8,'Q',d.p if owner else d.p+16)
  d.put(d.autostate+0x14,'f',-.7);d.put(d.autostate+0x28,'f',entry)
  angle=m.wrap(entry+delta);result=d.ref(angle,1.2,eligible)
  frozen=phase==2 and owner and eligible and abs(delta)<=.08
  assert abs(result-(-.7 if frozen else 1.2))<1e-6
  assert (d.get(d.autostate,'I')==2)==frozen
  counts['reference']+=1
 for dt in (.5,1.,2.,3.):
  d.u.mem_write(d.autostate,bytes(48));d.put(d.autostate+8,'Q',d.p);d.put(d.autostate+0x18,'I',1)
  d.put(d.autostate+0x14,'f',math.pi);d.put(d.autostate+0x1c,'f',0)
  d.put(d.p+0xb4,'f',-math.pi);d.put(d.g+0xa4,'f',dt);d.put(d.state+0x10,'f',0);d.put(d.state+0x14,'f',0)
  first=None
  for k in range(math.ceil(30/dt)+1):
   d.seed_registers()
   for i,v in ((21,d.state),(25,d.g),(26,d.p)):d.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),v)
   d.u.reg_write(R.UC_ARM64_REG_LR,d.b+0x1c30000);d.execute(m.AS['camera_r4_auto_orbit'],0x1c30000)
   if d.get(d.autostate,'I')==2:first=k+1;break
  assert first*dt==30,(dt,first)
  assert abs(m.wrap(d.get(d.autostate+0x28,'f')-math.pi))<1e-6
  counts['timer']+=1
 # Seed active ownership, then hit the actual integrated input branches.
 for gap,reason in itertools.product(('busy','pin'),('valid','aim','menu','stop','foreign-owner','center','right-x','right-y','no-run','player-change')):
  d=Direct(base);a.prime(d);d.want_sprint=True
  d.put(d.p+0x114,'I',0x00030300);d.put(d.b+0xb2c768,'Q',d.p)
  d.put(d.autostate,'I',2);d.put(d.autostate+8,'Q',d.p);d.put(d.autostate+0x18,'I',1);d.put(d.autostate+0x28,'f',math.pi);d.put(d.autostate+0x14,'f',.4)
  d.put(d.state+(0 if gap=='busy' else 4),'I',1 if gap=='busy' else 0)
  kw=dict(axes=(0,-63),held=2)
  if reason=='aim':kw['held']=18
  elif reason=='menu':d.put(d.g+0x1a8,'I',1<<31)
  elif reason=='stop':d.put(d.p+0x544,'I',2)
  elif reason=='foreign-owner':d.put(d.autostate+8,'Q',d.p+16)
  elif reason=='center':kw.update(axes=(0,0),held=0)
  elif reason=='right-x':kw['rx']=40
  elif reason=='right-y':kw['ry']=40
  elif reason=='no-run':d.want_sprint=False
  elif reason=='player-change':d.put(d.b+0x113b398,'Q',0)
  before=d.get(d.p+0xb4,'f');d.input(**kw)
  assert d.get(d.state,'I')==(1 if gap=='busy' else 0)
  assert d.get(d.p+0xb4,'f')==before
  if reason=='valid':
   assert d.get(d.autostate,'I')==2 and d.get(d.pad+0x18,'Q')&15==1 and d.get(d.mid,'i')==0 and d.get(d.mid+4,'i')>0
  else:assert d.get(d.autostate,'I')==0 and d.get(d.autostate+0x18,'I')==0 and d.get(d.autostate+0x28,'Q')==0,reason
  counts['transient_gates']+=1
 d=Direct(base);a.prime(d);d.want_sprint=True;d.put(d.p+0x114,'I',0x00030300);d.put(d.b+0xb2c768,'Q',d.p)
 d.put(d.autostate,'I',2);d.put(d.autostate+8,'Q',d.p);d.put(d.autostate+0x18,'I',1);d.put(d.autostate+0x28,'f',math.pi);d.put(d.state,'I',1)
 for k in range(9):
  d.input(axes=(0,-63),held=2)
  assert d.get(d.state,'I')==1
  assert d.get(d.autostate,'I')==(2 if k<8 else 0)
  assert d.get(d.autostate+0x2c,'I')==(k+1 if k<8 else 0)
 assert d.get(d.autostate+0x28,'Q')==0
 counts['gap_window_attempts']=counts.get('gap_window_attempts',0)+9
 for axes,rx,ry in itertools.product(((0,63),(0,-63),(40,50),(-50,-40)),(0,40),(0,-40)):
  old=a.Actual((),base,0x7000000000 if base==0x7100000000 else 0x180000000);new=Direct(base)
  for obj in (old,new):a.prime(obj)
  before=new.get(new.p+0xb4,'f')
  camera=a.p.oracle.yaw(a.p.oracle.vec(new.u.mem_read(new.g+0x14c,12)),a.p.oracle.vec(new.u.mem_read(new.g+0x158,12)))
  # Canonical private axes are radial-rescaled and integer-quantized by the
  # real producer; derive angle after producer, not from pre-filter MID axes.
  new.input(axes=axes,rx=rx,ry=ry)
  px,py=struct.unpack('<ii',new.u.mem_read(new.b+0xb2c7b0,8))
  err=m.wrap(camera-math.atan2(px,py)-before);x=math.log(2)
  gain=12*x/(12+6*x+x*x);expected=m.wrap(before+max(-.6,min(.6,gain*err)))
  actual=new.get(new.p+0xb4,'f')
  if abs(abs(err)-math.pi)<1e-5:assert abs(abs(m.wrap(actual-before))-.6)<3e-5
  else:assert abs(m.wrap(actual-expected))<3e-5,(axes,rx,ry,px,py,expected,actual)
  counts['ordinary_faster_turn']+=1
  # Held aim still bypasses ordinary yaw/magnitude adaptation byte-for-byte.
  for obj in (old,new):
   obj.put(obj.p+0xb4,'f',before);obj.input(axes=axes,held=16,rx=rx,ry=ry)
  assert old.get(old.p+0xb4,'f')==new.get(new.p+0xb4,'f')
  assert bytes(old.u.mem_read(old.mid,8))==bytes(new.u.mem_read(new.mid,8))
  assert old.get(old.pad+0x18,'Q')==new.get(new.pad+0x18,'Q')
  counts['unchanged_heldaim']+=1
out=dict(passed=True,counts=counts,two_aslr=True,threshold_radians=.08,delay_seconds=1.,source_sha256={n:m.sha(O/n) for n in ('auto-r5-candidate.S','movement-r5-input-candidate.S','auto-r5-policy-test.py')},notes=['Left-angle boundary uses circular wrap and entry-angle comparison: gradual cumulative steering releases; amplitude-only input leaves reference unchanged.','Hard invalidation dominates transient-gap preservation.','Reference helper preserves callee-saved GPR/FP and FP control/status. Entire actual input wrapper ABI checks retained.'])
(O/'auto-r5-policy-results.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
