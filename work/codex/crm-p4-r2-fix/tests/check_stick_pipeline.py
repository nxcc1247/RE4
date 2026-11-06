"""Compare real 1.0.2 IPS Npad, player-input and final camera paths on a supplied four-module bundle."""
import argparse
import copy
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import struct
import sys
from types import SimpleNamespace

sys.dont_write_bytecode = True
ROOT = Path("D:/RE4")
HERE = Path(__file__).resolve().parent
WORK = ROOT / "work/codex/crm-p4-r1"
OLD = ROOT / "mods/crm-p4-r1"
TEST = ROOT / "mods/crm-p4-r2-test"

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def digest(data):
    return hashlib.sha256(data).hexdigest()

pure = load("r2_stick_approved_base", WORK / "release-loader.py")
drv = load("r2_stick_actual_driver", WORK / "radial-review/right-r6-camera-actual-test.py")

def package(directory):
    # Reuse P4R1's proven hook and symbol contract; actual executable pages below
    # are reconstructed from the selected four IPS and checked 1.0.2 inputs.
    m = json.loads((directory / "manifest.json").read_bytes())
    rel = SimpleNamespace(manifest=copy.deepcopy(pure.manifest), patches={}, patched={},
                          paths=pure.paths, symbols=pure.symbols)
    for row in rel.manifest["modules"]:
        name = row["name"]
        candidate = next(c for c in m["modules"] if c["name"] == name)
        assert candidate["module_id"] == row["module_id"]
        data = (directory / candidate["patch_file"]).read_bytes()
        assert digest(data) == candidate["patch_sha256"]
        source = pure.paths[name].read_bytes()
        assert digest(source) == row["source_flat_sha256"]
        image = bytearray(source)
        kind, records = pure.ips_patch.parse_ips(data)
        assert kind == "IPS32"
        rel.patches[name] = [(a - 0x100, b) for a, b in records]
        for off, payload in rel.patches[name]:
            assert 0 <= off < off + len(payload) <= len(image)
            image[off:off+len(payload)] = payload
        rel.patched[name] = bytes(image)
        begin = int(row["code_start"], 16)
        end = {"main":0x656000,"sdk":0x4e8000,"subsdk0":0x342000,"rtld":0x2000}[name]
        row.update(code_end=hex(end), code_sha256=digest(image[begin:end]))
    return rel

def vec(sim, off):
    return list(struct.unpack("<2i", sim.u.mem_read(sim.b+off, 8)))

def render_case(rel, planes, style=0, base=0x7100000000, rtld=0x7000000000):
    sim = drv.Camera(rel, WORK, planes, base, rtld)
    last = sim.warm()
    frames = []
    blocks = [("idle", (0,0), (0,0), 3), ("left_up", (0,29500), (0,0), 4),
              ("left_diag", (24000,-19000), (0,0), 4), ("right_cw", (0,0), (30000,3000), 5),
              ("both", (-26000,6000), (-24000,7000), 4), ("release", (0,0), (0,0), 5)]
    for label, left, right, n in blocks:
        for _ in range(n):
            frame = sim.render(raw=right,left=left,style=style)
            raw_l = vec(sim,0xb2cc20)
            raw_r = vec(sim,0xb2cce0)
            assert raw_l == list(left) and raw_r == list(right), (label,raw_l,raw_r)
            yaw = drv.step(frame["base_yaw"]-last["base_yaw"])
            pitch = frame["held_pitch"]-last["held_pitch"]
            if right == (0,0):
                assert abs(yaw) < 2e-6 and abs(pitch) < 2e-6, (label,yaw,pitch)
            else:
                _,rx,ry = drv.reference.expected(*right,32767)
                assert abs(yaw+0.06*rx)<2e-6 and abs(pitch-0.035*ry)<2e-6,(label,yaw,pitch)
            frames.append(dict(phase=label, left=raw_l,right=raw_r,pad=list(frame["mid"]),
                player_yaw=sim.get(sim.p+0xb4,"f"),base_yaw=frame["base_yaw"],
                rendered_yaw=frame["yaw"],rendered_pitch=frame["pitch"],
                sdk_ptr=hex(sim.get(sim.b+0xb2c7a0,"Q")-sim.sdk),
                subsdk_ptr=hex(sim.get(sim.b+0xb2c7a8,"Q")-sim.sub)))
            last = frame
    return frames

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle",type=Path,default=TEST)
    parser.add_argument("--out",type=Path,default=HERE/"r2-pipeline.json")
    parser.add_argument("--quick",action="store_true")
    args=parser.parse_args()
    runs={}
    for d in (OLD,args.bundle):
        rel = package(d)
        runs[d.name] = {}
        for b,r in ([(0x7100000000,0x7000000000)] if args.quick else [(0x7100000000,0x7000000000),(0x100000000,0x180000000)]):
            for style in ([0] if args.quick else [0,1,2]):
                for scene,planes in (("open",()),("wall",(((0,0,1),-300),)),
                                     ("corner",(((0,0,1),-300),((1,0,0),-350)))):
                    key=f"{hex(b)}/{style}/{scene}"
                    runs[d.name][key] = render_case(rel,planes,style,b,r)
                    print(d.name,key,"ok",flush=True)
    base,other=runs[OLD.name],runs[args.bundle.name]
    summary={}
    for key, expected in base.items():
        compare = other[key]
        summary[key] = dict(frames=len(expected),
            equal_inputs=all(a["left"]==b["left"] and a["right"]==b["right"] and a["pad"]==b["pad"] for a,b in zip(expected,compare)),
            max_yaw_delta=max(abs(drv.step(a["rendered_yaw"]-b["rendered_yaw"])) for a,b in zip(expected,compare)),
            max_player_delta=max(abs(drv.step(a["player_yaw"]-b["player_yaw"])) for a,b in zip(expected,compare)))
    assert all(x["equal_inputs"] for x in summary.values())
    args.out.write_text(json.dumps(dict(bundles=list(runs),comparisons=summary,runs=runs),indent=2)+"\n",encoding="utf-8")
    print(json.dumps(summary))

if __name__=="__main__": main()
