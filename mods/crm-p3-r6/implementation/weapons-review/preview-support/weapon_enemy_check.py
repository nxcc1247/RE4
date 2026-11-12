"""Compare per-gun free ray with a native first beam against one bounded actor."""
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import math
import struct
import sys

sys.dont_write_bytecode=True
from weapon_beam import Equipped,GUNS,HERE,PREVIEW,compare,reg,pack

spec=compare.probe.load('other_original_enemies',PREVIEW/'preview-r6-equipped-test.py')
ACTOR=0x2052000
BONE=0x2054000


class Opponent(Equipped):
    def _extern(self,u,pc,size,data):
        if pc==0x8d470 and u.reg_read(reg.UC_ARM64_REG_LR)==0x1f6e74:
            # No optional GPU impact material is provided to the renderer. The
            # real 1D1980 iterator and ray-versus-actor surface have completed.
            u.reg_write(reg.UC_ARM64_REG_X0,0)
            u.reg_write(reg.UC_ARM64_REG_PC,u.reg_read(reg.UC_ARM64_REG_LR))
            return
        return super()._extern(u,pc,size,data)


def trial(case):
    key,dt,on_ray=case
    compact=json.loads((HERE/'weapon-beam-compact.json').read_text())
    profile=next(r for r in compact['profiles']if r['weapon']==key)
    ray=profile['first_ray_normalized_to_own_root'][str(dt)]
    start,delta=ray['origin'],ray['direction']
    f=Opponent(key)
    f.w(f.g+0xa4,pack('f',dt))
    t=(2400.-start[2])/delta[2]
    pos=[x+t*y for x,y in zip(start,delta)]
    if not on_ray:pos[0]+=8000.
    spec.enemy(f,pos[0],actor=ACTOR,bone=BONE)
    f.w(ACTOR+0xa4,pack('3f',*pos));f.w(BONE+0x80,pack('3f',*pos))
    f.mat(ACTOR+0x18,pos);f.mat(BONE+0x18,pos)
    end=tuple(x+y for x,y in zip(start,delta))
    f.w(0x2098100,pack('3f',*start));f.w(0x2098120,pack('3f',*end));f.w(0x2098140,bytes(32))
    kind=f.call(0x1d1980,0x2098100,0x2098120,0,GUNS[key]['number'],0x2098140,0x2098150)
    actor=f.val(0x2098140,'Q');pred=struct.unpack('<3f',f.r(0x2098120,12))
    assert kind in (2,3) and actor==ACTOR if on_ray else kind==1 and not actor,(key,dt,kind,actor)
    for tick in range(1,61):
        state,frame,row=f.hold()
        if row is None:continue
        actual_actor=f.val(f.weapon+0x418,'Q')
        assert actual_actor==actor,(key,dt,on_ray,actual_actor,actor)
        h=compare.hud.Fixture();h.camera(eye=(0.,1750.,-2400.),yaw=math.pi,pitch=-.08)
        px=math.dist(h.project(pred)[1][:2],h.project(row['point'])[1][:2]);assert px<.025,(key,dt,on_ray,px)
        return dict(weapon=key,dt=dt,actor_on_ray=on_ray,expected_hit=kind,matched_actor=bool(actor),world=pred,true_world=row['point'],error_px=px,tick=tick)
    raise AssertionError(('no visible first beam',key,dt,on_ray))


def main():
    cases=[(key,dt,on_ray)for key in ('wep01','wep02','wep07','wep11')for dt in (.5,1.)for on_ray in (False,True)]
    with ProcessPoolExecutor(max_workers=3) as pool:rows=list(pool.map(trial,cases))
    report=dict(passed=True,hardware_verified=False,rows=rows,runner_sha256=hashlib.sha256((HERE/'weapon_enemy_check.py').read_bytes()).hexdigest(),
                compact_sha256=hashlib.sha256((HERE/'weapon-beam-compact.json').read_bytes()).hexdigest(),
                limits='One synthetic static simplified cAt volume with original enemy iterator, gun, registered model, FCV, sight and marker. No lock-on, moving opponent or real room/hardware proof.')
    (HERE/'weapon-enemy-results.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(len(rows),max(r['error_px'] for r in rows))


if __name__=='__main__':main()
