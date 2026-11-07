from pathlib import Path
import json,hashlib
O=Path(__file__).parent
r=json.loads((O/'orbit-framing-results.json').read_text())
keys=('passed','code_bytes','delta_vs_r1_180','executed_cases','source_sha256','binary_sha256',
      'radius','pivot_y','neutral_depth','neutral_depth_ratio','neutral_eye_y','eye_y_range',
      'angle_range_degrees','max_body_pivot_abs_ndc','max_eye_step_for_pitch_0_01',
      'all_pitch_minimum_margin_summary','neutral_minimum_margin_summary','envelope_sampling','assumptions','limits')
e={k:r[k] for k in keys}
e['original_flat_sha256']='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
e['original_table_layout']={'regions':[{'base':'0xAE2AB0','groups':15},{'base':'0xAE3C38','groups':5}],
    'group_stride':'0x108','row_stride':'0x2C','rows':'up,neutral,down'}
e['default_endpoints']=[v for v in r['geometry'] if v['table']=='0xae2ab0' and v['p'] in (-1,0,1)]
e['collision_segment_length_range_sampled_p_0_1']=[min(v['collision_segment_length'] for v in r['geometry']),max(v['collision_segment_length'] for v in r['geometry'])]
e['neutral_height_comparison_by_table']=r['neutral_height_comparison_by_table']
e['artifact_sha256']={name:hashlib.sha256((O/name).read_bytes()).hexdigest() for name in
    ('orbit-framing.S','orbit-framing-test.py','orbit-framing-results.json','orbit-framing-design.txt','orbit-framing-evidence.py')}
assert e['artifact_sha256']['orbit-framing.S']==r['source_sha256']
(O/'orbit-framing-evidence.json').write_text(json.dumps(e,indent=2)+'\n')
print(json.dumps({k:e[k] for k in ('passed','code_bytes','executed_cases','source_sha256')},indent=2))
