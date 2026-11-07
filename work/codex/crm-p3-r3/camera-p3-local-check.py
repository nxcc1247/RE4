"""Execute P3 candidate with the real P2 crm_gate and stubbed game/math calls.
This checks the local 18520 -> wrapper -> 18990 data contract, not game collision.
No deployment, device IO, or changes to P2.
"""
from pathlib import Path
import hashlib, json, math, struct, sys
sys.path.insert(0,r"D:\RE4\work\codex\pydeps")
from keystone import Ks,KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_CODE
from unicorn.arm64_const import *

ROOT=Path(__file__).parent
P2=ROOT.parent/"crm-p2"
BASE,END=0x655850,0x700000
GATE,WRAP,ATAN,COS,SIN,ORIGINAL=0x654800,0x655820,0x654090,0x654050,0x654060,0x18520
STATE,QFPS,PLAYER,GLOBAL,INPUT,MODE=0xB2C740,0x1800000,0x1810000,0x1820000,0x124EC38,0x11C7D68
STACK=0x1E00000
CAM_MODE=0x113176C
eq="\n".join(f".equ {n},{a}" for n,a in [("crm_gate",GATE),("crm_wrap",WRAP),
    ("crm_atan2f",ATAN),("crm_cosf",COS),("crm_sinf",SIN),("crm_calc_offset",ORIGINAL)])
ks=Ks(KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN)
source=(ROOT/"camera-p3.S").read_text()
p2_source=(P2/"camera.S").read_text()
p2_hash=hashlib.sha256((P2/"camera.S").read_bytes()).hexdigest()
code=bytes(ks.asm(eq+"\n"+source,addr=BASE)[0])
oldcode=bytes(ks.asm(eq+"\n"+p2_source,addr=BASE)[0])
input_source=(P2/"input.S").read_text()
gate_source=input_source.split("crm_gate:\n",1)[1].split("crm_wrap:\n",1)[0]
gate_code=bytes(ks.asm("crm_gate:\n"+gate_source,addr=GATE)[0])
EVIDENCE=struct.pack("<11f",-470,1715,-615,-260,1630,-125,-200,1345,1525,0.37,45.0)
EXPECTED=struct.pack("<11f",-496.25,1825.625,-676.25,-260,1730,-125,-200,1445,1525,0.37,45.0)
cases=[]

def execute(name, *, valid=0, lock=0, epoch=1, stale=0, initflag=0,
            aim=False, menu=False, mode=0xA, identity=False, raw=0,
            nan_direction=False, menu_after_original=False, held=.05):
    u=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
    u.mem_map(0,0x2000000)
    u.mem_write(BASE,code);u.mem_write(GATE,gate_code)
    def w32(a,v):u.mem_write(a,struct.pack("<I",v & 0xFFFFFFFF))
    def r32(a):return struct.unpack("<I",u.mem_read(a,4))[0]
    def w64(a,v):u.mem_write(a,struct.pack("<Q",v))
    def wf(a,v):u.mem_write(a,struct.pack("<f",v))
    def rf(a):return struct.unpack("<f",u.mem_read(a,4))[0]
    def gets(reg):return struct.unpack("<f",struct.pack("<I",u.reg_read(reg)))[0]
    def sets(reg,v):u.reg_write(reg,struct.unpack("<I",struct.pack("<f",v))[0])
    w64(0x113B398,PLAYER+0x1000 if identity else PLAYER)
    w64(0xB1AE08,GLOBAL)
    w64(0xB25DD0,MODE);w64(0xB25DA8,INPUT)
    w32(MODE,0);u.mem_write(CAM_MODE,bytes([mode]))
    w64(INPUT+0x18,16 if aim else 0)
    w32(GLOBAL+0x5090,(1<<18) if menu else 0)
    wf(GLOBAL+0xA4,1)
    wf(GLOBAL+0x158,math.nan if nan_direction else math.sin(.4))
    wf(GLOBAL+0x160,math.cos(.4))
    w32(STATE,lock);w32(STATE+4,valid);w64(STATE+8,PLAYER)
    wf(STATE+0x10,.4);wf(STATE+0x14,.2);wf(STATE+0x18,held)
    w32(STATE+0x1C,epoch);w32(STATE+0x20,epoch if stale else 0);w32(STATE+0x24,stale)
    u.mem_write(QFPS+0x222,bytes([initflag]));wf(QFPS+0x274,.2)
    u.mem_write(INPUT+8,bytes([raw & 255]))
    c,s=math.cos(.8),math.sin(.8)
    original_matrix=struct.pack("<12f",c,0,s,12,0,1,0,23,-s,0,c,34)
    u.mem_write(STACK+0x58,original_matrix)
    u.mem_write(STACK+0x20,b"PREMARK!");u.mem_write(STACK+0x54,b"POST")
    saved={globals()[f"UC_ARM64_REG_X{n}"]:0xAA0000+n for n in range(21,30)}
    saved.update({UC_ARM64_REG_X19:QFPS,UC_ARM64_REG_X20:PLAYER})
    saved.update({globals()[f"UC_ARM64_REG_D{n}"]:0x3FF0000000000000+n for n in range(8,16)})
    for reg,v in saved.items():u.reg_write(reg,v)
    u.reg_write(UC_ARM64_REG_X0,QFPS);u.reg_write(UC_ARM64_REG_X1,STACK+0x28)
    u.reg_write(UC_ARM64_REG_SP,STACK);u.reg_write(UC_ARM64_REG_LR,END)
    calls=[];gate_reads=[]
    def hook(uc,pc,size,_):
        if pc==END:uc.emu_stop();return
        if pc==GATE:
            gate_reads.append((r32(STATE),rf(QFPS+0x274)))
            return # Execute actual gate instructions.
        if pc==WRAP:sets(UC_ARM64_REG_S0,(gets(UC_ARM64_REG_S0)+math.pi)%(2*math.pi)-math.pi)
        elif pc==ATAN:sets(UC_ARM64_REG_S0,math.atan2(gets(UC_ARM64_REG_S0),gets(UC_ARM64_REG_S1)))
        elif pc==COS:sets(UC_ARM64_REG_S0,math.cos(gets(UC_ARM64_REG_S0)))
        elif pc==SIN:sets(UC_ARM64_REG_S0,math.sin(gets(UC_ARM64_REG_S0)))
        elif pc==ORIGINAL:
            assert uc.reg_read(UC_ARM64_REG_X0)==QFPS
            assert uc.reg_read(UC_ARM64_REG_X1)==STACK+0x28
            calls.append((rf(QFPS+0x274),r32(STATE)))
            uc.mem_write(STACK+0x28,EVIDENCE)
            if menu_after_original:w32(GLOBAL+0x5090,1<<18)
            for n in range(19):uc.reg_write(globals()[f"UC_ARM64_REG_X{n}"],0xDEAD0000+n)
            for n in range(8):sets(globals()[f"UC_ARM64_REG_S{n}"],123+n)
        else:return
        uc.reg_write(UC_ARM64_REG_PC,uc.reg_read(UC_ARM64_REG_LR))
    u.hook_add(UC_HOOK_CODE,hook)
    u.emu_start(BASE,END,count=15000)
    assert len(calls)==1,(name,calls)
    for reg,v in saved.items():assert u.reg_read(reg)==v,(name,reg)
    assert u.reg_read(UC_ARM64_REG_SP)==STACK and u.reg_read(UC_ARM64_REG_LR)==END
    assert abs(rf(QFPS+0x274)-.2)<1e-7,name
    assert r32(STATE)==lock,name
    # Every path reaches a scope gate AFTER original calc_offset and yaw restore.
    assert gate_reads and abs(gate_reads[-1][1]-.2)<1e-7,name
    allowed=not (aim or menu or mode!=0xA or identity or menu_after_original)
    output=bytes(u.mem_read(STACK+0x28,0x2C))
    assert output==(EXPECTED if allowed else EVIDENCE),(name,struct.unpack("<11f",output))
    assert output[0x24:0x2C]==EVIDENCE[0x24:0x2C],name
    assert u.mem_read(STACK+0x20,8)==b"PREMARK!" and u.mem_read(STACK+0x54,4)==b"POST",name
    cases.append({"name":name,"pose_applied":allowed,"game_calls":len(calls),"gate_calls":len(gate_reads),"lock":lock})

execute("normal_existing_pin",valid=1)
execute("normal_capture")
execute("invalid_pin_epoch_zero",epoch=0)
execute("invalid_pin_stale",valid=1,stale=8)
execute("invalid_pin_initflag",valid=1,initflag=1)
execute("invalid_pin_raw_not_center",raw=63)
execute("invalid_pin_nan_camera",nan_direction=True)
execute("lock_busy",valid=1,lock=1)
execute("lock_busy_invalid",lock=1,epoch=0)
execute("aim_rejected",valid=1,aim=True)
execute("menu_rejected",valid=1,menu=True)
execute("aim_lock_busy",valid=1,aim=True,lock=1)
execute("menu_lock_busy",valid=1,menu=True,lock=1)
execute("mode_11_rejected",valid=1,mode=0x11)
execute("changed_player_rejected",valid=1,identity=True)
execute("menu_begins_during_original",valid=1,menu_after_original=True)
assert hashlib.sha256((P2/"camera.S").read_bytes()).hexdigest()==p2_hash
result={"candidate_bytes":len(code),"p2_bytes":len(oldcode),"added_bytes":len(code)-len(oldcode),
        "p2_source_sha256":p2_hash,"candidate_source_sha256":hashlib.sha256(source.encode()).hexdigest(),
        "real_gate_source":"crm-p2/input.S:crm_gate","cases":cases,
        "limitations":"Original 18520 and math imports are stubs; collision/rendering are not emulated."}
(ROOT/"camera-p3-local-check.json").write_text(json.dumps(result,indent=2)+"\n")
print(f"PASS: {len(cases)} cases; P2 {len(oldcode)} B -> P3 {len(code)} B (+{len(code)-len(oldcode)}); actual gate, ABI, pose shape, roll/FOV, lock and temporary yaw restoration")
