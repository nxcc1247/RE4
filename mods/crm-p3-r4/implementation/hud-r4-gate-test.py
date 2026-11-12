from pathlib import Path
import importlib.util,json,hashlib,struct,math
O=Path(__file__).parent
s=importlib.util.spec_from_file_location('hud',O/'hud-r4-native-test.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
F=m.Fixture;pack=m.pack;sym=m.sym
rows=[]
def evaluate(name,change,want):
 f=F();f.native_laser(-2000);f.reset_buffers();change(f)
 beforeP=f.r(f.p,0xa00);beforeW=f.r(f.weapon,0x430)
 f.call(sym['reticle_update']);q=f.queued()
 assert bool(q)==want,(name,bool(q),want)
 assert f.val(0xb2cc50)==0 and f.r(f.p,0xa00)==beforeP and f.r(f.weapon,0x430)==beforeW
 if q:
  center=[sum(f.project(v)[1][j]for v in q['vertices'])/4 for j in range(2)]
 else:center=None
 rows.append(dict(name=name,drawn=bool(q),center=center))
 return f,q
for state in (0,0x100,0x200,0x300):
 def ordinary(f,state=state):f.w(f.p+0x114,pack('I',state));f.w(0x124ec50,pack('Q',0));f.w(0x113176c,bytes([0xa]))
 f,q=evaluate('ordinary_'+hex(state),ordinary,True)
 center=rows[-1]['center'];assert max(abs(a-b)for a,b in zip(center,(256,224)))<.001
for phase,subs in [(1,(0,1,4)),(2,(0,1))]:
 for sub in subs:evaluate(f'aim_phase{phase}_sub{sub}',lambda f,phase=phase,sub=sub:f.w(f.p+0x114,pack('I',(sub<<24)|(phase<<16)|0x600)),True)
for mode in (0xa,0x11):evaluate(f'aim_camera_{mode:x}',lambda f,mode=mode:f.w(0x113176c,bytes([mode])),True)
rejections=[('running_final_key',lambda f:f.w(0x124ec50,pack('Q',16|64))),
 ('ordinary_running',lambda f:(f.w(f.p+0x114,pack('I',0x200)),f.w(0x113176c,bytes([0xa])),f.w(0x124ec50,pack('Q',64)))),
 ('raise',lambda f:f.w(f.p+0x116,bytes([0]))),('down',lambda f:f.w(f.p+0x116,bytes([3]))),
 ('reload_held',lambda f:f.w(f.p+0x116,bytes([4]))),('reload_unheld',lambda f:(f.w(f.p+0x116,bytes([4])),f.w(0x124ec50,pack('Q',0)))),
 ('scope_camera',lambda f:f.w(0x113176c,bytes([5]))),('special_handler',lambda f:f.w(0x1265a28,pack('Q',0x33a000))),
 ('menu_flag',lambda f:f.w(f.g+0x5090,pack('I',0x20))),('cutscene_stop',lambda f:f.w(f.g+0x1a8,pack('I',0x80000000))),
 ('event_stop',lambda f:f.w(f.g+0x1a8,pack('I',0x10000000))),('player_special',lambda f:f.w(f.p+0x544,pack('I',2))),
 ('no_player',lambda f:f.w(0x113b398,pack('Q',0))),('changed_player',lambda f:f.w(0x113b398,pack('Q',f.p+0x1000))),
 ('changed_weapon',lambda f:f.w(f.ctrl+0x38,pack('Q',f.weapon+0x1000))),('no_weapon',lambda f:f.w(f.ctrl+0x38,pack('Q',0))),
 ('no_controller',lambda f:f.w(f.p+0x938,pack('Q',0))),('old_epoch',lambda f:f.w(0xb2c7e0,pack('I',8))),
 ('snapshot_cleared',lambda f:f.w(0xb2c7d8,pack('Q',0))),('subsdk_missing',lambda f:f.w(0xb2c7a8,pack('Q',0))),
 ('aim_released_ready',lambda f:f.w(0x124ec50,pack('Q',0))),('no_fresh_hit',lambda f:f.w(0xb2cc50,pack('Q',0))),
 ('corrupt_hit',lambda f:f.w(0xb2cc40,pack('f',math.nan)))]
for name,fn in rejections:evaluate(name,fn,False)
# R4 gate deliberately permits these unheld camera/movement states. HUD must
# independently suppress them despite a fresh previous weapon endpoint.
for phase,sub in [(4,0),(4,1),(4,2),(4,3),(1,0)]:
 for cam in (0xa,0x11):
  def bridge(f,phase=phase,sub=sub,cam=cam):
   f.w(f.p+0x116,bytes([phase,sub]));f.w(0x124ec50,pack('Q',0));f.w(0xb2c768,pack('Q',f.p));f.w(0x113176c,bytes([cam]))
  evaluate(f'r4_unheld_reload_or_ready_{phase}_{sub}_cam{cam:x}',bridge,False)
# Consumed hits do not persist, including an invalid menu frame with unchanged epoch.
f=F();f.native_laser(-2000);f.call(sym['reticle_update']);assert f.queued();f.reset_buffers();f.call(sym['reticle_update']);assert not f.queued()
f.native_laser(-2000);f.w(f.g+0x5090,pack('I',0x20));f.call(sym['reticle_update']);f.w(f.g+0x5090,pack('I',0));f.call(sym['reticle_update']);assert not f.queued()
rows.append(dict(name='consume_once_and_menu_resume_same_epoch',drawn=False))
# New callback's primitive owns copied vertices even if capture storage is reused.
f=F();f.native_laser(-2000);f.call(sym['reticle_update']);q=f.queued();payload=f.r(q['payload'],64);f.w(0xb2cc40,bytes(48));f.w(f.weapon+0x40c,bytes(12));assert f.r(q['payload'],64)==payload;f.consume(q)
rows.append(dict(name='queued_payload_lifetime',drawn=True))
# Unique main-frame BL preserved: actual CameraMove projection/view path and
# View::move match. Only camera-control mutators are isolated (not fake matrices).
views=[]
for patched in (False,True):
 f=F();view=0x1272fa0;f.w(view+8,pack('Q',f.g+0xa8));f.w(0x124ed40,pack('f',100));f.call(0x4f50c0,view,fp=(50,16/9,100,100000))
 f.w(view+0x20,pack('f',50));f.w(view+0x24,pack('f',100000));f.w(f.p+0x114,pack('I',0));f.w(0x113176c,bytes([0xa]));f.w(0x124ec50,pack('Q',0))
 f.w(0x124ed44,pack('f',100000));f.camera_control_stubs=True
 f.w(0x21d278,pack('I',0x94000000|(((sym['reticle_camera_tail']-0x21d278)//4)&0x3ffffff))if patched else m.raw[0x21d278:0x21d27c])
 f.stop=0x21d27c;f.call(0x21d278);views.append(f.r(view,0x380));assert bool(f.queued())==patched
assert views[0]==views[1]
rows.append(dict(name='actual_main_frame_BL_CameraMove_and_native_View_move',drawn=True))
out=dict(passed=True,actual_ips=m.ACTUAL,artifacts=m.artifact_binding,cases=len(rows),source_sha256=hashlib.sha256((O/'reticle-r4-main.S').read_bytes()).hexdigest(),rows=rows,
 gate_sources={n:hashlib.sha256((O/n).read_bytes()).hexdigest()for n in ('reload-r4-gate-candidate.S','reload-r4-aim-candidate.S','reload-r4-movement-speed-candidate.S')},
 scope=[('Exact production four IPS, actual island HUD and actual main/sub gates'if m.ACTUAL else'Actual candidate ASM, current R4 candidate ordinary/aim gates')+'; native ray publisher and native projection/OT command construction','P and weapon bytes untouched by HUD consumption; consumed point is not reused','Main-frame BL executes original CameraMove projection/view and View::move; View output matches baseline exactly; three camera-control mutators isolated'],
 limits=['No GPU pixel or hardware scheduling proof',('Later production payload changes require a fresh actual run'if m.ACTUAL else'R4 final gate/module integration still must be rerun after root freezes final layout')])
m.result_path('hud-r4-gate').write_text(json.dumps(out,indent=2));print(json.dumps({k:v for k,v in out.items()if k!='artifacts'},indent=2))
