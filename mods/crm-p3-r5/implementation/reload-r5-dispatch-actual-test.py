"""Actual four-IPS predicate/speed/gyro regression; no candidate installation."""
from pathlib import Path
import importlib.util
O=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('r4release',O/'release-r5-loader.py');rel=importlib.util.module_from_spec(s);s.loader.exec_module(rel)
rel.meta['script_sha256']=rel.sha(Path(__file__).read_bytes())
source=(O/'reload-r4-dispatch-test.py').read_text()
old="Case=ns['Case'];u32=ns['u32'];u64=ns['u64'];f32=ns['f32']"
source=source.replace(old,old+"\nCase=rel.make_case(ns)")
a=source.index(' # Actual dispatcher RUN and intent bits');b=source.index(' # Existing collision/radius protections',a)
source=source[:a]+" # Actual RTLD layer resources are exercised in separate actual-layer test.\n"+source[b:]
a=source.index(' gyro,gy=assemble(');b=source.index('\n for held,active,value,which',a)
source=source[:a]+" gyro=rel.bins['main'];gy=rel.symbols['main']"+source[b:]
source=source.replace("'reload-r4-dispatch-results.json'","'reload-r5-dispatch-actual-results.json'")
source=source.replace("out={'status':'PASS'","rel.assert_unchanged()\nout={'status':'PASS','actual_package':rel.meta")
source=source.replace('Layer function itself is a flag-capture boundary here; separate actual decoder test covers layer','Layer handled by separate four-module actual decoder regression; no layer stub installed here')
exec(compile(source,str(O/'reload-r4-dispatch-actual-fixture.py'),'exec'),{'__file__':str(O/'reload-r4-dispatch-actual-fixture.py'),'__name__':'actual_dispatch','rel':rel})
