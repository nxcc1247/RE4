"""Reproduce a persistent rendered/cached camera mismatch; no game execution."""
from pathlib import Path
import argparse,json,math,sys
parser=argparse.ArgumentParser()
parser.add_argument('--source',required=True)
parser.add_argument('--expect',choices=['cached-bug','fixed'],required=True)
args=parser.parse_args()
sys.path.insert(0,args.source)
import test_integration as test
scene=test.Scene(0x7100000000)
scene.input();scene.camera()
initial=scene.get(scene.state+0x10,'f')
# Model the observed prerequisite, not the cause of the collision itself:
# the published view changes while the pin target remains latched.
scene.live_camera(1.25)
for _ in range(60):
    scene.input((0,63),held=0x41)
    scene.camera()
before=scene.get(scene.p+0xB4,'f')
before_error=test.angle_error(before,1.25)
assert test.angle_error(scene.get(scene.state+0x10,'f'),initial)<1e-6
# The reported workaround: aim gate invalidates, then normal camera recaptures.
scene.input(held=0x10);scene.camera()
scene.input();scene.camera()
for _ in range(60):
    scene.input((0,63),held=0x41);scene.camera()
after=scene.get(scene.p+0xB4,'f')
after_error=test.angle_error(after,1.25)
assert after_error<0.001
if args.expect=='cached-bug':assert before_error>0.4
else:assert before_error<0.001
result={'expected':args.expect,'matched':True,'code_sha256':test.build.sha(test.CODE),
        'cached_yaw_before_aim':initial,'rendered_yaw':1.25,
        'forward_yaw_before_aim':before,'angular_error_before_aim_degrees':math.degrees(before_error),
        'forward_yaw_after_aim':after,'angular_error_after_aim_degrees':math.degrees(after_error),
        'scope':'Actual hook instructions, synthetic published-camera displacement. Does not emulate game collision/physics or prove the hardware root cause.'}
out=Path(__file__).with_name('wall-drift-'+args.expect+'.json')
out.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,indent=2))
