"""Final512 guard proof: old480 native suite identical body + threshold cases."""
from pathlib import Path
import hashlib,json,math,sys
O=Path(__file__).resolve().parent;R3=O.parent/'crm-p3-r3';sys.path.insert(0,str(O))
from asm_util import assemble
src=(R3/'anim-r3-asm-test.py').read_text().split('\nrows=[]')[0]
src=src.replace("O/'anim-r3-native-fixture.py'",repr(str(R3/'anim-r3-native-fixture.py'))).replace("O/'anim-r3-layer.S'","O/'reload-r4-layer-candidate.S'").replace('anim-r3-layer.bin','reload-r4-layer.bin')
src=src.replace('f.init(arc);return f',"f.w(0x2040030,pack('Q',f.clip(0x15)));f.init(arc);return f")
ns={'__file__':str(O/'reload-r4-layer-fixture.py'),'__name__':'r4_final_layer_fixture'}
exec(compile(src,str(O/'reload-r4-layer-fixture.py'),'exec'),ns)
source=(O/'reload-r4-layer-candidate.S').read_text();prior=json.loads((O/'reload-r4-layer-results.json').read_text())
oldcode,_=assemble([source.replace('anim_max_distance: .word 0x44000000','anim_max_distance: .word 0x43800000')],ns['CODE'])
assert hashlib.sha256(oldcode).hexdigest()==prior['code_sha256']
assert ns['code'][:-4]==oldcode[:-4] and prior['cases']==480
setup,native,layer,pack=ns['setup'],ns['native_pose'],ns['layer'],ns['pack'];cases=[]
for speed in (58,140):
 for dt in (.5,1,3):
  for theta in (0,.37,1.8,math.pi):
   f=setup(0x2a);native(f);layer(f,1,(0,0),7 if speed==140 else 3)
   distance=speed*dt;dx,dz=distance*math.sin(theta),distance*math.cos(theta)
   for ep in range(2,6):native(f);r=layer(f,ep,((ep-1)*dx,(ep-1)*dz),7 if speed==140 else 3)
   assert r['owner']==f.p and r['alpha']==1
   stride=math.hypot(f.val(f.state+0x40+0x74,'f'),f.val(f.state+0x40+0x7c,'f'))
   assert abs(r['phase']-(4*distance/stride)%1)<2e-6,(speed,dt,theta,r,stride)
   cases.append([speed,dt,theta,r['phase']])
for distance,expected in ((511.99,True),(512,True),(512.01,False),(513,False),(float('inf'),False),(float('nan'),False)):
 f=setup(0x2a);native(f);layer(f,1,(0,0),7);native(f);r=layer(f,2,(0,distance),7)
 assert bool(r['alpha'])==expected,(distance,r)
 cases.append(['bound',str(distance),expected])
out={'status':'PASS','final_code_bytes':len(ns['code']),'final_code_sha256':hashlib.sha256(ns['code']).hexdigest(),
 'prior480_native_suite_body_identical':True,'prior_code_sha256':prior['code_sha256'],'threshold_only_change':'last word43800000->44000000',
 'final_cases':len(cases),'real_decoder_frames':24*5+6*2,'scope':'58/140*dt.5/1/3 including420delta, phase=actualdistance/nativeclipstride, upperbody/ABI/cache assertions retained;512inclusive bound, nonfinite reject',
 'limits':'No original world collision query or hardware rendering; original assets/decoder and synthetic displacement fixtures'}
(O/'reload-r4-layer-limit-results.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
