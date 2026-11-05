"""3–5 plane clutter sweeps. --actual uses only production R5 four-IPS bytes.
Native18990/10940 execute; lower geometry remains explicit analytic fixtures.
"""
from pathlib import Path
import importlib.util,sys,math,struct,json,hashlib
O=Path(__file__).parent

def load(name,path):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
ACTUAL='--actual' in sys.argv
if ACTUAL:
 source=load('wall_clutter_production',O/'wall-r5-turn-actual-test.py');Base=source.Actual;a=source.a;o=source.o;R=source.R
else:
 source=load('wall_clutter_candidate',O/'wall-r5-turn-test.py');Base=source.Candidate;a=source.a;o=source.o;R=source.R
pitch=lambda e,t:math.atan2(t[1]-e[1],math.hypot(t[0]-e[0],t[2]-e[2]))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
class Clutter(Base):
 def __init__(self,planes,base):
  self.tick_tags=[];self.witnesses=[];self.choice=None;self.beforepost=None;self.afterpost=None;self.inittrace=True
  super().__init__(planes,base);self.inittrace=False
 def import_call(self,u,pc,size,data):
  off=pc-self.b
  if not getattr(self,'inittrace',True):
   if off==0x18990:self.tick_tags=[];self.choice=None
   if off==0xC4A0:
    hp,np,ap,bp=[u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}'))for i in range(4)]
    p,q=o.vec(u.mem_read(ap,12)),o.vec(u.mem_read(bp,12));hits=[]
    for i,(n,d) in enumerate(self.planes):
     da=o.dot(n,p)-d;db=o.dot(n,q)-d
     if da>=0 and db<0:hits.append((da/(da-db),i,n))
    hit=min(hits,key=lambda v:v[0])if hits else None
    if hit:
     k,index,n=hit;u.mem_write(hp,struct.pack('<3f',*[p[i]+k*(q[i]-p[i])for i in range(3)]));u.mem_write(np,struct.pack('<3f',*n))
    self.tick_tags.append(hit[1]if hit else None)
    self.lower.append({'hit':bool(hit),'plane':hit[1]if hit else None,'start':p,'end':q,'t':hit[0]if hit else None})
    self.api_return(integer=int(bool(hit)));return
   if off in (0x18E9C,0x18EC8,0x18EF4):
    ray={0x18E9C:0,0x18EC8:2,0x18EF4:1}[off];self.choice=self.tick_tags[ray]
   if off==0x18E60:self.choice=self.tick_tags[-1]
   if off==0x19CE0:self.beforepost=bytes(u.mem_read(self.stack+8,32))
   if off==0x19CE4:
    self.afterpost=bytes(u.mem_read(self.stack+8,32));assert self.beforepost is not None
    assert self.beforepost[:12]==self.afterpost[:12],'posthook moved native Eye'
    assert self.beforepost[24:]==self.afterpost[24:],'posthook changed roll/FOV'
  return super().import_call(u,pc,size,data)
 def tick(self,**kwargs):
  self.beforepost=None;self.afterpost=None;r=self.frame(**kwargs)
  assert self.beforepost is not None and self.afterpost is not None
  return r

def profiles(k,sign):
 # Long simultaneous movement+look in each direction, then reverse both axes.
 if k<8:return 0,0,(0,0)
 t=k-8
 rx=sign*(63 if t<112 else -63)
 ry=40 if t<40 else -40 if t<80 else 24 if t<112 else -24 if t<152 else 40 if t<192 else -40
 return rx,ry,(30,45)if t<112 else (-45,30)

def run():
 scenes=[
  ('three_face_wedge',[((1,0,0),-500),((0,0,1),-500),(o.unit((-1,0,-1)),-900)],(0,1,0)),
  ('five_face_narrow_channel',[((1,0,0),-600),((-1,0,0),-600),((0,0,1),-700),((0,0,-1),-700),((0,-1,0),-2600)],(0,1,0)),
  ('five_face_sloping_alcove',[((1,0,0),-550),((-1,0,0),-550),((0,0,1),-650),((0,0,-1),-650),(o.unit((.3,1,.55)),0)],o.unit((.3,1,.55))),
  ('five_oblique_walls',[(o.unit((math.cos(k*2*math.pi/5),0,math.sin(k*2*math.pi/5))),-570)for k in range(5)],(0,1,0))]
 rows=[]
 for base in (0x7100000000,0x100000000):
  for name,planes,normal in scenes:
   for sign in (-1,1):
    z=Clutter(planes,base);frames=[];selected=[];worst=[0.,0.];rawbad=0;rightmiss=0;maxstep_err=0;prev=None;owner_misses=0
    for k in range(232):
     rx,ry,axes=profiles(k,sign);j=max(0,k-8)
     # Supplied solved root follows a smooth small loop inside all represented
     # walls. Physical movement solver itself is outside this camera fixture.
     anchor=(90*math.sin(j*.033),35*math.sin(j*.027),90*math.sin(j*.023))
     if name=='five_face_sloping_alcove':anchor=(anchor[0],-.3*anchor[0]-.55*anchor[2],anchor[2])
     oldbase=z.get(z.state+0x14,'f');r=z.tick(rx=rx,ry=ry,axes=axes,normal=normal,anchor=anchor,init=k==0)
     valid=z.get(z.state+4,'I')==1 and z.get(z.state+8,'Q')==z.p
     if k>=8:
      owner_misses+=not valid
      want=-.06*(1 if rx>0 else -1)
      delta=o.angle(z.get(z.state+0x14,'f')-oldbase);deltaerr=abs(delta-want);assert deltaerr<2e-6,(name,k,'right swallowed',delta,want)
      maxstep_err=max(maxstep_err,math.degrees(deltaerr))
      dy=o.yaw(r['desired_eye'],r['desired_target']);dp=pitch(r['desired_eye'],r['desired_target'])
      errs=[abs(math.degrees(o.angle(r['rendered_yaw']-dy))),abs(math.degrees(pitch(r['rendered_eye'],r['rendered_target'])-dp))]
      worst=[max(x,y)for x,y in zip(worst,errs)];assert max(errs)<.002,(name,k,errs)
      rawbad+=abs(math.degrees(o.angle(r['resolved_yaw']-dy)))>1
      if prev:
       requested=o.angle(dy-prev['desired_yaw']);actual=o.angle(r['rendered_yaw']-prev['rendered_yaw']);assert abs(math.degrees(o.angle(actual-requested)))<.002,(name,k,'control discontinuity')
      selected.append(z.choice)
     prev=r
     frames.append({'frame':k,'rx':rx,'ry':ry,'left':axes,'anchor':anchor,'selected_plane':z.choice,'query_planes':z.tick_tags,'pin_valid':valid,'desired_yaw':r['desired_yaw'],'native_resolved_yaw':r['resolved_yaw'],'published_yaw':r['published_yaw'],'rendered_yaw':r['rendered_yaw'],'pitch':z.get(z.pitch_state,'f'),'native_eye_bytes':z.beforepost[:12].hex(),'post_eye_bytes':z.afterpost[:12].hex()})
    colliders=sorted(set(v for v in selected if v is not None));switches=sum(x!=y and x is not None and y is not None for x,y in zip(selected,selected[1:]))
    assert len(colliders)>=3,(name,colliders)
    assert switches>=4,(name,switches)
    assert not owner_misses
    row={'base':hex(base),'scene':name,'faces':len(planes),'right_first_sign':sign,'frames':len(frames),'selected_colliders':colliders,'selected_collider_switches':switches,'native_direction_defect_frames':rawbad,'max_final_yaw_error_deg':worst[0],'max_final_pitch_error_deg':worst[1],'max_manual_step_error_deg':maxstep_err,'native_eye_roll_fov_bit_identical':True,'lost_manual_input_frames':owner_misses,'frame_data':frames};rows.append(row)
    (O/('wall-r5-clutter-actual-checkpoint.json'if ACTUAL else'wall-r5-clutter-candidate-checkpoint.json')).write_text(json.dumps(rows,indent=2))
    print({k:v for k,v in row.items()if k!='frame_data'},flush=True)
 binding={'script_sha256':sha(Path(__file__)),'candidate_source_sha256':sha(O/'wall-r5-turn-postcollision.S')}
 if ACTUAL:
  source.release.assert_unchanged();binding.update(source.release.meta,islands_sha256=source.release.sha(source.island_bytes),source_sha256=source.release.manifest['assembly_sha256'])
 else:binding.update(r4_manifest_sha256=a.SHA(a.MANIFEST_BYTES),fixture_sha256=sha(O/'wall-r5-turn-test.py'))
 out={'passed':True,'actual_ips':ACTUAL,'binding':binding,'frames':sum(r['frames']for r in rows),'cases':rows,'limits':['3–5 infinite analytic faces are a controlled convex clutter fixture, not real finite occluder meshes or room SAT execution.','The solved root anchor is supplied along an interior path; gameplay movement/collision/root solver is not run.','Native18990/10940 side casts/nearest candidate and downstream native publication execute; lower C4A0 uses the analytic faces, C870/8330 no-hit here (covered separately in family tests).','Every posthook Eye/roll/FOV is byte-compared against prehook original18990 output. This preserves native collision behavior; it does not prove native engine handles every mesh safely.','Continuous yaw/pitch and unconsumed manual input are tested. No claim that Leon remains fully visible when collision moves the eye across the body pivot.']}
 path=O/('wall-r5-clutter-actual-results.json'if ACTUAL else'wall-r5-clutter-candidate-results.json');path.write_text(json.dumps(out,indent=2)+'\n');print({'passed':True,'frames':out['frames'],'actual_ips':ACTUAL})
if __name__=='__main__':run()
