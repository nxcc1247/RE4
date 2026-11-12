"""Re-run the installed release's original-game analysis for the R7 page ranges."""
from pathlib import Path
import hashlib
import json
from prepare_workspace import BUNDLE, BASE_ID, frozen_text, replace_one

assert hashlib.sha256((BUNDLE/'manifest.json').read_bytes()).hexdigest()==BASE_ID
index=json.loads((BUNDLE/'FROZEN.json').read_bytes())['files']
source=frozen_text('audit_r6_state.py',index)
source=replace_one(source,"ranges['r6_camera_actions']=(0xb2cde0,0xb2cea0)",
                   "ranges['r6_camera_actions']=(0xb2cde0,0xb2cea0);ranges['r6_hud_extension']=(0xb2cea0,0xb2cec0);ranges['r6_lowering_owner']=(0xb2cf00,0xb2cf10)")
source=replace_one(source,"=(0xb2c740,0xb2cea0)","=(0xb2c740,0xb2cf10)")
source=replace_one(source,"0xb2cde0 < 0xb2cea0 <= meta", "0xb2cde0 < 0xb2cea0 < 0xb2cec0 <= 0xb2cf00 < 0xb2cf10 <= meta")
source=source.replace('r6-state','r7-state').replace('r6_','r7_')
source=source[:source.index("print(json.dumps({'passed': True, 'total_state_bytes'")]
exec(compile(source,str(Path(__file__).parent/'state-analysis-from-r6.py'),'exec'),{'__file__':__file__})
report=json.loads((Path(__file__).parent/'r7-state-scan.json').read_bytes())
ranges=report['main']['ranges']
assert ranges['r7_combined_state']['size']==2000 and ranges['r7_lowering_owner']['size']==16
print('R7 private state checked:', ranges['r7_combined_state']['start'], ranges['r7_combined_state']['end_exclusive'])
