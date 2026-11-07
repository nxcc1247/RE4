#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把平坦镜像（Switch NSO 解压结果）包成一个最小 ARM64 PE64，
目的是让只认 PE 的 Windows Ghidra（REA 的 ghidra provider）能够加载。

映射关系：
    镜像偏移 0x0  对应 PE 的 RVA 0x1000
    → Ghidra 里看到的地址 = 镜像偏移 + 0x1000
    → 反过来：镜像偏移 = Ghidra 地址 - 0x1000

用途：
    python flat2pe.py main_102_flat.bin main_102.exe

之后：
    rea analyze main_102.exe --format json
"""
import sys
import struct

IMAGE_BASE = 0x0            # 让 0x1000 对应 flat offset 0
SECTION_RVA = 0x1000
FILE_ALIGN = 0x200
SECT_ALIGN = 0x1000
MACHINE_AARCH64 = 0xAA64
SUBSYSTEM_WINDOWS_CUI = 3


def align(v, a):
    return (v + a - 1) // a * a


def build_pe(img: bytes) -> bytes:
    size_of_headers = align(0x40 + 4 + 20 + 0xF0 + 0x28, FILE_ALIGN)  # DOS+PE sig+COFF+OPT+1 sec
    raw_ptr = size_of_headers
    raw_size = align(len(img), FILE_ALIGN)

    # ---- DOS header (0x40)，e_lfanew 指向 0x40，紧跟 PE 签名（无 DOS stub）----
    dos = bytearray(0x40)
    dos[0:2] = b"MZ"
    struct.pack_into("<H", dos, 0x3C, 0x40)          # e_lfanew
    # ---- PE signature ----
    pe_sig = b"PE\x00\x00"

    # ---- COFF header (20) ----
    coff = struct.pack(
        "<HHIIIHH",
        MACHINE_AARCH64,   # Machine
        1,                 # NumberOfSections
        0,                 # TimeDateStamp
        0,                 # PointerToSymbolTable
        0,                 # NumberOfSymbols
        0xF0,              # SizeOfOptionalHeader
        0x0022,            # EXECUTABLE_IMAGE | LARGE_ADDRESS_AWARE
    )

    # ---- Optional header PE32+ (0xF0) ----
    opt = bytearray(0xF0)
    struct.pack_into("<H", opt, 0x00, 0x20B)            # Magic PE32+
    opt[0x02] = 1                                       # MajorLinkerVersion
    struct.pack_into("<I", opt, 0x04, raw_size)         # SizeOfCode
    struct.pack_into("<I", opt, 0x08, 0)                # SizeOfInitializedData
    struct.pack_into("<I", opt, 0x0C, 0)                # SizeOfUninitializedData
    struct.pack_into("<I", opt, 0x10, SECTION_RVA)      # AddressOfEntryPoint
    struct.pack_into("<I", opt, 0x14, SECTION_RVA)      # BaseOfCode
    struct.pack_into("<Q", opt, 0x18, IMAGE_BASE)       # ImageBase
    struct.pack_into("<I", opt, 0x20, SECT_ALIGN)       # SectionAlignment
    struct.pack_into("<I", opt, 0x24, FILE_ALIGN)       # FileAlignment
    struct.pack_into("<H", opt, 0x28, 6)                # MajorOSVersion
    struct.pack_into("<H", opt, 0x2A, 0)                # MinorOSVersion
    struct.pack_into("<H", opt, 0x2C, 0)                # MajorImageVersion
    struct.pack_into("<H", opt, 0x2E, 0)
    struct.pack_into("<H", opt, 0x30, 6)                # MajorSubsystemVersion
    struct.pack_into("<H", opt, 0x32, 0)
    struct.pack_into("<I", opt, 0x34, 0)                # Win32VersionValue
    struct.pack_into("<I", opt, 0x38, align(SECTION_RVA + len(img), SECT_ALIGN))  # SizeOfImage
    struct.pack_into("<I", opt, 0x3C, size_of_headers)  # SizeOfHeaders
    struct.pack_into("<I", opt, 0x40, 0)                # CheckSum
    struct.pack_into("<H", opt, 0x44, SUBSYSTEM_WINDOWS_CUI)
    struct.pack_into("<H", opt, 0x46, 0)                # DllCharacteristics
    struct.pack_into("<Q", opt, 0x48, 0x100000)         # SizeOfStackReserve
    struct.pack_into("<Q", opt, 0x50, 0x1000)           # SizeOfStackCommit
    struct.pack_into("<Q", opt, 0x58, 0x100000)         # SizeOfHeapReserve
    struct.pack_into("<Q", opt, 0x60, 0x1000)           # SizeOfHeapCommit
    struct.pack_into("<I", opt, 0x68, 0)                # LoaderFlags
    struct.pack_into("<I", opt, 0x6C, 16)               # NumberOfRvaAndSizes
    # 16 个 DataDirectory 全 0（0x70..0xF0）

    # ---- Section header (40) ----
    sec = bytearray(0x28)
    sec[0:8] = b".text\x00\x00\x00"
    struct.pack_into("<I", sec, 0x08, len(img))          # VirtualSize
    struct.pack_into("<I", sec, 0x0C, SECTION_RVA)       # VirtualAddress
    struct.pack_into("<I", sec, 0x10, raw_size)          # SizeOfRawData
    struct.pack_into("<I", sec, 0x14, raw_ptr)           # PointerToRawData
    struct.pack_into("<I", sec, 0x18, 0)                 # relocs
    struct.pack_into("<I", sec, 0x1C, 0)                 # lines
    struct.pack_into("<H", sec, 0x20, 0)
    struct.pack_into("<H", sec, 0x22, 0)
    struct.pack_into("<I", sec, 0x24, 0xE0000020)        # CODE|EXECUTE|READ|WRITE

    head = bytes(dos) + pe_sig + coff + bytes(opt) + bytes(sec)
    head = head.ljust(size_of_headers, b"\x00")
    body = img.ljust(raw_size, b"\x00")
    return head + body


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    src, dst = sys.argv[2], sys.argv[3]
    img = open(src, "rb").read()
    pe = build_pe(img)
    open(dst, "wb").write(pe)
    print("输入镜像 : %s  (%d 字节, 0x%X)" % (src, len(img), len(img)))
    print("输出 PE  : %s  (%d 字节)" % (dst, len(pe)))
    print()
    print("地址换算：")
    print("  Ghidra 地址 0x%08X  =  镜像偏移 0x0" % SECTION_RVA)
    print("  Ghidra 地址 0x%08X  =  镜像偏移 0x%X" % (SECTION_RVA + len(img), len(img)))
    print("  镜像偏移 = Ghidra 地址 - 0x%X" % SECTION_RVA)
    print()
    print("段：")
    print("  .text  RVA 0x%X  VirtualSize 0x%X  RawSize 0x%X  RWX" % (SECTION_RVA, len(img), align(len(img), FILE_ALIGN)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
