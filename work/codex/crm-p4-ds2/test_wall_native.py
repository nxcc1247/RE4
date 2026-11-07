"""Execute DS2 IPS collision boundary; native room output is controlled, not hardware."""
from pathlib import Path
import importlib.util,json,math
P=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('wall_driver',P.parent/'crm-p4-r2-fix/tests/retain_effects.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
pkg=m.package(Path('D:/CodexWork/RE4DS/candidate-ds2-02'))
rows=[]
for base in (0x100000000,0x7100000000):
 r=m.WallRun(pkg,base)
 for mode in ('held','actual-held','free','vault','none','foreign','actual-foreign'):
  for name,planes in [('open',[]),('side',[(0,4600.)]),('rear',[(2,-3500.)]),('corner',[(0,4600.),(2,-3500.)])]:
   x=r.run(name,mode,planes)
   assert x['returned'] and x['abi'] and x['finite'] and x['replay'],x
   assert x['eye_is_native'],x
   if mode in ('held','actual-held','free','vault'):assert x['keeps_view'],x
   else:assert x['target_is_native'],x
   assert 'ray' not in x['calls'],x
   rows.append(dict(base=hex(base),**x))
 for flag in ('sdk','sub'):
  x=r.run('missing-'+flag,'held',[(0,4600.)],**{flag:False})
  assert x['eye_is_native'] and x['target_is_native'] and x['abi'],x
  rows.append(dict(base=hex(base),**x))
 # Non-finite fourth lane must not enter xyz arithmetic.
 x=r.run('poison-fourth','held',[(2,-3500.)],poison=True)
 assert x['finite'] and x['eye_is_native'] and x['keeps_view'] and x['fpsr_restored'],x
 rows.append(dict(base=hex(base),**x))
out=dict(passed=True,scope=__doc__,modules=pkg.meta,rows=rows)
(P/'evidence/wall-native.json').write_text(json.dumps(out,indent=2,allow_nan=False)+'\n')
print('passed',len(rows),'wall/ABI cases; original solved Eye retained')
