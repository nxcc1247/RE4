"""Parse the raw diagnostic log ([CRM] cam ...) into JSON.

The diagnostic writes several records on one line (no newline between them); this parser
finds every [CRM] boundary. put_vec fields are tenths and are normalized by /10. Integer
fields (ai/keys/pointers/raw state) stay exact. Version-1 f4 logs had st4/sb4 as tenths;
newer logs add raw=/sbraw= and those two aliases stay unscaled.

Usage: analyze_raw.py <log> [out.json] [--summary-only]
"""
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

REC = re.compile(r'\[CRM\] cam (\d+) (.*?)(?=\[CRM\]|$)')
TAG = re.compile(r'([A-Za-z_][A-Za-z0-9_]*)=([^ ]*)')
NUM = re.compile(r'^-?(?:0x[0-9a-fA-F]+|\d+(?:\.\d*)?|\.\d+)$')

VEC = {'wi', 'co', 'cl', 'ti', 'to', 'pe', 'pt', 'fe', 'ft', 'fw', 'tw', 'd1', 'd2', 'k', 'lf',
       'gy', 'yw', 'st', 'sb', 'dr', 'sd', 'qp', 'dv', 'dc', 'va', 'vp', 'rz', 'yb', 'pos',
       'qfps', 'ap', 'cq', 'cw', 'fx', 'kd'}
INT = {'ai', 'cm', 'keys', 'p', 'gc', 'wc', 'cp', 'gz', 'raw', 'sbraw'}


def value(tok):
    if tok.startswith(('0x', '-0x')):
        return int(tok, 16)
    if NUM.match(tok):
        return float(tok) if '.' in tok else int(tok)
    return tok


def parse_records(line):
    out = []
    for m in REC.finditer(line):
        rec = {'frame': int(m.group(1))}
        for tag, vals in TAG.findall(m.group(2)):
            parts = [value(v) for v in vals.split(',') if v != '']
            rec[tag] = parts[0] if len(parts) == 1 else parts
        for tag in VEC:
            if tag in rec and isinstance(rec[tag], list):
                rec[tag] = [v / 10.0 if isinstance(v, (int, float)) else v for v in rec[tag]]
        if 'raw' not in rec:
            for tag in ('st4', 'sb4'):
                if tag in rec and isinstance(rec[tag], list):
                    rec[tag] = [v / 10.0 if isinstance(v, (int, float)) else v for v in rec[tag]]
        out.append(rec)
    return out


def summary(records):
    out = {'records': len(records)}
    if not records:
        return out
    out['aim_records'] = sum(1 for r in records if (r.get('ai') or [0])[0] == 1)
    out['frames'] = [records[0].get('frame'), records[-1].get('frame')]
    for tag in ('cm', 'gc', 'wc'):
        vals = [r[tag] for r in records if tag in r]
        if vals:
            out[tag] = {hex(k) if isinstance(k, int) and k > 0xFFFF else str(k): v
                        for k, v in Counter(vals).most_common(8)}
    state = Counter()
    for r in records:
        st = r.get('raw') or r.get('st4')
        if isinstance(st, list) and len(st) >= 3:
            state[''.join('%02x' % (int(x) & 0xFF) for x in st[:4])] += 1
    if state:
        out['state4'] = dict(state.most_common(12))
    for tag, idx in (('yb', 0), ('yb', 1), ('yb', 2), ('qp', 0), ('qp', 1), ('qp', 2)):
        vals = [r[tag][idx] for r in records if isinstance(r.get(tag), list) and len(r[tag]) > idx]
        vals = [v for v in vals if isinstance(v, (int, float)) and math.isfinite(v)]
        if vals:
            key = f'{tag}[{idx}]'
            out[key] = {'min': min(vals), 'max': max(vals), 'span': max(vals) - min(vals)}
    trans, last = [], None
    for r in records:
        st = r.get('raw') or r.get('st4')
        if isinstance(st, list) and len(st) >= 3:
            cur = int(st[2])
            if last is not None and cur != last:
                trans.append({'frame': r.get('frame'), 'phase': [last, cur]})
            last = cur
    out['phase_transitions'] = trans[:40]
    return out


def main():
    src = Path(sys.argv[1])
    summary_only = '--summary-only' in sys.argv[2:]
    dst = next((Path(a) for a in sys.argv[2:] if not a.startswith('--')), None)
    recs, bad = [], 0
    for line in src.read_text(encoding='utf-8', errors='replace').splitlines():
        got = parse_records(line)
        recs.extend(got)
        if '[CRM] cam ' in line and not got:
            bad += 1
    doc = {'summary': summary(recs), 'records': [] if summary_only else recs}
    text = json.dumps(doc, indent=1, ensure_ascii=False)
    if dst:
        dst.write_text(text + '\n', encoding='utf-8')
        print(f'{len(recs)} records -> {dst}  ({bad} malformed lines)')
    else:
        print(text)


if __name__ == '__main__':
    main()
