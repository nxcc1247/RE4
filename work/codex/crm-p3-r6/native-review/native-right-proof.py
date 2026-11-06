"""Bounded right-stick input replay on the four frozen R5 IPS plus candidate hooks."""
from pathlib import Path
import hashlib
import json
import math
import struct
import sys

HERE = Path(__file__).resolve().parent
ACTUAL = '--actual' in sys.argv
REVISION = HERE.parent if ACTUAL else HERE.parent.parent / 'crm-p3-r5'
sys.path.insert(0, str(REVISION.parent / 'pydeps'))
from keystone import Ks, KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN
from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as R

source_file = REVISION / ('input-r6-actual-test.py' if ACTUAL else 'input-r5-actual-test.py')
definitions = source_file.read_text(encoding='utf-8').split('\ndef wrap(')[0]
fixture = {'__file__': str(source_file), '__name__': 'r5_native_input_support'}
exec(compile(definitions, str(source_file), 'exec'), fixture)
digest = lambda b: hashlib.sha256(b).hexdigest()
ORIGIN = 0x1b00000
BANK = 0xb2ccc0
SOURCES = ('omni-r6-main.S', 'gyro-r6-main.S', 'right-source.S')
ks = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN)
def assemble():
    omni = (HERE / SOURCES[0]).read_text().partition('// Before the SDK producer/gates')[0]
    gyro = (HERE / SOURCES[1]).read_text().partition('    str x0, [sp, #0x10]')[0]
    source = omni + '\n' + gyro + '\nproof_after_poll: nop\n' + (HERE / SOURCES[2]).read_text()
    pc = ORIGIN
    labels, lines = {}, []
    for raw in source.splitlines():
        line = raw.split('//')[0].strip()
        if not line:
            continue
        if ':' in line:
            label, line = line.split(':', 1)
            labels[label] = pc
            lines.append(label + ':')
            line = line.strip()
        if line:
            lines.append(line)
            pc += 4
    encoded = bytes(ks.asm('\n'.join(lines), addr=ORIGIN)[0])
    assert len(encoded) == pc - ORIGIN
    return encoded, labels

if ACTUAL:
    CODE = b''
    island_bytes=(REVISION/'r4-islands.json').read_bytes()
    island_map=json.loads(island_bytes)
    SYMBOLS=dict(fixture['sym']['main'], **{k:v for k,v in island_map['symbols'].items() if k not in fixture['sym']['main']})
    poll=SYMBOLS['gyro_poll']
    applied=bytearray(fixture['flats']['main'])
    for offset,data in fixture['patches']['main']:
        applied[offset:offset+len(data)]=data
    def target(pc):
        word=struct.unpack_from('<I',applied,pc)[0]
        delta=word&0x03ffffff
        return pc+((delta-(1<<26) if delta&(1<<25) else delta)<<2)
    callsites=[pc for pc in range(poll,poll+80,4) if struct.unpack_from('<I',applied,pc)[0]>>26==0x25 and target(pc)==0x25f680]
    assert len(callsites)==1
    SYMBOLS['proof_after_poll']=callsites[0]+4
    public_call=[row['pc'] for row in island_map['listing'] if row['source']=='bl r6_look_publish']
    assert len(public_call)==1
    for n,h in fixture['manifest']['assembly_sha256'].items():
        assert digest((REVISION/n).read_bytes())==h,n
else:
    CODE, SYMBOLS = assemble()
class Probe(fixture['Model']):
    def __init__(self, bases):
        super().__init__(*bases)
        if not ACTUAL:
            self.u.mem_write(self.b + ORIGIN, CODE)
        hooks = [(pc, 'omni_hid_capture', True) for pc in (0x22149c, 0x22193c, 0x221df0)]
        hooks += [(0x25f7e4, 'omni_raw_commit', True), (0x260164, 'omni_physical_snapshot', False),
                  (0x25fb78, 'gyro_poll', True)]
        for row in json.loads((HERE/'right-hooks.json').read_text()):
            pc = int(row['pc'], 16)
            assert fixture['flats']['main'][pc:pc+4].hex() == row['expected']
            hooks.append((pc, row['label'], row['link']))
        for pc, label, link in hooks:
            word=struct.pack('<I', (0x94000000 if link else 0x14000000) | (((SYMBOLS[label]-pc)//4)&0x03ffffff))
            if ACTUAL:
                assert bytes(self.u.mem_read(self.b+pc,4))==word,(hex(pc),label)
            else:
                self.u.mem_write(self.b+pc,word)
        self.u.ctl_flush_tb()
        for a in (0xb27140, 0xb27198, 0xb271a0):
            self.put(self.b+a, 'Q', self.b+struct.unpack_from('<Q',fixture['flats']['main'],a)[0])
        self.u.hook_add(UC_HOOK_CODE,self.imports)
    def imports(self, u, address, size, data):
        pc = address - self.b
        if pc not in (0x653c90, 0x653ce0, 0x653cf0):
            return
        a,b,n = [u.reg_read(reg) for reg in (R.UC_ARM64_REG_X0,R.UC_ARM64_REG_X1,R.UC_ARM64_REG_X2)]
        if pc == 0x653c90:
            u.mem_write(a,bytes(u.mem_read(b,n)))
        elif pc == 0x653ce0:
            u.mem_write(a,bytes([b&255])*n)
        # -32768 triggers a diagnostic import on the original HID normalizer;
        # this narrow return double is not a claim about production diagnostics.
        u.reg_write(R.UC_ARM64_REG_PC,u.reg_read(R.UC_ARM64_REG_LR))
    def run_helper(self,name):
        self.u.reg_write(R.UC_ARM64_REG_SP,self.stack)
        self.u.reg_write(R.UC_ARM64_REG_LR,self.stop)
        self.bounded(SYMBOLS[name],self.stop-self.b)
    def begin(self,failed=False):
        self.u.reg_write(R.UC_ARM64_REG_X0,0)
        self.u.reg_write(R.UC_ARM64_REG_SP,self.stack)
        self.u.reg_write(R.UC_ARM64_REG_LR,self.stop)
        # Use real gyro_poll through its BL 25F680. For normal frames NN IPC is
        # represented by the supplied samples; for a failed one the native
        # 25F680 initialization-failure return is run as well.
        if failed:
            self.put(self.b+0x11c7d58,'B',0)
            self.bounded(0x25fb78,SYMBOLS['proof_after_poll'])
            assert self.u.reg_read(R.UC_ARM64_REG_W0)==0
        else:
            self.bounded(0x25fb78,0x25f680)
    def process(self,left,right,style=0,route='right',miss_owner=False):
        self.begin()
        self.raw_native(left,style,right)
        nn = struct.unpack('<hh',self.u.mem_read(self.nnout+16,4))
        desc = struct.unpack('<ff',self.u.mem_read(self.desc+0x14,8))
        mid0 = struct.unpack('<bb',self.u.mem_read(self.mid+8,2))
        if miss_owner:
            self.put(self.slot,'Q',self.desc+0x100)
        tree, node = self.b+0x18a0000,self.b+0x18a0100
        self.u.mem_write(tree,bytes(512))
        if route in ('left','right_remapped'):
            self.put(tree+8,'Q',node)
            self.put(node+0x20,'Q',0x10)
            self.put(node+0x28,'Q',1)
        self.put(self.mid+0x14,'I',1)
        self.put(self.save+0xb,'B',2)
        self.put(self.g+0x5096,'B',128 if route=='suppressed_swap' else 0)
        self.put(self.g+0x5099,'B',128 if route=='right_remapped' else 0)
        self.put(self.b+0x124ed84,'B',int(route=='suppressed_input'))
        for n,v in ((0,tree),(19,self.mid),(20,self.b+0xb1ae10),(21,self.b+0xaff39c),
                    (24,-10),(25,10),(26,self.slot)):
            self.u.reg_write(getattr(R,f'UC_ARM64_REG_X{n}'),v&0xffffffffffffffff)
        self.bounded(0x260164,0x2607e0)
        mid1=tuple(struct.unpack('<bb',self.u.mem_read(self.mid+8,2)))
        self.u.reg_write(R.UC_ARM64_REG_X19,self.mid)
        if ACTUAL:
            self.u.reg_write(R.UC_ARM64_REG_X24,self.pad)
            self.u.reg_write(R.UC_ARM64_REG_X8,0)
            self.u.reg_write(R.UC_ARM64_REG_SP,self.stack)
            self.bounded(0x260a9c,public_call[0]+4)
        else:
            self.run_helper('r6_look_publish')
        current=self.read('r6_look_input_source')
        # Finish the actual native PAD copy (alternate bank is a distinct field).
        self.u.reg_write(R.UC_ARM64_REG_X19,self.mid)
        self.u.reg_write(R.UC_ARM64_REG_X24,self.pad)
        self.bounded(0x260c08,0x260c30)
        camera=self.read('r6_look_source')
        return dict(nn=nn,descriptor=desc,mid_before=mid0,mid_after=mid1,current=current,camera=camera)
    def read(self,name):
        self.u.reg_write(R.UC_ARM64_REG_X19,self.mid)
        self.u.reg_write(R.UC_ARM64_REG_X17,0xabcddcba)
        before=[self.u.reg_read(getattr(R,f'UC_ARM64_REG_Q{i}')) for i in range(32)]
        self.run_helper(name)
        assert self.u.reg_read(R.UC_ARM64_REG_X17)==0xabcddcba
        assert before==[self.u.reg_read(getattr(R,f'UC_ARM64_REG_Q{i}')) for i in range(32)]
        return tuple(struct.unpack('<i',struct.pack('<I',self.u.reg_read(reg)))[0] for reg in (R.UC_ARM64_REG_W0,R.UC_ARM64_REG_W1))
def canonical(pair):
    return tuple(int(max(-63,min(63,x))*32767/63) for x in pair)
def sat(pair):
    return tuple(max(-32767,min(32767,x)) for x in pair)

def reader_interleavings(m):
    """Interrupt a real R6 read with a failed poll or a full new input frame."""
    operations=('ldar w9, [x8]','ldar w11, [x10]','ldr x10, [x8, #0x20]',
                'ldp w11, w12, [x8, #0x2c]','ldrh w14, [x13]','dmb ishld',
                'ldar w0, [x8]','cmp w0, w9')
    lo=SYMBOLS['r6_look_normal'];hi=SYMBOLS['r6_look_alternate']
    points=[v for v in island_map['listing'] if v.get('file')=='right-source.S' and
            lo<=v['pc']<hi and v.get('source') in operations]
    assert [v['source'] for v in points]==list(operations)
    old,new=(23500,3200),(-4700,-30600)
    rows=[]
    for update in ('failed-poll','complete-fresh-frame'):
        for pos in points:
            m.put(m.b+0x11c7d68,'I',0)
            assert m.process((0,0),old)['camera']==old
            m.u.reg_write(R.UC_ARM64_REG_SP,m.stack);m.u.reg_write(R.UC_ARM64_REG_LR,m.stop)
            m.bounded(SYMBOLS['r6_look_source'],pos['pc'])
            registers=m.u.context_save()
            if update=='failed-poll':
                m.begin(failed=True)
            else:
                assert m.process((0,0),new)['camera']==new
            m.u.context_restore(registers);m.bounded(pos['pc'],m.stop-m.b)
            pair=tuple(struct.unpack('<i',struct.pack('<I',m.u.reg_read(reg)))[0] for reg in
                       (R.UC_ARM64_REG_W0,R.UC_ARM64_REG_W1))
            if pos['source']=='cmp w0, w9':
                assert pair==old  # completed final acquire before interruption
            elif pos['source']=='ldar w9, [x8]' and update=='complete-fresh-frame':
                assert pair==new
            else:
                assert pair==(0,0)
            rows.append(dict(base=hex(m.b),cut=pos['source'],interruption=update,returned=pair))
    return rows

def run():
    cases=[];interleavings=[]
    for bases in ((0x7100000000,0x7140000000,0x7120000000,0x7102800000),
                  (0x7203400000,0x7251200000,0x7237000000,0x7201000000)):
        m=Probe(bases)
        for style in (0,1,2):
            for right in [(32767,500),(30000,3000),(30000,12000),(20000,-4000),
                          (-30000,3000),(1300,-28000),(0,0),(-32768,511),(455,-32768)]:
                left=(-3750,24500)
                for route in ('right','left','right_remapped','suppressed_swap','suppressed_input'):
                    out=m.process(left,right,style,route)
                    wanted={'right':sat(right),'left':left,'right_remapped':sat(right),
                            'suppressed_swap':(0,0),'suppressed_input':(0,0)}[route]
                    assert out['current']==out['camera']==wanted, (style,right,route,out)
                    cases.append(dict(base=hex(m.b),style=style,raw=right,route=route,**out))
        # No match, changed native PAD, missing poll, null type, and alternate
        # field supply independent fallbacks without reviving a stale raw axis.
        out=m.process((0,0),(30000,819),miss_owner=True)
        assert out['current']==out['camera']==canonical(out['mid_after']),out
        m.process((0,0),(30000,819))
        m.u.mem_write(m.pad+8,struct.pack('<bb',-30,7))
        assert m.read('r6_look_source')==canonical((-30,7))
        m.begin(failed=True)
        assert m.read('r6_look_source')==(0,0)
        m.process((0,0),(23000,-17000))
        m.put(m.b+0xb27160,'Q',0)
        m.run_helper('r6_look_publish')
        assert m.read('r6_look_source')==canonical(struct.unpack('<bb',m.u.mem_read(m.pad+8,2)))
        m.put(m.b+0xb27160,'Q',m.b+0xaff39c)
        m.put(m.b+0x11c7d68,'I',1)
        m.u.mem_write(m.mid+0x26c,struct.pack('<bb',-12,50))
        m.u.mem_write(m.pad+0xc0,struct.pack('<bb',49,-10))
        assert m.read('r6_look_source')==canonical((49,-10))
        assert m.read('r6_look_input_source')==canonical((-12,50))
        if ACTUAL:
            interleavings.extend(reader_interleavings(m))
    report=dict(passed=True,cases=len(cases),native_rows=cases,source_sha256={n:digest((HERE/n).read_bytes()) for n in SOURCES},
                actual_r5_patch_sha256=fixture['hashes'],tested_helpers_sha256=digest(CODE),
                limits=['R5 IPS plus private candidate code, not an R6 release.','NN IPC, libc memcpy/memset, log and math imports are boundary doubles. No live controller, GPU, or hardware scheduler.','The producer/reader generations assume the original input producer is single-threaded.','Mode 1 uses the native alternative field, not a proven physical stick alias.'])
    if ACTUAL:
        report.pop('actual_r5_patch_sha256')
        report.pop('tested_helpers_sha256')
        report['actual_package']={'manifest_sha256':fixture['mh'],'patch_sha256':fixture['hashes'],
            'islands_sha256':digest(island_bytes),'source_sha256':fixture['manifest']['assembly_sha256']}
        report['script_sha256']=digest(Path(__file__).read_bytes())
        report['fixture_sha256']=digest(source_file.read_bytes())
        report['reader_interleavings']=interleavings
        report['limits'][0]='All four actual R6 IPS loaded and exact installed original hook words checked; no candidate helper instructions injected.'
    result='native-right-actual-results.json' if ACTUAL else 'native-right-results.json'
    (HERE/result).write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('PASS',len(cases),'native raw/route replays, plus five fallback families per ASLR')

if __name__=='__main__':
    run()
