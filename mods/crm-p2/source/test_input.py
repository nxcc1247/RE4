"""Assemble and emulate input.S only. Does not construct or deploy an IPS.

The existing atan2f import is replaced by a hostile but ABI-conforming stub:
caller-saved GPRs/FP lanes and v8..v15 high halves are deliberately destroyed.
This verifies preservation that a high-level numeric model cannot establish.
"""
import math
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).parents[1] / "pydeps"))
from keystone import Ks, KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ
from unicorn import arm64_const as R
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

BASE = 0x655850
RESUME = 0x260AA0
STATE = 0xB2C740
PLAYER = 0x2000000
GLOBAL = 0x2100000
MID = 0x124E9C8
INPUT = 0x124EC38
STACK = 0x3008000
OLD = 0x123456789ABCDEF0
PI = struct.unpack("<f", bytes.fromhex("db0f4940"))[0]
TAU = struct.unpack("<f", bytes.fromhex("db0fc940"))[0]


def f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


def wrap(x):
    x = f32(x - f32(math.trunc(f32(x / TAU)) * TAU))
    if x > PI:
        x = f32(x - TAU)
    elif x < -PI:
        x = f32(x + TAU)
    return x


def bits(f):
    return struct.unpack("<I", struct.pack("<f", f))[0]


source = Path(__file__).with_name("input.S").read_text()
assembly = "\n".join(re.sub(r"//.*", "", line) for line in source.splitlines()
                     if not line.lstrip().startswith((".text", ".global", ".p2align")))
assembly += "\n.quad input_hook\n.quad crm_gate\n.quad crm_wrap\n"
blob = bytes(Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN).asm(assembly, BASE)[0])
HOOK, GATE, WRAP = struct.unpack("<QQQ", blob[-24:])
blob = blob[:-24]
assert HOOK == BASE
assert len(blob) <= 1100
insns = list(Cs(CS_ARCH_ARM64, CS_MODE_ARM).disasm(blob, BASE))
stxr_address = next(i.address for i in insns if i.mnemonic == "stxr")
original = Path(r"D:\RE4\game\main_102_flat.bin").read_bytes()
assert original[0x260A9C:0x260AA0] == bytes.fromhex("090b40f9")


def run_case(name, *, axes=(40, 40), held=0x40 | 5, yaw=0.4, cam=1.0,
             dt=1.0, gate_change=None, valid=1, foreign=False, lock=0,
             stxr_fail=False, epoch=10, cached_cam=-2.0, view_vector=None, torn_offset=None):
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    for start, size in [(0x650000, 0x20000), (0x260000, 0x1000),
                        (0xB1A000, 0x1000), (0xB2C000, 0x1000),
                        (0x1131000, 0x1000), (0x113B000, 0x1000),
                        (0x124E000, 0x2000), (PLAYER, 0x1000),
                        (GLOBAL, 0x6000), (0x3000000, 0x10000)]:
        uc.mem_map(start, size)
    uc.mem_write(BASE, blob)

    def put(address, fmt, value):
        uc.mem_write(address, struct.pack("<" + fmt, value))

    def get(address, fmt):
        return struct.unpack("<" + fmt, uc.mem_read(address, struct.calcsize(fmt)))[0]

    put(0x113B398, "Q", PLAYER)
    put(0xB1AE08, "Q", GLOBAL)
    put(0x113176C, "B", 0xA)
    put(PLAYER + 0x114, "B", 0)
    put(PLAYER + 0x115, "B", 1)
    put(PLAYER + 0xB4, "f", yaw)
    put(GLOBAL + 0xA4, "f", dt)
    if view_vector is None:
        view_vector=(math.sin(cam),math.cos(cam)) if math.isfinite(cam) else (cam,cam)
    put(GLOBAL + 0x14C, 'f', 0)
    put(GLOBAL + 0x154, 'f', 0)
    put(GLOBAL + 0x158, 'f', view_vector[0])
    put(GLOBAL + 0x160, 'f', view_vector[1])
    put(INPUT + 0x10, "Q", OLD)
    put(INPUT + 0x18, "Q", held)
    uc.mem_write(MID, struct.pack("<ii", *axes))
    uc.mem_write(STATE, struct.pack("<IIQfffIII", lock, valid,
                 PLAYER + (8 if foreign else 0), cached_cam, 0.25, 0.125, epoch, 4, 5)
                 + bytes(range(24)))
    if gate_change:
        put(*gate_change)
    before_state = bytes(uc.mem_read(STATE, 64))
    for i in range(31):
        uc.reg_write(getattr(R, f"UC_ARM64_REG_X{i}"), 0x1122334400000000 + i)
    uc.reg_write(R.UC_ARM64_REG_X8, held)
    uc.reg_write(R.UC_ARM64_REG_X19, MID)
    uc.reg_write(R.UC_ARM64_REG_X24, INPUT)
    uc.reg_write(R.UC_ARM64_REG_SP, STACK)
    uc.reg_write(R.UC_ARM64_REG_FPCR, 0)
    uc.reg_write(R.UC_ARM64_REG_FPSR, 3)
    for i in range(32):
        uc.reg_write(getattr(R, f"UC_ARM64_REG_Q{i}"),
                     (0x0123456789ABCDEF + i) << 64 | (0x9876543210FEDCBA + i))
    initial_gpr = [uc.reg_read(getattr(R, f"UC_ARM64_REG_X{i}")) for i in range(31)]
    initial_fp = [uc.reg_read(getattr(R, f"UC_ARM64_REG_Q{i}")) for i in range(32)]
    calls = []

    def code(emu, address, size, unused):
        if stxr_fail and address == stxr_address:
            emu.reg_write(R.UC_ARM64_REG_W9, 1)
            emu.reg_write(R.UC_ARM64_REG_PC, address + 4)
        if address != 0x654090:
            return
        calls.append(address)
        x = struct.unpack("<f", struct.pack("<I", emu.reg_read(R.UC_ARM64_REG_S0)))[0]
        y = struct.unpack("<f", struct.pack("<I", emu.reg_read(R.UC_ARM64_REG_S1)))[0]
        result = f32(math.atan2(x, y))
        for i in range(18):
            emu.reg_write(getattr(R, f"UC_ARM64_REG_X{i}"), 0xAABBCCDD00000000 + i)
        for i in range(32):
            q = getattr(R, f"UC_ARM64_REG_Q{i}")
            low = emu.reg_read(q) & ((1 << 64) - 1) if 8 <= i <= 15 else 0xBADF00D
            emu.reg_write(q, (0xDEADBEEF12345678 << 64) | low)
        emu.reg_write(R.UC_ARM64_REG_S0, bits(result))
        emu.reg_write(R.UC_ARM64_REG_FPSR, 0x9F)
        emu.reg_write(R.UC_ARM64_REG_PC, emu.reg_read(R.UC_ARM64_REG_LR))

    uc.hook_add(UC_HOOK_CODE, code)
    sample_reads=[]
    if torn_offset is not None:
        def change_during_sample(emu,access,address,size,value,unused):
            if address==GLOBAL+torn_offset:
                sample_reads.append(address)
                if len(sample_reads)==2:put(address,'f',3.5)
        uc.hook_add(UC_HOOK_MEM_READ,change_during_sample)
    uc.emu_start(HOOK, RESUME, count=1000)
    if torn_offset is not None:assert len(sample_reads)==2, name
    assert uc.reg_read(R.UC_ARM64_REG_PC) == RESUME, name
    assert uc.reg_read(R.UC_ARM64_REG_SP) == STACK, name
    assert uc.reg_read(R.UC_ARM64_REG_FPCR) == 0, name
    assert uc.reg_read(R.UC_ARM64_REG_FPSR) == 3, name
    assert [uc.reg_read(getattr(R, f"UC_ARM64_REG_Q{i}")) for i in range(32)] == initial_fp, name
    final_gpr = [uc.reg_read(getattr(R, f"UC_ARM64_REG_X{i}")) for i in range(31)]
    assert all(final_gpr[i] == initial_gpr[i] for i in range(31) if i not in (8, 9)), name
    assert final_gpr[9] == OLD, name
    expected_held, expected_yaw, expected_axes = held, f32(yaw), axes
    expected_valid = valid
    expected_epoch = epoch
    acquired = not lock and not stxr_fail
    if acquired:
        if gate_change or held & 0x10:
            expected_valid = 0
        else:
            expected_epoch = (epoch + 1) & 0xFFFFFFFF
            if valid and foreign:
                expected_valid = 0
            elif valid and sum(v * v for v in axes) > 900 and torn_offset is None:
                vx,vz=map(f32,view_vector)
                magnitude=f32(abs(vx)+abs(vz))
                if not (math.isfinite(magnitude) and magnitude>=2**-20 and abs(yaw)<=16 and math.isfinite(dt)):
                    expected_valid = 0
                else:
                    live_yaw=f32(math.atan2(vx,vz))
                    target = wrap(f32(live_yaw - f32(math.atan2(*axes))))
                    error = wrap(f32(target - f32(yaw)))
                    step_limit = f32(f32(0.2) * min(max(f32(dt), 0.0), 3.0))
                    step = min(max(f32(error * 0.25), -step_limit), step_limit)
                    forward = abs(f32(error - step)) < f32(1.22)
                    expected_yaw = wrap(f32(f32(yaw) + step))
                    expected_held = held & ~15 | int(forward)
                    expected_axes = (0, 63 if forward else 0)
    assert final_gpr[8] == expected_held, (name, "x8", final_gpr[8], expected_held)
    assert get(INPUT + 0x18, "Q") == expected_held, name
    actual_yaw = get(PLAYER + 0xB4, "f")
    assert (math.isnan(actual_yaw) and math.isnan(expected_yaw)) or actual_yaw == expected_yaw, (name, actual_yaw, expected_yaw)
    assert tuple(struct.unpack("<ii", uc.mem_read(MID, 8))) == expected_axes, name
    expected_state = bytearray(before_state)
    if acquired:
        struct.pack_into("<I", expected_state, 0, 0)
        struct.pack_into("<I", expected_state, 4, expected_valid)
        struct.pack_into("<I", expected_state, 0x1C, expected_epoch)
    assert bytes(uc.mem_read(STATE, 64)) == expected_state, (name, "state")
    return name


passed = []
for x, y in [(0, 63), (45, 45), (63, 0), (45, -45), (0, -63),
             (-45, -45), (-63, 0), (-45, 45)]:
    for dt in [-2.0, 0.0, 1.0, 3.0, 10.0, float("inf"), -float("inf")]:
        passed.append(run_case(f"axis-{x}-{y}-dt-{dt}", axes=(x, y), dt=dt))
for axes in [(0, 0), (18, 24), (1, 30), (-1, -30)]:
    passed.append(run_case(f"deadzone-{axes}", axes=axes, held=0x48))
for kwargs in [dict(lock=1), dict(stxr_fail=True), dict(valid=0), dict(foreign=True),
               dict(held=0x50), dict(epoch=0xFFFFFFFF), dict(cam=3.13, yaw=-3.13),
               dict(cam=-3.13, yaw=3.13), dict(cam=float("nan")), dict(cam=float("inf")),
               dict(yaw=float("nan")), dict(yaw=17.0), dict(dt=float("nan"))]:
    passed.append(run_case(str(kwargs), **kwargs))
for vector in ((0,0),(1e-8,-1e-8),(float('nan'),1),(1,float('inf')),(1,-float('inf'))):
    passed.append(run_case('invalid-view-'+str(vector),view_vector=vector))
for cached in (0.0,-3.0,2.5,float('nan'),float('inf')):
    passed.append(run_case('cached-target-independent-'+str(cached),cached_cam=cached))
for offset in (0x14C,0x154,0x158,0x160):
    passed.append(run_case('concurrent-publish-'+hex(offset),torn_offset=offset))
for address, fmt, value in [(0x113B398, "Q", 0), (0xB1AE08, "Q", 0),
                            (PLAYER + 0x114, "B", 1), (PLAYER + 0x115, "B", 4),
                            (PLAYER + 0x544, "I", 2), (GLOBAL + 0x1A8, "I", 1 << 31),
                            (GLOBAL + 0x1A8, "I", 1 << 28), (0x113176C, "B", 0x11)]:
    passed.append(run_case(f"gate-{address:x}-{value}", gate_change=(address, fmt, value)))
for offset, mask in [(0x5090, 0x14149060), (0x5094, 0x1064A002),
                     (0x5098, 0x40008000), (0x509C, 0x800)]:
    for bit in range(32):
        if mask & (1 << bit):
            passed.append(run_case(f"status-{offset:x}-{bit}",
                                   gate_change=(GLOBAL + offset, "I", 1 << bit)))
print(f"PASS: {len(passed)} input differential cases; size={len(blob)} bytes; "
      f"gate={GATE:#x}; wrap={WRAP:#x}; no IPS generated")
