"""Evaluate shoulder framing with R9's real equipped actors and real camera.

Animation/recoil states are produced once per controlled room and mirrored into
the camera's relocated process exactly when its Chase consumes that frame.
"""
from pathlib import Path
import argparse
import hashlib
import json
import math
import pickle
import runpy
import struct
import sys
import types

HERE=Path(__file__).resolve().parent
R9=HERE.parents[1]/'crm-p3-r9'
w=runpy.run_path(str(R9/'view-review/paired-view.py'))
R=w['reg'];binary=w['FLAT'];A=w['a'];F=w['full'];pack=w['pack'];unit=w['unit'];sub=w['sub']
from unicorn import UC_HOOK_CODE
HAVE='81b70fe8ef4d3aa8378e2053b07a1e6beba321eabc9ac690b0fed940ad68319b'
manifest=Path(r'D:\RE4\mods\crm-p3-r9\manifest.json').read_bytes()
assert hashlib.sha256(manifest).hexdigest()==HAVE
BONES={'hips':0,'chest':2,'head':4,'shoulder_r':7,'shoulder_l':13,'hand':10}
HANDLERS={'wep01':0x31cc60,'wep07':0x3351a0,'wep11':0x3270f0}
def xyz(data):return struct.unpack('<3f',data)
def matrix(data):return struct.unpack('<12f',data)
def world(m,p):return tuple(sum(m[i*4+j]*p[j] for j in range(3))+m[i*4+3] for i in range(3))
def to_local(m,p):
    delta=sub(p,(m[3],m[7],m[11]))
    return tuple(sum(m[i*4+j]*delta[i] for i in range(3)) for j in range(3))

def scene(key,vert,horiz=0,planes=(),directory=R9):
    cam=w['cameras'](directory)
    s=cam['fixture'](directory,0x7100000000,0x7000000000,planes)
    for k in range(28):
        q=s.draw(0,right=(horiz if 3<=k<13 else 0,vert if 5<=k<27 else 0))
    s.put(s.b+0x1265a28,'Q',s.b+HANDLERS[key])
    return s,q

def capture(key,vert,horiz,wall,dt,planes=(),count=36):
    s,q=scene(key,vert,horiz,planes)
    eye=q['point'][:3];ray=unit(sub(q['point'][3:6],eye))
    f=F['Frame'](key,dt,eye,ray,wall,'r9')
    target=f.entry();effects=w['emitted'](f)
    rows=[]
    for i in range(count):
        effects.clear();state,_,beam=f.tick()
        bones={}
        for name,j in BONES.items():
            bones[name]=xyz(f.r(f.bone(j)+0x80,12))
        gs=0xb2cd20
        rows.append(dict(state=f.val(f.p+0x114,'I'),body=f.val(f.p+0xb4,'f'),pos=xyz(f.r(f.p+0xa4,12)),
                         player={off:f.r(f.p+off,4) for off in (0xa4,0xa8,0xac,0xb4,0x520,0x524,0x528,0x544)},
                         control=f.r(f.control+0x28,4),native_pitch=f.r(f.val(0xb27d00,'Q'),8),
                         session={off:f.r(gs+off,4) for off in (0x18,0x40,0x44,0x4c)},owner=bool(f.val(gs,'Q')),
                         bones=bones,world_bones=[(f.r(f.bone(j)+0x18,48),f.r(f.bone(j)+0x80,12)) for j in range(28)],
                         contact=beam['point'] if beam else None,fx=effects[:],weapon_no=f.val(f.g+0x5034,'B')))
    return dict(warm=q['point'],selected=target,rows=rows,dt=dt,wall=wall,key=key,vert=vert,horiz=horiz,planes=planes)

def cached(key,vert,horiz,wall,dt,planes,n=36):
    token=hashlib.sha256(repr((key,vert,horiz,wall,dt,planes,n,HAVE)).encode()).hexdigest()[:20]
    path=HERE/('pose-'+token+'.pkl')
    if path.exists():return pickle.loads(path.read_bytes())
    obj=capture(key,vert,horiz,wall,dt,planes,n);path.write_bytes(pickle.dumps(obj))
    return obj

def play(data,adjust=None,directory=R9,install=None,status=None):
    s,warm=scene(data['key'],data['vert'],data['horiz'],data['planes'],directory)
    assert max(abs(a-b) for a,b in zip(warm['point'],data['warm']))<.25
    s.wall=data['wall'];proj=w['Projection']()
    current={};local=[];rows=[]
    original=s.input
    def inputs(this,*args,**kw):
        res=original(*args,**kw);f=current['actor']
        for off,abi in f['player'].items():this.u.mem_write(this.p+off,abi)
        this.u.mem_write(this.control+0x28,f['control'])
        this.u.mem_write(this.save+0xa00,f['native_pitch'])
        for off,abi in f['session'].items():this.u.mem_write(this.b+0xb2cd20+off,abi)
        if not f['owner']:this.put(this.b+0xb2cd20,'Q',0)
        return res
    s.input=types.MethodType(inputs,s)
    def bind(u,pc,n,d):
        for i,(m,p) in enumerate(current['actor']['world_bones']):
            base=s.bones+i*0x1f0
            u.mem_write(base+0x18,m);u.mem_write(base+0x80,p)
    s.u.hook_add(UC_HOOK_CODE,bind,begin=s.b+0x1220c,end=s.b+0x1220c)
    def held_offsets(u,pc,n,d):
        sp=u.reg_read(R.UC_ARM64_REG_SP);o=sp+0x28
        m=matrix(bytes(u.mem_read(sp+0x58,48)));v=struct.unpack('<11f',bytes(u.mem_read(o,44)))
        entry=dict(basis=m,before=v,world_e0=world(m,v[:3]),world_e1=world(m,v[3:6]),world_target=world(m,v[6:9]),
                   table=hex(s.get(s.q+0x1b0,'Q')-s.b))
        if adjust is not None:
            adjust(s,current['actor'],m,v,o)
        entry['after']=struct.unpack('<11f',bytes(u.mem_read(o,44)));local.append(entry)
    s.u.hook_add(UC_HOOK_CODE,held_offsets,begin=s.b+0x19cd0,end=s.b+0x19cd0)
    if install:install(s)
    previous=0
    for i,f in enumerate(data['rows']):
        current['actor']=f;s.put(s.g+0x5034,'B',f['weapon_no'])
        nr=len(s.lower);local.clear()
        q=s.draw(f['state'],16,input_state=previous,dt=data['dt'],anchor=f['pos']);previous=f['state']
        proj.begin(s)
        pts={n:proj.project(p) for n,p in f['bones'].items()}
        pts['selected']=proj.project(data['selected'])
        pts['beam']=proj.project(f['fx'][0][1]) if f['fx'] else None
        s0=q['point'];capt=local[-1] if local else None
        rows.append(dict(n=i+1,state=hex(f['state']),body=f['body'],pos=f['pos'],eye=s0[:3],target=s0[3:6],fov=s0[7],
                         yaw=q['y'],pitch=q['p'],bones=f['bones'],pixels=pts,local=capt,
                         collision_hits=sum(bool(x['hit']) for x in s.lower[nr:])))
    return rows

def main():
    ap=argparse.ArgumentParser();ap.add_argument('key',nargs='?',default='wep11')
    ap.add_argument('--vert',type=int,default=0);ap.add_argument('--horiz',type=int,default=0)
    ap.add_argument('--wall',type=float,default=3000);ap.add_argument('--dt',type=float,default=1.);ap.add_argument('--rear',type=float)
    ns=ap.parse_args();planes=(((0.,0.,1.),ns.rear),) if ns.rear is not None else ()
    data=cached(ns.key,ns.vert,ns.horiz,ns.wall,ns.dt,planes);rows=play(data)
    path=HERE/f'baseline-{ns.key}-{ns.vert}-{ns.horiz}-{ns.rear}.json'
    path.write_text(json.dumps(rows,separators=(',',':'))+'\n')
    for row in rows[5::10]:
        print(row['n'],[round(v) for v in row['eye']],round(row['fov'],1),
              {k:tuple(round(i) for i in xy) if xy is not None else None for k,xy in row['pixels'].items()},
              'E0/E1/T',tuple(round(a) for a in row['local']['before']),row['local']['table'],flush=True)

if __name__=='__main__':main()
