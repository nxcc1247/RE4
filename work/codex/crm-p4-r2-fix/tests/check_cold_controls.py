"""Compare R9, R1 and Test at save/load handoff, from cleared input and camera private state."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from math import isfinite
sys.dont_write_bytecode = True
from check_stick_pipeline import ROOT, OLD, TEST, WORK, package, load, drv, vec
from unicorn import arm64_const as R

R9WORK = ROOT/"work/codex/crm-p3-r9"
RESULT = Path(__file__).resolve().parent/"cold-controls.json"

class Cold(drv.Camera):
    def __init__(self, release, work, planes, base, rtld, order):
        self.cold=False
        super().__init__(release,work,planes,base,rtld)
        self.cold=True
        self.order=order
        self.polls=0
        self.calls=[]
        self.no_publish=False
        self.u.mem_write(self.b+0xb2c740,bytes(self.state_size))
        self.u.mem_write(self.pad,bytes(512))
        self.u.mem_write(self.mid,bytes(768))
        self.put(self.b+0xb25158,"Q",self.b+0x653c40)
        self.put(self.b+0xb255b0,"Q",self.b+0x653c40)
        self.u.ctl_flush_tb()

    def import_call(self,u,pc,size,data):
        if self.cold and pc in (self.b+0x654540,self.b+0x654df0):
            sdk=pc==self.b+0x654540
            # A loader can temporarily expose an unrelated entry whose prefix
            # does not match the patch signature. Use mapped readable memory.
            if sdk:
                addr=self.sdk+0x2d1bd0
                if self.order=="late-sdk" and self.polls<3:addr+=0x80
                self.put(self.b+0xb25158,"Q",addr)
            else:
                addr=self.sub+0x1288e0
                if self.order=="late-sub" and self.polls<3:addr+=0x80
                self.put(self.b+0xb255b0,"Q",addr)
            self.calls.append(["sdk" if sdk else "sub",self.polls])
            self.api_return(integer=1)
            return
        return super().import_call(u,pc,size,data)

    def input(self,*args,**kwargs):
        if self.cold:
            self.polls+=1
        if not self.no_publish:
            return super().input(*args,**kwargs)
        # The OS poll can return without a descriptor or a native PAD commit.
        self.seed_registers()
        self.execute(0x25fb78,0x25fb7c)
        self.last_mid=tuple(self.u.mem_read(self.pad+8,2))
        return self.get(self.p+0xb4,"f"),self.get(self.pad+0x18,"Q")

def run(directory,release,work,order,ray,missing):
    sim=Cold(release,work,(),0x7100000000,0x7000000000,order)
    import struct
    if ray=="flat":
        # At area load the camera vectors may still be equal/unpublished.
        sim.u.mem_write(sim.g+0x14c,bytes(24))
    frames=[]
    for i in range(30):
        sim.no_publish=(i<missing)
        right=(0,0) if i<15 or i>=23 else ((24000,-8192) if i<19 else (-27000,1000))
        left=(0,0) if i<12 or i>=25 else ((0,29000) if i<19 else (22000,-17000))
        r=sim.render(raw=right,left=left)
        frames.append(dict(i=i,published=(not sim.no_publish),generation=sim.get(sim.b+0xb2ccc0,"I"),
                 published_generation=sim.get(sim.b+0xb2cce8,"I"),raw=vec(sim,0xb2cce0),
                 left_raw=vec(sim,0xb2cc20),left_private=vec(sim,0xb2c7b0),nat=list(r["mid"]),
                 sdk=bool(sim.get(sim.b+0xb2c7a0,"Q")),sub=bool(sim.get(sim.b+0xb2c7a8,"Q")),
                 rtld=bool(sim.get(sim.b+0xb2c7e8,"Q")),input_epoch=sim.get(sim.b+0xb2c75c,"I"),
                 pin=sim.get(sim.b+0xb2c744,"I"),lock=r["lock"],player=sim.get(sim.p+0xb4,"f"),
                 yaw=r["yaw"],pitch=r["pitch"],base_yaw=r["base_yaw"],transition=r["flags"]))
    return dict(frames=frames,resolvers=sim.calls)

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--output",type=Path,default=RESULT)
    parser.add_argument("--short",action="store_true");parser.add_argument("--candidate",type=Path,default=TEST)
    args=parser.parse_args()
    rows={}
    base9=load("r9_actual_package",R9WORK/"release-loader.py")
    releases=[(R9WORK.name,R9WORK,base9),(WORK.name,WORK,package(OLD)),(args.candidate.name,WORK,package(args.candidate))]
    for name,w,rel in releases:
        results={}
        for order in (["ready"] if args.short else ["ready","late-sdk","late-sub"]):
            for ray in ("normal","flat"):
                for missing in ([0] if args.short else [0,3]):
                    key=f"{order}/{ray}/{missing}"
                    results[key]=run(name,rel,w,order,ray,missing)
                    print(name,key,"ok",flush=True)
        rows[name]=results
    digestible={}
    for key,cal in rows[R9WORK.name].items():
        digestible[key]={}
        for n in (WORK.name,args.candidate.name):
            a,b=cal["frames"],rows[n][key]["frames"]
            digestible[key][n]=dict(
                max_yaw_vs_R9=max(abs(drv.step(x["yaw"]-y["yaw"])) for x,y in zip(a,b)),
                max_base_yaw_vs_R9=max(abs(drv.step(x["base_yaw"]-y["base_yaw"])) for x,y in zip(a,b)),
                max_neutral_motion_after_init=max(abs(drv.step(y["yaw"]-x["yaw"])) for x,y in zip(b[5:11],b[6:12])),
                all_locks_released=all(x["lock"]==0 for x in b),last_valid_pin=b[-1]["pin"],
                equal_inputs=all((x["left_raw"],x["raw"],x["nat"])==(y["left_raw"],y["raw"],y["nat"]) for x,y in zip(a,b)),
                max_player_vs_R9=max(abs(drv.step(x["player"]-y["player"])) for x,y in zip(a,b)))
    args.output.write_text(json.dumps({"summary":digestible,"runs":rows},indent=2)+"\n",encoding="utf-8")
    print(json.dumps(digestible))
if __name__=="__main__":main()
