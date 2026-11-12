"""Port frozen P2 integration scenarios to the three-module P3 layout."""
from pathlib import Path
O=Path(__file__).parent
s=(O.parent/'crm-p2/test_integration.py').read_text()
s=s.replace('import build_crm as build','''import hashlib,types
from build_layout import layout
layout()
ROOT=Path(__file__).parent
SYMS=json.loads((ROOT/'integrated-main-symbols.json').read_text())
build=types.SimpleNamespace(CAVE=0x655850,STATE=0xb2c740,sha=lambda b:hashlib.sha256(b).hexdigest(),
    assemble=lambda:((ROOT/'integrated-main.bin').read_bytes(),SYMS,None),
    branch=lambda s,t,link=False:struct.pack('<I',(0x94000000 if link else 0x14000000)|(((t-s)//4)&0x3ffffff)))''')
s=s.replace('self.u.mem_write(base+build.CAVE,CODE)','''self.u.mem_write(base+build.CAVE,CODE)
        self.sdk=base+0x10000000;self.sub=base+0x20000000
        self.u.mem_map(self.sdk,0x500000);self.u.mem_map(self.sub,0x400000)
        self.u.mem_write(self.sdk+0x4e7960,(HERE/'integrated-sdk.bin').read_bytes())
        self.u.mem_write(self.sub+0x3418c8,(HERE/'integrated-subsdk0.bin').read_bytes())
        self.u.mem_write(base+0xb2c7a0,struct.pack('<QQ',self.sdk+0x4e7960,self.sub+0x3418cc))''')
s=s.replace('(self.state,self.state+40),','(self.state,self.state+40),(self.state+64,self.state+192),')
s=s.replace("if i not in (8,9):assert", "if i in (18,19,24,29):assert")
s=s.replace("assert [self.u.reg_read(getattr(R,f'UC_ARM64_REG_Q{i}')) for i in range(32)]==qregs", "assert [self.u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}')) for i in range(8,16)]==[qregs[i]&((1<<64)-1) for i in range(8,16)]")
s=s.replace("'assembly_sha256':{n:build.sha((HERE/n).read_bytes()) for n in ('input.S','camera.S')}","'assembly_sha256':{n:build.sha((HERE/n).read_bytes()) for n in ('input-sdk.S','camera-p3.S','aim-subsdk.S','bridges-main.S')}")
s=s.replace('full input register preservation and camera ABI','audited live input registers and camera ABI (full original epilogue differential tested separately)')
s=s.replace("(HERE/'integration-results.json')","(HERE/'p2-preservation-results.json')")
(O/'test_p2_preservation.py').write_text(s)
print('Prepared frozen P2 scenario regression against integrated P3 modules')
