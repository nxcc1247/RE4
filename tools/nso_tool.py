#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
NSO0 解压 / 分析工具（按 nx2elf 的真实头布局实现）

真实 NSO 头（来自 shuffle2/nx2elf 源码）：
  struct SegmentHeader { u32 file_offset; u32 mem_offset; u32 mem_size; u32 bss_align; }
  struct NsoHeader {
      u8   magic[4];              // 0x00 "NSO0"
      u32  field_4;               // 0x04
      u32  field_8;               // 0x08
      u32  flags;                 // 0x0C
      SegmentHeader seg[3];       // 0x10 text / 0x20 ro / 0x30 data
      u8   gnu_build_id[32];      // 0x40
      u32  segment_file_sizes[3]; // 0x60 压缩后大小
      ...
  }
  file_offset 的 bit0 可能表示「压缩」。

解压：LZ4_decompress_safe(src, dst, src_len=segment_file_sizes[i], dst_len=mem_size)

用法：
  python nso_tool.py info   main
  python nso_tool.py unpack main flat.bin
  python nso_tool.py elf    main out.elf        # 生成可被 Ghidra/IDA 直接打开的 ELF
"""
import sys
import os
import struct

HEADER_SIZE = 0x100
MAGIC = b"NSO0"


def u32(d, off):
    return struct.unpack("<I", d[off:off + 4])[0]


def parse(d):
    if d[:4] != MAGIC:
        raise ValueError("不是 NSO0")
    segs = []
    for i, name in enumerate(("text", "rodata", "data")):
        base = 0x10 + i * 16
        segs.append({
            "name": name,
            "file_offset": u32(d, base),
            "mem_offset": u32(d, base + 4),
            "mem_size": u32(d, base + 8),
            "bss_align": u32(d, base + 12),
        })
    h = {
        "flags": u32(d, 0x0C),
        "build_id": d[0x40:0x60].hex().upper(),
        "file_size": len(d),
        "segments": segs,
        "file_sizes": [u32(d, 0x60 + i * 4) for i in range(3)],
    }
    # 若 segment_file_sizes 不可信，用下一段 file_offset 反推
    # 注意：file_offset 是「原样使用」的（实测 text = 0x101，从 0x101 开始才能解压成功），
    # bit0 只是压缩标记，不是需要掩掉的位。
    for i, s in enumerate(segs):
        fo = s["file_offset"]
        nxt = segs[i + 1]["file_offset"] if i + 1 < len(segs) else len(d)
        guess = nxt - fo
        fs = h["file_sizes"][i]
        s["compressed"] = fs != s["mem_size"]
        s["src_offset"] = fo
        s["src_size"] = fs if 0 < fs <= guess else guess
        if s["src_size"] <= 0:
            s["src_size"] = guess
    return h


def unpack(d):
    h = parse(d)
    total = max(s["mem_offset"] + s["mem_size"] for s in h["segments"])
    img = bytearray(total)
    report = []
    for s in h["segments"]:
        src = d[s["src_offset"]:s["src_offset"] + s["src_size"]]
        dst_len = s["mem_size"]
        if s["src_size"] == dst_len and dst_len > 0 and src[:4] != b"\x00\x00\x00\x00":
            data = src  # 未压缩
            how = "原样"
        else:
            try:
                import lz4.block
                data = lz4.block.decompress(src, uncompressed_size=dst_len)
                how = "LZ4"
            except Exception as ex:
                data = src
                how = "LZ4失败(%s)" % str(ex)[:30]
        img[s["mem_offset"]:s["mem_offset"] + len(data)] = data
        report.append((s["name"], s["src_offset"], s["src_size"], s["mem_offset"], len(data), how))
    return h, bytes(img), report


def write_elf(img, build_id, path, etype=2):
    """把平坦镜像包成最小 AArch64 ELF（Ghidra/IDA 可直接加载）"""
    text_base = 0
    ehsize, phentsize = 0x40, 0x38
    phoff = ehsize
    nph = 1
    off_data = 0x1000
    entry = 0

    ident = bytearray(16)
    ident[0:4] = b"\x7fELF"
    ident[4] = 2      # 64-bit
    ident[5] = 1      # little endian
    ident[6] = 1      # version
    ident[7] = 0      # System V

    ehdr = bytes(ident)
    ehdr += struct.pack("<HHI", etype, 183, 1)          # ET_EXEC, EM_AARCH64
    ehdr += struct.pack("<QQQ", entry, phoff, 0)         # entry, phoff, shoff
    ehdr += struct.pack("<IHHHHHH", 0, ehsize, phentsize, nph, 0x40, 0, 0)

    phdr = struct.pack("<IIQQQQQQ",
                       1,          # PT_LOAD
                       0x5,        # R+X（用 R-X 便于反汇编；数据段也在里面）
                       off_data,   # offset
                       text_base,  # vaddr
                       text_base,  # paddr
                       len(img),   # filesz
                       len(img),   # memsz
                       0x1000)     # align

    with open(path, "wb") as f:
        f.write(ehdr)
        f.write(phdr)
        f.write(b"\x00" * (off_data - len(ehdr) - len(phdr)))
        f.write(img)


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    cmd = sys.argv[1]
    path = sys.argv[2]
    d = open(path, "rb").read()

    if cmd == "info":
        h = parse(d)
        print("build-id : %s" % h["build_id"])
        print("flags    : 0x%X" % h["flags"])
        print("file     : 0x%X (%d 字节, %.2f MB)" % (h["file_size"], h["file_size"], h["file_size"] / 1048576))
        print("")
        print("  %-8s %-11s %-11s %-11s %-11s %s" % ("段", "文件偏移", "压缩大小", "内存偏移", "内存大小", "大小声明"))
        for s, fs in zip(h["segments"], h["file_sizes"]):
            print("  %-8s 0x%08X  0x%08X  0x%08X  0x%08X  0x%X"
                  % (s["name"], s["src_offset"], s["src_size"], s["mem_offset"], s["mem_size"], fs))
        return 0

    if cmd == "unpack":
        if len(sys.argv) < 4:
            print("用法: unpack <main> <flat.bin>")
            return 1
        h, img, rep = unpack(d)
        open(sys.argv[3], "wb").write(img)
        print("build-id : %s" % h["build_id"])
        for name, so, ss, mo, dl, how in rep:
            print("  %-8s file 0x%08X +0x%08X -> mem 0x%08X +0x%08X  %s"
                  % (name, so, ss, mo, dl, how))
        print("平坦镜像 : %s  0x%X 字节 (%.2f MB)" % (sys.argv[3], len(img), len(img) / 1048576))
        return 0

    if cmd == "elf":
        if len(sys.argv) < 4:
            print("用法: elf <main> <out.elf>")
            return 1
        h, img, rep = unpack(d)
        write_elf(img, h["build_id"], sys.argv[3])
        print("build-id : %s" % h["build_id"])
        for name, so, ss, mo, dl, how in rep:
            print("  %-8s -> mem 0x%08X +0x%08X  %s" % (name, mo, dl, how))
        print("ELF      : %s  (%.2f MB)" % (sys.argv[3], os.path.getsize(sys.argv[3]) / 1048576))
        return 0

    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
