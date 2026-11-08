"""Offline C7 / Fire-A shot diagnostics; never a gameplay PASS verdict.

Input: raw CRM log or analyze_raw.py JSON. Native yb integers are tenths of
one degree; JSON yb values are already degrees. Raw state [0,6,2,0] schedules
a shot; substate 1 is its first active frame. Neither +6C nor gz counts shots.
R/C orientation uses only the first three columns of the 3x4 matrices.
Ammo must be supplied from independently observed HUD values, not inferred.
"""
import argparse
import copy
import json
import math
import re
import struct
import sys
import tempfile
from pathlib import Path

REC = re.compile(r"\[CRM\] cam (\d+)(.*?)(?=\[CRM\]|$)", re.S)
TAG = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=([^\s]*)")
ORTHO_TOL = 0.005  # float32 native rotations; reject scale/shear/reflection


def floats(h, count):
    # analyze_raw may turn an all-zero hex field into integer zero.
    if h == 0:
        h = "0" * (8 * count)
    if not isinstance(h, str) or not re.fullmatch(r"[0-9a-fA-F]{%d}" % (8 * count), h):
        return None
    return [struct.unpack(">f", bytes.fromhex(h[i:i + 8]))[0]
            for i in range(0, len(h), 8)]


def rows(h):
    v = floats(h, 12)
    return [v[i:i + 4] for i in (0, 4, 8)] if v is not None else None


def m3(m):
    return [r[:3] for r in m]


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def matrix_error(m):
    if m is None or len(m) != 3 or any(len(r) < 3 for r in m):
        return "missing/malformed matrix"
    if not all(math.isfinite(v) for r in m for v in r):
        return "non-finite matrix"
    a = m3(m)
    err = max(abs(dot(a[i], a[j]) - (i == j)) for i in range(3) for j in range(3))
    det = (a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1])
           - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
           + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]))
    if err > ORTHO_TOL or abs(det - 1) > ORTHO_TOL:
        return f"not a rotation (orthogonality={err:.6g}, determinant={det:.6g})"
    return None


def rot_angle(a, b):
    if matrix_error(a) or matrix_error(b):
        return None
    # trace(A^T B), excluding the fourth column. Clamp only rounding error
    # after both matrices have passed finite/rotation checks.
    cosine = (sum(dot(a[i][:3], b[i][:3]) for i in range(3)) - 1) / 2
    return math.degrees(math.acos(max(-1.0, min(1.0, cosine))))


def normalize(r, raw_log=False):
    def nums(key, count, cast=int):
        value = r.get(key)
        if isinstance(value, str):
            value = value.split(",")
        try:
            out = [cast(x) for x in value]
            return out if len(out) == count else None
        except (TypeError, ValueError):
            return None
    pz, raw, yb = nums("pz", 4), nums("raw", 4), nums("yb", 3, float)
    if yb and raw_log:
        yb = [v / 10 for v in yb]
    try:
        flags = int(str(r["f"]), 16)
    except (KeyError, ValueError):
        flags = None
    return {"frame": int(r["frame"]), "pz": pz, "raw": raw,
            "flags": flags, "q": floats(r.get("q"), 4),
            "R": rows(r.get("R")), "C": rows(r.get("C")), "yb": yb}


def load(path):
    path = Path(path)
    if path.suffix.lower() == ".json":
        doc = json.loads(path.read_text(encoding="utf-8-sig"))
        records = doc if isinstance(doc, list) else doc["records"]
        result = [normalize(r) for r in records if "pz" in r]
    else:
        result = []
        for match in REC.finditer(path.read_text(encoding="utf-8-sig", errors="replace")):
            r = dict(TAG.findall(match.group(2)))
            if "pz" in r:
                r["frame"] = int(match.group(1))
                result.append(normalize(r, raw_log=True))
    return sorted(result, key=lambda r: r["frame"])


def is_fire(r):
    return r["raw"] is not None and r["raw"][1:3] == [6, 2]


def shots(recs):
    return [r for i, r in enumerate(recs) if is_fire(r) and (i == 0 or not is_fire(recs[i - 1]))]


def pitch(r):
    return r["yb"][2] if r["yb"] and all(math.isfinite(v) for v in r["yb"]) else None


def orientation(r, key):
    flags = r["flags"]
    if flags is None or flags & ~7 or flags & (3 | (4 if key == "C" else 0)):
        return None
    return r[key] if matrix_error(r[key]) is None else None


def angle(a, b, key):
    x, y = orientation(a, key), orientation(b, key)
    return rot_angle(x, y) if x is not None and y is not None else None


def shot_report(recs, event, window):
    by = {r["frame"]: r for r in recs}
    start = event["frame"]
    pre = by.get(start - 1)
    run = []
    f = start
    while f in by and is_fire(by[f]):
        run.append(by[f]); f += 1
    active = next((r for r in run if r["raw"][3] == 1), None)
    end = start + window
    seq = [by[f] for f in range(start - 1, end + 1) if f in by]
    issues = []
    if event["raw"][3] != 0:
        issues.append("missing scheduling substate-0 entry")
    if not pre or is_fire(pre):
        issues.append("missing contiguous ready frame before scheduling")
    if active is None:
        issues.append("no contiguous first active substate-1 frame")
    missing = [f for f in range(start - 1, end + 1) if f not in by]
    if missing:
        issues.append("missing frames: " + ",".join(map(str, missing)))
    invalid = []
    for r in seq:
        reasons = []
        if r["flags"] is None or r["flags"] != 0:
            reasons.append(f"probe flags={r['flags']}")
        if pitch(r) is None:
            reasons.append("missing/non-finite pitch")
        if not r["q"] or not all(math.isfinite(v) for v in r["q"]):
            reasons.append("missing/non-finite quaternion")
        for key in ("R", "C"):
            error = matrix_error(r[key])
            if error:
                reasons.append(key + ": " + error)
        if reasons:
            invalid.append({"frame": r["frame"], "reasons": reasons})
    if invalid:
        issues.append("invalid probe samples; affected metrics are null")
    row = {"schedule_frame": start, "active_frame": active["frame"] if active else None,
           "pre_frame": pre["frame"] if pre else None, "raw": event["raw"],
           "phase": event["pz"][3] if event["pz"] else None,
           "f6c_schedule": event["pz"][1] if event["pz"] else None,
           "f6c_active": active["pz"][1] if active and active["pz"] else None,
           "quality": "complete" if not issues else "incomplete",
           "issues": issues, "invalid_samples": invalid}
    for key in ("R", "C"):
        row[key + "_pre_to_schedule"] = angle(pre, event, key) if pre else None
        row[key + "_pre_to_active"] = angle(pre, active, key) if pre and active else None
        row[key + "_schedule_to_active"] = angle(event, active, key) if active else None
        steps = [{"from_frame": a["frame"], "frame": b["frame"], "deg": angle(a, b, key)}
                 for a, b in zip(seq, seq[1:]) if b["frame"] == a["frame"] + 1]
        valid_steps = [s for s in steps if s["deg"] is not None]
        row[key + "_steps"] = steps
        row[key + "_max_step"] = max(valid_steps, key=lambda s: s["deg"], default=None)
        arc = [{"frame": r["frame"], "deg": angle(active, r, key)}
               for r in seq if active and r["frame"] >= active["frame"]]
        vals = [v["deg"] for v in arc if v["deg"] is not None]
        row[key + "_arc_from_active"] = arc
        row[key + "_max_excursion"] = max(vals, default=None)
        row[key + "_end_vs_ready"] = angle(pre, by[end], key) if pre and end in by else None
    row["pitch_pre_to_active"] = (pitch(active) - pitch(pre)
        if pre and active and pitch(pre) is not None and pitch(active) is not None else None)
    row["pitch_after"] = [{"frame": r["frame"], "degrees": pitch(r)} for r in seq]
    row["states"] = [{"frame": r["frame"], "raw": r["raw"], "pz": r["pz"],
                      "q": r["q"] if r["q"] and all(math.isfinite(v) for v in r["q"]) else None}
                     for r in seq]
    return row


def analyze(control, firea, window=30):
    if window < 1:
        raise ValueError("window must be positive")
    report = {"diagnostic_only": True, "gameplay_verdict": "not determined",
              "pairing": "unverified", "issues": [], "paired": []}
    for label, path in (("control", control), ("firea", firea)):
        recs = load(path)
        frames = [r["frame"] for r in recs]
        events = shots(recs)
        report[label] = {"path": str(path), "records": len(recs), "events": len(events),
                         "shots": [shot_report(recs, e, window) for e in events]}
        if len(set(frames)) != len(frames):
            report["issues"].append(label + ": duplicate frames")
        if any(r["raw"] is None or r["pz"] is None for r in recs):
            report["issues"].append(label + ": malformed state records; event count unreliable")
        if any(s["quality"] != "complete" for s in report[label]["shots"]):
            report["issues"].append(label + ": incomplete shot evidence")
    c, f = report["control"], report["firea"]
    if not c["events"] or c["events"] != f["events"]:
        report["issues"].append(f"shot count mismatch or empty: {c['events']}/{f['events']}")
        report["pairing"] = "invalid"
    else:
        report["pairing"] = "ordinal candidates; same input/start pose must be independently verified"
        report["paired"] = [{"shot": i + 1, "control": a, "firea": b}
                            for i, (a, b) in enumerate(zip(c["shots"], f["shots"]))]
    report["data_quality"] = "complete" if not report["issues"] else "incomplete"
    return report


def parse_ammo(text):
    if not text:
        return None
    start, end = (int(x) for x in text.split(":"))
    if min(start, end) < 0 or start < end:
        raise ValueError("ammo must be nonnegative START:END without reload")
    return {"start": start, "end": end, "delta": start - end}


def selftest():
    def matrix(deg):
        c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        return [[c, -s, 0, 9999], [s, c, 0, -9999], [0, 0, 1, 8888]]
    def rec(frame, state, deg=0):
        return {"frame": frame, "pz": [frame, 0, frame, 4], "raw": [0, 6, *state],
                "flags": 0, "R": matrix(0), "C": matrix(deg), "q": [0, 0, 0, 1], "yb": [0, 0, 12.3]}
    records = [rec(1, [1, 1]), rec(2, [2, 0]), rec(3, [2, 1], 30), rec(4, [2, 1], 20)]
    shot = shot_report(records, records[1], 2)
    assert shot["active_frame"] == 3
    assert abs(shot["C_pre_to_active"] - 30) < 1e-6
    assert shot["C_pre_to_schedule"] < 1e-6
    assert shot["C_max_step"]["frame"] == 3
    assert abs(shot["C_max_excursion"] - 10) < 1e-6
    bad = copy.deepcopy(records)
    bad[2]["C"][0][0] = float("nan")
    result = shot_report(bad, bad[1], 2)
    assert result["quality"] == "incomplete" and result["C_pre_to_active"] is None
    for alteration in (lambda m: m[0].__setitem__(0, 2.0), lambda m: m[2].__setitem__(2, -1.0)):
        m = matrix(0); alteration(m); assert matrix_error(m)
    bad = copy.deepcopy(records); bad[2]["flags"] = 4
    assert shot_report(bad, bad[1], 2)["C_pre_to_active"] is None
    assert shot_report(records[1:], records[1], 2)["quality"] == "incomplete"
    bad = copy.deepcopy(records); bad[2]["q"][0] = float("inf")
    result = shot_report(bad, bad[1], 2)
    assert result["quality"] == "incomplete" and result["states"][2]["q"] is None
    json.dumps(result, allow_nan=False)
    # Exercise both real input readers, not merely the common decoder.
    def hexwords(values):
        return "".join(struct.pack(">f", v).hex() for v in values)
    wire = [{"frame": r["frame"], "pz": r["pz"], "raw": r["raw"], "f": "00000000",
             "q": hexwords(r["q"]), "R": hexwords(sum(r["R"], [])),
             "C": hexwords(sum(r["C"], [])), "yb": r["yb"]} for r in records]
    raw = []
    for r in wire:
        tags = []
        for key, value in r.items():
            if key == "frame":
                continue
            if key == "yb":
                value = [round(v * 10) for v in value]
            if isinstance(value, list):
                value = ",".join(map(str, value))
            tags.append(f"{key}={value}")
        raw.append(f"[CRM] cam {r['frame']} " + " ".join(tags))
    # Keep transient test files beside this D-drive tool, then remove them.
    with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
        folder = Path(folder)
        jp, lp, empty = folder / "test.json", folder / "test.log", folder / "empty.json"
        jp.write_text(json.dumps({"records": wire}), encoding="utf-8")
        lp.write_text("\n".join(raw), encoding="utf-8")
        empty.write_text('{"records": []}', encoding="utf-8")
        assert load(jp) == load(lp)
        same = analyze(jp, lp, 2)
        assert same["data_quality"] == "complete"
        assert same["control"]["shots"] == same["firea"]["shots"]
        mismatch = analyze(jp, empty, 2)
        assert mismatch["pairing"] == "invalid" and not mismatch["paired"]
        assert mismatch["data_quality"] == "incomplete"
        assert len(mismatch["control"]["shots"]) == 1
        twice = copy.deepcopy(wire)
        for r in twice:
            r["frame"] += 10
        empty.write_text(json.dumps({"records": wire + twice}), encoding="utf-8")
        mismatch = analyze(jp, empty, 2)
        assert mismatch["pairing"] == "invalid" and not mismatch["paired"]
        assert mismatch["control"]["events"] == 1 and mismatch["firea"]["events"] == 2
    print("SELFTEST PASS: 30-degree active jump, adjacent frames, invalid data, log/JSON equality, count mismatch")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("control", nargs="?")
    parser.add_argument("firea", nargs="?")
    parser.add_argument("--ammo-control")
    parser.add_argument("--ammo-firea")
    parser.add_argument("--window", type=int, default=30)
    parser.add_argument("--out")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    if not args.control or not args.firea:
        parser.error("control and firea paths are required")
    report = analyze(args.control, args.firea, args.window)
    report["ammo"] = {"source": "external HUD observation; missing means unverified"}
    for side, text in (("control", args.ammo_control), ("firea", args.ammo_firea)):
        observed = parse_ammo(text)
        report["ammo"][side] = observed
        if observed and observed["delta"] != report[side]["events"]:
            report["issues"].append(side + ": observed ammo delta differs from shot events")
            report["data_quality"] = "incomplete"
    if args.out:
        Path(args.out).write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    for side in ("control", "firea"):
        print(f"{side}: {report[side]['events']} events, {report[side]['records']} records")
        for i, shot in enumerate(report[side]["shots"], 1):
            print(f"  #{i}: schedule={shot['schedule_frame']} active={shot['active_frame']} "
                  f"C ready->active={shot['C_pre_to_active']} R ready->active={shot['R_pre_to_active']} "
                  f"C max adjacent={shot['C_max_step']} quality={shot['quality']}")
    print("Data quality:", report["data_quality"], "Issues:", report["issues"])
    print("Gameplay verdict: NOT DETERMINED; verify paired input, ammo, recoil and muzzle/impact visually.")
    return 0 if report["data_quality"] == "complete" else 2


if __name__ == "__main__":
    sys.exit(main())
