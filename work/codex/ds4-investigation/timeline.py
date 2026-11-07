"""Diagnostic-only host-input ablation timeline. Not deployable input gating."""
import argparse, hashlib, importlib.util, json, math, sys, struct
from pathlib import Path

PROBE = Path("D:/RE4/work/codex/crm-p4-ds2/probe_raise.py")
WALL = 5000.

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, Path(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

p = load("timeline_probe_raise", PROBE)

LOCKED_STATES = ([0, 6, 0], [0, 6, 1, 4])
UNLOCKED_STATES = ([0, 6, 1, 0], [0, 6, 1, 1])

def is_locked(q):
    st = q.get("state")
    if st is None:
        return False
    s3 = tuple(st[:3])
    if s3 in [tuple(x) for x in LOCKED_STATES]:
        return True
    if s3 == (0, 6, 1) and len(st) >= 4 and st[3] == 4:
        return True
    return False

def is_unlocked(q):
    st = q.get("state")
    if st is None:
        return False
    return tuple(st) in [tuple(x) for x in UNLOCKED_STATES]

def sha256_of(path):
    if not path:
        return None
    pth = Path(path)
    if not pth.exists():
        return None
    return hashlib.sha256(pth.read_bytes()).hexdigest()

def run(bundle, axis, direction, mode, frames, dt, tail_limit, weapon):
    pkg = p.setup(Path(bundle))
    class TailProbe(p.fire.Fire):
        def __init__(self,*args):
            self.tail_events=[]
            super().__init__(*args)
        def _extern(self,u,pc,size,data):
            if pc==0x31dc74:
                before=u.reg_read(p.h.reg.UC_ARM64_REG_W0)
                st=list(self.r(self.p+0x114,4));t=self.val(self.p+0x2fc,'f')
                override=tail_limit is not None and st==[0,6,1,4] and t>=tail_limit
                if override:u.reg_write(p.h.reg.UC_ARM64_REG_W0,1)
                self.tail_events.append(dict(frame=self.elapsed,clip=t,state=st,native_done=before,override=override))
            return super()._extern(u,pc,size,data)
    assets=p.h.register(weapon);old_assets=p.h.a.beam.HERE
    try:
        if assets:p.h.a.beam.HERE=assets
        f = TailProbe(weapon, dt, (220., 1700., -2400.),
                        (0., math.sin(.25), math.cos(.25)), WALL)
    finally:p.h.a.beam.HERE=old_assets
    f.sensor(299, 0., 0.)
    f.entry()
    rows = []
    first_beam = None
    for i in range(frames):
        frame = i + 1
        f.sensor(300 + i, 0., 0.)
        pre = dict(state=list(f.r(f.p+0x114,4)))
        lock = mode == "lock" and pre is not None and is_locked(pre)
        unlock_evt = "stable-unlock" if (mode == "lock" and pre is not None and is_unlocked(pre)) else None
        req_x, req_y = (direction, 0) if axis == "x" else (0, direction)
        app_x, app_y = (0, 0) if lock else (req_x, req_y)
        f.w(0xB2C7B8, p.h.pack("ii", app_x, app_y))
        before = pre.get("state") if pre is not None else None
        f.input_step()
        row = f.frames[-1]
        after = row.get("state")
        contact = p.fire.cast(row, WALL)
        if contact is not None and first_beam is None:
            first_beam = frame
        rows.append(dict(
            frame=frame,
            state_before=list(before) if before is not None else None,
            state_after=list(after) if after is not None else None,
            tf=f.val(f.p + 0x2FC, "f"),
            raw_2F8=f.r(f.p + 0x2F8, 16).hex(),
            raw_300=f.r(f.p + 0x300, 4).hex(),
            raw_304=f.r(f.p + 0x304, 4).hex(),
            raw_308=f.r(f.p + 0x308, 4).hex(),
            phase=f.val(p.h.S0 + 0x18, "I"),
            age=f.val(p.h.S0 + 0x40, "f"),
            fade=f.val(p.h.S0 + 0x44, "f"),
            manual=f.val(p.h.S0 + 0x4C, "I"),
            mapped_after=list(struct.unpack("<ii",f.r(0xb2c7b8,8))),
            published_right=list(struct.unpack("<ii",f.r(0xb2c7c0,8))),
            blend=f.val(0xB2CF68, "f"),
            control28=f.val(f.control + 0x28, "f"),
            joints=row.get("joints"),
            contact=contact,
            first_beam=first_beam,
            requested=[req_x, req_y],
            applied=[app_x, app_y],
            lock=lock,
            unlock=unlock_evt,
        ))
    return dict(pkg_meta=getattr(pkg, "meta", None),
                manifest_sha256=sha256_of(Path(bundle)/'manifest.json'),tail_events=f.tail_events,
                rows=rows, first_beam=first_beam,
                profile=dict(bundle=bundle, axis=axis, direction=direction,
                             mode=mode, frames=frames, dt=dt,tail_limit=tail_limit,weapon=weapon))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", default="D:/RE4/mods/crm-p4-ds3-hand")
    ap.add_argument("--axis", choices=["x", "y"], default="x")
    ap.add_argument("--direction", type=int, required=True)
    ap.add_argument("--mode", choices=["baseline", "lock"], default="baseline")
    ap.add_argument("--frames", type=int, default=32)
    ap.add_argument("--dt", type=float, default=1.)
    ap.add_argument('--tail-limit',type=float)
    ap.add_argument('--weapon',default='wep01')
    ap.add_argument("--output", type=Path, required=True)
    a = ap.parse_args()
    if not -63 <= a.direction <= 63:
        ap.error("direction outside mapped +/-63")
    script_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    if not (math.isfinite(a.dt) and 0<a.dt<=4):ap.error('dt outside (0,4]')
    res = run(a.bundle, a.axis, a.direction, a.mode, a.frames, a.dt,a.tail_limit,a.weapon)
    out = dict(meta=dict(script_sha256=script_sha,
                         bundle=a.bundle,
                         pkg_meta=res["pkg_meta"],
                         manifest_sha256=res["manifest_sha256"]),
               diagnostic_only=True,
               deployable=False,
               note="Host input ablation; not real input gating.",
               input_profile=res["profile"],
               rows=res["rows"],
               tail_events=res['tail_events'],
               first_beam=res["first_beam"])
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(out, indent=1, allow_nan=False) + "\n",
                        encoding="utf-8")
    locked = [r["frame"] for r in out["rows"] if r["lock"]]
    print("name=", Path(a.output).name, "mode=", a.mode,
          "frames=", len(out["rows"]), "first_beam=", out["first_beam"])
    print("locked_frames count=", len(locked), "head=", locked[:8])

if __name__ == "__main__":
    main()
