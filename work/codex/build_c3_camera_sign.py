"""Prepare (do not deploy) a one-instruction chase-camera sign diagnostic."""
from pathlib import Path
import sys, json, hashlib, struct
from datetime import datetime
ROOT=Path(r'D:\RE4')
WORK=ROOT/'work/codex'
sys.path[:0]=[str(WORK/'pydeps'),str(ROOT/'tools')]
import ips_patch
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM
from unicorn.arm64_const import *
BUILD='82C2A04A21D3E0B850F273D4149C9003'
flat=(ROOT/'game/main_102_flat.bin').read_bytes()
sha=lambda x:hashlib.sha256(x).hexdigest()
assert sha(flat)=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
assert (ROOT/'game/upd_exefs/main').read_bytes()[0x40:0x50].hex().upper()==BUILD
pc=0x19C94
before=bytes.fromhex('0008211e')
after=bytes.fromhex('0088211e')
assert flat[pc:pc+4]==before
decoder=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
assert next(decoder.disasm(before,pc)).mnemonic=='fmul'
assert next(decoder.disasm(after,pc)).mnemonic=='fnmul'
tests=[]
for x in (-1.0,-0.5,0.0,0.5,1.0):
    outputs=[]
    for code in (before,after):
        cpu=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
        cpu.mem_map(0x10000,0x1000)
        cpu.mem_write(0x10000,code)
        cpu.reg_write(UC_ARM64_REG_CPACR_EL1,3<<20)
        fbits=lambda f:struct.unpack('<I',struct.pack('<f',f))[0]
        cpu.reg_write(UC_ARM64_REG_S0,fbits(x))
        cpu.reg_write(UC_ARM64_REG_S1,fbits(-1.0471975803375244))
        cpu.emu_start(0x10000,0x10004,count=1)
        outputs.append(struct.unpack('<f',struct.pack('<I',cpu.reg_read(UC_ARM64_REG_S0)))[0])
    assert outputs[1]==-outputs[0]
    tests.append({'input':x,'original':outputs[0],'patched':outputs[1]})
changed=bytearray(flat)
changed[pc:pc+4]=after
patch,records=ips_patch.make_ips(bytes(0x100)+flat,bytes(0x100)+changed,ips32=True)
assert records==[(0x19D95,bytes.fromhex('88'))]
kind,parsed=ips_patch.parse_ips(patch)
assert kind=='IPS32' and parsed==records and patch.endswith(b'EEOF')
roundtrip,_=ips_patch.apply_ips(bytes(0x100)+flat,patch)
assert roundtrip==bytes(0x100)+changed
gyro=WORK/'mtp-c1-20261105/backup-1'/f'{BUILD}.ips'
assert sha(gyro.read_bytes())=='6fb8ebf8594cbfe678e4660c22f4a0c62e63cee10cee3429cfc04cfd9c5b60b4'
for offset,payload in ips_patch.parse_ips(gyro.read_bytes())[1]:
    assert not(max(pc,offset-0x100)<min(pc+4,offset-0x100+len(payload)))
out=ROOT/'mods/c3-camera-horizontal-sign'
out.mkdir(parents=True,exist_ok=True)
dest=out/f'{BUILD}.ips'
if dest.exists(): assert dest.read_bytes()==patch
dest.write_bytes(patch)
manifest={'id':'C3-camera-horizontal-sign','built_at':datetime.now().astimezone().isoformat(),
          'status':'prepared only; NOT deployed','build_id':BUILD,'source_sha256':sha(flat),
          'patch_path':str(dest),'patch_sha256':sha(patch),'patch_size':len(patch),
          'flat_instruction':hex(pc),'ips_changed_byte':'0x19D95','original_hex':before.hex(),
          'replacement_hex':after.hex(),'cave':None,'gyro_overlap':False,
          'test':'Standing still in normal gameplay, no aiming: right-stick horizontal camera direction should reverse; vertical direction should remain unchanged',
          'limits':['Does not prove rendered camera position/target freshness','Does not implement eight-direction movement','C2 must be disabled first to keep diagnostics separate'],
          'cpu_emulation':tests,'hardware_test':'pending'}
(out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:manifest[k] for k in ('id','status','patch_path','patch_sha256','patch_size')},indent=2))
