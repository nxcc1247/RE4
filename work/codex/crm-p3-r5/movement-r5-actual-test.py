"""Run native closed-loop ordinary/reload tests against actual final R5 IPS.

Usage: python movement-r5-actual-test.py [--smoke]
No assembler, builder, shared file or device write is performed here.
"""
from pathlib import Path
import importlib.util,json,math,inspect,textwrap,struct,itertools,sys,hashlib
O=Path(__file__).parent
s=importlib.util.spec_from_file_location('actual_movement_support',O/'movement-r5-actual-support.py')
actual=importlib.util.module_from_spec(s);s.loader.exec_module(actual);m=actual.m
actual.meta['test_source_sha256']['movement-r5-actual-test.py']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
smoke='--smoke' in sys.argv
loops=[]
for scenario in (('stable',) if smoke else ('stable','steer','busy','torn','pin','manual')):
 loops.append(m.sequence(True,scenario));print('actual ordinary',scenario,flush=True)

# Reuse unchanged movement/phase fixture code, but use the actual IPS Loop and
# actual relocated SUB/SDK symbols. Stop before its report writer.
reload_path=O/'movement-r5-reload-test.py';source=reload_path.read_text(encoding='utf-8')
source=source[source.index('a=m.a;R=m.R'):source.index('out=dict(passed=True')]
if smoke:
 source=source.replace("itertools.product((0x7100000000,0x100000000),(.5,1.,3.),('stable','steer','busy','torn','manual'))","itertools.product((0x7100000000,),(1.,),('stable',))")
ns=dict(m=m,O=O,inspect=inspect,textwrap=textwrap,json=json,math=math,struct=struct,itertools=itertools)
exec(compile(source,str(reload_path),'exec'),ns)
reload_rows=ns['rows']

extras=[];resets=[]
if not smoke:
 extra_path=O/'auto-r5-extra-test.py';source=extra_path.read_text(encoding='utf-8')
 source=source[source.index('seed=m.a.Actual()'):source.index('out=dict(passed=True')]
 source=source.replace('seed=m.a.Actual()','seed=m.Loop(True)')
 # In candidate-only tests this phase represented pose restoration by setting
 # valid/owner fields. The final actual package has the real transition core:
 # execute its full FREE camera frames instead of inventing restored state.
 source=source.replace("obj.put(obj.state+4,'I',1);obj.put(obj.state+8,'Q',obj.p)","pass  # actual camera wrapper performs its own restore")
 source=source.replace('  obj.input(axes=(0,-63))','  obj.frame(axes=(0,-63),anchor=obj.anchor)')
 ns=dict(m=m,O=O,math=math)
 exec(compile(source,str(extra_path),'exec'),ns)
 extras=ns['rows'];resets=ns['resets']

rapid=[];gap_windows=[]
if not smoke:
 for base in (0x7100000000,0x100000000):
  q=m.Loop(True,(),base);m.prime(q);q.sprint_started=True;q.previous_held=64
  q.put(q.b+0xb2c768,'Q',q.p);q.put(q.autostate,'I',2);q.put(q.autostate+8,'Q',q.p)
  q.put(q.autostate+0x18,'I',1);q.put(q.autostate+0x28,'f',math.pi);q.put(q.state,'I',1)
  for k in range(9):
   q.input(axes=(0,-63))
   assert q.get(q.state,'I')==1,'busy fallback unlocked another owner'
   assert q.get(q.autostate,'I')==(2 if k<8 else 0)
   assert q.get(q.autostate+0x2c,'I')==(k+1 if k<8 else 0)
  assert q.get(q.autostate+0x28,'Q')==0
  gap_windows.append(dict(base=hex(base),actual_input_calls=9,held_attempts=8,ninth_cleared=True,foreign_lock_preserved=True))
 for scenario,dt,sprint,base in [('reverse',1.,True,0x7100000000),('quarter_steps',1.,True,0x7100000000),('alternating_reverse',1.,True,0x7100000000),('sweep720',1.,True,0x7100000000),('reverse',.5,True,0x100000000),('sweep720',.5,True,0x100000000),('reverse',3.,True,0x100000000),('sweep720',3.,True,0x100000000),('reverse',1.,False,0x7100000000),('sweep720',1.,False,0x7100000000)]:
  q=m.Loop(True,(),base);m.prime(q,dt);q.sprint=sprint;frames=[]
  for k in range(int((90 if scenario=='sweep720' else 36)/dt)):
   t=k*dt
   if scenario=='reverse':angle=math.pi if t<10 else 0.
   elif scenario=='quarter_steps':angle=math.pi+math.floor(t/6)*math.pi/2
   elif scenario=='alternating_reverse':angle=math.pi if int(t/6)%2==0 else 0.
   else:angle=math.pi+math.radians(720)*t/30
   axes=(round(63*math.sin(angle)),round(63*math.cos(angle)))
   q.frame(axes=axes,anchor=q.anchor);tick=q.ticks[-1]
   err=abs(m.wrap(tick['camera_before']-tick['left_angle']-tick['body_after']))
   frames.append(dict(frame=k,time_units=t,error_deg=math.degrees(err),forward=bool(tick['held']&1),phase=q.get(q.autostate,'I'),**tick))
  assert not any(v['phase']==2 for v in frames)
  onset=math.ceil(10/dt)*dt
  observed=frames[math.ceil((10 if scenario=='reverse' else 6)/dt):]
  blocked=sum(not v['forward'] for v in observed)
  settled=next(((v['time_units']-onset+dt)/30 for v in observed if v['error_deg']<5),None) if scenario=='reverse' else None
  if scenario=='sweep720':assert blocked==0,(scenario,dt,blocked)
  if scenario=='reverse':assert settled is not None and settled<=.31,(dt,settled)
  rapid.append(dict(scenario=scenario,dt=dt,sprint=sprint,base=hex(base),frames=len(frames),blocked_frames=blocked,observed_frames=len(observed),under5deg_seconds=settled,mean_error_deg=sum(v['error_deg'] for v in observed)/len(observed),actual_entries=q.actual_package_entries,rows=frames))
  print('actual rapid',scenario,dt,sprint,flush=True)

actual.assert_unchanged()
out=dict(passed=True,smoke_only=smoke,actual_package=actual.meta,
 test_source_sha256={n:hashlib.sha256((O/n).read_bytes()).hexdigest() for n in ('movement-r5-actual-test.py','movement-r5-reload-test.py','auto-r5-extra-test.py')},
 ordinary_cases=loops,reload_cases=reload_rows,alternate_wall_cases=extras,hard_resets=resets,rapid_turn_cases=rapid,transient_window_cases=gap_windows,
 frames=sum(x['frames'] for x in loops+reload_rows+extras+rapid),
 scope=['All executed patch bytes read from final four IPS, including scattered main islands and cross-module SUB->SDK calls.',
        'Original input continuation, original FCV root-motion asset path, run yaw tail, native camera/collision/final publication, and native2B86A0 reload displacement.',
        'No private contiguous candidate replacement and no yaw oracle fed into actual movement or camera.'],
 limits=['Separate original native FCV address space transfers actual yaw/dt/scale/position; full locomotion state selection and player capsule-world collision are outside this fixture.',
         'Camera geometry uses analytic wall planes and rest-head fixture; exact device room geometry/thread scheduling needs unified device verification.',
         'Reload phase4->ownedready progression is explicitly controlled; unchanged native ammo/upper-body playback is verified by other release suites.'])
path=O/('movement-r5-actual-smoke-results.json' if smoke else 'movement-r5-actual-results.json')
path.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'passed':True,'smoke_only':smoke,'frames':out['frames'],'actual_package':actual.meta},indent=2))
