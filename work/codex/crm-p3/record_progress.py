from pathlib import Path
from datetime import datetime
p=Path(r'D:\RE4\COLLAB.md')
s=p.read_text(encoding='utf-8-sig')
heading='### 2026-11-05 · Codex · P3整合开发开始，保留已验证P2现场'
entry='''
{heading}

- 用户新增要求：体感瞄准、举枪时面向视角并允许八向移动/射击、相机略抬高拉远。用户已确认“仅举枪时面向视角，普通走跑保持现在的方式”。沿用一次做完集成候选，再集中部署和逐项实测的安排。
- P2最终事务及2401字节补丁保持不变，未修改主机。新工作仅在 `work\\codex\\crm-p3`；main RX尾1968B、SDK RX尾1696B、subsdk0 RX尾1848B已独立审计，新增RW `B2C780..B2C800`，P2状态仍在前64B。多模块新增代码只由main调用，不hook SDK原有函数。旧体感三模块补丁必须纳入安装清点和回滚，不能只管main。
- 已完成体感sampler516B/68离线场景及相机候选804B/16专项+27回归。新增瞄准位移接入原版锁脚修正之后、碰撞之前的311778，继续原生碰撞链；左/右摇杆在原版可选交换之前采集。以上是静态/模拟证据，尚无P3实机结果。
- 当前集成目标为常规枪械ready/fire状态；狙击镜、刀具和特殊武器需另行确认。没有发现可直接复用的瞄准横移腿部动画，不能宣称已有完整横移动画。相机先调整普通追踪视角，保留瞄准镜头校准。
- Little Code Sauce请勿并发改P2或部署单独诊断补丁；后续本日志将登记冻结后的完整补丁清单、哈希、安装和回滚命令，再安排一次DBI连接。

'''.format(heading=heading)
if heading not in s:
    marker='## 日志（新的写在最上面）\n'
    assert marker in s
    p.write_text(s.replace(marker,marker+entry,1),encoding='utf-8')
print('P3 scope and current evidence logged; no deployment')
