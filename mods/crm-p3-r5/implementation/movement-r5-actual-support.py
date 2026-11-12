"""Adapt the native feedback fixture to final four-module R5 IPS artifacts.

Read-only with respect to shared sources/builds/package. The private contiguous
candidate binaries are never loaded in this mode. Import after root freezes a
build; all source/patch/maps are checked again at completion.
"""
from pathlib import Path
import importlib.util,types,json,hashlib
O=Path(__file__).parent
def load(name,path):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
rel=load('movement_r5_release',O/'release-r5-loader.py')
m=load('movement_r5_native_loop',O/'auto-r5-loop-test.py')
sha=lambda data:hashlib.sha256(data).hexdigest()
MAP=O/'r4-islands.json';map_bytes=MAP.read_bytes();mapping=json.loads(map_bytes)
sources={n:sha((O/n).read_bytes()) for n in mapping['source_files']}
assert sources==mapping['source_files'],'island map/source mismatch'
for n,h in rel.manifest['assembly_sha256'].items():assert sha((O/n).read_bytes())==h,n
symbols={**rel.symbols,'islands':mapping['symbols']}
prior=m.a
m.a=types.SimpleNamespace(**prior.__dict__)
m.a.S=symbols;m.a.RECORDS=rel.patches;m.a.MANIFEST_BYTES=rel.manifest_bytes
original={n:rel.paths[n].read_bytes() for n in rel.paths}
Base=m.Loop

class ActualLoop(Base):
 def memory_write(self,u,access,address,size,value,data):
  # R5 temporarily hides QFPS initialization only during its pitch consumer,
  # then restores the original byte before returning to native continuation.
  if hasattr(self,'q') and address==self.q+0x222 and size==1:return
  return super().memory_write(u,access,address,size,value,data)
 def __init__(self,candidate=True,planes=(),base=0x7100000000):
  # Initial mapping/engine fixtures are inherited, but their R4 bytes are
  # restored to original before applying R5. No stale R4 island may survive.
  super().__init__(False,planes,base)
  modules={'main':self.b,'sdk':self.sdk,'subsdk0':self.sub,'rtld':self.rtld}
  for n,mb in modules.items():
   for off,data in prior.RECORDS[n]:self.u.mem_write(mb+off,original[n][off:off+len(data)])
   for off,data in rel.patches[n]:self.u.mem_write(mb+off,data)
   for off,data in rel.patches[n]:assert bytes(self.u.mem_read(mb+off,len(data)))==data
   # The inherited constructor already executed its R4 resolver. Unicorn's
   # translated blocks must be discarded after replacing code at those VAs.
   self.u.ctl_remove_cache(mb,mb+len(original[n]))
  self.candidate=True
  self.symbols=symbols['main']
  # R5 transition classification deliberately requires the original gameplay
  # dispatcher routine. Older camera-only fixtures left this byte at zero.
  self.put(self.g+0x28,'B',3)
  self.put(self.b+0xb2c7a0,'Q',self.sdk+rel.origins['sdk'])
  self.put(self.b+0xb2c7a8,'Q',self.sub+symbols['subsdk0']['aim_dispatch'])
  self.put(self.b+0xb24ce0,'Q',self.rtld+0x15d4)
  self.put(self.b+0xb2c7e8,'Q',0)
  self.seed_registers()
  try:self.execute(0x25fb78,0x25fb7c)
  except Exception as e:
   pc=self.u.reg_read(m.R.UC_ARM64_REG_PC)
   raise RuntimeError(('R5 resolver fixture fault',hex(pc),{n:hex(pc-b) for n,b in modules.items()},bytes(self.u.mem_read(pc,16)).hex())) from e
  assert self.get(self.b+0xb2c7e8,'Q')==self.rtld+symbols['rtld']['orbit_r3_standalone']
  self.actual_package_entries={}
 def import_call(self,u,pc,size,data):
  if hasattr(self,'actual_package_entries'):
   locations={'input':self.b+symbols['islands']['sdk_input'],
    'auto_reference':self.b+symbols['islands']['camera_r4_auto_reference'],
    'auto_orbit':self.b+symbols['islands']['camera_r4_auto_orbit'],
    'moving_aim':self.sdk+symbols['sdk']['moving_aim_sdk']}
   for name,addr in locations.items():
    if pc==addr:self.actual_package_entries[name]=self.actual_package_entries.get(name,0)+1
  return super().import_call(u,pc,size,data)

m.Loop=ActualLoop
meta={**rel.meta,'islands_map_sha256':sha(map_bytes),'islands_source_sha256':sources,
 'test_source_sha256':{n:sha((O/n).read_bytes()) for n in ('movement-r5-actual-support.py','auto-r5-loop-test.py')}}
def assert_unchanged():
 rel.assert_unchanged();assert MAP.read_bytes()==map_bytes
 for n,h in sources.items():assert sha((O/n).read_bytes())==h,n
 for n,h in meta['test_source_sha256'].items():assert sha((O/n).read_bytes())==h,n
