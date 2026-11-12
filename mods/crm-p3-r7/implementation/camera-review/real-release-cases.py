"""Re-render true Punisher handler states, both update orders, and repeated taps."""
from pathlib import Path
import argparse
import importlib.util
import json
import math
import runpy
import struct

HERE=Path(__file__).resolve().parent
common=runpy.run_path(str(HERE/"aim-release-proof.py"))
R6=common["R6"]
fn=runpy.run_path(str(HERE/"punisher-sequence.py"))
hud_path=R6.parent/"crm-p3-r4/hud-r4-native-test.py"
spec=importlib.util.spec_from_file_location("release_native_projection",hud_path)
hud=importlib.util.module_from_spec(spec)
spec.loader.exec_module(hud)
wrap,sha=common["wrap"],common["sha"]
projector=hud.Fixture()


def screen(pose,world):
    projector.camera(eye=pose["point"][:3],yaw=math.pi-pose["y"],pitch=pose["p"],fov=pose["point"][7])
    return projector.project(world)[1][:2]


def initial_landmark(p):
    d=tuple(p["point"][i+3]-p["point"][i] for i in range(3))
    dist=math.sqrt(sum(v*v for v in d))
    return tuple(p["point"][i]+d[i]/dist*5200 for i in range(3))


def series(t,plans,order,base,rtld,*,gap=3,mode=10,angle_adjust=0.):
    s=common["scene_type"](t)(base=base,rtld_base=rtld)
    for i in range(18):
        stand=s.draw(0,right=(35 if 4<=i<11 else 0,-18 if 7<=i<12 else 0))
    world=initial_landmark(stand)
    center=screen(stand,world)
    firstbody=None
    cycles=[]
    for number,plan in enumerate(plans):
        view=stand
        for i,(before,after) in enumerate(plan["held"]):
            if i==0 and angle_adjust:
                s.put(s.p+0xb4,"f",view["y"]+angle_adjust)
            shoulder=(view["point"] if mode==17 else None)
            view=s.draw(after,16,input_state=0 if i==0 else before,mode=mode,shoulder=shoulder)
        aimed=view
        actual=plan["release"]
        assert actual[1]&65535==0,actual
        if firstbody is None:firstbody=aimed["body"]
        lowered=[]
        if order=="camera-before-actor":
            lowered.append(s.draw(actual[0],0,input_state=actual[0],mode=mode,shoulder=aimed["point"] if mode==17 else None))
        input_state=actual[0] if order=="actor-before-camera" else actual[1]
        lowered.append(s.draw(actual[1],0,input_state=input_state,mode=10))
        while len(lowered)<gap:
            lowered.append(s.draw(actual[1]))
        stand=lowered[-1]
        xy=screen(stand,world)
        samples=[screen(p,world) for p in (aimed,*lowered)]
        cycles.append(dict(n=number+1,held_frames=len(plan["held"]),release_state=hex(actual[1]),
                           body_deg=math.degrees(aimed["body"]),
                           drift_deg=math.degrees(wrap(aimed["body"]-firstbody)),
                           aim_fov=aimed["point"][7],first_fov=lowered[0]["point"][7],
                           max_early_step=max(math.dist(u,v) for u,v in zip(samples,samples[1:])),
                           rendered_shift=(round(xy[0]-center[0],3),round(xy[1]-center[1],3)),
                           release_steps=[dict(yaw=math.degrees(q["y"]),pitch=math.degrees(q["p"])) for q in lowered]))
    end=[s.draw(0) for _ in range(40)][-1]
    return dict(order=order,base=hex(base),mode=mode,gap=gap,cycles=cycles,
                final_yaw_deg=math.degrees(end["y"]),target_mismatch=math.degrees(wrap(end["y"]-end["body"])),
                final_screen_shift=[v-w for v,w in zip(screen(end,world),center)])


def edge_checks(t,base,rtld):
    Scene=common["scene_type"](t)
    def warmed(vertical=0,planes=()):
        s=Scene(planes,base,rtld)
        for i in range(30):
            p=s.draw(0,right=(24 if 5<=i<14 else 0,vertical if 7<=i<29 else 0))
        return s,p
    result={}
    for sign in (-1,1):
        s,stand=warmed(sign*63)
        for i in range(9):
            aimed=s.draw(0x01010600,16,input_state=0 if i==0 else 0x01010600)
        rows=[s.draw(0x01000000,input_state=0x01010600)]
        rows.extend(s.draw(0) for _ in range(45))
        result[f"extreme_pitch_{sign}"]=[stand["standing"],rows[-1]["standing"]]
    s,stand=warmed()
    s.input(held=16) # genuine physical edge before P enters gun, with no camera draw
    none=[s.draw(0,input_state=0x01000600)]
    none.extend(s.draw(0) for _ in range(20))
    result["no_aim_frame"]=[math.degrees(wrap(none[0]["y"]-stand["y"])),
                            math.degrees(none[0]["p"]-stand["p"])]
    s,stand=warmed()
    for i in range(12):
        aimed=s.draw(0x01010600,16,input_state=0 if i==0 else 0x01010600)
    source=aimed["point"]
    poly=s.draw(0x01010600,16,mode=17,shoulder=source)
    points=[s.draw(0x01000000,0,input_state=0x01010600,mode=17,shoulder=source)]
    points.extend(s.draw(0,mode=17,shoulder=source) for _ in range(2))
    points.extend(s.draw(0) for _ in range(40))
    result["mode17_direct_ordinary"]=[math.degrees(wrap(points[0]["y"]-poly["y"])),
          math.degrees(points[0]["p"]-poly["p"]),math.degrees(wrap(points[-1]["y"]-points[-1]["body"])),
          points[0]["kind"]]
    s,stand=warmed()
    for i in range(12):
        aimed=s.draw(0x01010600,16,input_state=0 if i==0 else 0x01010600)
    eye=aimed["point"][:3]
    distance=math.dist(eye,aimed["point"][3:6])
    y,p=aimed["y"]+.22,aimed["p"]-.18
    direction=(math.sin(y)*math.cos(p),math.sin(p),math.cos(y)*math.cos(p))
    override=(*eye,*(eye[i]+direction[i]*distance for i in range(3)),0.,39.)
    displayed=s.draw(0x01010600,16,override=override)
    first=s.draw(0x01000000,input_state=0x01010600)
    result["actual_override_source"]=[math.degrees(wrap(first["y"]-displayed["y"])),math.degrees(first["p"]-displayed["p"]),
                                     first["point"][7]-displayed["point"][7]]
    manual=s.draw(0,right=(-42,19))
    released=s.draw(0)
    result["manual"]=[manual["kind"],manual["flags"]&0x30,
                      math.degrees(wrap(manual["y"]-first["y"])),math.degrees(wrap(released["y"]-manual["y"]))]
    return result


def hard_checks(t,base,rtld):
    if "r7_release_prepare" not in t.S:return []
    cls=common["scene_type"](t)
    labels=t.S
    cuts=[labels["r7_release_prepare"],labels["r7_prepare_start"]]
    selected={"str x0, [x8, #0xf00]","str w9, [x8, #0xc50]","str w9, [x8, #0xc64]","dmb ish"}
    cuts += [r["pc"] for r in t.IS["listing"] if labels["r7_prepare_start"]<=r["pc"]<labels["r7_prepare_checked"] and
             r.get("file")=="aim-release.S" and r.get("source") in selected]
    assert len(cuts)==6
    rows=[]
    for room in (0x101,0x20202):
        for cut in cuts:
            s=cls(base=base,rtld_base=rtld)
            for _ in range(5):s.draw(0)
            for i in range(5):s.draw(0x01010600,16,input_state=0 if i==0 else 0x01010600)
            assert s.get(s.transition+0x10,"I")&3==3
            generation=s.get(s.transition+0xc,"I")
            s.put(s.g+0x30,"H",room&65535)
            s.put(s.g+0x32,"B",room>>16)
            state={"ctx":None,"fired":False,"done":False}
            def inject(u,pc,size,data):
                if pc==s.b+cut and not state["fired"]:
                    state["fired"]=True;state["ctx"]=u.context_save()
                    u.reg_write(t.R.UC_ARM64_REG_X8,s.g)
                    u.reg_write(t.R.UC_ARM64_REG_PC,s.b+0x4e8b04)
                elif pc==s.b+0x4e8b20 and state["ctx"] is not None:
                    assert s.get(s.transition+0xc,"I")==generation+1 and s.get(s.transition+0x10,"I")==0
                    u.context_restore(state["ctx"])
                    u.reg_write(t.R.UC_ARM64_REG_PC,s.b+cut)
                    state["ctx"]=None;state["done"]=True
            h=s.u.hook_add(t.t.UC_HOOK_CODE,inject)
            try: result=s.draw(0x01010600,0)
            finally:s.u.hook_del(h)
            assert state["fired"] and state["done"] and s.get(s.g+0x5020,"I")==room
            assert s.get(s.b+0xb2cf00,"Q")==0 and result["kind"]==0 and s.get(s.state,"I")==0
            assert s.get(s.transition+0xc,"I")==generation+1
            rows.append(dict(cut=hex(cut),room=hex(room),generation=generation+1,
                             inherited_release_owner=False,inherited_rear_target=False))
    return rows


def exclusions(t,base,rtld):
    if "r7_lower_gate" not in t.S:return {}
    s=common["scene_type"](t)(base=base,rtld_base=rtld)
    for i in range(4):s.draw(0)
    for i in range(5):s.draw(0x01010600,16,input_state=0 if i==0 else 0x01010600)
    s.put(s.pad+0x18,"Q",0)
    assert s.call("r7_lower_gate")==s.p
    result={}
    for label,address,fmt,value in (("map",s.g+0x1a8,"I",1<<31),("menu",s.g+0x1a8,"I",1<<28),
                  ("interaction",s.g+0x5090,"I",0x1000),("event",s.g+0x5090,"I",0x40000),
                  ("unrelated-mode",s.ctrl+0x54,"B",5),("new-room",s.g+0x5020,"I",0x10101),
                  ("unsupported-weapon",s.b+0x1265a28,"Q",s.b+0x33f680),("held-aim",s.pad+0x18,"Q",16),
                  ("player-hard",s.p+0x544,"I",2),("new-game",s.g+0x28,"B",2)):
        prior=s.get(address,fmt);s.put(address,fmt,value)
        result[label]=s.call("r7_lower_gate")==0
        s.put(address,fmt,prior)
    assert all(result.values()),result
    # Caller enters with the P2 lock. A real room commit is covered separately;
    # this controlled second publisher changes one component while it is read.
    tr=s.transition
    s.put(tr+0x24,"I",2);s.put(tr+0x10,"I",67)
    original=bytes(s.u.mem_read(tr+0x28,24))
    before=struct.pack("<6f",121,1550,-1012,400,1600,1211)
    target=s.g+0x14c
    s.u.mem_write(target,before)
    pc=next(r["pc"] for r in t.IS["listing"] if labels_in(t,r,"r7_live_release_source","r7_live_done") and r.get("source")=="dmb ishld")
    fired=[]
    h=s.u.hook_add(t.t.UC_HOOK_CODE,lambda u,p,z,d:(s.put(target,"f",480.),fired.append(p)),begin=s.b+pc,end=s.b+pc)
    s.seed_registers()
    for reg,value in ((t.R.UC_ARM64_REG_X21,s.state),(t.R.UC_ARM64_REG_X25,s.g),(t.R.UC_ARM64_REG_X26,s.p)):
        s.u.reg_write(reg,value)
    end=s.b+0x1c1fff0;s.u.reg_write(t.R.UC_ARM64_REG_LR,end);s.stop_pc=end
    try:s.u.emu_start(s.b+t.S["r7_live_release_source"],end,count=50000)
    finally:s.u.hook_del(h)
    assert fired and original==bytes(s.u.mem_read(tr+0x28,24))
    result["torn-real-display-point"]=True
    s.put(tr+0x10,"I",0x31);s.put(s.b+0xb2cde0+0x58,"Q",s.p)
    s.put(s.b+0xb2cde0+0x60,"I",s.get(s.g+0x5020,"I"));s.put(s.b+0xb2cde0+0x64,"I",s.get(tr+0xc,"I"))
    s.put(s.b+0xb2cde0+0x6c,"f",.3)
    for label,body,right,expected in (("same-body",.3,0,1),("new-body",1.,0,0),("new-right",.3,40,0)):
        s.input(held=0,rx=right);s.put(s.p+0xb4,"f",body)
        assert s.call("r7_reentry_heading",(s.p,s.g))==expected,label
        result[label]=True
    return result


def labels_in(t,row,start,end):
    return t.S[start]<=row["pc"]<t.S[end] and row.get("file")=="aim-release.S"


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--variant",choices=["candidate","actual"],default="candidate")
    parser.add_argument("--quick",action="store_true")
    parser.add_argument("--expect",default="",help="Expected R7 manifest SHA-256 or prefix")
    args=parser.parse_args()
    source=HERE/"candidate" if args.variant=="candidate" else HERE.parent
    package=source/"private-package" if args.variant=="candidate" else Path(r"D:\RE4\mods\crm-p3-r7")
    manifest=(package/"manifest.json").read_bytes();target_digest=sha(manifest)
    assert target_digest.startswith(args.expect.lower()),target_digest
    manifest_data=json.loads(manifest)
    if args.variant=="actual":assert manifest_data["id"]=="RE4-CRM-P3R7"
    destination=HERE/f"punisher-{args.variant}.json"
    target={"manifest_sha256":target_digest,"patch_sha256":{m["name"]:m["patch_sha256"] for m in manifest_data["modules"]}}
    destination.write_text(json.dumps({"passed":False,"state":"running","actual_package":target,
                                      "runner_sha256":sha(Path(__file__).read_bytes())},indent=2)+"\n")
    plans=[fn["trace"](n) for n in (18,7,2,7,7)]
    res={}
    for name,code,bundle in [("R6",R6,Path(r"D:\RE4\mods\crm-p3-r6")),("R7",source,package)]:
        t=common["load"](code,bundle)
        rows=[];edges=[];hard=[];guards=[]
        for b,rt in ([(0x7100000000,0x7000000000)] if args.quick else [(0x7100000000,0x7000000000),(0x100000000,0x180000000)]):
            for order in ("camera-before-actor","actor-before-camera","actor-before-input"):
                row=series(t,plans,order,b,rt)
                rows.append(row)
                print(name,order,[(round(z["drift_deg"],1),z["rendered_shift"]) for z in row["cycles"]],
                      "final",row["final_screen_shift"],flush=True)
            edge=edge_checks(t,b,rt)
            print(name,"edges",edge,flush=True)
            edges.append(edge)
            hard.extend(hard_checks(t,b,rt))
            guards.append(exclusions(t,b,rt))
        res[name]=dict(manifest_sha256=t.SHA(t.MB),patch_sha256={k:t.SHA(v) for k,v in t.PATCH.items()},rows=rows,edges=edges,
                       native_hard_resets=hard,exclusions=guards)
    report=dict(actual_package={k:res["R7"][k] for k in ("manifest_sha256","patch_sha256")},
                results=res,punisher_traces=plans,runner_sha256=sha(Path(__file__).read_bytes()),
                fixture_sha256=sha((HERE/"aim-release-proof.py").read_bytes()),
                weapon_fixture_sha256=sha((HERE/"punisher-sequence.py").read_bytes()),
                limits=["Punisher (Wep01/FN57) registration and 31CC60/31DCB0 transition run with native animation data and a held-device virtual read boundary.",
                        "Original camera publications 1220C/11F30, 19B20 with native 317630/33CB00, 18520, 18990, 13770, 138B0, 19F60 and FDF8 render each supplied player frame; 4E10C0 projects a fixed fixture landmark. The landmark and room planes represent no measured physical merchant coordinates."])
    checks={
      "R6 reproduced across scheduled orders":all(r["cycles"][-1]["drift_deg"]>40 and abs(r["final_screen_shift"][0])>100 for r in res["R6"]["rows"]),
      "R7 repeated gun/scene alignment":all(max(abs(c["drift_deg"]) for c in r["cycles"])<.012 and
                        abs(r["target_mismatch"])<.012 and math.hypot(*r["final_screen_shift"])<.15 for r in res["R7"]["rows"]),
      "R7 early motion":all(max(c["max_early_step"] for c in r["cycles"])<40 for r in res["R7"]["rows"]),
      "R7 unsampled tap/extreme pitch/mode17/manual/override":all(
           max(abs(e[k][1]-e[k][0]) for k in ("extreme_pitch_-1","extreme_pitch_1"))<1e-5 and
           max(map(abs,e["no_aim_frame"]))<.2 and max(map(abs,e["mode17_direct_ordinary"][:2]))<1.2 and
           abs(e["mode17_direct_ordinary"][2])<.012 and e["mode17_direct_ordinary"][3]==2 and
           max(map(abs,e["actual_override_source"]))<1.2 and e["manual"][:2]==[0,0]
           for e in res["R7"]["edges"])}
    report.update(passed=all(checks.values()),checks=checks)
    assert report["actual_package"]==target
    assert (package/"manifest.json").read_bytes()==manifest, "package changed during replay"
    tmp=destination.with_suffix(".tmp")
    tmp.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    tmp.replace(destination)
    assert all(checks.values()),checks


if __name__=="__main__":
    main()
