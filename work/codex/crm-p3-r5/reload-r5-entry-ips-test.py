"""Actual manifest-bound main/islands B entry and native ammo; four IPS mapped."""
from pathlib import Path
import importlib.util
O=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('r4release',O/'release-r5-loader.py');rel=importlib.util.module_from_spec(s);s.loader.exec_module(rel)
rel.meta['script_sha256']=rel.sha(Path(__file__).read_bytes())
source=(O/'reload-r4-entry-test.py').read_text()
where=source.index('count=0;ammo=0;reject=0')
source=source[:where]+'''Support=ns['Model']
class Actual(Support):
 def __init__(self,b):
  super().__init__(b)
  for off,data in rel.patches['main']:self.u.mem_write(b+off,data)
  for name,offset in [('sdk',0x4000000),('subsdk0',0x8000000),('rtld',0xc000000)]:
   self.u.mem_map(b+offset,(len(rel.patched[name])+4095)&~4095);self.u.mem_write(b+offset,rel.patched[name])
  self.entry=b+rel.symbols['main']['reload_r3_entry']
ns['Model']=Actual
'''+source[where:]
source=source.replace("'reload-r4-entry-results.json'","'reload-r5-entry-ips-results.json'")
source=source.replace("out={'status':'PASS'","rel.assert_unchanged()\nout={'status':'PASS','actual_package':rel.meta")
source=source.replace("'code_sha256':hashlib.sha256(ns['entry']).hexdigest()","'actual_entry_sha256':hashlib.sha256(rel.patched['main'][rel.symbols['main']['reload_r3_entry']:rel.symbols['main']['reload_r3_entry']+len(ns['entry'])]).hexdigest()")
exec(compile(source,str(O/'reload-r4-entry-ips-fixture.py'),'exec'),{'__file__':str(O/'reload-r4-entry-ips-fixture.py'),'__name__':'actual_entry_ips','rel':rel})
