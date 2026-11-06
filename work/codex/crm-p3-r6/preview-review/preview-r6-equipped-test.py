"""Exercise the WEP04 model binding, weapon animation dispatcher and laser.

Model, FCV, part hierarchy, weapon vtable, local poses and both held/free moves
come from the original Switch resources/code. Only model-pool allocation/GPU
setup and the explicit geometry/input boundaries of Ready are provided here.
"""
from pathlib import Path
import importlib.util
import hashlib
import json
import math
import struct
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('preview_resource_eq', HERE / 'preview-r6-resource-compare.py')
compare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compare)
probe = compare.probe
R = probe.R
pack = R.pack
FIRST = struct.unpack('<12f', struct.pack('<12I', *(
    0x3ac697be, 0xbf7f8fd6, 0xbd6f7ab1, 0xc339c267, 0xbc4332be, 0xbd6f8997,
    0x3f7f8b2f, 0x44b0050a, 0xbf7ffb50, 0xba55d67f, 0xbc4450fb, 0x43dc05a1)))


def first_ray(f, yaw, position):
    mount = struct.unpack('<12f', f.r(f.wbone + 0x48,48))
    marker = struct.unpack('<3f', f.r(0xa09b30,12))
    body = compare.body_matrix(yaw,position)
    start = compare.vector(body, compare.vector(FIRST,compare.vector(mount,marker,True),True),True)
    delta = compare.vector(body, compare.vector(FIRST,compare.vector(mount,(-50000,0,0),False),False),False)
    return start, tuple(a+b for a,b in zip(start,delta))


def enemy(f, x, actor=0x2052000, bone=0x2054000):
    """One active original simplified hit volume, valid for the native iterator."""
    f.w(0xae6ef8 + 0x20, pack('Q',actor))
    f.w(actor + 8, pack('I',1))
    f.w(actor + 0x108, pack('Q',bone))
    f.w(actor + 0x118, bytes([0x2b]))
    f.w(actor + 0x11a, bytes([1]))
    f.w(actor + 0x3c2, pack('H',150))
    f.w(actor + 0xa4, pack('3f',x,1440,2400))
    f.w(bone + 0x80, pack('3f',x,1440,2400))
    # Type/visibility flags and the radius fields mirror the original cAt.
    f.mat(actor + 0x18, (x,1440,2400))
    f.mat(bone + 0x18, (x,1440,2400))
    f.w(actor + 0x3e8 + 0x18, pack('3f',320,320,320))
    f.w(actor + 0x3e8 + 0x24, pack('H',9))
    return actor


class Equipped(probe.Ready):
    def __init__(self, model=0, start_arc=0xb, start_frame=0):
        super().__init__(start_arc, start_frame)
        self.model = model
        self.w(self.g + 0x5035, bytes([model]))
        self.w(self.weapon, pack('Q', self.val(0xb27ff8, 'Q') + 16))
        self.mdl = self.arc + self.val(self.arc + (0x1c if model else 0x18))
        part_index = self.mdl + self.val(self.mdl, 'Q')
        count = self.val(self.mdl + 0x29, 'B')
        assert count == 4
        self.w(self.weapon + 0x11a, bytes([count]))
        for i in range(count):
            bone = self.wbone + i * 0x1f0
            self.w(bone, bytes(0x1f0))
            parent = self.val(part_index + i * 16 + 1, 'B')
            self.w(bone + 0x78, pack('Q', self.weapon if parent == 255 else self.wbone + parent * 0x1f0))
            self.w(bone + 0x108, pack('Q', bone + 0x1f0 if i + 1 < count else 0))
            self.w(bone + 0xbc, pack('3f', 1, 1, 1))
            self.w(bone + 0xc8, pack('3f', 1, 1, 1))
        self.w(self.weapon + 0x3f8, bytes(8))
        self.call(0x2b4b40, self.weapon, self.mdl)
        self.call(0x33fe70, self.weapon, self.p)
        assert self.val(self.weapon + 0x3f8, 'Q') == self.p
        assert self.val(self.wbone + 0x78, 'Q') == self.bone(10)
        assert self.val(self.weapon + 0x400, 'H') == 0x27
        self.call(0x2e8590, self.weapon)
        self.call(0x2b4d70, self.weapon)

    def _extern(self, u, pc, size, data):
        if pc == 0x8d470 and u.reg_read(R.UC_ARM64_REG_LR) == 0x1f6e74:
            # No optional hit-effect material in the renderer fixture. The
            # actor ray/hit itself is already computed by original 1D1980.
            u.reg_write(R.UC_ARM64_REG_X0, 0)
            u.reg_write(R.UC_ARM64_REG_PC, u.reg_read(R.UC_ARM64_REG_LR))
            return
        if pc == 0x2b4260:
            assert u.reg_read(R.UC_ARM64_REG_X0) == self.weapon
            assert u.reg_read(R.UC_ARM64_REG_X1) == self.mdl
            assert u.reg_read(R.UC_ARM64_REG_X2) == self.arc + self.val(self.arc + 0x14)
            # Model resource parsing and part bind (2b4b40) already ran with
            # the original 4-part MDL; replace only pool/graphics registration.
            u.reg_write(R.UC_ARM64_REG_X0, self.weapon)
            u.reg_write(R.UC_ARM64_REG_PC, u.reg_read(R.UC_ARM64_REG_LR))
            return
        return super()._extern(u, pc, size, data)

    def native_hold(self):
        row = super().native_hold()
        # Held-player update queries the gun. Original weapon task then advances
        # its own animation; row therefore represents the native visible shot.
        self.call(0x2e8590, self.weapon)
        self.call(0x2b4d70, self.weapon)
        return row


def run():
    h = compare.hud.Fixture()
    rows = []
    for model,wall,dt,yaw,arc,frame,side in (
        (0,5000,1.,0.,0xb,0,None), (0,900,.5,.25,0x15,5,None),
        (1,12000,1.,-.4,0xb,8,None), (1,3200,.5,0.,0x15,10,None),
        (0,5000,1.,0.,0xb,12,8000.), (0,5000,1.,0.,0xb,10,-165.),
        (1,450,1.,0.,0xb,2,None), (0,5000,.75,0.,0xb,0,None)):
        f = Equipped(model,arc,frame)
        f.wall_z = wall
        f.w(f.g + 0xa4, pack('f',dt))
        if side is not None: enemy(f,side)
        pos = (0.,0.,0.)
        f.w(f.p + 0xb4, pack('f',yaw))
        f.w(f.p + 0x18, pack('12f',*compare.body_matrix(yaw,pos)))
        h.camera(eye=(-math.sin(yaw)*2400,1750,-math.cos(yaw)*2400),yaw=math.pi-yaw,pitch=-.08)
        free_root = f.r(f.wbone + 0x48, 48)
        kind, expected = compare.raycast(f, first_ray(f,yaw,pos))
        assert kind in (1,2,3)
        assert (kind == 1) == (side != -165.), (side,kind,expected)
        vx,vy,*_ = h.project(expected)[1]
        traces = []
        first_world = None
        settled_world = None
        for k in range(100):
            row = f.native_hold()
            assert f.r(f.wbone + 0x48, 48) == free_root
            assert f.val(f.wbone + 0x78, 'Q') == f.bone(10)
            if row['shot']:
                sx,sy,*_ = h.project(row['shot'])[1]
                if first_world is None: first_world = row['shot']
                settled_world = row['shot']
                traces.append((k, row['state'], row['frame'], math.hypot(vx-sx,vy-sy)))
                if row['state'] == [0,6,1,1] and row['frame'] >= 3:
                    break
            if row['state'] == [0,6,1,1] and row['frame'] >= 4: break
        if wall >= 600:
            assert traces and traces[-1][1] == [0,6,1,1], traces
            if dt in (.5,1): assert traces[0][3] <= .12,(model,wall,dt,arc,kind,traces)
        else: assert not traces
        rows.append(dict(model=model, wall=wall, dt=dt, yaw=yaw, idle_arc=hex(arc), idle_frame=frame,
                         enemy_x=side, kind=kind, prediction=expected, first=traces[0] if traces else None,
                         first_world=first_world, settled_world=settled_world,
                         settled=traces[-1] if traces else None, full_visible_trace=traces,
                         weapon_root=struct.unpack('<12f',free_root)))
        print(model,wall,dt,side,kind,'first',traces[0] if traces else None,flush=True)
    out = dict(passed=True, hardware_verified=False, rows=rows,
               source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               limits=['The preview targets the FIRST visible beam. The weapon motion continues after draw.',
                       'Enemy on/off axis uses the original enemy collision iterator and a synthetic actor hit volume.',
                       'No locked/moving target or player motion. Terrain is an analytic plane.',
                       'Memory pool allocation/GPU registration supplied; native model bind, weapon init, weapon move, player ready, bones and laser execute.'])
    (HERE / 'preview-r6-equipped-results.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')


if __name__ == '__main__':
    run()
