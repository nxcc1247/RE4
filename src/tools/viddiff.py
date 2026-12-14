"""Frame-to-frame change in a screen recording, to find camera jumps.

  py viddiff.py <video> [--ffmpeg PATH] [--w 192] [--csv out.csv] [--top 20]

For each frame: pts, mean abs diff to the previous frame (0-255), and the global
image shift (dx, dy in pixels at the analysis width) from phase correlation.
A camera cut shows up as a diff spike with a low phase-correlation peak.
"""
import argparse
import subprocess
import numpy as np


def frames(video, ffmpeg, w):
    h = w * 9 // 16
    probe = subprocess.run([ffmpeg.replace('ffmpeg.exe', 'ffprobe.exe'), '-v', 'error', '-select_streams', 'v:0',
                            '-show_entries', 'frame=pts_time', '-of', 'csv=p=0', video],
                           capture_output=True, text=True, check=True)
    pts = []
    for x in probe.stdout.split():
        try:
            pts.append(float(x.split(',')[0]))
        except ValueError:
            pass
    p = subprocess.Popen([ffmpeg, '-v', 'error', '-i', video, '-vf', f'scale={w}:{h},format=gray',
                          '-f', 'rawvideo', '-'], stdout=subprocess.PIPE)
    i = 0
    while True:
        buf = p.stdout.read(w * h)
        if len(buf) < w * h:
            break
        yield (pts[i] if i < len(pts) else i / 60.0), np.frombuffer(buf, np.uint8).reshape(h, w).astype(np.float32)
        i += 1


def shift(a, b):
    win = np.outer(np.hanning(a.shape[0]), np.hanning(a.shape[1]))
    fa, fb = np.fft.fft2((a - a.mean()) * win), np.fft.fft2((b - b.mean()) * win)
    r = fa * np.conj(fb)
    r /= np.abs(r) + 1e-9
    c = np.fft.ifft2(r).real
    y, x = np.unravel_index(np.argmax(c), c.shape)
    if y > a.shape[0] // 2:
        y -= a.shape[0]
    if x > a.shape[1] // 2:
        x -= a.shape[1]
    return x, y, float(c.max())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('video')
    ap.add_argument('--ffmpeg', default='ffmpeg')
    ap.add_argument('--w', type=int, default=192)
    ap.add_argument('--csv')
    ap.add_argument('--top', type=int, default=20)
    a = ap.parse_args()
    rows, prev = [], None
    for i, (t, f) in enumerate(frames(a.video, a.ffmpeg, a.w)):
        if prev is not None:
            d = float(np.abs(f - prev).mean())
            dx, dy, peak = shift(prev, f)
            rows.append((i, t, d, dx, dy, peak))
        prev = f
    if a.csv:
        with open(a.csv, 'w', encoding='utf-8') as fh:
            fh.write('i,t,diff,dx,dy,peak\n')
            for r in rows:
                fh.write('%d,%.4f,%.3f,%d,%d,%.4f\n' % r)
    print('frames', len(rows) + 1)
    for r in sorted(rows, key=lambda r: -r[2])[:a.top]:
        print('i=%4d t=%7.3f diff=%6.2f shift=(%3d,%3d) peak=%.3f' % r)


if __name__ == '__main__':
    main()
