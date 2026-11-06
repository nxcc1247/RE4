"""Genuine input-edge producer -> native raise & control -> actual gun, laser and collision.

Default is an isolated candidate over the four R7 executables. --actual loads
the produced R8 IPS and requires the R8 hooks to execute without candidates.
Physical action input, simple geometry, renderer/effect queues are the fixture
boundaries. The gun's own original FCV, skeleton, ready, marker, casts and
later input/weapon states execute. No previous white-dot code is exercised.
"""
from pathlib import Path
import importlib.util,hashlib,json,math,struct,sys
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
R8=HERE.parent;R7=R8.parent/'crm-p3-r7';R6=R8.parent/'crm-p3-r6'
actual='--actual' in sys.argv
def load(name,path):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
probe=load('aim_model_probe',HERE/'first-pitch-probe.py')
beam=probe.beam; reg=beam.reg;pack=beam.pack
from unicorn.arm64_const import *
import sys
sys.path.insert(0,str(R7))
asm=load('build_r8_aim_source',R7/'asm_util.py')
integrate=load('aim_source_changes',HERE/'integrate-aim.py')
base=load('r7_reference_files',R7/'release-loader.py')
rel=load('r8_published_files',R8/'release-loader.py') if actual else base
source=HERE/'aim-r8-main.S'
sha=lambda b:hashlib.sha256(b).hexdigest()
def provenance(path):
    if actual:
        assert source.read_bytes()==(R8/source.name).read_bytes(),'candidate source is newer than the package assembly'
    return dict(passed=True,actual_ips=actual,actual_package=rel.meta if actual else None,
                code_sha256=sha(source.read_bytes()),script_sha256=sha(Path(path).read_bytes()),
                island_map_sha256=sha((R8/'r4-islands.json').read_bytes()) if actual else None)
ORIGIN=0x2580000;SUBBASE=0x6000000;SDKBASE=0x4000000;RTBASE=0x8000000
if actual:
    syms=json.loads((R8/'r4-islands.json').read_text())['symbols']
    subs=rel.symbols['subsdk0'];code=sub=None
else:
    code,syms=asm.assemble([source.read_text(encoding='utf-8')],ORIGIN)
    old=json.loads((R7/'r4-islands.json').read_text())['symbols']
    aliases=dict(r7_reentry_offset=old['r7_reentry_heading'],r6_reload_ref_delta=old['r6_reload_ref'],
                 r6_weapon_intent_delta=old['r6_weapon_intent'],
                 layer_rtld_delta=base.symbols['rtld']['anim_r3_layer']-(base.origins['rtld']+4),
                 moving_sdk_delta=base.symbols['sdk']['moving_aim_sdk']-base.origins['sdk'],
                 main_r8_aim_capture=syms['r8_aim_capture'],main_r8_aim_tick=syms['r8_aim_tick'])
    # Keep other R7 SUB behavior at its native address, and link it to this
    # candidate's main RVAs. The actual path never installs these instructions.
    text=integrate.subsdk((R7/'aim-subsdk.S').read_text(encoding='utf-8'))
    sub,subs=asm.assemble([text,(R7/'follow-subsdk.S').read_text(encoding='utf-8')],base.origins['subsdk0'],aliases)


class Sim(beam.Equipped):
    def call(self,pc,*args,s0=0,limit=1500000):
        return super().call(pc,*args,s0=s0,limit=limit)
    def __init__(self,key,dt,view,look,wall=5000,model=0,seed=True):
        self.enabled=seed;self.track=False;self.visits={};self.elapsed=0
        super().__init__(key,model)
        self.wall_z=wall;self.view=view;self.direction=look;self.dt=dt
        for name,address in [('main',0),('sdk',SDKBASE),('subsdk0',SUBBASE),('rtld',RTBASE)]:
            if name=='main':
                for start,blob in rel.patches[name]:self.w(start,blob)
            else:
                self.u.mem_map(address,(len(rel.patched[name])+0xfff)&-0x1000)
                self.w(address,rel.patched[name])
        if not actual:
            self.u.mem_map(ORIGIN,0x10000)
            if seed:
                self.w(ORIGIN,code)
                for pc,sym,link,original in integrate.HOOKS:
                    assert self.r(pc,4).hex()==original,(hex(pc),self.r(pc,4).hex())
                    self.w(pc,pack('I',(0x94000000 if link else 0x14000000)|(((syms[sym]-pc)//4)&0x3ffffff)))
                self.w(SUBBASE+base.origins['subsdk0'],sub)
        self.u.ctl_flush_tb()
        self.dispatch=SUBBASE+(subs['aim_dispatch'] if seed or actual else base.symbols['subsdk0']['aim_dispatch'])
        self.w(0xb2c7a0,pack('Q',SDKBASE+base.origins['sdk']))
        self.w(0xb2c7a8,pack('Q',self.dispatch));self.w(0xb2c7e8,pack('Q',RTBASE+base.origins['rtld']+4))
        self.w(self.p+0x348,pack('f',300));self.w(self.p+0x352,pack('H',0x300))
        self.w(self.g+0xa4,pack('f',dt));self.w(self.g+0x28,b'\x03');self.w(self.g+0x5020,pack('I',0x0110))
        self.w(self.g+0x14c,pack('3f',*view));self.w(self.g+0x158,pack('3f',*(x+5000*d for x,d in zip(view,look))))
        self.w(0x113176c,b'\x0a');self.w(0x124ec48,pack('Q',0));self.w(0x124ec50,pack('Q',16))
        self.w(self.p+0x114,bytes(4));self.w(0xb2ccc0,pack('I',100));self.w(0xb2c7b0,bytes(16))
        self.labels={syms[k]:k for k in ('r8_aim_capture','r8_aim_pose_init','r8_aim_weapon_world',
                                         'r8_weapon_quaternion','r8_aim_bone_world','r8_quat_matrix')}
        self.track=True
    def watch(self,u,pc,size,data):
        if actual and ORIGIN<=pc<ORIGIN+0x10000:raise AssertionError('candidate executed')
    def _extern(self,u,pc,n,data):
        if getattr(self,'track',False):
            label=self.labels.get(pc)
            if label:self.visits[label]=self.visits.get(label,0)+1
            if actual and ORIGIN<=pc<ORIGIN+0x10000:raise AssertionError('unreleased candidate code')
        return super()._extern(u,pc,n,data)
    def entry(self):
        self.call(self.dispatch,0,0,0)
        selected=struct.unpack('<3f',self.r(0xb2cd40,12))
        self.w(self.p+0x114,pack('I',0x600))
        # The normal world update will consume the input producer's body yaw.
        # Install this frame's player-world basis without regenerating the
        # decoded FCV locals from Euler fields.
        pos=struct.unpack('<3f',self.r(self.p+0xa4,12))
        self.w(self.p+0x18,pack('12f',*beam.compare.body_matrix(self.val(self.p+0xb4,'f'),pos)))
        self.call(0x2b4d70,self.p)
        return selected
    def tick(self):
        self.w(0x124ec48,pack('Q',16));self.w(0xb2ccc0,pack('I',100+self.elapsed))
        self.call(self.dispatch,0,0,0);self.elapsed+=1
        state,t,hit=self.hold()
        return state,t,hit
    def play(self):
        selected=self.entry()
        info=[];first=None
        for k in range(80):
            state,t,hit=self.tick()
            if hit:
                row=dict(tick=k+1,state=state,frame=t,point=hit['point'],ray=hit['ray'],
                         ctrl=self.val(self.control+0x28,'f'),phase=self.val(0xb2cd38),
                         age=self.val(0xb2cd60,'f'),upper=self.val(0xb2cd70,'Q'))
                if first is None:first=row
                info.append(row)
            if first and k+1-first['tick']>=22 and self.val(0xb2cd38)==0:break
        assert first,(selected,self.visits)
        return dict(selected=selected,first=first,trace=info,visits=self.visits)

def run():
    results=[]
    for key,pitch,wall,side,yaw,dt in (
        ('wep01',.35,5000,350,0.,1.),('wep07',-.23,8000,-250,.16,.5),('wep11',.08,1500,180.,-.1,1.),
        ('wep01',-.20,3000,-400,.24,1.),('wep07',.28,4500,300.,-.17,1.),('wep11',.3,5000,-100.,.17,.5)):
        eye=(side,1800.,-2400.)
        direction=(math.sin(yaw)*math.cos(pitch),math.sin(pitch),math.cos(yaw)*math.cos(pitch))
        f=Sim(key,dt,eye,direction,wall)
        hit=f.play()
        target=tuple(a+(wall-eye[2])/direction[2]*b for a,b in zip(eye,direction))
        err=math.dist(target,hit['first']['point'])
        print(key,pitch,'target error',math.dist(target,hit['selected']),'first error',err,
              'first',hit['first']['tick'],'phase',hit['first']['phase'],flush=True)
        assert math.dist(target,hit['selected'])<.06 and err<.15,(target,hit)
        results.append(dict(key=key,dt=dt,pitch=pitch,yaw=yaw,view=eye,target=target,first_error=err,**hit))
    rel.assert_unchanged()
    out=dict(**provenance(__file__),rows=results)
    (HERE/('aim-r8-actual-results.json'if actual else'aim-r8-candidate-results.json')).write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':run()
