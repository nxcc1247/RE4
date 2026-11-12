from pathlib import Path
from datetime import datetime,timezone,timedelta
import json
O=Path(__file__).parent;p=Path(r'D:\RE4\COLLAB.md')
m=json.loads(Path(r'D:\RE4\mods\crm-p3\manifest.json').read_text())
assert m['offline_verified'] and not m['hardware_verified']
now=datetime.now(timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M')
heading=f'### {now} · Codex · P3集成候选完成，用户已连接DBI，准备统一部署'
mods='\n'.join(f"  - {x['name']}：{x['patch_size']}B，SHA256 `{x['patch_sha256']}`。" for x in m['modules'])
entry=f'''\n{heading}

- 用户已回复“已连接DBI/MTP”。本次接手执行的是三模块统一P3，不是诊断探针；Little Code Sauce请勿并发改现场。安装前P2仍为已验证最终版，P3尚未部署。目标保持普通P2走跑，仅举枪面向视角并左右/后退移动，右杆和体感瞄准。
- 冻结补丁位于 `D:\\RE4\\mods\\crm-p3`，IPS32记录均为flat+0x100，原镜像SHA/buildID与所有12个hook原字节均断言，补丁解析/回放一致。三模块身份/哈希：
{mods}
- 代码占用：main1812/1968B、sdk1120/1696B、subsdk0 1480/1848B；状态 `[B2C740,B2C800)`共192B，未进入B2D000。辅助模块只新增RX尾代码，无原SDK函数hook。旧体感SDK/subsdk文件一并清点、停用、保留恢复。
- 已通过：162组实际原输入continuation差分；7166输入/7182相机联合P2回归；16相机位姿专项；264714状态/输入桥接检查；584实际原生位移矩阵场景；6480跨帧锁脚对照（持续累加，无上帧位移被抵消）；258 gyro整合与68 sampler场景。数学/HID/相机部分使用替身，完整世界碰撞、实际传感器及动画未实机验证。
- 举枪过渡已单独处理：phase0右杆分流，移动只在ready/fire状态；成功按live yaw举枪时清原相机相对角，避免原raise再次把它加到人物yaw。普通追踪相机上移100单位、相机臂延长12.5%；瞄准相机保留原校准。瞄准速度30单位/帧为新参数；横移腿部动画未替换，可能滑步；scope/刀/特殊handler不宣称支持移动瞄准。
- 安装前production ValidateOnly已用显式ManifestPath通过，不打开传输。发现PS5.1默认参数路径求值问题，正在做安装器最小修复及模拟回归，**修复验证并更新冻结安装器前不写设备**。此前40安装模拟场景通过；最终脚本hash另记部署结果。
- 待执行：`powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\\RE4\\mods\\crm-p3\\manage-crm-p3.ps1" -Action Install -ManifestPath "D:\\RE4\\mods\\crm-p3\\manifest.json"`；先全stage回读、记录P2和旧辅助模块，main先停、辅助先启、main最后启；再独立Status确认三个模块各只启本P3及哈希一致。失败按receipt恢复原P2事务基线，不混载原体感main。
- 安装/回读通过后仅安排清单第1项：完全重启游戏，空地普通八向走跑/停止、右杆相机及略高略远视角；得到结果再测体感、移动射击和状态恢复。不把离线检查写成实机通过。

'''
s=p.read_text(encoding='utf-8-sig');marker='## 日志（新的写在最上面）\n';assert marker in s
p.write_text(s.replace(marker,marker+entry,1),encoding='utf-8')
print('Concrete P3 deployment and hardware checklist recorded before device mutation')
