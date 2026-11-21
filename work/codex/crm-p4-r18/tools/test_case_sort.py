"""Run sorting, native placement, hit-testing and case-save on RE4 1.0.2 AArch64."""
import json
import math
import struct
import sys
from pathlib import Path

from unicorn import UC_HOOK_CODE
from unicorn.arm64_const import (UC_ARM64_REG_PC, UC_ARM64_REG_S0, UC_ARM64_REG_SP,
                                 UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2,
                                 UC_ARM64_REG_X19, UC_ARM64_REG_X20, UC_ARM64_REG_X30)
from test_c6_special import G, M, MAIN, MODDELTA, P, STOP


def main(base, module, capture=None):
    m = M(base, module)
    u = m.uc
    player, board, pool, slots, cells, records = (P + i for i in
                                                   (0x1000, 0x1100, 0x2000, 0x4000, 0x4400, 0x5000))
    count = 121
    sort = MAIN + MODDELTA + m.sym['crm_case_sort']

    def call(addr, *args):
        for reg, value in zip((UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2), args):
            u.reg_write(reg, value)
        sp = u.reg_read(UC_ARM64_REG_SP)
        u.reg_write(UC_ARM64_REG_X30, STOP)
        u.emu_start(addr, STOP, count=5000000)
        assert u.reg_read(UC_ARM64_REG_PC) == STOP, hex(u.reg_read(UC_ARM64_REG_PC))
        assert u.reg_read(UC_ARM64_REG_SP) == sp
        return u.reg_read(UC_ARM64_REG_X0)

    # The two SDK trig imports are the only host stubs. All shape transforms,
    # placement guards, occupancy lookup, item type info and save run natively.
    def trig(uc, addr, *_):
        angle = struct.unpack('<f', struct.pack('<I', uc.reg_read(UC_ARM64_REG_S0)))[0]
        result = math.cos(angle) if addr == MAIN + 0x654050 else math.sin(angle)
        uc.reg_write(UC_ARM64_REG_S0, struct.unpack('<I', struct.pack('<f', result))[0])
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    for off in (0x654050, 0x654060):
        u.hook_add(UC_HOOK_CODE, trig, begin=MAIN+off, end=MAIN+off)

    m.wq(MAIN + 0xb25d78, P + 0xb000)
    m.wq(P + 0xb000, G)
    # The unrelocated native table address is the RELATIVE addend in its GOT.
    row = MAIN + int.from_bytes(u.mem_read(MAIN + 0xb28340, 8), 'little')
    shapes = {}
    while (item_id := int.from_bytes(u.mem_read(row, 2), 'little')) != 0xffff:
        shapes[item_id] = row + 4
        row += 0x60
    grid = MAIN + int.from_bytes(u.mem_read(MAIN + 0xb28c50, 8), 'little')
    m.wq(MAIN + 0xb28c50, grid)
    m.wf(grid, 100.0)

    def render_xy(piece):
        # The same model update as the inventory draw task before matUpdate.
        model = P + 0xc000
        u.reg_write(UC_ARM64_REG_X19, model)
        u.reg_write(UC_ARM64_REG_X20, piece)
        u.emu_start(MAIN + 0x4ccd40, MAIN + 0x4ccd74, count=24)
        return m.rf(model+0xa4), m.rf(model+0xa8)

    def reset(w, h):
        m.w(player, bytes(0x5300))
        m.wq(player, board)
        m.wq(player+0x10, pool)
        m.w(player+0x18, bytes([count]))
        m.wq(player+0x58, board)
        m.wq(board, cells)
        m.w(board+8, bytes([w, h, count]))
        m.wq(board+0x10, slots)
        m.w(cells, bytes([0x80]))  # cursor/highlight flag survives sorting

    def add(i, item_id, rotation, origin_x, origin_y, shape=None):
        p, item = pool+i*0x40, records+i*14
        m.w(p, b'\x01')
        m.wq(p+8, shapes[item_id] if shape is None else shape)
        m.wq(p+0x30, item)
        m.w(item, struct.pack('<HHBBHH4B', item_id, 10+i, 1, 0, 0x7432, 0xbadc, 0, 0, rotation, 1))
        call(MAIN+0x353ae0, p, rotation)
        m.wf(p+0x1c, origin_x+m.rf(p+0x14))
        m.wf(p+0x20, origin_y+m.rf(p+0x18))
        assert call(MAIN+0x354930, board, p) == 1, ('native putPiece', i, item_id)

    def immutable():
        return bytes(u.mem_read(records, count*14)), bytes(u.mem_read(slots, count*8))

    def snapshot():
        return bytes(u.mem_read(player, 0x5300))

    for w, h in ((10, 6), (11, 7), (12, 8), (15, 8)):
        reset(w, h)
        add(0, 35, 1, 7, 1)      # rotated handgun
        add(2, 12, 0, 2, 0)      # Assignment Ada sample blocks first row
        add(5, 4, 0, 8, 5)       # ammunition, two separate stacks
        add(7, 4, 2, 5, 4)
        add(9, 1, 0, 0, 4)       # grenade
        call(MAIN+0x355d50, player)
        originals, order = immutable()
        sample = bytes(u.mem_read(pool+2*0x40, 0x40))
        before_draw = render_xy(pool)
        assert call(sort, player, board, MAIN) == 1
        assert immutable() == (originals, order)
        assert bytes(u.mem_read(pool+2*0x40, 0x40)) == sample
        assert call(MAIN+0x3553f0, board, 0, 0) == pool
        assert call(MAIN+0x3553f0, board, 2, 1) == pool+2*0x40
        assert u.mem_read(cells, 1)[0] == 0x81
        assert render_xy(pool) == ((m.rf(pool+0x1c)+.5)*m.rf(grid),
                                   -(m.rf(pool+0x20)+.5)*m.rf(grid)) != before_draw
        full_result = snapshot()
        assert call(sort, player, board, MAIN) == 0 and snapshot() == full_result
        call(MAIN+0x355d50, player)
        saved, current_order = immutable()
        assert current_order == order and saved != originals
        assert all(x == y for i, (x, y) in enumerate(zip(saved, originals)) if i % 14 not in (10, 11))
    # All rotations, including mirrored states 4..7, support the same translation.
    for angle in range(8):
        reset(10, 6)
        add(0, 35, angle, 5, 3)
        assert call(sort, player, board, MAIN) == 1
        assert u.mem_read(pool+0x28, 1)[0] == angle
        assert call(MAIN+0x3553f0, board, 0, 0) == pool
    # Cutout footprint with a fixed mission item tucked into the hollow part.
    # The game's current built-in masks happen to be rectangular; the native
    # routine also accepts the sparse 3x2 mask below, as used by item mods.
    reset(10, 6)
    shape = P + 0xb100
    m.w(shape, bytes([3,2,0,0]) + struct.pack('<ff',1,.5) + b'111100')
    add(0, 35, 0, 5, 3, shape)
    add(1, 12, 0, 1, 1)
    assert call(sort, player, board, MAIN) == 1
    assert call(MAIN+0x3553f0, board, 1, 1) == pool+0x40
    assert call(MAIN+0x3553f0, board, 0, 1) == pool
    # Stale occupancy, overlapping native slots, active modal pieces and
    # temporary boards must all leave the entire original player state intact.
    for field, value in ((player+0x20, pool), (player+0x28, pool),
                         (player+0x58, board+0x80), (slots+8, pool)):
        reset(10, 6)
        add(0, 35, 0, 5, 3)
        m.wq(field, value)
        before = snapshot()
        assert call(sort, player, board, MAIN) == 0 and snapshot() == before
    for invalid in (0x01, 0x02):
        reset(10, 6)
        add(0, 35, 0, 5, 3)
        m.w(cells, bytes([invalid]))
        before = snapshot()
        assert call(sort, player, board, MAIN) == 0 and snapshot() == before
    # A discrepancy even at the last shadow cell must abort without mutation.
    reset(10, 6)
    add(0, 35, 0, 5, 3)
    def reject_last(uc, *_):
        if (uc.reg_read(UC_ARM64_REG_X0) != board and uc.reg_read(UC_ARM64_REG_X1) == 9
                and uc.reg_read(UC_ARM64_REG_X2) == 5):
            uc.reg_write(UC_ARM64_REG_X0, pool)
            uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))
    hook = u.hook_add(UC_HOOK_CODE, reject_last, begin=MAIN+0x3553f0, end=MAIN+0x3553f0)
    before = snapshot()
    assert call(sort, player, board, MAIN) == 0 and snapshot() == before
    u.hook_del(hook)
    reset(10, 6)
    # The seven items fit in the starting arrangement, but their area-ordered
    # first-fit placements leave no gap for the last long piece.
    for i, (item_id, x, y) in enumerate(((52,3,2), (66,6,5), (8,3,1), (46,0,0),
                                          (149,1,2), (149,2,1), (8,2,5))):
        add(i, item_id, 0, x, y)
    data = immutable()
    assert call(sort, player, board, MAIN) == 1 and immutable() == data
    assert call(sort, player, board, MAIN) == 0
    assert sum(v & 1 for v in u.mem_read(cells, 60)) == 41
    reset(10, 6)
    for i in range(6):
        add(i, 45, 0, (1-i%2)*5, 4-2*(i//2))
    data = immutable()
    assert call(sort, player, board, MAIN) == 1 and immutable() == data
    assert all(v & 1 for v in u.mem_read(cells, 60))
    assert call(MAIN+0x3553f0, board, 0, 0) == pool
    if capture:
        reset(10, 6)
        captured = json.loads(capture.read_text(encoding='utf-8'))
        for i, record in enumerate(captured['candidates'][0]['records']):
            if not (record['be_flag'] & 1 and record['onboard'] and record['chr'] == 0):
                continue
            raw = bytes.fromhex(record['raw'])
            p = pool+i*0x40
            m.w(p, b'\x01')
            m.wq(p+8, shapes[record['id']])
            m.wq(p+0x30, records+i*14)
            m.w(records+i*14, raw)
            call(MAIN+0x353ae0, p, record['orientation'])
            x, y = struct.unpack_from('<bb', raw, 10)
            m.wf(p+0x1c, x*0.5)
            m.wf(p+0x20, y*0.5)
            assert call(MAIN+0x354930, board, p) == 1
        data = immutable()
        assert call(sort, player, board, MAIN) == 1 and immutable() == data
        assert call(sort, player, board, MAIN) == 0
        print('PASS captured Eden cItem records through native case open, reposition and reselection')
    print('PASS native case placement, all four sizes, eight orientations, sparse item, pinned sample, '
          'duplicate stacks, metadata, idempotence, save, model draw XY, cursor, six guards, '
          'late rollback, blocked repack and full case')


if __name__ == '__main__':
    main(*map(Path, sys.argv[1:]))
