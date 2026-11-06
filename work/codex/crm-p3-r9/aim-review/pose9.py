"""Original equipped update and the real later player-world publication.

baseline: original gun/pose hooks over R8 with the R7 input controls;
r8: installed four IPS unchanged; candidate: only requested pose entries over R8.
"""
from pathlib import Path
import importlib.util,json,math,struct,sys
from functools import lru_cache
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent;R8=HERE.parents[1]/'crm-p3-r8'
def load(name,path):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s)
    s.loader.exec_module(m);return m
injected='--actual' not in sys.argv
if injected:sys.argv.append('--actual')
a=load('installed_r8_gun',R8/'aim-review/aim-r8-test.py')
if injected:sys.argv.remove('--actual')
assert a.rel.meta['manifest_sha256']=='d9b6b7ac0488c753e76721f4881929a01fa77c10bf9adbc51339cd139482885b'
assert a.rel.meta['patch_sha256']==json.loads((R8/'aim-review/aim-r8-actual-results.json').read_text())['actual_package']['patch_sha256']
reg=a.reg;pack=a.pack;PVT=0xb2cd20
ORIGIN=0x2a80000
HOOKS=[z for z in a.integrate.HOOKS if z[0]!=0x2b4f20]+[(0x2e87e4,'r9_aim_laser_result',False,'f603002a')]
def delta(x,y):return [v-w for v,w in zip(x,y)]
def norm(x):return math.hypot(*x)
def angle(x,y):
    return math.degrees(math.acos(max(-1.,min(1.,sum(u*v for u,v in zip(x,y))/(norm(x)*norm(y))))))
def dist(x,y):return math.dist(x,y)
def read3(f,p):return struct.unpack('<3f',f.r(p,12))
def readmat(f,p):return struct.unpack('<12f',f.r(p,48))
def branch(pc,target,link=False):return pack('I',(0x94000000 if link else 0x14000000)|(((target-pc)//4)&0x3ffffff))
@lru_cache(maxsize=1)
def actual_r9():
    return load('new_r9_release',HERE.parent/'release-loader.py')

class Frame(a.Sim):
    def __init__(self,key,dt,eye,look,wall,version):
        self.version=version;self.events=[];self.record=False;self.frames=[];self.trace_pcs=[]
        assert version in ('r8','r9','base','candidate'),version
        super().__init__(key,dt,eye,look,wall)
        if version=='r9':
            pkg=actual_r9()
            old_main=a.rel.paths['main'].read_bytes()
            for pos,blob in a.rel.patches['main']:self.w(pos,old_main[pos:pos+len(blob)])
            for pos,blob in pkg.patches['main']:self.w(pos,blob)
            for name,start in [('sdk',a.SDKBASE),('subsdk0',a.SUBBASE),('rtld',a.RTBASE)]:self.w(start,pkg.patched[name])
            self.dispatch=a.SUBBASE+pkg.symbols['subsdk0']['aim_dispatch']
            self.w(0xb2c7a8,pack('Q',self.dispatch))
            self.cs=json.loads((HERE.parent/'r4-islands.json').read_text())['symbols']
            self.labels={self.cs[k]:k for k in self.labels.values() if k in self.cs}
        if version=='base':
            for pc,sym,link,orig in a.integrate.HOOKS:self.w(pc,bytes.fromhex(orig))
            for name in ('r8_aim_capture','r8_aim_tick'):self.w(a.syms[name],pack('I',0xd65f03c0))
        if version=='candidate':
            code,syms=a.asm.assemble([(HERE/'aim-r8-main.S').read_text(encoding='utf-8')],ORIGIN,
                                     dict(right_camera_vector=a.syms['right_camera_vector']))
            self.u.mem_map(ORIGIN,0x10000);self.w(ORIGIN,code)
            self.w(0x2b4f20,bytes.fromhex('e00317aa'))
            for pc,sym,link,original in HOOKS:self.w(pc,branch(pc,syms[sym],link))
            for sym in ('r8_aim_capture','r8_aim_tick'):self.w(a.syms[sym],branch(a.syms[sym],syms[sym]))
            self.cs=syms
        self.u.ctl_flush_tb()
        self.w(self.p,pack('Q',self.val(0xb27e10,'Q')+16)) # PL00's 312610 constructor
        self.w(self.p+0x970,pack('Q',0x209a000)) # original player counterpart used by the suffix
        self.w(0x209a000,pack('Q',self.p));self.w(0x209a038,b'\xff') # no active root-motion event, 1E3A8
        self.record=True
    def _extern(self,u,pc,size,data):
        if getattr(self,'record',False):
            if pc in (0x318418,0x318420,0x31842c,0x2e87a0,0x2e87e0,0x2e89f0,
                      0x311754,0x311764,0x31176c,0x311770,0x311774,0x31177c):
                self.events.append(hex(pc))
        return super()._extern(u,pc,size,data)
    def raw_ray(self):
        self.call(0x2e8ef0,self.weapon,0x2098100,0x2098120)
        return [read3(self,0x2098100),read3(self,0x2098120)]
    def pose_sample(self):
        return {'root':readmat(self,self.p+0x18),'chest':readmat(self,self.bone(2)+0x18),
                'hand':readmat(self,self.bone(10)+0x18),'hand_pos':read3(self,self.bone(10)+0x80),
                'left_hand':readmat(self,self.bone(16)+0x18),'gun':readmat(self,self.wbone+0x18),
                'ray':self.raw_ray()}
    def native_final(self):
        # 31167C is the real return-from-state-dispatch block. Run the true
        # secondary arm controls/torso, virtual actor update, final parts world
        # and collision-anchor publication up through 31177C, before terrain.
        u=self.u;u.reg_write(reg.UC_ARM64_REG_X19,self.p)
        u.reg_write(reg.UC_ARM64_REG_X21,self.val(0xb25d78,'Q'))
        u.reg_write(reg.UC_ARM64_REG_SP,self.top);u.reg_write(reg.UC_ARM64_REG_LR,self.stop)
        u.emu_start(0x31167c,0x311780,count=400000)
        assert u.reg_read(reg.UC_ARM64_REG_PC)==0x311780,hex(u.reg_read(reg.UC_ARM64_REG_PC))
    def hold(self):
        self.events=[];self.last_laser=None;self.visible=False
        self.w(self.weapon+0x418,bytes(8)) # 3114C0..4D0, per-frame original clear
        self.call(self.info['handler'],self.p)
        contact=read3(self,self.weapon+0x40c) if self.visible and self.last_laser else None
        fired_ray=self.last_laser
        weapon_pose=self.pose_sample()
        self.native_final()
        render_hand=readmat(self,self.bone(10)+0x18)
        render_pos=read3(self,self.bone(10)+0x80)
        self.call(0x33cc00,self.control) # player 3117F4/F8, equipped vfunc+20
        self.call(0x2b4d70,self.weapon)
        render=self.pose_sample()
        state=list(self.r(self.p+0x114,4));tf=self.val(self.p+0x2fc,'f')
        row=dict(tick=self.elapsed,state=state,tf=tf,phase=self.val(PVT+0x18),shot_action=self.r(self.p+0x116,2).hex(),
                 effective=weapon_pose,final=render,last_hand=render_hand,last_pos=render_pos,contact=contact,
                 fired_ray=fired_ray,steps=self.events.copy(),seed=self.val(self.control+0x28,'f'))
        if contact and fired_ray:
            measured=delta(fired_ray['end'],fired_ray['start']);vis=delta(*render['ray'][::-1])
            row['laser_render_bore_deg']=angle(measured,vis)
            row['muzzle_delta']=dist(fired_ray['start'],render['ray'][0])
            row['hand_step']=dist(render['hand_pos'],weapon_pose['hand_pos'])
        self.frames.append(row)
        return state,tf,({'point':contact,'ray':fired_ray}if contact and fired_ray.get('hit')else None)

def simulate(version,key,wall,pitch,dt=1.,n=28,side=250.,yaw=0.):
    eye=(side,1750.,-2400.);look=(math.sin(yaw)*math.cos(pitch),math.sin(pitch),math.cos(yaw)*math.cos(pitch))
    f=Frame(key,dt,eye,look,wall,version);target=f.entry()
    natural=tuple(x+(wall-eye[2])/look[2]*y for x,y in zip(eye,look))
    for i in range(n):f.tick()
    for row in f.frames:
        if row.get('contact') and row['fired_ray']:
            start=row['fired_ray']['start']
            row['target_deg']=angle(delta(natural,start),delta(row['contact'],start))
            row['miss_xyz']=delta(row['contact'],natural)
    return {'version':version,'weapon':key,'pitch':pitch,'dt':dt,'wall':wall,'target':natural,
            'selected':target,'rows':f.frames,'actual_r8':a.rel.meta,
            'actual_r9':actual_r9().meta if version=='r9' else None}

if __name__=='__main__':
    v=sys.argv[1];k=sys.argv[2];z=float(sys.argv[3]);p=float(sys.argv[4]);dt=float(sys.argv[5])if len(sys.argv)>5 else 1.
    out=simulate(v,k,z,p,dt);a.rel.assert_unchanged()
    name=f'trace-{v}-{k}-{z:g}-{p:g}-{dt:g}.json'
    (HERE/name).write_text(json.dumps(out,separators=(',',':')),encoding='utf-8')
    for row in out['rows']:
        print(row['tick'],row['shot_action'],row['phase'],'beam/pose error',*(round(row.get(k,0),2)for k in('target_deg','laser_render_bore_deg','muzzle_delta','hand_step')))
