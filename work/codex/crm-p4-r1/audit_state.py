"""Verify the handgun, first-motion and action-camera bytes against the retail image."""
from prepare_workspace import WORK,BUNDLE,R6_INDEX,read,sha,once

def run():
    older=BUNDLE.with_name('crm-p3-r6')
    assert sha((older/'FROZEN.json').read_bytes())==R6_INDEX
    name='implementation/audit_r6_state.py'
    raw=(older/name).read_bytes()
    assert sha(raw)==read(older/'FROZEN.json')['files'][name]
    src=raw.decode().replace('\r\n','\n')
    tail="ranges['r6_camera_actions']=(0xb2cde0,0xb2cea0)"
    src=once(src,tail,tail+";ranges['r6_lower_smoothing']=(0xb2cea0,0xb2cf00);ranges['r6_lower_owner']=(0xb2cf00,0xb2cf10);ranges['r6_aim_display']=(0xb2cf10,0xb2cf60);ranges['r6_hand_raise']=(0xb2cf60,0xb2cf70);ranges['r6_early_gyro']=(0xb2cf70,0xb2cfb0);ranges['r6_interaction']=(0xb2cfb0,0xb2cfc0);ranges['r6_knife']=(0xb2cfc0,0xb2cff0)")
    src=once(src,'=(0xb2c740,0xb2cea0)','=(0xb2c740,0xb2cff0)')
    src=once(src,'0xb2cde0 < 0xb2cea0 <= meta','0xb2cde0 < 0xb2cea0 < 0xb2cf00 < 0xb2cf10 < 0xb2cf60 < 0xb2cf70 < 0xb2cfb0 < 0xb2cfc0 < 0xb2cff0 <= meta')
    src=src.replace('r6_preview','r6_aim_entry').replace('r6-state','p4r1-state').replace('r6_','p4r1_')
    src=src[:src.index("print(json.dumps({'passed': True, 'total_state_bytes'")]
    exec(compile(src,str(WORK/'scan-original-p4r1.py'),'exec'),{'__file__':__file__})
    result=read(WORK/'p4r1-state-scan.json')
    ranges=result['main']['ranges']
    assert result['passed'] and ranges['p4r1_combined_state']['size']==2224
    assert ranges['p4r1_hand_raise']['size']==16 and ranges['p4r1_early_gyro']['size']==64
    assert ranges['p4r1_interaction']['size']==16
    assert ranges['p4r1_knife']['size']==48
    print('Original-image scan passed for B2C740..B2CFF0.')

if __name__=='__main__':run()
