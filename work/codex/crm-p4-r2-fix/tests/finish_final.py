"""Join the verified real horizontal-floor results to the final IPS acceptance report."""
from pathlib import Path
import hashlib,json,sys
sys.dont_write_bytecode=True
from retain_effects import compare_fire
D=Path(__file__).resolve().parent
def load(name):
    return json.loads((D/name).read_bytes())
def sha(name):
    return hashlib.sha256((D/name).read_bytes()).hexdigest()
expected="1498626e84eb3f76ae01479b74156747d73bf99a50dee127bc19e15d85e14a5d"
full=load("final-wall-fire.json")
original=load("external-ground.json")
ground=load("final-ground-raw.json")
assert full["modules"]==ground["modules"] and full["modules"]["main"]==expected
assert full["failures"]==[] and all(v["differences"]==[] for v in full["fire_vs_test"])
assert sum(map(len,full["wall_cases"].values()))==50
result=compare_fire(D/"external-ground.json",ground["fire"])
assert len(result)==2 and all(v["differences"]==[] for v in result)
for new,old in zip(ground["fire"], original["fire"],strict=True):
    assert new["shots"]==old["shots"] and new["initial_aim_point"]==old["initial_aim_point"]
    assert new["floor_contacts"]==old["floor_contacts"] and len(new["floor_contacts"])>0
    assert all(abs(p[1])<.25 for p in new["floor_contacts"])
ground["vs_test"]=result
(D/"final-ground.json").write_text(json.dumps(ground,indent=2,allow_nan=False)+"\n",encoding="utf-8")
full["horizontal_floor"]={"y":ground["floor_y"],"pitch_rad":ground["pitch"],"reference_sha256":sha("external-ground.json"),
                          "result_sha256":sha("final-ground.json"),"fire_vs_test":result}
five=[]
for desc,rows,diffs in [("downward/vertical-plane",full["fire"],full["fire_vs_test"]),
                        ("downward/horizontal-floor",ground["fire"],result)]:
    for row,diff in zip(rows,diffs,strict=True):
        five.append(dict(scene=desc,weapon=row["weapon"],laser_frame=row["first_laser_frame"],
                         pose_frames=len(row["poses"]),projectiles=row["actual_projectile_traces"],
                         damage=row["actual_damage_queries"],max_hand_coordinate_delta=diff["max_hand_world_unit_delta"]))
full["five_gun_cases"]=five
temp=D/"final-wall-fire.combined.tmp"
temp.write_text(json.dumps(full,indent=2,allow_nan=False)+"\n",encoding="utf-8")
temp.replace(D/"final-wall-fire.json")
print("wall=50 failures=[]",sha("final-wall-fire.json"))
for row in five:print(row)

