"""Finalize owned candidate evidence. No shared source/build/package mutations."""
from pathlib import Path
import hashlib,json,sys
O=Path(__file__).parent;R4=O.parent/'crm-p3-r4'
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda n:json.loads((O/n).read_text())
names=('auto-r5-candidate.S','movement-r5-input-candidate.S')
sources={n:sha(O/n) for n in names}
reports={n:load(n) for n in ('auto-r5-loop-results.json','auto-r5-policy-results.json','movement-r5-reload-results.json','auto-r5-extra-results.json','movement-r5-turn-results.json')}
for name,r in reports.items():
 assert r['passed'],name
 assert all(r['source_sha256'][n]==h for n,h in sources.items()),name
 for n,h in r['source_sha256'].items():assert sha(O/n)==h,(name,n)
loop=reports['auto-r5-loop-results.json'];pol=reports['auto-r5-policy-results.json'];reload=reports['movement-r5-reload-results.json'];extra=reports['auto-r5-extra-results.json']
assert len(loop['cases'])==12 and reload['cases']==30 and reload['frames']==2670
assert len(extra['wall_cases'])==3 and len(extra['hard_restore'])==4
for r in loop['cases']:
 if r['candidate'] and r['scenario'] in ('stable','busy','torn','pin'):assert r['max_heading_drift_deg']<.001
 if r['candidate'] and r['scenario']=='steer':assert r['first_steer_step_error_deg']<.001
 assert r['activation_seconds']==(1. if r['candidate'] else 2.5)
raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes();assert hashlib.sha256(raw).hexdigest()=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
dis=Cs(CS_ARCH_ARM64,CS_MODE_ARM);evidence=[]
for start,end in ((0x260a9c,0x260ad0),(0x30d838,0x30d888),(0x30d8d0,0x30d904),(0x30dd8c,0x30ddfc),(0x2b8f30,0x2b8f48)):
 evidence.append(f'Original flat [{start:08X},{end:08X}), SHA c4170af8...')
 evidence.extend(f'{i.address:08X} {i.bytes.hex()}  {i.mnemonic} {i.op_str}' for i in dis.disasm(raw[start:end],start))
 evidence.append('')
(O/'movement-r5-native-evidence.asm.txt').write_text('\n'.join(evidence)+'\n')
old={(x['scenario']):x for x in loop['cases'] if not x['candidate']}
new={(x['scenario']):x for x in loop['cases'] if x['candidate']}
result=dict(passed=True,baseline_manifest_sha256=loop['baseline_manifest_sha256'],sources=sources,
 code_bytes={n:len((O/(n+'.bin')).read_bytes()) for n in names},code_sha256={n:sha(O/(n+'.bin')) for n in names},
 old_code_bytes={'camera-r4-auto.S':448,'input-main-islands.S':696},growth_bytes=284,new_original_hooks=0,new_rw_allocation_bytes=0,
 state={'range':'main+B2CC80..B2CCB0','plus28':'f32 active entry left angle, circular radians','plus2C':'u32 input consecutive transient gaps, max8 successes then hard clear','reset':'phase=0,eligible=0,entry-angle/gap=0; no pose restore may restore these fields'},
 parameters={'delay_native_units':30,'delay_seconds':1.,'left_turn_release_radians':.08,'left_turn_release_degrees':4.583662,'same_stick_after_camera_settles':'keep original world intent until deliberate angular change/center/manual/mode reset','transient_max_input_attempts':8,'ordinary_turn_cap_radians_per_dt':.6,'ordinary_turn_gain':'x=ln(2)*clamp(dt,0,3); gain=12*x/(12+6*x+x*x), finite dt only'},
 tests={'ordinary_closed_loop_cases':12,'ordinary_closed_loop_frames':sum(x['frames'] for x in loop['cases']),'alternate_aslr_wall_cases':3,'alternate_aslr_wall_frames':sum(x['frames'] for x in extra['wall_cases']),'policy_counts':pol['counts'],'reload_closed_loop_cases':30,'reload_closed_loop_frames':2670,'hard_restore_cases':4},
 reproduction={k:{'R4_body_drift_degrees':old[k]['max_heading_drift_deg'],'R5_body_drift_degrees':new[k]['max_heading_drift_deg']} for k in ('busy','torn','pin')},
 steering_reproduction={'R4_first_new_direction_step_error_deg':old['steer']['first_steer_step_error_deg'],'R5_first_new_direction_step_error_deg':new['steer']['first_steer_step_error_deg']},
 evidence={n:sha(O/n) for n in reports},native_evidence_sha256=sha(O/'movement-r5-native-evidence.asm.txt'),
 limits=['Controlled transient-gap injection reproduces the hardware symptom; which exact scheduling/read-failure event occurs on the Switch has not been observed.','Camera collision uses actual native routines with analytic planes and rest-head fixture, not original room meshes. Original player capsule-world collision is not simulated.','Ordinary native FCV motion uses a separate original-code address space with actual yaw/scale/dt/position transfer. It does not consume a mathematical expected-yaw oracle.','Reload combined fixture executes actual original2B86A0 and actual producer/snapshot/SDK movement but supplies explicit phase4->ready0 progression; ammo timing/upper-body asset playback remain the unchanged R4 path.','Root observer and transition/ease candidates are not integrated here. Root must rerun actual final relocated joint payload tests.'])
(O/'auto-r5-review.json').write_text(json.dumps(result,indent=2)+'\n')
text=f'''R5 auto movement/reference candidate — independently tested, ready for root integration

Files and exact source SHA256
auto-r5-candidate.S (524 B): {sources[names[0]]}
movement-r5-input-candidate.S (904 B): {sources[names[1]]}
Combined growth 284 B over frozen R4; no new original instruction hook and no
new RW allocation. Parent alone chooses production layout and merges observer.
The .bin files use private fixture addresses 1C40000/1C41000; DO NOT deploy them.

Established failure mechanisms
1. R4 phase2 returned the old camera reference regardless of new left angle.
   Without centering, a deliberate right turn used the pre-orbit screen basis.
   Closed-loop first steering step differed from current-screen target by
   {old['steer']['first_steer_step_error_deg']:.6f} degrees (opposite turn).
2. input_busy and input_no_pin cleared phase/eligibility immediately. During an
   in-progress automatic camera orbit, the next input used the changed real
   view again. Three injected busy/torn frames produced 61.879427 degrees of
   body drift; pin shortages produced 176.653479 degrees. With no injected gap,
   R4's fixed-stick case stayed stable. The precise hardware trigger is unknown.
3. Those exits could leave original low direction bits available to the native
   run-turn consumer 30DD8C..30DDFC; native instructions write P+B4. The candidate
   normalizes accepted transient frames to forward/current body heading and
   analog magnitude, avoiding a fallback into native tank-turn input.

Policy
- Ordinary walk/run turns use gain 12x/(12+6x+x*x), x=ln(2)*clamp(dt,0,3),
  approximating a one-frame half-life at dt1, with a .6rad/dt maximum step.
  Old .25/.2 steering could not track rapid sweeps; .5/.4 still fell behind
  extended720deg/s input. The original1.22rad forward threshold is retained.
  New code introduces no math import or persistent state. Held aim still
  bypasses ordinary body-yaw rewriting. See movement-r5-turn-results.json.
- Auto delay is 30 native30Hz units = 1 second at dt.5/1/2/3.
- Capture left angle at activation. Keep frozen world reference during camera
  orbit AND after camera settles while that angular intent stays unchanged.
- Circular angular difference >.08 rad (~4.58 deg), measured from activation
  rather than last frame, releases it to the current screen immediately. Slow
  cumulative deliberate steering is therefore detected. Radius-only changes do
  not release. Ending the orbit itself never causes an automatic180-degree flip.
- Manual right X/Y input, aim, menu/stop/other rejected common gate, center,
  player change or lost RUN hard-clears phase, eligible and both new fields.
- Short-gap hold requires current full common gate, existing phase2, same player,
  eligible, current RUN, nonzero radial left, neutral right. It does not mutate
  camera targets or a lock held by another thread. At most8 consecutive input
  attempts are held; the9th clears. A complete valid input reference clears the
  gap counter. This is an input-attempt bound, not a promise of wall-clock time.

State contract (existing audited48 B)
CC80+28: f32 active entry left angle. CC80+2C: u32 consecutive input gaps.
Existing offsets0..27 and reload x5 vector ABI remain unchanged. Main input
epoch and SUB snapshot epoch each advance only at their existing update sites;
the gap helper never replays producer, increments epochs or publishes snapshots.
Only input touches the gap count in normal operation; hard reset may clear it.
Pose restoration after menu/aim must NOT restore any auto fields. Verified
actual one-press L3 history does not restart RUN/auto without a new user edge.

Precise ABI
camera_r4_auto_reference: input s0 actual view, w0 eligibility, w23 left-angle
bits, x20 currentP. Returns s0 selected reference. Preserves x18..29 (including
w23), callee FP, FPCR/FPSR. Scratch x8,x9,s1,s2,NZCV; w0 unchanged by this body.
The inherited short header's FP-scratch wording must be read with this explicit
R5 clarification: the new circular-angle comparison uses s1/s2.
input_r5_hold_heading is INTERNAL to the fully-saved input wrapper, not a public
AAPCS helper: changes x28 held output and w23 forward flag intentionally. Scratch
x0,x8..10,x17,s0..3,NZCV; existing wrapper restores original caller GPR/FP/status.
Its x17 saves LR across existing omni_forward, which does not clobber x17.

Observer integration (parent agreement)
After successful STXR, x19=MID,x20=gateP/0,x21=G,x22=P2state,x24=input,
x25=mainbase,x26=savedFPCR,x27=savedFPSR,x28=currentheld are all live.
Preserve x18 and those callee-saved registers. Before the first angle calculation,
there are no live FP results and x23 has not yet become left-angle bits.
Agreed clean insertion: only x20==0 path calls classification+observe(SOFT/AIM/HARD)
before input_invalidate. FREE is observed by camera after valid gate/owner;
final publication snapshots the view. Busy/torn/no-pin are not mode changes and
must not be sent to observer. Thus the new gap policy and transition persistence
remain separate. No root observer code is included in these candidate sources.

Evidence
- 12 original FCV/run-turn/input/final-camera sequences, 1830 moving frames:
  R4 controlled failures reproduced; R5 busy/torn/pin body drift0 degrees;
  first screen-relative steering error{new['steer']['first_steer_step_error_deg']:.9f} degrees.
- 3 alternate-ASLR wall-hit loops, 433 frames, dt.5/1/3; actual native collision
  branch hits and final camera publication retained. Fixed-stick body drift0.
- 30 actual SUB->SDK/native moving-reload loops,2670 frames, two ASLR layouts,
  dt.5/1/3, phase4->ownedready0, stable/steer/manual/busy/torn. Native displacement
  matched the actually selected view vector within .01 unit; no yaw oracle feed.
- 960 reference boundaries,8 timer cases,40 transient/hard gates,32 faster
  ordinary-input numerical checks plus32 unchanged held-aim differentials,
  18 max-gap attempts,4 hard-mode/pose-restore cases.
- Full native260AA0..260D70 edge/previous bookkeeping executes; test uses one
  actual L3 pulse, then release, rather than inventing a rising edge every frame.

Limits
Analytic camera planes and controlled mode phases are not actual room meshes,
player capsule collision or hardware thread timing. The final parent-relocated
payload plus observer/ease changes still needs its integrated regression and
later unified hardware test. No frozen R4, shared ASM, payload, Git or device state
was modified by this task. Native ammo/weapon functions were not patched.
'''
(O/'auto-r5-review.txt').write_text(text,encoding='utf-8-sig')
print(json.dumps({k:result[k] for k in ('passed','sources','code_bytes','growth_bytes','tests','reproduction','steering_reproduction')},indent=2))
