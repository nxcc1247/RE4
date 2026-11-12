from pathlib import Path
import json
from asm_util import assemble
O=Path(__file__).parent
MAIN=0x655850; SDK=0x4e7960; SUB=0x3418c8
def layout(include_gyro=True):
    names=['shared-main.S','camera-p3.S','pitch-mainbridge.S','bridges-main.S']
    if include_gyro:names.append('gyro-main.S')
    ma={'crm_atan2f':0x654090,'crm_cosf':0x654050,'crm_sinf':0x654060,'crm_calc_offset':0x18520}
    # Relocatable module bridges use entry deltas, never guessed ASLR bases.
    sub,us=assemble([(O/n).read_text() for n in ['aim-subsdk.S','moving-aim.S','follow-subsdk.S']],SUB)
    ma['follow_subsdk_delta']=us['follow_camera']-us['aim_dispatch']
    ma['pitch_sdk_delta']=0
    ma['follow_sdk_delta']=0
    def main_sources():
        return [(O/n).read_text().replace('// INSERT_R1_FRAMING',
                (O/'framing-main.S').read_text().replace('b camera_pose_done\nframing_depth:',
                                                     'b camera_follow\nframing_depth:')) for n in names]
    main,ms=assemble(main_sources(),MAIN,ma)
    sa={'gyro_sdk_style':0x2d1bd0,'gyro_sdk_handles':0x2d4620,'gyro_sdk_start':0x2d4680,'gyro_sdk_stop':0x2d46d0,'gyro_sdk_state':0x2d4b90,
        'main_crm_gate':ms['crm_gate'],'main_crm_wrap':ms['crm_wrap'],
        'follow_subsdk_delta':ma['follow_subsdk_delta']}
    sdk,ss=assemble([(O/n).read_text() for n in ['gyro-sdk.S','input-sdk.S','pitch-sdk.S','follow-sdk-bridge.S']],SDK,sa)
    ma['pitch_sdk_delta']=ss['pitch_sdk']-SDK
    ma['follow_sdk_delta']=ss['sdk_follow_bridge']-SDK
    main,ms=assemble(main_sources(),MAIN,ma)
    assert ss['sdk_input']==SDK+516
    assert us['aim_dispatch']==SUB+4
    result={}
    for name,code,sym,org,cap in [('main',main,ms,MAIN,1968),('sdk',sdk,ss,SDK,1696),('subsdk0',sub,us,SUB,1848)]:
        (O/f'integrated-{name}.bin').write_bytes(code)
        (O/f'integrated-{name}-symbols.json').write_text(json.dumps(sym,indent=2))
        result[name]={'bytes':len(code),'capacity':cap,'remaining':cap-len(code)}
    (O/'layout.json').write_text(json.dumps(result,indent=2))
    return result
if __name__=='__main__':
    import sys
    print(json.dumps(layout('--without-gyro' not in sys.argv),indent=2))
