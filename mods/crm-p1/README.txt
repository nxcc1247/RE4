RE4 CRM-P1：相机方向移动原型
适用：Switch RE4 1.0.2，Title ID 010099A00BC1E000
Build ID：82C2A04A21D3E0B850F273D4149C9003

当前状态
已完成统一补丁、离线 CPU 验证、安装器及故障恢复测试；尚未实机验证。
本包不是 C1/C2/C3 方向反转诊断补丁。不要把“离线通过”当成实机成功。

本次一次装齐的内容
- 左摇杆按相机方向选择移动方向，人物平滑转向；八方向均可输入。
- 方向差很大时先转身，再开始向前走，避免背向目标时先走错方向。
- 人物转向时保持相机的水平朝向；右摇杆水平输入用于转动相机。
- 右摇杆垂直操作和举枪时的操作沿用原版；跑步键保持原来的含义。
- 对已识别的菜单、举枪、脚本、非普通移动状态退出改写。
- 摇杆死区、有限转向速度、异常浮点数检查、玩家切换和相机初始化重捕获。
- 未持续收到正常输入时，相机保持功能自动退出。

体感暂时停用
本版借用原体感补丁使用的代码和状态空间，两者不能同时启用。
安装器会回读并记录原补丁，停用已识别的 C1/C2/C3 和体感后再启用 CRM-P1。
回滚会停用 CRM-P1，恢复本次安装前有效的体感；C1/C2/C3 保持停用。
原 romfs、存档及其他游戏文件不修改。文件只新建或改名，不删除。

安装（由 Codex / Little Code Sauce 执行）
1. 用户完全退出旧 RE4 进程，打开 DBI → Run MTP responder，连接电脑。
2. 保持本包三个根文件（IPS、manifest.json、manage-crm.ps1）在同一目录。
3. 在 PowerShell 执行：
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\RE4\mods\crm-p1\manage-crm.ps1" -Action Install
4. 只有输出 Installed and readback verified 或匹配记录的 Already installed 才可进入游戏。
5. 退出 DBI，再启动 RE4。按 TEST-CHECKLIST.txt 一项一项测试。

状态查询（只回读）
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\RE4\mods\crm-p1\manage-crm.ps1" -Action Status

回滚
先完全退出 RE4，重新进入 DBI/MTP，执行：
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\RE4\mods\crm-p1\manage-crm.ps1" -Action Rollback
必须看到 Baseline restored and read back，再退出 DBI、重启 RE4。
不要自行覆盖安装记录；默认保存于 D:\RE4\work\codex\crm-batch\deployments。
若安装中断，再执行 Rollback；未恢复的事务会阻止新安装覆盖恢复记录。
若出现 Recovery also failed，不启动游戏，由 Codex/Little Code Sauce 按 receipt 排查。

包的验证
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\RE4\mods\crm-p1\manage-crm.ps1" -ValidateOnly
此命令检查本地补丁身份，不连接或修改主机。
完整哈希、钩子及内存区间见 manifest.json；离线证据见 evidence 目录。
source 目录含实现和测试，不含游戏镜像、密钥或存档；重建需要本机原有 RE4 分析环境。

尚需实机回答的问题
- 原版相机的更新时序、碰撞和贴墙处理是否与固定水平朝向兼容。
- 所有菜单、过场、区域切换和人物状态是否都正确退出、恢复。
- 实际左右方向、右摇杆转速、人物转身速度及手感是否合适。
- 首版不承诺所有游戏模式、角色和关卡已兼容。

参考
Atmosphere 文件名匹配、IPS32 读取和偏移处理：
https://github.com/Atmosphere-NX/Atmosphere/blob/master/libraries/libstratosphere/source/patcher/patcher_api.cpp

