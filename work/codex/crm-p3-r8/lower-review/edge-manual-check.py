"""Interactive probe of end-of-ease timing; lower-right-proof is the delivery runner."""
from pathlib import Path
import runpy

h=Path(__file__).resolve().parent
p=runpy.run_path(str(h/'lower-right-proof.py'))
plan=p['gun']['trace'](18)
t=p['cam']['load'](h.parent,Path(r'D:\RE4\mods\crm-p3-r8'))
for at in (0,1,16,17,18,19):
 row=p['manual_series'](t,0x7100000000,0x7000000000,plan,at,(38,0),3,1.)
 q=row['frames'][at]
 print('onset',at,q['flags'],round(q['eye_step'],3),round(q['yaw_response_error_deg'],4),
       round(q['pitch_response_error_deg'],4),flush=True)
for at in (11,12,13):
 rr=p['motion']['series'](t,12,manager=True,clash_at=at,look=(36,22),left=(0,0))
 for r in rr[max(0,at-1):at+3]:
  print('busy',at,r['frame'],r['flags'],round(r['eye_step'],3),round(r['yaw_step'],3),round(r['pitch'],3),r['lock_clash'],flush=True)
