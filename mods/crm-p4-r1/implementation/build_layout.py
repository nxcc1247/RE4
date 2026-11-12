"""R8 four-module layout plus individually checked main RET-padding helpers."""
from pathlib import Path
import json
from asm_util import assemble
import build_r4_islands
O=Path(__file__).parent
MAIN=0x655850;SDK=0x4e7960;SUB=0x3418c8;RTLD=0x19a0
MAIN_FILES=['camera-p3.S','pitch-mainbridge.S','bridges-main.S','gyro-main.S','reload-main.S','follow-rtld-bridge.S']
SDK_FILES=['gyro-sdk.S','sdk-r4-header.S','pitch-sdk.S','rtld-resolver-sdk.S','moving-aim.S']
SUB_FILES=['aim-subsdk.S','follow-subsdk.S']
RTLD_FILES=['orbit-rtld.S','layer-rtld.S']
ISLAND_FILES=['shared-main.S','input-main-islands.S','sprint-r4-owner-candidate.S','omni-r4-main.S','camera-r4-final-publish-clearance.S','reload-r4-camera-candidate.S','camera-transition-core.S','camera-transition-wrappers.S','wall-postcollision.S','right-source.S','right-radial.S','right-camera.S','camera-actions.S','route-r-buttons.S','weapon-main.S']
ISLAND_FILES += ['aim-release.S', 'aim-r8-main.S', 'aim-view.S', 'lower-manual.S']
ISLAND_FILES += ['held-framing.S', 'interaction-look.S', 'knife-camera.S']
SOURCE_FILES=MAIN_FILES+SDK_FILES+SUB_FILES+RTLD_FILES+ISLAND_FILES+['ground-main-islands.S']
def sources(names):return[(O/n).read_text(encoding='utf-8')for n in names]
def layout(include_gyro=True):
 assert include_gyro,'R8 requires the four-module atomic bundle'
 plan=build_r4_islands.allocate(ISLAND_FILES);isym=plan['symbols']
 rtld,rs=assemble(['rtld_r6_magic: .word 0x31345443']+sources(RTLD_FILES),RTLD)
 sa={'main_r7_camera_gate':isym['r7_camera_gate'],'gyro_sdk_style':0x2d1bd0,'gyro_sdk_handles':0x2d4620,'gyro_sdk_start':0x2d4680,
     'gyro_sdk_stop':0x2d46d0,'gyro_sdk_state':0x2d4b90,'main_crm_gate':isym['crm_gate'],'main_look_vector':isym['right_camera_vector']}
 sdk,ss=assemble(sources(SDK_FILES),SDK,sa)
 ua={'main_r8_aim_capture':isym['r8_aim_capture'],'main_r8_aim_tick':isym['r8_aim_tick'],'r7_reentry_offset':isym['r7_reentry_heading'],'main_p4r1_knife_capture':isym['p4r1_knife_capture'],'r6_reload_ref_delta':isym['r6_reload_ref'],'r6_weapon_intent_delta':isym['r6_weapon_intent'],'layer_rtld_delta':rs['anim_r3_layer']-(RTLD+4),'moving_sdk_delta':ss['moving_aim_sdk']-SDK}
 sub,us=assemble(sources(SUB_FILES),SUB,ua)
 ma=dict(isym,crm_atan2f=0x654090,crm_cosf=0x654050,crm_sinf=0x654060,crm_calc_offset=0x18520,
     pitch_sdk_delta=ss['pitch_sdk']-SDK,rtld_resolver_sdk_delta=ss['sdk_rtld_resolve']-SDK,
     follow_subsdk_delta=us['follow_camera']-us['aim_dispatch'])
 main,ms=assemble(sources(MAIN_FILES),MAIN,ma)
 ia={k:v for k,v in ms.items()if k not in isym};ia['sprint_r4_deadzone_squared']=0
 islands=build_r4_islands.build(ISLAND_FILES,ia)
 assert islands['symbols']==isym
 assert ss['sdk_r6_magic']==SDK+516 and us['aim_dispatch']==SUB+4
 result={}
 for name,code,sym,cap in [('main',main,ms,1968),('sdk',sdk,ss,1696),('subsdk0',sub,us,1848),('rtld',rtld,rs,1632)]:
  assert len(code)<=cap,(name,len(code),cap)
  (O/f'integrated-{name}.bin').write_bytes(code)
  (O/f'integrated-{name}-symbols.json').write_text(json.dumps(sym,indent=2)+'\n',encoding='utf-8')
  result[name]={'bytes':len(code),'capacity':cap,'remaining':cap-len(code)}
 result['r4_islands']={k:islands[k]for k in ('source_words','island_count','patch_bytes','first','last_exclusive')}
 (O/'layout.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
 return result
if __name__=='__main__':print(json.dumps(layout(),indent=2))
