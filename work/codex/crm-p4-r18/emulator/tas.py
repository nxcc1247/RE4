"""Write an Eden TAS script (player 1) from simple steps.

  py tas.py <tas dir> "A@0x6" "wait 60" "ZR@0x60" ...

Step syntax:  KEYS@start x duration (frames, 60 per second); "+" joins keys (ZR+A).
              "wait N" only advances the cursor when steps use relative starts (@+N).
Eden reads <tas dir>/script0-1.txt when TAS playback is started (Ctrl+F5 by default).
Line format: "<frame> <KEY_A;KEY_B|NONE> <lx;ly> <rx;ry>".
"""
import sys
from pathlib import Path


def parse(steps):
    """Returns {frame: [keys set, (lx, ly), (rx, ry)]}.

    Keys: A, ZR, DLEFT ... joined with "+". Sticks: LS:x,y or RS:x,y (-32767..32767).
    """
    held = {}
    cursor = 0
    for s in steps:
        if s.startswith('wait '):
            cursor += int(s.split()[1])
            continue
        what, rest = s.split('@')
        start, dur = rest.split('x')
        start = cursor + int(start[1:]) if start.startswith('+') else int(start)
        dur = int(dur)
        for f in range(start, start + dur):
            st = held.setdefault(f, [set(), (0, 0), (0, 0)])
            for k in what.split('+'):
                if k[:3] in ('LS:', 'RS:'):
                    x, y = (int(v) for v in k[3:].split(','))
                    st[1 if k[0] == 'L' else 2] = (x, y)
                else:
                    st[0].add('KEY_' + k)
        cursor = start + dur
    return held


def write(tas_dir, steps):
    held = parse(steps)
    last = max(held) + 2 if held else 1
    lines = []
    for f in range(1, last + 1):
        keys, (lx, ly), (rx, ry) = held.get(f, [set(), (0, 0), (0, 0)])
        lines.append(f"{f} {';'.join(sorted(keys)) or 'NONE'} {lx};{ly} {rx};{ry}")
    path = Path(tas_dir) / 'script0-1.txt'
    path.write_text('\n'.join(lines) + '\n', encoding='ascii')
    return path, last


if __name__ == '__main__':
    p, n = write(sys.argv[1], sys.argv[2:])
    print(p, n, 'frames')
