"""Bind hardware-independent regression reports to one exact candidate."""
import hashlib
import json
from pathlib import Path
import argparse

def check(value, reason):
    if not value:raise ValueError(reason)
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def accept(candidate, evidence, dest):
    def read(path):return json.loads(path.read_bytes().decode("utf-8-sig"))
    reports={
        "two_report_hid":evidence/"wall-route/hid-integrated.json",
        "native_poll":evidence/"wall-route/poll-candidate-final.json",
        "ordinary_pipeline":evidence/"input/final-pipeline.json",
        "cold_boot":evidence/"input/final-cold.json",
        "agreement":evidence/"input/final-agreement.json",
        "wall_and_fire":evidence/"positives/final-wall-fire.json",
    }
    data={n:read(p) for n,p in reports.items()}
    rows=read(candidate/"manifest.json")["modules"]
    hashes={m["name"]:sha(candidate/m["patch_file"]) for m in rows}
    check(hashes=={m["name"]:m["patch_sha256"] for m in rows},"Candidate changed")
    wall=data["wall_and_fire"]
    check(wall["modules"]==hashes and not wall["failures"],"Wall/fire results differ")
    check(all(not r["differences"] and r["max_hand_world_unit_delta"]==0 for r in wall["fire_vs_test"]),"Gun frame mismatch")
    check(len(wall["fire_vs_test"])>=3,"Missing firearms")
    guns=wall["five_gun_cases"]
    check(len(guns)==5 and sorted(r["pose_frames"] for r in guns)==[32,32,38,38,38]
          and all(r["max_hand_coordinate_delta"]==0 for r in guns),"Ground shooting differs")
    h=data["two_report_hid"]
    old,new=h["witness"]["False"],h["witness"]["True"]
    check(old["left_result"]==[0,0] and abs(old["yaw_delta"])>.05,"Test counterexample missing")
    check(new["left_result"]==[0,4096] and new["yaw_delta"]==0 and new["right_published"]==[-1,0],"HID fix missing")
    check(h["target_files"] and hashes["main"] in json.dumps(h["target_files"]),"Wrong HID test subject")
    native=[v for k,v in data["native_poll"].items() if k.startswith("(True")]
    check(native and all(v["counterexample"]["left_result"]==[0,4096] and v["counterexample"]["yaw_delta"]==0 for v in native),"Normal poll incomplete")
    p=data["ordinary_pipeline"]["comparisons"]
    check(len(p)==18 and all(v["equal_inputs"] and v["max_yaw_delta"]==v["max_player_delta"]==0 for v in p.values()),"Ordinary control regression")
    cold=[v[candidate.name] for v in data["cold_boot"]["summary"].values()]
    check(len(cold)==12 and all(v["equal_inputs"] and v["all_locks_released"] and v["max_yaw_vs_R9"]==v["max_neutral_motion_after_init"]==0 for v in cold),"Cold boot differs")
    agreement=data["agreement"]
    check(agreement.get("passed") is True and agreement.get("main_sha256")==hashes["main"],"Input agreement results differ")
    summary={"passed":True,"manifest_sha256":sha(candidate/"manifest.json"),"modules":hashes,
             "case_counts":{"normalizer_contrast_frames":sum(len(v) for v in h["cases"].values()),
                            "native_dual_poll_combinations":len(native),
                            "ordinary_candidate_frames":sum(v["frames"] for v in p.values()),
                            "cold_start_sequences":len(cold),
                            "cold_start_candidate_frames":sum(len(v["frames"]) for v in data["cold_boot"]["runs"][candidate.name].values()),
                            "measured_analog_inputs":agreement["full_angle_grid"]["samples"],
                            "layouts_and_inversions":len(agreement["mapped_and_inverted"]),
                            "wall_and_abi_cases":sum(len(v) for v in wall["wall_cases"].values()),
                            "fire_sequences":len(guns)},
             "neutral_and_forward_witness":{"test":old,"fix":new},"guns":guns,
             "evidence_sha256":{n:sha(p) for n,p in reports.items()},
             "artifact_evidence":"ev_04b569c4743d4eb9c513386f7a0f9a214a50e9bc5f614e1ee10d6dbdc5cf6bb0",
             "hardware_gameplay_tested":False}
    dest.write_bytes((json.dumps(summary,indent=2)+"\n").encode())
    print(json.dumps(summary["case_counts"]))
if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("candidate",type=Path)
    cli.add_argument("evidence",type=Path)
    cli.add_argument("--output",type=Path,default=Path(__file__).with_name("acceptance.json"))
    args=cli.parse_args()
    accept(args.candidate,args.evidence,args.output)
