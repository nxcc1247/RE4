"""Freeze steering evidence, exact byte identity, dt boundaries and input ABI."""
from pathlib import Path
import json,hashlib,importlib.util,math,struct,itertools,sys
O=Path(__file__).parent;sys.path[:0]=[str(O),r'D:\RE4\work\codex\pydeps']
from asm_util import assemble
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
report=json.loads((O/'movement-r5-turn-results.json').read_text());assert report['passed']
for n,h in report['source_sha256'].items():assert sha(O/n)==h,n
text=(O/'movement-r5-turn-timed_half_cap06.S').read_text(encoding='utf-8')
symbols=json.loads((O/'movement-r5-input-candidate.S.symbols.json').read_text())
labels={line.split(':',1)[0].strip() for raw in text.splitlines() if ':' in (line:=raw.split('//')[0].strip())}
blob,_=assemble([text],0x1c41000,{k:v for k,v in symbols.items() if k not in labels})
assert blob==(O/'movement-r5-input-candidate.S.bin').read_bytes(),'selected steering differs from delivered candidate'

# Reuse only the policy fixture definition, not its previous test/report loop.
source=(O/'auto-r5-policy-test.py').read_text(encoding='utf-8')
source=source[:source.index('for base in (0x7100000000,0x100000000):')]
ns={'__file__':str(O/'auto-r5-policy-test.py')};exec(compile(source,'policy fixture','exec'),ns)
Direct=ns['Direct'];m=ns['m'];a=ns['a'];rows=[]
for base,dt in itertools.product((0x7100000000,0x100000000),(-math.inf,math.nan,math.inf,-3.,-0.,0.,.001,.25,.5,1.,2.,3.,4.,100.)):
 d=Direct(base);a.prime(d)
 camera=a.p.oracle.yaw(a.p.oracle.vec(d.u.mem_read(d.g+0x14c,12)),a.p.oracle.vec(d.u.mem_read(d.g+0x158,12)))
 before=m.wrap(camera+.8);d.put(d.p+0xb4,'f',before);before=d.get(d.p+0xb4,'f');d.put(d.g+0xa4,'f',dt)
 d.input(axes=(40,50))
 actual=d.get(d.p+0xb4,'f')
 if not math.isfinite(dt):
  assert actual==before and d.get(d.state+4,'I')==0
  error=0.
 else:
  px,py=struct.unpack('<ii',d.u.mem_read(d.b+0xb2c7b0,8))
  err=m.wrap(camera-math.atan2(px,py)-before);time=min(3.,max(0.,dt));x=math.log(2)*time
  gain=12*x/(12+6*x+x*x);expected=m.wrap(before+max(-.6*time,min(.6*time,gain*err)))
  error=abs(m.wrap(actual-expected));assert error<3e-6,(base,dt,actual,expected)
 rows.append(dict(base=hex(base),dt=dt if math.isfinite(dt) else str(dt),reject_nonfinite=not math.isfinite(dt),max_yaw_error_rad=error))

cases=report['cases'];chosen=[r for r in cases if r['profile']=='timed_half_cap06']
comparison=[]
for p in ('original','half_cap04','timed_half_cap06'):
 r=next(x for x in cases if x['profile']==p and x['scenario']=='reverse' and x['dt']==1 and x['sprint'])
 sweep=next(x for x in cases if x['profile']==p and x['scenario']=='sweep720' and x['dt']==1 and x['sprint'])
 comparison.append(dict(profile=p,reverse_under5deg_seconds=r['reverse_settle_under5deg_seconds'],reverse_blocked_frames=r['blocked_frames'],sweep_blocked_frames=sweep['blocked_frames'],sweep_observed_frames=sweep['observed_frames'],sweep_mean_error_degrees=sweep['mean_error_deg']))
out=dict(passed=True,source_sha256={n:sha(O/n) for n in ('movement-r5-input-candidate.S','auto-r5-candidate.S','movement-r5-turn-review.py')},
 code_bytes=len(blob),code_sha256=hashlib.sha256(blob).hexdigest(),selected_variant_byte_identical=True,
 turn_results_sha256=sha(O/'movement-r5-turn-results.json'),closed_loop_cases=len(cases),closed_loop_frames=sum(r['frames'] for r in cases),
 comparison=comparison,dt_abi_cases=rows,dt_under5deg_reverse_seconds={str(r['dt']):r['reverse_settle_under5deg_seconds'] for r in chosen if r['scenario']=='reverse' and r['sprint']},
 gain_max_abs_error_0to3=report['gain_max_abs_error_0to3'],
 unchanged=['held-aim gate and original1.22rad forward threshold','auto phase2 same-stick reference and short-gap policy','native motion/collision/animation APIs and amplitude cache'],
 changed='Ordinary gain .25 -> 12*x/(12+6*x+x*x), x=ln(2)*clamp(dt,0,3); cap .2 -> .6 rad/dt. Nonfinite dt rejects.',
 limits=report['limits'])
(O/'movement-r5-turn-review.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
lines=['R5 ordinary steering responsiveness — owned candidate, not a deployed build',
 f"Source: {out['source_sha256']['movement-r5-input-candidate.S']}",
 f"Code: {len(blob)}B; selected closed-loop variant exactly equals delivered candidate bytes.",
 'Gain approximates one native-frame half-life with dt scaling. Cap .6rad/dt (~1031deg/s at30Hz).',
 'Original forward threshold1.22rad remains; an immediate reversal may briefly wait to face movement.',
 'No new import/state/hook. Added36B over the previous868B R5 input candidate.',
 '', 'Closed-loop comparison (actual input/native FCV/native final camera):']
lines += [json.dumps(r) for r in comparison]
lines += ['',f"18 sequences/{out['closed_loop_frames']} frames;28 actual input dt/ABI checks at two ASLR layouts.",
 f"180 reversal settling dt.5/1/3: {out['dt_under5deg_reverse_seconds']} seconds.",
 'The .5/.4 starting proposal could not keep pace with a3-second720deg/s sweep; the selected candidate did.',
 'Repeated exact180 reversals every200ms still have11/30 blocked-forward frames versus19/30 old.',
 'This is intentional facing safety, not a claim of zero response latency at every possible input rate.',
 '',*out['limits']]
(O/'movement-r5-turn-review.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8-sig')
print(json.dumps({k:v for k,v in out.items() if k not in ('dt_abi_cases','limits')},indent=2))
