"""Execute the candidate ARM64 free HUD, original query/projection and OT renderer.
When --actual is set, all four current release IPS are installed as bytes in the
fixture; no candidate instructions replace production hooks.
"""
from pathlib import Path
import hashlib
import importlib.util
import json
import math
import struct
import sys

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
def load(name,path):
    sp=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m);return m
use_actual='--actual' in sys.argv
saved_argv=list(sys.argv)
try:
    sys.argv[:]=[arg for arg in sys.argv if arg not in ('--actual','--walk-candidate','--walk')]
    hud=load('r4_hud_lowlevel',ROOT/'crm-p3-r4/hud-r4-native-test.py')
    geometry=load('r6_geometry_comparison',HERE/'preview-r6-resource-compare.py')
    equipped=load('r6_equipped_wep04',HERE/'preview-r6-equipped-test.py')
finally:
    sys.argv[:]=saved_argv
from keystone import Ks,KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN
from unicorn.arm64_const import *
sha=lambda b:hashlib.sha256(b).hexdigest()
pack=lambda fmt,*v:struct.pack('<'+fmt,*v)
ORIGIN=0x2580000
RIGHT=0x2589000
SRC=HERE/('preview-r6-walk.S' if '--walk-candidate' in sys.argv else 'preview-r6-main.S')
with_walk='preview_r6_walk_path:' in SRC.read_text(encoding='utf-8')
release=None
if use_actual:
    release=load('r6_hud_release',HERE.parent/'release-loader.py')
    syms=json.loads((HERE.parent/'r4-islands.json').read_text(encoding='utf-8'))['symbols']
    origin=syms['reticle_update']
    candidate=None
else:
    origin=ORIGIN
    code='\n'.join(line.partition('//')[0] for line in SRC.read_text('utf-8').splitlines())
    defs=f".equ right_camera_vector,{RIGHT:#x}\n.equ reticle_draw,{hud.sym['reticle_draw']:#x}\n"
    candidate=bytes(Ks(KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN).asm(defs+code,addr=origin)[0])


class Preview(hud.Fixture):
    def __init__(self, position=(0.,0.,0.),body_yaw=0.,camera_yaw=0.,mount=None):
        super().__init__()
        if use_actual:
            self.u.mem_map(0x4000000,0xc00000);self.u.mem_map(0x6000000,0x20000)
            # Reset older fixture text / translation cache and install all 4 IPS.
            for n,b in [('main',0),('sdk',0x4000000),('subsdk0',0x5000000),('rtld',0x6000000)]:
                self.w(b,release.patched[n])
            for address in [ORIGIN,hud.CODE,hud.GATE]:self.w(address,bytes(0x1000))
            self.u.ctl_flush_tb()
            # Globals in the synthetic single-ASLR view are seeded by the HUD fixture.
            self.w(0xb1ae08,pack('Q',self.g));self.w(0x113b398,pack('Q',self.p))
            self.w(0x11842b8,pack('Q',self.gpu));self.w(0x1184150,pack('Q',self.gx));self.w(0x1184158,pack('I',0))
            self.w(0xae2820,pack('I',1))
        else:
            self.w(ORIGIN,candidate)
            self.w(RIGHT,bytes(Ks(KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN).asm('mov w0,wzr; ret')[0]))
        self.arm=0x21c0000;self.arc=0x2200000;self.save=0x21d0000
        self.w(0xb1ae10,pack('Q',self.save));self.w(self.save+3,b'\0')
        self.w(0x113b398,pack('Q',self.p));self.w(self.p+0x938,pack('Q',self.ctrl));self.w(self.ctrl+0x38,pack('Q',self.weapon))
        self.w(self.p+0x114,pack('I',0));self.w(self.p+9,b'\x20');self.w(self.p+0x11a,b'\x77');self.w(self.p+0x108,pack('Q',self.arm))
        self.w(self.p+0xa4,pack('3f',*position));self.w(self.p+0x18,pack('12f',*geometry.body_matrix(body_yaw,position)))
        self.w(self.p+0xbc,pack('3f',1,1,1));self.w(self.weapon+0x3f8,pack('Q',self.p));self.w(self.weapon+0x108,pack('Q',self.bone))
        self.w(self.weapon,pack('Q',self.val(0xb27ff8,'Q')+16))
        self.w(self.weapon+0x400,pack('H',0x27))
        self.w(self.weapon+0x11a,b'\x04')
        self.w(self.bone+0x78,pack('Q',self.arm+10*0x1f0))
        for idx in (9,10):self.w(self.arm+idx*0x1f0+0x78,pack('Q',self.arm+(idx-1)*0x1f0))
        if mount is None:mount=geometry.body_matrix(0.,(0.,0.,0.))
        self.w(self.bone+0x48,pack('12f',*mount));self.w(self.g+0x28,b'\x03');self.w(self.g+0xa4,pack('f',1))
        self.w(self.g+0x5034,b'\x04');self.w(self.g+0x58,pack('Q',self.arc));self.w(self.g+0x5020,pack('I',0x010001))
        self.w(self.arc,(ROOT/'crm-p3-r3/animation-assets/anim-r3-wep04.udas').read_bytes()[0x420:])
        self.w(0x1265a28,pack('Q',0x31cc60));self.w(0x124ec50,pack('Q',0));self.w(0x11c7d68,pack('I',0));self.w(0xae6ef8+0x20,pack('Q',0))
        self.w(0x113176c,bytes([10]))
        self.w(0xb2c740,bytes(0x600));self.epoch=10
        si,co=math.sin(camera_yaw),math.cos(camera_yaw)
        self.camera(eye=(position[0]-si*2400,position[1]+1750,position[2]-co*2400),yaw=math.pi-camera_yaw,pitch=-.08)
        self.wall=5000
        self.foreground_edge=None
        self.floor=lambda x,z:0.
        self.ground_checks=[]

    def mat(self,at,position):
        self.w(at,pack('12f',*geometry.body_matrix(0.,position)))

    def equip_extra(self,row):
        name=row['weapon']
        n=int(name[-2:])
        asset_dir=HERE if n in (7,11) else HERE.parent/'weapons-review/preview-support'
        payload=(asset_dir/('private-'+name+'.udas')).read_bytes()
        assert sha(payload)==row['resource_sha256']
        self.w(self.arc,payload[row['archive_offset']:] if isinstance(row['archive_offset'],int)
               else payload[int(row['archive_offset'],16):])
        self.w(self.g+0x5034,bytes((n,row['model'])))
        self.w(self.weapon,pack('Q',int(row['vtable'],16)))
        self.w(self.weapon+0x400,pack('H',row['item']))
        self.w(self.weapon+0x11a,bytes([row['parts']]))
        self.w(0x1265a28,pack('Q',0x3351a0 if n==7 else 0x3270f0 if n==11 else 0x31cc60))

    def hook(self,u,pc,size,data):
        if use_actual:
            assert not any(start<=pc<start+0x1000 for start in (ORIGIN,hud.GATE,hud.CODE)),('candidate code reached',hex(pc))
        if pc==0x8330 and getattr(self,'foreground_edge',None) is not None:
            p0=struct.unpack('<3f',self.r(u.reg_read(UC_ARM64_REG_X1),12))
            p1=struct.unpack('<3f',self.r(u.reg_read(UC_ARM64_REG_X2),12))
            t=(3000-p0[2])/(p1[2]-p0[2])
            self.wall=3000. if p0[1]+t*(p1[1]-p0[1])<self.foreground_edge else 5000.
        if pc==0x8770 and u.reg_read(UC_ARM64_REG_LR)==0x830c:
            a,b,c=[u.reg_read(UC_ARM64_REG_X0+i) for i in (1,2,3)]
            high=struct.unpack('<3f',self.r(a,12));low=struct.unpack('<3f',self.r(b,12))
            y=self.floor(high[0],high[2])
            if y is not None and low[1]<=y<=high[1]:
                self.w(c,pack('3f',high[0],y,high[2]));self.ret(1)
            else:self.ret(0)
            self.ground_checks.append((high,y))
            return
        return super().hook(u,pc,size,data)

    def tick(self):
        self.epoch+=1;self.w(0xb2ccc0,pack('I',self.epoch));self.reset_buffers();self.queries=[]
        actor=self.val(0xae6ef8+0x20,'Q')
        blocks=[(self.p,0xa00),(self.weapon,0x500),(self.bone,0x1f0),(0xb2c740,0x5e0),(0xb2cdb8,0x248)]
        if actor:blocks.append((actor,0x1000))
        immutable=[self.r(p,n) for p,n in blocks]
        self.call(origin,self.p,self.g)
        assert immutable==[self.r(p,n) for p,n in blocks]
        q=self.queued()
        if q is None:return None
        v=q['vertices'];point=[sum(x[k] for x in v)/4 for k in range(3)];screen=self.project(point)[1]
        return dict(point=point,screen=screen,queries=len(self.queries),commands=self.consume(q))

def run():
    resource=json.loads((HERE/'preview-r6-equipped-results.json').read_text('utf-8'))
    rows=[]
    for spec in resource['rows']:
        angle=spec['yaw'];pos=(0.,0.,0.)
        h=Preview(pos,body_yaw=angle+1.2,camera_yaw=angle,mount=spec['weapon_root'])
        h.wall=spec['wall'];h.w(h.g+0xa4,pack('f',spec['dt']))
        h.w(h.g+0x5035,bytes([spec['model']]))
        if spec['enemy_x'] is not None: equipped.enemy(h,spec['enemy_x'])
        assert h.tick() is None
        mark=h.tick()
        if spec['kind'] in (2,3):
            assert mark is None
            for _ in range(7):assert h.tick() is None
            mark=h.tick()
        if mark:
            assert spec['first_world'] and spec['settled_world'] and mark['queries']==2 and mark['commands']>0
            error=math.dist(mark['point'],spec['prediction'])
            assert error<.03,(error,mark,spec['prediction'])
            error_stable=math.dist(mark['screen'][:2],h.project(spec['settled_world'])[1][:2])
            error_first=math.dist(mark['screen'][:2],h.project(spec['first_world'])[1][:2])
            assert error_first < .15,(error_stable,error_first)
        else:error_stable=error_first=None
        rows.append(dict(wall=spec['wall'],dt=spec['dt'],initial_arc=spec['idle_arc'],enemy_x=spec['enemy_x'],shown=bool(mark),
                         native_sway_by_settle_pixel=error_stable,error_first_pixel=error_first))
    assert sum(1 for q in rows if q['shown'])>=5 and rows[4]['shown'] and rows[5]['shown'],rows
    assert not rows[-1]['shown'] and not rows[-2]['shown']
    beam_report=HERE.parent/'weapons-review/preview-support/weapon-beam-results.json'
    extra_rows=[]
    for trial in json.loads(beam_report.read_text())['runs']:
        mount=trial['first']['mount'] if trial['first'] else None
        h=Preview(trial['pos'],body_yaw=trial['yaw']+1.2,camera_yaw=trial['yaw'],mount=mount)
        h.equip_extra(trial)
        h.wall=trial['floor_wall'];h.w(h.g+0xa4,pack('f',trial['dt']))
        assert h.tick() is None
        mark=h.tick()
        if mark:
            error=math.dist(mark['screen'][:2],h.project(trial['first']['point'])[1][:2])
            assert trial['weapon'] in ('wep01','wep02','wep07','wep11')
            assert trial['dt'] in (.5,1.) and error < (1.5 if trial['weapon']=='wep11' else .06),(trial,error)
        else:error=None
        extra_rows.append(dict(weapon=trial['weapon'],model=trial['model'],dt=trial['dt'],wall=h.wall,
                               shown=bool(mark),first_beam_error_pixel=error))
    for name in ('wep01','wep02','wep07','wep11'):
        assert any(row['shown'] for row in extra_rows if row['weapon']==name),extra_rows
    walking=[];walk_report=None
    if with_walk:
        walk_report=HERE/'preview-r6-walk-results.json'
        walk_data=json.loads(walk_report.read_text())
        if use_actual:assert walk_data['actual_package']==release.meta
        for row in walk_data['rows']:
            if not any(row['axes']):continue
            angle=row['yaw'];dx,dz=row['full_delta']
            h=Preview(body_yaw=angle+.7,camera_yaw=angle);h.wall=row['wall']
            h.w(h.g+0xa4,pack('f',row['dt']))
            h.w(h.p+0x114,pack('I',0x100));h.w(0xb2c7b0,pack('ii',*row['axes']))
            # Seed previous pre-HUD walking position, then current origin,
            # with the same normalized input and camera basis as the live arm.
            h.w(h.p+0xa4,pack('3f',-2*dx,0.,-2*dz));assert h.tick() is None
            h.w(h.p+0xa4,pack('3f',0.,0.,0.));mark=h.tick()
            blocked=math.dist(h.project(row['pred_if_still'])[1][:2],h.project(row['pred_full'])[1][:2])
            if mark:
                error=math.dist(mark['screen'][:2],h.project(row['actual_first'])[1][:2])
                assert blocked<=1.001 and error<=1.005,(row,error,blocked)
                assert mark['queries']==3 and len(h.ground_checks)==2
                assert math.dist(mark['point'],row['pred_full'])<.04
            else:error=None
            walking.append(dict(dt=row['dt'],axes=row['axes'],yaw=angle,wall=h.wall,
                                allowed=row['allowed'],shown=bool(mark),error_pixel=error,
                                blocked_vs_clear_px=blocked))
        assert sum(r['shown'] for r in walking)>=5 and sum(not r['shown'] for r in walking)>=2,walking
        assert any(r['shown'] and r['allowed']==0 for r in walking)
        for label,floor,previous,current,expected in (
            ('slope rises in the forecast direction',lambda x,z:-x*.4,(-5,0,0),(0,0,0),None),
            ('floor missing ahead',lambda x,z:None if x < -1 else 0.,(-5,0,0),(0,0,0),None),
            ('walk input counters the observed motion',lambda x,z:0.,(-5,0,0),(0,0,0),None),
            ('climbing now',lambda x,z:0.,(5,-4,0),(0,0,0),None),
        ):
            h=Preview();h.floor=floor;h.w(h.p+0x114,pack('I',0x100));h.w(0xb2c7b0,pack('ii',1000,0))
            if label.startswith('slope') or label.startswith('floor'):previous=(5,0,0)
            h.w(h.p+0xa4,pack('3f',*previous));assert h.tick() is None
            h.w(h.p+0xa4,pack('3f',*current));assert h.tick() is expected,label
            if label.startswith('slope') or label.startswith('floor'):assert len(h.ground_checks)==2,label
    # The same unheld player and same input aim anew into a changed world. A
    # cached previous impact would fail this check, and a static center would
    # fail the native projection check above.
    h=Preview();h.tick();p=h.tick();h.wall=3200.;q=h.tick()
    assert p and q and abs(p['point'][2]-5000)<.02 and abs(q['point'][2]-3200)<.02
    rejects={}
    for label,apply in [
        ('wrong weapon',lambda h:h.w(h.g+0x5034,b'\x05')),
        ('wrong motion asset',lambda h:h.w(h.arc+0x98,pack('I',1))),
        ('wrong actor rig',lambda h:h.w(h.p+0x11a,b'\x3c')),
        ('wrong mount',lambda h:h.w(h.bone+0x78,pack('Q',h.arm+16*0x1f0))),
        ('locked target',lambda h:h.w(h.p+0x668,pack('Q',h.weapon))),
        ('pending weapon swap',lambda h:h.w(h.weapon+0x400,pack('H',0x25))),
        ('wrong weapon class',lambda h:h.w(h.weapon,pack('Q',0))),
        ('camera transition still easing',lambda h:h.w(0xb2cc10,pack('I',16))),
        ('active sprint orbit',lambda h:h.w(0xb2cc80,pack('I',2))),
        ('auto-lock setting',lambda h:h.w(h.save+3,b'\x20')),
        ('walk or run state',lambda h:h.w(h.p+0x115,b'\x03')),
        ('moving stick',lambda h:h.w(0xb2c7b0,pack('ii',4096,0))),
        ('gyro',lambda h:h.w(0xb2c780,pack('2f',.006,0))),
        ('selector 1',lambda h:h.w(0x11c7d68,pack('I',1))),
        ('bad timing',lambda h:h.w(h.g+0xa4,pack('f',float('nan')))),
        ('unverified fractional timing',lambda h:h.w(h.g+0xa4,pack('f',.75))),
        ('moved between frames',lambda h:h.w(h.p+0xa4,pack('f',10))),
        ('same-room reload',lambda h:h.w(0xb2cc4c,pack('I',5))),
        ('different room',lambda h:h.w(h.g+0x5020,pack('I',0x107))),
        ('malformed mount',lambda h:h.w(h.bone+0x48,pack('f',float('nan')))),
        ('passive actor shift',lambda h:h.w(h.p+0xac,pack('f',-64))),
    ]:
        h=Preview();h.tick();assert h.tick()
        apply(h);assert h.tick() is None,label;rejects[label]=True
    h=Preview();h.tick();assert h.tick()
    world=[]
    for ray in h.queries:
        a,b=ray['start'],ray['end'];t=(3000-a[2])/(b[2]-a[2]);world.append(a[1]+t*(b[1]-a[1]))
    assert len(world)==2 and abs(world[0]-world[1])>1
    h.foreground_edge=sum(world)/2
    assert h.tick() is None and {ray['wall'] for ray in h.queries}=={3000.,5000.}
    rejects['two rays separate at a real analytic foreground edge']=True
    h=Preview();h.tick();assert h.tick()
    h.camera(eye=(0,1750,-2400),yaw=math.pi,pitch=-.08,fov=12)
    assert h.tick() is None
    rejects['two first-visible constraints project more than four pixels apart']=True
    h=Preview();actor=equipped.enemy(h,-165.)
    for _ in range(9):assert h.tick() is None
    assert h.tick()
    h.w(actor+0xb4,pack('f',.2))
    assert h.tick() is None
    for _ in range(7):assert h.tick() is None
    assert h.tick()
    # The point moves even though actor+A4/B0 remains the same: animated
    # collision geometry on a stationary root must also cancel immediately.
    h.mat(actor+0x18,(-165.,1440.,2200.))
    assert h.tick() is None
    for _ in range(7):assert h.tick() is None
    assert h.tick()
    # An occluder enters between the two primary lines. Source separation at
    # z=800 is asserted by separate edge cases, and live actor history resets.
    h.wall=600
    assert h.tick() is None
    h.wall=5000
    assert h.tick() is None
    for _ in range(7):assert h.tick() is None
    assert h.tick()
    equipped.enemy(h,-165.,actor=0x2056000,bone=0x2058000)
    assert h.tick() is None
    rejects['enemy root rotates / animated contact shifts / occluder enters / identity replaced']=True
    if use_actual:
        for mask in (16,64):
            h=Preview();h.tick();assert h.tick();h.w(0x124ec50,pack('Q',mask))
            assert h.tick() is None
            rejects['native HUD hidden key '+str(mask)]=True
    out=dict(passed=True,actual_ips=use_actual,hardware_verified=False,rows=rows,additional_weapons=extra_rows,walking=walking,rejections=rejects,
             dynamic_recast_z=[p['point'][2],q['point'][2]],asset_report_sha256=sha((HERE/'preview-r6-equipped-results.json').read_bytes()),
             additional_weapon_report_sha256=sha(beam_report.read_bytes()),
             walking_report_sha256=sha(walk_report.read_bytes()) if walk_report else None,
             source_sha256=sha(SRC.read_bytes()),runner_sha256=sha(Path(__file__).read_bytes()),
             limits=['WEP01/02/04/07/11 profile. Stationary, non-lock-on, quiet-input, upright Leon with verified resource, registered gun, item, identity mount and native 0.5/1 time step.',
                     'Only WEP04 normal flat walking is eligible when successive inputs, actual progress and ground agree; shifted, blocked and plausible sideways displacement must fit the image-space bound.',
                     'The first visible beam is predicted. Later true gun movement is measured separately and deliberately remains native.',
                     'Stable, unlocked enemy targets require nine successive identical owner, weapon, room, target transform and two fresh hit points. Moving/occluded targets hide.',
                     'Native actor iterator, intersection and renderer run, with supplied wall and inert enemy geometry. Unannounced future movement or a changed room is outside a current-frame forecast. Actual GPU pixels require the Switch.',
                     'Candidate-mode right stick is supplied centered; actual-mode uses production R6 source.'])
    if use_actual:
        out['actual_package']=release.meta
        out['script_sha256']=out['runner_sha256']
        out['candidate_source_sha256']=out.pop('source_sha256')
        out['source_sha256']=release.manifest['assembly_sha256']
        out['island_map_sha256']=sha((HERE.parent/'r4-islands.json').read_bytes())
        release.assert_unchanged()
    (HERE/('preview-r6-actual-results.json' if use_actual else 'preview-r6-candidate-results.json')).write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:out[k] for k in ('passed','actual_ips','rows','dynamic_recast_z')},indent=2))
if __name__=='__main__':run()
