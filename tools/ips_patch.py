#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
IPS / IPS32 补丁生成与应用工具（Switch exefs 补丁用）

用途：
  1. 从「原版 main」和「改过的 main」自动生成 .ips
  2. 把 .ips 应用到 main 上并校验
  3. 解析已有 .ips，列出每条记录（用于研究别人 mod 的补丁点）

Atmosphere 规则：
  atmosphere/contents/<TITLE_ID>/exefs/<BUILD_ID>.ips
  BUILD_ID 是 main NSO 的 build-id（取 NSO header 偏移 0x40 起 0x20 字节，大写十六进制）

用法：
  python ips_patch.py list    <a.ips>
  python ips_patch.py make    <orig.bin> <mod.bin> <out.ips> [--ips32]
  python ips_patch.py apply   <orig.bin> <patch.ips> <out.bin>
"""
import sys
import os
import struct

IPS_MAGIC = b"PATCH"
IPS32_MAGIC = b"IPS32"
EOF_MAGIC = b"EOF"
EEOF_MAGIC = b"EEOF"      # IPS32 的终止符是 4 字节 EEOF，不是 3 字节 EOF


# ---------------- 读取 ----------------

def parse_ips(data: bytes):
    """返回 (版本, [(offset, payload), ...])"""
    if data.startswith(IPS32_MAGIC):
        magic, width, term = IPS32_MAGIC, 4, EEOF_MAGIC
    elif data.startswith(IPS_MAGIC):
        magic, width, term = IPS_MAGIC, 3, EOF_MAGIC
    else:
        raise ValueError("不是 IPS 文件")

    recs = []
    i = len(magic)
    n = len(data)
    while i < n:
        if data[i:i + len(term)] == term:
            break
        if width == 3:
            off = (data[i] << 16) | (data[i + 1] << 8) | data[i + 2]
            i += 3
        else:
            off = struct.unpack(">I", data[i:i + 4])[0]
            i += 4
        size = (data[i] << 8) | data[i + 1]
        i += 2
        if size == 0:  # RLE
            rle_len = (data[i] << 8) | data[i + 1]
            i += 2
            payload = bytes([data[i]]) * rle_len
            i += 1
        else:
            payload = data[i:i + size]
            i += size
        recs.append((off, payload))
    return magic.decode(), recs


# ---------------- 生成 ----------------

def make_ips(orig: bytes, mod: bytes, ips32=False):
    """对比两份二进制，生成最少记录数的 IPS"""
    if len(orig) != len(mod):
        raise ValueError(
            "两份文件大小不同 (%d vs %d)。补丁只能在等长文件之间做差异，"
            "改长度需要 code cave 方案。" % (len(orig), len(mod))
        )

    recs = []
    i = 0
    n = len(orig)
    while i < n:
        if orig[i] == mod[i]:
            i += 1
            continue
        start = i
        while i < n and orig[i] != mod[i]:
            i += 1
        recs.append((start, mod[start:i]))

    if not recs:
        raise ValueError("两份文件完全一致，无需补丁")

    max_off = max(o for o, _ in recs)
    if max_off > 0xFFFFFF and not ips32:
        raise ValueError("偏移超过 16MB，必须用 IPS32")
    if ips32:
        max_off_ok = max_off <= 0xFFFFFFFF
        if not max_off_ok:
            raise ValueError("偏移超过 32 位")

    out = bytearray(IPS32_MAGIC if ips32 else IPS_MAGIC)
    for off, payload in recs:
        # 单条记录最大 0xFFFF，超长需拆分
        pos = 0
        while pos < len(payload):
            chunk = payload[pos:pos + 0xFFFF]
            o = off + pos
            if ips32:
                out += struct.pack(">I", o)
            else:
                out += bytes([(o >> 16) & 0xFF, (o >> 8) & 0xFF, o & 0xFF])
            out += struct.pack(">H", len(chunk))
            out += chunk
            pos += len(chunk)
    out += EEOF_MAGIC if ips32 else EOF_MAGIC
    return bytes(out), recs


# ---------------- 应用 ----------------

def apply_ips(orig: bytes, ips_data: bytes):
    magic, recs = parse_ips(ips_data)
    buf = bytearray(orig)
    for off, payload in recs:
        if off + len(payload) > len(buf):
            raise ValueError("记录越界: 0x%X+%d > %d" % (off, len(payload), len(buf)))
        buf[off:off + len(payload)] = payload
    return bytes(buf), recs


# ---------------- build-id ----------------

def nso_build_id(path):
    """从 NSO 头取 build-id（偏移 0x40，32 字节）"""
    with open(path, "rb") as f:
        head = f.read(0x80)
    if head[:4] != b"NSO0":
        return None
    return head[0x40:0x60].hex().upper()


def nso_info(path):
    with open(path, "rb") as f:
        head = f.read(0x80)
    if head[:4] != b"NSO0":
        raise ValueError("不是 NSO0")
    flags = struct.unpack("<I", head[0x0C:0x10])[0]
    text_off, text_size = struct.unpack("<II", head[0x10:0x18])
    mod_off, mod_size = struct.unpack("<II", head[0x18:0x20])
    ro_off, ro_size = struct.unpack("<II", head[0x20:0x28])
    bss_size = struct.unpack("<I", head[0x38:0x3C])[0]
    return {
        "flags": "text+mod+ro" if flags & 1 else "text only",
        "text": (text_off, text_size),
        "module": (mod_off, mod_size),
        "rodata": (ro_off, ro_size),
        "bss_size": bss_size,
        "build_id": head[0x40:0x60].hex().upper(),
        "size": os.path.getsize(path),
    }


# ---------------- CLI ----------------

def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 1

    cmd = sys.argv[1]

    if cmd == "list":
        data = open(sys.argv[2], "rb").read()
        magic, recs = parse_ips(data)
        print("格式: %s   记录数: %d   文件大小: %d 字节" % (magic, len(recs), len(data)))
        total = 0
        for idx, (off, payload) in enumerate(recs):
            total += len(payload)
            head = payload[:16].hex().upper()
            print("  [%02d] offset=0x%08X  len=%4d  %s%s"
                  % (idx, off, len(payload), head, "..." if len(payload) > 16 else ""))
        print("合计改写 %d 字节" % total)
        return 0

    if cmd == "make":
        if len(sys.argv) < 5:
            print("用法: make <orig.bin> <mod.bin> <out.ips> [--ips32]")
            return 1
        orig = open(sys.argv[2], "rb").read()
        mod = open(sys.argv[3], "rb").read()
        out_path = sys.argv[4]
        ips32 = "--ips32" in sys.argv
        patch, recs = make_ips(orig, mod, ips32)
        open(out_path, "wb").write(patch)
        print("生成 %s  记录 %d 条  大小 %d 字节  改写 %d 字节"
              % (out_path, len(recs), len(patch), sum(len(p) for _, p in recs)))
        return 0

    if cmd == "apply":
        if len(sys.argv) < 5:
            print("用法: apply <orig.bin> <patch.ips> <out.bin>")
            return 1
        orig = open(sys.argv[2], "rb").read()
        patch = open(sys.argv[3], "rb").read()
        result, recs = apply_ips(orig, patch)
        open(sys.argv[4], "wb").write(result)
        print("已应用 %d 条记录 → %s" % (len(recs), sys.argv[4]))
        return 0

    if cmd == "nso":
        info = nso_info(sys.argv[2])
        for k, v in info.items():
            print("  %-10s %s" % (k, v))
        print()
        print("IPS 文件名应为: %s.ips" % info["build_id"])
        return 0

    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
