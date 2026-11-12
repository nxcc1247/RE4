"""Check the R6 input state against the unmodified main module."""
from pathlib import Path
import hashlib, json, struct

O = Path(__file__).parent
OLD = O.parent / 'crm-p3'
img = Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
mod = struct.unpack_from('<I', img, 4)[0]
assert img[mod:mod+4] == b'MOD0'
rel = lambda off: mod + struct.unpack_from('<i', img, mod+off)[0]
dyn = {}
for pos in range(rel(4), len(img)-16, 16):
    tag, value = struct.unpack_from('<qQ', img, pos)
    if not tag:
        break
    dyn[tag] = value
nsyms = struct.unpack_from('<I', img, dyn[4]+4)[0]
symbols = []
for ix in range(nsyms):
    no, info, other, shndx, value, size = struct.unpack_from('<IBBHQQ', img, dyn[6]+ix*dyn[11])
    at = dyn[5]+no
    name = img[at:img.index(0, at)].decode(errors='replace')
    symbols.append(dict(index=ix, name=name, defined=bool(shndx), value=value, size=size))
(O/'r6-state-original-symbols.json').write_text(json.dumps(symbols), encoding='utf-8')
source = (OLD/'gyro_storage_scan.py').read_text(encoding='utf-8')
source = source.replace('for module,r in meta.items():', "for module,r in {'main':meta['main']}.items():")
source = source.replace("ranges['new_gyro_state']=(0xb2c780,0xb2c800)", "ranges['r6_combined_state']=(0xb2c740,0xb2cea0);ranges['r6_right_inputs']=(0xb2ccc0,0xb2cd20);ranges['r6_preview']=(0xb2cd20,0xb2cde0);ranges['r6_camera_actions']=(0xb2cde0,0xb2cea0)")
source = source.replace("(O/'gyro-storage-scan.json')", "(Path(__file__).parent/'r6-state-scan.json')")
source = source.replace("(O/f'gyro-{module}-symbols.json')", "(Path(__file__).parent/'r6-state-original-symbols.json')")
# The inherited source's O remains read-only; its output is redirected above.
source = source.replace('print(json.dumps(report,indent=2))', '')
exec(compile(source, str(O/'r6-state-scan-derived.py'), 'exec'), {'__file__': __file__})
report = json.loads((O/'r6-state-scan.json').read_text(encoding='utf-8'))
meta = json.loads((OLD/'gyro-modules.json').read_text(encoding='utf-8'))['main']
assert report['main']['source_sha256'] == 'c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
data = meta['header']['segments'][2]
data_end = data['mem_offset']+data['mem_size']
assert len(img) == data_end == 0xb2c738
assert meta['mod0']['bss_start'] == 0xb2d000
assert data_end <= 0xb2c740 < 0xb2ccb0 <= 0xb2ccc0 < 0xb2cd20 < 0xb2cde0 < 0xb2cea0 <= meta['mod0']['bss_start']
for name, state in report['main']['ranges'].items():
    for key in ('symbol_hits','relocation_hits','pointer_hits','pc_relative_hits','bounded_adrp_hits'):
        assert not state[key], (name, key, state[key])
    if name.startswith('r6_'):
        state['initialization'] = 'Loader-zeroed RW page tail; beyond initialized flat bytes. Empty file slice is not physical zero evidence.'
        state['mapping'] = {'initialized_data_end': hex(data_end), 'page_tail_end_exclusive': '0xb2d000', 'real_bss_excluded': True}
report.update(passed=True, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    scanner_sha256=hashlib.sha256((OLD/'gyro_storage_scan.py').read_bytes()).hexdigest(),
    limits=['Original-module ADRP propagation is bounded to 24 instructions and basic blocks; arbitrary computed aliases cannot be excluded.',
            'Uses the existing NSO loader page-rounding/zero-fill proof; no live hardware memory-map observation.'])
(O/'r6-state-scan.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
print(json.dumps({'passed': True, 'total_state_bytes': 1888, 'right_input_reserved': 96, 'range': ['0xb2c740','0xb2cea0'], 'original_reference_hits': 0}))
