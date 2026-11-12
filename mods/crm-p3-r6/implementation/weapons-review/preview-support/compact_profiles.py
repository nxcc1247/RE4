"""Produce dry-run data for the guarded HUD from each gun's native first ray.

Never treats the free pose, a cached hit, or another gun's hand as a preview.
Each six-float record is measured with world yaw/position zero and an original
identity gun-root mount. At runtime only matching identities are admissible.
"""
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

sys.dont_write_bytecode=True
from weapon_beam import GUNS,HERE,PREVIEW,compare

def fwords(floats):
    return ['0x%08x' % n for n in struct.unpack('<6I',struct.pack('<6f',*floats))]

def main():
    report=json.loads((HERE/'weapon-beam-results.json').read_text())
    short=[]
    for key,info in GUNS.items():
        cases=[r for r in report['runs'] if r['weapon']==key]
        if not cases:continue
        item_by_model={r['model']:r['item'] for r in cases}
        records={}
        h=compare.hud.Fixture()
        selected=[r for r in cases if not r['model'] and not r['initial_frame'] and not r['yaw']]
        for c in selected:
            f=c['first'];ray=f['ray'];origin=ray['start'];direction=[b-a for a,b in zip(origin,ray['end'])]
            assert f['marker_bone']==0 and f['mount']==[1.,0.,0.,0.,0.,1.,0.,0.,0.,0.,1.,0.]
            records[str(c['dt'])]=dict(words=fwords(origin+direction),origin=origin,direction=direction)
        assert len(records)==4
        maxima={}
        for c in cases:
            f=c['first'];yaw=c['yaw'];pos=c['pos'];wall=c['floor_wall']
            if f is None:continue
            assert f['marker_bone']==0 and f['mount']==[1.,0.,0.,0.,0.,1.,0.,0.,0.,0.,1.,0.]
            dt=c['dt'];rec=records[str(dt)];s,co=math.sin(yaw),math.cos(yaw)
            def rotate(v):return (co*v[0]+s*v[2],v[1],-s*v[0]+co*v[2])
            begin=tuple(a+b for a,b in zip(rotate(rec['origin']),pos));delta=rotate(rec['direction'])
            t=(wall-begin[2])/delta[2];target=tuple(a+t*b for a,b in zip(begin,delta))
            h.camera(eye=(pos[0]-s*2400,pos[1]+1750,pos[2]-co*2400),yaw=math.pi-yaw,pitch=-.08)
            predicted=h.project(target)[1];actual=h.project(f['point'])[1]
            current=math.dist(predicted[:2],actual[:2]);maxima[dt]=max(maxima.get(dt,0),current)
        r0=cases[0];data=(PREVIEW if key in ('wep07','wep11') else HERE)/('private-'+key+'.udas')
        blob=data.read_bytes();off=struct.unpack_from('<I',blob,0x2c)[0];arc=blob[off:]
        assert hashlib.sha256(blob).hexdigest()==r0['resource_sha256']
        slots=struct.unpack_from('<3I',arc,0x98);finger=list(slots)+[struct.unpack_from('<I',arc,slots[0])[0]]
        first=r0['first'];projection_report=[r for r in report['reports'] if r['weapon']==key and r['dt'] in (.5,1.)]
        short.append(dict(weapon=key,number=info['number'],handler=hex(info['handler']),got_vtable=hex(info['slot']),vtable=r0['vtable'],
                          verified_item_by_model=item_by_model,marker=first['marker'],marker_bone=first['marker_bone'],model_bones=r0['parts'],
                          arc_slots_26_27_28_and_fcv_word=[hex(x)for x in finger],archive_sha256=r0['resource_sha256'],
                          first_ray_normalized_to_own_root=records,maximum_error_px_by_dt=maxima,tests=len(cases),
                          invisible_primary_dt_cases=[r for r in projection_report if r['first_tick'] is None],
                          max_first_to_later_visible_px=max(r['first_to_later_px']for r in projection_report if r['first_tick'] is not None)))
    out=dict(hardware_verified=False,source_report_sha256=hashlib.sha256((HERE/'weapon-beam-results.json').read_bytes()).hexdigest(),profiles=short,
             limits=['Per-gun native resource, registered constructor, initialized model, proper gun-relative marker and first-visible beam in the bounded fixture.',
                     'Uncovered rigs, weapons, auto lock, alternate control camera and incoherent input/timing/scene must decline. Actual production HUD has independent marker, projection and visibility gates.'])
    (HERE/'weapon-beam-compact.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
    for p in short:print(p['weapon'],p['verified_item_by_model'],p['tests'],p['maximum_error_px_by_dt'],p['max_first_to_later_visible_px'])

if __name__=='__main__':main()
