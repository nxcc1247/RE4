"""Independent single-scenario path, from controlled NN IPC input to display."""
import argparse
import json
import math
import struct
import sys

sys.dont_write_bytecode=True
from gyro_pipeline import Body,EYE,HERE,LOOK,R,R9,WORK,install_gun_probe,pack,sha,vec
from gyro_paired import CameraPair,install_view_probe,warm_camera

ZERO=(0.,0.,0.); BOTH=(.025,0.,.045);TINY=(.0007,0.,.0007)

def stimulus(kind,tick):
    seq=2+tick;axes=ZERO;kw={}
    if kind in ('moving_before','on_press','same_poll'):axes=BOTH
    elif kind in ('one_pulse','tiny_pulse') and tick==1:axes=BOTH if kind=='one_pulse' else TINY
    elif kind in ('one_pulse','tiny_pulse') and 1<tick<=6:seq=3;axes=(-.045,0.,-.08)
    elif kind=='after_beam' and tick>=8:axes=BOTH
    elif kind=='tiny':axes=TINY
    elif kind=='below':axes=(.0005,0.,.0005)
    elif kind=='yaw':axes=(0.,0.,-.032)
    elif kind=='pitch':axes=(-.025,0.,0.)
    elif kind=='switch':
        axes=BOTH
        if tick in (3,4):kw['styles']={}
        elif tick>=5:
            kw.update(styles={32:2},preferred=32);seq=tick-3;axes=(.025,-.045,0.)
    elif kind=='switch_same_serial':
        axes=BOTH
        if tick>=2:
            kw.update(styles={32:2},preferred=32);seq=tick;axes=(.025,-.045,0.)
    elif kind=='room' and tick<=3:axes=BOTH
    elif kind=='inactive':axes=BOTH;kw['attrs']=0
    return seq,axes,kw

def room_commit(u,base,game):
    # Original room/part stores, then real patched 4E8B1C shared commit.
    ctx=u.context_save();old=struct.unpack('<I',u.mem_read(base+0xb2cc4c,4))[0]
    try:
        u.mem_write(game+0x30,pack('H',0x22a));u.mem_write(game+0x32,b'\x02')
        u.reg_write(R.UC_ARM64_REG_X8,game);u.emu_start(base+0x4e8b04,base+0x4e8b20,count=500)
        assert u.reg_read(R.UC_ARM64_REG_PC)==base+0x4e8b20
        assert struct.unpack('<I',u.mem_read(base+0xb2cc4c,4))[0]==old+1
        assert not any(u.mem_read(base+0xb2cd20,8)) and not any(u.mem_read(base+0xb2cf10,8))
    finally:u.context_restore(ctx)

def one(version,kind,key='wep01',dt=1.,n=10,camera=True):
    work=WORK if version=='p4r1' else R9
    cam=None;s=None;eye=EYE;look=LOOK;wall=4000.
    if camera:s,eye,look=warm_camera(work,key)
    f=Body(key,dt,eye,look,wall,work)
    if version=='probe':install_gun_probe(f)
    if s:
        f.w(f.g+0x5020,pack('I',s.get(s.g+0x5020,'I')));f.w(0xb2cc4c,pack('I',s.get(s.b+0xb2cc4c,'I')))
        if version=='probe':install_view_probe(s)
        cam=CameraPair(s,f)
    warm=[f.device.poll(1,dt=dt),f.device.poll(2,BOTH if kind=='moving_before' else ZERO,dt=dt)]
    rows=[]
    for t in range(1,n+1):
        if kind=='room' and t==4:
            room_commit(f.u,0,f.g)
            if s:room_commit(s.u,s.b,s.g)
        seq,axes,kw=stimulus(kind,t);src=f.device.poll(seq,axes,dt=dt,**kw)
        repeat=kind=='same_poll' and 1<t<6
        player=f.one_tick(0 if t==1 else 16,repeat);screen=cam.draw(dt) if cam else None
        early=0xb2cf70;early_sample=dict(ticket=f.val(early),used_epoch=f.val(early+4),
            sample=f.val(early+8,'Q'),early_yaw=f.val(early+16,'f'),early_pitch=f.val(early+20,'f'),
            owned=f.val(early+24),handoff=f.val(early+28),target=vec(f.r(early+32,12)),eye=vec(f.r(early+48,12)))
        row=dict(tick=t,raw=src,ready_applied=player['native_delta'],native_callers=player['common_entry'],action=player['state'],phase=player['after']['private_phase'],
            held_session_owner=bool(f.val(0xb2cd20,'Q')),ticket=f.val(0xb2cd3c),aim_epoch=f.val(0xb2c7e0),early=early_sample,
            control_pitch=player['after']['ctrl_pitch'],model_yaw=player['after']['body_yaw'],local_yaw=player['after']['left_right'],
            screen=screen,physical_ray=player['cast'],first_or_later_contact=player['point'],model_bore=player['rendered'],
            hand_world=player['hand'],native_pose_publication=f.frames[-1]['steps'])
        assert row['aim_epoch']==src['aim_epoch_before']+1+int(repeat)
        rows.append(row)
    if s:s.u.hook_del(cam.bones)
    f.release.assert_unchanged()
    return dict(version=version,kind=kind,key=key,dt=dt,camera=camera,initial_eye=eye,initial_vector=look,wall=wall,
                initial_selected=f.selected,actual_ips=version!='probe',actual_package=f.release.meta,warm=warm,rows=rows)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('version',choices=('r9','p4r1','probe'));ap.add_argument('kind');ap.add_argument('--gun',default='wep01');ap.add_argument('--dt',type=float,default=1.);ap.add_argument('--ticks',type=int,default=10);ap.add_argument('--no-camera',action='store_true');ap.add_argument('--output')
    q=ap.parse_args();result=one(q.version,q.kind,q.gun,q.dt,q.ticks,not q.no_camera)
    if q.output:
        out=(HERE/q.output).resolve();assert out.parent==HERE;out.write_text(json.dumps(result,separators=(',',':'))+'\n',encoding='utf-8')
    for row in result['rows']:
        print(row['tick'],row['raw']['yaw_pitch'],row['ready_applied'],row['early']['sample'],row['early']['target'],row['control_pitch'],row['local_yaw'],row['first_or_later_contact'],tuple(round(row['screen'][k],6) for k in ('yaw','pitch')) if row['screen'] else None)
