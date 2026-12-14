"""Write repeatable camera input cases. Start from idle, outside menus.
Usage: python emulator/cases.py <tas directory> <vertical|horizontal|taps>
Reload in Eden with Ctrl+F6, then start with Ctrl+F5.
"""
import json
from pathlib import Path
import sys
from tas import write

directory, case = Path(sys.argv[1]), sys.argv[2]
steps = []
if case in ('vertical', 'horizontal'):
    for cycle in range(16):
        start = 40 + cycle * 150
        value = 32767 if cycle % 2 == 0 else -32767
        axis = f'0,{value}' if case == 'vertical' else f'{value},0'
        steps += [f'ZL@{start}x90', f'RS:{axis}@{start - 5}x35']
elif case == 'taps':
    steps = [f'ZL@{40 + cycle * 24}x12' for cycle in range(24)]
else:
    raise SystemExit('Unknown case')
steps += [f'LS:0,0@{2600 if case != "taps" else 800}x1']
path, frames = write(directory, steps)
(directory / (case + '.json')).write_text(json.dumps(steps, indent=2), encoding='utf-8')
print(path, frames, 'frames')
