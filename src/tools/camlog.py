"""Find aim-camera jumps in an Eden log written by the CRM module's telemetry.

Each "[CRM] cam" line holds one aim-camera frame (values in tenths of a game unit):
  wi wanted eye (P4R1 framing), co eye after native collision, cl cast origin,
  ti wanted target, to target after P4R1, pe/pt what the player saw on the previous frame.
All are local to the player's base matrix.

  py camlog.py <eden_log.txt> [--jump 15] [--context 4] [--csv out.csv]
"""
import argparse, math, re
from pathlib import Path

LINE = re.compile(r'\[CRM\] cam (\d+)((?: \w+=-?\d+,-?\d+,-?\d+)+)( noowner)?')
FIELD = re.compile(r'(\w+)=(-?\d+),(-?\d+),(-?\d+)')
STAMP = re.compile(r'^\[\s*(\d+\.\d+)\]')


LINE = re.compile(r'\[CRM\] cam (\d+)((?: \w+=-?\d+,-?\d+,-?\d+)+)( noowner)?')


def parse(path, session=-1):
    """Eden sometimes glues several debug strings into one line, so scan each line for all
    records. A new boot restarts the counter; by default only the last session is kept."""
    sessions, frames, stamp = [], [], None
    for line in Path(path).read_text(encoding='utf-8', errors='replace').splitlines():
        m = STAMP.match(line)
        if m:
            stamp = float(m.group(1))
        if '[CRM] subsdk1 init' in line and frames:
            sessions.append(frames)
            frames = []
        for m in LINE.finditer(line):
            f = {'n': int(m.group(1)), 't': stamp, 'owner': m.group(3) is None}
            for k, x, y, z in FIELD.findall(m.group(2)):
                f[k] = (int(x) / 10, int(y) / 10, int(z) / 10)
            if all(k in f for k in ('wi', 'co', 'pe', 'pt')):
                frames.append(f)
    sessions.append(frames)
    return sessions[session] if sessions else []


def dist(a, b):
    return math.sqrt(sum((p - q) ** 2 for p, q in zip(a, b)))


def analyse(frames, jump, context):
    rows = []
    for i, f in enumerate(frames):
        prev = frames[i - 1] if i else None
        contiguous = prev is not None and f['n'] == prev['n'] + 1
        rows.append({
            'n': f['n'], 't': f['t'],
            'coll': dist(f['wi'], f['co']),                     # how far native collision pulled the eye in
            'eye_step': dist(f['pe'], prev['pe']) if contiguous else None,
            'tgt_step': dist(f['pt'], prev['pt']) if contiguous else None,
            'want_step': dist(f['wi'], prev['wi']) if contiguous else None,
            'gap': not contiguous and prev is not None,
            'pe': f['pe'], 'co': f['co'], 'wi': f['wi'],
        })
    jumps = [i for i, r in enumerate(rows) if r['eye_step'] is not None and (r['eye_step'] > jump or r['tgt_step'] > jump * 3)]
    print(f'{len(frames)} aim frames, {sum(r["gap"] for r in rows)} restarts (aim released and re-entered)')
    steps = sorted(r['eye_step'] for r in rows if r['eye_step'] is not None)
    if steps:
        print(f'final eye step per frame: median {steps[len(steps)//2]:.1f}, 99% {steps[int(len(steps)*0.99)]:.1f}, max {steps[-1]:.1f}')
    print(f'{len(jumps)} jump frames (eye step > {jump} or target step > {jump*3})')
    shown = set()
    for j in jumps[:40]:
        lo, hi = max(0, j - context), min(len(rows), j + context + 1)
        if j in shown:
            continue
        print(f'--- around frame {rows[j]["n"]} (t={rows[j]["t"]})')
        print('     n   coll  wantStep  eyeStep  tgtStep   final eye (x,y,z)          collided eye')
        for k in range(lo, hi):
            r = rows[k]
            shown.add(k)
            fmt = lambda v: f'{v:8.1f}' if v is not None else '       -'
            mark = '>>' if k == j else '  '
            print(f'{mark}{r["n"]:5} {r["coll"]:6.1f} {fmt(r["want_step"])} {fmt(r["eye_step"])} {fmt(r["tgt_step"])}  '
                  f'{r["pe"][0]:7.1f},{r["pe"][1]:7.1f},{r["pe"][2]:7.1f}   {r["co"][0]:7.1f},{r["co"][1]:7.1f},{r["co"][2]:7.1f}')
    return rows, jumps


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('log'); ap.add_argument('--jump', type=float, default=15.0)
    ap.add_argument('--context', type=int, default=4); ap.add_argument('--csv')
    a = ap.parse_args()
    frames = parse(a.log)
    if not frames:
        raise SystemExit('no [CRM] cam lines in the log')
    rows, _ = analyse(frames, a.jump, a.context)
    if a.csv:
        with open(a.csv, 'w', encoding='utf-8') as f:
            f.write('n,t,coll,want_step,eye_step,tgt_step,pe_x,pe_y,pe_z,co_x,co_y,co_z,wi_x,wi_y,wi_z\n')
            for r in rows:
                f.write(','.join(str(v) for v in [r['n'], r['t'], round(r['coll'], 2), r['want_step'], r['eye_step'], r['tgt_step'],
                                                   *r['pe'], *r['co'], *r['wi']]) + '\n')
