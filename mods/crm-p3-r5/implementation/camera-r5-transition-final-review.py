"""Bind completed camera transition evidence; do not change any payload/source."""
from pathlib import Path
import json,hashlib
O=Path(__file__).parent;B=Path(r'D:\RE4\mods\crm-p3-r5')
sha=lambda b:hashlib.sha256(b).hexdigest()
def run():
 names=['actual-results','actual-core-results','actual-publish-results','results','native-results','publish-results','commit-race-results']
 reports={n:json.loads((O/f'camera-r5-transition-{n}.json').read_text()) for n in names}
 assert all(r['passed'] for r in reports.values())
 a=reports['actual-results'];manifest=sha((B/'manifest.json').read_bytes())
 assert manifest=='43dee0006dd9bae294b6436452cbae5a3c178930358934a134da30b8f51b6df8'
 for name in names[:3]:
  r=reports[name];assert r['manifest_sha256']==manifest
  assert r['module_patch_sha256']==a['module_patch_sha256'] and r['module_code_sha256']==a['module_code_sha256']
  assert r['island_map_sha256']==a['island_map_sha256'] and r['source_sha256']==a['source_sha256']
 assert sha((O/'r4-islands.json').read_bytes())==a['island_map_sha256']
 for f,v in a['source_sha256'].items():assert sha((O/f).read_bytes())==v
 own=('core','wrappers','camera','publish');sources={f'camera-r5-transition-{f}.S':sha((O/f'camera-r5-transition-{f}.S').read_bytes()) for f in own}
 for name in ('results','native-results','publish-results','commit-race-results'):
  for f,v in reports[name]['source_sha256'].items():assert sha((O/f).read_bytes())==v
 counts={'actual_native_transitions':len(a['native_cases']),'actual_native_hook_replays':len(a['new_hook_cases']),'actual_vault_gates':len(a['vault_gates']),'actual_publish_commit_instruction_injections':sum(r['reachable_injections'] for r in a['race_cases']),'actual_commit_internal_interleavings':len(a['commit_internal_interleavings']),'actual_busy_exclusive_negatives':len(a['busy_exclusive_cases']),'actual_missing_RTLD':len(a['missing_rtld']),'actual_core_cases':reports['actual-core-results']['cases'],'actual_native_aim_entry_cases':reports['actual-publish-results']['cases'],'candidate_core_cases':reports['results']['cases'],'candidate_native_R4_comparisons':reports['native-results']['cases'],'candidate_commit_busy_cases':reports['commit-race-results']['cases']}
 stats={'actual_first_yaw_error_deg_max':max(r['first_yaw_error_deg'] for r in a['native_cases']),'actual_first_pitch_error_deg_max':max(r['first_pitch_error_deg'] for r in a['native_cases'])}
 limits=['Collision queries use analytic planes and environmental fixtures; these are not the user room meshes or live device tests.','Mode11 polymorphic producer is represented by supplied valid camera points in the aim-entry suite; native13770/138B0/publish stages execute unchanged.','Instruction-interleaving and CLREX fixtures do not prove all ARM weak-memory executions or live OS scheduler outcomes.','The independent flags STXR busy fallback makes one attempt; exclusive failure conservatively leaves native reset behavior rather than spinning.','Unknown special modes and hard lifecycle states keep native behavior. Unknown scripts bypassing the observed room-commit join are outside evidence.']
 j={'passed':True,'reviewer':'camera_yaw','implementation_changes_during_actual_verification':False,'manifest_sha256':manifest,'module_patch_sha256':a['module_patch_sha256'],'module_code_sha256':a['module_code_sha256'],'island_map_sha256':a['island_map_sha256'],'actual_source_sha256':a['source_sha256'],'owned_candidate_source_sha256':sources,'test_counts':counts,'geometry_stats':stats,'reports':{n:{'path':str(O/f'camera-r5-transition-{n}.json'),'sha256':sha((O/f'camera-r5-transition-{n}.json').read_bytes()),'runner_sha256':reports[n].get('runner_sha256')} for n in names},'review_runner_sha256':sha(Path(__file__).read_bytes()),'limits':limits}
 (O/'camera-r5-transition-final-review.json').write_text(json.dumps(j,indent=2)+'\n')
 lines=['R5 camera transitions: actual artifact validation PASSED','Tested manifest: '+manifest,'No implementation, payload, device, or frozen R4 changes during this review.','']
 lines += [f'{k}: {v}' for k,v in counts.items()]+['']+[f'{k}: {v:.9g}' for k,v in stats.items()]
 lines += ['','Actual patch SHA256:']+[f'{k}: {v}' for k,v in a['module_patch_sha256'].items()]
 lines += ['','Island map SHA256: '+a['island_map_sha256'],'','Native menu/item/interaction/vault resume preserves saved yaw and held pitch. Aim exit uses the latest actual aim ray and one-shot base alignment. P2-busy soft reset retains the event without changing or unlocking the other owner pose. Same-room reload commit clears eligibility before subsequent FREE; no stale snapshot revival was observed in the bound instruction fixtures.','New soft/aim-exit ease expires and yields immediately to manual input. Native aim-entry interpolation is bit-identical to R4; walk/run follow is preserved.','',*limits,'','All source, patch/code, runner and evidence hashes are in the companion JSON.']
 (O/'camera-r5-transition-final-review.txt').write_text('\n'.join(lines)+'\n')
 print(json.dumps({'passed':True,'manifest_sha256':manifest,'counts':counts,'geometry':stats},indent=2))
if __name__=='__main__':run()
