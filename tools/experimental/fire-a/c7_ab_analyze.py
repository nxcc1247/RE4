"""C7 control vs C7+Fire-A paired shot report.

This is an offline analyzer for the existing C7 telemetry. It does NOT create
shots, infer ammo from a guessed field, or claim a runtime result.

Shot event rule (C7):
  raw[1] == 6 and phase enters 2  (not +6C alone, not gz, not ammo)
  pz = [input, state+0x6C, state+0xAC, phase]
  q is a 4-float quaternion; R/C/G are 3x4 row-major matrices.
  R/C angle reports use the 3x3 rotation block, excluding the fourth column.
  yb[2] is the existing view pitch (degrees); gz is not a shot counter.

Ammo is external to the log. Supply the observed values explicitly:
  --ammo-control 10:6 --ammo-firea 10:6
Without them the report says ammo_unverified; it never invents ammo.
"""
import argparse
import json
import math
import re
import struct
import sys
from pathlib import Path

REC = re.compile(r'\[CRM\] cam (\d+)(.*?)(?=\[CRM\]|$)', re.S)
PZ = re.compile(r'pz=(-?\d+),(-?\d+),(-?\d+),(-?\d+) f=([0-9a-f]+) q=([0-9a-f]+) '
                r'R=([0-9a-f]{96}) C=([0-9a-f]{96}) G=([0-9a-f]{96})')
RAW = re.compile(r'raw=(-?\d+),(-?\d+),(-?\d+),(-?\d+)')
YB = re.compile(r' yb=(-?[\d.]+),(-?[\d.]+),(-?[\d.]+)')


def f32(h):
    return struct.unpack('>f', bytes.fromhex(h))[0]


def rows(h):
    if not h or h == 0:
        return None
    w = [h[i:i + 8] for i in range(0, len(h), 8)]
    return [[f32(w[4 * r + c]) for c in range(4)] for r in range(3)]


def m3(r):
    return [row[:3] for row in r]


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def ang3(a, b):
    na, nb = math.sqrt(dot(a, a)), math.sqrt(dot(b, b))
    if na == 0 or nb == 0:
        return float('nan')
    return math.degrees(math.acos(max(-1.0, min(1.0, dot(a, b) / (na * nb)))))


def rot_angle(a, b):
    A, B = m3(a), m3(b)
    M = [[sum(A[k][i] * B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    tr = M[0][0] + M[1][1] + M[2][2]
    return math.degrees(math.acos(max(-1.0, min(1.0, (tr - 1.0) / 2.0))))


def rec_from_json(r):
    if 'pz' not in r or not isinstance(r['pz'], list):
        return None
    return {
        'frame': int(r['frame']),
        'pz': [int(x) for x in r['pz']],
        'raw': [int(x) for x in (r.get('raw') or r.get('st4') or [0, 0, 0, 0])],
        'q': [f32(h) for h in (r.get('q')[i:i + 8] for i in range(0, 32, 8))] if isinstance(r.get('q'), str) else None,
        'R': rows(r.get('R')),
        'C': rows(r.get('C')),
        'yb': [float(x) for x in (r.get('yb') or [0, 0, 0])],
    }


def load(path):
    path = Path(path)
    if path.suffix.lower() == '.json':
        doc = json.loads(path.read_text(encoding='utf-8'))
        if isinstance(doc, list):
            raw = doc
        elif isinstance(doc, dict) and 'records' in doc:
            raw = doc['records']
        else:
            raise SystemExit('JSON must be a record list or {"records":[...]}')
        return sorted((x for x in (rec_from_json(r) for r in raw) if x), key=lambda r: r['frame'])
    out = []
    for m in REC.finditer(path.read_text(encoding='utf-8', errors='replace')):
        p = PZ.search(m.group(2))
        if not p:
            continue
        rr = RAW.search(m.group(2))
        yy = YB.search(m.group(2))
        out.append({
            'frame': int(m.group(1)),
            'pz': [int(p.group(i)) for i in range(1, 5)],
            'raw': [int(rr.group(i)) for i in range(1, 5)] if rr else [0, 0, 0, 0],
            'q': [f32(p.group(6)[i:i + 8]) for i in range(0, 32, 8)],
            'R': rows(p.group(7)), 'C': rows(p.group(8)),
            'yb': [float(yy.group(i)) for i in range(1, 4)] if yy else [0, 0, 0],
        })
    return sorted(out, key=lambda r: r['frame'])


def shots(recs):
    out, prev = [], False
    for r in recs:
        cur = r['raw'][1] == 6 and r['raw'][2] == 2  # raw state bytes, not pz phase
        if cur and not prev:
            out.append(r)
        prev = cur
    return out


def nearest_prev(recs, frame):
    prior = [r for r in recs if r['frame'] < frame]
    return prior[-1] if prior else None


def shot_report(recs, event, window):
    pre = nearest_prev(recs, event['frame'])
    after = [r for r in recs if event['frame'] <= r['frame'] <= event['frame'] + window]
    row = {'frame': event['frame'], 'phase': event['pz'][3], 'f6c': event['pz'][1],
           'raw': event['raw'], 'pre_frame': pre['frame'] if pre else None,
           'q_active': event['q']}
    if pre and pre['R'] and event['R']:
        row['R_pre_to_active'] = rot_angle(event['R'], pre['R'])
    if pre and pre['C'] and event['C']:
        row['C_pre_to_active'] = rot_angle(event['C'], pre['C'])
    if pre:
        row['pitch_pre_to_active'] = event['yb'][2] - pre['yb'][2]
    for key in ('R', 'C'):
        vals = [(r['frame'], rot_angle(r[key], event[key]))
                for r in after if r[key] and event[key]]
        vals = [v for v in vals if not math.isnan(v[1])]
        row[key + '_max_after'] = max((v for _, v in vals), default=float('nan'))
        row[key + '_last_after'] = vals[-1][1] if vals else float('nan')
        row[key + '_arc'] = [{'frame': f, 'deg': round(v, 6)} for f, v in vals]
    row['pitch_after'] = [{'frame': r['frame'], 'yb2': round(r['yb'][2], 6)} for r in after]
    row['pitch_max_after'] = max((abs(r['yb'][2] - event['yb'][2]) for r in after), default=float('nan'))
    row['pitch_last_after'] = after[-1]['yb'][2] - event['yb'][2] if after else float('nan')
    return row


def parse_ammo(text):
    if not text:
        return None
    a, b = text.split(':')
    return {'start': int(a), 'end': int(b), 'delta': int(a) - int(b)}


def analyze(control, firea, window=30):
    c, f = load(control), load(firea)
    ce, fe = shots(c), shots(f)
    report = {
        'control': {'path': str(control), 'records': len(c), 'events': len(ce)},
        'firea': {'path': str(firea), 'records': len(f), 'events': len(fe)},
        'shot_rule': 'raw[1]==6 and phase enters 2; +6C/gz are not triggers',
        'paired': [],
    }
    for i, (a, b) in enumerate(zip(ce, fe), 1):
        report['paired'].append({
            'shot': i,
            'control': shot_report(c, a, window),
            'firea': shot_report(f, b, window),
        })
    return report


def selftest():
    # Controlled 30-degree C rotation: identity C at pre frame, rotated C at event.
    c, s = math.cos(math.radians(30)), math.sin(math.radians(30))
    A = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
    B = [[c, -s, 0], [s, c, 0], [0, 0, 1]]

    def rec(frame, phase, C):
        return {'frame': frame, 'pz': [0, 0, 0, phase], 'raw': [0, 6, 2, 0],
                'q': [0.0, 0.0, 0.0, 1.0], 'R': A, 'C': C, 'yb': [0, 0, 0]}

    e = rec(2, 2, B)
    r = shot_report([rec(1, 1, A), e], e, 2)
    ok = abs(r['C_pre_to_active'] - 30.0) < 1e-6 and r['C_max_after'] < 1e-6
    print('SELFTEST', 'PASS' if ok else 'FAIL',
          'C step=', r['C_pre_to_active'], 'max=', r['C_max_after'])
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('control', nargs='?')
    ap.add_argument('firea', nargs='?')
    ap.add_argument('--ammo-control')
    ap.add_argument('--ammo-firea')
    ap.add_argument('--window', type=int, default=30)
    ap.add_argument('--out')
    ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.control or not a.firea:
        ap.error('control and firea are required unless --selftest')
    rep = analyze(a.control, a.firea, a.window)
    rep['ammo'] = {'control': parse_ammo(a.ammo_control),
                   'firea': parse_ammo(a.ammo_firea),
                   'source': 'external observed ammo; absent => unverified'}
    if a.out:
        Path(a.out).write_text(json.dumps(rep, indent=2), encoding='utf-8')
    for side in ('control', 'firea'):
        x = rep[side]
        print(f'{side}: {x["records"]} records, {x["events"]} shot events')
    for p in rep['paired']:
        c, f = p['control'], p['firea']
        print(f"shot {p['shot']}: frames {c['frame']}/{f['frame']}  "
              f"C step {c.get('C_pre_to_active', float('nan')):.3f}/"
              f"{f.get('C_pre_to_active', float('nan')):.3f} deg  "
              f"R step {c.get('R_pre_to_active', float('nan')):.3f}/"
              f"{f.get('R_pre_to_active', float('nan')):.3f} deg  "
              f"pitch step {c.get('pitch_pre_to_active', float('nan')):.3f}/"
              f"{f.get('pitch_pre_to_active', float('nan')):.3f} deg")
    for side in ('control', 'firea'):
        am = rep['ammo'][side]
        if am:
            print(f'{side} ammo {am["start"]}->{am["end"]} delta={am["delta"]}')
        else:
            print(f'{side} ammo unverified')
    if not rep['paired']:
        return 2
    if rep['control']['events'] != rep['firea']['events']:
        print('PAIRING WARNING: different shot-event counts')
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
