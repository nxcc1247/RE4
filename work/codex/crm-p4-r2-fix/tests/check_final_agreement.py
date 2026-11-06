"""Acceptance for the installed-word-compatible input guard, analog fidelity, mapping and cold-state regressions."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
sys.dont_write_bytecode=True
from check_stick_pipeline import drv, package, OLD, WORK

HERE=Path(__file__).resolve().parents[1]/"evidence/input"
def load(p):
    return json.loads(Path(p).read_bytes())

class Guarded(drv.Camera):
    guard_active=False
    left_fallback=False
    def import_call(self,u,pc,size,data):
        if self.guard_active and pc==self.b+0x1ea1f8:self.left_fallback=True
        return super().import_call(u,pc,size,data)

def grid(candidate):
    samples=load(HERE/"native-axis-grid.json")
    s=Guarded(package(candidate),WORK)
    s.guard_active=True
    both_native_zero=0
    max_raw_at_native_zero=0
    for row in samples:
        raw=tuple(row["raw"])
        s.command=dict(left=raw,raw=raw,style=row["style"],invert=False,selector=0,alt=(0,0),stale=None,route="right")
        s.left_fallback=False
        s.input()
        assert not s.left_fallback, ("Legitimate left pair lost",row)
        assert s.get(s.b+0xb2ccec,'I') == 1, ("Legitimate right pair lost",row)
        pair=struct.unpack("<2i",s.u.mem_read(s.b+0xb2cce0,8))
        assert pair==raw and list(s.last_mid)==list(row["mid"]), (row,pair,s.last_mid)
        if not any(row["mid"]) and any(raw):both_native_zero+=1
        for v,n in zip(raw,row["mid"]):
            if n==0:max_raw_at_native_zero=max(max_raw_at_native_zero,abs(v))
    return dict(samples=len(samples),styles=[0,1,2],radii=14,angular_step_degrees=10,
                nonzero_physical_both_native_zero_preserved=both_native_zero,
                largest_genuine_raw_component_with_zero_mapped_channel=max_raw_at_native_zero)

def routes(candidate):
    kept=[]
    for route,selector in [("right",0),("left",0),("suppressed_swap",0),("suppressed_input",0),("right_remapped",0),("right",1)]:
        for invert in [False,True]:
            traces=[]
            for bundle in (OLD,candidate):
                s=drv.Camera(package(bundle),WORK)
                before=s.warm()
                trace=[]
                for raw,left in [((30000,3000),(-3750,24500)),((0,32767),(25000,-4000)),((-23000,9000),(8000,24000)),((0,0),(0,0))]:
                    end=s.render(raw=raw,left=left,alt=(17,-29),route=route,selector=selector,invert=invert)
                    trace.append((list(end["mid"]),drv.step(end["base_yaw"]-before["base_yaw"]),end["held_pitch"]-before["held_pitch"],end["yaw"],end["pitch"]))
                    before=end
                traces.append(trace)
            for a,b in zip(*traces):
                assert a[0]==b[0] and max(abs(x-y) for x,y in zip(a[1:],b[1:]))<2e-6,(route,selector,invert,a,b)
            kept.append(dict(route=route,selector=selector,invert=invert,frames=4))
    return kept

def main():
    p=argparse.ArgumentParser();p.add_argument("--candidate",type=Path,required=True)
    p.add_argument("--output",type=Path,default=HERE/"final-agreement.json")
    args=p.parse_args()
    candidate=args.candidate
    row=next(m for m in load(candidate/"manifest.json")["modules"] if m["name"]=="main")
    sha=hashlib.sha256((candidate/row["patch_file"]).read_bytes()).hexdigest()
    assert sha==row["patch_sha256"]
    tuning=grid(candidate)
    mapped=routes(candidate)
    pre=load(HERE/"final-source-mismatch.json")
    broken=pre[WORK.name]; repaired=pre[candidate.name]
    assert abs(broken[3]["yaw_delta"])>.23 and abs(repaired[3]["yaw_delta"])<1e-6
    assert broken[6]["actual_ordinary_native_forward"]==0 and repaired[6]["actual_ordinary_native_forward"]>=48
    assert repaired[-1]["yaw_delta"]>.08 and broken[-1]["yaw_delta"]<-.59
    reg=load(HERE/"final-pipeline.json")["comparisons"]
    assert len(reg)==18 and all(r["equal_inputs"] and r["max_yaw_delta"]<2e-6 and r["max_player_delta"]<2e-6 for r in reg.values())
    cold=load(HERE/"final-cold.json")["summary"]
    for versions in cold.values():
        r=versions[candidate.name]
        assert r["equal_inputs"] and r["all_locks_released"] and r["last_valid_pin"]==1
        assert max(r["max_neutral_motion_after_init"], r["max_yaw_vs_R9"], r["max_player_vs_R9"])<2e-6,r
    output=dict(passed=True,main_sha256=sha,full_angle_grid=tuning,mapped_and_inverted=mapped,
        normal_native_pipeline=dict(cases=len(reg),candidate_frames=sum(x["frames"] for x in reg.values()),
            max_yaw_difference=max(x["max_yaw_delta"] for x in reg.values()),max_player_difference=max(x["max_player_delta"] for x in reg.values())),
        cold_initialization=dict(cases=len(cold),candidate_frames=len(cold)*30,comparison="R9, P4R1, candidate",covers=["cold BSS and GOT restoration","delayed SDK","delayed subsdk0","3 unpublished polls","zero-length starting camera vector"]),
        injected_contradictions=dict(remaining_neutral_yaw4=repaired[3]["yaw_delta"],working_left_forward=repaired[6]["actual_ordinary_native_forward"],
            opposite_right_then_corrected_yaw=repaired[-1]["yaw_delta"],control_broken_neutral_yaw4=broken[3]["yaw_delta"],control_broken_left_forward=broken[6]["actual_ordinary_native_forward"]),
        limits=["Native Npad processing and patched bytes run in Unicorn. Physical Npad and live save/load timing need the Switch."])
    args.output.write_text(json.dumps(output,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(output))
if __name__=="__main__":main()
