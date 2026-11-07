#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
REA 查询助手：调 rea CLI，解析 JSON，只打印有用字段（避免几十 KB 的 profile 噪音）

用法：
  python rea_q.py fn     <exe> <addr>        # 函数名/入口/大小/伪代码
  python rea_q.py asm    <exe> <addr>        # 汇编
  python rea_q.py xrefs  <exe> <addr>        # 引用
  python rea_q.py calls  <exe> <addr>        # 调用了谁 / 被谁调用
  python rea_q.py str    <exe> <pattern>     # 搜字符串
  python rea_q.py proc   <exe> <pattern>     # 搜函数名
"""
import sys
import json
import subprocess
import os

REA = r"D:\REA\Tools\npm-global\rea.cmd"
ENV = dict(os.environ)
ENV["Path"] = r"D:\REA\Tools\node;D:\REA\Tools\npm-global;" + ENV.get("Path", "")


def call(args, timeout=1800):
    p = subprocess.run([REA] + args + ["--format", "json"],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=ENV, timeout=timeout, shell=True)
    out = (p.stdout or "") + (p.stderr or "")
    out = out.lstrip("\ufeff").strip()
    # 找到第一个 { 或 [
    i = min([x for x in (out.find("{"), out.find("[")) if x >= 0], default=-1)
    if i < 0:
        return None, out
    try:
        return json.loads(out[i:]), out
    except Exception:
        return None, out


def walk(obj, path=""):
    """遍历所有 (路径, 值)"""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from walk(v, f"{path}.{k}" if path else k)
    elif isinstance(obj, list):
        for idx, v in enumerate(obj):
            yield from walk(v, f"{path}[{idx}]")
    else:
        yield path, obj


def find_text(obj, *needles):
    """收集含关键字的字符串字段"""
    hits = {}
    for path, val in walk(obj):
        if isinstance(val, str) and len(val) > 20:
            lp = path.lower()
            for n in needles:
                if n in lp:
                    hits.setdefault(n, []).append((path, val))
    return hits


def cmd_fn(exe, addr):
    j, raw = call(["decompile", exe, addr])
    if not j:
        print(raw[:800]); return
    # 函数元信息
    for path, val in walk(j):
        lp = path.lower()
        if lp.endswith(".name") and isinstance(val, str) and ("procedure" in lp or "function" in lp):
            print("名称  : %s   (%s)" % (val, path))
        if lp.endswith("entry") and isinstance(val, str) and val.startswith("0x"):
            print("入口  : %s" % val)
        if lp.endswith("size") and isinstance(val, int) and "procedure" in lp:
            print("大小  : %d 字节" % val)
    print()
    hits = find_text(j, "pseudo", "c")
    printed = False
    for path, val in walk(j):
        lp = path.lower()
        if "pseudo" in lp or lp.endswith(".code") or "decompil" in lp:
            if isinstance(val, str) and len(val) > 40:
                print("===== 伪代码 (%s) =====" % path)
                print(val)
                printed = True
                break
    if not printed:
        print("（没找到伪代码字段，可打印的候选字段：）")
        for path, val in walk(j):
            if isinstance(val, str) and len(val) > 100:
                print("  - %s (%d 字符)" % (path, len(val)))


def cmd_asm(exe, addr):
    j, raw = call(["decompile", exe, addr, "--mode", "assembly"])
    if not j:
        print(raw[:800]); return
    for path, val in walk(j):
        if isinstance(val, str) and ("asm" in path.lower() or "assembly" in path.lower()) and len(val) > 40:
            print("===== 汇编 (%s) =====" % path)
            print(val)
            return
    for path, val in walk(j):
        if isinstance(val, str) and len(val) > 200:
            print("===== (%s) =====" % path); print(val); return


def cmd_xrefs(exe, addr):
    j, raw = call(["references", exe, addr])
    if not j:
        print(raw[:800]); return
    for path, val in walk(j):
        if isinstance(val, list) and ("reference" in path.lower() or "xref" in path.lower()):
            print("== %s (%d 条) ==" % (path, len(val)))
            for item in val[:40]:
                print("  ", json.dumps(item, ensure_ascii=False)[:200])


def cmd_calls(exe, addr):
    j, raw = call(["calls", exe, addr])
    if not j:
        print(raw[:800]); return
    for path, val in walk(j):
        if isinstance(val, list) and ("call" in path.lower()):
            print("== %s (%d 条) ==" % (path, len(val)))
            for item in val[:40]:
                if isinstance(item, dict):
                    nm = item.get("name") or item.get("label") or ""
                    ad = item.get("address") or item.get("entry") or ""
                    print("   %-40s %s" % (nm, ad))
                else:
                    print("   ", item)


def cmd_str(exe, pattern):
    j, raw = call(["search-strings", exe, pattern])
    if not j:
        print(raw[:800]); return
    for path, val in walk(j):
        if isinstance(val, list) and len(val) > 0 and isinstance(val[0], dict):
            print("== %s (%d 条) ==" % (path, len(val)))
            for item in val[:60]:
                ad = item.get("address") or item.get("entry") or ""
                tx = item.get("value") or item.get("text") or item.get("string") or ""
                print("   %-12s %s" % (ad, tx[:120]))
            return


def cmd_proc(exe, pattern):
    j, raw = call(["search-procedures", exe, pattern])
    if not j:
        print(raw[:800]); return
    for path, val in walk(j):
        if isinstance(val, list) and len(val) > 0 and isinstance(val[0], dict):
            print("== %s (%d 条) ==" % (path, len(val)))
            for item in val[:60]:
                print("   ", json.dumps(item, ensure_ascii=False)[:180])
            return


if __name__ == "__main__":
    if len(sys.argv) < 4:
        print(__doc__); sys.exit(1)
    c, exe, arg = sys.argv[1], sys.argv[2], sys.argv[3]
    {"fn": cmd_fn, "asm": cmd_asm, "xrefs": cmd_xrefs,
     "calls": cmd_calls, "str": cmd_str, "proc": cmd_proc}[c](exe, arg)
