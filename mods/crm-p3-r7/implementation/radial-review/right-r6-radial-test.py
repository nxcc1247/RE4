"""Run the standalone AArch64 response with mathematical and ABI oracles."""
from pathlib import Path
import hashlib
import importlib.util
import json
import math
import random
import struct
import sys

sys.path.insert(0, r'D:\RE4\work\codex\pydeps')
from keystone import Ks, KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_MEM_WRITE
from unicorn import arm64_const as R

HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'right-r6-radial.S'
sha = lambda b: hashlib.sha256(b).hexdigest()
bits_float = lambda u: struct.unpack('<f', struct.pack('<I', u))[0]
float_bits = lambda f: struct.unpack('<I', struct.pack('<f', f))[0]
GPR = [getattr(R, f'UC_ARM64_REG_X{i}') for i in range(31)]
SIMD = [getattr(R, f'UC_ARM64_REG_Q{i}') for i in range(32)]


def assemble(origin):
    text = '\n'.join(line.partition('//')[0] for line in SOURCE.read_text('utf-8').splitlines())
    return bytes(Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN).asm(text, addr=origin)[0])


def expected(x, y, scale):
    if scale not in (63, 32767):
        return 0, 0.0, 0.0
    bound = 127 if scale == 63 else 32767
    if not (-bound-1 <= x <= bound and -bound-1 <= y <= bound):
        return 0, 0.0, 0.0
    x = max(-scale, min(scale, x))
    y = max(-scale, min(scale, y))
    length = math.hypot(x, y)
    inner = scale * 8 / 63
    if length <= inner:
        return 0, 0.0, 0.0
    t = (min(length, scale) - inner) / (scale - inner)
    speed = t * (1 + t) / 2
    return 1, x * speed / length, y * speed / length


class Radial:
    def __init__(self, origin):
        self.origin = origin
        self.stop = origin + 0x800
        self.code = assemble(origin)
        self.uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self.uc.mem_map(origin, 0x1000)
        self.uc.mem_write(origin, self.code)
        self.uc.reg_write(R.UC_ARM64_REG_LR, self.stop)
        self.uc.hook_add(UC_HOOK_MEM_WRITE, self.bad_write)

    @staticmethod
    def bad_write(u, access, address, size, val, data):
        raise AssertionError(('unexpected write', hex(address), size))

    def run(self, x, y, full, upper=0):
        u = self.uc
        for i, v in enumerate((x, y, full),start=8):
            u.reg_write(GPR[i], upper | (v & 0xffffffff))
        u.emu_start(self.origin, self.stop, count=80)
        assert u.reg_read(R.UC_ARM64_REG_PC) == self.stop
        return (
            u.reg_read(R.UC_ARM64_REG_W0),
            bits_float(u.reg_read(R.UC_ARM64_REG_S0)),
            bits_float(u.reg_read(R.UC_ARM64_REG_S1)),
        )

    def abi(self, x, y, scale, fpcr, fpsr, flags):
        u = self.uc
        for i, reg in enumerate(GPR):
            u.reg_write(reg, 0xac0e432000000000 + i)
        for i, reg in enumerate(SIMD):
            u.reg_write(reg, ((0x123456789abcdef0 + i) << 64) | (0x44000000 + i))
        u.reg_write(R.UC_ARM64_REG_LR, self.stop)
        u.reg_write(R.UC_ARM64_REG_SP, self.origin + 0xff0)
        u.reg_write(R.UC_ARM64_REG_NZCV, flags)
        u.reg_write(R.UC_ARM64_REG_FPCR, fpcr)
        u.reg_write(R.UC_ARM64_REG_FPSR, fpsr)
        keep_gpr = [r for i,r in enumerate(GPR) if i not in (0,8,9,10,11,12)]
        keep = keep_gpr + SIMD[7:] + [R.UC_ARM64_REG_SP,R.UC_ARM64_REG_NZCV,
                                      R.UC_ARM64_REG_FPCR,R.UC_ARM64_REG_FPSR]
        before = [u.reg_read(r) for r in keep]
        upper = 0xac0e432000000000
        out = self.run(x,y,scale,upper)
        assert [u.reg_read(r) for r in keep] == before
        for value, reg in [(x,GPR[8]),(y,GPR[9]),(scale,GPR[10])]:
            assert u.reg_read(reg) == upper | (value & 0xffffffff)
        return out


def main(actual=False):
    release=None
    machine_type=Radial
    if actual:
        spec=importlib.util.spec_from_file_location('right_radial_release',HERE.parent/'release-loader.py')
        release=importlib.util.module_from_spec(spec);spec.loader.exec_module(release)
        symbols=json.loads((HERE.parent/'r4-islands.json').read_text(encoding='utf-8'))['symbols']
        class Published(Radial):
            def __init__(self,base):
                self.origin=base+symbols['right_r6_radial']
                self.stop=base+0x2100000
                # This reference is recorded separately from the actual
                # fragmented instructions executed below. No stub is injected.
                self.code=assemble(0x100000)
                self.uc=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
                self.uc.mem_map(base,0x1280000)
                self.uc.mem_write(base,release.patched['main'])
                self.uc.mem_map(self.stop,0x1000)
                self.uc.reg_write(R.UC_ARM64_REG_LR,self.stop)
                self.uc.hook_add(UC_HOOK_MEM_WRITE,self.bad_write)
                assert bytes(self.uc.mem_read(base+symbols['right_r6_dead_fraction'],4))==self.code[-4:]
        machine_type=Published
    sim = machine_type(0x7103000000)
    max_error = 0.0
    max_angle_deg = 0.0
    phase_counts = {}
    def check(group, x, y, scale):
        nonlocal max_error, max_angle_deg
        want = expected(x,y,scale)
        got = sim.run(x,y,scale)
        assert got[0] == want[0], (x,y,scale,got,want)
        err = max(abs(got[1]-want[1]), abs(got[2]-want[2]))
        max_error = max(max_error,err)
        assert err < 3.0e-7 and math.hypot(*got[1:]) <= 1.000001, (x,y,scale,got,want)
        if want[0]:
            ratio_angle = math.degrees(abs(math.atan2(got[1]*want[2] - got[2]*want[1],
                                                       got[1]*want[1] + got[2]*want[2])))
            max_angle_deg = max(max_angle_deg,ratio_angle)
            assert ratio_angle < 1.0e-5 and ((got[1] == 0) == (x == 0)) and ((got[2] == 0) == (y == 0))
        phase_counts[group] = phase_counts.get(group,0) + 1
        return got

    for x in range(-128,128):
        for y in range(-128,128):
            check('mid_complete_s8_square',x,y,63)
    for step in range(720):
        angle = math.radians(step / 2)
        for r in (0, 1000, 4159, 4160, 4161, 4162, 5000, 8192, 16384, 24576, 32767, 32768):
            x = max(-32768, min(32767, round(r*math.cos(angle))))
            y = max(-32768, min(32767, round(r*math.sin(angle))))
            check('raw_half_degree_sweep',x,y,32767)
    rng = random.Random(648306)
    for _ in range(4096):
        check('raw_random',rng.randrange(-32768,32768),rng.randrange(-32768,32768),32767)
    for minor in (-8,-4,-3,-2,-1,0,1,2,3,4,8):
        for major in (-32768,-32767,-16384,-4162,4162,16384,32767):
            check('near_axis_raw',major,minor,32767)
            check('near_axis_raw',minor,major,32767)
    for scale in (0,1,31,64,32768,65535,-1,0x7fffffff):
        check('invalid',22000,-11000,scale)
    for scale, values in [(63,(-129,128)),(32767,(-32769,32768)),(32767,(-0x80000000,0x7fffffff))]:
        for value in values:
            check('invalid',value,0,scale)
            check('invalid',0,value,scale)

    # The two legal representations must be exactly equivalent at cardinal end stops.
    for sx,sy in ((0,0),(1,0),(-1,0),(0,1),(0,-1),(1,1),(-1,1),(1,-1),(-1,-1)):
        a = sim.run(63*sx,63*sy,63)
        b = sim.run(32767*sx,32767*sy,32767)
        assert a[0]==b[0] and max(abs(a[1]-b[1]),abs(a[2]-b[2]))<1e-6
        if sx or sy:
            assert max(abs(sim.run(-32768 if sx==-1 else 32767*sx,
                                   -32768 if sy==-1 else 32767*sy,32767)[i] - b[i])
                       for i in (0,1,2)) == 0
    # Any direction outside the threshold gets both nonzero components immediately.
    examples = []
    for x,y,scale in ((7,3,63),(8,0,63),(6,6,63),(31,5,63),(63,1,63),
                      (4160,0,32767),(4161,1,32767),(20000,2500,32767),(32767,16,32767),
                      (32767,32767,32767),(-32768,-32768,32767)):
        active,ox,oy = sim.run(x,y,scale)
        examples.append(dict(x=x,y=y,scale=scale,active=active,velocity_share=[ox,oy],
                             yaw_delta_dt1=-0.06*ox,pitch_delta_dt1=0.035*oy))

    abi_count = 0
    for origin in (0x7103000000,0x7203400000):
        machine = machine_type(origin)
        assert machine.code == sim.code
        for point in ((0,0,63),(25,-3,63),(-126,127,63),(32767,-32768,32767),
                      (4150,17,32767),(28900,-630,32767),(128,0,63),(0,0,0)):
            for fpcr in (0,0x400000,0x800000,0xc00000,0x01000000):
                for fpsr in (0,0x0800009f):
                    for flags in (0x20000000,0xb0000000):
                        got = machine.abi(*point,fpcr,fpsr,flags)
                        want = expected(*point)
                        assert got[0]==want[0] and max(abs(got[1]-want[1]),abs(got[2]-want[2]))<8e-7
                        abi_count += 1

    assert sim.code[-4:] == struct.pack('<f',8/63)
    result = dict(passed=True,source_sha256=sha(SOURCE.read_bytes()),
                  runner_sha256=sha(Path(__file__).read_bytes()),code_sha256=sha(sim.code),
                  size_bytes=len(sim.code),cases=phase_counts,total_numeric_cases=sum(phase_counts.values()),
                  abi_cases=abi_count,max_component_error=max_error,max_angle_error_deg=max_angle_deg,
                  examples=examples,limits=[
                      'Independent contiguous AArch64 helper, not a release IPS or real controller.',
                      'The caller owns input source selection, axis orientation, dt and scalar axis gains.',
                      'Non-default floating modes are exercised with traps disabled, as in the game frames.',
                  ])
    if actual:
        release.assert_unchanged()
        result['actual_ips']=True
        result['actual_package']=release.meta
        result['script_sha256']=result['runner_sha256']
        result['reference_source_sha256']=result.pop('source_sha256')
        result['source_sha256']=release.manifest['assembly_sha256']
        result['island_map_sha256']=sha((HERE.parent/'r4-islands.json').read_bytes())
        result['reference_code_sha256']=result.pop('code_sha256')
        result['limits'][0]='Two rebased real patched main images execute the shipped islands. Four IPS are verified; physical controller input is outside this numeric test.'
    name='right-r6-radial-actual-results.json' if actual else 'right-r6-radial-results.json'
    (HERE/name).write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('examples','limits')},indent=2))

if __name__=='__main__':
    main('--actual' in sys.argv)
