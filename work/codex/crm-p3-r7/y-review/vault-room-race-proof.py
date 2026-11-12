"""Interleave an actual native room commit with the actual mode-17 vault solver."""
from pathlib import Path
import argparse
import json
import math
import runpy

HERE=Path(__file__).resolve().parent
common=runpy.run_path(str(HERE/"camera-actions-audit.py"))
t,a=common["t"],common["a"]

class RaceScene(t.Actual):
    def memory_write(self,u,access,address,size,value,data):
        permitted={0x4e8b10:(self.g+0x5020,2),0x4e8b18:(self.g+0x5022,1)} if hasattr(self,"g") else {}
        if permitted.get(u.reg_read(t.R.UC_ARM64_REG_PC)-self.b)==(address,size):
            return
        return super().memory_write(u,access,address,size,value,data)


def room_args(s,room):
    s.put(s.g+0x30,"H",room&65535)
    s.put(s.g+0x32,"B",room>>16)


def completed_commit(s,room):
    room_args(s,room)
    s.seed_registers()
    s.u.reg_write(t.R.UC_ARM64_REG_X8,s.g)
    end=s.b+0x4e8b20
    s.u.emu_start(s.b+0x4e8b04,end,count=10000)
    assert s.u.reg_read(t.R.UC_ARM64_REG_PC)==end and s.get(s.g+0x5020,"I")==room


def setup(base,rtld,busy):
    s=RaceScene((((0.,0.,1.),-300.),),base,rtld)
    t.prime(s)
    t.n.warm(s)
    origin=a.xyz(s,s.p+0xa4)
    s.put(s.state,"I",busy)
    return s,tuple(v+d for v,d in zip(origin,(198.,48.,-24.)))


def vault_frame(s,anchor,mode):
    if mode==17:
        return a.poly_vault_frame(s,anchor)
    s.frame(action="vault",anchor=anchor)
    return a.pose(s)


def oracle(base,rtld,busy,room,mode):
    s,anchor=setup(base,rtld,busy)
    completed_commit(s,room)
    result=vault_frame(s,anchor,mode)
    assert s.call("r6_vault_gate")==0
    return result


def race(base,rtld,busy,room,mode,cut,expected):
    s,anchor=setup(base,rtld,busy)
    oldgen=s.get(s.transition+0xc,"I")
    room_args(s,room)
    state={"ran":False,"resume":False,"context":None}
    def interleave(u,pc,size,data):
        if pc==s.b+cut and not state["ran"]:
            state["ran"]=True
            state["context"]=u.context_save()
            u.reg_write(t.R.UC_ARM64_REG_X8,s.g)
            u.reg_write(t.R.UC_ARM64_REG_PC,s.b+0x4e8b04)
        elif pc==s.b+0x4e8b20 and state["context"] is not None:
            assert s.get(s.g+0x5020,"I")==room and s.get(s.transition+0xc,"I")==oldgen+1
            assert s.get(s.transition+0x10,"I")==0 and s.get(s.transition+0x24,"I")==3
            # Separate interrupted camera context: no surrogate helper or patch.
            u.context_restore(state["context"])
            u.reg_write(t.R.UC_ARM64_REG_PC,s.b+cut)
            state["context"]=None
            state["resume"]=True
    h=s.u.hook_add(t.t.UC_HOOK_CODE,interleave)
    try:
        point=vault_frame(s,anchor,mode)
    except Exception as error:
        raise RuntimeError(dict(cut=hex(cut),pc=hex(s.u.reg_read(t.R.UC_ARM64_REG_PC)-s.b),
                                lr=hex(s.u.reg_read(t.R.UC_ARM64_REG_LR)-s.b),
                                room=hex(room),mode=mode,busy=busy,fired=state["ran"],resumed=state["resume"])) from error
    finally:
        s.u.hook_del(h)
    assert state["ran"] and state["resume"] and state["context"] is None
    assert s.get(s.state,"I")==busy and s.get(s.transition+0xc,"I")==oldgen+1
    assert s.get(s.transition+0x10,"I")&1==0 and s.call("r6_vault_gate")==0
    worst=max(abs(x-y) for x,y in zip(point,expected))
    y,p=a.facing(point)
    yy,pp=a.facing(expected)
    return dict(base=hex(base),busy=busy,mode=mode,packed_room=hex(room),cut=hex(cut),
                compared_native_point_delta=worst, yaw_error_deg=math.degrees(a.wrap(y-yy)),
                pitch_error_deg=math.degrees(p-pp),retained_owner_lock=bool(busy),
                generation=s.get(s.transition+0xc,"I"),vault_gate_rejects_stale_pose=True)


def run():
    parser=argparse.ArgumentParser()
    parser.add_argument("--expect",default="")
    parser.add_argument("--out",default="vault-room-race-results.json")
    args=parser.parse_args()
    digest=t.SHA(t.MB)
    assert digest.startswith(args.expect.lower()),digest
    start,stop=t.S["r6_vault_point"],t.S["r6_vault_drop"]
    semantic={"bl r6_camera_hold_gate","ldar w9, [x8]","str d0, [x1]","str w9, [x1, #8]",
              "str d0, [x1, #24]","str w9, [x1, #32]","str x10, [x1, #36]",
              "dmb ish","ldar w11, [x10]"}
    checks=[row["pc"] for row in t.IS["listing"] if start<row["pc"]<stop and
            row.get("file")=="camera-actions.S" and row.get("source") in semantic]
    assert len(checks)==len(semantic)+1 # post-write snapshot and final generation both use LDAR W11
    cuts=[t.S["r6_vault_offsets"],start,*checks]
    cases=[]
    for base,rtld in ((0x7100000000,0x7000000000),(0x100000000,0x180000000)):
        for busy in (0,1):
            for room in (0x101,0x20202):
                for mode in (17,10):
                    expected=oracle(base,rtld,busy,room,mode)
                    for cut in cuts:
                        cases.append(race(base,rtld,busy,room,mode,cut,expected))
    failures=[case for case in cases if case["compared_native_point_delta"]>=.001]
    result=dict(passed=not failures,manifest_sha256=digest,ips_sha256={k:t.SHA(v) for k,v in t.PATCH.items()},
                runner_sha256=t.SHA(Path(__file__).read_bytes()),fixture_sha256=t.SHA((HERE/"camera-actions-audit.py").read_bytes()),
                cases=cases,limits=["Real ARM64 4E8B04..1C room commit executes at controlled instruction boundaries; analytic wall and input samples replace hardware."])
    (HERE/args.out).write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    assert not failures,failures
    print("PASS",len(cases),"real room commits during the nested vault solve",digest)


if __name__=="__main__":
    run()
