"""Replay original analog aim arithmetic with R2 pointer/gyro hooks.

Runs 33DF80..33E3DC or 33E6D0..33E91C, stopping before weapon/animation
postprocessing. Weapon-query helpers return a declared ordinary-gun fixture;
the actual analog consumers, original constants and patched shims execute.
"""
from pathlib import Path
import hashlib,json,struct
O=Path(__file__).parent
env={'__file__':str(O/'aim-dispatch-test.py'),'__name__':'core_fixture'}
exec((O/'aim-dispatch-test.py').read_text(encoding='utf-8').split('started=time.monotonic()')[0],env)
Case=env['Case'];ms=env['ms'];U=env
def reg(n):return U['UC_ARM64_REG_'+n]
def packed(fmt,*v):return struct.pack('<'+fmt,*v)
def branch(src,dst):return packed('I',0x14000000|(((dst-src)//4)&0x3ffffff))
calls=0;instructions=0

def run(base,selector,left,right,gyro=(0.,0.),native_reference=False,invert=False,camera=10):
    global calls,instructions
    c=Case(base);u=c.u
    c.w(base+0x113176c,bytes([camera]))
    c.w(base+0xb25dd0,packed('Q',base+0x11c7d68));c.w(base+0x11c7d68,packed('I',selector))
    save=c.gun+0x1000
    c.w(base+0xb25da0,packed('Q',base+0xb1ae10));c.w(base+0xb1ae10,packed('Q',save))
    c.w(save,packed('I',0x80000000 if invert else 0))
    c.w(base+0xb25d88,packed('Q',base+0x113b398))
    c.w(base+0xb27d00,packed('Q',base+0x1265a08))
    c.w(base+0xb27d78,packed('Q',base+0x12661c4))
    c.w(base+0x1265a08,bytes(12));c.w(base+0x12661c4,bytes(12))
    c.w(base+0x12661d0,packed('f',0));c.w(base+0x12661e0,packed('f',0))
    c.w(c.state+0x30,packed('iiii',*left,*right))
    c.w(base+0x124e9c8,packed('ii',*(right if native_reference else left))+bytes(20))
    c.quick(0)
    if native_reference:c.w(c.state+0x58,packed('Q',0))
    c.w(c.state,packed('ff',*gyro));c.w(c.state+0x14,packed('I',bool(gyro[0] or gyro[1])))
    for off,label in [(0x33e0f8,'aim_pointer_legacy'),(0x33e7b8,'aim_pointer_alternate'),
                      (0x33e304,'gyro_pitch'),(0x33e3c0,'gyro_yaw'),(0x33e3d8,'gyro_overflow'),
                      (0x33e888,'gyro_alt_pitch'),(0x33e918,'gyro_alt_yaw')]:
        c.w(base+off,branch(off,ms[label]))
    stubbed=[];native_count=0;seen=[]
    def query(emu,address,size,data):
        nonlocal native_count
        off=address-base
        if off in (0x338a50,0x338230,0x338330):
            stubbed.append(hex(off));emu.reg_write(reg('X0'),1)
            emu.reg_write(reg('PC'),emu.reg_read(reg('LR')));return
        if 0x33df80<=off<0x33ec50:native_count+=1
        if off in (0x33e0fc,0x33e7bc):seen.append(emu.reg_read(reg('X20' if off==0x33e0fc else 'X21')))
    u.hook_add(U['UC_HOOK_CODE'],query)
    start,stop=((0x33df80,0x33e3dc) if selector==0 else (0x33e6d0,0x33e91c))
    u.reg_write(reg('X0'),c.p);u.reg_write(reg('SP'),c.top);u.reg_write(reg('LR'),c.stop)
    u.emu_start(base+start,base+stop,count=4000)
    assert u.reg_read(reg('PC'))==base+stop,hex(u.reg_read(reg('PC')))
    assert seen==[base+0x124e9c8 if native_reference else c.state+0x40],seen
    result=(c.rf(c.p+0x524),c.rf(c.p+0xb4),c.rf(base+(0x1265a08 if selector==0 else 0x12661c4)),
            c.rf(base+(0x1265a0c if selector==0 else 0x12661c8)))
    assert all(__import__('math').isfinite(x) for x in result),result
    calls+=1;instructions+=native_count
    return result

results=[]
for base in (0x10000000,0x7100000000):
    for selector in (0,1):
        for camera in (10,17):
            for invert in (False,True):
                for right in ((0,0),(63,0),(-63,0),(0,63),(0,-63),(45,45)):
                    expected=run(base,selector,(0,0),right,native_reference=True,invert=invert,camera=camera)
                    for left in ((0,0),(0,63),(63,0),(-45,-45)):
                        actual=run(base,selector,left,right,invert=invert,camera=camera)
                        assert actual==expected,(base,selector,camera,invert,left,right,actual,expected)
                    results.append('left-independent native right-aim parity')
            neutral=run(base,selector,(0,0),(0,0),camera=camera)
            for gyro in ((.025,0),(-.025,0),(0,.02),(0,-.02),(.025,-.02)):
                expected=run(base,selector,(0,0),(0,0),gyro=gyro,camera=camera)
                assert expected!=neutral,(selector,gyro)
                for left in ((0,63),(63,0),(-45,-45)):
                    assert run(base,selector,left,(0,0),gyro=gyro,camera=camera)==expected
                results.append('gyro active with independent left movement')
out={'passed':True,'scenarios':len(results),'native_core_calls':calls,'native_core_instructions':instructions,
     'module_sha256':{n:hashlib.sha256((O/f'integrated-{n}.bin').read_bytes()).hexdigest() for n in ('main','sdk','subsdk0')},
     'scope':['original legacy and alternate aim arithmetic with real constants and integrated hooks',
              'physical left cannot steer gun; physical right matches native isolated input',
              'gyro works with left movement in both camera A/11 modes and two ASLR layouts',
              'native vertical inversion preserved'],
     'stubs':{'338A50':'ordinary weapon kind1','338230':'aim allowed','338330':'aim allowed if reached'},
     'limits':['Stops after native analog stores, before clamp/weapon/animation epilogue',
               'No real sensor sampling, rendering, firing, collision geometry or scheduling']}
(O/'native-aim-core-results.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
print(json.dumps(out,indent=2))
