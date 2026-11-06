"""Validate the candidate's three BL targets and execute each real branch with live 1.0.2 input state."""
from pathlib import Path
import argparse,json,struct,sys
sys.dont_write_bytecode=True
from check_game_right import make,sample,driver,physical_delta,sig
from unicorn import UC_HOOK_CODE,arm64_const as R
HERE=Path(__file__).resolve().parent
PCS=(0x655954,0x1d3448,0x320448)

def fv(u,r):return struct.unpack("<f",struct.pack("<I",u.reg_read(r)&0xffffffff))[0]
def main():
    p=argparse.ArgumentParser();p.add_argument("--candidate",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path);args=p.parse_args()
    layout=json.loads((args.candidate/"layout.json").read_bytes())["symbols"]
    result=[]
    for base in (0x7100000000,0x100000000):
        s=make(args.candidate,base)
        for pc in PCS:
            w=s.get(base+pc,"I");delta=w&0x3ffffff
            if delta&0x2000000: delta-=0x4000000
            assert w>>26==0x25 and pc+4*delta==layout["r2_free_physical_look"],(hex(pc),hex(w))
        # Actual ordinary through-camera schedules exercise the first two entrances naturally.
        visits={pc:0 for pc in PCS}
        for pc in PCS:
            def log(u,a,n,d):
                visits[a-base]+=1
            s.u.hook_add(UC_HOOK_CODE,log,begin=base+pc,end=base+pc)
        for _ in range(4):sample(s,right=(0,0),left=(0,30000))
        # Legitimate state at r6_gap_hold: valid free actor and room identity,
        # owning left reference, but the ordinary camera has not yet pinned.
        s.put(s.state+4,"I",0)
        s.put(base+0xb2ce50,"I",1);s.put(base+0xb2ce38,"Q",s.p)
        s.put(base+0xb2ce40,"I",s.get(s.g+0x5020,"I"))
        s.put(base+0xb2ce44,"I",s.get(base+0xb2cc4c,"I"))
        sample(s,right=(0,0),left=(0,30000))
        assert all(visits.values()),("Actual native entrance not visited",visits)
        protected=[R.UC_ARM64_REG_X19+i for i in range(10)]
        protected += [R.UC_ARM64_REG_X15,R.UC_ARM64_REG_X16,R.UC_ARM64_REG_X17,R.UC_ARM64_REG_X18,R.UC_ARM64_REG_SP,R.UC_ARM64_REG_FPCR,R.UC_ARM64_REG_FPSR]
        run=[]
        for xy in ((0,0),(-32767,0),(32767,0),(-7000,18000)):
            sample(s,right=xy,alt=(-63,9))
            active,rx,ry=driver.reference.expected(*xy,32767)
            for pc in PCS:
                s.seed_registers();s.u.reg_write(R.UC_ARM64_REG_X19,s.mid)
                before={r:s.u.reg_read(r) for r in protected}
                s.execute(pc,pc+4)
                after={r:s.u.reg_read(r) for r in protected}
                assert before==after and s.u.reg_read(R.UC_ARM64_REG_LR)==base+pc+4,(hex(pc),"ABI")
                got=(s.u.reg_read(R.UC_ARM64_REG_X0),fv(s.u,R.UC_ARM64_REG_S0),fv(s.u,R.UC_ARM64_REG_S1))
                assert got[0]==active and abs(got[1]-rx)<2e-6 and abs(got[2]-ry)<2e-6,(pc,xy,got)
                run.append([hex(pc),list(xy),list(got)])
        result.append(dict(base=hex(base),natural_native_visits={hex(k):v for k,v in visits.items()},direct_cases=run))
    out=dict(passed=True,main_sha256=sig(args.candidate),sites=[hex(p) for p in PCS],cases=sum(len(x["direct_cases"]) for x in result),result=result)
    args.out.write_text(json.dumps(out,indent=2)+"\n",encoding="utf-8");print(json.dumps({k:v for k,v in out.items() if k!="result"}))
if __name__=="__main__":main()

