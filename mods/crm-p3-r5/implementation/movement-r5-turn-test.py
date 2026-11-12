"""Compare steering filters using the original native movement/camera loop.

This records actual input forwarding, native FCV position, and native camera
publication. No expected heading is fed back into the emulated scene.
"""
from pathlib import Path
import importlib.util,json,math,hashlib,sys
O=Path(__file__).parent
sys.path[:0]=[str(O),r'D:\RE4\work\codex\pydeps']
s=importlib.util.spec_from_file_location('turn_loop',O/'auto-r5-loop-test.py')
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
from asm_util import assemble
SHA=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
ORIGINAL=(O/'movement-r5-input-candidate.S').read_text(encoding='utf-8')
GAIN='''// Padé [2/2] for 1-exp(-ln(2)*dt): half error at dt=1, zero at dt=0.
// Finite dt has already been clamped to [0,3]. No new libm call or FP mode.
ldr s1, movement_r5_ln2
fmul s2, s5, s1
fmov s1, #6.0
fmul s6, s2, s1
fmadd s6, s2, s2, s6
fmov s1, #12.0
fadd s6, s6, s1
fmul s1, s2, s1
fdiv s1, s1, s6
fmul s4, s0, s1
'''
def variant(name):
 text=ORIGINAL
 # Permit reruns after the chosen candidate has been committed by its owner.
 if GAIN in text:
  text=text.replace(GAIN,'').replace('fsub s0, s0, s3\nbl crm_wrap\n','fsub s0, s0, s3\nbl crm_wrap\nfmov s1, #0.25\nfmul s4, s0, s1\n')
  text=text.replace('input_turn_rate: .word 0x3f19999a','input_turn_rate: .word 0x3e4ccccd')
  text=text.replace('\nmovement_r5_ln2: .word 0x3f317218\n','\n')
 if name=='half_cap04':
  text=text.replace('fmov s1, #0.25','fmov s1, #0.5').replace('input_turn_rate: .word 0x3e4ccccd','input_turn_rate: .word 0x3ecccccd')
 elif name=='timed_half_cap06':
  text=text.replace('fmov s1, #0.25\nfmul s4, s0, s1\n','')
  text=text.replace('ldr s1, input_turn_rate',GAIN+'ldr s1, input_turn_rate')
  text=text.replace('input_turn_rate: .word 0x3e4ccccd','input_turn_rate: .word 0x3f19999a')
  text+='\nmovement_r5_ln2: .word 0x3f317218\n'
 else:assert name=='original'
 labels={line.split(':',1)[0].strip() for raw in text.splitlines() if ':' in (line:=raw.split('//')[0].strip())}
 aliases=dict(m.IS);aliases.update(m.AS)
 code,sym=assemble([text],0x1c41000,{k:v for k,v in aliases.items() if k not in labels})
 (O/f'movement-r5-turn-{name}.S').write_text(text,encoding='utf-8')
 return code,sym,text

def axes_for(scenario,t):
 if scenario=='reverse':angle=math.pi if t<10 else 0.
 elif scenario=='quarter_steps':angle=math.pi+math.floor(t/6)*math.pi/2
 elif scenario=='alternating_reverse':angle=math.pi if int(t/6)%2==0 else 0.
 elif scenario=='sweep720':angle=math.pi+math.radians(720)*t/30
 else:raise ValueError(scenario)
 return (round(63*math.sin(angle)),round(63*math.cos(angle)))

def case(name,scenario,dt=1.,sprint=True,base=0x7100000000):
 code,sym,text=variant(name)
 q=m.Loop(True,(),base);q.u.mem_write(base+0x1c41000,code);m.prime(q,dt);q.sprint=sprint
 rows=[];n=int((90 if scenario=='sweep720' else 36)/dt)
 for k in range(n):
  axes=axes_for(scenario,k*dt)
  r=q.frame(axes=axes,anchor=q.anchor)
  tick=q.ticks[-1]
  desired=m.wrap(tick['camera_before']-tick['left_angle'])
  error=abs(m.wrap(desired-tick['body_after']))
  rows.append(dict(frame=k,time_units=k*dt,axes=axes,heading_error_deg=math.degrees(error),forward=bool(tick['held']&1),phase=q.get(q.autostate,'I'),**tick))
 assert not any(v['phase']==2 for v in rows), 'Rapid-angle cases should not enter auto'
 onset=math.ceil(10/dt)*dt
 section=rows[math.ceil(10/dt):] if scenario=='reverse' else rows[math.ceil(6/dt):]
 settled=None
 if scenario=='reverse':
  for v in section:
   if v['heading_error_deg']<5:settled=(v['time_units']-onset+dt)/30;break
 result=dict(profile=name,scenario=scenario,dt=dt,sprint=sprint,base=hex(base),frames=n,
  candidate_sha256=hashlib.sha256(text.encode()).hexdigest(),code_bytes=len(code),
  blocked_frames=sum(not v['forward'] for v in section),observed_frames=len(section),
  max_error_deg=max(v['heading_error_deg'] for v in section),
  mean_error_deg=sum(v['heading_error_deg'] for v in section)/len(section),
  reverse_settle_under5deg_seconds=settled,
  native_motion_calls=len(q.root.calls),native_run_turn_tails=q.native_turns,
  camera_native_counts=q.native_counts,rows=rows)
 print(json.dumps({k:v for k,v in result.items() if k not in ('rows','camera_native_counts')}),flush=True)
 return result

def run():
 rows=[]
 for name in ('original','half_cap04','timed_half_cap06'):
  for scenario in ('reverse','quarter_steps','alternating_reverse','sweep720'):
   rows.append(case(name,scenario))
 for dt in (.5,3.):
  for scenario in ('reverse','sweep720'):
   rows.append(case('timed_half_cap06',scenario,dt,base=0x100000000))
 for scenario in ('reverse','sweep720'):
  rows.append(case('timed_half_cap06',scenario,sprint=False))
 for r in rows:
  if r['profile']=='timed_half_cap06' and r['scenario']=='sweep720' and r['dt']<=1:
   assert r['blocked_frames']==0 and r['max_error_deg']<30,r
 baseline=next(r for r in rows if r['profile']=='original' and r['scenario']=='reverse')
 chosen=next(r for r in rows if r['profile']=='timed_half_cap06' and r['scenario']=='reverse' and r['dt']==1 and r['sprint'])
 assert chosen['reverse_settle_under5deg_seconds']<baseline['reverse_settle_under5deg_seconds']/2
 errors=[]
 for k in range(3001):
  dt=k/1000;x=math.log(2)*dt;actual=12*x/(12+6*x+x*x);expected=1-math.exp(-x)
  errors.append(abs(actual-expected));assert 0<=actual<1
 result=dict(passed=True,baseline_manifest_sha256=m.a.SHA(m.a.MANIFEST_BYTES),
  source_sha256={n:SHA(O/n) for n in ('auto-r5-candidate.S','movement-r5-input-candidate.S','movement-r5-turn-test.py')},
  chosen_profile='timed_half_cap06',gain_max_abs_error_0to3=max(errors),cases=rows,
  limits=['Actual native FCV and run-turn tail, native camera/collision against analytic fixtures; not a full locomotion animation state machine. Forward/neutral counts are the actual input output, not a model of idle animation transitions.',
          'No desired yaw oracle is supplied to movement or camera. Raw stick samples are quantized to the actual 63 fixture input and actual private4096 normalization runs.',
          'Turning gain and rate are proposed tuning values; hardware feel remains to be verified with the integrated release.'])
 (O/'movement-r5-turn-results.json').write_text(json.dumps(result,indent=2)+'\n')
 print('PASS',len(rows),'cases',sum(r['frames'] for r in rows),'frames',flush=True)
if __name__=='__main__':run()
