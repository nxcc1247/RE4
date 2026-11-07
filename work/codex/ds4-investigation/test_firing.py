"""Actual IPS: moving vertical aim and native shots during/after the transition."""
import argparse, hashlib, importlib.util, json
from pathlib import Path
HERE=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('probe',HERE.parent/'ds3-investigation/transition_probe.py')
t=importlib.util.module_from_spec(s);s.loader.exec_module(t)
ap=argparse.ArgumentParser();ap.add_argument('bundle',type=Path)
ap.add_argument('--direction',type=int,choices=[-63,0,63],required=True)
a=ap.parse_args();p=t.p;pkg=p.setup(a.bundle)
pkg.meta['manifest_sha256']=hashlib.sha256((a.bundle/'manifest.json').read_bytes()).hexdigest()
Original=p.fire.Fire
class Moving(Original):
    def input_step(self,*args,**kwargs):
        frame=self.elapsed+1
        self.w(0xb2c7b8,p.h.pack('ii',0,a.direction if 2<=frame<=26 else 0))
        return super().input_step(*args,**kwargs)
p.fire.Fire=Moving
rows=[]
for name,tilt,wait,gyro in [('early',.25,1,False),('during',.25,14,False),
                             ('settled',.25,22,False),('gyro-down',-.22,1,True)]:
    result=p.fire.case((name,'wep01',4800.,tilt,wait,gyro))
    rows.append(result)
    print(name,'direction',a.direction,'shot error',result['center_to_last_real_contact_deg'],flush=True)
reentry=p.fire.rep()
admission=p.fire.admission()
doc=dict(passed=True,bundle=str(a.bundle),direction=a.direction,modules=pkg.meta,rows=rows,reentry=reentry,admission=admission)
(HERE/f'firing-{a.direction}.json').write_text(json.dumps(doc,indent=2,allow_nan=False)+'\n')
