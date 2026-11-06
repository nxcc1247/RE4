"""Replay the actual Punisher and camera IPS when manual look begins while lowering.

Run without --actual for the private candidate. --actual binds both production
bundles, optional --expect pins the P4R1 manifest supplied by the parent.
"""
from pathlib import Path
import argparse
import hashlib
import json
import math
import runpy
import struct

HERE=Path(__file__).resolve().parent
motion=runpy.run_path(str(HERE/"lower-motion-probe.py"))
R7=motion["R7"]; P4R1=HERE.parent; cam=motion["cam"]
oracle=runpy.run_path(str(R7/"camera-review/real-release-cases.py"))
gun=motion["gun"]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
wrap=cam["wrap"]
deg=math.degrees


def radial(s,t):
    s.call("right_camera_vector")
    return tuple(struct.unpack("<f",struct.pack("<I",s.u.reg_read(r)))[0]
                 for r in (t.R.UC_ARM64_REG_S0,t.R.UC_ARM64_REG_S1))


def orbit_pitch(previous,axis,dt):
    sine=math.sin(previous)
    normal=(sine+.35)/(.65 if sine>=-.35 else .5)
    normal=min(1.,max(-1.,normal+axis*.035*dt))
    return math.asin((.65 if normal>=0. else .5)*normal-.35)


def setup(t,base,rtld,plan,dt=1.,planes=(),polymorphic=False):
    s=cam["scene_type"](t)(planes,base,rtld)
    for k in range(16):
        stand=s.draw(0,right=(32 if 3<k<11 else 0,-16 if 5<k<13 else 0),dt=dt)
    for k,(old,new) in enumerate(plan["held"]):
        # The mode-17 virtual provider takes a world pose; use the same
        # equipped gun's previous real mode-10 point as its controlled input.
        alternate=polymorphic and k>0
        aimed=s.draw(new,16,mode=17 if alternate else 10,shoulder=aimed["point"] if alternate else None,
                     input_state=0 if k==0 else old,dt=dt)
    return s,stand,aimed


def manual_series(t,base,rtld,plan,onset,axes,hold,dt,*,planes=(),flip=False,override=False,early_player=False,polymorphic=False):
    s,stand,aimed=setup(t,base,rtld,plan,dt,planes,polymorphic)
    old,new=plan["release"]; previous=aimed
    frames=[]
    # Endpoint for the preceding displayed frame is a real FDF8 copy. A nonzero
    # override exercises the game's alternate 248-byte publication path.
    for n in range(max(27,onset+hold+6)):
        raw=(axes if onset<=n<onset+hold else (0,0))
        if flip and n==onset+1:
            raw=(-axes[0],-axes[1])
        state=old if n==0 and early_player else new
        fake=None
        if override and n==onset-1:
            # An explicit interface input, not measured Switch coordinates.
            eye=tuple(previous["point"][i]+v for i,v in enumerate((92.,28.,-60.)))
            y=previous["y"]+.21; p=math.radians(42.)
            v=(math.sin(y)*math.cos(p),math.sin(p),math.cos(y)*math.cos(p))
            fake=(*eye,*(eye[i]+2000*v[i] for i in range(3)),0.,44.)
        alternate=polymorphic and n<onset+1
        q=s.draw(state,0,mode=17 if alternate else 10,shoulder=aimed["point"] if alternate else None,
                 input_state=old if n==0 else state,right=raw,dt=dt,override=fake)
        vx,vy=radial(s,t)
        desired_y=wrap(previous["y"]-.06*vx*dt)
        desired_p=orbit_pitch(previous["p"],vy,dt)
        if n==onset:
            marker=oracle["initial_landmark"](previous)
            start_xy=oracle["screen"](previous,marker)
        xy=oracle["screen"](q,marker) if n>=onset else (0.,0.)
        row=dict(frame=n,state=hex(state),right=raw,radial=(vx,vy),flags=q["flags"],kind=q["kind"],
                 pos=s.current_anchor if hasattr(s,"current_anchor") else (0.,0.,0.),
                 eye=q["point"][:3],eye_step=math.dist(q["point"][:3],previous["point"][:3]),fov=q["point"][7],
                 yaw=deg(q["y"]),pitch=deg(q["p"]),yaw_step=deg(wrap(q["y"]-previous["y"])),
                 pitch_step=deg(q["p"]-previous["p"]),
                 yaw_response_error_deg=deg(wrap(q["y"]-desired_y)),pitch_response_error_deg=deg(q["p"]-desired_p),
                 screen_from_start=(xy[0]-start_xy[0],xy[1]-start_xy[1]) if n>=onset else (0.,0.))
        frames.append(row);previous=q
    return dict(base=hex(base),onset=onset,axes=axes,dt=dt,hold=hold,planes=planes,flip=flip,
                override=override,early_player=early_player,polymorphic_mode17=polymorphic,frames=frames)


def reentry_and_r(t,base,rtld,plan):
    s,_,_=setup(t,base,rtld,plan)
    old,new=plan["release"]
    for k in range(7):q=s.draw(new,input_state=old if k==0 else new)
    s.draw(new,right=(-48,24));q=s.draw(new,right=(-48,24))
    q=s.draw(new); manual=q["y"]
    # Native input samples a fresh aim while ordinary P is still in the idle
    # state. R7's pending rear heading must not replace the new manual view.
    aimed=s.draw(0x01010600,16,input_state=0)
    actual=deg(wrap(aimed["body"]-manual))
    for k in range(5):s.draw(new,input_state=0x01010600 if k==0 else new)
    q=s.draw(new,right=(42,0));q=s.draw(new);prior=q["y"]
    s.put(s.p+0xb4,"f",wrap(prior+.9))
    s.call("r6_queue_rear",(s.p,s.g))
    manual_r=s.draw(new)
    return dict(base=hex(base),reentry_new_view_error_deg=actual,manual_R_first_step_deg=deg(wrap(manual_r["y"]-prior)),
                manual_R_kind=manual_r["kind"])


def protected(t,base,rtld,plan):
    rows=[]
    for key,kind,offset,fmt,value in (("inventory","g",0x1a8,"I",1<<28),("map","g",0x1a8,"I",1<<31),
                    ("interaction","g",0x5090,"I",0x1000),("cutscene","g",0x5090,"I",0x40000),
                    ("hard-player","p",0x544,"I",2),("unsupported-camera","ctrl",0x54,"B",5)):
        s,_,_=setup(t,base,rtld,plan)
        old,new=plan["release"]
        for k in range(8):s.draw(new,input_state=old if k==0 else new)
        q=s.draw(new,right=(38,0));before=bytes(s.u.mem_read(s.g+0x14c,32))
        address=getattr(s,kind)+offset;prior=s.get(address,fmt);s.put(address,fmt,value)
        s.input(rx=38,ry=15)
        free=s.call("r7_camera_gate");hold=s.call("r6_camera_hold_gate")
        assert not free and not hold and bytes(s.u.mem_read(s.g+0x14c,32))==before
        s.put(address,fmt,prior)
        resumed=s.draw(new)
        rows.append(dict(base=hex(base),kind=key,before=hex(q['flags']),camera_gate=free,hold_gate=hold,
                         published_point_untouched=True,resume_flags=hex(resumed['flags']),
                         resume_yaw_deg=deg(wrap(resumed['y']-q['y'])),resume_pitch_deg=deg(resumed['p']-q['p'])))
    return rows


def cuts(t,base,rtld,plan):
    if "r8_lower_manual_step" not in t.S:return []
    sx=t.S
    targets=[r["pc"] for r in t.IS["listing"] if r.get("file")=="lower-manual.S" and
             r.get("source") in ("str s0, [x21, #0x10]","str w9, [x21, #0x510]","dmb ish","stur d0, [x2, #24]","str w8, [x2, #32]") and
             (sx["r8_step_read"]<=r["pc"]<sx["r8_step_exit"] or sx["r8_ease_ray"]<=r["pc"]<sx["r8_ease_revert"])]
    assert len(targets)==6,targets
    rows=[]
    for room in (0x101,0x20202):
        for cut in targets:
            s,_,_=setup(t,base,rtld,plan)
            old,new=plan["release"]
            for k in range(8):s.draw(new,input_state=old if k==0 else new)
            s.put(s.g+0x30,"H",room&65535);s.put(s.g+0x32,"B",room>>16)
            gen=s.get(s.transition+0xc,"I")
            current={"saved":None,"ran":False,"done":False}
            def interleave(u,pc,size,data):
                if pc==s.b+cut and not current["ran"]:
                    current["ran"]=True;current["saved"]=u.context_save()
                    u.reg_write(t.R.UC_ARM64_REG_X8,s.g);u.reg_write(t.R.UC_ARM64_REG_PC,s.b+0x4e8b04)
                elif pc==s.b+0x4e8b20 and current["saved"] is not None:
                    assert s.get(s.transition+0xc,"I")==gen+1 and s.get(s.transition+0x10,"I")==0
                    u.context_restore(current["saved"]);u.reg_write(t.R.UC_ARM64_REG_PC,s.b+cut)
                    current["saved"]=None;current["done"]=True
            h=s.u.hook_add(t.t.UC_HOOK_CODE,interleave)
            try:q=s.draw(new,right=(38,22))
            finally:s.u.hook_del(h)
            assert current["ran"] and current["done"] and not current["saved"]
            after=s.draw(new)
            assert not (q["flags"]&128 or after["flags"]&128 or after["kind"] or s.get(s.state,"I"))
            rows.append(dict(base=hex(base),room=hex(room),pc=hex(cut),changed_generation=gen+1,old_manual_owner=False))
    return rows


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--actual",action="store_true")
    parser.add_argument("--expect",default="")
    parser.add_argument("--quick",action="store_true")
    args=parser.parse_args()
    code=P4R1 if args.actual else HERE/"candidate"
    target=Path(r"D:\RE4\mods\crm-p4-r1") if args.actual else code/"private-package"
    manifest=(target/"manifest.json").read_bytes()
    assert hashlib.sha256(manifest).hexdigest().startswith(args.expect.lower())
    path=HERE/("lower-right-actual.json" if args.actual else "lower-right-candidate.json")
    pending=dict(passed=False,state="running",actual_package={"manifest_sha256":hashlib.sha256(manifest).hexdigest(),
                  "patch_sha256":{v["name"]:v["patch_sha256"] for v in json.loads(manifest)["modules"]}},
                 runner_sha256=sha(Path(__file__)))
    path.write_text(json.dumps(pending,indent=2)+"\n")
    plans={n:gun["trace"](n) for n in (3,18)}
    specs=[("first-free",0,(36,-18),3,1.,18,{}),("early-horizontal",4,(36,0),3,1.,18,{}),("mid-horizontal",8,(-36,0),3,1.,18,{}),
           ("late-horizontal",12,(36,0),3,1.,18,{}),("late-up",14,(0,40),3,1.,18,{}),
           ("late-down",14,(0,-40),3,1.,18,{}),("diagonal-flip",16,(42,-35),3,1.,18,{"flip":True}),
           ("last-unit",17,(36,0),3,1.,18,{}),("just-expired",19,(36,0),3,1.,18,{}),
           ("short-raise",2,(32,40),3,1.,3,{"early_player":True}),("dt-half",18,(-38,36),4,.5,18,{}),
           ("dt-two",6,(38,29),2,2.,18,{}),("pulse",13,(36,0),1,1.,18,{}),
           ("wall",13,(-38,31),3,1.,18,{"planes":(((0.,0.,1.),-300.),)}),
           ("lingering-mode17",8,(38,-28),3,1.,18,{"polymorphic":True}),
           ("override-near-limit",13,(36,0),3,1.,18,{"override":True}),
           ("no-manual",12,(0,0),3,1.,18,{})]
    results={}
    checks={}
    for name,src,bundle in (("R7",R7,Path(r"D:\RE4\mods\crm-p3-r7")),("P4R1",code,target)):
        t=cam["load"](src,bundle)
        if src==P4R1:
            # The inherited camera fixture covers the earlier private state.
            # Allow exactly P4R1's manifest-declared tail for current patches.
            original_write=t.Actual.memory_write
            limit=int(t.MAN['state']['end_exclusive'],0)
            def checked_write(self,u,access,address,size,value,data):
                if self.b+0xb2cf10<=address and address+size<=self.b+limit:return
                return original_write(self,u,access,address,size,value,data)
            t.Actual.memory_write=checked_write
        bs=[(0x7100000000,0x7000000000)] if args.quick else [(0x7100000000,0x7000000000),(0x100000000,0x180000000)]
        rows=[];transitions=[];hard=[];gates=[];busy={}
        for b,rt in bs:
            for title,at,xy,hold,dt,n,kw in specs:
                row=manual_series(t,b,rt,plans[n],at,xy,hold,dt,**kw);row["name"]=title;rows.append(row)
            transitions.append(reentry_and_r(t,b,rt,plans[18]))
            if name=="P4R1":
                hard.extend(cuts(t,b,rt,plans[18]))
                gates.extend(protected(t,b,rt,plans[18]))
        # Additional native world-motion runs prove the same result when real
        # 31DCB0/30D540/30D6E0/30DA40, animation roots and head bones feed Chase.
        paired={}
        for title,left,right,run in (("real-manual",(0,0),(36,0),False),
                 ("left-only",(63,0),(0,0),False),("L3-walk-run",(0,63),(0,0),True)):
            rr=motion["series"](t,12,left,run,manager=True,look=right)
            paired[title]=rr
        if name=="P4R1":
            for cut in (11,12,13):
                rr=motion["series"](t,12,(0,0),False,manager=True,clash_at=cut,look=(36,22))
                busy[cut]=rr
        results[name]=dict(manifest_sha256=t.SHA(t.MB),patch_sha256={k:t.SHA(v) for k,v in t.PATCH.items()},
                           cases=rows,reentry_and_R=transitions,native_room_joins=hard,linked_motion=paired,gates=gates,busy_clash=busy)
        print(name,"primary cases",len(rows),"room cuts",len(hard),flush=True)
    r7,r8=results["R7"],results["P4R1"]
    pairs=list(zip(r7["cases"],r8["cases"]))
    def onset(row):return row["frames"][row["onset"]]
    checks["R7 direct cancellation and rendered-eye jump reproduced"]=all(onset(a)["eye_step"]>300 and not onset(a)["flags"]&16
                 for a,b in pairs if a["name"] in ("early-horizontal","mid-horizontal","late-horizontal"))
    checks["P4R1 eye remains in the ease at manual onset"]=all(onset(b)["flags"]&0xb0==0xb0 and onset(b)["eye_step"]<300
                 for a,b in pairs if b["name"] not in ("no-manual","override-near-limit","just-expired"))
    checks["an expired transition keeps the ordinary stick instead of restarting the release"]=all(not onset(b)["flags"]&0xb0
                 for _,b in pairs if b["name"]=="just-expired")
    checks["P4R1 stick has immediate native angular response"]=all(max(abs(v["yaw_response_error_deg"]),abs(v["pitch_response_error_deg"]))<.015
                 for _,b in pairs if b["name"] not in ("no-manual","override-near-limit") for v in b["frames"][b["onset"]:b["onset"]+b["hold"]])
    checks["P4R1 holds user's angle after release"]=all(max(abs(v["yaw_step"]),abs(v["pitch_step"]))<.015
                 for _,b in pairs if b["name"] not in ("no-manual","override-near-limit") for v in b["frames"][b["onset"]+b["hold"]:])
    checks["outside-range handoff avoids an immediate clamp"]=all(abs(onset(b)["pitch_step"])<2. for _,b in pairs if b["override"])
    checks["standing recovery untouched"]=all(max(math.dist(x["eye"],y["eye"]) for x,y in zip(a["frames"],b["frames"]))<.01
                 for a,b in pairs if b["name"]=="no-manual")
    checks["reentry respects manual yaw and physical R remains usable"]=all(abs(row["reentry_new_view_error_deg"])<.01 and
                 row["manual_R_first_step_deg"]>.5 and row["manual_R_kind"]==1 for row in r8["reentry_and_R"])
    checks["native walking / L3 controls retain movement"]=all(
                 max(math.dist(x["pos"],y["pos"]) for x,y in zip(r7["linked_motion"][n],r8["linked_motion"][n]))<.01 and
                 max(math.dist(x["eye"],y["eye"]) for x,y in zip(r7["linked_motion"][n],r8["linked_motion"][n]))<.01
                 for n in ("left-only","L3-walk-run"))
    checks["room commits discard manual ownership"]=all(not row["old_manual_owner"] for row in r8["native_room_joins"])
    checks["menu, map and protected cameras do not start or render manual takeover"]=all(row["camera_gate"]==row["hold_gate"]==0 and row["published_point_untouched"] for row in r8["gates"])
    checks["ordinary soft actions return to the manual direction, hard actions clear its owner"]=all(
                 max(abs(row["resume_yaw_deg"]),abs(row["resume_pitch_deg"]))<.02 if row["kind"] in ("inventory","map","interaction","cutscene") else not int(row["resume_flags"],16)&0xb0
                 for row in r8["gates"])
    checks["busy slot holds preceding rendered view and accepts manual look again on its next eligible frame"]=all(
                 rr[at]["lock_clash"] and rr[at]["eye_step"]<.02 and abs(rr[at]["yaw_step"])<.015
                 and rr[max(at+1,12)]["flags"]&0xb0==0xb0 and abs(rr[max(at+1,12)]["yaw_step"])>.5
                 for at,rr in r8["busy_clash"].items())
    result={**pending,"state":"complete","passed":all(checks.values()),"checks":checks,"results":results,"weapon_traces":plans,
            "linked_fixture_sha256":sha(HERE/"lower-motion-probe.py"),"camera_fixture_sha256":sha(R7/"camera-review/aim-release-proof.py"),
            "weapon_fixture_sha256":sha(R7/"camera-review/punisher-sequence.py"),
            "limits":["Physical Npad pairs, animated poses, scene planes and a fixed 4E10C0 projection landmark are controlled inputs; no physical Switch or room mesh.",
                      "31CC60/31DCB0 produce the weapon state sequence. Three linked samples also advance the ordinary native motion entries/FCV, actual hip/head and player pos before 10470, 19B20, 18990, 13770, 138B0, 19F60/FDF8.",
                      "Load tests replay original 4E8B04..1C at instruction boundaries, not a live OS scheduler. Device video identifies the symptom and timing but has no recorded stick telemetry."]}
    assert r8["manifest_sha256"]==pending["actual_package"]["manifest_sha256"] and r8["patch_sha256"]==pending["actual_package"]["patch_sha256"]
    assert (target/"manifest.json").read_bytes()==manifest and sha(Path(__file__))==pending["runner_sha256"]
    tmp=path.with_suffix(".tmp");tmp.write_text(json.dumps(result,indent=2)+"\n");tmp.replace(path)
    print(checks,flush=True);assert all(checks.values()),checks


if __name__=="__main__":main()
