"""Native138B0 head-clearance Eye preservation plus Target/history correction."""
from pathlib import Path
import importlib.util,math,struct,json,hashlib
O=Path(__file__).parent
sp=importlib.util.spec_from_file_location('contracts',O/'camera-r4-publish-contract-test.py')
c=importlib.util.module_from_spec(sp);sp.loader.exec_module(c);p=c.p
OLD=p.PUBCODE
NEW,SYM=p.assemble([(O/'camera-r4-final-publish-clearance.S').read_text()],p.PUBLISH,{'crm_gate':p.full.SYMS['main']['crm_gate']})
p.PUBCODE=NEW

def before(s):s.u.mem_write(s.b+p.PUBLISH,OLD);s.u.ctl_flush_tb();return s
def output(s):return p.oracle.vec(s.u.mem_read(s.filter+0x100,32))
def body(s,yaw):
 s.put(s.p+0xB4,'f',yaw);s.native_base(yaw,(0,1,0))
 co,si=math.cos(yaw),math.sin(yaw);h=s.head_bind
 m=[co,0,si,co*h[0]+si*h[2],0,1,0,h[1],-si,0,co,-si*h[0]+co*h[2]]
 s.u.mem_write(s.bones+4*0x1F0+0x18,struct.pack('<12f',*m))
 return p.oracle.transform(p.oracle.vec(struct.pack('<12f',*m)),(0,85,30))

def check(a,b,source):
 ao,bo=output(a),output(b);inp=p.oracle.vec(struct.pack('<8f',*source))
 assert ao[:3]==bo[:3],('native Eye changed',ao,bo)
 assert ao[6:]==bo[6:]==inp[6:],('roll/FOV changed',ao,bo,inp)
 original_direction=p.oracle.sub(inp[3:6],inp[:3]);actual_direction=p.oracle.sub(bo[3:6],bo[:3])
 error=max(abs(x-y) for x,y in zip(original_direction,actual_direction))
 assert error<.001,(error,inp,bo)
 yawerr=abs(p.oracle.angle(p.oracle.yaw(bo[:3],bo[3:6])-p.oracle.yaw(inp[:3],inp[3:6])))
 assert yawerr<2e-6,yawerr
 if b.get(b.filter+0x12C,'B'):
  assert bytes(b.u.mem_read(b.filter+0x100,32))==bytes(b.u.mem_read(b.filter+0x130,32))
 else:assert ao==bo
 return error,math.degrees(yawerr),b.get(b.filter+0x12C,'B')

def run():
 head=[];trans=[];gates=[];retreat=[]
 for base in (0x7100000000,0x100000000):
  a=before(c.fixture('r4',base));b=c.fixture('r4',base)
  for radius in (0.,50.,100.,200.,229.,231.,400.):
   maximum=0;maxyaw=0;hits=0
   for degrees in range(-180,180,5):
    y=math.radians(degrees);h=body(b,y);body(a,y)
    eye=(h[0]+radius,h[1],h[2]);look=y+.7
    point=(*eye,eye[0]+1000*math.sin(look),eye[1]+300,eye[2]+1000*math.cos(look),-.125,45.)
    c.call(a,point);c.call(b,point)
    error,yerr,hit=check(a,b,point);maximum=max(maximum,error);maxyaw=max(maxyaw,yerr);hits+=hit
   head.append({'base':hex(base),'head_distance':radius,'yaw_cases':72,'body_clearance_hits':hits,'native_eye_bit_identical':True,'max_direction_component_error':maximum,'max_yaw_error_deg':maxyaw,'final_history_synced_when_body_clearance':True})
  for timer in (1.,4.,17.):
   a=before(c.fixture('r4',base));b=c.fixture('r4',base)
   h=body(b,.5);body(a,.5)
   start=(*h,h[0],h[1]+100,h[2]+1000,.125,45.)
   goal=(*h,h[0]+1000,h[1]+100,h[2],.125,45.)
   for s in (a,b):
    s.u.mem_write(s.ctrl+0x280,struct.pack('<8f',*start));s.put(s.ctrl+0x2A0,'f',timer)
   c.call(a,goal,direct=False);c.call(b,goal,direct=False)
   assert bytes(a.u.mem_read(a.ctrl+0x280,40))==bytes(b.u.mem_read(b.ctrl+0x280,40))
   source=p.oracle.vec(b.u.mem_read(b.ctrl+0x280,32));error,yerr,hit=check(a,b,source);assert hit
   trans.append({'base':hex(base),'timer':timer,'native13770_transition_identical':True,'native138B0_eye_identical':True,'body_branch_taken':True,'yaw_error_deg':yerr})
  for gate in ('missing-pin','foreign-owner','missing-rtld','aim','menu','stop','move6','main-state','nonchase','player-stop'):
   a=c.fixture('r3',base);b=c.fixture('r4',base)
   for s in (a,b):c.reject(s,gate)
   point=(500.,1850.,-2200.,-200.,1450.,500.,.125,45.)
   assert c.call(a,point)==c.call(b,point),gate
   gates.append({'base':hex(base),'gate':gate,'untouched_native_output_and_history':True})
  # After an active head correction, rejection must execute original138B0
  # against the SAME corrected visible history, not an old hidden point.
  a=c.fixture('r3',base);b=c.fixture('r4',base);h=body(b,.5);body(a,.5)
  point=(*h,h[0],h[1],h[2]+1000,.125,45.);c.call(b,point)
  a.u.mem_write(a.filter,bytes(b.u.mem_read(b.filter,0x150)))
  for s in (a,b):c.reject(s,'aim')
  assert c.call(a,point)==c.call(b,point)
  retreat.append({'base':hex(base),'corrected_history_then_aim_fallback_bit_identical_to_native':True})
 result={'passed':True,'wrapper_bytes':len(NEW),'growth_over_copy_only':len(NEW)-len(OLD),'head_yaw_cases':sum(r['yaw_cases'] for r in head),
  'head_cases':head,'transition_cases':trans,'gate_cases':gates,'exit_cases':retreat,
  'baseline_module_sha256':p.full.HASHES,'source_sha256':{n:hashlib.sha256((O/n).read_bytes()).hexdigest() for n in ('camera-r4-final-publish-clearance.S','camera-r4-clearance-test.py','camera-r4-publish-contract-test.py','camera-r4-oracle-loader.py')},
  'limits':['Actual original138B0 and13770 execute; head bone is a real pl00 rest-bone fixture moved synthetically through yaw, not runtime animation or real rooms.',
  'Eye equality proves this candidate does not reduce native Eye clearance for the same incoming post-collision pose. It cannot prove original collision is sufficient for every mesh.',
  'Only accepted CRM changes Target/history to preserve the incoming view vector. Original native Eye result and roll/FOV remain bit-identical.',
  'Final root relocated payload/expanded gate and camera chain still require integration verification.']}
 (O/'camera-r4-clearance-results.json').write_text(json.dumps(result,indent=2)+'\n')
 print(json.dumps({k:v for k,v in result.items() if k not in ('source_sha256','head_cases','gate_cases','transition_cases')},indent=2))
 print(json.dumps(head,indent=2))
if __name__=='__main__':run()
