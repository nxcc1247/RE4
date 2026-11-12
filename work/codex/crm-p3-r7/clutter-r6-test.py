"""Sweep the shipped right-stick, collision and camera code through tight clutter."""
import hashlib
import importlib.util
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
source = HERE/'radial-review/right-r6-camera-actual-test.py'
spec = importlib.util.spec_from_file_location('r6_clutter_fixture', source)
driver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(driver)
release = driver.load('clutter_release', HERE/'release-loader.py')


class Sweep(driver.Camera):
    def import_call(self, u, pc, size, data):
        if self.active_test and pc in (self.b+0x19ce0, self.b+0x19ce4):
            current = bytes(u.mem_read(self.stack+8, 32))
            if pc == self.b+0x19ce0:
                self.solved = current
            else:
                assert self.solved[:12] == current[:12] and self.solved[24:] == current[24:]
                self.safe_samples += 1
        return super().import_call(u, pc, size, data)


def run_case(faces, sign):
    planes = [((math.cos(i*math.tau/faces), 0., math.sin(i*math.tau/faces)), -360.)
              for i in range(faces)]
    normal = driver.base.p.oracle.unit((.15, 1., .35))
    scene = Sweep(release, HERE, planes)
    scene.safe_samples = 0
    scene.warm()
    last = scene.get(scene.state+0x14, 'f')
    errors = []
    collision_frames = 0
    for frame in range(160):
        rx = sign*(30000 if frame < 80 else -30000)
        ry = 3000 if frame%40 < 20 else -3000
        anchor = (75*math.sin(frame*.034), 25*math.sin(frame*.032), 65*math.sin(frame*.03))
        scene.command = dict(raw=(rx,ry),left=(8000,24000),style=0,invert=False,
                             selector=0,alt=(0,0),stale=None,route='right')
        before = len(scene.lower)
        point = driver.regression.Full.frame(scene, anchor=anchor, normal=normal)
        collision_frames += any(v['hit'] for v in scene.lower[before:])
        assert point['lock']==0
        held = scene.get(scene.state+0x14, 'f')
        gain = driver.reference.expected(rx,ry,32767)[1]
        assert abs(driver.step(held-last)+.06*gain)<2e-5
        errors.append(abs(driver.step(point['yaw']-point['desired_yaw'])))
        last = held
    worst = math.degrees(max(errors))
    assert worst < .002 and collision_frames > 80 and scene.safe_samples >= 160
    return dict(faces=faces,direction=sign,frames=160,frames_hitting_geometry=collision_frames,
                max_published_yaw_error_degrees=worst,original_safe_eye_roll_fov_samples=scene.safe_samples)


if __name__ == '__main__':
    cases = [run_case(faces, sign) for faces in (3,5) for sign in (-1,1)]
    release.assert_unchanged()
    report = dict(passed=True,actual_package=release.meta, cases=cases,
                  script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  fixture_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                  limits=['Moving anchor, sloped basis and infinite collision faces are analytic fixtures. Real room meshes and feel require hardware.'])
    (HERE/'clutter-r6-results.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(cases)
