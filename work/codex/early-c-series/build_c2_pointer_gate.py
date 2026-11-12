"""Build and emulate a cave-free player-slot identity probe. No device writes."""
from pathlib import Path
import sys
import json
import struct
import hashlib
from datetime import datetime

ROOT = Path(r'D:\RE4')
WORK = ROOT / 'work/codex'
sys.path[:0] = [str(WORK / 'pydeps'), str(ROOT / 'tools')]
import ips_patch
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
from unicorn.arm64_const import *

BUILD = '82C2A04A21D3E0B850F273D4149C9003'
SOURCE_HASH = 'c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
flat = (ROOT / 'game/main_102_flat.bin').read_bytes()
digest = lambda value: hashlib.sha256(value).hexdigest()
assert digest(flat) == SOURCE_HASH
nso = (ROOT / 'game/upd_exefs/main').read_bytes()
assert nso[:4] == b'NSO0' and nso[0x40:0x50].hex().upper() == BUILD


def adrp(pc, address, register):
    imm = ((address & ~0xfff) - (pc & ~0xfff)) >> 12
    assert -(1 << 20) <= imm < (1 << 20)
    return 0x90000000 | ((imm & 3) << 29) | (((imm >> 2) & 0x7ffff) << 5) | register


def block(pc, register, add):
    # The global object is compared, never used as the destination of a write.
    words = [adrp(pc, 0xB25000, register),
             0xF9400000 | ((0xD88 // 8) << 10) | (register << 5) | register,
             0xF9400000 | (register << 5) | register,
             0xEB00001F | (19 << 16) | (register << 5),  # cmp xN,x19
             0x52A00000 | (0x3D00 << 5) | register,     # movz wN,#0x3D00,lsl#16
             0x1E270000 | (register << 5),             # fmov s0,wN = 0.03125
             0x54000000 | (2 << 5) | 1,               # b.ne pc+32
             0x1E214000,                              # fneg s0,s0
             0xBD400000 | ((0xB4 // 4) << 10) | (19 << 5) | 1,
             0x1E202820 if add else 0x1E203820,        # original fadd/fsub s0,s1,s0
             0xBD000000 | ((0xB4 // 4) << 10) | (19 << 5)]
    return struct.pack('<11I', *words)


patches = [(0x30D850, 9, False), (0x30D8D0, 8, True)]
modified = bytearray(flat)
specs = []
decoder = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
assembly = []
for pc, register, add in patches:
    code = block(pc, register, add)
    decoded = list(decoder.disasm(code, pc))
    assert len(decoded) == 11
    assert [i.mnemonic for i in decoded] == ['adrp','ldr','ldr','cmp','mov','fmov','b.ne','fneg','ldr','fadd' if add else 'fsub','str']
    assert int(decoded[6].op_str.lstrip('#'),16) == pc + 32
    assert code[32:] == flat[pc+32:pc+44], 'Yaw load/arithmetic/store must remain original'
    modified[pc:pc+44] = code
    specs.append({'flat_offset':hex(pc), 'ips_start':hex(pc+0x100),
                  'original_hex':flat[pc:pc+44].hex(), 'replacement_hex':code.hex()})
    assembly.extend(f'{i.address:08x} {i.bytes.hex():8} {i.mnemonic} {i.op_str}' for i in decoded)

# Real ARM64 emulation at two ASLR bases, both branches, null and invalid
# nonmatching pointers. This is CPU-level validation, not Switch gameplay.
cases = []
for base in (0x100000, 0x7100000000):
    for pc, register, add in patches:
        for equality in ('matching', 'null', 'different-unmapped'):
            for yaw in (-3.0, 0.0, 3.0):
                cpu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
                cpu.mem_map(base, 0x1300000)
                cpu.mem_write(base, bytes(modified))
                cpu.mem_write(base+0xB25D88, struct.pack('<Q', base+0x113B398))
                obj = 0x7200000000
                cpu.mem_map(obj, 0x2000)
                pointer = obj if equality == 'matching' else 0 if equality == 'null' else 0xDEAD00000000
                cpu.mem_write(base+0x113B398, struct.pack('<Q', pointer))
                cpu.mem_write(obj+0xB4, struct.pack('<f', yaw))
                cpu.reg_write(UC_ARM64_REG_CPACR_EL1, 3 << 20)
                cpu.reg_write(UC_ARM64_REG_X19, obj)
                guard_regs = [UC_ARM64_REG_X0, UC_ARM64_REG_X20, UC_ARM64_REG_X29,
                              UC_ARM64_REG_X30, UC_ARM64_REG_SP, UC_ARM64_REG_S2,
                              UC_ARM64_REG_X8 if register == 9 else UC_ARM64_REG_X9]
                for index, reg in enumerate(guard_regs):
                    cpu.reg_write(reg, 0x123400 + index * 16)
                before = [cpu.reg_read(reg) for reg in guard_regs]
                cpu.emu_start(base+pc, base+pc+44, count=20)
                actual = struct.unpack('<f', cpu.mem_read(obj+0xB4,4))[0]
                sign = (1 if add else -1) * (-1 if equality == 'matching' else 1)
                assert actual == yaw + sign * 0.03125, (base,pc,equality,yaw,actual)
                assert [cpu.reg_read(reg) for reg in guard_regs] == before
                assert cpu.reg_read(UC_ARM64_REG_X19) == obj
                cases.append({'base':hex(base),'block':hex(pc),'pointer':equality,'yaw':yaw,'result':actual})

bias = 0x100
patch, records = ips_patch.make_ips(bytes(bias)+flat, bytes(bias)+modified, ips32=True)
kind, parsed = ips_patch.parse_ips(patch)
assert kind == 'IPS32' and patch.endswith(b'EEOF') and records == parsed
loaded = bytearray(flat)
for offset, payload in parsed:
    assert any(pc <= offset-bias and offset-bias+len(payload) <= pc+44 for pc,_,_ in patches)
    loaded[offset-bias:offset-bias+len(payload)] = payload
assert loaded == modified
roundtrip, _ = ips_patch.apply_ips(bytes(bias)+flat, patch)
assert roundtrip == bytes(bias)+modified
gyro = WORK / 'mtp-c1-20261105/backup-1' / (BUILD+'.ips')
assert digest(gyro.read_bytes()) == '6fb8ebf8594cbfe678e4660c22f4a0c62e63cee10cee3429cfc04cfd9c5b60b4'
_, gyro_records = ips_patch.parse_ips(gyro.read_bytes())
for offset, payload in gyro_records:
    assert not any(max(offset-bias, pc) < min(offset-bias+len(payload),pc+44) for pc,_,_ in patches)

dest = ROOT / 'mods/c2-player-pointer-gate'
dest.mkdir(parents=True, exist_ok=True)
patch_path = dest / (BUILD+'.ips')
if patch_path.exists():
    assert patch_path.read_bytes() == patch, 'Refusing to overwrite a different patch'
patch_path.write_bytes(patch)
manifest = {'id':'C2-player-pointer-gate','built_at':datetime.now().astimezone().isoformat(),
            'source_sha256':SOURCE_HASH,'build_id':BUILD,'patch_path':str(patch_path),
            'patch_sha256':digest(patch),'patch_size':len(patch),'patched_flat_sha256':digest(modified),
            'format':'IPS32/EEOF','loader_subtracts':'0x100','cave':None,'specs':specs,
            'records':[{'ips_offset':hex(o),'flat_offset':hex(o-bias),'hex':p.hex()} for o,p in records],
            'expected':'Both ordinary forward-steering directions reverse iff global player slot equals handler object',
            'diagnostic_difference':'Turn step fixed to 0.03125 radians per handler invocation; frame-time scaling intentionally removed for this probe',
            'verification':{'arm64_emulation_cases':len(cases),'guard_registers_preserved':True,
                            'null_and_unmapped_global_pointer_safe':True,'gyro_overlap':False,
                            'ips_roundtrip_and_loader_simulation':True},
            'hardware_test':'pending; do not treat emulation as game execution'}
(dest/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
(WORK/'C2-opcodes.asm.txt').write_text('\n'.join(assembly)+'\n',encoding='utf-8')
(WORK/'C2-emulation.json').write_text(json.dumps(cases,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:manifest[k] for k in ('id','patch_path','patch_sha256','patch_size','verification')},indent=2))
