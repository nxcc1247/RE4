"""Quick health check of "[CRM] cam" telemetry (module v8): one line per log.

  py camcheck.py <log> [<log> ...]

Per log: frames, aim frames, orbit blends and framing switches started, the largest world
step of the picture between consecutive frames and the largest change of that step (jerk),
the closest the eye came to Leon's head (model: local x = 0, head 50 above the aim pivot,
200 above the follow pivot), and the frames responsible for the worst values.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from camsum import records, dist


def check(path):
    fr, seen = [], set()
    for f in records(path):
        if f['n'] in seen or 'fw' not in f:
            continue
        seen.add(f['n'])
        fr.append(f)
    fr.sort(key=lambda f: f['n'])
    if not fr:
        return '%s: no records' % Path(path).name
    aim_frames = sum(1 for f in fr if f['k'][0] >= 1)
    blends = fr[-1]['k'][1] - fr[0]['k'][1]
    sw = fr[-1].get('lf', (0, 0, 0))[2] - fr[0].get('lf', (0, 0, 0))[2]
    worst_step, worst_jerk, closest = (0, 0), (0, 0), (1e9, 0)
    prev_step = None
    for a, b in zip(fr, fr[1:]):
        if b['n'] - a['n'] != 1:
            prev_step = None
            continue
        s = dist(b['fw'], a['fw'])
        if s > worst_step[0]:
            worst_step = (s, b['n'])
        if prev_step is not None and abs(s - prev_step) > worst_jerk[0]:
            worst_jerk = (abs(s - prev_step), b['n'])
        prev_step = s
    for f in fr:
        cl = f['cl']
        head = (0.0, cl[1] + (50 if f['k'][0] >= 1 else 200), cl[2])
        d = dist(f['fe'], head)
        if d < closest[0] and f['d1'][0] > 0:
            closest = (d, f['n'])
    return ('%-10s frames %4d aim %4d blends %2d switches %2d | step max %4.0f @%d jerk max %4.0f @%d | eye-head min %4.0f @%d'
            % (Path(path).stem, len(fr), aim_frames, blends, sw, worst_step[0], worst_step[1], worst_jerk[0], worst_jerk[1],
               closest[0], closest[1]))


if __name__ == '__main__':
    for p in sys.argv[1:]:
        print(check(p))
