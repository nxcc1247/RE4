"""Exercise both installed wall queries with the retail r21b ramp geometry."""
from pathlib import Path
import struct
import sys
from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as arm
from test_c6_special import G, M, MAIN, P


def main(package, module):
    m = M(package, module)
    mesh, face, start, end, vertices = (P+i for i in (0x8000, 0x9000, 0x9100, 0x9200, 0xa000))
    m.wq(mesh+0x18, vertices)
    for index, x, z in ((81, -202108., 127355.), (84, -200370., 128224.), (85, -202108., 128224.)):
        m.w(vertices+12*index, struct.pack('<3f', x, -52490., z))
    native = MAIN + 0xdaa0
    m.uc.hook_add(UC_HOOK_CODE, lambda u, *args: u.emu_stop(), begin=native, end=native)
    for site in (0xa658, 0xa704):
        for a,b in ((698,699), (699,85)):
            for room, count, mask, x, z, last_vertex, skip in (
                (0x21b,851,0x1381,-201250,127910,84,True),
                (0x21a,851,0x1381,-201250,127910,84,False),
                (0x21b,16,0x1381,-201250,127910,84,False),   # moving door
                (0x21b,851,0x2381,-201250,127910,84,False), # enemies
                (0x21b,851,0x1381,-202450,127910,84,False), # left jamb
                (0x21b,851,0x1381,-199900,127910,84,False), # right jamb
                (0x21b,851,0x1381,-201250,124000,84,False),
                (0x21b,851,0x1381,-201250,127910,83,False)):
                m.w(G+0x5020, struct.pack('<H',room))
                m.w(mesh+0x38, struct.pack('<H',count))
                m.w(face, struct.pack('<4H',a,b,last_vertex,18))
                m.w(start, struct.pack('<3f',x,-52683.,z))
                m.w(end, struct.pack('<3f',x+1.,-52683.,z+12.))
                before = bytes(m.uc.mem_read(end,12))
                args = (mesh, face, start, end, mask, 1)
                for i, value in enumerate(args):
                    m.uc.reg_write(getattr(arm, f'UC_ARM64_REG_X{i}'),value)
                m.uc.reg_write(arm.UC_ARM64_REG_S0, 0x43c80000)
                m.uc.emu_start(MAIN+site, MAIN+site+4, count=200)
                assert m.uc.reg_read(arm.UC_ARM64_REG_PC) == (MAIN+site+4 if skip else native)
                assert bytes(m.uc.mem_read(end,12)) == before
                if skip:
                    assert m.uc.reg_read(arm.UC_ARM64_REG_W0) == 0
                else:
                    for i,value in enumerate(args):
                        assert m.uc.reg_read(getattr(arm, f'UC_ARM64_REG_X{i}')) == value
                    assert m.uc.reg_read(arm.UC_ARM64_REG_S0) == 0x43c80000
    print('PASS both r21b ramp triangles, closed door mesh, sides, unrelated walls and original collision arguments')


if __name__ == '__main__':
    main(*(Path(s) for s in sys.argv[1:]))
