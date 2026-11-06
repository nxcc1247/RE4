"""Physical Y/R mapping and original KEY_A request versus real camera transitions."""
from pathlib import Path
import hashlib
import importlib.util
import json
import math
import struct
import sys
import types

HERE=Path(__file__).resolve().parent
R6=HERE.parent
R3=R6.parent/'crm-p3-r3'
sys.path.insert(0,str(R6.parent/'pydeps'))
from keystone import Ks,KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN
from unicorn import arm64_const as R
IDLE=('none',0)
Y=(3,0x400)
DEF=R3/'reload-r3-keymaps.py'
path=R6/'transition-r6-actual-test.py'
spec=importlib.util.spec_from_file_location('y_camera_native',path)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
ACTUAL='--actual' in sys.argv
COMPARE_R5=ACTUAL or '--candidate-against-r5' in sys.argv
if COMPARE_R5:
    old_path=R6.parent/'crm-p3-r5/camera-r5-transition-actual-test.py'
    previous=types.ModuleType('y_original_r5_camera')
    previous.__file__=str(old_path)
    # The historical fixture asserts the exact tested manifest. The frozen R5
    # release added verification metadata only; compare both module lists first.
    before=(old_path.parent/'tested-build-manifest.json').read_bytes()
    frozen=(Path(r'D:\RE4\mods\crm-p3-r5')/'manifest.json').read_bytes()
    assert hashlib.sha256(frozen).hexdigest()=='9ac541bb765070344140bcbf96d6fed3fcd52cf5546e106f423130863c28b4fb'
    assert json.loads(before)['modules']==json.loads(frozen)['modules']
    old_source=old_path.read_text(encoding='utf-8')
    init="MB=(B/'manifest.json').read_bytes()"
    assert old_source.count(init)==1
    old_source=old_source.replace(init,"MB=(O/'tested-build-manifest.json').read_bytes()")
    exec(compile(old_source,str(old_path),'exec'),previous.__dict__)
    candidate_text=(HERE/'camera-y-classifier.S').read_text(encoding='utf-8')
    actual_text=(R6/'camera-transition-wrappers.S').read_text(encoding='utf-8')
    # The integration is free to relocate hard-mask literals and to support
    # other gun tables. Match the reviewed Y/action decision itself; replays
    # below still load and exercise the complete released camera machine code.
    def y_code(source):
        branch=source.split('// Native KEY_A/Y sets',1)[1].partition(chr(10))[2].split('camera_r5_class_aim:',1)[0]
        return [line.split('//')[0].strip() for line in branch.splitlines() if line.split('//')[0].strip()]
    if ACTUAL and __name__!='y_button_support':assert y_code(candidate_text)==y_code(actual_text)
defs=R6/'input-r6-actual-test.py'
f={'__file__':str(defs),'__name__':'y_input_fixture'}
exec(compile(defs.read_text(encoding='utf-8').split('\ndef wrap(')[0],str(defs),'exec'),f)
SHA=lambda b:hashlib.sha256(b).hexdigest()
ks=Ks(KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN)
BASE=0x1900000
def body(source):
    fn=source[source.index('camera_r5_classify:'):source.index('// INPUT call')]
    constants=[l for l in source.splitlines() if l.startswith(('camera_r5_hard0:','camera_r5_hard1:'))]
    lines=[l.split('//',1)[0] for l in [*fn.splitlines(),*constants]]
    return bytes(ks.asm('\n'.join(lines),addr=BASE)[0])
def button_maps(bits=(3,7,9)):
    model=f['Model'](0x7100000000,0x7140000000,0x7120000000,0x7102800000)
    native={'__file__':str(DEF)}
    exec(compile(DEF.read_text(encoding='utf-8').split("\n(O/'reload-r3-keymaps.json')")[0],str(DEF),'exec'),native)
    maps=native['maps']
    output=[]
    for style in range(3):
        for index in bits:
            model.u.mem_write(model.nnctx,bytes(512));model.u.mem_write(model.nnstate,bytes(64));model.u.mem_write(model.nnout,bytes(64))
            model.put(model.nnstate+8,'Q',1<<index);model.put(model.nnstate+0x20,'I',0x15 if style==2 else 1)
            model.u.reg_write(R.UC_ARM64_REG_SP,model.stack);model.u.reg_write(R.UC_ARM64_REG_LR,model.stop)
            for i,val in enumerate((model.nnctx,model.nnout,model.nnstate,0)):
                model.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),val)
            model.bounded((0x221040,0x2214e0,0x221980)[style],model.stop-model.b)
            compat=model.get(model.nnout+8,'H')
            model.u.reg_write(R.UC_ARM64_REG_X20,model.nnout+8);model.bounded(0x25fc8c,0x25fd30)
            raw=model.u.reg_read(R.UC_ARM64_REG_W22)&65535
            # Additional native analogue shoulder bytes: the base compatibility
            # word alone does not contain ZR. Replay its actual threshold gates.
            model.u.reg_write(R.UC_ARM64_REG_W8,raw)
            model.u.reg_write(R.UC_ARM64_REG_X19,model.mid)
            model.put(model.mid+0x14,'I',raw);model.bounded(0x260110,0x26014c)
            raw=model.get(model.mid+0x14,'I')
            for layout,table in maps.items():
                nodes=model.b+0x18b0000
                obj=nodes-0x100
                model.u.mem_write(obj,bytes(0x2800))
                ordered=sorted(table,key=lambda item:item['key'])
                def build(lo,hi):
                    if lo>=hi:return 0
                    k=(lo+hi)//2;p=nodes+k*0x40;entry=ordered[k]
                    model.put(p,'Q',build(lo,k));model.put(p+8,'Q',build(k+1,hi))
                    model.put(p+0x20,'Q',entry['key']);model.put(p+0x28,'Q',entry['value']);return p
                model.put(obj+8,'Q',build(0,len(table)))
                model.u.reg_write(R.UC_ARM64_REG_X0,obj);model.u.reg_write(R.UC_ARM64_REG_X19,model.mid)
                model.u.reg_write(R.UC_ARM64_REG_X24,model.pad);model.put(model.pad+0x18,'Q',0)
                model.bounded(0x2608f8,0x26096c)
                actions=model.get(model.pad+0x18,'Q')
                selected=[row for row in table if row['value']&raw]
                assert actions==sum(row['key'] for row in selected)
                if index==3:assert raw==0x400 and actions==((1<<7)|(1<<10)|(1<<16)|(1<<19)|(1<<31))
                if index==7:assert raw==0x20
                if index==5:assert raw==0x4000 and actions==0
                output.append(dict(style=style,nn_bit=index,compat=hex(compat),middle=hex(raw),layout=layout,
                                   actions=actions,names=[row['key_name'] for row in selected]))
    return output

class PlayerCheck:
    def __init__(self,candidate=False,**kw):
        self.key_state=0;self.previous=0;self.native_flags=[];self.inject_y=False
        super().__init__(**kw)
        self.put(self.b+0xb25e88,'Q',self.b+0x124f009)
        if candidate and not ACTUAL:
            source=(HERE/'camera-y-classifier.S').read_text(encoding='utf-8')
            self.u.mem_write(self.b+BASE,body(source))
            pc=m.S['camera_r5_classify']
            self.u.mem_write(self.b+pc,struct.pack('<I',0x14000000|(((BASE-pc)//4)&0x03ffffff)))
            self.u.ctl_flush_tb()
    def memory_write(self,u,access,address,size,value,data):
        # Additional real-function entry points in this suite write the ordinary
        # PAD edge flags and global action-request word themselves.
        if getattr(self,'y_processing',False):
            if (self.pad<=address and address+size<=self.pad+0x40 or
                self.g+0x5090<=address and address+size<=self.g+0x5094 or
                self.b+0x124f009<=address and address+size<=self.b+0x124f00a):
                return
        return super().memory_write(u,access,address,size,value,data)
    def input(self,*a,**kw):
        if not self.inject_y:return super().input(*a,**kw)
        kw['held']=kw.get('held',0)|self.key_state
        res=super().input(*a,**kw)
        held=self.get(self.pad+0x18,'Q')
        self.u.reg_write(R.UC_ARM64_REG_X8,held);self.u.reg_write(R.UC_ARM64_REG_X9,self.previous)
        self.u.reg_write(R.UC_ARM64_REG_X24,self.pad)
        self.y_processing=True
        self.execute(0x260aa0,0x260ad0)
        self.previous=held
        pressed=self.get(self.pad+0x20,'Q')
        self.seed_registers(); self.u.reg_write(R.UC_ARM64_REG_X0,self.p)
        stop=self.b+0x1c1fff0;self.u.reg_write(R.UC_ARM64_REG_LR,stop)
        self.execute(0x317710,stop-self.b)
        self.y_processing=False
        self.native_flags.append((pressed,self.get(self.g+0x5090,'I')))
        return res
class Camera(PlayerCheck,m.Actual):
    pass
if COMPARE_R5:
    class PreviousCamera(PlayerCheck,previous.Actual):
        pass

def overview(s,row):
    return dict(yaw=row['yaw'],pitch=row['pitch'],eye=row['eye'],target=row['target'],
                action=s.get(s.transition+0x24,'I'),pinned=s.get(s.state+4,'I'))
def replay(keys,patch,planes=(),base=0x7100000000,rtld=0x7000000000,reset_guard=0):
    variant=PreviousCamera if COMPARE_R5 and not patch else Camera
    s=variant(candidate=patch,planes=planes,base=base,rtld_base=rtld)
    m.n.warm(s)
    rows=[overview(s,s.frame())]
    s.put(base+0x124f009,'B',reset_guard);s.inject_y=True
    for key in keys:
        s.key_state=key
        rows.append(overview(s,s.frame()))
    return s,rows
def diff(a,b):
    return {'yaw_deg':abs(math.degrees(math.remainder(a['yaw']-b['yaw'],2*math.pi))),
            'pitch_deg':abs(math.degrees(a['pitch']-b['pitch'])),
            'eye_distance':math.dist(a['eye'],b['eye']),'target_distance':math.dist(a['target'],b['target'])}
def run():
    maps=button_maps();y=next(r['actions'] for r in maps if r['nn_bit']==3)
    results=[];resets=[];knife=[]
    for base,rtld in ((0x7100000000,0x7000000000),(0x100000000,0x180000000)):
        k=Camera(True,base=base,rtld_base=rtld)
        k.put(k.p+0x114,'I',0x01010b00);k.put(k.p+0x938,'Q',k.save+0x800);k.put(k.save+0x84e,'b',0)
        k.put(k.save+3,'B',0);k.put(k.g+0x503c,'B',0);k.put(k.ctrl+0x54,'B',0xa)
        for marked in (False,True):
            k.put(k.g+0x5090,'I',0x60004000 if marked else 0)
            k.put(k.pad+0x18,'Q',(1<<11)|(y if marked else 0))
            assert k.classify(False)==2
            k.put(k.p+0x116,'B',3)
            assert k.classify(False)==1
            k.put(k.p+0x116,'B',1)
            knife.append({'base':hex(base),'Y':marked,'held_native_knife':2,'native_lower':1})
        for name,planes in [('open',()),('wall',(((0,0,1),-300),))]:
            for guard in (0,1):
                keys=[y,y,0,y,0]
                native,old=replay(keys,False,planes,base,rtld,guard)
                fixed,new=replay(keys,True,planes,base,rtld,guard)
                noop,control=replay([0]*len(keys),True,planes,base,rtld,guard)
                old_control=replay([0]*len(keys),False,planes,base,rtld,guard)[1] if COMPARE_R5 else control
                errs=[diff(a,b) for a,b in zip(old,old_control)]
                now=[diff(a,b) for a,b in zip(new,control)]
                assert native.native_flags==fixed.native_flags
                assert native.native_flags[0][0]&y==y and native.native_flags[1][0]&y==0
                assert any(f[1]&0x4000 for f in native.native_flags)
                assert max(e['yaw_deg'] for e in now)<0.001 and max(e['pitch_deg'] for e in now)<0.001
                assert all(row['pinned']==1 and row['action']==0 for row in new)
                assert any(row['action']==1 and row['pinned']==0 for row in old),old
                results.append(dict(base=hex(base),scene=name,native_reset_guard=guard,native_flags=native.native_flags,old=old,new=new,
                                    original_error_vs_no_press=errs,fixed_error_vs_no_press=now))
            for action in ('interaction','menu','item','vault','aim'):
                cam=Camera(True,planes=planes,base=base,rtld_base=rtld);before=m.n.warm(cam)
                if action=='aim':
                    control_cam=Camera(True,planes=planes,base=base,rtld_base=rtld)
                    m.n.warm(control_cam);control_cam.inject_y=True
                    normal_aim=control_cam.frame(action='aim')
                    control_cam.frame(action='lower');expected=control_cam.frame()
                    cam.inject_y=True;cam.key_state=y
                    during=cam.frame(action='aim')
                    assert cam.get(cam.pad+0x18,'Q') & (y|16)==y|16
                    assert cam.get(cam.transition+0x24,'I')==2
                    hold_difference=diff(during,normal_aim)
                    assert hold_difference['yaw_deg']<.001 and hold_difference['pitch_deg']<.001
                    cam.key_state=0;cam.frame(action='lower')
                else:
                    for _ in range(3):cam.frame(action=action)
                    if action=='vault':cam.put(cam.p+0x114,'I',0)
                    for off in (0x1a8,0x5090,0x5094):cam.put(cam.g+off,'I',0)
                    cam.reset()
                    expected=before
                after=cam.frame()
                err=diff(after,expected)
                assert err['yaw_deg']<.001 and err['pitch_deg']<.001,(action,err)
                assert cam.get(cam.state+4,'I')==1
                resets.append(dict(base=hex(base),scene=name,action=action,return_error=err))
    out={'passed':True,'source_r6_manifest':m.SHA(m.MB),'source_r6_patch_sha256':{k:m.SHA(v) for k,v in m.PATCH.items()},
         'candidate_sha256':SHA((HERE/'camera-y-classifier.S').read_bytes()),'runner_sha256':SHA(Path(__file__).read_bytes()),
         'physical_maps':maps,'cases':results,'real_reset_or_aim':resets,'knife_classification':knife,'limits':['Shows isolated ordinary-Y interaction request, not every possible real room or weapon effect.','Default map initialization uses native instructions except std::map node insertion. Camera fixture uses analytic geometry and native import boundaries.']}
    if ACTUAL:
        out['actual_package']={'manifest_sha256':m.SHA(m.MB),'patch_sha256':{k:m.SHA(v) for k,v in m.PATCH.items()},'islands_sha256':m.SHA(m.IB),'source_sha256':m.MAN['assembly_sha256']}
        out['script_sha256']=out['runner_sha256']
        out['reference_r5_manifest_sha256']=previous.SHA(previous.MB)
        out['reference_r5_frozen_manifest_sha256']=SHA(frozen)
        out['limits'].append('Both R5 reference and R6 behavior execute the real four-module IPS; no candidate helper instructions are injected into either.')
    (HERE/('y-camera-actual-results.json' if ACTUAL else 'y-camera-results.json')).write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
    print('PASS',len(results),'native camera series;',len(maps),'physical Y/R/ZR mapping rows.')
    print('Max yaw delta vs no press',max(e['yaw_deg'] for x in results for e in x['original_error_vs_no_press']),
          max(e['yaw_deg'] for x in results for e in x['fixed_error_vs_no_press']))
if __name__=='__main__':run()
