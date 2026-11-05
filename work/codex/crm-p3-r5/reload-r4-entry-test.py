"""Expanded free gate must not expand independent B reload entry eligibility."""
from pathlib import Path
import json,hashlib,itertools
O=Path(__file__).resolve().parent;R3=O.parent/'crm-p3-r3'
src=(R3/'reload-r3-native-test.py').read_text().split('\nfor b in (')[0]
src=src.replace("O/'shared-main.S'","O/'reload-r4-gate-candidate.S'")
src=src.replace("O/'reload-r3-entry-candidate.S'","O/'reload-r4-entry-candidate.S'")
src=src.replace("{'main_crm_gate':gs['crm_gate']}","{'crm_gate':gs['reload_r4_gate']}")
src=src.replace("[(O/'reload-r3-sprint-candidate.S').read_text()]","['ret']")
ns={'__file__':str(O/'reload-r4-entry-fixture.py'),'__name__':'r4_entry_fixture'}
exec(compile(src,str(O/'reload-r4-entry-fixture.py'),'exec'),ns)
count=0;ammo=0;reject=0
for b in (0x10000000,0x130000000):
 m=ns['Model'](b)
 for clip,spare,equipped in itertools.product((0,5,10,11),(False,True),(False,True)):
  assert m.eligibility(clip,spare,equipped)==int(equipped and spare and clip<10);ammo+=1
 for mode,move,pressed,held,run,clip,spare in itertools.product((0,1),range(4),(0,1<<18),(0,16),(0,64),(0,10),(False,True)):
  m.state(move=move,phase=0,sub=0,held=False);m.put(m.pad+0x18,'Q',held|run);m.put(m.pad+0x20,'Q',pressed)
  m.put(b+0x11c7d68,'I',mode);m.eligibility(clip,spare);m.put(m.g+0x5090,'I',0)
  success=m.start();assert success==bool(pressed and not held and clip<10 and spare)
  assert m.get(m.pad+0x18,'Q')==held|run,'reload entry changed RUN/input'
  if success:assert tuple(m.u.mem_read(m.p+0x114,4))==(0,6,4,0)
  count+=1
 for phase,sub,owned in itertools.product((1,4),range(4),(False,True)):
  m.state(move=6,phase=phase,sub=sub,held=False);m.put(b+0xb2c768,'Q',m.p if owned else 0)
  m.put(m.pad+0x18,'Q',64);m.put(m.pad+0x20,'Q',1<<18);m.eligibility(0,True)
  assert not m.start();assert tuple(m.u.mem_read(m.p+0x114,4))==(0,6,phase,sub);reject+=1
out={'status':'PASS','entry_bytes':len(ns['entry']),'code_sha256':hashlib.sha256(ns['entry']).hexdigest(),'entry_cases':count,'actual_native_ammo_cases':ammo,'active_reload_ready_reentry_rejected':reject,
 'native':['315E80/315F0C hook/316054 state transition','2E8EE0 ammo/weapon virtual and original inventory helpers','338230 fallback'],
 'scope':'RUN present/absent does not change entry eligibility or held input; old ordinary0..3 scope retained despite expandedfree gate',
 'limits':'Standardgun inventory fixture; no new animation/device changes'}
(O/'reload-r4-entry-results.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
