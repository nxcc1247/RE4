from pathlib import Path
import json,hashlib
O=Path(__file__).parent
r=json.loads((O/'camera-r3-fourmodule-results.json').read_text())
assert r['passed'] and r['paired_frames']==2432
for n,h in r['module_sha256'].items():assert hashlib.sha256((O/f'integrated-{n}.bin').read_bytes()).hexdigest()==h
for n,h in r['source_sha256'].items():assert hashlib.sha256((O/n).read_bytes()).hexdigest()==h
assert hashlib.sha256((O/'camera-r3-fourmodule-test.py').read_bytes()).hexdigest()==r['script_sha256']
entries={}
for row in r['geometry_comparisons']:
 for name,n in row['entries'].items():entries[name]=entries.get(name,0)+n
text='''Actual four-module R3 camera integration — PASS

This test reads current integrated-main/sdk/subsdk0/rtld.bin directly. It never
invokes build_layout or changes integrated payloads/shared source. All four cave
regions are cleared before installing their exact current bytes, avoiding stale
private-candidate instructions outside the actual payload length.

2,432 paired frames / 4,864 total native camera frame calls passed. At two main/RTLD
ASLR placements, published Eye/Target, local base, all eleven offset floats,
player/base/pitch state and native collision counts are exactly identical to the
independently reviewed r3_full oracle. This is an actual four-module composition
comparison, not an inference from the earlier private three-module candidate.

Main/RTLD ASLR pairs:
  7100000000 / 7000000000
  100000000  / 180000000
SDK and subSDK are independently placed at main+10000000 and main+20000000.

Executed paths
- Current main260A9C input hook through SDK input and shared gate/wrap.
- Actual17F40 base production and native18520 offset production via SDK pitch.
- Actual main19CCC camera wrapper through cached RTLD orbit and RTLD follow bridge
  into the current subSDK follow helper. This includes final changed helper offsets.
- Native18990/10940 collision selection, current BL19CE0 postcollision wrapper,
  and original19CE0..19E10 final world publication.
- Actual main gyro_poll return path calling current SDK RTLD resolver, checking
  permanent anchor/header, publishing cached RTLD entry and preserving poll return.

Coverage
Eight scenarios x120 frames x2 placements: open, rear wall, oblique wall, upslope,
upslope looking up, side slope looking up, changing-ground-normal walking, rear-wall
walking. Camera look/movement trajectories match the earlier reviewed geometry run.
Ten gate/state cases x16 paired frames x2 placements: held aim, menu, stop,
non-Chase camera, nonzero main state, move6, player-stop flag, busy pin lock,
initialization flag and stale input. Pitch/follow validity also matches the oracle.

Missing RTLD: null permanent anchor, unpatched header and foreign signature each
run20 paired frames at both placements. Cached entry stays zero; no RTLD orbit or
follow indirect call occurs. Pin/pitch and original native collision still run.
After restoring the valid header/anchor, a subsequent actual main poll resolves it,
and12 more paired frames match the oracle with orbit/follow restored. This proves
bounded unavailable-module fallback for these cases, not permission for partial
installation. Production installer still requires all four exact modules.

Oracle-only code-toggle detail
When switching its inline orbit from disabled to enabled, the harness flushes
Unicorn translated blocks. Without that flush, a stale translated branch produced
a false mismatch. Actual integrated instructions were never changed by this toggle.

Limitations
The lower C4A0 family is an analytic one-sided plane fixture; C870/8330 return no hit.
No actual room triangles, edges/backfaces, moving occluders or mesh bounds are modeled.
Original input poll25F680 and SDK gyro sampling are controlled API doubles; HID/IPC
is outside this camera test. SDK/subSDK cached pointers are fixture setup. The
permanent RTLD GOT anchor is based on separately executed native loader evidence,
not OS startup here. QFPS output is copied into G by the harness. No full outer
camera dispatcher, renderer, scheduling or Switch hardware is emulated.
Visual tight-corner safety, radial collision smoothness and higher framing remain
hardware acceptance items. No new all-room or full-body visibility claim is made.

Source and module hashes were checked again after all cases; none changed during
the run. Detailed module/source hashes and entry counts are in the paired JSON.
Reproduce with D:\\REA\\Tools\\python\\python.exe camera-r3-fourmodule-test.py.
'''
text+='\nExact current payloads:\n'+'\n'.join(f'{n}: {r["module_bytes"][n]} B SHA256 {h}' for n,h in r['module_sha256'].items())
text+='\n\nGeometry-case entry execution counts:\n'+json.dumps(entries,indent=2)+'\n'
(O/'camera-r3-fourmodule-review.txt').write_text(text,encoding='utf-8')
print(json.dumps({'passed':True,'paired_frames':r['paired_frames'],'geometry_entry_counts':entries,'report':str(O/'camera-r3-fourmodule-review.txt')},indent=2))
