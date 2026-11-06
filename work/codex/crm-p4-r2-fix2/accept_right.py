"""Bind the right-stick and retained camera/fire regressions to one candidate manifest."""
import argparse
import hashlib
import json
from pathlib import Path
from check_layout import check

def require(ok,message):
    if not ok:raise ValueError(message)

def accept(candidate, evidence):
    layout=check(candidate)
    hashes=layout["modules"]
    files={"right":"right-input.json","sites":"three-sites.json","chain":"input-chain.json","extra":"input-chain-extra.json",
           "cold":"cold.json","ordinary":"ordinary.json","wall":"wall-fire.json","floor":"floor-fire.json"}
    raw={k:(evidence/n).read_bytes() for k,n in files.items()}
    reports={k:json.loads(v) for k,v in raw.items()}
    for key in ("right","sites","chain","extra"):
        row=reports[key]
        require(row["main_sha256"]==hashes["main"] and row["passed"],f"Different or failing {key}")
    right=reports["right"]
    require(right["reference_main_sha256"]=="1498626e84eb3f76ae01479b74156747d73bf99a50dee127bc19e15d85e14a5d" and
            right["ordinary_left_max_difference"]==0 and not right["failures"],"Ordinary left or right regression")
    require(right["baseline_stale_alternate_yaw"]>0.05 and right["candidate_stale_alternate_yaw"]==0 and
            right["baseline_negative_missing_yaw"]==0 and right["candidate_negative_missing_yaw"]>0.05,"Right-stick witnesses failed")
    chain=reports["chain"]
    require(chain["type_not_2_valid_cases"]>0 and chain["type_not_2_invalid_cases"]>0 and chain["race_checks"]>0,
            "Missing current-input or discontinuity coverage")
    cold=reports["cold"]
    cold_rows=[v[candidate.name] for v in cold["summary"].values()]
    require(len(cold_rows)==12 and all(v["equal_inputs"] and v["all_locks_released"] and
            v["max_yaw_vs_R9"]==v["max_neutral_motion_after_init"]==0 for v in cold_rows),"Cold boot regression")
    ordinary=reports["ordinary"]["comparisons"]
    require(len(ordinary)==18 and all(v["equal_inputs"] and v["max_player_delta"]==v["max_yaw_delta"]==0
            for v in ordinary.values()),"Normal walking or camera changed")
    wall,floor=reports["wall"],reports["floor"]
    require(wall["modules"]==floor["modules"]==hashes,"Different camera or gun render candidate")
    require(not wall["failures"] and all(not v["differences"] and v["max_hand_world_unit_delta"]==0
            for v in [*wall["fire_vs_test"],*floor["vs_test"]]),"Near-wall or gun pose differs")
    guns=[*wall["fire"],*floor["fire"]]
    require(len(guns)==5 and sum(len(v["poses"]) for v in guns)==178,"Missing floor or wall gun cases")
    return {"passed":True,"manifest_sha256":layout["manifest_sha256"],"modules":hashes,
        "changes":{"ordinary_call_sites":layout["redirected_calls"],"audited_slots":layout["audit_slots"]},
        "counts":{"right_input_cases":right["tested"],"three_caller_cases":reports["sites"]["cases"],
                  "native_frames":chain["frame_count"],"call_abi_checks":chain["isolated_bl_abi_checks"],
                  "race_checks":chain["race_checks"],"normal_camera_frames":sum(v["frames"] for v in ordinary.values()),
                  "cold_start_sequences":len(cold_rows),"cold_start_frames":sum(len(v["frames"]) for v in cold["runs"][candidate.name].values()),
                  "wall_cases":sum(len(v) for v in wall["wall_cases"].values()),"shooting_sequences":len(guns),
                  "gun_pose_frames":sum(len(v["poses"]) for v in guns)},
        "witnesses":{k:right[k] for k in ("baseline_stale_alternate_yaw","candidate_stale_alternate_yaw",
                      "baseline_negative_missing_yaw","candidate_negative_missing_yaw","ordinary_left_max_difference")},
        "evidence_sha256":{n:hashlib.sha256(raw[k]).hexdigest() for k,n in files.items()},
        "hardware_gameplay_verified":False}

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("candidate",type=Path);cli.add_argument("evidence",type=Path);cli.add_argument("--output",required=True,type=Path)
    a=cli.parse_args()
    result=accept(a.candidate,a.evidence)
    a.output.write_bytes((json.dumps(result,indent=2)+"\n").encode())
    print(json.dumps(result["counts"]))

