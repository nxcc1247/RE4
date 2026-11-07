
"""Diagnostic-only probe: right push pulse timing, phase/owner/manual/handoff frames. No assertions."""
import argparse, hashlib, importlib.util, json, math, struct, sys
from pathlib import Path

ROOT = Path("D:/RE4")
P4 = ROOT / "work/codex/crm-p4-r1"
HD = P4 / "aim-review"
RE = ROOT / "work/codex/crm-p4-r2-fix/tests/retain_effects.py"
sys.dont_write_bytecode = True
sys.path.insert(0, str(HD))

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, Path(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

# re_mod first: it sets pydeps so later modules share the same hand10 instance.
re_mod = load("probe_retain_effects", RE)
fire = load("probe_fire", HD / "hand-firing-test.py")
h = fire.h  # do NOT load a separate hand10
fire.V = "p4r1"

CASES = {"f2-5": (2, 5), "f9-12": (9, 12), "f16-19": (16, 19), "quiet": (0, 0), "sustained": (2, 20)}
WALL = 5000.

def setup(bundle):
    pkg = re_mod.package(Path(bundle))
    h.official10 = lambda: pkg
    return pkg

def three(f, addr):
    return list(h.p["read3"](f, addr))

def patch_sites(f, experiment):
    """Return list of {pc, original_hex, replacement_hex, applied} for audited manual patches."""
    audit = [
        dict(pc=5123332, comment="aim-r8-main.S:787 manual cancellation"),
        dict(pc=5452196, comment="aim-r8-main.S:1499 warm skip"),
    ]
    NOP_HEX = "1f2003d5"
    out = []
    for site in audit:
        original = f.r(site["pc"], 4)
        original_hex = original.hex()
        applied = False
        if experiment == "retain-acquisition":
            # Only patch when bytes match expected audited originals.
            assert original_hex == ("082b0c35" if site["pc"] == 5123332 else "28ce0735"), site
            if True:
                f.w(site["pc"], bytes.fromhex(NOP_HEX))
                f.u.ctl_flush_tb()
                applied = True
        out.append(dict(pc=site["pc"], comment=site["comment"],
                        original_hex=original_hex,
                        expected_hex=("082b0c35" if site["pc"] == 5123332 else "28ce0735"),
                        replacement_hex=NOP_HEX if applied else None,
                        applied=applied))
    return out


def joints_of(f, q):
    snap = q.get("joints") if isinstance(q, dict) else None
    if snap:
        return snap
    if not hasattr(f, "r"):
        return {}
    return {k: three(f, f.bone(v) + 0x80) for k, v in h.JOINTS.items()}


def compute_metrics(rows, ready_frame):
    """Per-joint speed (per-frame dist), accel (|Δspeed|), reversal count, peak-accel near ready."""
    per_joint = {}
    if not rows:
        return {"per_joint": {}, "near_ready_peak_accel": None, "earliest_firstframe_jump": None}
    names = list(rows[0]["joints"].keys()) if rows[0].get("joints") else []
    lo, hi = 14, 23
    for name in names:
        series = []
        for r in rows:
            v = r["joints"].get(name)
            if v:
                series.append((r["frame"], v))
        speeds, accels, reversals = [], [], 0
        prev_vel = None
        for i in range(1, len(series)):
            fa, va = series[i - 1]
            fb, vb = series[i]
            dist = math.dist(va, vb)
            speeds.append(dict(frame=fb, speed=dist))
            if prev_vel is not None:
                accel = abs(dist - prev_vel["speed"])
                accels.append(dict(frame=fb, accel=accel))
                if prev_vel["speed"] > 1e-6 and dist > 1e-6:
                    # direction reversal: dot of delta vectors < 0
                    a_i, b_i = i - 2, i - 1
                    if a_i >= 0:
                        d1 = [series[b_i][1][k] - series[a_i][1][k] for k in range(3)]
                        c_i = i
                        if c_i < len(series):
                            d2 = [series[c_i][1][k] - series[b_i][1][k] for k in range(3)]
                            dot = sum(d1[k] * d2[k] for k in range(3))
                            if dot < 0:
                                reversals += 1
            prev_vel = dict(frame=fb, speed=dist)
        # peak accel near-ready window (14..23 around ready)
        near = [a for a in accels if lo - 1 <= a["frame"] <= hi]
        peak = max((a["accel"] for a in near), default=None)
        # earliest firstframe jump: first frame with speed > 0
        early = next((s["frame"] for s in speeds if s["speed"] > 1e-6), None)
        per_joint[name] = dict(speeds=speeds, accels=accels, reversals=reversals)
    # aggregate peak near-ready accel across joints
    all_peak = []
    for name, m in per_joint.items():
        for a in m["accels"]:
            if lo - 1 <= a["frame"] <= hi:
                all_peak.append(a["accel"])
    return dict(per_joint=per_joint,
                near_ready_peak_accel=max(all_peak) if all_peak else None,
                earliest_firstframe_jump=next(
                    (next((s["frame"] for s in m["speeds"] if s["speed"] > 1e-6), None)
                     for m in per_joint.values()), None))


def run(case, pkg, weapon="wep01", direction=18, frames=40, experiment="none", axis="x"):
    start, end = CASES[case]
    f = fire.Fire(weapon, 1., (220., 1700., -2400.), (0., math.sin(.25), math.cos(.25)), WALL)
    # initialize aim: sensor + entry before any input_step
    f.sensor(299, 0., 0.)
    patches = patch_sites(f, experiment) if experiment and experiment != "none" else []
    f.entry()
    rows, first, ready = [], None, None
    for i in range(frames):
        frame = i + 1
        f.sensor(300 + i, 0., 0.)
        mapped_right = direction if start <= frame <= end else 0
        f.w(0xb2c7b8, h.pack("ii", *((mapped_right, 0) if axis == "x" else (0, mapped_right))))
        f.input_step()
        q = f.frames[-1]
        impact = fire.cast(q, WALL)
        if impact is not None and first is None:
            first = frame
        # ready = entry into ([1,0] or [1,1]) aim states (index >= 2 in state tuple)
        st = q.get("state")
        ready_flag = False
        if st is not None and len(st) >= 2:
            if tuple(st[2:]) in ([1, 0], [1, 1]) or tuple(st[2:]) == (1, 0) or tuple(st[2:]) == (1, 1):
                ready_flag = True
        if ready_flag and ready is None:
            ready = frame
        joint_snap = joints_of(f, q)
        rows.append(dict(
            frame=frame, state=q["state"],
            phase=f.val(h.S0 + 0x18, "I"),
            manual=f.val(h.S0 + 0x4c, "I"),
            mapped_right=mapped_right,
            owner=f.val(h.S0, "Q"),
            hand_layer_ticket=f.val(0xb2cf60, "I"),
            blend=f.val(0xb2cf68, "f"),
            control_seed=f.val(h.S0 + 0x3c, "f"),
            p_yaw=f.val(f.p + 0x524, "f"),
            target=three(f, 0xb2cf90),
            impact=impact, first=first, ready=ready,
            ready_flag=ready_flag,
            quat=struct.unpack("<4f", f.r(h.S0 + 0x58, 16)) if hasattr(f, "r") else None,
            joints=joint_snap,
        ))
    metrics = compute_metrics(rows, ready)
    return dict(case=case, window=[start, end], rows=rows, first=first, ready=ready,
                metrics=metrics,
                experiment=experiment,
                patches=patches,
                deployable=False,
                meta=getattr(pkg, "meta", None))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", choices=list(CASES), default=None)
    ap.add_argument("--bundle", default="D:/RE4/mods/crm-p4-ds1")
    ap.add_argument("--experiment", default="none",
                    choices=["none", "retain-acquisition"],
                    help="Diagnostic-only memory experiment. NOT deployable.")
    ap.add_argument("--weapon", default="wep01", choices=["wep01", "wep07", "wep11"])
    ap.add_argument("--direction", type=int, default=18)
    ap.add_argument("--axis", choices=["x","y"], default="x")
    ap.add_argument("--frames", type=int, default=40)
    ap.add_argument("--output", type=Path, required=True)
    a = ap.parse_args()
    if not -63 <= a.direction <= 63: ap.error("direction outside mapped +/-63")
    pkg = setup(a.bundle)
    names = [a.case] if a.case else list(CASES)
    sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    cases = {n: run(n, pkg, weapon=a.weapon, direction=a.direction,
                    frames=a.frames, experiment=a.experiment, axis=a.axis) for n in names}
    all_patches = [p for c in cases.values() for p in c.get("patches", [])]
    out = {"meta": dict(script_sha256=sha,
                        bundle=str(a.bundle),
                        pkg_meta=getattr(pkg, "meta", None)),
           "experiment": a.experiment,
           "patches": all_patches,
           "memory_experiment": ("NOT deployable" if a.experiment != "none" else "none"),
           "deployable": False,
           "cases": cases}
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(out, indent=1, allow_nan=False) + "\n",
                        encoding="utf-8")
    for n in names:
        r = out["cases"][n]
        print(n, "first=", r["first"], "ready=", r["ready"], "frames=", len(r["rows"]),
              "experiment=", a.experiment)
    if a.experiment != "none":
        print("memory_experiment:", out["memory_experiment"])
        for p in all_patches:
            print(" patch pc=%#x orig=%s new=%s applied=%s (%s)" % (
                p["pc"], p["original_hex"], p["replacement_hex"],
                p["applied"], p["comment"]))

if __name__ == "__main__":
    main()
