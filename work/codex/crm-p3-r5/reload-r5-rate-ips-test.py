"""Actual four IPS and full native root/decoder assets at original rate hook."""
from pathlib import Path
import importlib.util
O=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('r4release',O/'release-r5-loader.py');rel=importlib.util.module_from_spec(s);s.loader.exec_module(rel)
rel.meta['script_sha256']=rel.sha(Path(__file__).read_bytes())
source=(O/'reload-r4-motion-rate-test.py').read_text()
old='class F(m.Fixture):\n def _extern'
new='''class F(m.Fixture):
 def __init__(self):
  super().__init__()
  for off,data in rel.patches['main']:self.w(off,data)
  self.mods={'sdk':0x4000000,'subsdk0':0x8000000,'rtld':0xc000000}
  for name,base in self.mods.items():
   self.u.mem_map(base,(len(rel.patched[name])+4095)&~4095);self.w(base,rel.patched[name])
  self.w(0xb2c7a0,m.pack('Q',self.mods['sdk']+rel.origins['sdk']))
  self.w(0xb2c7a8,m.pack('Q',self.mods['subsdk0']+rel.symbols['subsdk0']['aim_dispatch']))
  self.w(0xb2c7e8,m.pack('Q',self.mods['rtld']+rel.origins['rtld']+4))
 def _extern'''
assert old in source;source=source.replace(old,new)
a=source.index('  from keystone import Ks');b=source.index('  n=round(frames/scale)',a)
source=source[:a]+'''  f.w(0x113b398,m.pack('Q',f.p));f.w(0xb2cc38,m.pack('Q',f.p));f.w(0xb2cc30,m.pack('f',scale))
  f.w(f.p+0x114,bytes([0,1 if arc==0x11 else 3,1,0]))
'''+source[b:]
source=source.replace("'reload-r4-motion-rate-results.json'","'reload-r5-rate-ips-results.json'")
source=source.replace("out={'status':'PASS'","rel.assert_unchanged()\nout={'status':'PASS','actual_package':rel.meta")
source=source.replace('Owned rate fixture does not implement root final eligibility/owner/scale cache gate','Actual package rate hook/gates, main islands, and native layer bridge execute; ordinary context correctly rejects reload layer')
exec(compile(source,str(O/'reload-r4-rate-ips-fixture.py'),'exec'),{'__file__':str(O/'reload-r4-rate-ips-fixture.py'),'__name__':'actual_rate_ips','rel':rel})
