"""Execute the linked right-stick helper from a real IPS, with only the patch bytes in memory."""
from pathlib import Path
import argparse,json,math,sys,types
from sdk_context import ROOT,WORK,BUNDLE,digest,load,require,trusted
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn import arm64_const as R

def test(candidate):
    require(not sys.flags.optimize,'Assertions must be enabled.')
    manifest,ctx=trusted()
    main=next(m for m in manifest['modules'] if m['name']=='main')
    if candidate is None:
        patch=(BUNDLE/main['patch_file']).read_bytes();symbols=load(BUNDLE/'evidence/r4-islands.json')['symbols']
    else:
        report=load(candidate/'build-report.json')
        row=next(m for m in report['modules'] if m['name']=='main')
        require(row['filename']==main['patch_file'],'Unexpected game module')
        patch=(candidate/'atmosphere/exefs_patches'/manifest['id']/row['filename']).read_bytes()
        require(digest(patch)==row['sha256'],'Patch differs from the candidate report')
        file=candidate/'main-symbols.json';require(digest(file.read_bytes())==report['main_symbols_sha256'],'Label map differs')
        symbols=load(file)
    sys.path.insert(0,str(ROOT/'tools'))
    from ips_patch import parse_ips
    kind,records=parse_ips(patch);require(kind=='IPS32','Expected IPS32')
    entry=symbols['right_r6_radial'];last=symbols['right_r6_dead_fraction']+4
    audit=WORK/'p4r1-islands-audit.json';require(digest(audit.read_bytes())==ctx['island_audit_sha256'],'Padding audit differs')
    allowed={i for a in load(audit)['eligible_offsets'] for i in range(a,a+12) if entry<=i<last}
    require(entry in allowed and last-1 in allowed,'No verified slots for this helper')
    data={address:0 for address in allowed}
    for off,blob in records:
        for i,v in enumerate(blob,off-256):
            if i in data:data[i]=v
    # Reuse the reference ABI/math helpers without importing the retail fixture.
    f=WORK/'radial-review/right-r6-radial-test.py'
    mod=types.ModuleType('stick_reference');mod.__file__=str(f)
    original=f.read_text(encoding='utf-8').replace("sys.path.insert(0, r'D:\\RE4\\work\\codex\\pydeps')",'')
    exec(compile(original,str(f),'exec'),mod.__dict__)
    class Actual(mod.Radial):
        def __init__(self,base):
            self.origin=base+entry;self.stop=base+0x2100000;self.uc=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
            for page in sorted({addr&~4095 for addr in allowed}):
                self.uc.mem_map(base+page,4096)
                self.uc.mem_write(base+page,bytes(data.get(i,0) for i in range(page,page+4096)))
            self.uc.mem_map(self.stop,4096);self.uc.reg_write(R.UC_ARM64_REG_LR,self.stop)
            def check_pc(u,pc,size,user):
                require(pc-base in allowed and pc+3-base in allowed,'Left the game-free helper at '+hex(pc-base))
            self.uc.hook_add(UC_HOOK_CODE,check_pc);self.uc.hook_add(UC_HOOK_MEM_WRITE,self.bad_write)
    numeric=abi=0;worst=0.
    for base in [0x7103000000,0x7203400000]:
        sim=Actual(base)
        for scale in (63,32767):
            for step in range(0,360,3):
                angle=math.radians(step)
                for radius in (0,.11,8/63,.14,.33,.8,1.):
                    x=round(scale*radius*math.cos(angle));y=round(scale*radius*math.sin(angle))
                    actual=sim.run(x,y,scale);target=mod.expected(x,y,scale)
                    err=max(abs(actual[i]-target[i]) for i in (1,2));worst=max(worst,err)
                    require(actual[0]==target[0] and err<8e-7,(x,y,scale,actual,target));numeric+=1
        for x,y,scale in ((0,0,63),(6,6,63),(25,-3,63),(32767,-32768,32767),(128,0,63),(1,1,0)):
            for fpcr in (0,0x400000,0x800000,0xc00000,0x01000000):
                for flags in (0,0x20000000,0xb0000000):
                    got=sim.abi(x,y,scale,fpcr,0x0800009f,flags);want=mod.expected(x,y,scale)
                    require(got[0]==want[0] and max(abs(got[i]-want[i]) for i in (1,2))<8e-7,'ABI / numeric case failed')
                    abi+=1
    print(json.dumps(dict(passed=True,main_ips_sha256=digest(patch),numeric_cases=numeric,abi_cases=abi,max_component_error=worst,game_files_used=False)))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--candidate',type=Path)
    a=p.parse_args()
    try:test(a.candidate)
    except (ValueError,OSError) as e:p.exit(2,'Test failed: '+str(e)+'\n')
