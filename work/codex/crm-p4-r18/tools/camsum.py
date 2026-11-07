"""Condensed per-frame view of "[CRM] cam" telemetry (module v7 format).

  py camsum.py <log> [--every 10] [--jump 40]

Columns (game units, 1 unit = 1 mm): n, aim, d_want, d_native, d_probe, d_final, blend,
eye-to-pivot distance, final eye world step since last logged frame, final eye local.
Rows are printed on aim changes, world steps above --jump, and every --every frames.
"""
import argparse, math, re
from pathlib import Path

REC = re.compile(r'\[CRM\] cam (\d+)((?: \w+=-?\d+,-?\d+,-?\d+)+)')
FIELD = re.compile(r'(\w+)=(-?\d+),(-?\d+),(-?\d+)')


def records(path):
    for line in Path(path).read_text(encoding='utf-8', errors='replace').splitlines():
        for m in REC.finditer(line):
            f = {'n': int(m.group(1))}
            for k, x, y, z in FIELD.findall(m.group(2)):
                f[k] = (int(x) / 10, int(y) / 10, int(z) / 10)
            yield f


def dist(a, b):
    return math.sqrt(sum((p - q) ** 2 for p, q in zip(a, b)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('log')
    ap.add_argument('--every', type=int, default=10)
    ap.add_argument('--jump', type=float, default=40)
    a = ap.parse_args()
    prev, last_aim, seen = None, None, set()
    print('     n aim  d_want  hard free0 d_fin blend lift goal  step  fe_local            wi_local            cl_local          gyro(mrad) aimyaw body')
    for f in records(a.log):
        if f['n'] in seen or 'fw' not in f:
            continue
        seen.add(f['n'])
        aim = int(f['k'][0] * 10 // 10) if 'k' in f else -1
        d1, d2 = f.get('d1', (0, 0, 0)), f.get('d2', (0, 0, 0))
        lf, gy, yw = f.get('lf', (0, 0, 0)), f.get('gy', (0, 0, 0)), f.get('yw', (0, 0, 0))
        step = dist(f['fw'], prev['fw']) if prev and f['n'] - prev['n'] == 1 else float('nan')
        show = aim != last_aim or (step == step and step > a.jump) or f['n'] % a.every == 0
        if show:
            fe, wi, cl = f['fe'], f['wi'], f['cl']
            print('%6d %3d %7.0f %5.0f %5.0f %5.0f %5.2f %4.0f %4.0f %5.0f  (%5.0f,%5.0f,%5.0f) (%5.0f,%5.0f,%5.0f) (%5.0f,%5.0f,%5.0f) %5.1f,%5.1f %6.0f %6.0f' % (
                f['n'], aim, d1[0], d1[1], d1[2], d2[1], d2[2] / 100, lf[0], lf[1],
                step, fe[0], fe[1], fe[2], wi[0], wi[1], wi[2], cl[0], cl[1], cl[2], gy[0], gy[1], yw[0], yw[1]))
        prev, last_aim = f, aim


if __name__ == '__main__':
    main()
