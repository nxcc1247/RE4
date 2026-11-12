"""R5 ordinary-only HUD; native projection/OT/GX and explicit transition checks.
Read-only dependency on the frozen R4 native fixture. No production source edits.
"""
from pathlib import Path
import importlib.util,sys,json,hashlib,struct,itertools,math
O=Path(__file__).parent;R4=O.parent/'crm-p3-r4';sys.path.insert(0,str(O))
old_argv=sys.argv;sys.argv=[sys.argv[0]]
s=importlib.util.spec_from_file_location('hud_r4_frozen',R4/'hud-r4-native-test.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m);sys.argv=old_argv
from asm_util import assemble
from unicorn import UC_HOOK_MEM_READ,UC_HOOK_MEM_WRITE,UC_HOOK_CODE
from unicorn.arm64_const import UC_ARM64_REG_PC
pack=m.pack;CODE=0x2300000;GATE=0x2370000
source=(O/'reticle-r5-main.S').read_text();code,sym=assemble([source],CODE,{'crm_gate':GATE})
gate,gatesym=assemble([(O/'shared-main.S').read_text()],GATE)
class F(m.Fixture):
 def __init__(self):
  super().__init__();self.w(CODE,code);self.w(GATE,gate);self.w(0x2e89f0,m.raw[0x2e89f0:0x2e89f4])
  self.w(0x21d278,pack('I',0x94000000|(((sym['reticle_camera_tail']-0x21d278)//4)&0x3ffffff)))
  self.w(0xb2cc40,bytes([0xa5])*64);self.private_access=[]
  self.u.hook_add(UC_HOOK_MEM_READ|UC_HOOK_MEM_WRITE,lambda u,a,p,n,v,d:self.private_access.append((a,p,n)),begin=0xb2cc40,end=0xb2cc7f)
  self.state(0,0)
 def state(self,pstate,key,cam=10,owner=False):
  self.w(self.p+0x114,pack('I',pstate));self.w(0x124ec50,pack('Q',key));self.w(0x113176c,bytes([cam]));self.w(0xb2c768,pack('Q',self.p if owner else 0))
 def draw(self,p):
  self.w(self.out+0x20,pack('4f',*p,0));self.call(sym['reticle_draw'],self.g,self.out+0x20);return self.queued()
 def update(self):
  beforeP=self.r(self.p,0xa00);beforeW=self.r(self.weapon,0x430);beforePrivate=self.r(0xb2cc40,64)
  self.call(sym['reticle_update'])
  assert self.r(self.p,0xa00)==beforeP and self.r(self.weapon,0x430)==beforeW
  assert self.r(0xb2cc40,64)==beforePrivate and not self.private_access
  return self.queued()

counts={};f=F();ordinary=[]
for pstate,key,cam in itertools.product((0,0x100,0x200,0x300),(0,16,64,80),(10,17)):
 f.state(pstate,key,cam);f.reset_buffers();q=f.update();expected=not key and cam==10
 assert bool(q)==expected,(hex(pstate),key,cam)
 if q:
  p=[sum(f.project(v)[1][j]for v in q['vertices'])/4 for j in range(2)];assert max(abs(a-b)for a,b in zip(p,(256,224)))<.001
 ordinary.append({'state':hex(pstate),'key':key,'camera':cam,'shown':bool(q)})
counts['ordinary_and_early_aimpress']=len(ordinary)
n=0
for phase,sub,key,cam,owned in itertools.product(range(8),range(8),(0,16,64,80),(10,17),(False,True)):
 f.state((sub<<24)|(phase<<16)|0x600,key,cam,owned);f.reset_buffers();assert not f.update(),(phase,sub,key,cam,owned);n+=1
counts['all_aim_release_reload_states']=n
rejects=[('menu',lambda f:f.w(f.g+0x5090,pack('I',0x20))),('event',lambda f:f.w(f.g+0x1a8,pack('I',0x10000000))),
 ('cutscene',lambda f:f.w(f.g+0x1a8,pack('I',0x80000000))),('special_player',lambda f:f.w(f.p+0x544,pack('I',2))),
 ('no_player',lambda f:f.w(0x113b398,pack('Q',0))),('no_G',lambda f:f.w(0xb1ae08,pack('Q',0))),
 ('scope',lambda f:f.w(0x113176c,bytes([5]))),('special_state',lambda f:f.w(f.p+0x114,pack('I',1)))]
for name,fn in rejects:
 f=F();fn(f);assert not f.update(),name
counts['invalid_gameplay_states']=len(rejects)
# Native state, not held key alone, controls when the ordinary dot returns.
sequence=[('ordinary',0,0,True),('aim_press_before_native_state',0,16,False),('raise',0x600,16,False),
 ('ready',0x10600,16,False),('fire',0x20600,16,False),('released_ready',0x10600,0,False),
 ('released_lower',0x30600,0,False),('released_reload',0x40600,0,False),('owned_unheld_ready_bridge',0x10600,0,False),('ordinary_resumed',0,0,True)]
f=F();transitions=[]
for name,state,key,want in sequence:
 f.call(0x4f4270);f.state(state,key,10,True);q=f.update();assert bool(q)==want,name
 if q:f.consume(q)
 transitions.append({'name':name,'shown':bool(q)})
counts['consecutive_native_OT_transition_frames']=len(transitions)
# Original quad implementation is byte-identical as source; reprojection and
# actual ExecOt/GX command generation still execute for all orientations/ranges.
r4source=(O/'reticle-r4-main.S').read_text();marker='// x0=G, x1=world point'
assert source[source.index(marker):]==r4source[r4source.index(marker):]
geometry=[];f=F()
for fov,(yaw,pitch),distance in itertools.product((25,50,90),((0,0),(.8,.3),(-2,-.5)),(200,5000,90000)):
 f.camera(yaw=yaw,pitch=pitch,fov=fov);p=tuple(a+b*distance for a,b in zip(f.eye,f.forward));f.w(f.g+0x158,pack('3f',*p));q=f.update();assert q
 pts=[f.project(v)[1]for v in q['vertices']];xs=[p[0]for p in pts];ys=[p[1]for p in pts]
 width=max(xs)-min(xs);height=max(ys)-min(ys);assert abs(width-1)<.015 and abs(height-1.5)<.015
 center=((min(xs)+max(xs))/2,(min(ys)+max(ys))/2);assert max(abs(a-b)for a,b in zip(center,(256,224)))<.01
 commands=f.consume(q);geometry.append({'fov':fov,'yaw':yaw,'pitch':pitch,'distance':distance,'width':width,'height':height,'commands':commands})
counts['native_projection_OT_GPU_command_cases']=len(geometry)
f=F();water=[]
for remain in (0,32,64,96,128):
 f.reset_buffers(remain);q=f.update();assert bool(q)==(remain==128);assert f.val(f.g+0x4f50)<=f.prim+0x10000;water.append(remain)
for p in ((0,1500,4000),(0,1500,2950),(0,1500,-200000),(100000,1500,-2000),(math.nan,1500,-2000),(math.inf,1500,-2000)):
 f.reset_buffers();assert f.draw(p)is None
counts['invalid_projection_cases']=6
# Laser capture instruction is native again, native laser cannot touch retired
# private state and never creates a white HUD dot while the player is aiming.
f=F();f.state(0x10600,16,17);old=f.r(0xb2cc40,64);shot=f.native_laser(-2000);assert not f.update()
assert f.r(0x2e89f0,4)==bytes.fromhex('00430091') and f.r(0xb2cc40,64)==old and not f.private_access
counts['native_laser_capture_removed']=1
# Actual main-frame BL and original CameraMove / View::move retained. Isolate
# only three camera-control mutators; native projection/view path executes.
views=[]
for enabled in (False,True):
 f=F();view=0x1272fa0;f.w(view+8,pack('Q',f.g+0xa8));f.w(0x124ed40,pack('f',100));f.w(0x124ed44,pack('f',100000));f.call(0x4f50c0,view,fp=(50,16/9,100,100000));f.camera_control_stubs=True
 if not enabled:f.w(0x21d278,m.raw[0x21d278:0x21d27c])
 f.stop=0x21d27c;f.call(0x21d278);views.append(f.r(view,0x380));assert bool(f.queued())==enabled
assert views[0]==views[1];counts['original_CameraMove_View_output_comparison']=1
out={'passed':True,'source_sha256':hashlib.sha256((O/'reticle-r5-main.S').read_bytes()).hexdigest(),'code_bytes':len(code),'counts':counts,'ordinary':ordinary,'transitions':transitions,'geometry':geometry,'watermarks':water,'native_laser_endpoint_unchanged':shot,
 'dependencies':{str(p):hashlib.sha256(p.read_bytes()).hexdigest()for p in (R4/'hud-r4-native-test.py',O/'shared-main.S',O/'reticle-r4-main.S')},
 'limits':['Candidate at independent code address, not yet final R5 fragmented production IPS','No GPU driver/pixels, actual room mesh, full task-loop scheduling or hardware visibility proof','Existing native engine OT pipeline can display the prior simulation frame before the next game update; no newly queued dot in tested aim/release states','Native host mutex/libm/memcpy/diagnostics and synthetic laser collision retain the frozen R4 fixture explicit stubs; CameraMove comparison isolates10470/11E50/364890']}
(O/'hud-r5-results.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps({k:v for k,v in out.items()if k not in ('ordinary','geometry')},indent=2))
