"""Diagnostic near-wall aim framing probe using DS2 wall code and authored framing-study.

Emulated in-memory ablations only (native-wall / native-shoulder / both) - NOT fixes.
All geometry from controlled static wall fixtures; no real-room or video coordinates.
No proprietary binaries or extracted resources are embedded or transmitted.
"""
from pathlib import Path
import argparse, hashlib, importlib.util, json, math, runpy, struct

HERE = Path(__file__).resolve().parent
R = HERE.parent
P4 = Path('D:/RE4/work/codex/crm-p4-r1')
DS2 = Path('D:/RE4/mods/crm-p4-ds2')
STUDY_PY = P4 / 'view-review' / 'framing-study.py'
TRANS_PY = HERE / 'transition_probe.py'
BONES = {'head': 4, 'chest': 2}
RET_X30 = 0xd65f03c0  # Instruction integer; struct.pack produces little-endian bytes.


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _xyz(b): return struct.unpack('<3f', b)


def build_data(study, p, planes, frames):
    s, q = study['scene']('wep01', 0, 0, planes, directory=P4)
    eye = q['point'][:3]
    ray = study['unit'](study['sub'](q['point'][3:6], eye))
    f = p.fire.Fire('wep01', 1., eye, ray, 5000.)
    f.sensor(299, 0., 0.)
    target = f.entry()
    effects = study['w']['emitted'](f)
    rows = []
    for i in range(frames):
        f.sensor(300 + i, 0., 0.)
        effects.clear()
        state, _, beam = f.input_step()
        nb = f.val(f.p + 0x11a, 'B')
        assert 1 <= nb <= 255, nb
        bones, world = {}, []
        for name, j in BONES.items():
            bones[name] = _xyz(f.r(f.bone(j) + 0x80, 12))
        for j in range(nb):
            world.append((f.r(f.bone(j) + 0x18, 48), f.r(f.bone(j) + 0x80, 12)))
        gs = 0xb2cd20
        rows.append(dict(state=f.val(f.p + 0x114, 'I'), body=f.val(f.p + 0xb4, 'f'),
                         pos=_xyz(f.r(f.p + 0xa4, 12)),
                         player={o: f.r(f.p + o, 4) for o in (0xa4, 0xa8, 0xac, 0xb4, 0x520, 0x524, 0x528, 0x544)},
                         control=f.r(f.control + 0x28, 4),
                         native_pitch=f.r(f.val(0xb27d00, 'Q'), 8),
                         session={o: f.r(gs + o, 4) for o in (0x18, 0x40, 0x44, 0x4c)},
                         owner=bool(f.val(gs, 'Q')), ticket=f.val(gs + 0x1c, 'I'),
                         epoch=f.val(0xb2c7e0, 'I'), early=f.r(0xb2cf70, 44),
                         sensor=f.r(0xb2c780, 8), active=f.val(0xb2c794, 'I'),
                         sample=f.val(0xb2c798, 'Q'), bones=bones, world_bones=world,
                         contact=beam['point'] if beam else None, fx=effects[:],
                         weapon_no=f.val(f.g + 0x5034, 'B')))
    return dict(warm=q['point'], selected=target, rows=rows, dt=1., wall=5000.,
                key='wep01', vert=0, horiz=0, planes=planes,
                long_pitch=False, version='diagnostic-ds2')


def make_install(pkg, variant, planes, observations):
    native_wall = variant in ('native-wall', 'both')
    native_shoulder = variant in ('native-shoulder', 'both')
    shoulder_sym = None
    if native_shoulder:
        sy = json.loads((P4 / 'r4-islands.json').read_bytes())['symbols']
        shoulder_sym = sy['p4r1_held_frame_eye']

    def install(s):
        s.u.mem_write(s.b, pkg.patched['main'][:0x656000])
        if native_wall:
            s.u.mem_write(s.b + 0x28b048, bytes.fromhex('80d602b4'))
        if native_shoulder:
            s.u.mem_write(s.b + shoulder_sym, struct.pack('<I', RET_X30))
        if variant in ('local-slide', 'world-head-ray'):
            from unicorn import UC_HOOK_CODE
            from unicorn.arm64_const import UC_ARM64_REG_SP
            def slide(u, pc, size, data):
                sp = u.reg_read(UC_ARM64_REG_SP)
                solved = _xyz(bytes(u.mem_read(sp+8, 12)))
                desired = _xyz(bytes(u.mem_read(sp+0x28, 12)))
                target = _xyz(bytes(u.mem_read(sp+0x40, 12)))
                basis = struct.unpack('<12f',bytes(u.mem_read(sp+0x58,48)))
                def world(v):
                    return [sum(basis[i*4+j]*v[j] for j in range(3))+basis[i*4+3] for i in range(3)]
                def local(v):
                    d=[v[i]-basis[i*4+3] for i in range(3)]
                    return [sum(basis[i*4+j]*d[i] for i in range(3)) for j in range(3)]
                if variant == 'world-head-ray':
                    # Collision stack points are local. Plane fixture and animated
                    # bone positions are world coordinates; never mix the two.
                    solved,desired,target=world(solved),world(desired),world(target)
                direction = [b-a for a,b in zip(desired,target)]
                length = math.hypot(direction[0],direction[2])
                if length < 1e-6:
                    return
                right = (direction[2]/length,0.,-direction[0]/length)
                lateral = sum((a-b)*r for a,b,r in zip(solved,desired,right))
                candidate = [a+lateral*r for a,r in zip(desired,right)]
                if variant == 'world-head-ray':
                    pivot = _xyz(bytes(u.mem_read(s.bones+4*0x1f0+0x80,12)))
                    fraction = 1.0
                    for normal, offset in planes:
                        a = sum(normal[i]*pivot[i] for i in range(3))
                        b = sum(normal[i]*desired[i] for i in range(3))
                        if b < offset+80:
                            fraction = min(fraction,(a-offset-80)/(a-b))
                    fraction = max(0.,min(1.,fraction))
                    candidate = [a+fraction*(b-a) for a,b in zip(pivot,desired)]
                # Plane-only diagnostic admission, NOT a real-world room query.
                clear = all(sum(n[i]*candidate[i] for i in range(3)) >= d+5 for n,d in planes)
                observations.append(dict(solved=solved, desired=desired,
                    candidate=candidate, plane_only_clear=clear))
                if clear:
                    output=local(candidate) if variant=='world-head-ray' else candidate
                    u.mem_write(sp+8,struct.pack('<3f',*output))
            s.u.hook_add(UC_HOOK_CODE,slide,begin=s.b+0x28b048,end=s.b+0x28b048)
        s.u.ctl_flush_tb()
    return install


def summarize(rows):
    W, H = 512, 448
    vis_head = vis_chest = 0
    finite = True
    d_head = d_chest = max_delta = 0.
    prev_eye = None
    for row in rows:
        px = row.get('pixels') or {}
        eye = row.get('eye')
        for name, key in (('head', 'head'), ('chest', 'chest')):
            pt = px.get(key)
            if pt is None:
                continue
            if not all(math.isfinite(v) for v in pt):
                finite = False
                continue
            if 0 <= pt[0] < W and 0 <= pt[1] < H:
                if name == 'head': vis_head += 1
                else: vis_chest += 1
            if eye:
                d = math.dist(eye, row['bones'][name])
                if name == 'head': d_head = max(d_head, d)
                else: d_chest = max(d_chest, d)
        if eye and prev_eye:
            max_delta = max(max_delta, math.dist(eye, prev_eye))
        if eye: prev_eye = eye
    return dict(frames=len(rows), head_visible=vis_head, chest_visible=vis_chest,
                projection_finite=finite, max_eye_to_head=d_head,
                max_eye_to_chest=d_chest, max_eye_delta=max_delta)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--scene', choices=('open', 'side', 'corner'), required=True)
    ap.add_argument('--variants', nargs='+', default=['ds2','native-wall','native-shoulder','both'],
                    choices=['ds2','native-wall','native-shoulder','both','local-slide','world-head-ray'])
    ap.add_argument('--frames', type=int, default=26)
    ap.add_argument('--output', required=True)
    ns = ap.parse_args()
    planes = () if ns.scene == 'open' else (((1., 0., 0.), -350.),) if ns.scene == 'side' else \
             (((0., 0., 1.), -300.), ((1., 0., 0.), -350.))

    tp = _load(TRANS_PY, 'transition_probe')
    p = tp.p
    pkg = p.setup(DS2)
    study = runpy.run_path(str(STUDY_PY))

    data = build_data(study, p, planes, ns.frames)
    cases = []
    for variant in ns.variants:
        observations = []
        install = make_install(pkg, variant, planes, observations)
        rows = study['play'](data, directory=P4, install=install)
        cases.append(dict(variant=variant, rows=rows, summary=summarize(rows),
                          experiment_observations=observations))

    doc = dict(scope=__doc__, scene=ns.scene, frames=ns.frames,
               experimental=True,
               limitations=['emulated in-memory ablations, not fixes',
                            'controlled static wall fixtures only',
                            'no real-room or video coordinate claims',
                            'no device or release edits'],
               pkg_meta=getattr(pkg, 'meta', None),
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               data=dict(warm=data['warm'], selected=data['selected'], version=data['version']),
               cases=cases)
    Path(ns.output).parent.mkdir(parents=True, exist_ok=True)
    Path(ns.output).write_text(json.dumps(doc, indent=2, allow_nan=False) + '\n')
    for c in cases:
        print(ns.scene, c['variant'], c['summary'], flush=True)


if __name__ == '__main__':
    main()
