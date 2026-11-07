"""Audit the old raise fixture; this does not repair input or modify a release."""
import argparse
import importlib.util
import json
import struct
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('old_raise', HERE.parent/'crm-p4-ds2/probe_raise.py')
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)
Original = p.fire.Fire
instances = []

class Audit(Original):
    def __init__(self, *args, **kwargs):
        self.audit = []
        super().__init__(*args, **kwargs)
        instances.append(self)

    def _extern(self, u, pc, n, d):
        if getattr(self, 'collecting', False) and pc in (0x33df80, 0x33e274, 0x33e2ac, 0x33e304):
            row = dict(frame=self.elapsed, pc=hex(pc),
                       bookkeeping=list(struct.unpack('<2i', self.r(0xb2c7b8, 8))),
                       control28=self.val(self.control+0x28, 'f'))
            pad = self.val(0xb25dc0, 'Q')
            row['global_pad_pointer'] = hex(pad)
            row['global_pad_xy'] = list(struct.unpack('<2i', self.r(pad, 8)))
            if pc != 0x33df80:
                effective = u.reg_read(p.h.reg.UC_ARM64_REG_X20)
                row['effective_pad_pointer'] = hex(effective)
                row['effective_pad_xy'] = list(struct.unpack('<2i', self.r(effective, 8)))
            pitch = self.val(0xb27d00, 'Q')
            row['pitch_state'] = list(struct.unpack('<3f', self.r(pitch, 12)))
            if pc == 0x33e304:
                bits = u.reg_read(p.h.reg.UC_ARM64_REG_S3)
                row['native_pitch_delta_before_gyro'] = struct.unpack('<f', struct.pack('<I', bits))[0]
            self.audit.append(row)
        return super()._extern(u, pc, n, d)

p.fire.Fire = Audit
bundle = Path('D:/RE4/mods/crm-p4-ds2')
pkg = p.setup(bundle)
out = {'scope': 'Controlled replay of OLD fixture, not hardware and not a corrected input chain',
       'bundle': str(bundle), 'cases': {}}
ap = argparse.ArgumentParser()
ap.add_argument('--case', choices=['quiet', 'up', 'right', 'all'], default='all')
args = ap.parse_args()
for label, axis, case in [('quiet', 'y', 'quiet'), ('up', 'y', 'sustained'), ('right', 'x', 'sustained')]:
    if args.case not in ('all', label):
        continue
    result = p.run(case, pkg, weapon='wep01', direction=63, frames=26, axis=axis)
    trace = instances[-1].audit
    native = [r for r in trace if r['pc'] == '0x33e304']
    out['cases'][label] = {'trace': trace, 'rows': result['rows'],
        'summary': {'native_pitch_visits': len(native),
                    'global_pad_pairs': sorted(set(tuple(r['global_pad_xy']) for r in trace)),
                    'effective_pad_pairs': sorted(set(tuple(r['effective_pad_xy']) for r in trace if 'effective_pad_xy' in r)),
                    'native_pitch_deltas': sorted(set(r['native_pitch_delta_before_gyro'] for r in native)),
                    'ready': result['ready']}}
    print(label, out['cases'][label]['summary'], flush=True)
(HERE/'input-audit.json').write_text(json.dumps(out, indent=2, allow_nan=False)+'\n', encoding='utf-8')
