"""Full native motion asset fixture bound to root's real omni rate-hook source."""
from pathlib import Path
import hashlib,json,sys
O=Path(__file__).resolve().parent;sys.path.insert(0,str(O))
from asm_util import assemble
original=(O/'reload-r4-motion-rate-test.py').read_text()
start=original.index('  from keystone import Ks');end=original.index('  n=round(frames/scale)',start)
root_source=(O/'omni-r4-main.S').read_text();root_hash=hashlib.sha256((O/'omni-r4-main.S').read_bytes()).hexdigest()
replace='''  helper,sy=assemble([root_source],0x2040100)
  f.w(0x2040100,helper);entry=sy['omni_motion_rate']
  f.w(0x2b8f38,struct.pack('<I',0x14000000|(((entry-0x2b8f38)//4)&0x3ffffff)))
  f.w(0x113b398,m.pack('Q',f.p));f.w(0xb2cc38,m.pack('Q',f.p));f.w(0xb2cc30,m.pack('f',scale))
  f.w(f.p+0x114,bytes([0,1 if arc==0x11 else 3,1,0]))
'''
source=original[:start]+replace+original[end:]
source=source.replace("'reload-r4-motion-rate-results.json'","'reload-r4-motion-rate-actual-results.json'")
source=source.replace("'status':'PASS','series':len(rows)","'status':'PASS','root_source_sha256':root_hash,'actual_hook_source':'omni-r4-main.S','series':len(rows)")
source=source.replace('Owned rate fixture does not implement root final eligibility/owner/scale cache gate','Actual root rate helper executes owner/currentP/context/move/finite-scale gates; fixture supplies valid current snapshot')
exec(compile(source,str(O/'reload-r4-motion-rate-actual-fixture.py'),'exec'),{'__file__':str(O/'reload-r4-motion-rate-actual-fixture.py'),'__name__':'actual_rate','assemble':assemble,'root_source':root_source,'root_hash':root_hash})
