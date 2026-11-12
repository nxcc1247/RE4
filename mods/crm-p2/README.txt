RE4 CRM-P2：贴墙后前进方向偏移修正版
Switch RE4 1.0.2 / Title ID 010099A00BC1E000
Build ID 82C2A04A21D3E0B850F273D4149C9003

问题与改动
P1的前四项实机测试已通过。第5项用户报告：视角贴墙后冲刺，向前走会向左漂移，举枪后恢复正常。
旧输入代码按保存的相机目标方向移动；实际画面经过碰撞/平滑处理后可能偏离该目标。
离线执行旧hook并人为改变已发布的画面朝向，可复现持续偏移以及举枪重捕获后恢复。
这支持当前修复方向，但不是主机运行时内存测量，不能宣称已证明碰撞的完整原因。

P2仅改变移动方向来源：每次有效左摇杆输入，读取画面相机的Target-Campos水平朝向。
相机控制源码不变，也不把画面偏差写回相机保持目标，避免增加镜头自动校准循环。
四个坐标重复读取并比对；读取中变化则跳过这次移动改写。
有限值和接近零向量检查仍会回退；寄存器、左右方向、菜单/举枪门控及限速保持。
坐标重复读取不能证明游戏发布的原子性；快速相机变化可能仍有一帧延迟。
转身限速允许的短暂斜走与本次修复的持续方向偏移不同。本轮已测试的跑步换向和地形表现正常。

当前状态
2026-11-05离线及本轮实机检查通过，最终已装回同一P2并独立回读确认。
用户确认：贴墙冲刺持续左漂消失；普通移动/镜头/举枪/物品栏返回正常；跑步、地形、近墙相机正常；互动、切场景、读档、受击/过场后恢复正常。
回滚已实机确认原版移动、左右转向和体感恢复；之后已重新安装P2作为最终使用状态。
以上结论限本次用户测试的场景与配置，不代表所有关卡、角色、游戏模式全覆盖。
必须先停用P1；P1/P2/体感不能同时启用。原P1文件、安装记录及回滚脚本保留。
当前启用P2时体感停用；本版未实现P2与体感同时启用。

当前电脑与主机已安装完成，不必重新执行安装。
以后重新安装或查询，先完全退出RE4并连接DBI/MTP，使用P2的Install或Status命令。

仅从活动P1升级时的历史操作（当前P2已经活动时不需要执行旧P1回滚）
用户完全退出RE4，打开DBI → Run MTP responder，连接电脑。
先校验P2本地身份：
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\RE4\mods\crm-p2\manage-crm.ps1" -ValidateOnly
回滚P1并回读，须成功后才执行下一条：
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\RE4\mods\crm-p1\manage-crm.ps1" -Action Rollback
安装P2（自动停用刚恢复的体感，保持C1/C2/C3停用）：
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\RE4\mods\crm-p2\manage-crm.ps1" -Action Install
最后查询并确认目标模块只有CRM-P2活动：
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\RE4\mods\crm-p2\manage-crm.ps1" -Action Status
任一步报错先处理其记录，不越过失败继续执行。安装失败会尝试恢复原版+体感基线。

P2回滚
完全退出RE4，连接DBI/MTP：
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\RE4\mods\crm-p2\manage-crm.ps1" -Action Rollback
恢复体感及原版移动；P1/C1/C2/C3保持停用。
P2记录在D:\RE4\work\codex\crm-p2\deployments，P1旧记录不覆盖。

本轮验证结果
完整结果见VERIFICATION.txt及evidence/hardware-test-progress.json。
最终部署记录：D:\RE4\work\codex\crm-p2\deployments\20261105-201348-68b78aaa\receipt.json。
最后一次安装与功能实测使用完全相同的IPS哈希，未再次改变补丁代码。
现在退出DBI并启动RE4即可使用，无需重做本轮清单。

证据与限制
manifest.json记录补丁哈希、源码身份及区间；evidence记录离线测试和旧/新版对照。
source目录不含游戏镜像、密钥或存档。真实碰撞、调度、所有角色/场景兼容尚非离线测试能确认。
