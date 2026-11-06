"""Exercise native projectile, damage, laser and hand publication against a horizontal floor."""
from pathlib import Path
import argparse, json, math, sys
sys.dont_write_bytecode=True
from retain_effects import package, load, P4, WORK, ar, compare_fire

def shoot(pkg, weapon):
    support=P4/"aim-review"
    sys.path.insert(0,str(support))
    fmod=load("p4r2_floor_fire_driver",support/"hand-firing-test.py")
    fmod.V="p4r1"
    fmod.h.official10=lambda:pkg

    class FloorFire(fmod.Fire):
        def _extern(self,u,pc,size,data):
            if pc!=0x8330:
                return super()._extern(u,pc,size,data)
            start,end,result=[u.reg_read(getattr(ar,f"UC_ARM64_REG_X{i}")) for i in (1,2,3)]
            a=fmod.h.p["read3"](self,start)
            b=fmod.h.p["read3"](self,end)
            dy=b[1]-a[1]
            fraction=-a[1]/dy if abs(dy)>1e-12 else math.inf
            landed=0<=fraction<=1
            if landed:
                point=[v+fraction*(w-v) for v,w in zip(a,b)]
                self.w(result,fmod.h.pack("3f",*point))
            ray={"start":a,"end":b,"hit":landed}
            self.rays.append(ray)
            if u.reg_read(ar.UC_ARM64_REG_LR)==0x1d19ec:
                self.last_laser=ray
            u.reg_write(ar.UC_ARM64_REG_X0,int(landed))
            u.reg_write(ar.UC_ARM64_REG_PC,u.reg_read(ar.UC_ARM64_REG_LR))
    eye=(120.,1750.,-2400.);pitch=-.50
    f=FloorFire(weapon,1.,eye,(0.,math.sin(pitch),math.cos(pitch)),7000.)
    target=f.entry()
    events=[]
    def observe(u,pc,size,data):
        if pc in (0x4eb218,0x4fa8d8,0x4fc914,0x530564,0x54ff34):
            events.append([f.elapsed,hex(pc),f.val(0xb2cd20+0x6c)])
    from unicorn import UC_HOOK_CODE
    f.u.hook_add(UC_HOOK_CODE,observe)
    first=None;poses=[];hits=[]
    for i in range(32):
        f.sensor(200+i,0.,0.)
        f.trigger=first is not None and i+1==first+1
        f.input_step()
        row=f.frames[-1]
        if row["contact"] is not None and row["fired_ray"] and row["fired_ray"]["hit"]:
            if first is None: first=i+1
            hits.append(list(row["contact"]))
        poses.append([i+1,list(row["joints"]["right_hand"]),list(row["joints"]["left_hand"])])
    assert first and f.shots and f.damage and hits, (weapon,first,len(f.shots),f.damage)
    # The camera seed can be range-limited before the floor. The real laser
    # contact and projectile segments, rather than that seed, establish a floor shot.
    assert all(abs(p[1])<0.25 for p in hits) and target[1]<eye[1], (target,hits[:2])
    assert all(math.isfinite(v) for row in poses for p in row[1:] for v in p)
    return dict(weapon=weapon,first_laser_frame=first,actual_projectile_traces=len(f.shots),actual_damage_queries=f.damage,
                fire_hook_visits=sum(v[1]=="0x530564" for v in events),events=events,poses=poses,
                initial_aim_point=target,floor_contacts=hits,shots=f.shots)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("bundle",type=Path);p.add_argument("--output",type=Path,required=True);p.add_argument("--reference",type=Path)
    p.add_argument("--weapons",nargs="+",default=["wep01","wep07"])
    a=p.parse_args();pkg=package(a.bundle)
    report={"modules":pkg.meta["patch_sha256"],"floor_y":0.0,"pitch":-.5,"fire":[shoot(pkg,n) for n in a.weapons]}
    if a.reference:
        report["vs_test"]=compare_fire(a.reference,report["fire"])
        prior=json.loads(a.reference.read_bytes())
        for row,old,res in zip(report["fire"],prior["fire"], report["vs_test"],strict=True):
            shots=json.loads(json.dumps(row["shots"]))
            if shots!=old["shots"] or row["floor_contacts"]!=old["floor_contacts"]:
                res["differences"].append("projectile or floor contact")
    a.output.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({"file":str(a.output),"samples":[(r["weapon"],r["first_laser_frame"],r["actual_damage_queries"]) for r in report["fire"]],"comparison":report.get("vs_test")}))
    if any(r["differences"] for r in report.get("vs_test",())):raise SystemExit(1)

