from pathlib import Path
import json
from asm_util import assemble
O=Path(__file__).parent
MAIN=0x655850; SDK=0x4e7960; SUB=0x3418c8; RTLD=0x19a0
MAIN_FILES=['shared-main.S','camera-p3.S','pitch-mainbridge.S','bridges-main.S','gyro-main.S','reload-main.S']
SDK_FILES=['gyro-sdk.S','input-sdk.S','pitch-sdk.S','rtld-resolver-sdk.S']
SUB_FILES=['aim-subsdk.S','moving-aim.S','follow-subsdk.S']
RTLD_FILES=['orbit-rtld.S','layer-rtld.S','follow-rtld-bridge.S']
SOURCE_FILES=MAIN_FILES+SDK_FILES+SUB_FILES+RTLD_FILES+['ground-main-islands.S']
def sources(names):return [(O/n).read_text(encoding='utf-8') for n in names]
def layout(include_gyro=True):
    assert include_gyro,'R3 requires the four-module atomic bundle'
    rtld_src=['rtld_r3_magic: .word 0x33525443']+sources(RTLD_FILES)
    rtld,rs=assemble(rtld_src,RTLD,{'follow_subsdk_delta':0})
    ua={'layer_rtld_delta':rs['anim_r3_layer']-(RTLD+4)}
    sub,us=assemble(sources(SUB_FILES),SUB,ua)
    ra={'follow_subsdk_delta':us['follow_camera']-us['aim_dispatch']}
    rtld,rs=assemble(rtld_src,RTLD,ra)
    ma={'crm_atan2f':0x654090,'crm_cosf':0x654050,'crm_sinf':0x654060,
        'crm_calc_offset':0x18520,'pitch_sdk_delta':0,'rtld_resolver_sdk_delta':0,
        'follow_bridge_rtld_delta':rs['rtld_follow_bridge']-(RTLD+4)}
    main,ms=assemble(sources(MAIN_FILES),MAIN,ma)
    sa={'gyro_sdk_style':0x2d1bd0,'gyro_sdk_handles':0x2d4620,'gyro_sdk_start':0x2d4680,
        'gyro_sdk_stop':0x2d46d0,'gyro_sdk_state':0x2d4b90,
        'main_crm_gate':ms['crm_gate'],'main_crm_wrap':ms['crm_wrap'],
        'main_gate_hi':ms['crm_gate']>>12,'main_gate_lo':ms['crm_gate']&4095,
        'main_wrap_hi':ms['crm_wrap']>>12,'main_wrap_lo':ms['crm_wrap']&4095}
    sdk,ss=assemble(sources(SDK_FILES),SDK,sa)
    ma['pitch_sdk_delta']=ss['pitch_sdk']-SDK
    ma['rtld_resolver_sdk_delta']=ss['sdk_rtld_resolve']-SDK
    main,ms=assemble(sources(MAIN_FILES),MAIN,ma)
    assert ss['sdk_input']==SDK+516
    assert us['aim_dispatch']==SUB+4
    result={}
    for name,code,sym,cap in [('main',main,ms,1968),('sdk',sdk,ss,1696),('subsdk0',sub,us,1848),('rtld',rtld,rs,1632)]:
        (O/f'integrated-{name}.bin').write_bytes(code)
        (O/f'integrated-{name}-symbols.json').write_text(json.dumps(sym,indent=2))
        result[name]={'bytes':len(code),'capacity':cap,'remaining':cap-len(code)}
    (O/'layout.json').write_text(json.dumps(result,indent=2))
    return result
if __name__=='__main__':print(json.dumps(layout(),indent=2))
