"""Trace original-game references to R8 state, including reassigned former HUD space."""
import json
from pathlib import Path
from prepare_workspace import BUNDLE, R6_INDEX, WORK, once, read, sha

older=BUNDLE.with_name('crm-p3-r6')
assert sha((older/'FROZEN.json').read_bytes())==R6_INDEX
name='implementation/audit_r6_state.py'
program=(older/name).read_bytes()
assert sha(program)==read(older/'FROZEN.json')['files'][name]
src=program.decode().replace('\r\n','\n')
src=once(src,"ranges['r6_camera_actions']=(0xb2cde0,0xb2cea0)",
         "ranges['r6_camera_actions']=(0xb2cde0,0xb2cea0);ranges['r6_lower_smoothing']=(0xb2cea0,0xb2cf00);ranges['r6_lower_owner']=(0xb2cf00,0xb2cf10);ranges['r6_aim_display']=(0xb2cf10,0xb2cf60)")
src=once(src,'=(0xb2c740,0xb2cea0)','=(0xb2c740,0xb2cf60)')
src=once(src,'0xb2cde0 < 0xb2cea0 <= meta','0xb2cde0 < 0xb2cea0 < 0xb2cf00 < 0xb2cf10 < 0xb2cf60 <= meta')
src=src.replace('r6_preview','r6_aim_entry').replace('r6-state','r8-state').replace('r6_','r8_')
src=src[:src.index("print(json.dumps({'passed': True, 'total_state_bytes'")]
exec(compile(src,str(WORK/'scan-original-for-r8.py'),'exec'),{'__file__':__file__})
report=read(WORK/'r8-state-scan.json')
ranges=report['main']['ranges']
assert report['passed'] and ranges['r8_combined_state']['size']==2080 and ranges['r8_aim_display']['size']==80
assert ranges['r8_aim_entry']['size']==192 and ranges['r8_lower_smoothing']['size']==96
print('R8 original-image state audit passed for the 2,080-byte region.')
