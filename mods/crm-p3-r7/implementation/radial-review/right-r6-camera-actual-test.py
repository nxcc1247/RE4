"""Npad state through the installed ARM64 instructions and native camera publication.

--baseline-r5 reproduces R5 with its frozen four IPS. The default runs R6.
Results go only to radial-review. No builder, fixture patch or device is invoked.
"""
from pathlib import Path
import argparse
import importlib.util
import hashlib
import json
import math
import struct
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
R6 = HERE.parent
R5 = R6.parent / 'crm-p3-r5'
sys.path.insert(0, r'D:\RE4\work\codex\pydeps')
from unicorn import UC_HOOK_CODE


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha(content):
    return hashlib.sha256(content).hexdigest()


regression = load('radial_original_camera_driver', R5/'camera-r5-transition-native-test.py')
base = regression.a
reg = regression.R
step = base.p.oracle.angle
reference = load('radial_math_reference', HERE/'right-r6-radial-test.py')


class Camera(base.Actual):
    native_init = regression.t.Sim.native_init
    native_prefix = regression.t.Sim.native_prefix
    reset = regression.Full.reset

    def __init__(self, release, directory, planes=(), address=0x7100000000, rtld=0x7000000000):
        self.active_test = False
        self.is_r6 = directory == R6
        self.release = release
        self.symbol_map = json.loads((directory/'r4-islands.json').read_text('utf-8'))['symbols']
        super().__init__(planes, address, rtld)
        # The legacy fixture's own bootstrap already ran. Eliminate its R3/R4
        # instructions, including previous islands, and its cached translations.
        self.u.mem_write(address,release.patched['main'][:0x656000])
        for name,module in [('main',address),('sdk',self.sdk),('subsdk0',self.sub),('rtld',self.rtld)]:
            off = base.p.full.ORIGINS[name]
            self.u.mem_write(module+off,bytes(base.p.full.CAP[name]))
            for offset,code in release.patches[name]:
                self.u.mem_write(module+offset,code)
            expected = next(row for row in release.manifest['modules'] if row['name']==name)
            length = int(expected['code_end'],0)-int(expected['code_start'],0)
            assert sha(bytes(self.u.mem_read(module+off,length))) == expected['code_sha256']
        self.u.mem_write(address+0x1c10000,bytes(0x10000))
        self.u.mem_write(address+0x1c20000,bytes(0x10000))
        self.state_size = int(release.manifest['state']['end_exclusive'],0)-0xb2c740
        self.u.mem_write(address+0xb2c740,bytes(self.state_size))
        self.put(address+0xb2c7a0,'Q',self.sdk+0x4e7960)
        self.put(address+0xb2c7a8,'Q',self.sub+release.symbols['subsdk0']['aim_dispatch'])
        self.put(address+0xb24ce0,'Q',self.rtld+0x15d4)
        flat = release.paths['main'].read_bytes()
        for slot in [0xb27140,0xb27160,0xb27178,0xb27180,0xb27198,0xb271a0]:
            self.put(address+slot,'Q',address+struct.unpack_from('<Q',flat,slot)[0])
        self.put(self.get(address+0xb27160,'Q'),'I',2)
        self.put(self.g+0x28,'B',3)
        self.put(self.g+0x5020,'I',0x010001)
        self.put(address+0xb27d00,'Q',self.save+0xa00)
        self.put(self.save+0xa00,'f',.2)
        self.nnctx=address+0x1880000
        self.nn=address+0x1881000
        self.nnout=address+0x1882000
        self.desc=address+0x1883000
        self.slot=address+0x1884000
        self.ret=address+0x1c1fff0
        self.put(self.slot,'Q',self.desc)
        self.transition=address+0xb2cc40
        self.fix=False  # Only the actual input hook may invoke the mode observer.
        self.fullstack=None
        self.trace=[]
        self.nativeprefix=False
        self.pcs={address+pc:hex(pc) for pc in (0x221040,0x2214e0,0x221980,0x25f7e4,0x25fde8,0x260164,0x260a9c,0x19b20,0x19ccc,0x19ce0,0x12040)}
        labels=('right_r6_radial','right_camera_vector','right_input_vector','r6_look_source','r6_look_poll_begin','r6_look_swap_left','r6_look_suppress_swap','r6_look_suppress_input','camera_r5_ease','camera_r4_auto_orbit')
        self.pcs.update({address+self.symbol_map[label]:label for label in labels if label in self.symbol_map})
        self.counts={}
        self.active_test=True
        self.command={}
        self.sampling=False
        self.symbols=release.symbols['main']
        self.u.ctl_flush_tb()
        self.seed_registers()
        self.execute(0x25fb78,0x25fb7c)
        assert self.get(address+0xb2c7e8,'Q')==self.rtld+release.symbols['rtld']['orbit_r3_standalone']
        self.native_init()

    def import_call(self,u,pc,size,data):
        if self.active_test:
            assert not self.b+0x1c10000 <= pc < self.b+0x1c30000 or pc==self.ret,('candidate execution',hex(pc))
            if pc in self.pcs:
                key=self.pcs[pc]
                self.counts[key]=self.counts.get(key,0)+1
            if self.nativeprefix:
                off=pc-self.b
                if off in (0x331a30,0x338a50):
                    self.api_return(integer=0)
                    return
                if off==0x317630:
                    return  # The older fixture supplied zero at this predicate.
            if self.sampling:
                off=pc-self.b
                if off in (0x653c90,0x653ce0,0x653cf0):
                    x,y,n=(u.reg_read(getattr(reg,f'UC_ARM64_REG_X{i}')) for i in range(3))
                    if off==0x653c90:
                        u.mem_write(x,bytes(u.mem_read(y,n)))
                    elif off==0x653ce0:
                        u.mem_write(x,bytes([y&255])*n)
                    # The rare signed-min Npad diagnostic is a returning import.
                    u.reg_write(reg.UC_ARM64_REG_PC,u.reg_read(reg.UC_ARM64_REG_LR))
                    return
        return super().import_call(u,pc,size,data)

    def memory_write(self,uc,access,address,size,value,data):
        if self.active_test:
            if self.b+0xb2c740<=address and address+size<=self.b+0xb2c740+self.state_size:
                return
            if address==self.q+0x222 and size==1:
                return
        return super().memory_write(uc,access,address,size,value,data)

    def bounded(self, start, stop):
        self.stop_pc=self.b+stop
        try:
            self.u.emu_start(self.b+start,self.stop_pc,count=100000)
        except Exception as e:
            raise AssertionError(('native path',hex(start),hex(stop),hex(self.u.reg_read(reg.UC_ARM64_REG_PC)-self.b))) from e
        assert self.u.reg_read(reg.UC_ARM64_REG_PC)==self.stop_pc

    def input(self, axes=(0,0), held=0, rx=0, mode=0, ry=0, invert=False):
        c=self.command
        if not c:
            return super().input(axes,held,rx,mode,ry,invert)
        # Begin the native poll; in this camera fixture the OS poll itself is
        # supplied by the Npad packet below, while all three normalizers run.
        self.seed_registers()
        self.execute(0x25fb78,0x25fb7c)
        self.u.mem_write(self.nnctx,bytes(512))
        self.u.mem_write(self.nn,bytes(64))
        self.u.mem_write(self.nnout,bytes(64))
        self.u.mem_write(self.desc,bytes(96))
        self.u.mem_write(self.nn+0x10,struct.pack('<4i',*c['left'],*c['raw']))
        self.put(self.nn+0x20,'I',0x15 if c['style']==2 else 1)
        self.seed_registers()
        self.u.reg_write(reg.UC_ARM64_REG_LR,self.ret)
        for i,val in enumerate((self.nnctx,self.nnout,self.nn,0)):
            self.u.reg_write(getattr(reg,f'UC_ARM64_REG_X{i}'),val)
        self.bounded((0x221040,0x2214e0,0x221980)[c['style']],self.ret-self.b)
        self.u.reg_write(reg.UC_ARM64_REG_X19,self.desc)
        self.u.reg_write(reg.UC_ARM64_REG_X20,self.nnout+8)
        self.bounded(0x25f7e4,0x25fab0)
        self.u.reg_write(reg.UC_ARM64_REG_X19,self.mid)
        self.u.reg_write(reg.UC_ARM64_REG_X20,self.desc)
        self.bounded(0x25fde8,0x260110)
        self.pre_mid=struct.unpack('<2b',self.u.mem_read(self.mid+8,2))
        self.put(self.slot,'Q',self.desc)
        # Run the original configuration/swap/suppression path as well as the
        # R6 hooks installed on its three exact arms. The native button map is
        # a fixture input, just like the Npad samples.
        tree=self.b+0x18a0000
        node=tree+0x100
        self.u.mem_write(tree,bytes(512))
        if c['route'] in ('left','right_remapped'):
            self.put(tree+8,'Q',node)
            self.put(node+0x20,'Q',0x10)
            self.put(node+0x28,'Q',1)
        self.put(self.mid+0x14,'I',1)
        self.put(self.save+0xb,'B',2)
        self.put(self.g+0x5096,'B',128 if c['route']=='suppressed_swap' else 0)
        self.put(self.g+0x5099,'B',128 if c['route']=='right_remapped' else 0)
        self.put(self.b+0x124ed84,'B',int(c['route']=='suppressed_input'))
        self.seed_registers()
        for i,v in ((0,tree),(19,self.mid),(20,self.b+0xb1ae10),(21,self.b+0xaff39c),
                    (24,-10),(25,10),(26,self.slot)):
            self.u.reg_write(getattr(reg,f'UC_ARM64_REG_X{i}'),v&0xffffffffffffffff)
        self.sampling=True
        try:self.bounded(0x260164,0x2607e0)
        finally:self.sampling=False
        self.last_mid=struct.unpack('<2b',self.u.mem_read(self.mid+8,2))
        self.put(self.pad+0x10,'Q',64 if self.want_sprint else 0)
        self.put(self.pad+0x18,'Q',held)
        self.put(self.mid+0x10,'I',0)
        self.put(self.mid+0x14,'I',(1<<15) if self.want_sprint else 0)
        self.u.mem_write(self.mid+0x26c,struct.pack('<2b',*c['alt']))
        self.put(self.b+0x11c7d68,'I',c['selector'])
        self.put(self.save,'I',0x80000000 if c['invert'] else 0)
        self.seed_registers()
        self.u.reg_write(reg.UC_ARM64_REG_X8,held)
        self.u.reg_write(reg.UC_ARM64_REG_X19,self.mid)
        self.u.reg_write(reg.UC_ARM64_REG_X24,self.pad)
        abi_regs=[reg.UC_ARM64_REG_X18,reg.UC_ARM64_REG_X19,reg.UC_ARM64_REG_X24,reg.UC_ARM64_REG_X29]+[getattr(reg,f'UC_ARM64_REG_D{i}') for i in range(8,16)]
        saved=[self.u.reg_read(q) for q in abi_regs]
        self.execute(0x260a9c,0x260aa0)
        assert [self.u.reg_read(q) for q in abi_regs]==saved
        assert self.u.reg_read(reg.UC_ARM64_REG_FPCR)==0 and self.u.reg_read(reg.UC_ARM64_REG_FPSR)==3
        self.seed_registers()
        self.u.reg_write(reg.UC_ARM64_REG_X19,self.mid)
        self.u.reg_write(reg.UC_ARM64_REG_X24,self.pad)
        masked=self.get(self.g+0x1a8,'I') >> 31
        self.bounded(0x260be0,0x260c74 if masked else 0x260c30)
        if not masked:
            assert struct.unpack('<2b',self.u.mem_read(self.pad+8,2))==self.last_mid
            assert struct.unpack('<2b',self.u.mem_read(self.pad+0xc0,2))==c['alt']
        if c['stale'] is not None:
            # Simulate the older input observation surviving into this camera
            # update. Camera must honor its own newer manual sample immediately.
            self.u.mem_write(self.autostate,c['stale'])
        return self.get(self.p+0xb4,'f'),self.get(self.pad+0x18,'Q')

    def render(self,raw=(0,0),left=(0,0),style=0,invert=False,action='free',
               normal=(0,1,0),selector=0,alt=(0,0),stale=None,route='right'):
        self.command=dict(raw=raw,left=left,style=style,invert=invert,selector=selector,alt=alt,stale=stale,route=route)
        r=regression.Full.frame(self,action=action,normal=normal)
        r['base_yaw']=self.get(self.state+0x14,'f')
        r['mid']=self.last_mid
        assert r['lock']==0 and all(math.isfinite(v) for v in [r['yaw'],r['pitch'],r['held_pitch'],r['base_yaw']])
        return r

    def warm(self):
        for _ in range(6):
            r=self.render()
        assert self.get(self.state+4,'I')==1
        return r


def run(baseline=False):
    directory = R5 if baseline else R6
    release=load('radial_payloads',directory/('release-r5-loader.py' if baseline else 'release-loader.py'))
    rows=[]
    frames=0
    for main,rtld in [(0x7100000000,0x7000000000),(0x100000000,0x180000000)]:
        for style in range(3):
            for raw in [(30000,3000),(3000,30000),(-30000,3000),(5000,600),(32767,0),(0,-32767)]:
                s=Camera(release,directory,address=main,rtld=rtld)
                before=s.warm()
                seq=[s.render(raw=raw,style=style) for _ in range(5)]
                end=seq[-1];frames+=11
                oldpair=end['mid']
                if baseline:
                    wantx=-0.06*(oldpair[0]/63)*abs(oldpair[0]/63) if abs(oldpair[0])>12 else 0
                    wanty=0.035*(oldpair[1]/63)*abs(oldpair[1]/63) if abs(oldpair[1])>12 else 0
                else:
                    _,x,y=reference.expected(*raw,32767)
                    wantx=-.06*x
                    wanty=.035*y
                gotx=step(end['base_yaw']-before['base_yaw'])/5
                goty=(end['held_pitch']-before['held_pitch'])/5
                assert abs(gotx-wantx)<2e-6 and abs(goty-wanty)<2e-6,(raw,style,oldpair,gotx,goty,wantx,wanty,s.counts)
                assert abs(step(end['yaw']-end['desired_yaw']))<2e-5
                stop=[s.render(style=style) for _ in range(5)]
                frames+=5
                assert max(abs(step(r['base_yaw']-end['base_yaw'])) for r in stop)<2e-6
                assert max(abs(r['held_pitch']-end['held_pitch']) for r in stop)<2e-6
                if not baseline and wantx and wanty:
                    assert abs(step(end['yaw']-before['yaw']))>1e-6 and abs(end['pitch']-before['pitch'])>1e-6
                rows.append(dict(base=hex(main),style=style,raw=raw,legacy_mid=oldpair,
                                 yaw_per_frame=gotx,held_pitch_per_frame=goty,
                                 rendered_pitch_change=end['pitch']-before['pitch'],release_stable=True,
                                 visits=s.counts))
    transitions=[]; geometries=[]; automatic=[]; inversion=[]; routes=[]
    for main,rtld in [(0x7100000000,0x7000000000),(0x100000000,0x180000000)]:
        for scene,planes,normal in [
            ('wall',(((0,0,1),-300),),(0,1,0)),
            ('slope_and_wall',(((0,0,1),-350),(base.p.oracle.unit((0,1,.4)),0)),base.p.oracle.unit((0,1,.4))),
            ('corner',(((0,0,1),-300),((1,0,0),-350)),(0,1,0)),
        ]:
            s=Camera(release,directory,planes,main,rtld)
            s.warm()
            worst=0
            for k in range(22):
                r=s.render(raw=(30000,3000) if k<11 else (-28000,4000),normal=normal)
                worst=max(worst,abs(step(r['yaw']-r['desired_yaw'])))
            frames+=28
            assert worst<2e-5,(scene,worst)
            geometries.append(dict(base=hex(main),scene=scene,frames=22,max_yaw_vs_desired_deg=math.degrees(worst)))
        for action in ('menu','item','vault','aim'):
            s=Camera(release,directory,address=main,rtld=rtld)
            s.warm()
            for k in range(8): before=s.render(raw=(22000,-12000))
            expected=before
            if action=='aim':
                s.put(s.p+0xb4,'f',-.8)
                for k in range(8):expected=s.render(action='aim')
                s.render(action='lower'); action_frames=9
            else:
                for k in range(3):s.render(action=action)
                action_frames=3
                if action=='vault':
                    s.seed_registers();s.u.reg_write(reg.UC_ARM64_REG_X19,s.p)
                    s.bounded(0x30ee18,0x30ee1c)
                    assert s.get(s.p+0x114,'I')==0
                s.put(s.g+0x1a8,'I',0);s.put(s.g+0x5090,'I',0);s.put(s.g+0x5094,'I',0)
                s.reset()
            released=action=='aim' and not baseline
            resumed=[s.render() for _ in range(24 if released else 16)]
            err=(abs(step(resumed[0]['yaw']-expected['yaw'])),abs(resumed[0]['pitch']-expected['pitch']))
            if released:
                # R6 lowers the held aim smoothly toward the character's
                # back over 18 time units, restoring the saved standing pitch.
                assert err[0]<.02 and err[1]<.025,(action,err)
                assert abs(step(resumed[-1]['yaw']-s.get(s.p+0xb4,'f')))<.02
                assert abs(resumed[-1]['held_pitch']-before['held_pitch'])<1e-6
            else:
                assert max(err)<.002,(action,err)
            assert resumed[-1]['flags']&16==0
            transitions.append(dict(base=hex(main),action=action,first_error_degrees=[math.degrees(v) for v in err],
                                    frames_after_release=len(resumed)))
            frames+=6+8+action_frames+len(resumed)
        for invert in (False,True):
            s=Camera(release,directory,address=main,rtld=rtld)
            before=s.warm(); sample=s.render(raw=(0,32767),invert=invert)
            change=sample['held_pitch']-before['held_pitch']
            assert abs(change-(-.035 if invert else .035))<2e-6,(invert,change)
            for _ in range(35):last=s.render(raw=(0,32767),invert=invert)
            assert last['held_pitch']==(-1 if invert else 1)
            held=s.render(invert=invert);assert held['held_pitch']==last['held_pitch']
            inversion.append(dict(base=hex(main),invert=invert,first_delta=change,held_at_limit=held['held_pitch']))
            frames+=43
        s=Camera(release,directory,address=main,rtld=rtld)
        before=s.warm();s.put(s.p+0xb4,'f',step(before['yaw']-math.pi));s.want_sprint=True
        active_frame=None
        for k in range(34):
            latest=s.render(left=(0,-32767))
            if s.get(s.autostate,'I')==2 and active_frame is None:active_frame=k+1
        assert active_frame in (30,31),(active_frame,s.get(s.autostate,'I'))
        prior=bytes(s.u.mem_read(s.autostate,0x30))
        latest=s.render(left=(0,-32767),raw=(21000,1000),stale=None if baseline else prior)
        assert s.get(s.autostate,'I')==0,('manual recenter take-over',s.get(s.autostate,'I'))
        automatic.append(dict(base=hex(main),activation_frame=active_frame,manual_cleared_same_frame=True,
                              forced_stale_eligibility=not baseline))
        frames+=41
        for route,selector in [('left',0),('right_remapped',0),('suppressed_swap',0),('suppressed_input',0),('right',1)]:
            s=Camera(release,directory,address=main,rtld=rtld)
            before=s.warm()
            raw=(30000,3000); left=(-3750,24500); alt=(17,-29)
            end=s.render(raw=raw,left=left,route=route,alt=alt,selector=selector)
            if route=='right_remapped':
                # G+5099 bit7 is also the existing ordinary-camera exclusion
                # at G+5098 bit15. Native look owns this special state.
                assert s.get(s.state+4,'I')==0 and s.get(s.pitch_state+4,'I')==0
                pair=(0,0); x=y=0.
            elif baseline:
                pair=alt if selector else end['mid']
                calc=lambda v:math.copysign((min(abs(v),63)/63)**2,v) if abs(v)>12 else 0.
                x,y=[calc(v) for v in pair]
            else:
                if selector: pair=tuple(int(v*32767/63) for v in alt)
                elif route=='left': pair=left
                elif route.startswith('suppressed'): pair=(0,0)
                else:pair=raw
                _,x,y=reference.expected(*pair,32767)
            actual=(step(end['base_yaw']-before['base_yaw']),end['held_pitch']-before['held_pitch'])
            assert abs(actual[0]+.06*x)<2e-6 and abs(actual[1]-.035*y)<2e-6,(route,selector,end['mid'],pair,actual,x,y)
            routes.append(dict(base=hex(main),route=route,selector=selector,mid=end['mid'],delta=actual))
            frames+=7
    release.assert_unchanged()
    island_sha=sha((directory/'r4-islands.json').read_bytes())
    assert island_sha==release.manifest['r4_islands']['map_sha256']
    result=dict(passed=True,actual_ips=True,hardware_verified=False,version='R5' if baseline else 'R6',actual_package=release.meta,
                source_sha256=release.manifest['assembly_sha256'],script_sha256=sha(Path(__file__).read_bytes()),
                math_oracle_sha256=sha((HERE/'right-r6-radial-test.py').read_bytes()),
                island_map_sha256=island_sha,frames=frames,normal=rows,
                terrain=geometries,transitions=transitions,invert_limits=inversion,auto=automatic,native_routes=routes,
                limits=['Npad IPC packets, chosen environment calls, and collision surfaces are supplied by fixtures.',
                        'Native HID normalizers, descriptor/MID conversion, optional swap/suppression, input continuation, native PAD copy, camera prefix, collision and final publication execute. Between selected entry points the harness schedules calls and provides Npad, button and alternate-mode inputs.',
                        'Low-level OS scheduling, live controller noise, true room meshes, and aim-mode polymorphic producer require hardware.'])
    name='right-r5-camera-baseline-results.json' if baseline else 'right-r6-camera-actual-results.json'
    (HERE/name).write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,frames=frames,normal=len(rows),terrain=len(geometries),transitions=len(transitions),auto=len(automatic),manifest=release.meta['manifest_sha256'])))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--baseline-r5',action='store_true')
    run(parser.parse_args().baseline_r5)
