"""Read-only implementation review; writes only its JSON/TXT review evidence.
Reassembles in memory and executes current SDK gate-failure reset paths.
No layout builder invocation, binary rewrite, deployment, or device access.
"""
from pathlib import Path
import sys,json,hashlib,struct,math
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from keystone import Ks,KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_CODE
from unicorn.arm64_const import *
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM

ROOT=Path(__file__).parent
def sha(b):return hashlib.sha256(b).hexdigest()
sy=json.loads((ROOT/'integrated-sdk-symbols.json').read_text())
mi=json.loads((ROOT/'integrated-main-symbols.json').read_text())
su=json.loads((ROOT/'integrated-subsdk0-symbols.json').read_text())
sources={name:(ROOT/name).read_bytes() for name in [
    'build_layout.py','asm_util.py','shared-main.S','camera-p3.S','pitch-mainbridge.S',
    'bridges-main.S','gyro-main.S','gyro-sdk.S','input-sdk.S','pitch-sdk.S',
    'follow-sdk-bridge.S','aim-subsdk.S','moving-aim.S','follow-subsdk.S','framing-main.S']}
def asm(names,origin,aliases):
    lines=[f'.equ {k},{v}' for k,v in aliases.items()]
    for name in names:
        source=sources[name].decode().replace('\r\n','\n')
        framing=sources['framing-main.S'].decode().replace('\r\n','\n')
        source=source.replace('// INSERT_R1_FRAMING',framing.replace(
            'b camera_pose_done\nframing_depth:','b camera_follow\nframing_depth:'))
        for raw in source.splitlines():
            s=raw.split('//')[0].strip()
            if not s or s.startswith(('.text','.global','.p2align')):continue
            if s.startswith('MAIN '):
                reg,off,base=[v.strip() for v in s[5:].split(',')];off=int(off,0)
                if 0<=off<=0xffffff and reg!=base:
                    lines.extend([f'add {reg},{base},#{off>>12},lsl#12',f'add {reg},{reg},#{off&4095}'])
                else:
                    lines.extend([f'movz {reg},#{off&65535}',f'movk {reg},#{off>>16},lsl#16',f'add {reg},{base},{reg}'])
            else:lines.append(s)
    return bytes(Ks(KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN).asm('\n'.join(lines),addr=origin)[0])
ma={k:mi[k] for k in ['crm_atan2f','crm_cosf','crm_sinf','crm_calc_offset','follow_subsdk_delta','pitch_sdk_delta','follow_sdk_delta']}
sa={k:sy[k] for k in ['gyro_sdk_style','gyro_sdk_handles','gyro_sdk_start','gyro_sdk_stop','gyro_sdk_state','main_crm_gate','main_crm_wrap','follow_subsdk_delta']}
modules={};blobs={}
for name,origin,capacity,names,aliases in [
    ('main',0x655850,1968,['shared-main.S','camera-p3.S','pitch-mainbridge.S','bridges-main.S','gyro-main.S'],ma),
    ('sdk',0x4E7960,1696,['gyro-sdk.S','input-sdk.S','pitch-sdk.S','follow-sdk-bridge.S'],sa),
    ('subsdk0',0x3418C8,1848,['aim-subsdk.S','moving-aim.S','follow-subsdk.S'],{})]:
    code=asm(names,origin,aliases);existing=(ROOT/f'integrated-{name}.bin').read_bytes()
    assert code==existing,(name,'source and binary differ')
    assert len(code)<=capacity,(name,len(code),capacity)
    blobs[name]=existing
    modules[name]={'file':f'integrated-{name}.bin','origin':hex(origin),'bytes':len(code),
                   'capacity':capacity,'sha256':sha(code),'source_binary_exact':True}
assert mi['pitch_sdk_delta']==sy['pitch_sdk']-0x4E7960
assert mi['follow_sdk_delta']==sy['sdk_follow_bridge']-0x4E7960
assert mi['follow_subsdk_delta']==su['follow_camera']-su['aim_dispatch']
assert sy['sdk_input']==0x4E7960+516
assert blobs['sdk'][:516]==(ROOT.parent/'crm-p3-r1'/'integrated-sdk.bin').read_bytes()[:516]
assert sy['main_crm_gate']==mi['crm_gate'] and sy['main_crm_wrap']==mi['crm_wrap']
assert 0xB2C740-0x8B2FA0==0x2797A0
assert 0xB2C740+0xE0==0xB2C820
assert 0xB2C740+0xC4==0xB2C804 and 0xB2C740+0xEC==0xB2C82C
assert 0xB2C820-0x1C==0xB2C804
cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
instructions=list(cs.disasm(blobs['sdk'][sy['sdk_no_aim']-0x4E7960:sy['input_restore']-0x4E7960],sy['sdk_no_aim']))
stxr=next(i.address for i in instructions if i.mnemonic=='stxr')
mainbase=0x7100000000;sdkbase=0x7103000000
cases=[]
for name in ('lock_busy','stxr_failed','lock_acquired'):
    u=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
    u.mem_map(mainbase,0x2000000);u.mem_map(sdkbase+0x4E7000,0x2000)
    u.mem_write(sdkbase+0x4E7960,blobs['sdk'])
    state=mainbase+0xB2C740;inp=mainbase+0x124EC38;end=mainbase+0x260AA0
    def w32(a,v):u.mem_write(a,struct.pack('<I',v))
    def r32(a):return struct.unpack('<I',u.mem_read(a,4))[0]
    lock=1 if name=='lock_busy' else 0
    w32(state,lock);w32(mainbase+0xB2C804,1);w32(mainbase+0xB2C82C,1)
    for n,v in [(24,inp),(25,mainbase),(26,0),(27,0),(28,16)]:
        u.reg_write(globals()[f'UC_ARM64_REG_X{n}'],v)
    counters={'gate_calls':0,'forced_stxr_failures':0,'instructions':0}
    def hook(uc,pc,size,data):
        counters['instructions']+=1
        if pc==mainbase+mi['crm_gate']:
            counters['gate_calls']+=1
            # Explicitly stub only the gate outcome; execute actual SDK logic.
            uc.reg_write(UC_ARM64_REG_X0,0)
            uc.reg_write(UC_ARM64_REG_X1,mainbase+0x1820000)
            uc.reg_write(UC_ARM64_REG_PC,uc.reg_read(UC_ARM64_REG_LR))
        elif pc==sdkbase+stxr and name=='stxr_failed':
            counters['forced_stxr_failures']+=1
            uc.reg_write(UC_ARM64_REG_W9,1);uc.reg_write(UC_ARM64_REG_PC,pc+4)
        elif pc==end:uc.emu_stop()
    u.hook_add(UC_HOOK_CODE,hook)
    u.emu_start(sdkbase+sy['sdk_no_aim'],end,count=1000)
    assert u.reg_read(UC_ARM64_REG_PC)==end
    assert r32(mainbase+0xB2C804)==r32(mainbase+0xB2C82C)==0
    assert r32(state)==lock
    assert counters['gate_calls']==1
    assert counters['forced_stxr_failures']==(1 if name=='stxr_failed' else 0)
    cases.append({'name':name,'passed':True,'pitch_valid':0,'follow_valid':0,
                  'initial_lock':lock,'final_lock':r32(state),**counters})

# R2: execute actual producer -> actual ordinary gate -> SDK invalidation.
# No imported game routine is reached on move6 fixtures; no gate stub here.
subbase=0x7106000000
def fixture(move=6,phase=4,sub=0,held=False,lock=0,menu=False):
    u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);u.mem_map(mainbase,0x2000000)
    u.mem_map(sdkbase+0x4E7000,0x2000);u.mem_map(subbase+0x341000,0x2000)
    for b,org,name in ((mainbase,0x655850,'main'),(sdkbase,0x4E7960,'sdk'),(subbase,0x3418C8,'subsdk0')):
        u.mem_write(b+org,blobs[name])
    p=mainbase+0x1810000;g=mainbase+0x1820000;inp=mainbase+0x124EC38
    state=mainbase+0xB2C740;stack=mainbase+0x1E00000
    def put(a,fmt,*v):u.mem_write(a,struct.pack('<'+fmt,*v))
    def get(a,fmt):return struct.unpack('<'+fmt,u.mem_read(a,struct.calcsize('<'+fmt)))[0]
    put(mainbase+0x113B398,'Q',p);put(mainbase+0xB1AE08,'Q',g)
    put(mainbase+0x113176C,'B',0xA);put(mainbase+0x1265A28,'Q',mainbase+0x31CC60)
    put(p+0x114,'4B',0,move,phase,sub);put(inp+0x18,'Q',3|(16 if held else 0))
    put(p+0x938,'Q',p+0x1000);put(p+0x1038,'Q',p+0x2000)
    put(p+0x352,'H',0x300);put(p+0x348,'f',100)
    put(g+0x5090,'I',1<<18 if menu else 0);put(g+0xA4,'f',1)
    put(state,'I',lock);put(mainbase+0xB2C804,'I',1);put(mainbase+0xB2C82C,'I',1)
    put(mainbase+0xB2C7A0,'Q',sdkbase+0x4E7960)
    put(mainbase+0xB2C7A8,'Q',subbase+su['aim_dispatch'])
    put(mainbase+0xB2C7D8,'Q',p);put(mainbase+0xB2C7E0,'I',10)
    u.reg_write(UC_ARM64_REG_SP,stack)
    for n,v in [(18,0x18181818),(19,mainbase+0x124E9C8),(24,inp),(25,mainbase),(26,0),(27,0),(28,3|(16 if held else 0))]:
        u.reg_write(globals()[f'UC_ARM64_REG_X{n}'],v)
    return u,p,g,inp,state,stack,put,get

reload_cases=[]
reload_specs=[(f'reload_sub{sub}_held{int(held)}_lock{lock}',4,sub,held,lock,False,True)
    for sub in range(4) for held in (False,True) for lock in (0,1)]
reload_specs += [('invalid_reload_sub4',4,4,False,1,False,False),
                 ('invalid_other_phase3',3,0,False,1,False,False),
                 ('invalid_other_phase5',5,0,False,0,False,False),
                 ('invalid_reload_menu',4,0,False,1,True,False)]
for name,phase,sub,held,lock,menu,publishes in reload_specs:
    u,p,g,inp,state,stack,put,get=fixture(phase=phase,sub=sub,held=held,lock=lock,menu=menu)
    end=mainbase+0x260AA0;events=[]
    def hook(uc,pc,size,data):
        if pc==subbase+su['aim_produce']:events.append('producer')
        if pc==mainbase+mi['crm_gate']:events.append('ordinary_gate')
        if pc==end:uc.emu_stop()
    handle=u.hook_add(UC_HOOK_CODE,hook)
    u.emu_start(sdkbase+sy['sdk_input'],end,count=3000)
    assert u.reg_read(UC_ARM64_REG_PC)==end and events==['producer','ordinary_gate'],(name,events)
    assert get(mainbase+0xB2C7D8,'Q')==(p if publishes else 0),name
    assert get(mainbase+0xB2C804,'I')==get(mainbase+0xB2C82C,'I')==0,name
    assert get(state,'I')==lock and u.reg_read(UC_ARM64_REG_SP)==stack
    assert u.reg_read(UC_ARM64_REG_X18)==0x18181818
    u.hook_del(handle)
    # Actual mode2 pointer consumer must accept precisely the published reload.
    finish=mainbase+0x1F00000
    u.reg_write(UC_ARM64_REG_X0,2);u.reg_write(UC_ARM64_REG_X1,mainbase);u.reg_write(UC_ARM64_REG_X2,p)
    u.reg_write(UC_ARM64_REG_X12,0x12121212);u.reg_write(UC_ARM64_REG_LR,finish)
    u.reg_write(UC_ARM64_REG_S0,0x3ECCCCCD)
    u.emu_start(subbase+su['aim_dispatch'],finish,count=1000)
    expected=mainbase+0xB2C7C0 if publishes else 0
    assert u.reg_read(UC_ARM64_REG_X0)==expected,(name,'pointer consumer')
    assert u.reg_read(UC_ARM64_REG_X12)==0x12121212 and u.reg_read(UC_ARM64_REG_S0)==0x3ECCCCCD
    reload_cases.append({'name':name,'passed':True,'snapshot_published':publishes,
        'pointer_accepted':bool(expected),'pitch_valid':0,'follow_valid':0,'lock_preserved':lock,'events':events})

# R2: direct camera_return composition. Actual gate/orbit/follow bridge/follow
# execute; fresh follow state avoids the native inverse import on this path.
camera_cases=[]
for move,held in [(0,False),(6,False),(6,True)]:
    u,p,g,inp,state,stack,put,get=fixture(move=move,held=held)
    if move==0:put(inp+0x18,'Q',0)
    q=mainbase+0x1800000;out=stack+0x28;base=stack+0x58
    native=struct.pack('<11f',-470,1715,-615,-260,1630,-125,-200,1345,1525,0,45)
    u.mem_write(out,native);put(base,'12f',1,0,0,12,0,1,0,23,0,0,1,34)
    put(mainbase+0xB2C82C,'I',0)
    for n,v in [(20,p),(21,state),(22,base),(23,out),(24,q),(25,g)]:u.reg_write(globals()[f'UC_ARM64_REG_X{n}'],v)
    token=struct.unpack('<I',struct.pack('<f',.6))[0];u.reg_write(UC_ARM64_REG_S0,token)
    events=[];finish=mainbase+mi['camera_pose_done']
    def hook(uc,pc,size,data):
        if pc==mainbase+mi['crm_gate']:events.append('gate')
        if pc==mainbase+mi['camera_orbit_framing']:
            events.append('orbit');assert uc.reg_read(UC_ARM64_REG_S0)==token
        if pc==sdkbase+sy['sdk_follow_bridge']:events.append('sdk_follow')
        if pc==subbase+su['follow_camera']:
            events.append('sub_follow')
            args=[uc.reg_read(globals()[f'UC_ARM64_REG_X{i}']) for i in range(7)]
            assert args==[base,out,mainbase+0xB2C820,mainbase+0x2797A0,p,0,0],args
            assert uc.reg_read(UC_ARM64_REG_S0)==0x3F800000
        if pc==finish:uc.emu_stop()
    u.hook_add(UC_HOOK_CODE,hook);u.emu_start(mainbase+mi['camera_return'],finish,count=2000)
    assert u.reg_read(UC_ARM64_REG_PC)==finish
    if move==0:
        assert events==['gate','orbit','sdk_follow','sub_follow'],events
        actual=struct.unpack('<11f',u.mem_read(out,44))
        sine=struct.unpack('<f',struct.pack('<f',.65))[0]*struct.unpack('<f',struct.pack('<f',.6))[0]+struct.unpack('<f',struct.pack('<f',-.35))[0]
        radius=struct.unpack('<f',struct.pack('<I',0x453424E9))[0]
        assert abs(actual[1]-(1050-radius*sine))<.003 and actual[7]==1050
        assert bytes(u.mem_read(out+12,12))==native[12:24] and bytes(u.mem_read(out+36,8))==native[36:44]
    else:
        assert events==['gate'] and bytes(u.mem_read(out,44))==native,(move,held,events)
    for n,v in [(18,0x18181818),(20,p),(21,state),(22,base),(23,out),(24,q),(25,g)]:
        assert u.reg_read(globals()[f'UC_ARM64_REG_X{n}'])==v,(move,held,n)
    assert u.reg_read(UC_ARM64_REG_SP)==stack
    camera_cases.append({'move':move,'cam_mode':'A','held':held,'passed':True,'events':events,
                         'orbit_applied':move==0,'s0_token_preserved_by_gate':True})

pitch_path=ROOT/'pitch-local-check.json'
if not pitch_path.exists():pitch_path=ROOT.parent/'crm-p3-r1'/'pitch-local-check.json'
pitch=json.loads(pitch_path.read_text())
for name,digest in pitch['source_sha256'].items():assert digest==sha((ROOT/name).read_bytes()),name
# Reject evidence if implementation changed during this review run.
for name,data in sources.items():assert (ROOT/name).read_bytes()==data,name
for name,data in blobs.items():assert (ROOT/f'integrated-{name}.bin').read_bytes()==data,name
result={
    'status':'passed','passed':True,'blocking_findings':[],
    'modules':modules,'source_sha256':{n:sha(b) for n,b in sources.items()},
    'sdk_sampler_prefix_matches_r1':True,'sdk_input_entry_delta':516,
    'script_sha256':sha(Path(__file__).read_bytes()),
    'reset_test_cases':cases,'reset_case_count':len(cases),
    'reload_producer_reset_cases':reload_cases,'reload_case_count':len(reload_cases),
    'camera_token_orbit_follow_cases':camera_cases,'camera_case_count':len(camera_cases),
    'pitch_validation':{'file':str(pitch_path),'sha256':sha(pitch_path.read_bytes()),
        'inherited_unchanged_sources':pitch_path.parent!=ROOT,
        'case_count':pitch['case_count'],'game_calls':pitch['game_calls'],
        'real_native_instructions':pitch['real_native_instructions'],
        'pitch_bytes':pitch['pitch_bytes'],'bridge_bytes':pitch['bridge_bytes']},
    'reviewed_contracts':[
        'Both camera paths call pitch bridge; its s0 is actual 18520 usedBlend.',
        'Actual integer-only crm_gate preserves s0; orbit consumes it before follow replaces s0 with dt.',
        'Framing success branch targets camera_follow; invalid guards exit without mutating offsets.',
        'SDK/subsdk cached entry deltas match current symbol tables.',
        'Follow state=B2C820, inverse=main+2797A0, reset words=B2C804/B2C82C.',
        'Pitch invalid resets follow through w6; QFPS init and stale8 input epoch included.',
        'Gate failure clears independent valid words before P2 lock; busy/STXR failure cannot skip reset.',
        'Saved camera registers and AAPCS pitch/follow wrappers preserve P/base/out/QFPS/G across calls.',
        'MAIN offsets<=FFFFFF use two ADDs only for distinct base/destination; larger/alias fallback preserved.',
        'Actual reload phase4/sub0..3 unheld/held producer and pointer work in camA; ordinary move6 gate still rejects orbit.',
        'Invalid reload producer clears stale snapshot and SDK normal gate clears pitch/follow even under busy lock.'
    ],
    'scope':'Read-only source/binary review and actual SDK instruction execution at relocated main/SDK bases; only review artifacts written.',
    'limitations':[
        'Three isolated lock tests stub crm_gate failure; twenty reload reset tests execute actual producer/gates/consumer.',
        'STXR failure is injected; no true concurrent thread scheduler is emulated.',
        'A concurrent mode change after a gate or during initial capture remains a transitional-frame risk.',
        'Both hooks may stop then resume with same P and no init flag; epoch cannot prove all such intervals.',
        'No device, rendering or 18990 collision simulation; final framing, walls and speed require hardware verification.',
        'Native18520 pitch evidence is inherited only when both current pitch source hashes match the prior report; stage bit2=0 and API doubles apply.'
    ]
}
(ROOT/'r2-integration-review.json').write_text(json.dumps(result,indent=2)+'\n')
lines=['R2 final integration review: PASS','No unresolved blocking finding in reviewed call chain.','',
       'Implementation was not edited; layout builder was not invoked.','', 'Modules:']
for name,m in modules.items():lines.append(f"  {name}: {m['bytes']}/{m['capacity']} B; SHA256 {m['sha256']}; source/binary exact")
lines+=['','Reset execution:']
for c in cases:lines.append(f"  {c['name']}: PASS; pitch/follow valid 1 -> 0; lock {c['initial_lock']} -> {c['final_lock']}; {c['instructions']} instructions")
lines+=['',f'Reload producer/reset/consumer: {len(reload_cases)} actual-code cases PASS.']
for c in reload_cases:lines.append(f"  {c['name']}: snapshot/pointer={c['snapshot_published']}; pitch/follow cleared; lock preserved.")
lines+=['',f'Camera token/orbit/follow: {len(camera_cases)} actual-code cases PASS.']
for c in camera_cases:lines.append(f"  move{c['move']} camA held{c['held']}: {' -> '.join(c['events'])}; orbit={c['orbit_applied']}")
lines+=['',f"Pitch validation: {pitch['case_count']} cases, {pitch['game_calls']} actual18520 calls; pitch {pitch['pitch_bytes']} B, bridge {pitch['bridge_bytes']} B.",'', 'Reviewed contracts:']
lines+=['  '+s for s in result['reviewed_contracts']]
lines+=['','Limits:']+['  '+s for s in result['limitations']]
lines+=['','Source SHA256:']+[f'  {n}: {h}' for n,h in result['source_sha256'].items()]
lines+=['',f"Replay script SHA256: {result['script_sha256']}",
        'Replay: D:\\REA\\Tools\\python\\python.exe D:\\RE4\\work\\codex\\crm-p3-r2\\input-reset-review-test.py']
(ROOT/'r2-integration-review.txt').write_text('\n'.join(lines)+'\n')
print(json.dumps({'status':result['status'],'modules':modules,'reset_case_count':len(cases),'reload_case_count':len(reload_cases),'camera_case_count':len(camera_cases),'pitch_validation':result['pitch_validation']},indent=2))
