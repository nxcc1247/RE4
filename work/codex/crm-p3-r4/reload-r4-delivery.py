"""Owned diffs/byte budgets; no shared build, allocation or device action."""
from pathlib import Path
import difflib,json,sys,hashlib
O=Path(__file__).resolve().parent;R3=O.parent/'crm-p3-r3';sys.path.insert(0,str(O))
from asm_util import assemble
pairs=[('aim-subsdk.S','reload-r4-aim-candidate.S',{'moving_aim':0x341f00,'layer_rtld_delta':0}),
       ('gyro-main.S','reload-r4-gyro-candidate.S',{'rtld_resolver_sdk_delta':0}),
       ('moving-aim.S','reload-r4-movement-speed-candidate.S',{}),
       ('layer-rtld.S','reload-r4-layer-candidate.S',{}),
       ('reload-main.S','reload-r4-entry-candidate.S',{'crm_gate':0x655850})]
rows=[]
for old,new,aliases in pairs:
 before=(R3/old).read_text();after=(O/new).read_text()
 (O/(new[:-2]+'.diff')).write_text(''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile='frozenR3/'+old,tofile='ownedR4/'+new)))
 a,_=assemble([before],0x1830000,aliases);b,_=assemble([after],0x1830000,aliases)
 rows.append({'old':old,'new':new,'old_bytes':len(a),'new_bytes':len(b),'delta_bytes':len(b)-len(a),'source_sha256':hashlib.sha256((O/new).read_bytes()).hexdigest()})
gate,_=assemble([(O/'reload-r4-gate-candidate.S').read_text()],0x1830000)
cam,_=assemble([(O/'reload-r4-camera-candidate.S').read_text()],0x1831000,{'crm_gate':0x1830000})
sp,_=assemble([(O/'sprint-r4-owner-candidate.S').read_text()],0x1832000,{'sprint_r4_deadzone_squared':0})
rows.extend([{'new':'reload-r4-gate-candidate.S','old_bytes':152,'new_bytes':len(gate),'delta_bytes':len(gate)-152},
 {'new':'reload-r4-camera-candidate.S','old_bytes':0,'new_bytes':len(cam),'delta_bytes':len(cam)},
 {'new':'sprint-r4-owner-candidate.S','old_bytes':64,'new_bytes':len(sp),'delta_bytes':len(sp)-64,'note':'Standalone ABI comparison; root inline parameter setup/layout may differ'}])
out={'status':'ready_for_parent_integration','parts':rows,'estimated_code_delta':sum(r['delta_bytes'] for r in rows),'new_RW':[{'address':'main+B2C768','bytes':8,'purpose':'last valid free-movement player owner; parent reserved'}],
 'new_original_hooks':[{'flat':'19B70','original':'b0f60b94','instruction':'BL317630'},{'flat':'19BD4','original':'97f60b94','instruction':'BL317630'}],
 'existing_hook_modified_code':['315F0C originalc9880094 BL338230; existing entry widened116B'],
 'integration_requirements':['Stage canonical4096 left in dispatcher state+30 before producer; preserve physical right state+38 and native MID bytes','Run sprint owner update even camera lockbusy; clearowner on missing SDK/invalid/held aim/menu/player change','Allow new L3 only ordinary0..3 or activephase4; exact owned ready0 only carries existingRUN','Expandedfree gate used by both camera predicates and other CRM chase hooks','Gyro consumers must use held-only companion gate; sampler may keep polling','Main/math wrappers must pass w4 on every moving_aim call; finalized helper ABI changed','Root native-motion-rate hook and code island allocation remain parent-owned'],
 'no_device_deployment':True}
(O/'reload-r4-delivery.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
