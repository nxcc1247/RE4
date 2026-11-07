"""Summarize independent heel review, with source/results binding."""
from pathlib import Path
import json,hashlib,sys,struct
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN
O=Path(__file__).parent
review=json.loads((O/'ground-r3-review-results.json').read_text())
native=json.loads((O/'ground-r3-review-native'/'ground-r3-heel-results.json').read_text())
assert review['passed_abi_gates_math'] and native['passed'] and not review['defensive_defects']
for n,h in review['source_hashes'].items():assert hashlib.sha256((O/n).read_bytes()).hexdigest()==h,(n,'source changed')
individual=[];flat_changed=[];negative=[0,0];minima=[float('inf')]*2;maxflat=0
for row in native['rows']:
 changes=[]
 for a,b in zip(row['before'],row['after']):
  delta=b['clearance']-a['clearance'];negative[0]+=a['clearance']<0;negative[1]+=b['clearance']<0
  minima[0]=min(minima[0],a['clearance']);minima[1]=min(minima[1],b['clearance'])
  if delta<-.01:individual.append((row['arc'],row['frame'],row['geometry'],a['id'],a['end'],delta))
  if row['geometry']=='flat':maxflat=max(maxflat,abs(delta))
  if abs(delta)>.001:changes.append(delta)
 if row['geometry']=='flat' and changes:flat_changed.append((row['arc'],row['frame']))
assert not individual
raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes();md=Cs(CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN)
asm=['Original main flat; native BL292A68 bytes='+raw[0x292A68:0x292A6C].hex().upper(),
     'no-floor constant6E890C='+str(struct.unpack_from('<f',raw,0x6E890C)[0])]
for start,end in ((0x82B0,0x8330),(0x292938,0x292AF0),(0x292C2C,0x292CE0)):
 asm.append(f'\n[{start:X},{end:X})')
 asm.extend(f'{i.address:08X} {i.bytes.hex().upper()} {i.mnemonic} {i.op_str}' for i in md.disasm(raw[start:end],start))
(O/'ground-r3-review-native.asm.txt').write_text('\n'.join(asm)+'\n')
summary={'decision':'No remaining code blocker found in reviewed 388-byte candidate after second no-floor fix; useful bounded support proxy, not proof of room/mesh fix.',
 'code_bytes':review['code_bytes'],'code_sha256':review['code_sha256'],'direct_cases':len(review['cases']),
 'native_cases':native['cases'],'native_improved_min_contact':native['improved'],'native_unchanged_min_contact':native['unchanged'],
 'individual_contact_regressions':individual,'negative_proxy_contacts_before_after':negative,'minimum_proxy_clearance_before_after':minima,
 'flat_changed_poses':flat_changed,'max_flat_contact_delta':maxflat,'source_hashes':review['source_hashes'],
 'fixed_defect':review['fixed_defect'],'limitations':review['limits']}
(O/'ground-r3-review.json').write_text(json.dumps(summary,indent=2)+'\n')
text=f'''Independent review of ground-r3-heel-candidate.S

Decision: no remaining code blocker found in the reviewed {review['code_bytes']}-byte
candidate after adding the second no-floor check. The support proxy is a useful,
bounded experiment. Synthetic floor success is not proof that the screenshot's
actual room/mesh/animation problem is fixed.

Confirmed native contract
Original flat292A68 is BL82B0 (12D6F597). Inputs are x0=SAT context,
x1=world query point, x2=0, w3=0 and s0/s1=up/down query ranges.
Native82B0 returns the 6E890C sentinel -100000 when its collision query has no hit.
At this call x28=player, x21=IK root and x26=ankle. The native bit8 path at
292C2C uses ankle+108 as the toe child. The wrapper's stricter non-arm/bit8 gate
matches the intended chain and preserves original IK execution/clearance offset.

ABI and writes
The 0xA0 frame is 16-byte aligned, with separate matrix, query-point, float and
saved-register storage. x19/x20/x21/x22/x29/LR are restored; x23..28/x18 and low
d8..15 remain untouched. Main base from x17 is saved before the first query.
Original query arguments arrive unchanged; the second query reuses saved context
and scalar ranges. Tests deliberately destroy all permitted caller-saved registers
in query doubles. No helper writes reach player root, bones or input memory.
The reviewed script executes actual matrix concatenation279460.

Gates and numerical behavior
Packed main/move admits main0 and move0..3 or6; nonzero main and other move states
reject. Owner mismatch, arm bit4, absent leg bit8 and missing child reject.
Toe Z is bounded to abs<=256 and rejects NaN/Inf. Nonfinite/native no-floor toe
results skip the added query. Heel NaN/+Inf, excessive compensation and second
no-floor preserve the native toe result; -Inf is dominated by the finite toe value.
Support is max(toeFloor,heelFloor-deltaY). A compensation greater than256 is
REJECTED, not clamped. Exactly256 is accepted. The original native toe height/
shoe-thickness offset remains applied downstream. No player root displacement.

One defect found and fixed
The old372-byte helper compensated the second -100000 sentinel before checking it.
toeFloor=-99975, heelReturn=-100000, deltaY=-100 incorrectly returned -99900.
The final388-byte helper checks it first; independent negative-world tests now
preserve valid floors both near and below the sentinel. Valid negative floors still
receive correct compensation. No actual shipped room at these coordinates is claimed.

Evidence
{len(review['cases'])} direct cases passed (hostile ABI, gate matrix, 256 boundary,
no-hit, NaN, infinities and negative-world floors). The original85-case native corpus
was independently rerun into ground-r3-review-native/; code hash matches this review.
32 minimum proxy clearances improved,53 unchanged; no individual toe/heel proxy
clearance decreased. Negative proxy contacts changed {negative[0]} to{negative[1]}.
Minimum proxy clearance changed {minima[0]:.4f} to{minima[1]:.4f}.
Of17 flat poses, {len(flat_changed)} change contact height (maximum {maxflat:.4f});
therefore flat-floor pose is NOT bit-identical in all cases.
The inverse-bind fixture is corrected: all119 rest-world translation components
are exactly cancelled by +110 inverse-bind translation, with identity rest rotation.
This validates the fixture construction used here, not all real runtime matrices.

Remaining practical limits
- The heel is inferred by mirroring toe local Z. Actual shoe heel extent, mesh
  thickness, deformed vertices and other equipment/character bounds are unknown.
- IK changes the ankle orientation after this query. The pre-IK heel proxy is a
  heuristic; the tests cover sampled shipped clips, not every animation phase.
- Synthetic flat/sloped/step surfaces exercise geometry, not actual SAT rooms,
  collision masks, moving platforms, triangle edges or thread scheduling.
- Raising support can raise the entire foot and alter knee bend, including flat
  poses; it may trade clipping for hovering. Step-edge discontinuity/pop is not
  bounded by the 85 sampled poses and must be checked with continuous hardware play.
- Native no-floor on the original toe deliberately skips heel-only support.
  This conservative choice preserves the original behavior at ledges.
- The wrapper adds at most one floor query per gated foot call; real cost and
  possible collision-query global scratch effects require integrated/runtime checks.

Reproduce: D:\\REA\\Tools\\python\\python.exe ground-r3-review-test.py
Then run ground-r3-review-report.py. Only review-owned output paths are written.
SHA256 code: {review['code_sha256']}
'''
(O/'ground-r3-review.txt').write_text(text,encoding='utf-8')
print(json.dumps(summary,indent=2))
