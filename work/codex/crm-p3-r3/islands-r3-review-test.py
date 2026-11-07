"""Independent read-only artifact/fragment review and actual-native equivalence.
No shared builds/writes. Real 82B0 and279460 execute; only8770 SAT intersection
is a controlled synthetic surface/hostile AAPCS stub. Does not prove room mesh.
"""
from pathlib import Path
import hashlib,json,math,random,struct,sys
O=Path(__file__).resolve().parent
sys.path[:0]=[str(O),r'D:\RE4\work\codex\pydeps']
from asm_util import assemble
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm64_const import *
sha=lambda b:hashlib.sha256(b).hexdigest()
raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
assert sha(raw)=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
artifact=json.loads((O/'ground-islands.json').read_text())
white=json.loads((O/'moving-r3-compact-islands-whitelist.json').read_text())
audit=json.loads((O/'moving-r3-compact-islands-audit.json').read_text())
assert artifact['original_main_sha256']==white['original_main_sha256']==sha(raw)
assert artifact['source_sha256']==sha((O/'ground-main-islands.S').read_text().encode())
assert artifact['audit_sha256']==sha((O/'moving-r3-compact-islands-audit.json').read_bytes())
byaddr={r['flat_offset']:r for r in white['slots']}
eligible={r['start']:r for r in audit['candidates'] if r['eligible']}
patched=bytearray(raw);allowed=set();links={};sourcepcs={};static=[]
chunks=artifact['chunks'];listing={r['pc']:r for r in artifact['listing']}
assert len(chunks)==artifact['island_count']==44
for j,ch in enumerate(chunks):
    a=ch['offset'];new=bytes.fromhex(ch['new_hex']);n=len(new)
    assert a in byaddr and a in eligible and not eligible[a]['hits']
    w=byaddr[a]
    assert sha(raw[w['context_start']:w['context_end']])==w['context_sha256']
    assert sha(raw[a:a+12])==w['original_sha256'] and raw[a:a+12]==bytes(12)
    assert raw[a-4:a]==bytes.fromhex('c0035fd6') and (a+12)%16==0
    assert raw[a:a+n].hex()==ch['original_hex']
    assert n==(12 if j+1<len(chunks) else 8)
    assert not allowed.intersection(range(a,a+n))
    allowed.update(range(a,a+n));patched[a:a+n]=new
    for pc in range(a,a+n,4):assert listing[pc]['hex']==new[pc-a:pc-a+4].hex()
    if j+1<len(chunks):links[a+8]=chunks[j+1]['offset']
assert len(allowed)==artifact['patch_bytes']==524
assert all(old==new or i in allowed for i,(old,new) in enumerate(zip(raw,patched)))
assert bytes(patched[0x82b0:0x8330])==raw[0x82b0:0x8330]
assert bytes(patched[0x279460:0x2797a0])==raw[0x279460:0x2797a0]

def sext(v,n):return v-(1<<n) if v&(1<<(n-1)) else v
# Independently decode raw A64 immediate fields, rather than reusing builder
# Keystone or builder's Capstone comparison as the target oracle.
target_checks=[]
for pc,r in listing.items():
    line=r['source'];word=struct.unpack('<I',bytes.fromhex(r['hex']))[0]
    m=line.split()[0]
    if m=='.word':continue
    target=None;span=None
    if word&0x7c000000==0x14000000:
        target=pc+(sext(word&0x3ffffff,26)<<2);span=1<<27
    elif word&0xff000010==0x54000000 or word&0x7e000000==0x34000000:
        target=pc+(sext((word>>5)&0x7ffff,19)<<2);span=1<<20
    elif word&0x7e000000==0x36000000:
        target=pc+(sext((word>>5)&0x3fff,14)<<2);span=1<<15
    elif word&0x1f000000==0x10000000:
        imm=sext(((word>>5)&0x7ffff)<<2|((word>>29)&3),21)
        target=((pc&~4095)+(imm<<12)) if word>>31 else pc+imm
        span=1<<32 if word>>31 else 1<<20
    elif word&0x3b000000==0x18000000:
        target=pc+(sext((word>>5)&0x7ffff,19)<<2);span=1<<20
    if target is not None:
        token=line.rsplit(',',1)[-1].strip() if ',' in line else line.split(None,1)[1]
        expected=artifact['symbols'][token] if token in artifact['symbols'] else int(token,0)
        assert target==expected,(hex(pc),line,hex(target),hex(expected))
        if pc in links:assert target==links[pc] and word&0xfc000000==0x14000000
        target_checks.append(dict(pc=pc,source=line,target=target,delta=target-pc,range=span))
    if not r.get('island_link'):sourcepcs[pc]=line

oldcode,oldsyms=assemble([(O/'ground-r3-heel-candidate.S').read_text()],0x2300000)
assert len(oldcode)==388
def pack(fmt,*v):return struct.pack('<'+fmt,*v)
def fbits(x):return struct.unpack('<I',pack('f',x))[0]
def fval(x):return struct.unpack('<f',pack('I',x))[0]
I=[1.,0,0,0,0,1.,0,0,0,0,1.,0]
def rotation(a,b,c):
    cy,sy=math.cos(a),math.sin(a);cp,sp=math.cos(b),math.sin(b);cr,sr=math.cos(c),math.sin(c)
    y=[[cy,0,sy],[0,1,0],[-sy,0,cy]];p=[[1,0,0],[0,cp,-sp],[0,sp,cp]];r=[[cr,-sr,0],[sr,cr,0],[0,0,1]]
    mul=lambda a,b:[[sum(a[i][k]*b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    m=mul(mul(y,p),r)
    return [v for row in m for v in [*row,0.]]

class Machine:
    def __init__(self,base,fragmented):
        self.b=base;self.fragmented=fragmented
        self.p=base+0x2000000;self.hip=self.p+0x1000;self.ankle=self.p+0x2000
        self.toe=self.p+0x3000;self.point=self.p+0x4000;self.top=self.p+0x1f000
        self.entry=base+(artifact['symbols']['ground_heel'] if fragmented else 0x2300000)
        self.stop=base+0x2300f00
        self.u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);u=self.u
        u.mem_map(base,0x1300000);u.mem_map(self.p,0x20000);u.mem_map(base+0x2300000,0x1000)
        u.mem_write(base,bytes(patched) if fragmented else raw);u.mem_write(base+0x2300000,oldcode)
        u.hook_add(UC_HOOK_CODE,self.hook);u.hook_add(UC_HOOK_MEM_WRITE,self.write)
        self.active=False;self.link_count=0;self.native_total={'82B0':0,'279460':0,'8770':0};self.pending=None
    def snapshot(self):
        u=self.u
        return tuple(u.reg_read(globals()[f'UC_ARM64_REG_X{i}']) for i in range(31))+tuple(u.reg_read(UC_ARM64_REG_Q0+i) for i in range(32))+tuple(u.reg_read(r) for r in (UC_ARM64_REG_SP,UC_ARM64_REG_NZCV,UC_ARM64_REG_FPCR,UC_ARM64_REG_FPSR))
    def write(self,u,access,addr,size,value,data):
        if self.active:assert self.top-0xe0<=addr and addr+size<=self.top,('unexpected write',hex(addr),size)
    def hook(self,u,pc,size,data):
        if self.pending is not None:
            target,state=self.pending;self.pending=None
            assert pc==target and self.snapshot()==state,('link changed architectural state',hex(pc),hex(target))
        if pc==self.stop:u.emu_stop();return
        rel=pc-self.b
        if self.fragmented and rel in links:
            self.pending=(self.b+links[rel],self.snapshot());self.link_count+=1
        if rel in (0x82b0,0x279460):
            key='82B0' if rel==0x82b0 else '279460';self.native_total[key]+=1
            self.calls[key]+=1
            lr=u.reg_read(UC_ARM64_REG_LR)
            if self.fragmented:
                src=sourcepcs.get(lr-self.b-4)
                assert src==('bl 0x82b0' if rel==0x82b0 else 'bl 0x279460'),('bad native return link',hex(lr),src)
        if rel==0x8770:
            self.native_total['8770']+=1
            x0=u.reg_read(UC_ARM64_REG_X0);a=u.reg_read(UC_ARM64_REG_X1);b=u.reg_read(UC_ARM64_REG_X2);out=u.reg_read(UC_ARM64_REG_X3)
            start=struct.unpack('<3f',u.mem_read(a,12));end=struct.unpack('<3f',u.mem_read(b,12))
            assert start[0]==end[0] or math.isnan(start[0])
            assert start[2]==end[2] or math.isnan(start[2])
            q=(x0-self.b,bytes(u.mem_read(a,12)).hex(),bytes(u.mem_read(b,12)).hex(),u.reg_read(UC_ARM64_REG_X4),u.reg_read(UC_ARM64_REG_W5),u.reg_read(UC_ARM64_REG_W6))
            self.queries.append(q)
            assert q[0]==0x2040000 and q[3:]==(0,0x40,0)
            if self.geometry is None:
                value=self.floors[len(self.queries)-1];hit=self.hits[len(self.queries)-1]
            else:
                value=self.geometry(start[0],start[2]);hit=end[1]<=value<=start[1]
            if hit:u.mem_write(out,pack('3f',start[0],value,start[2]))
            ret=u.reg_read(UC_ARM64_REG_LR)
            # AAPCS-hostile low-level SAT result, preserves callee registers/x18.
            for i in range(18):u.reg_write(globals()[f'UC_ARM64_REG_X{i}'],0xBAD00000+i)
            for i in list(range(8))+list(range(16,32)):u.reg_write(UC_ARM64_REG_Q0+i,0xDEAD0000000000000000000000000000+i)
            u.reg_write(UC_ARM64_REG_NZCV,(len(self.queries)%16)<<28)
            u.reg_write(UC_ARM64_REG_X0,int(hit));u.reg_write(UC_ARM64_REG_PC,ret)
    def run(self,*,state=0,owner=True,flags=0x100,child=True,toez=100.,toe=0.,heel=50.,hits=(True,True),geometry=None,root=I,ankle=None,point=(0,100,100),fpcr=0):
        u=self.u;self.active=False;self.pending=None
        ankle=ankle or rotation(0,-math.pi/6,0)
        u.mem_write(self.p+0x18,pack('12f',*root));u.mem_write(self.ankle+0x48,pack('12f',*ankle))
        u.mem_write(self.point,pack('3f',*point));u.mem_write(self.p+0x114,pack('H',state))
        u.mem_write(self.b+0x113b398,pack('Q',self.p if owner else 0))
        u.mem_write(self.hip+0x1d8,pack('I',flags));u.mem_write(self.ankle+0x108,pack('Q',self.toe if child else 0));u.mem_write(self.toe+0xac,pack('f',toez))
        saved={}
        for i in range(31):
            v={0:self.b+0x2040000,1:self.point,2:0,3:0,17:self.b,21:self.hip,26:self.ankle,28:self.p,30:self.stop}.get(i,0xCAFE00000000+i)
            u.reg_write(globals()[f'UC_ARM64_REG_X{i}'],v)
            if i>=18:saved[i]=v
        qsave={}
        for i in range(32):
            v=0xABCDEF12000000000000000000000000+i;u.reg_write(UC_ARM64_REG_Q0+i,v)
            if 8<=i<16:qsave[i]=v
        u.reg_write(UC_ARM64_REG_FPCR,fpcr);u.reg_write(UC_ARM64_REG_FPSR,0x0800009F);u.reg_write(UC_ARM64_REG_NZCV,0xA0000000)
        u.reg_write(UC_ARM64_REG_S0,fbits(200.));u.reg_write(UC_ARM64_REG_S1,fbits(300.));u.reg_write(UC_ARM64_REG_SP,self.top)
        before=bytes(u.mem_read(self.p,0x5000));self.queries=[];self.calls={'82B0':0,'279460':0};self.floors=[toe,heel];self.hits=hits;self.geometry=geometry
        self.active=True;u.emu_start(self.entry,self.stop,count=4000);self.active=False
        assert u.reg_read(UC_ARM64_REG_PC)==self.stop and u.reg_read(UC_ARM64_REG_SP)==self.top
        assert all(u.reg_read(globals()[f'UC_ARM64_REG_X{i}'])==v for i,v in saved.items())
        assert all(u.reg_read(UC_ARM64_REG_Q0+i)==v for i,v in qsave.items())
        assert u.reg_read(UC_ARM64_REG_FPCR)==fpcr
        assert before==bytes(u.mem_read(self.p,0x5000))
        return (u.reg_read(UC_ARM64_REG_S0),self.queries,self.calls,u.reg_read(UC_ARM64_REG_NZCV),u.reg_read(UC_ARM64_REG_FPSR))

cases=[]
def add(name,**kw):cases.append((name,kw))
for state in [0,0x100,0x200,0x300,0x600,1,0x101,0x301,0x400,0x500,0x601,0x700,0xffff,0x8000]:
    for flags in (0,0x100,0x110,0xffffffff):add(f'state/{state:x}/flags/{flags:x}',state=state,flags=flags)
for field in ('toe','heel','toez'):
    for v in [0.,-0.,-100000.,-99975.,-100200.,-200.,156.,156.01,256.,257.,-256.,-257.,math.nan,math.inf,-math.inf]:add(f'{field}/{v}',**{field:v})
for name,kw in [('foreign',{'owner':False}),('nochild',{'child':False}),('toe-miss',{'hits':(False,True)}),('heel-miss',{'hits':(True,False)})]:add(name,**kw)
geometries=[('flat',lambda x,z:0.),('up',lambda x,z:.5*z),('down',lambda x,z:-.5*z),('cross',lambda x,z:.5*x),('step',lambda x,z:150. if z<0 else 0.)]
rng=random.Random(0x49534c44)
for j in range(160):
    for name,geometry in geometries:
        add(f'geometry/{j}/{name}',geometry=geometry,root=rotation(*[rng.uniform(-1,1) for _ in range(3)]),ankle=rotation(*[rng.uniform(-1,1) for _ in range(3)]),toez=rng.uniform(-200,200),point=(rng.uniform(-300,300),rng.uniform(-100,300),rng.uniform(-300,300)),fpcr=[0,0x400000,0x800000,0xc00000,0x1000000,0x2000000,0x3000000][j%7])

passed=0;link_checks=0;native_counts=[];neighbor_checks=0
cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
for base in (0x10000000,0x130000000):
    old=Machine(base,False);new=Machine(base,True)
    for name,kw in cases:
        a=old.run(**kw);b=new.run(**kw)
        assert a==b,(name,a,b,kw)
        passed+=1
    link_checks+=new.link_count;native_counts.append({'base':hex(base),'baseline':old.native_total,'islands':new.native_total})
    # Directly execute each preceding native RET; original routine cannot fall
    # into its formerly-UDF alignment bytes. Also execute simple no-memory leaf
    # entries after slots when their complete body is safe under canary inputs.
    starts=[c['offset']-4 for c in chunks]
    for ch in chunks:
        start=ch['offset']+12;ins=list(cs.disasm(raw[start:start+32],start));body=[]
        for i in ins:
            body.append(i)
            if i.mnemonic=='ret':break
        if body and body[-1].mnemonic=='ret' and all(i.mnemonic in ('ret','mov','fmov') and '['not in i.op_str for i in body):starts.append(start)
    for start in starts:
        snapshots=[]
        for m in (old,new):
            for i in range(31):m.u.reg_write(globals()[f'UC_ARM64_REG_X{i}'],0xCAFE0000+i)
            m.u.reg_write(UC_ARM64_REG_LR,m.stop);m.u.reg_write(UC_ARM64_REG_SP,m.top)
            for i in range(32):m.u.reg_write(UC_ARM64_REG_Q0+i,0x12340000+i)
            m.u.reg_write(UC_ARM64_REG_NZCV,0x60000000);m.u.reg_write(UC_ARM64_REG_FPCR,0);m.u.reg_write(UC_ARM64_REG_FPSR,0)
            m.pending=None;m.u.emu_start(base+start,m.stop,count=20)
            assert m.u.reg_read(UC_ARM64_REG_PC)==m.stop
            snapshots.append(m.snapshot())
        assert snapshots[0]==snapshots[1],('native neighbor changed',hex(start))
        neighbor_checks+=1

out={'status':'PASS','paired_native_cases':passed,'aslr_bases':['0x10000000','0x130000000'],
     'original82B0_executed':True,'original279460_executed':True,'controlled_stub':'8770 SAT intersection only, hostile AAPCS registers and synthetic geometry',
     'native_calls':native_counts,'trampoline_full_architectural_state_checks':link_checks,
     'neighbor_original_execution_pairs':neighbor_checks,'all_original_bytes_outside_chunks_preserved':True,
     'baseline_bytes':len(oldcode),'source_words':artifact['source_words'],'islands':len(chunks),'patch_bytes':len(allowed),
     'all_raw_immediate_targets_verified':len(target_checks),'test_branch_targets':[v for v in target_checks if v['source'].startswith(('tbz','tbnz'))],
     'source_and_artifact_hashes':{p.name:sha(p.read_bytes()) for p in [O/'ground-main-islands.S',O/'ground-r3-heel-candidate.S',O/'ground-islands.json',O/'build_ground_islands.py',O/'moving-r3-compact-islands-whitelist.json']},
     'blockers':[],'limits':['Controlled lower-level SAT surfaces; not shipped collision meshes or hardware',
       'Only safely runnable short neighbors are dynamically replayed; other original instructions preserved byte-for-byte',
       'Static padding proof retains original audit computed-target/dataflow limitations']}
(O/'islands-r3-review-results.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out,indent=2))
