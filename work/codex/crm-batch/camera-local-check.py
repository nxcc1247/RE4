"""Local instruction execution checks; game/lib calls are explicit test doubles.
Does not validate runtime camera scheduling, collision, or hardware sign.
"""
from pathlib import Path
import math
import struct
import sys

sys.path.insert(0, r"D:\RE4\work\codex\pydeps")
from keystone import Ks, KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import *

ROOT = Path(__file__).parent
BASE, END = 0x655850, 0x700000
GATE, WRAP, ATAN, COS, SIN, ORIGINAL = 0x655800, 0x655820, 0x654090, 0x654050, 0x654060, 0x18520
STATE, QFPS, PLAYER, GLOBAL, INPUT, MODE = 0xB2C740, 0x1800000, 0x1810000, 0x1820000, 0x124EC38, 0x11C7D68
STACK = 0x1E00000
eq = "\n".join(f".equ {n},{a}" for n, a in [
    ("crm_gate", GATE), ("crm_wrap", WRAP), ("crm_atan2f", ATAN),
    ("crm_cosf", COS), ("crm_sinf", SIN), ("crm_calc_offset", ORIGINAL)])
code, _ = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN).asm(eq + "\n" + (ROOT / "camera.S").read_text(), addr=BASE)
u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
u.mem_map(0, 0x2000000)
u.mem_write(BASE, bytes(code))

def w32(a, v): u.mem_write(a, struct.pack("<I", v & 0xFFFFFFFF))
def r32(a): return struct.unpack("<I", u.mem_read(a, 4))[0]
def w64(a, v): u.mem_write(a, struct.pack("<Q", v))
def wf(a, v): u.mem_write(a, struct.pack("<f", v))
def rf(a): return struct.unpack("<f", u.mem_read(a, 4))[0]
def gets(reg): return struct.unpack("<f", struct.pack("<I", u.reg_read(reg)))[0]
def sets(reg, v): u.reg_write(reg, struct.unpack("<I", struct.pack("<f", v))[0])
def close(a, b): assert abs(a-b) < 3e-6, (a,b)

w64(0xB25DD0, MODE)
w64(0xB25DA8, INPUT)
w32(MODE, 0)
wf(GLOBAL+0xA4, 1.0)
for p, v in [(0x14C,0),(0x154,0),(0x158,math.sin(.4)),(0x160,math.cos(.4))]: wf(GLOBAL+p,v)
gate_ok = True
calls = []
def hook(uc, pc, size, _):
    if pc == END:
        uc.emu_stop()
        return
    if pc == GATE:
        uc.reg_write(UC_ARM64_REG_X0, PLAYER if gate_ok else 0)
        uc.reg_write(UC_ARM64_REG_X1, GLOBAL)
    elif pc == WRAP:
        sets(UC_ARM64_REG_S0, (gets(UC_ARM64_REG_S0)+math.pi) % (2*math.pi)-math.pi)
    elif pc == ATAN:
        sets(UC_ARM64_REG_S0, math.atan2(gets(UC_ARM64_REG_S0), gets(UC_ARM64_REG_S1)))
    elif pc == COS:
        sets(UC_ARM64_REG_S0, math.cos(gets(UC_ARM64_REG_S0)))
    elif pc == SIN:
        sets(UC_ARM64_REG_S0, math.sin(gets(UC_ARM64_REG_S0)))
    elif pc == ORIGINAL:
        assert uc.reg_read(UC_ARM64_REG_X0) == QFPS
        assert uc.reg_read(UC_ARM64_REG_X1) == STACK+0x28
        calls.append((rf(QFPS+0x274),r32(STATE)))
        # Exercise caller-saved clobbers; x0 result is not used by 18990.
        for n in range(19): uc.reg_write(globals()[f"UC_ARM64_REG_X{n}"], 0xDEAD0000+n)
        for n in range(8): sets(globals()[f"UC_ARM64_REG_S{n}"], 123+n)
    else:
        return
    uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR))

u.hook_add(UC_HOOK_CODE, hook)
preserved = {globals()[f"UC_ARM64_REG_X{n}"]:0xAA0000+n for n in range(21,30)}
preserved.update({UC_ARM64_REG_X19:QFPS,UC_ARM64_REG_X20:PLAYER})
preserved.update({globals()[f"UC_ARM64_REG_D{n}"]:0x3FF0000000000000+n for n in range(8,16)})
def run(yaw=.2, raw=0, epoch=None, original=.05, mode=0, zero_base=False):
    if epoch is not None: w32(STATE+0x1C,epoch)
    w32(MODE,mode)
    u.mem_write(INPUT+8,bytes([raw & 255]))
    u.mem_write(INPUT+0xC0,bytes([raw & 255]))
    c,s=math.cos(yaw),math.sin(yaw)
    m=[c,0,s,12, 0,1,0,23, -s,0,c,34]
    if zero_base: m[2]=m[10]=0
    u.mem_write(STACK+0x58,struct.pack("<12f",*m))
    wf(QFPS+0x274,original)
    for reg,value in preserved.items(): u.reg_write(reg,value)
    u.reg_write(UC_ARM64_REG_X0,QFPS)
    u.reg_write(UC_ARM64_REG_X1,STACK+0x28)
    u.reg_write(UC_ARM64_REG_SP,STACK)
    u.reg_write(UC_ARM64_REG_LR,END)
    before=len(calls)
    u.emu_start(BASE,END,count=10000)
    assert len(calls)==before+1
    for reg,value in preserved.items(): assert u.reg_read(reg)==value,(reg,value,u.reg_read(reg))
    assert u.reg_read(UC_ARM64_REG_SP)==STACK
    assert u.reg_read(UC_ARM64_REG_LR)==END
    if math.isnan(original): assert math.isnan(rf(QFPS+0x274))
    elif math.isinf(original): assert rf(QFPS+0x274)==original
    else: close(rf(QFPS+0x274),original)
    out=struct.unpack("<12f",u.mem_read(STACK+0x58,48))
    for n in [3,4,5,6,7,11]: close(out[n],m[n])
    return math.atan2(out[2],out[10])

run(epoch=1)
assert r32(STATE+4)==1
close(rf(STATE+0x10),.4);close(rf(STATE+0x14),.2);close(rf(STATE+0x18),.05)
close(run(yaw=1.0,epoch=2,original=.2),.2)
close(calls[-1][0],.05);assert calls[-1][1]==0
close(run(yaw=1.5,raw=63,epoch=3),.14)
close(rf(STATE+0x10),.34)
close(run(yaw=-1.5,raw=-63,epoch=4,mode=1),.2)
close(rf(STATE+0x10),.4)
wf(GLOBAL+0xA4,10)
close(run(raw=127,epoch=5),.02)
wf(GLOBAL+0xA4,-1)
close(run(raw=63,epoch=6),.02)
wf(GLOBAL+0xA4,1)
for _ in range(8): run()
assert r32(STATE+4)==0 and r32(STATE+0x24)==8
run();assert r32(STATE+4)==0 and r32(STATE+0x24)==8
run(epoch=7);assert r32(STATE+4)==1
# Original QFPS initialization flag: preserve this byte, skip base rotation,
# clear only private valid. Emulate the game's later 19E0C clear before recapture.
u.mem_write(QFPS+0x222,b"\x01")
close(run(yaw=1.2,epoch=8),1.2)
assert r32(STATE+4)==0 and u.mem_read(QFPS+0x222,1)==b"\x01"
u.mem_write(QFPS+0x222,b"\x00")
close(run(yaw=1.2,epoch=9),1.2)
assert r32(STATE+4)==1
close(rf(STATE+0x14),1.2)
close(rf(STATE+0x10),.4)
w32(STATE,1);run(epoch=8);assert r32(STATE)==1
w32(STATE,0)
gate_ok=False;run(epoch=9);assert r32(STATE+4)==0 and r32(STATE)==0
gate_ok=True
run(epoch=10,raw=63);assert r32(STATE+4)==0
run(epoch=11,zero_base=True);assert r32(STATE+4)==0
wf(GLOBAL+0x158,0);wf(GLOBAL+0x160,0)
run(epoch=12);assert r32(STATE+4)==0
wf(GLOBAL+0x158,math.nan)
run(epoch=13);assert r32(STATE+4)==0
wf(GLOBAL+0x158,math.sin(.4));wf(GLOBAL+0x160,math.cos(.4))
run(epoch=14,original=math.inf);assert r32(STATE+4)==0
run(epoch=15);assert r32(STATE+4)==1
wf(GLOBAL+0xA4,math.nan)
run(epoch=16,raw=63);assert r32(STATE+4)==0 and r32(STATE)==0
print(f"PASS: {len(code)} bytes; {len(calls)} camera invocations; ABI, temporary yaw restore, "
      "orbit/deadzone/clamp, stale latch, initialization reset/recapture, "
      "gate/lock fallback, NaN/Inf/zero vectors")
