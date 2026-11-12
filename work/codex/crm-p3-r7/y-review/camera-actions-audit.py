"""Independently exercise actual IPS bytes for rear handoff, lock gaps and vault mode 17.

This deliberately does not assemble the active source tree. The parent may edit code
while the last package and its islands map remain intact. The transition fixture
still checks all four IPS hashes, the module code hashes in mapped memory, and title.
"""
import argparse
import importlib.util
import json
import math
from pathlib import Path
import struct
import types

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def test_fixtures():
    transition_path = ROOT / "transition-r6-actual-test.py"
    source = transition_path.read_text(encoding="utf-8")
    for prefix in ("for k,v in MAN['assembly_sha256'].items():", "for k,v in IS['source_files'].items():"):
        source = "\n".join(line for line in source.split("\n") if not line.startswith(prefix))
    t = types.ModuleType("audit_actual_transition")
    t.__file__ = str(transition_path)
    exec(compile(source, str(transition_path), "exec"), t.__dict__)
    action_path = ROOT / "camera-actions-test.py"
    source = action_path.read_text(encoding="utf-8")
    lo = source.index("sp=importlib.util.spec_from_file_location")
    hi = source.index("from unicorn import", lo)
    a = types.ModuleType("audit_actual_actions")
    a.__file__ = str(action_path)
    a.t = t
    source = source[:lo] + source[hi:]
    source = source.replace("assert hits==['join','chase','offset','collision','final'],hits", "scene.last_vault_hits=hits")
    exec(compile(source, str(action_path), "exec"), a.__dict__)
    return t, a


t, a = test_fixtures()


def vault_gap(base, rtld, busy):
    scene = t.Actual(base=base, rtld_base=rtld)
    t.prime(scene)
    t.n.warm(scene)
    original = a.pose(scene)
    origin = a.xyz(scene, scene.p + 0xa4)
    scene.put(scene.state, "I", busy)
    anchor = tuple(v+d for v, d in zip(origin, (20., 72., 19.)))
    moved = a.poly_vault_frame(scene, anchor)
    yaw0, pitch0 = a.facing(original)
    yaw1, pitch1 = a.facing(moved)
    result = dict(busy=busy, calls=scene.last_vault_hits,
                  yaw_error_deg=math.degrees(a.wrap(yaw1-yaw0)),
                  pitch_error_deg=math.degrees(pitch1-pitch0), fov_old=original[7],
                  fov_new=moved[7], lock=scene.get(scene.state, "I"))
    scene.put(scene.state, "I", 0)
    recovered = a.poly_vault_frame(scene, anchor)
    result["recovery_error_deg"] = math.degrees(a.wrap(a.facing(recovered)[0]-yaw0))
    return result


def vault_tangent(base,rtld):
    scene=t.Actual((((0.,0.,1.),-300.),),base,rtld)
    t.prime(scene)
    t.n.warm(scene)
    pos=a.xyz(scene,scene.p+0xa4)
    original=a.pose(scene)
    selected=[]
    copy=t.S.get("r6_join_copy")
    extra=None
    if copy is not None:
        extra=scene.u.hook_add(t.t.UC_HOOK_CODE,
            lambda u,pc,size,data:selected.append(hex(u.reg_read(t.R.UC_ARM64_REG_X8)-scene.b)),
            begin=scene.b+copy,end=scene.b+copy)
    rows=[]
    try:
        for frame in range(1,9):
            prev_hits=len(scene.lower)
            anchor=(pos[0]+frame*33.,pos[1]+math.sin(frame*math.pi/9)*55.,pos[2]-frame*4.)
            point=a.poly_vault_frame(scene,anchor)
            rows.append(dict(frame=frame,collision_hits=sum(bool(row["hit"]) for row in scene.lower[prev_hits:]),
                        player_dx=anchor[0]-pos[0],eye_dx=point[0]-original[0],target_dx=point[3]-original[3],
                        chosen_source=selected[-1] if copy is not None else "legacy"))
    finally:
        if extra is not None:
            scene.u.hook_del(extra)
    return dict(rows=rows)


class StickScene(t.Actual):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.axes = (0, 0)
        self.analog_flags = 0
        self.busy_input = False
        self.pin_gap = False
        self.input_trace = []

    def input(self, axes=(0, 0), held=0, **kwargs):
        if self.busy_input:
            self.put(self.state, "I", 1)
        if self.pin_gap:
            self.put(self.state+4, "I", 0)
        body, result = super().input(axes=self.axes, held=held | self.analog_flags, **kwargs)
        self.input_trace.append(dict(held=result, body=body, lock=self.get(self.state, "I")))
        if self.busy_input:
            assert self.get(self.state, "I") == 1
            self.put(self.state, "I", 0)  # owner releases after this input frame
        return body, result


def manual_gap(base, rtld, gap):
    scene = StickScene(base=base, rtld_base=rtld)
    t.prime(scene)
    t.n.warm(scene)
    scene.axes, scene.analog_flags = (63, 0), 4
    for _ in range(18):
        final = scene.frame()
    scene.call("r6_queue_rear", (scene.p, scene.g))
    points=[]
    for frame in range(6):
        scene.busy_input = gap == "busy" and frame == 2
        scene.pin_gap = gap == "pin" and frame == 2
        point = scene.frame()
        points.append(dict(frame=frame, **scene.input_trace[-1],
                           yaw=point["yaw"], freeze=scene.get(scene.b+0xb2cde0+0x70, "I"),
                           kind=scene.get(scene.b+0xb2cde0+0x68, "I")))
    return dict(gap=gap, start_yaw=final["yaw"], points=points)


def timing(base, rtld, dt, walking=False):
    scene = StickScene(base=base, rtld_base=rtld)
    t.prime(scene)
    scene.put(scene.g+0xa4, "f", dt)
    scene.axes, scene.analog_flags = (0,-63), 2
    if walking:
        for _ in range(20):
            scene.frame()
    scene.want_sprint = True
    samples=[(0,1<<15)] # first L3 edge, then release; the native RUN latch persists
    tracker=[0]
    def actual_press(u,pc,size,data):
        k=tracker[0]
        old,new=samples[0] if k==0 else ((1<<15,0) if k==1 else (0,0))
        tracker[0]+=1
        scene.u.mem_write(scene.mid+0x10,struct.pack("<II",old,new))
        previous=0 if k==0 else scene.input_trace[-1]["held"]
        scene.put(scene.pad+0x10,"Q",previous)
    dest=scene.b+0x260a9c
    hook=scene.u.hook_add(t.t.UC_HOOK_CODE,actual_press,begin=dest,end=dest)
    stamps=[]
    try:
        for k in range(1, math.ceil(33/dt)+4):
            scene.frame()
            phase=scene.get(scene.b+0xb2cc80, "I")
            stamps.append(dict(frame=k,phase=phase,elapsed=scene.get(scene.b+0xb2cc84,"f"),
                               held=scene.input_trace[-1]["held"]))
            if phase == 2:
                break
    finally:
        scene.u.hook_del(hook)
    assert all(s["held"]&64 for s in stamps)
    return dict(dt=dt, walking_at_press=walking, first=stamps[:3],end=stamps[-2:], units=stamps[-1]["frame"]*dt)


def reload_case_type():
    path=ROOT/"release-loader.py"
    spec=importlib.util.spec_from_file_location("audit_reload_release",path)
    rel=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rel)
    assert rel.meta["manifest_sha256"]==t.SHA(t.MB)
    fixture=ROOT.parent/"crm-p3-r3"/"aim-dispatch-test.py"
    source=fixture.read_text(encoding="utf-8").split("\nstarted=time.monotonic()")[0]
    lo=source.index("from build_layout import SOURCE_FILES")
    hi=source.index("original=Path(",lo)
    source=source[:lo]+source[hi:]
    scope={"__file__":str(fixture),"__name__":"actual_reload_observer",
           "main":rel.bins["main"],"sdk":rel.bins["sdk"],"sub":rel.bins["subsdk0"],
           "ms":rel.symbols["main"],"ss":rel.symbols["sdk"],"us":rel.symbols["subsdk0"]}
    exec(compile(source,str(fixture),"exec"),scope)
    return rel.make_case(scope),rel.symbols["sdk"]["moving_aim_sdk"]


def reload_rear(base, rtld, case_type, sdk_move):
    scene=StickScene(base=base,rtld_base=rtld)
    t.prime(scene)
    t.n.warm(scene)
    scene.axes,scene.analog_flags=(63,0),4
    for _ in range(18):
        scene.frame()
    scene.call("r6_queue_rear",(scene.p,scene.g))
    points=[]
    for _ in range(6):
        points.append(scene.frame())
    rear=scene.b+0xb2cde0
    assert scene.get(rear+0x68,"I")==scene.get(rear+0x70,"I")==1
    ref=scene.get(rear+0x78,"f")
    yaw=points[-1]["yaw"]
    c=case_type(base)
    c.w(c.p+0x116,bytes((4,1))) # unheld reload, native stage
    c.w(c.base+0x124ec50,struct.pack("<Q",64)) # active sprint
    c.w(c.state+0x30,struct.pack("<ii",4096,0))
    c.w(c.g+0x14c,struct.pack("<8f",*a.pose(scene)))
    for off,length in ((0xb2cc40,0x70),(0xb2cde0,0x220)):
        blob=bytearray(scene.u.mem_read(scene.b+off,length))
        for pos in range(0,len(blob),8):
            owner=struct.unpack_from("<Q",blob,pos)[0]
            if owner in (scene.p,scene.g):
                struct.pack_into("<Q",blob,pos,c.p if owner==scene.p else c.g)
        c.w(c.base+off,bytes(blob))
    c.w(c.base+0xb2c744,struct.pack("<I",1))
    c.w(c.base+0xb2c748,struct.pack("<Q",c.p))
    c.w(c.g+0x5020,bytes(scene.u.mem_read(scene.g+0x5020,4)))
    before=(c.rf(c.p+0xa4),c.rf(c.p+0xac))
    optional=[]
    h=c.u.hook_add(t.t.UC_HOOK_CODE,lambda u,pc,size,data: optional.append(u.reg_read(t.R.UC_ARM64_REG_X5)),
                   begin=c.sb+sdk_move,end=c.sb+sdk_move)
    try:
        assert c.quick(0)
        assert c.checked(1)==c.p and c.native_calls==1
    finally:
        c.u.hook_del(h)
    dx=c.rf(c.p+0xa4)-before[0]
    dz=c.rf(c.p+0xac)-before[1]
    direction=math.atan2(dx,dz)
    return dict(reference_yaw_deg=math.degrees(ref), current_yaw_deg=math.degrees(yaw),
                left_angle_deg=90., actual_dx=dx,actual_dz=dz,optional_vector_ptr=optional,
                error_deg=math.degrees(a.wrap(direction-(ref-math.pi*.5))),
                render_relative_error_deg=math.degrees(a.wrap(direction-(yaw-math.pi*.5))))


def stale_lower(base,rtld):
    scene=t.Actual(base=base,rtld_base=rtld)
    t.prime(scene)
    t.n.warm(scene)
    scene.put(scene.p+0xb4,"f",-1.7)
    for _ in range(6):
        scene.frame(action="aim")
    assert scene.get(scene.transition+0x10,"I")&2
    reached=[]
    def generation_commit(u,pc,size,data):
        if not reached:
            gen=scene.get(scene.transition+0x0c,"I")
            scene.put(scene.transition+0x0c,"I",gen+1)
            scene.put(scene.transition+0x24,"I",3)
            scene.put(scene.transition+0x10,"I",0)
            reached.append(gen+1)
    dest=scene.b+t.S["r6_begin_rear"]
    h=scene.u.hook_add(t.t.UC_HOOK_CODE,generation_commit,begin=dest,end=dest)
    try:
        rejected=scene.frame(action="lower")
    finally:
        scene.u.hook_del(h)
    assert reached
    rear=scene.b+0xb2cde0
    rows=[dict(kind=scene.get(rear+0x68,"I"),yaw=rejected["yaw"],
               flags=scene.get(scene.transition+0x10,"I"),gen=scene.get(rear+0x64,"I"),
               live_gen=scene.get(scene.transition+0xc,"I"))]
    scene.put(scene.p+0xb4,"f",1.)
    for _ in range(5):
        frame=scene.frame()
        rows.append(dict(kind=scene.get(rear+0x68,"I"),yaw=frame["yaw"],
                         flags=scene.get(scene.transition+0x10,"I"),gen=scene.get(rear+0x64,"I"),
                         live_gen=scene.get(scene.transition+0xc,"I")))
    return dict(stages=rows, new_player_yaw=1., stale_target=scene.get(rear+0x6c,"f"))


def repeat_rear(base,rtld,kind,repeat):
    scene=StickScene(base=base,rtld_base=rtld)
    t.prime(scene)
    t.n.warm(scene)
    if kind=="manual":
        scene.axes,scene.analog_flags=(63,0),4
        for _ in range(18):
            scene.frame()
        scene.call("r6_queue_rear",(scene.p,scene.g))
        for _ in range(6):
            scene.frame()
    else:
        scene.axes,scene.analog_flags=(0,-63),2
        scene.want_sprint=True
        for _ in range(39):
            scene.frame()
        assert scene.get(scene.b+0xb2cc80,"I")==2
    body=scene.get(scene.p+0xb4,"f")
    if repeat:
        scene.call("r6_queue_rear",(scene.p,scene.g))
    start_reference=scene.get(scene.b+0xb2cde0+0x78,"f") if kind=="manual" else scene.get(scene.b+0xb2cc94,"f")
    after=[scene.frame() for i in range(12)]
    endbody=scene.get(scene.p+0xb4,"f")
    return dict(kind=kind,extra_R=repeat,body_before_deg=math.degrees(body),
                body_after_deg=math.degrees(endbody),change_deg=math.degrees(a.wrap(endbody-body)),
                before_ref_deg=math.degrees(start_reference),
                after_ref_deg=math.degrees(scene.get(scene.b+0xb2cde0+0x78,"f")),
                yaw_deg=math.degrees(after[-1]["yaw"]))


def boundaries(base,rtld,event):
    scene=StickScene(base=base,rtld_base=rtld)
    t.prime(scene)
    t.n.warm(scene)
    scene.axes,scene.analog_flags=(63,0),4
    for _ in range(18):
        scene.frame()
    scene.call("r6_queue_rear",(scene.p,scene.g))
    for _ in range(3):
        last=scene.frame()
    rear=scene.b+0xb2cde0
    assert scene.get(rear+0x68,"I")==1 and scene.get(rear+0x70,"I")==1
    if event=="steer":  # a deliberate 90-degree left-stick change
        scene.axes,scene.analog_flags=(0,63),1
        point=scene.frame()
    elif event=="manual":
        point=scene.frame(rx=29,ry=18)
    elif event=="menu":
        point=scene.frame(action="menu")
    elif event=="room":
        scene.seed_registers()
        scene.u.reg_write(t.R.UC_ARM64_REG_LR,scene.b+0x1c1fff0)
        scene.stop_pc=scene.b+0x1c1fff0
        scene.u.emu_start(scene.b+t.S["camera_r5_room_commit"],scene.stop_pc,count=10000)
        point=scene.frame()
    elif event=="player":
        old=scene.p
        scene.p=(old+0x4000000+4095)&~4095
        assert all(scene.p+0x1fff < lo or scene.p > hi for lo,hi,_ in scene.u.mem_regions())
        scene.u.mem_map(scene.p,0x2000)
        scene.u.mem_write(scene.p,bytes(scene.u.mem_read(old,0x1000)))
        scene.put(scene.b+0x113b398,"Q",scene.p)
        point=scene.frame()
    elif event=="camera_busy":
        locked=[]
        def clash(u,pc,size,data):
            if pc==scene.b+0x19ccc and not locked:
                scene.put(scene.state,"I",1)
                locked.append(True)
            elif pc==scene.b+0x19cd0 and locked and scene.get(scene.state,"I")==1:
                scene.put(scene.state,"I",0)
        h=scene.u.hook_add(t.t.UC_HOOK_CODE,clash)
        try:
            point=scene.frame()
        finally:
            scene.u.hook_del(h)
        assert locked
    else:
        raise AssertionError(event)
    first=dict(kind=scene.get(rear+0x68,"I"),freeze=scene.get(rear+0x70,"I"),
               turn_deg=math.degrees(a.wrap(point["yaw"]-last["yaw"])),
               world_yaw=math.degrees(scene.get(scene.p+0xb4,"f")))
    after=scene.frame()
    return dict(event=event,first=first,
                next_kind=scene.get(rear+0x68,"I"),next_freeze=scene.get(rear+0x70,"I"),
                next_turn_deg=math.degrees(a.wrap(after["yaw"]-point["yaw"])))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--expect", help="Expected manifest SHA-256 prefix", default="")
    parser.add_argument("--out", default="camera-actions-audit-results.json")
    parser.add_argument("--check", action="store_true", help="Require the camera regression fixes")
    args=parser.parse_args()
    manifest=t.SHA(t.MB)
    assert manifest.startswith(args.expect.lower()), manifest
    result=dict(manifest=manifest, manifest_sha256=manifest,
                ips_sha256={name:t.SHA(blob) for name,blob in t.PATCH.items()},
                island_map_sha256=t.SHA(t.IB),runner_sha256=t.SHA(Path(__file__).read_bytes()),
                limits=["Original ARM camera, collision, input and ammunition-movement paths run against sampled pads, analytic planes and modeled imported math.",
                        "The hard-reset race inserts the original commit's generation, action and flags writes at a controlled instruction boundary. No hardware scheduler or physical console is simulated."],
                vault=[],vault_tangent=[],manual=[],timing=[],reload=[],hard_reset=[],repeat=[],boundaries=[])
    case_type,sdk_move=reload_case_type()
    for base,rtld in [(0x7100000000,0x7000000000),(0x100000000,0x180000000)]:
        for busy in (0,1):
            result["vault"].append(dict(base=hex(base),**vault_gap(base,rtld,busy)))
        result["vault_tangent"].append(dict(base=hex(base),**vault_tangent(base,rtld)))
        for gap in ("normal","busy","pin"):
            result["manual"].append(dict(base=hex(base),**manual_gap(base,rtld,gap)))
        for dt in (.5,1.,2.):
            for walking in (False,True):
                result["timing"].append(dict(base=hex(base),**timing(base,rtld,dt,walking)))
        result["reload"].append(dict(base=hex(base),**reload_rear(base,rtld,case_type,sdk_move)))
        result["hard_reset"].append(dict(base=hex(base),**stale_lower(base,rtld)))
        for kind in ("manual","sprint"):
            for press in (False,True):
                result["repeat"].append(dict(base=hex(base),**repeat_rear(base,rtld,kind,press)))
        for event in ("steer","manual","menu","room","player","camera_busy"):
            result["boundaries"].append(dict(base=hex(base),**boundaries(base,rtld,event)))
    for key in ("vault","timing","reload","hard_reset","repeat","boundaries"):
        for row in result[key][:len(result[key])//2]:
            print(key,row)
    for row in result["manual"][:3]:
        print("manual",row["gap"],[(v["held"],v["freeze"],round(v["body"],4)) for v in row["points"]])
    failures=[]
    if args.check:
        for key, predicate in (
                ("vault",lambda r: max(abs(r["yaw_error_deg"]),abs(r["pitch_error_deg"]))<.05),
                ("vault_tangent",lambda r: sum(x["collision_hits"] for x in r["rows"])>0 and
                                            abs(r["rows"][-1]["target_dx"])>100. and
                                            all(x["chosen_source"]!="0x1132050" for x in r["rows"] if x["collision_hits"])),
                ("timing",lambda r: r["units"]==30.),
                ("manual",lambda r: all((v["held"]&15)==1 for v in r["points"])),
                ("reload",lambda r: abs(r["error_deg"])<.5),
                ("hard_reset",lambda r: all(v["kind"]==0 for v in r["stages"])),
                ("repeat",lambda r: abs(r["change_deg"])<1.)):
            failures.extend((key,row) for row in result[key] if not predicate(row))
        for row in result["boundaries"]:
            expected={"steer":(1,0),"manual":(0,0),"menu":(0,0),"room":(0,0),"player":(0,0)}
            if row["event"] in expected and (row["first"]["kind"],row["first"]["freeze"])!=expected[row["event"]]:
                failures.append(("boundary",row))
            if row["event"]=="camera_busy" and (abs(row["first"]["turn_deg"])>14.4 or abs(row["next_turn_deg"])>14.4):
                failures.append(("camera busy turn",row))
        result["passed"]=not failures
        result["failed_cases"]=[key for key,_ in failures]
    (HERE/args.out).write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    assert not failures, failures


if __name__ == "__main__":
    main()
