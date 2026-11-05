"""Reuse independently specified core/ABI cases on actual scattered IPS code.
No candidate helper bytes or instruction patches are installed by this runner.
The separate actual runner owns semantic-instruction race and six-hook coverage.
"""
from pathlib import Path
import importlib.util,inspect,textwrap,json,hashlib
O=Path(__file__).parent
sp=importlib.util.spec_from_file_location('r5_actual_core_harness',O/'camera-r5-transition-actual-test.py');m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m)
class ActualCore(m.Actual):
 observe=m.t.Sim.observe
 snapshot=m.t.Sim.snapshot
 restore=m.t.Sim.restore
 classify=m.t.Sim.classify

def run():
 source=textwrap.dedent(inspect.getsource(m.t.run))
 # This candidate test line writes the same branch with private symbol values.
 # Actual integration has already installed the real branch from its IPS record.
 source='\n'.join(line for line in source.splitlines() if 's.u.mem_write(s.b+0x4E8B1C' not in line)
 source=source[:source.index('  # At every reachable candidate instruction')]+"\n return cases,native\n"
 scope=dict(vars(m.t));scope.update(Sim=ActualCore,S=m.S)
 exec(source,scope);cases,native=scope['run']()
 result={'passed':True,'cases':len(cases),'rows':cases,'native':native,
  'manifest_sha256':m.SHA(m.MB),'module_patch_sha256':{k:m.SHA(v) for k,v in m.PATCH.items()},
  'module_code_sha256':{k:v['code_sha256'] for k,v in m.M.items()},'island_map_sha256':m.SHA(m.IB),
  'source_sha256':m.MAN['assembly_sha256'],'runner_sha256':m.SHA(Path(__file__).read_bytes()),
  'actual_harness_sha256':m.SHA((O/'camera-r5-transition-actual-test.py').read_bytes()),
  'case_oracle_sha256':m.SHA((O/'camera-r5-transition-test.py').read_bytes()),
  'limits':['Only case specifications are reused; ActualCore installs/executed all four real IPS payloads and asserts if candidate region executes.',
   'Original camera environmental queries use analytic planes/stubs; not real-room or hardware proof.',
   'Native mode11 polymorphic pose producer is outside this core suite; native final interpolation is separately checked.',
   'Instruction-race, exclusive-busy, missing-module and actual callsite coverage is in camera-r5-transition-actual-results.json.']}
 (O/'camera-r5-transition-actual-core-results.json').write_text(json.dumps(result,indent=2)+'\n')
 print('passed actual core cases',len(cases),'manifest',result['manifest_sha256'],flush=True)
if __name__=='__main__':run()
