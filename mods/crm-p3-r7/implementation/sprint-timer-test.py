"""Verify the one-second policy through the actual input and native camera hooks."""
from pathlib import Path
import hashlib
import importlib.util
import json
import math

HERE=Path(__file__).resolve().parent
path=HERE/'radial-review/right-r6-camera-actual-test.py'
spec=importlib.util.spec_from_file_location('r6_timer_geometry',path)
fixture=importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)
release=fixture.load('r6_timer_release',HERE/'release-loader.py')

def run(dt):
    s=fixture.Camera(release,HERE)
    before=s.warm()
    s.put(s.p+0xb4,'f',fixture.step(before['yaw']-math.pi))
    s.put(s.g+0xa4,'f',dt)
    # Walking toward the camera must not start the timer.
    for _ in range(3):
        s.render(left=(0,-32767))
        assert s.get(s.autostate,'I')==0
    s.want_sprint=True
    active_at=None
    for index in range(1,math.ceil(30/dt)+2):
        s.render(left=(0,-32767))
        if s.get(s.autostate,'I')==2:
            active_at=index
            break
    assert active_at==math.ceil(30/dt),(dt,active_at)
    return dict(native_dt=dt,frames=active_at,elapsed_seconds=active_at*dt/30)

if __name__=='__main__':
    cases=[run(dt) for dt in (.5,1.,2.)]
    report=dict(passed=True,actual_package=release.meta,cases=cases,
                script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    (HERE/'sprint-timer-results.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(cases)
