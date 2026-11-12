"""Read-only implementation review; writes only its JSON/TXT review evidence.
Reassembles in memory and executes current SDK gate-failure reset paths.
No layout builder invocation, binary rewrite, deployment, or device access.
"""
from pathlib import Path
import sys,json,hashlib,struct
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

pitch=json.loads((ROOT/'pitch-local-check.json').read_text())
for name,digest in pitch['source_sha256'].items():assert digest==sha((ROOT/name).read_bytes()),name
# Reject evidence if implementation changed during this review run.
for name,data in sources.items():assert (ROOT/name).read_bytes()==data,name
for name,data in blobs.items():assert (ROOT/f'integrated-{name}.bin').read_bytes()==data,name
result={
    'status':'passed','passed':True,'blocking_findings':[],
    'modules':modules,'source_sha256':{n:sha(b) for n,b in sources.items()},
    'script_sha256':sha(Path(__file__).read_bytes()),
    'reset_test_cases':cases,'reset_case_count':len(cases),
    'pitch_validation':{'file':'pitch-local-check.json','sha256':sha((ROOT/'pitch-local-check.json').read_bytes()),
        'case_count':pitch['case_count'],'game_calls':pitch['game_calls'],
        'real_native_instructions':pitch['real_native_instructions'],
        'pitch_bytes':pitch['pitch_bytes'],'bridge_bytes':pitch['bridge_bytes']},
    'reviewed_contracts':[
        'Both camera paths call pitch bridge; its s0 is actual 18520 usedBlend.',
        'Integer-only crm_gate preserves s0; framing consumes it before follow replaces s0 with dt.',
        'Framing success branch targets camera_follow; invalid guards exit without mutating offsets.',
        'SDK/subsdk cached entry deltas match current symbol tables.',
        'Follow state=B2C820, inverse=main+2797A0, reset words=B2C804/B2C82C.',
        'Pitch invalid resets follow through w6; QFPS init and stale8 input epoch included.',
        'Gate failure clears independent valid words before P2 lock; busy/STXR failure cannot skip reset.',
        'Saved camera registers and AAPCS pitch/follow wrappers preserve P/base/out/QFPS/G across calls.'
    ],
    'scope':'Read-only source/binary review and actual SDK instruction execution at relocated main/SDK bases; only review artifacts written.',
    'limitations':[
        'Reset tests stub crm_gate to return failure; they do not emulate native aim/menu input production.',
        'STXR failure is injected; no true concurrent thread scheduler is emulated.',
        'A concurrent mode change after a gate or during initial capture remains a transitional-frame risk.',
        'Both hooks may stop then resume with same P and no init flag; epoch cannot prove all such intervals.',
        'No device, rendering or 18990 collision simulation; final framing, walls and speed require hardware verification.',
        'Native18520 pitch tests use stage bit2=0 table path and stub memcpy/roomID/sin/cos APIs.'
    ]
}
(ROOT/'r1-integration-review.json').write_text(json.dumps(result,indent=2)+'\n')
lines=['R1 final integration review: PASS','No unresolved blocking finding in reviewed call chain.','',
       'Implementation was not edited; layout builder was not invoked.','', 'Modules:']
for name,m in modules.items():lines.append(f"  {name}: {m['bytes']}/{m['capacity']} B; SHA256 {m['sha256']}; source/binary exact")
lines+=['','Reset execution:']
for c in cases:lines.append(f"  {c['name']}: PASS; pitch/follow valid 1 -> 0; lock {c['initial_lock']} -> {c['final_lock']}; {c['instructions']} instructions")
lines+=['',f"Pitch validation: {pitch['case_count']} cases, {pitch['game_calls']} actual18520 calls; pitch {pitch['pitch_bytes']} B, bridge {pitch['bridge_bytes']} B.",'', 'Reviewed contracts:']
lines+=['  '+s for s in result['reviewed_contracts']]
lines+=['','Limits:']+['  '+s for s in result['limitations']]
lines+=['','Source SHA256:']+[f'  {n}: {h}' for n,h in result['source_sha256'].items()]
lines+=['',f"Replay script SHA256: {result['script_sha256']}",
        'Replay: D:\\REA\\Tools\\python\\python.exe D:\\RE4\\work\\codex\\crm-p3-r1\\input-reset-review-test.py']
(ROOT/'r1-integration-review.txt').write_text('\n'.join(lines)+'\n')
print(json.dumps({'status':result['status'],'modules':modules,'reset_test_cases':cases,'pitch_validation':result['pitch_validation']},indent=2))
