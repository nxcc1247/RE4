"""Extract complete CRM telemetry records, including coalesced log lines.
Usage: python emulator/analyze_log.py <eden_log.txt> <output.json> [byte offset]
Logged vector values are tenths; angles va/vp are degrees after conversion.
"""
import json
import math
from pathlib import Path
import re
import sys

source, destination = map(Path, sys.argv[1:3])
offset = int(sys.argv[3]) if len(sys.argv) > 3 else 0
with source.open('rb') as stream:
    stream.seek(offset)
    text = stream.read().decode('utf-8', errors='replace')
rows = []
for match in re.finditer(r'\[CRM\] cam (\d+) ([^\[]+)', text):
    fields = {key: [int(v) / 10 for v in value.split(',')]
              for key, value in re.findall(r'(\w+)=(-?\d+(?:,-?\d+)*)', match[2])}
    if 'rz' in fields:
        rows.append({'frame': int(match[1]), **fields})

def angle_delta(a, b):
    return abs((a - b + 180) % 360 - 180)

aim = [r for r in rows if r['k'][0]]
pairs = [(a, b) for a, b in zip(rows, rows[1:]) if b['frame'] == a['frame'] + 1]
steady = [(a, b) for a, b in pairs if a['k'][0] and b['k'][0] and a['d2'][2] == b['d2'][2] == 0]
summary = {
    'records': len(rows), 'aim_records': len(aim),
    'gyro_nonzero_records': sum(any(r['gy']) for r in rows),
    'left_shoulder_records': sum(r['sd'][0] != 0 for r in rows),
    'maximum_display_yaw_correction_deg': max((angle_delta(r['va'][1], r['va'][2]) for r in aim), default=0),
    'maximum_display_pitch_correction_deg': max((angle_delta(r['vp'][1], r['vp'][2]) for r in aim), default=0),
    'maximum_settled_aim_yaw_step_deg': max((angle_delta(a['va'][2], b['va'][2]) for a, b in steady), default=0),
    'maximum_settled_aim_pitch_step_deg': max((angle_delta(a['vp'][2], b['vp'][2]) for a, b in steady), default=0),
    'maximum_camera_step_units': max((math.dist(a['fw'], b['fw']) for a, b in pairs), default=0),
}
destination.parent.mkdir(parents=True, exist_ok=True)
destination.write_text(json.dumps({'summary': summary, 'records': rows}, indent=1), encoding='utf-8')
print(json.dumps(summary, indent=2))
