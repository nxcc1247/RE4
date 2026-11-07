"""Execute emitted read-only VM opcodes and actual reversible SD transactions locally."""
import importlib.util, json, struct, tempfile
from pathlib import Path
import wall_diagnostic as w
assert w.sha(w.DONOR/'test_diagnostic.py')=='9b34bbc6776efd6983cc0eefca16c8a7881f567d4c0632adbb5bfc5d06006b9b'
s=importlib.util.spec_from_file_location('old_vm',w.DONOR/'test_diagnostic.py');v=importlib.util.module_from_spec(s);s.loader.exec_module(v)
v.MASTER='{'+w.MASTER+'}'
schema=w.verified();blob=w.code();checks=[]
mem=v.make_mem()
def put(a,n,size):
    for i,b in enumerate(n.to_bytes(size,'little')):mem[a+i]=b
for name,off,size in w.STATIC:
    if name in schema['hooks']:put(v.BASE+off,schema['hooks'][name],size)
put(v.BASE+0xb2c7e0,42,4)
for off,n in [(0xa4,11.25),(0xa8,-22.5),(0xac,33.75)]:put(v.P+off,int.from_bytes(struct.pack('<f',n),'little'),4)
put(v.P+0x114,0x00010600,4)
before=dict(mem)
for old,now in [(0,0),(0x2000,0x2000),(0x2000,0)]:assert v.vm(blob,mem,old,now)==b''
frame=v.vm(blob,mem,0,0x2000);decoded=w.decode(frame,schema)
assert mem==before and decoded['records']==1 and not decoded['warnings']
f=decoded['frames'][0]
assert f['published_eye']==[0.,1.,0.] and f['published_target']==[-3.,2.,5.]
assert f['player_position']==[11.25,-22.5,33.75] and f['player_state']==[0,6,1,0]
assert f['core_same_epoch'] and f['all_same_epoch'] and f['hooks_match']
assert len(frame.splitlines())==len(w.FIELDS)+2
checks.extend(['idle/held/released produce no records','snapshot layout and exact signed floats','no memory write opcodes; work registers cleared'])
put(v.BASE+0x113b398,0,8);put(v.BASE+0xb1ae08,0,8)
f=w.decode(v.vm(blob,mem,0,0x2000),schema)['frames'][0]
assert f['player_position']==[None]*3 and f['published_eye']==[None]*3
assert w.decode(frame[:-4],schema)['records']==0
mixed=frame.splitlines();mixed[1+w.FIELDS.index('epoch_end')]=b'000000000000002b'
f=w.decode(b'\n'.join(mixed)+b'\n',schema)['frames'][0]
assert not f['core_same_epoch'] and not f['all_same_epoch']
checks.append('absent pointers, truncation and cross-epoch samples')

op=w.op
old=b'[Existing user code]\r\n40000000 00000000 00000000\r\n'
def tree(root):return {str(p.relative_to(root)):p.read_bytes() if p.is_file() else None for p in root.rglob('*')}
with tempfile.TemporaryDirectory(dir=w.HERE,prefix='wall-fixture-') as td:
    for index,initial in enumerate([None,old]):
        root=Path(td)/str(index);sdroot=root/'sd';work=root/'journal'
        work.mkdir(parents=True);(sdroot/'atmosphere').mkdir(parents=True)
        if initial is not None:
            p=sdroot/op.CHEAT;p.parent.mkdir(parents=True);p.write_bytes(initial)
            p=sdroot/op.LOG;p.parent.mkdir(parents=True);p.write_bytes(b'original user log\n')
        original=tree(sdroot);sd=op.Model(sdroot,work)
        r=op.install(sd,work,blob,schema['code_sha256'],w.BEGIN,len(w.FIELDS)+2);assert r['state']=='installed'
        with (sdroot/op.LOG).open('ab') as stream:stream.write(frame*3)
        assert op.install(sd,work,blob,schema['code_sha256'],w.BEGIN,len(w.FIELDS)+2)['state']=='installed'
        r=op.collect_remove(sd,work)
        assert r['state']=='removed' and (work/'capture.log').read_bytes()==frame*3
        assert tree(sdroot)==original
        assert op.collect_remove(sd,work)['state']=='removed'
    for bad in [b'{Existing master}\n40000000 00000000 00000000\n',b'[Uses reserved log]\nFFF8E400\n']:
        try:op.merge(bad,blob,schema['code_sha256'])
        except ValueError:pass
        else:raise AssertionError('Conflicting user configuration accepted')
checks.extend(['install/capture/restore preserves existing bytes and empty original state','repeated install/removal is idempotent','existing master and reserved log conflicts refused'])
w.save(w.HERE/'evidence/wall-diagnostic.json',dict(passed=True,code_sha256=schema['code_sha256'],
       script_sha256=schema['script_sha256'],real_device_accessed=False,checks=checks,
       limitation='The physical Switch must still confirm dmnt logging is enabled.'))
print('Passed camera read-only VM and local transaction checks')
