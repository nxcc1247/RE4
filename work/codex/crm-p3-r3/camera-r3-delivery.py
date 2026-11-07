"""Package independent camera candidate evidence; never edits integrated sources."""
from pathlib import Path
import hashlib,json,sys
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN
O=Path(__file__).parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
sim=json.loads((O/'camera-r3-simulation-results.json').read_text())
geo=json.loads((O/'orbit-r3-framing-results.json').read_text())
rel=json.loads((O/'orbit-r3-standalone-results.json').read_text())
assert sim['passed'] and geo['passed'] and rel['passed']
for n,h in sim['candidate_source_sha256'].items():assert sha(O/n)==h,(n,'source changed after simulation')
assert sha(O/'orbit-r3-standalone.S')==rel['source_sha256']
# Geometry test hashes read_text().encode() to normalize CRLF. Record both forms.
assert hashlib.sha256((O/'orbit-r3-framing.S').read_text().encode()).hexdigest()==geo['source_sha256']
ranges=[(0x17F40,0x18394),(0x18990,0x18F30),(0x19CCC,0x19E14),(0x10940,0x10B60),(0x2A58B0,0x2A5A20)]
md=Cs(CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN)
lines=['Original main flat AArch64 evidence; all addresses are flat, IPS offset=flat+0x100.']
for a,b in ranges:
 lines.append(f'\n[{a:X},{b:X})')
 lines.extend(f'{i.address:08X} {i.bytes.hex().upper()} {i.mnemonic} {i.op_str}' for i in md.disasm(raw[a:b],a))
(O/'camera-r3-native.asm.txt').write_text('\n'.join(lines)+'\n')
hooks={hex(a):raw[a:a+4].hex().upper() for a in (0x19CCC,0x19CDC,0x19CE0,0x19D18,0x19D20,0x19D70,0x19D84)}
evidence={'passed':True,'original_sha256':hashlib.sha256(raw).hexdigest(),'native_original_bytes':hooks,
 'candidate_scope':'Independent candidates only; root must integrate/relink/validate final package; no device writes',
 'inline_budget':{'main_full':1940,'main_limit':1968,'main_delta_vs_r2':28,'sub_full':1832,'sub_limit':1848,'sub_delta_vs_r2':12,'sdk_unchanged':1696},
 'components_bytes':{'upright_replacement':60,'old_rotate':88,'inline_orbit':208,'old_orbit':204,'postcollision':52,'follow_addition':12,'standalone_orbit':220},
 'native_simulation':{'passed':True,'variant_frames':sum(len(r['frames']) for r in sim['records']),'paired_fallback_frames':48,'summary':sim['summary'],'limits':sim['limits']},
 'geometry':{k:geo[k] for k in ('executed_cases','radius','pivot_y','neutral_depth','neutral_depth_ratio','neutral_eye_y','eye_y_range','angle_range_degrees','max_body_pivot_abs_ndc','neutral_minimum_margin_summary','all_pitch_minimum_margin_summary')},
 'standalone':rel,
 'hashes':{n:sha(O/n) for n in ('camera-r3-upright.S','orbit-r3-framing.S','orbit-r3-standalone.S','camera-r3-postcollision.S','camera-r3-follow.S','camera-r3-simulation.py','orbit-r3-framing-test.py','orbit-r3-standalone-test.py','camera-r3-native.asm.txt','camera-r3-simulation-results.json','orbit-r3-framing-results.json','orbit-r3-standalone-results.json')},
 'remaining_limits':['Infinite one-sided planes are geometry fixtures, not RE4 rooms. Corner/backface/dynamic-mesh correctness remains hardware work.',
 'Changing E1 to the body-view pivot changes native query start. Follow now translates all three points; a pivot inside solid geometry is not covered.',
 'The X-only filter is removed only in accepted ordinary Chase. Native radial retraction/extension can still change distance abruptly at geometric edges.',
 'A higher shoulder-oriented camera intentionally crops shoes at neutral in the nominal envelope; body pivot remains on screen, full-body visibility is not promised.',
 'Upright replacement removes native terrain tilt from the local camera matrix. Translation, player skeleton/physics and native collision path remain intact.',
 'No Switch execution or real camera rendering was performed by this agent.']}
(O/'camera-r3-evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
report='''R3 independent camera candidates — ready for root integration

Outcome and files
The camera correction is ready in four independent candidates: camera-r3-upright.S,
orbit-r3-standalone.S (or inline orbit-r3-framing.S), camera-r3-postcollision.S,
and camera-r3-follow.S. No shared actual implementation, frozen R2, package or device
was edited. Root must relink the final module layout and rerun final integration.

Native causes reproduced
1. 19CCC calls 18520, then 19CDC calls 18990 with base=outerSP+58,
   offsets=outerSP+28 and collision output=outerSP+8. 18990 casts from E1 toward E0
   (18BBC -> 10940), plus side rays (18C44,18D28) and extra near-camera checks.
   It selects the nearest valid eye while preserving Target. R2's E1 != Target
   means wall retraction changes the viewing yaw, even with no user yaw change.
2. After collision, 19D18..19D44 applies 0.4new + 0.6old to only local EyeX and
   TargetX, using histories 1132A30/1132A3C. Y and Z are copied immediately.
   This asymmetric filter adds yaw lag and can undo the collision-safe position.
3. 17F40/18194..18320 uses QFPS+210 ground-up with +278 blend, SLERP at 1821C,
   and cross products to build the local base. R2 rotates this tilted/nonunit base
   around world Y, retaining slope pitch/roll. Pitch then leaks into world yaw.
   In the changing-normal walk fixture, heading deviation reached 8.8185 degrees.

Small corrective changes
camera-r3-upright.S replaces camera_rotate through the old columns loop (88 ->60 B).
It creates yaw-only world-up X/Z rows from state+14, using existing sinf/cosf.
It keeps all three translation cells unchanged. This affects camera stack data,
not the player, slope physics, skeleton or weapon state.

Orbit sets E1=Target=body-view pivot. The horizontal view direction and shoulder
offset stay unchanged. Follow MUST translate E0/E1/Target together; the extra three
instructions in camera-r3-follow.S (+12 B) fix renewed drift during wall walking.
Leaving the old follow would invalidate the collision-alignment fix.

camera-r3-postcollision.S is a 52 B helper. Replace flat19CE0 original E10B40BD
(ldr s1,[sp,#8]) with BL. After integer-only crm_gate returns this x20 player,
seed the two old-X histories from the current collision output; original smoothing
then becomes identity. Replay original ldr s1 and return. It does not replace any
10940/18990 query or write final world eye/target. Gate rejection retains old behavior.
Its LR-in-x17 convention requires the verified crm_gate clobber contract to remain
x0..x3/x8..x10/NZCV only. The original continuation reloads other clobbered operands.

Higher framing and ABI
Pivot Y=1450; neutral horizontal depth=2400 versus R2 2700 (11.11% closer).
Neutral eye Y=2346.7178 versus 2058.8074 (+287.9104); both eye and target change.
Same held-pitch map as R2: sine=.65*p-.35 when p>=0, otherwise .5*p-.35.
Limits are +17.46 degrees looking up and -58.21 looking down; eye Y681.38..3627.74.
Roll/FOV are unchanged. The body pivot stays onscreen across the 20 native tables;
this closer/higher framing intentionally crops feet in the nominal neutral envelope
(bottom margin -13.34%; with 272 lag stress -24.25%). It is not a full-body promise.

orbit-r3-standalone.S is 220 B including constants. Inputs x23=offsets,
s0=this call's usedBlend. Return w0=1 when written, 0 when rejected, then RET.
Clobbers x0/x9/x16/x17/s0..7/NZCV; preserves x18, callee registers, LR and SP.
No external branches, calls, stack or state. Root may place it in RTLD and call
after the ordinary Chase gate; cbz w0 exits pose, otherwise continue follow.

Offline evidence
Geometry: 39,192 ARM64 executions, 20 original tables, full pitch/yaw grid,
held-pitch trajectories, finite/degenerate checks, ABI and write bounds passed.
Standalone: 1,818 executions at two far-apart code addresses; exact byte output
matches inline, code bytes are position-independent, w0 success/reject checked.
Native path: 3,840 frames (4 variants x 8 scenarios x120), plus 48 paired gate-fail
frames, passed. Actual 17F40,18520,18990,10940 and publication ran in Unicorn.
Back-wall walking R2 max requested-to-published yaw error=17.00756 degrees;
full R3=0.00001482. Static walls R2 about14.3223 degrees; full R3<=0.00001452.
Changing-normal heading deviation R2=8.8185 degrees; full R3<=0.00000171.
Collision hit frames remained present. Gate-fail published points matched R2 exactly.

Budget before root RTLD relocation
Main 1940/1968 (+28): upright -28, inline orbit +4, postcollision +52.
SubSDK 1832/1848 (+12 follow); SDK1696 unchanged.
Standalone 220 replaces inline208 but needs root's cross-module bridge; final budget
depends on that layout and is not asserted by this independent candidate report.

Limits and hardware checks
The lower C4A0 family uses analytic one-sided planes; C870/8330 return no hit.
These are geometry fixtures, not real rooms. Actual corner edges, backfaces, moving
objects, special camera modes and thread scheduling remain untested. 317630/337140
are controlled API doubles. QFPS output is copied to G by the harness, not the full
outer dispatcher. The original collision solver still runs, but changing its E1
start is not proof of equivalent collision safety if the followed pivot lies in solid
geometry. Check tight corners, stairs, ledges, slope changes and entering/exiting aim.
Removing the asymmetric X filter fixes its yaw lag; native radial collision changes
can still produce distance changes at edges. It is not a guarantee of all-room smoothness.

Reproduce
python orbit-r3-framing-test.py
python orbit-r3-standalone-test.py
python camera-r3-simulation.py
python camera-r3-delivery.py
Use D:\\REA\\Tools\\python\\python.exe. Scripts only write independent candidate evidence.
See camera-r3-evidence.json for hashes/summary and camera-r3-native.asm.txt for bytes.
'''
(O/'camera-r3-design.txt').write_text(report,encoding='utf-8')
print(json.dumps({'passed':True,'report':str(O/'camera-r3-design.txt'),'evidence':str(O/'camera-r3-evidence.json'),'hooks':hooks,'native_frames':evidence['native_simulation']['variant_frames'],'standalone_bytes':rel['code_bytes']},indent=2))
