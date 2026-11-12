"""Exercise the actual native inventory mapping, HID commit, HUD OT and GPU commands."""
from pathlib import Path
import hashlib
import importlib.util
import json
import math
import struct
import sys

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
R7=HERE.parent
R6=R7.parent/'crm-p3-r6'
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module);return module
actual='--actual' in sys.argv
args=list(sys.argv)
sys.argv[:]=[x for x in sys.argv if x!='--actual']
old=load('r6_known_hud',R6/'preview-review/preview-r6-candidate-test.py')
sys.argv[:]=args
base=load('released_r6',R6/'release-loader.py')
current=load('released_r7',R7/'release-loader.py') if actual else base
from keystone import Ks,KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN
from unicorn.arm64_const import *
pack=old.pack
sha=old.sha
OLD=json.loads((R6/'r4-islands.json').read_text())['symbols']
FILES=[HERE/'reticle-r7-main.S',HERE/'preview-r7-main.S']
ROOT=0x2580000
combined='\n'.join(f.read_text(encoding='utf-8') for f in FILES)
lines=[s.partition('//')[0].strip() for s in combined.splitlines()]
loc={};address=ROOT
for line in lines:
    if ':' in line:
        label,line=line.split(':',1);loc[label]=address;line=line.strip()
    if line:address+=4
if actual:
    symbols=json.loads((R7/'r4-islands.json').read_text())['symbols']
else:
    symbols=loc
    prefix='\n'.join(f'.equ {k},{OLD[k]:#x}' for k in ('crm_gate','right_camera_vector'))
    encoded=bytes(Ks(KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN).asm(prefix+'\n'+'\n'.join(lines),addr=ROOT)[0])
    assert len(encoded)==address-ROOT
assets=json.loads((R6/'weapons-review/preview-support/weapon-beam-results.json').read_text())['runs']
old.use_actual=True
old.release=base


class Test(old.Preview):
    def __init__(self,version='r7',name='wep01',model=0):
        old.release=base if version=='r6' else current
        self.version=version
        super().__init__()
        self.version=version;self.trace=[];self.use_render=False;self.floor=lambda x,z:0.
        self.syms=OLD if version=='r6' else symbols
        if version=='r7' and not actual:
            self.w(ROOT,encoded)
            off=0x21d278
            self.w(off,pack('I',0x94000000|(((loc['reticle_camera_tail']-off)//4)&0x3ffffff)))
        self.u.ctl_flush_tb()
        if name!='wep04':
            self.trial=next(r for r in assets if r['weapon']==name and r['model']==model and r['dt']==1. and r['first'])
            self.equip_extra(self.trial)
        self.w(0xb2c740,bytes(0xc0))
        self.w(0xb2cc00,bytes(0x100))
        self.epoch=100
        self._watch={self.syms[n]:n for n in ('preview_r6_update','reticle_draw','reticle_update')
                     if n in self.syms}
        if version=='r7':self._watch.update({self.syms[n]:n for n in ('preview_r7_hint','reticle_packet_draw')})
        self._watch.update({0x4f4790:'enqueue',0x4f4900:'execute',0x4babe0:'GPU quad',0x1d1980:'native ray',0x25f7e4:'HID commit'})
    def hook(self,u,pc,size,data):
        if getattr(self,'_watch',None) and pc in self._watch:self.trace.append(self._watch[pc])
        if self.version=='r7' and actual:
            assert not ROOT<=pc<ROOT+0x10000,('unreleased candidate executed',hex(pc))
        if pc==0x8770 and u.reg_read(UC_ARM64_REG_LR)==0x830c:
            pts=[u.reg_read(UC_ARM64_REG_X0+i) for i in (1,2,3)]
            high=struct.unpack('<3f',self.r(pts[0],12));low=struct.unpack('<3f',self.r(pts[1],12))
            y=self.floor(high[0],high[2])
            if y is not None and low[1]<=y<=high[1]:
                self.w(pts[2],pack('3f',high[0],y,high[2]));self.ret(1)
            else:self.ret(0)
            return
        return old.hud.Fixture.hook(self,u,pc,size,data)
    def physical(self,owner=0x11c79f0):
        # Run the real FullKey capture and the real default-selection words.
        # Only the typed physical packet / original stack destination are inputs.
        assert self.val(0xb27150,'Q')==0x11c79f0
        dst=0x2458000
        state=0x2459000;self.w(state,bytes(64))
        self.u.reg_write(UC_ARM64_REG_X20,dst);self.u.reg_write(UC_ARM64_REG_X22,state)
        self.u.reg_write(UC_ARM64_REG_SP,self.stack)
        self.u.emu_start(0x22149c,0x2214a0,count=300)
        assert self.val(0xb2cc00,'Q')==dst
        if owner==0x11c79f0:
            self.u.reg_write(UC_ARM64_REG_X0,0xf00)
            self.u.emu_start(0x25fb74,0x25fb78,count=4)
            self.u.emu_start(0x25f6a0,0x25f6a4,count=4)
            self.u.emu_start(0x25f73c,0x25f74c,count=6)
            assert self.u.reg_read(UC_ARM64_REG_X19)==owner
        self.u.reg_write(UC_ARM64_REG_X19,owner);self.u.reg_write(UC_ARM64_REG_X20,dst+8)
        self.u.reg_write(UC_ARM64_REG_SP,self.stack)
        self.u.emu_start(0x25f7e4,0x25f7e8,count=300)
        assert self.val(0xb2cc10,'Q')==owner,('actual published owner',hex(self.val(0xb2cc10,'Q')))
    def presented(self,multiple=1,hard_reset=False):
        self.epoch+=multiple;self.w(0xb2ccc0,pack('I',self.epoch))
        if getattr(self,'manual_mid',None):
            self.u.reg_write(UC_ARM64_REG_X19,self.manual_mid)
            self.u.reg_write(UC_ARM64_REG_SP,self.stack)
            self.u.reg_write(UC_ARM64_REG_LR,self.stop)
            self.u.emu_start(self.syms.get('r6_look_publish',OLD['r6_look_publish']),self.stop,count=1200)
        self.trace=[];self.queries=[]
        if hard_reset:
            self.prim=0x2140000
            self.w(self.g+0x4f60,pack('Q',self.prim))
            self.call(0x4f2070);self.call(0x4f4270)
        else:self.reset_buffers()
        blocks=[(self.p,0xa00),(self.weapon,0x500),(self.bone,0x1f0),(0xb2cc00,0x40)]
        before=[self.r(a,n) for a,n in blocks]
        if hard_reset:
            self.camera_control_stubs=True
            saved=self.stop;self.stop=0x21d27c
            self.call(0x21d278);self.stop=saved
        else:self.call(self.syms['reticle_update'])
        assert before==[self.r(a,n) for a,n in blocks]
        node=self.val(self.ot+13*32+0x10,'Q')
        if not node:return None
        data,callback=struct.unpack('<2Q',self.r(node,16))
        n=self.val(data+0xc0,'I') if self.version=='r7' else 1
        assert callback==(self.syms['reticle_packet_draw'] if self.version=='r7' else 0x4babe0)
        assert n in (1,2,3)
        quads=[]
        for i in range(n):
            q=data+i*64
            points=[struct.unpack('<3f',self.r(q+12*k,12)) for k in range(4)]
            pixels=[self.project(p)[1][:2] for p in points]
            sx,sy=zip(*pixels)
            quads.append(dict(color=self.r(q+0x30,4).hex(),center=[sum(p[k] for p in points)/4 for k in range(3)],
                              image_size=[max(sx)-min(sx),max(sy)-min(sy)]))
        begin=self.val(self.gpu+0x600008,'Q');count=self.call(0x4f4900,13);end=self.val(self.gpu+0x600008,'Q')
        assert count==1 and self.trace.count('GPU quad')==n
        colors=[];vertices=[];begins=[];depth=[];off=begin
        while off<end:
            pc=self.val(self.gpu+off,'Q');z=self.val(self.gpu+off+8,'H');assert 0<z<4096
            if pc==0x250c10:vertices.append(struct.unpack('<3f',self.r(self.gpu+off+16,12)))
            if pc==0x24fde0:colors.append(self.r(self.gpu+off+16,4).hex())
            if pc==0x24fd10:begins.append(struct.unpack('<IIH',self.r(self.gpu+off+16,10)))
            if pc==0x251fd0:depth.append((self.val(self.gpu+off+16,'B'),self.val(self.gpu+off+20,'I'),self.val(self.gpu+off+24,'B')))
            off+=z
        assert len(vertices)==4*n and off==end,(n,len(vertices),colors)
        assert colors==[bytes.fromhex(q['color'])[::-1].hex() for q in quads for _ in range(4)]
        assert begins==[(0x98,0,4)]*n and depth==[(0,3,0)]*n
        point=quads[0]['center']
        return dict(mode=('R6' if n==1 else 'exact' if n==2 else 'direction'),point=point,
                    pixel=self.project(point)[1][:2],quads=quads,vertices=len(vertices),colors=colors)


def stable(f,**kw):
    for _ in range(3):out=f.presented(**kw)
    return out


def run():
    rows={}
    for version in ('r6','r7'):
        for name in ('wep01','wep11'):
            f=Test(version,name);f.physical()
            r=stable(f)
            assert bool(r)==(version=='r7'),(version,name,r)
            rows[version+' default actual descriptor '+name]=r
        f=Test(version);f.physical(0x11c79e0)
        assert stable(f)
    f=Test();f.physical()
    item=f.call(0x2939b0,0x21);model=f.call(0x296e10,0x21)
    assert (item,model)==(1,0)
    rows['Punisher item from native map']=[item,model]
    h=stable(f);assert h['mode']=='exact'
    assert h['quads'][0]['image_size'][0]>3.7 and h['quads'][1]['image_size'][0]>2.45
    assert h['colors'][:4]==['222222ff']*4 and h['quads'][1]['color']=='ffffffff'
    assert h['colors'].count('ffffffff')==4
    for label,fn in [
        ('sampled gyro while unheld',lambda f:f.w(0xb2c780,pack('2f',0.001,-.002))),
        ('moving gyro while unheld',lambda f:f.w(0xb2c780,pack('2f',0.02,-.03))),
        ('game frame step .75',lambda f:f.w(f.g+0xa4,pack('f',.75))),
        ('auto-aim is enabled',lambda f:f.w(f.save+3,b'\x20')),
        ('alternate native selector',lambda f:f.w(0x11c7d68,pack('I',1))),
        ('free walk uses Punisher',lambda f:f.w(f.p+0x114,pack('I',0x100))),
        ('non-default valid body scale',lambda f:f.w(f.p+0xbc,pack('f',1.02))),
    ]:
        f=Test();f.physical();fn(f);mark=stable(f)
        assert mark,label
        if label=='sampled gyro while unheld':assert mark['mode']=='exact'
        if label in ('game frame step .75','moving gyro while unheld'):assert mark['mode']=='direction'
        rows[label]=mark
    f=Test();f.physical();f.w(0xb2cc50,pack('I',16));mark=stable(f);assert mark['mode']=='direction'
    rows['real camera transition flag differs from input owner']=mark
    f=Test();f.physical();pad=f.val(0xb25da8,'Q');f.w(pad+8,bytes((50,4)))
    f.manual_mid=0x2458800;f.w(f.manual_mid+8,bytes((50,4)))
    mark=stable(f);assert mark['mode']=='direction';rows['live manual camera stick']=mark
    f=Test();f.physical();mark=stable(f,multiple=2);assert mark['mode']=='direction';rows['two genuine HID polls per game update']=mark
    for name,z in [('merchant counter too close',460.),('no intersecting surface',None)]:
        f=Test();f.physical();f.wall=z;mark=stable(f)
        assert mark and mark['mode']=='direction',name
        assert math.dist(mark['pixel'],(256,224))>1
        rows[name]=mark
    f=Test();f.physical();f.w(f.p+9,b'\0');node=f.arm
    for i in range(1,11):
        nxt=0x2660000+i*0x800
        f.w(node+0x108,pack('Q',nxt));node=nxt
    f.w(f.bone+0x78,pack('Q',node));mark=stable(f)
    assert mark and mark['mode']=='direction';rows['linked gun-hand rig']=mark
    for name in ('wep05','wep06','wep07'):
        f=Test(name=name);f.physical();mark=stable(f);assert mark,(name,mark);rows[name+' current profile']=mark
    for key in (16,64,2048):
        f=Test();f.physical();f.w(0x124ec50,pack('Q',key))
        assert stable(f) is None;rows['hidden key '+str(key)]=True
    f=Test();f.physical();f.w(f.g+0x1a8,pack('I',1<<31));assert stable(f) is None;rows['menu hidden']=True
    f=Test();f.physical();f.w(f.g+0x5034,b'\xff');assert stable(f) is None;rows['unknown weapon hidden']=True
    f=Test(name='wep11');f.physical();before=stable(f)
    gun=next(v for v in assets if v['weapon']=='wep01' and v['model']==0 and v['dt']==1 and v['first'])
    f.w(f.g+0x5034,b'\x01');assert f.presented() is None
    f.equip_extra(gun);after=f.presented()
    assert before and after and math.dist(before['point'],after['point'])>30
    rows['inventory switch TMP to Punisher with mismatched intermediate model']=[before['point'],after['point']]
    for name in ('wep01','wep11'):
        direct=[]
        for trial in (r for r in assets if r['weapon']==name and r['first'] and r['dt'] in (.5,1.,.625,.75)):
            f=Test(name=name,model=trial['model'])
            f.wall=trial['floor_wall'];f.w(f.g+0xa4,pack('f',trial['dt']))
            pos=trial['pos'];yaw=trial['yaw'];si,co=math.sin(yaw),math.cos(yaw)
            f.w(f.p+0xa4,pack('3f',*pos))
            f.w(f.p+0x18,pack('12f',*old.geometry.body_matrix(yaw+1.2,pos)))
            f.camera(eye=(pos[0]-si*2400,pos[1]+1750,pos[2]-co*2400),yaw=math.pi-yaw,pitch=-.08)
            f.physical();mark=stable(f);assert mark,(trial['weapon'],trial['dt'])
            err=math.dist(mark['pixel'],f.project(trial['first']['point'])[1][:2])
            assert err<(.10 if name=='wep01' else 1.50),(trial['dt'],trial['wall'] if 'wall'in trial else None,err)
            direct.append(dict(model=trial['model'],dt=trial['dt'],mode=mark['mode'],error_pixel=err))
        rows['true original registered '+name+' first beam']=direct
    f=Test();f.physical();old.equipped.enemy(f,-165.); mark=stable(f)
    assert mark and mark['mode']=='direction'
    rows['current NPC/actor contact before nine samples']=mark
    first=mark['point'];f.mat(0x2052000+0x18,(-165.,1440.,2200.));mark=f.presented()
    assert mark and mark['mode']=='direction' and math.dist(first,mark['point'])>10
    rows['actor contact moved']=mark
    f=Test();f.physical();f.wall=None;original=stable(f)
    f.camera(eye=(-1350,1800,-1800),yaw=math.pi-.45,pitch=-.05);turned=f.presented()
    assert original and turned and math.dist(original['point'],turned['point'])>20
    rows['no-surface ring follows new camera heading']=[original['point'],turned['point']]
    f=Test();f.physical()
    view=0x1272fa0;f.w(view+8,pack('Q',f.g+0xa8));f.w(0x124ed40,pack('f',100));f.w(0x124ed44,pack('f',100000))
    f.call(0x4f50c0,view,fp=(50,16/9,100,100000))
    triple=[]
    for _ in range(6):
        mark=f.presented(hard_reset=True);assert mark;triple.append((f.val(0x1272ce4,'I'),mark['mode'],mark['vertices']))
    assert [x[0] for x in triple]==[1,2,0,1,2,0];rows['triple-buffered native frame hook']=triple
    current.assert_unchanged();base.assert_unchanged()
    out=dict(passed=True,actual_ips=actual,hardware_verified=False,r6_actual_package=base.meta,
             r7_actual_package=current.meta if actual else None,
             sources={p.name:sha(p.read_bytes()) for p in FILES},script_sha256=sha(Path(__file__).read_bytes()),
             source_evidence={'25FB74':'real mov x0,xzr before poll','25F6A0':'saves x0 as descriptor owner',
                              '25F73C..25F748':'default GOT[B27150] points to 11C79F0, whose bit 4 is set',
                              '22149C / 25F7E4':'FullKey HID capture and real R6 descriptor commit publish 11C79F0 to B2CC10',
                              'B2CC40 + 10':'actual camera transition.flags at B2CC50',
                              '2939B0 / 296E10':'native inventory ID 0x21 selects weapon 1, model 0; original registration/constructor identifies FN57'},
             cases=rows,limits=['A GPU command stream is decoded and projected off-device. Real Switch visibility and contrast require hardware confirmation.',
                                 'A direction marker describes the first-beam ray at current contact or camera focus distance and never promises a hit.'])
    if actual:
        out['actual_package']=current.meta
        out['source_sha256']=current.manifest['assembly_sha256']
        out['island_map_sha256']=sha((R7/'r4-islands.json').read_bytes())
    (HERE/('hud-r7-actual-results.json' if actual else 'hud-r7-candidate-results.json')).write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
    print('PASS',len(rows),'actual',actual)
if __name__=='__main__':run()
