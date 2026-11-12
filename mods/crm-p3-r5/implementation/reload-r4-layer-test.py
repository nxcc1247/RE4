"""R4 RUN lower clip extension against real Switch FCV/decoder; R3 read-only."""
from pathlib import Path
import hashlib,json,math
O=Path(__file__).resolve().parent;R3=O.parent/'crm-p3-r3'
src=(R3/'anim-r3-asm-test.py').read_text().split('\nrows=[]')[0]
src=src.replace("O/'anim-r3-native-fixture.py'",repr(str(R3/'anim-r3-native-fixture.py')))
src=src.replace("O/'anim-r3-layer.S'","O/'reload-r4-layer-candidate.S'")
src=src.replace('anim-r3-layer.bin','reload-r4-layer.bin')
src=src.replace('f.init(arc);return f',"f.w(0x2040030,pack('Q',f.clip(0x15)));f.init(arc);return f")
ns={'__file__':str(O/'reload-r4-layer-fixture.py'),'__name__':'r4_layer_fixture'}
exec(compile(src,str(O/'reload-r4-layer-fixture.py'),'exec'),ns)
setup=ns['setup'];native_pose=ns['native_pose'];layer=ns['layer'];pack=ns['pack'];F=ns['F'];UC=ns['UC']
rows=[]
for arc in (0x26,0x28,0x2a,0x2d,0x2f):
 for yaw in (0.,.7,-2.5):
  for direction in range(16):
   for run in (False,True):
    f=setup(arc);f.w(f.p+0xb4,pack('f',yaw));native_pose(f);layer(f,1,(0,0),7 if run else 3)
    theta=direction*math.pi/8+yaw;dx,dz=(60 if run else 30)*math.sin(theta),(60 if run else 30)*math.cos(theta)
    selected=[]
    def observe(u,pc,size,data):
     if pc==0x2b7080 and u.reg_read(UC.UC_ARM64_REG_X0)!=f.p:selected.append(u.reg_read(UC.UC_ARM64_REG_X2))
    f.u.hook_add(UC.UC_HOOK_CODE,observe)
    for n in range(2,7):
     native_pose(f);r=layer(f,n,((n-1)*dx,(n-1)*dz),7 if run else 3)
     assert r['owner']==f.p and 0<=r['phase']<1 and 0<r['alpha']<=1
    chosen=0x13 if r['back'] else (0x15 if run else 0x11)
    assert selected and all(p==f.clip(chosen) for p in selected),('selected',arc,yaw,direction,run,selected,chosen)
    ref=F();ref.init(chosen);ref.sample(frame=f.val(f.state+0x40+0xd4,'f'))
    co,si=ns['struct'].unpack('<2f',f.r(f.state+0x30,8))
    for bone in range(17,26):
     expected=list(ns['struct'].unpack('<6f',ref.r(ref.bone(bone)+0xa4,24)))
     if bone in (20,24):x,z=expected[0],expected[2];expected[0]=co*x+si*z;expected[2]=co*z-si*x
     if bone in (17,20,24):expected[4]+=r['theta']
     actual=ns['struct'].unpack('<6f',f.r(f.bone(bone)+0xa4,24))
     for c,(a,b) in enumerate(zip(actual,expected)):
      err=a-b if c<3 else math.atan2(math.sin(a-b),math.cos(a-b))
      assert abs(err)<.0002,('pose',arc,yaw,direction,run,bone,c,a,b)
    phase=r['phase'];native_pose(f);dup=layer(f,6,(5*dx,5*dz),7 if run else 3);assert dup['phase']==phase
    for n in range(7,11):native_pose(f);r=layer(f,n,(5*dx,5*dz),5 if run else 1)
    assert r['alpha']==0 and r['phase']==phase
    rows.append([arc,yaw,direction,run,chosen])
out={'status':'PASS','cases':len(rows),'native_frames':len(rows)*11,'code_bytes':len(ns['code']),
 'code_sha256':hashlib.sha256(ns['code']).hexdigest(),'native':'original 2B7080 setup/FCV/decoder/matrix; only imported libm modeled',
 'scope':['5 original upper aim/reload clips, 16 travel angles, 3 body yaws, WALK/RUN','Selected actual table+30 forward RUN; existing back+40 preserved','All upper-bone bytes and live P bytes preserved; leg cache preserved','ABI and FP environment; duplicate epoch no advance; centered intent fades phase'],
 'limits':['Fixture populates table+30 with WEP04 clip15; physical production mapping uses native pointer and does not assume archive number','No full floor IK, caller gate, module resolver or hardware rendering in this standalone test']}
(O/'reload-r4-layer-results.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
