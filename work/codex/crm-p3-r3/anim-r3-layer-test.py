"""Real-FCV lower-layer experiment; native decoder executes, not a decoder stub."""
from pathlib import Path
import importlib.util,json,struct,hashlib
O=Path(__file__).parent
s=importlib.util.spec_from_file_location('anim_fixture',O/'anim-r3-native-fixture.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
F=m.Fixture;pack=m.pack
def build_layer(f,arc=0x11):
 # Run the real initializer on a private, empty model. It only needs +108/+320
 # in the w6=1, zero-transition path. This preserves live aim state and caches.
 fake=f.alt+0x1000;ctx=f.alt
 f.w(ctx,bytes(0x380));f.w(fake,bytes(0x400))
 f.call(0x2b7080,fake,ctx,f.clip(arc),0,0,4,1,s0=0)
 origptr=f.val(ctx+8,'Q');origidx=f.val(ctx+0x40,'Q');origdesc=f.val(ctx+0x48,'Q')
 count=f.val(ctx+0x38,'B');selected=[]
 for i in range(count):
  bone=f.val(origidx+i,'B');desc=f.val(origdesc+2*i,'H')
  if 17<=bone<=25 and (desc&0xe00)!=0x600:selected.append((bone,desc,f.val(origptr+8*i,'Q')))
 assert 0<len(selected)<=32
 for i,(bone,desc,ptr) in enumerate(selected):
  f.w(ctx+0x140+i*8,pack('Q',ptr));f.w(ctx+0x240+i*2,pack('H',desc));f.w(ctx+0x280+i,bytes([bone]))
 f.w(ctx+8,pack('Q',ctx+0x140));f.w(ctx+0x40,pack('Q',ctx+0x280));f.w(ctx+0x48,pack('Q',ctx+0x240));f.w(ctx+0x38,bytes([len(selected)]))
 f.w(ctx+0x54,pack('H',0x8004));f.w(ctx+0x58,pack('I',0x40000000))
 return ctx,selected
def decode_layer(f,ctx,phase):
 cache=[f.r(f.bone(i)+0x1b4,18) for i in range(17,26)]
 for i in range(17,26):f.w(f.bone(i)+0x1b4,bytes(18))
 f.sample(ctx,phase)
 for i,data in zip(range(17,26),cache):f.w(f.bone(i)+0x1b4,data)
def posebytes(f,i):return f.r(f.bone(i)+0xa4,36)
results=[]
for aim_arc in (0xb,0x26,0x27,0x28,0x29,0x2a,0x2b,0x2d,0x2e,0x2f):
 for move_arc in (0x11,0x13):
  for phase_frac in (0,.125,.25,.5,.75,.999):
   f=F();f.init(aim_arc);f.sample(frame=2.5)
   before=f.r(f.p,0xa00);bones_before=f.r(f.bones,len(f.skeleton)*0x1f0)
   ctx,selected=build_layer(f,move_arc)
   assert f.r(f.p,0xa00)==before and f.r(f.bones,len(f.skeleton)*0x1f0)==bones_before,'initializer affected live model'
   phase=phase_frac*f.val(ctx+0x28,'f');decode_layer(f,ctx,phase)
   assert f.r(f.p,0xa00)==before,'layer affected live model/root/weapon context'
   for i in list(range(17))+list(range(26,len(f.skeleton))):
    assert f.r(f.bone(i),0x1f0)==bones_before[i*0x1f0:(i+1)*0x1f0],('upper changed',i)
   for i in range(17,26):assert f.r(f.bone(i)+0x1b4,18)==bones_before[i*0x1f0+0x1b4:i*0x1f0+0x1c6],('cache changed',i)
   expected=F();expected.init(move_arc);expected.sample(frame=phase)
   for bone,desc,ptr in selected:
    offset=0xb0 if desc&0x32 else 0xa4 if desc&4 else 0xbc
    assert f.r(f.bone(bone)+offset,12)==expected.r(expected.bone(bone)+offset,12),('native-channel mismatch',bone,desc,phase)
   results.append(dict(aim=hex(aim_arc),locomotion=hex(move_arc),phase=phase,channels=len(selected)))
out=dict(passed=True,cases=len(results),native_initializations=len(results)*3,native_samples=len(results)*3,
         facts=['Real Switch FCV is decoded by unchanged original 2B8700/2B78F0.',
                'Fake-model initialization leaves all live player/bone bytes unchanged.',
                'Every upper-body/weapon bone byte remains unchanged by filtered layer.',
                'Native lower-body channels equal a separate full-walk decode bit-for-bit.',
                'Original primary Hermite histories are restored after layer decode.'],
         not_proven=['No integration with deployed hooks, input gates, phase speed or collision.',
                     'No hardware appearance assessment; sidestep direction/transition blending pending.',
                     'Only actual PL00 / WEP04 assets are exercised.'],cases_detail=results)
(O/'anim-r3-layer-results.json').write_text(json.dumps(out,indent=2));print(json.dumps({k:v for k,v in out.items() if k!='cases_detail'},indent=2))
