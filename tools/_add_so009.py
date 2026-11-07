import json, io, os
p = r"D:\AGENT-MEMORY\requirements.json"
j = json.load(open(p, encoding="utf-8"))
orders = j["standing_orders"]
if not any(o["id"] == "SO-009" for o in orders):
    orders.append({
        "id": "SO-009",
        "priority": 100,
        "rule": "每个操作完成后必须重新自检是否真的完成（回读/哈希/清点），未验证不得报告成功；不多余询问；需要用户配合时直接说清要做什么",
        "verbatim": "以后所有的东西，操作完重新自检一遍是否操作完，多余的话不要询问我，所有权限交给你，需要我的时候请和我说",
        "applies_to": "all"
    })
j["meta"]["last_updated"] = "2026-11-05T16:25:00+08:00"
json.dump(j, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("SO-009 已写入 requirements.json，当前共 %d 条常驻指令" % len(orders))

# 追加到 MEMORY.md 第二节
m = r"D:\AGENT-MEMORY\MEMORY.md"
t = open(m, encoding="utf-8-sig").read()
if "SO-009" not in t:
    anchor = "## 2.4 其他"
    add = ("## 2.4 自检（2026-11-05 新增）\n\n"
           "**每个操作做完必须重新验证一遍是否真的完成**，验证方式因对象而异：\n"
           "- 文件传输 → 回读 + SHA256 比对\n"
           "- 补丁部署 → 列出远端实际内容 + 读回字节数\n"
           "- 命令执行 → 检查退出码与实际产物\n\n"
           "**未验证不得报成功。** 需要 YG 配合时直接说明要做什么，不问多余问题。\n\n"
           "## 2.5 其他")
    t = t.replace(anchor, add, 1)
    open(m, "w", encoding="utf-8-sig").write(t)
    print("MEMORY.md 已追加 2.4 自检")
else:
    print("MEMORY.md 已存在自检条款")