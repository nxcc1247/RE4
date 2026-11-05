"""Read frozen R3 harnesses without their import-time evidence writes."""
from pathlib import Path
import types
R3=Path(__file__).parent.parent/'crm-p3-r3'
def load():
 source=(R3/'camera-r3-simulation.py').read_text()
 for line in ("    (O/f'camera-r3-{name}-main.bin').write_bytes(code)","(O/'camera-r3-sub-candidate.bin').write_bytes(SUBCODE)"):
  assert line in source;source=source.replace(line,'')
 oracle=types.ModuleType('read_only_r3_camera_oracle');oracle.__file__=str(R3/'camera-r3-simulation.py')
 exec(compile(source,oracle.__file__,'exec'),oracle.__dict__)
 source=(R3/'camera-r3-fourmodule-test.py').read_text()
 start=source.index("spec=importlib.util.spec_from_file_location('reviewed_camera_oracle'")
 end=source.index('R=oracle.R',start)
 source=source[:start]+source[end:]
 full=types.ModuleType('read_only_r3_fourmodule');full.__file__=str(R3/'camera-r3-fourmodule-test.py');full.oracle=oracle
 exec(compile(source,full.__file__,'exec'),full.__dict__)
 return full
