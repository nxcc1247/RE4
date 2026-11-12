"""Owned compact-helper differential. Never builds or edits integrated sources.
Runs both helpers and actual native 2B86A0/279AB0/28B570, not helper stubs.
Retains original movement/ABI suite, then byte-exact paired adversarial tests.
"""
from pathlib import Path
import ast, hashlib, json, math, random, struct

ROOT=Path(__file__).resolve().parent
testfile=ROOT/'aim-movement-test.py'
testsource=testfile.read_text()

def load_namespace(compact, full=False):
    source=testsource
    if compact:
        source=source.replace("ROOT/'moving-aim.S'", "ROOT/'moving-r3-compact.S'")
        source=source.replace('code[:-20]', 'code[:-16]')
        source=source.replace('len(code)-20', 'len(code)-16')
    # All artifacts remain owned even when executing baseline fixture code.
    prefix='moving-r3-compact-'+('candidate' if compact else 'baseline')
    for old,new in [('aim-movement-code.bin',prefix+'.bin'),
                    ('aim-movement-disassembly.txt',prefix+'-disassembly.txt'),
                    ('aim-movement-test-results.json',prefix+'-original-suite.json')]:
        source=source.replace(old,new)
    source=source.replace('if fallback:\n', 'if fallback is None:\n            pass\n        elif fallback:\n')
    source=source.replace('pose=(100.,20.,-80.,.11,-.7,.31),fallback=False,',
        'pose=(100.,20.,-80.,.11,-.7,.31),padding=(123.,123.,123.),matrix_bits=None,fallback=False,')
    source=source.replace('*matrix[row],123.)', '*matrix[row],padding[row])')
    source=source.replace('u.mem_write(self.p,bytes(data));g=bytearray(0x1000)',
        "if matrix_bits is not None:\n            for slot,bits in matrix_bits.items():struct.pack_into('<I',data,0x18+(slot//3)*16+(slot%3)*4,bits)\n        u.mem_write(self.p,bytes(data));g=bytearray(0x1000)")
    if not full: source=source[:source.index('\nresults=[]')]
    ns={'__file__':str(testfile),'__name__':'owned_moving_test'}
    exec(compile(source,str(testfile),'exec'),ns)
    return ns

candidate=load_namespace(True,True)
baseline=load_namespace(False)
assert len(baseline['code'])==584
assert len(candidate['code'])==488
assert candidate['code']==bytes(candidate['ks'].asm(candidate['source'],addr=0x711000)[0])
(ROOT/'moving-r3-compact.bin').write_bytes(candidate['code'])

rng=random.Random(0x4D4F5645)
I=candidate['I']
cases=[]
def add(name,**kw):cases.append((name,kw))
def floatbits(bits):return struct.unpack('<f',struct.pack('<I',bits))[0]
def near(value):
    b=struct.unpack('<I',struct.pack('<f',value))[0]
    return [floatbits(b+d) for d in (-2,-1,0,1,2)]

# Exact and adjacent boundary probes, including signaling/quiet NaN payloads.
special=[0.,-0.,floatbits(1),floatbits(0x80000001),floatbits(0x007fffff),
         floatbits(0x00800000),floatbits(0x7f7fffff),floatbits(0xff7fffff),
         float('inf'),-float('inf'),floatbits(0x7fc00123),floatbits(0x7f800001),
         floatbits(0xff800001),*near(4.),*near(-4.)]
for j in range(9):
    for value in special:
        matrix=[row[:] for row in I];matrix[j//3][j%3]=value
        add(f'element/{j}/{struct.pack("<f",value).hex()}',matrix=matrix,axes=(63,-37))
for det in [*near(0.0001),*near(-0.0001),*near(30/256),*near(-30/256)]:
    add(f'det-local/{det}',matrix=[[det,0.,0.],[0.,1.,0.],[0.,0.,1.]],axes=(63,0))
for v in special+near(3.):add(f'dt/{v}',dt=v)
for index in range(6):
    for value in special:
        pose=[100.,20.,-80.,.11,-.7,.31];pose[index]=value
        add(f'pose/{index}/{value}',pose=pose)
for index in range(4):
    for value in special:
        camera=[0.,0.,0.,100.];camera[index]=value
        add(f'camera/{index}/{value}',cam=camera)
for d in near(.0001):add(f'camera-min/{d}',cam=(0,0,0,d))
for j in range(9):
    for bits in (0x7f800001,0xff800001,0x7fc12345,0xffc12345):
        add(f'raw-nan/{j}/{bits:X}',matrix_bits={j:bits})
for j in range(3):
    for value in special:
        padding=[123.,123.,123.];padding[j]=value
        add(f'ignored-translation/{j}/{value}',padding=padding)
for x in range(-31,32):
    y=round(math.sqrt(max(0,900-x*x)))
    for dy in (-1,0,1):add(f'deadzone/{x}/{y+dy}',axes=(x,y+dy))

# Float rounding modes and FZ/DN; include tiny dets and all accepted matrices.
modes=[0,0x400000,0x800000,0xC00000,0x1000000,0x2000000,0x3000000,
       0x1400000,0x1800000,0x1C00000,0x2400000,0x2800000,0x2C00000]
for i in range(2400):
    matrix=[[rng.uniform(-3.99,3.99) for j in range(3)] for k in range(3)]
    if i%4==0:
        # Near dependent rows exercise small determinants/cancellation.
        matrix[2]=[v+rng.choice([-1,1])*10**rng.uniform(-7,-2) for v in matrix[0]]
    if i%5==0:matrix=candidate['rotation'](*[rng.uniform(-math.pi,math.pi) for _ in range(3)])
    cam=tuple(rng.uniform(-1e4,1e4) for _ in range(4))
    add(f'random/{i}',matrix=matrix,cam=cam,
        axes=(rng.randint(-127,127),rng.randint(-127,127)),dt=rng.uniform(-.1,3.5),
        fpcr=modes[i%len(modes)],fpsr=0x0800009F)

passed=0;native=0;max_local_error=0.;max_pose_error=0.;different=[]
for base in (0x10000000,0x130000000):
    old=baseline['Machine'](base);new=candidate['Machine'](base)
    for name,kw in cases:
        old.run(name,fallback=None,**kw);new.run(name,fallback=None,**kw)
        assert old.calls==new.calls,(name,'native call decision differs',kw,old.calls,new.calls)
        assert bytes(old.u.mem_read(old.p,0x1000))==bytes(new.u.mem_read(new.p,0x1000)),(name,'player bytes differ',kw,old.local,new.local)
        if old.local is not None:
            assert struct.pack('<fff',*old.local)==struct.pack('<fff',*new.local),(name,'local bytes differ',old.local,new.local)
            native+=1
        passed+=1

summary={
    'status':'PASS','original_suite_cases':len(candidate['results']),
    'differential_cases':passed,'native_call_pairs':native,
    'baseline_bytes':len(baseline['code']),'candidate_bytes':len(candidate['code']),
    'bytes_saved':len(baseline['code'])-len(candidate['code']),
    'candidate_code_sha256':hashlib.sha256(candidate['code']).hexdigest(),
    'baseline_code_sha256':hashlib.sha256(baseline['code']).hexdigest(),
    'original_main_sha256':hashlib.sha256(candidate['original']).hexdigest(),
    'candidate_source_sha256':hashlib.sha256((ROOT/'moving-r3-compact.S').read_bytes()).hexdigest(),
    'baseline_source_sha256':hashlib.sha256((ROOT/'moving-aim.S').read_bytes()).hexdigest(),
    'native_stubs':False,'native_functions':['2B86A0','279AB0','28B570'],
    'comparison':'Exact native-call decision, local 3 floats, entire player bytes; ABI/FPCR/FPSR in each run',
    'aslr_bases':['0x10000000','0x130000000'],'fpcr_modes':[hex(v) for v in modes],
    'limits':['No hardware or collision/animation engine execution in this test',
              'FP exception trap enable modes are not emulated; same nontrapping caller assumption as baseline',
              'No claim that randomized sampling proves all float inputs'],
}
(ROOT/'moving-r3-compact-results.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary,indent=2))
