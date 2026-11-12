"""Run same frozen-view combination suite on actual four IPS, no code overlays."""
from pathlib import Path
import importlib.util
O=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('r4release',O/'reload-r4-release-loader.py');rel=importlib.util.module_from_spec(s);s.loader.exec_module(rel)
source=(O/'reload-r4-auto-combo-test.py').read_text()
old="Case=env['Case'];ns=env['ns'];assemble=env['assemble'];u32=env['u32'];u64=env['u64'];f32=env['f32'];R=env['R'];HOOK=env['UC_HOOK_CODE']"
assert old in source
source=source.replace(old,old+"\nCase=rel.make_case(ns)")
start=source.index('wrap,ws=assemble(');end=source.index('\nrows=[];',start)
source=source[:start]+"au=rel.symbols['main']\n"+source[end:]
old="  self.u.mem_map(b+0x1900000,0x3000);self.w(b+0x1900000,wrap);self.w(b+0x1901000,auto)"
assert old in source;source=source.replace(old,'  # All code came from manifest-verified actual IPS images.')
source=source.replace("'reload-r4-auto-combo-results.json'","'reload-r4-auto-actual-results.json'")
source=source.replace("out={'status':'PASS'","rel.assert_unchanged()\nout={'status':'PASS','actual_package':rel.meta")
exec(compile(source,str(O/'reload-r4-auto-actual-fixture.py'),'exec'),{'__file__':str(O/'reload-r4-auto-actual-fixture.py'),'__name__':'actual_auto_combo','rel':rel})
