"""Owned SDK input compaction proposal; no shared source or build is modified."""
from pathlib import Path
import ast,hashlib,json,sys
O=Path(__file__).parent;R2=O.parent/'crm-p3-r2'
sys.path[:0]=[r'D:\RE4\work\codex\pydeps',str(R2)]
from asm_util import assemble
source=(R2/'input-sdk.S').read_text()
old='''movz x9, #51072
movk x9, #178, lsl #16
add x9, x25, x9
ldr x16, [x9, #0x28]'''
new='''// x22 is AAPCS-preserved by aim_produce and preserved by crm_gate.
MAIN x22, 0xB2C740, x25
ldr x16, [x22, #0x68]'''
assert old in source;candidate=source.replace(old,new)
old='''movz x22, #51008
movk x22, #178, lsl #16
add x22, x25, x22
'''
assert old in candidate;candidate=candidate.replace(old,'')
for low,hi,value in ((16528,101,0x654090),(2720,38,0x260aa0)):
 old=f'movz x16, #{low}\nmovk x16, #{hi}, lsl #16\nadd x16, x25, x16'
 assert old in candidate;candidate=candidate.replace(old,f'MAIN x16, {value:#x}, x25')
for what in ('gate','wrap'):
 old=f'ldr w16, main_{what}_offset\nadd x16, x25, x16'
 assert old in candidate;candidate=candidate.replace(old,f'add x16, x25, #main_{what}_hi, lsl #12\nadd x16, x16, #main_{what}_lo')
 candidate=candidate.replace(f'main_{what}_offset: .word main_crm_{what}\n','')
(O/'reload-r3-input-sdk-compact-candidate.S').write_text(candidate)
ms=json.loads((R2/'integrated-main-symbols.json').read_text())
args={'main_crm_gate':ms['crm_gate'],'main_crm_wrap':ms['crm_wrap']}
for what in ('gate','wrap'):
 args[f'main_{what}_hi']=ms[f'crm_{what}']>>12;args[f'main_{what}_lo']=ms[f'crm_{what}']&4095
oldbin,_=assemble([source],0x4e7960+516,args)
newbin,_=assemble([candidate],0x4e7960+516,args)
assert len(oldbin)-len(newbin)==36
# Reuse frozen R2 continuation harness definitions only, not its test driver.
path=R2/'test_input_continuation.py';tree=ast.parse(path.read_text())
nodes=[]
for node in tree.body:
 if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='cases' for t in node.targets):break
 nodes.append(node)
env={'__file__':str(path),'__name__':'sdk_compaction_support'}
exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),env)
baseline_sdk=env['sdk']
assert baseline_sdk[516:516+len(oldbin)]==oldbin
candidate_sdk=baseline_sdk[:516]+newbin+b'\x1f\x20\x03\xd5'*9+baseline_sdk[516+len(oldbin):]
cases=[]
for axes in [(0,63),(45,45),(63,0),(45,-45),(0,-63),(-45,-45),(-63,0),(-45,45),(0,0),(18,24)]:
 for dt in [-1.,0.,1.,3.,8.,float('inf'),float('nan')]:cases.append({'axes':axes,'dt':dt})
cases += [{'held':x,'prev':y} for x,y in [(0,0xffff),(0xffff,0),(0x50,0x10),(1<<28,1<<28),(0x111,0x111)]]
cases += [{x:y} for x,y in [('lock',1),('valid',0),('gate',True),('stop',True),('controller',1),('repeat_mode',1)]]
passed=0
for mb,sb in [(0x100000,0x6000000),(0x7100000000,0x7302000000)]:
 for case in cases:
  env['sdk']=baseline_sdk;a=env['run']('new',mb,sb,case)
  env['sdk']=candidate_sdk;b=env['run']('new',mb,sb,case)
  assert a==b,({k:(a[k],b[k]) for k in a if a[k]!=b[k]},case)
  passed+=1
out={'passed':True,'actual_full_input_continuation_pairs':passed,'baseline_input_bytes':len(oldbin),
 'candidate_input_bytes':len(newbin),'sdk_saved_bytes':len(oldbin)-len(newbin),
 'baseline_source_sha256':hashlib.sha256(source.encode()).hexdigest(),
 'candidate_sha256':hashlib.sha256(newbin).hexdigest(),
 'scope':'Two ASLR, ordinary P2 path, locks/gates/missing pin/deadzone/NaN/Inf/turn/walk; actual native full input continuation and original epilogue; hostile atan2f ABI stub retained',
 'limits':['Full aim-produce path is not exercised by this standalone harness; x22 preservation is explicit in aim_produce prologue/epilogue and crm_gate does not touch it',
 'Root must include full combined producer/move/pointer regression after integrating this proposal']}
(O/'reload-r3-size-results.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out,indent=2))
