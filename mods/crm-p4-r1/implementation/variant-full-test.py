"""Measure hand, rendered barrel and laser through the native full player update.

Test every standard handgun and shotgun registration we can bind to its real
archive. The extra shotguns use the same original handler with different
weapon classes, attachment transforms, models and native animation clips.
"""
import argparse
import hashlib
import json
import math
import runpy
from pathlib import Path

from prepare_workspace import WORK,PROJECT,R8_ID,read,sha
BUNDLE=PROJECT/'mods/crm-p3-r8';BASE_ID=R8_ID
from read_variant_assets import ASSETS,prepare as prepare_assets

shotguns={
    'wep08':(8,0x342590,0xb28038,47),
    'wep33':(33,0x34aa30,0xb281a0,43),
    'wep48':(48,0x350d80,0xb282b0,43),
}
def register(beam):
    # The constructor table and vtable methods +78/+80 bind the supplied
    # original weapon model and clips; the inherited fixture executes them.
    for key,(number,setup,slot,kind) in shotguns.items():
        beam.GUNS[key]=dict(number=number,handler=0x3351a0,slot=slot,setup=setup,objtype=kind,
                            mdl=lambda _:0x14,tpl=0x18,models=(0,),idle=0xa,walk=0x14)
    beam.GUNS['wep04']=dict(number=4,handler=0x31cc60,slot=0xb27ff8,setup=0x340690,objtype=51,
                              mdl=lambda m:0x18+4*m,tpl=0x14,models=(0,1),idle=0xb,walk=0x15)

def simulate(pose,version,images,key,wall,tilt):
    beam=pose['a'].beam
    register(beam)
    source=beam.HERE
    eye=(350.,1600.,-1800.)
    look=(0.,math.sin(tilt),math.cos(tilt))
    if key in shotguns or key=='wep04':beam.HERE=ASSETS
    try:actor=pose['Frame'](key,1.,eye,look,wall,version)
    finally:beam.HERE=source
    for module,base in (('main',0),('subsdk0',pose['a'].SUBBASE),('rtld',pose['a'].RTBASE),('sdk',pose['a'].SDKBASE)):
        for offset,data in images['patches'][module]:
            assert actor.r(base+offset,len(data))==data,(version,module,hex(offset))
    target=actor.entry()
    marker=[eye[i]+look[i]*(wall-eye[2])/look[2] for i in range(3)]
    assert math.dist(target,marker)<.05,(key,marker,target)
    for _ in range(32):actor.tick()
    rows=[r for r in actor.frames if r.get('contact') and r.get('fired_ray')]
    assert len(rows)>=12,(key,len(rows))
    measurements=[]
    for row in rows:
        a=row['fired_ray']['start']
        err=pose['angle'](pose['delta'](marker,a),pose['delta'](row['contact'],a))
        measurements.append(dict(frame=row['tick'],target_error_deg=err,
                                 lateral_error=row['contact'][0]-marker[0],
                                 rendered_ray_error_deg=row['laser_render_bore_deg'],
                                 hand_step=row.get('hand_step'),origin_error=row['muzzle_delta']))
    early=measurements[:12]
    return dict(key=key,wall=wall,pitch=tilt,model_sha256=hashlib.sha256(actor.filebytes).hexdigest(),
                handler=hex(actor.info['handler']),first_frame=early[0]['frame'],
                first_target_error=early[0]['target_error_deg'],
                early_max_render_error=max(r['rendered_ray_error_deg'] for r in early),
                early_max_target_error=max(r['target_error_deg'] for r in early),
                early_max_lateral=max(abs(r['lateral_error']) for r in early),frames=measurements)

def run(baseline):
    assets=ASSETS/'weapon-resource-verification.json'
    if not assets.exists():prepare_assets()
    for entry in read(assets)['files']:
        assert sha((ASSETS/('private-'+entry['name']+'.udas')).read_bytes())==entry['sha256']
    assert sha((BUNDLE/'manifest.json').read_bytes())==BASE_ID
    pose=runpy.run_path(str(WORK/'proof9-aim/pose9.py'))
    version='r8' if baseline else 'r9'
    images=runpy.run_path(str((WORK.parent/'crm-p3-r8' if baseline else WORK)/'release-loader.py'))
    cases=[]
    for key,wall,tilt in (
            ('wep01',2500,.20),('wep02',2500,-.15),('wep04',2500,.18),
            ('wep05',3200,.12),('wep06',2800,-.12),('wep07',1500,.08),
            ('wep08',1500,.08),('wep33',1500,.08),('wep48',1500,.08),('wep11',1500,.08)):
        row=simulate(pose,version,images,key,wall,tilt);cases.append(row)
        print(key,'first/12-frame max barrel discrepancy',round(row['frames'][0]['rendered_ray_error_deg'],2),
              round(row['early_max_render_error'],2),'max target error',round(row['early_max_target_error'],2),flush=True)
    if baseline:
        assert all(r['early_max_render_error']>2. for r in cases),cases
        binding=pose['a'].rel.meta
    else:
        binding=images['meta']
        previous=read(WORK/'variant-r8-baseline.json')
        assert previous['actual_package']['manifest_sha256']==BASE_ID
        for r,old in zip(cases,previous['cases']):
            assert r['key']==old['key'] and r['model_sha256']==old['model_sha256']
            assert r['first_target_error']<.1 and r['early_max_render_error']<2.,(r['key'],r['early_max_render_error'],r['first_target_error'])
            assert max(f['rendered_ray_error_deg'] for f in r['frames'])<2.,r['key']
            assert max(f['target_error_deg'] for f in r['frames'])<2.,r['key']
            if r['handler']=='0x3351a0':
                assert r['early_max_lateral']<35 and r['early_max_lateral']<old['early_max_lateral']*.6,r['key']
    images['assert_unchanged']()
    output=dict(passed=True,actual_ips=True,actual_package=binding,script_sha256=sha(Path(__file__).read_bytes()),
                actor_runner_sha256=sha((WORK/'proof9-aim/pose9.py').read_bytes()),cases=cases,
                boundaries=['Original FCV assets, native player/weapon publication, vtable, muzzle and impacts; controller and wall geometry supplied by the fixture.'])
    (WORK/('variant-r8-baseline.json' if baseline else 'variant-results.json')).write_text(json.dumps(output,indent=2)+'\n',encoding='utf-8')

if __name__=='__main__':
    arg=argparse.ArgumentParser();arg.add_argument('--baseline',action='store_true')
    run(arg.parse_args().baseline)
