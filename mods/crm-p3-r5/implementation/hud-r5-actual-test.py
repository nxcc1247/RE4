"""Run unchanged R5 HUD behavioral/native checks on actual four release IPS."""
from pathlib import Path
import importlib.util,json,hashlib
O=Path(__file__).parent
s=importlib.util.spec_from_file_location('r5_release_owned_hud',O/'release-r5-loader.py');release=importlib.util.module_from_spec(s);s.loader.exec_module(release)
sha=lambda b:hashlib.sha256(b).hexdigest()
island_bytes=(O/'r4-islands.json').read_bytes();islands=json.loads(island_bytes)
# Fail closed if root renamed the integration map; no guessing artifact identity.
assert sha(island_bytes)==release.manifest['r4_islands']['map_sha256']
source=O/'reticle-main.S'
assert sha(source.read_bytes())==release.manifest['assembly_sha256']['reticle-main.S']
assert source.read_bytes()==(O/'reticle-r5-main.S').read_bytes()
text=(O/'hud-r5-test.py').read_text()
old="source=(O/'reticle-r5-main.S').read_text();code,sym=assemble([source],CODE,{'crm_gate':GATE})"
new=old+"\nm.ACTUAL=True;m.patched_modules=release.patched\nsym.update(islands['symbols'])"
assert old in text;text=text.replace(old,new)
old="  super().__init__();self.w(CODE,code);self.w(GATE,gate);self.w(0x2e89f0,m.raw[0x2e89f0:0x2e89f4])\n  self.w(0x21d278,pack('I',0x94000000|(((sym['reticle_camera_tail']-0x21d278)//4)&0x3ffffff)))"
assert old in text;text=text.replace(old,"  super().__init__()\n  self.w(self.g+0x28,pack('I',3));self.w(self.g+0x5020,pack('I',0x010001))\n  assert self.r(0x2e89f0,4)==m.raw[0x2e89f0:0x2e89f4]\n  assert self.r(0x21d278,4)==release.patched['main'][0x21d278:0x21d27c]")
text=text.replace("(O/'hud-r5-results.json').write_text", "release.assert_unchanged()\nout['actual_ips']=True;out['artifacts']=artifact_binding\nout['limits'][0]='Actual four release IPS records and production code islands; no candidate instructions replace tested hooks'\n(O/'hud-r5-actual-results.json').write_text")
artifact_binding={**release.meta,'islands_sha256':sha(island_bytes),'candidate_source_sha256':sha((O/'reticle-r5-main.S').read_bytes()),'production_source_sha256':sha(source.read_bytes()),'base_suite_sha256':sha((O/'hud-r5-test.py').read_bytes()),'actual_runner_sha256':sha(Path(__file__).read_bytes()),'source_hashes':release.manifest['assembly_sha256']}
exec(compile(text,str(O/'hud-r5-test.py'),'exec'),{'__file__':str(O/'hud-r5-test.py'),'__name__':'hud_r5_actual_behavior','release':release,'islands':islands,'artifact_binding':artifact_binding})
