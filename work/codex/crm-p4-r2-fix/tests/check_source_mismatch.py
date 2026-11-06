"""Induce an uncorroborated but in-range physical side-channel in real input code; this is fault injection, not hardware capture."""
from pathlib import Path
import json
import struct
import sys
sys.dont_write_bytecode = True
from check_stick_pipeline import ROOT, WORK, OLD, TEST, drv, package, vec, load

class Divergent(drv.Camera):
    inject=False
    def import_call(self,u,pc,size,data):
        if self.inject and pc==self.b+0x260a9c:
            # Simulate loss of provenance following the native mapping stage.
            # The settled game MID is unchanged. Only private physical samples
            # that would normally come from the same controller have gone stale.
            u.mem_write(self.b+0xb2cc20,bytes(8))
            u.mem_write(self.b+0xb2ccd8,struct.pack("<2i",32767,0))
        return super().import_call(u,pc,size,data)

def go(rel,work):
    s=Divergent(rel,work)
    r=s.warm();first=r["base_yaw"]
    s.inject=True
    samples=[]
    for tick in range(10):
        left=(0,0) if tick<4 else (0,32000)
        right=(0,0) if tick<7 else (-32000,0)
        r=s.render(raw=right,left=left)
        samples.append(dict(tick=tick,native_right=list(r["mid"]),private_right=vec(s,0xb2cce0),
                            private_left_filtered=vec(s,0xb2c7b0),left_input=list(left),right_input=list(right),
                            yaw_delta=drv.step(r["base_yaw"]-first),actual_ordinary_native_forward=s.get(s.mid+4,"i")))
    return samples

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser();p.add_argument("--candidate",type=Path,default=TEST)
    p.add_argument("--output",type=Path,default=Path(__file__).resolve().parent/"source-mismatch.json")
    args=p.parse_args()
    rw=ROOT/"work/codex/crm-p3-r9"
    rows={rw.name:go(load("r9_source_mismatch",rw/"release-loader.py"),rw),
          WORK.name:go(package(OLD),WORK),args.candidate.name:go(package(args.candidate),WORK)}
    args.output.write_text(json.dumps(rows,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:dict(neutral_yaw4=v[3]["yaw_delta"],pushed_left_native_forward=v[6]["actual_ordinary_native_forward"],
              opposite_native_right=v[-1]["native_right"],yaw10=v[-1]["yaw_delta"]) for k,v in rows.items()}))
