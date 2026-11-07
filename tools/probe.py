#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ARM64 指令编码器 + 探针补丁生成器

用途：往 Switch 主程序里塞一小段代码，测试某个结构体偏移是不是「玩家朝向」。
每次只改一个偏移，用户实机看现象（Leon 原地打转 = 命中）。

用法：
  python probe.py <offset_hex> <delta>     # 例：python probe.py 0xa4 0.01
"""
import struct
import sys
import os

sys.path.insert(0, r"D:\RE4\tools")
import ips_patch

FLAT = r"D:\RE4\game\main_102_flat.bin"
BUILD_ID = "82C2A04A21D3E0B850F273D4149C9003"
HOOK = 0x313928          # 原指令 mov x0, x19（非 PC 相对）
CAVE = 0x655950
CONST_ADDR = 0x655FC0    # text 尾部填充区的常量槽


# ---------------- 编码器 ----------------

def enc_adrp(pc, target, rd):
    if (target & 0xFFF) or (pc & 0xFFF):
        # 允许非页对齐：按页差值算
        pass
    delta = (target & ~0xFFF) - (pc & ~0xFFF)
    imm = delta >> 12
    assert -(1 << 20) <= imm < (1 << 20), "adrp 范围超了"
    immlo = imm & 3
    immhi = (imm >> 2) & 0x7FFFF
    return 0x90000000 | (immlo << 29) | (immhi << 5) | rd


def enc_ldr_s(pc, rt, rn, offset):
    """ldr s{rt}, [x{rn}, #offset]"""
    assert offset % 4 == 0 and 0 <= offset < 0x4000
    return 0xBD400000 | ((offset // 4) << 10) | (rn << 5) | rt


def enc_str_s(pc, rt, rn, offset):
    """str s{rt}, [x{rn}, #offset]"""
    assert offset % 4 == 0 and 0 <= offset < 0x4000
    return 0xBD000000 | ((offset // 4) << 10) | (rn << 5) | rt


def enc_fadd_s(rd, rn, rm):
    return 0x1E202800 | (rm << 16) | (rn << 5) | rd


def enc_mov_x(rd, rm):
    return 0xAA0003E0 | (rm << 16) | rd


def enc_b(pc, target):
    off = (target - pc) >> 2
    assert -(1 << 25) <= off < (1 << 25)
    return 0x14000000 | (off & 0x03FFFFFF)


# ---------------- 生成 ----------------

def build(offset, delta, out_ips):
    flat = bytearray(open(FLAT, "rb").read())
    orig = struct.unpack("<I", flat[HOOK:HOOK + 4])[0]
    assert orig == 0xAA1303E0, "hook 处指令变了: 0x%08X" % orig
    assert struct.unpack("<I", flat[CAVE:CAVE + 4])[0] == 0, "cave 非空"

    code = []
    pc = CAVE

    # adrp x16, CONST_ADDR 页面
    code.append(enc_adrp(pc, CONST_ADDR, 16)); pc += 4
    # ldr s0, [x16, #(CONST_ADDR & 0xFFF)]
    code.append(enc_ldr_s(pc, 0, 16, CONST_ADDR & 0xFFF)); pc += 4
    # ldr s1, [x19, #offset]
    code.append(enc_ldr_s(pc, 1, 19, offset)); pc += 4
    # fadd s1, s1, s0
    code.append(enc_fadd_s(1, 1, 0)); pc += 4
    # str s1, [x19, #offset]
    code.append(enc_str_s(pc, 1, 19, offset)); pc += 4
    # mov x0, x19（原指令）
    code.append(enc_mov_x(0, 19)); pc += 4
    # b HOOK+4
    code.append(enc_b(pc, HOOK + 4))

    flat[CAVE:CAVE + len(code) * 4] = b"".join(struct.pack("<I", w) for w in code)
    # 常量
    flat[CONST_ADDR:CONST_ADDR + 4] = struct.pack("<f", delta)
    # hook
    flat[HOOK:HOOK + 4] = struct.pack("<I", enc_b(HOOK, CAVE))

    patch, recs = ips_patch.make_ips(open(FLAT, "rb").read(), bytes(flat))
    outdir = os.path.dirname(out_ips)
    if outdir:
        os.makedirs(outdir, exist_ok=True)
    open(out_ips, "wb").write(patch)

    print("探针: [x19+0x%X] += %g  rad/frame" % (offset, delta))
    print("cave: 0x%X  代码 %d 条  常量 @0x%X" % (CAVE, len(code), CONST_ADDR))
    for i, w in enumerate(code):
        print("   0x%X  0x%08X" % (CAVE + i * 4, w))
    print("IPS : %s  (%d 字节, %d 条)" % (out_ips, len(patch), len(recs)))
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    off = int(sys.argv[1], 16) if sys.argv[1].startswith("0x") else int(sys.argv[1], 0)
    if off > 0x4000 - 4:
        off = int(sys.argv[1], 16)
    delta = float(sys.argv[2])
    build(off, delta, r"D:\RE4\mods\probe\atmosphere\contents\010099A00BC1E000\exefs\%s.ips" % BUILD_ID)
