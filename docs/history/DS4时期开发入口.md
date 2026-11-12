# DS4 时期的开发入口（历史）

本文是 2026-11-07 DeepSeek 接手 DS 系列时写在根 README 里的内容，2026-11-13 整理仓库时原样移到这里。当前版本以根 [README](../../README.md) 和 [版本对照](../版本对照.md) 为准。

## 从哪里开始

1. 阅读 [版本记录](../../VERSIONING.md) 和 [协作日志](../../COLLAB.md)，确认目标版本与已安装版本。
2. 阅读 [DS4 候选说明](../../work/codex/crm-p4-ds4/README.md)，了解行为范围、测试与回退条件。
3. 分析源码时从 `work/codex/ds4-investigation/` 开始；历史修订保存在各自目录中，不能混装。

## 本地开发环境

现有工程使用 Windows、PowerShell 和 Python，原工作路径为 `D:\RE4`。脚本中有本机绝对路径，换电脑后需要按实际环境调整。

不同脚本按需依赖 ARM64 汇编/反汇编和 Unicorn 等工具。P4R1 可以按根 README 的步骤离线重建，部分其他版本的构建与原生回放依赖用户自行取得的游戏文件。先查看目标版本的脚本导入、路径和说明，再配置对应依赖。

只准备 DS4 安装资料、检查本地前提时，可从项目根目录运行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File work/codex/crm-p4-ds4/deploy-ds4.ps1 -Action Prepare
```

`Prepare` 需要原工作机的候选文件和部署记录。不要在陌生设备上直接运行 `Install`；旧版本安装收据也不能代替当前设备状态。

## 验证与设备操作

DS4 已记录 228 项 ABI/范围检查、8 项射击与重入检查以及 6 类安装回退模拟；详见版本 README 与 `acceptance.json`。这些是离线受控验证，不能等同完整游戏或物理手柄验证。

安装前完全退出游戏，核对版本清单、四模块哈希和对应回退文件。设备上仍有上一轮贴墙诊断会话，下一次操作应先按 DS4 README 回收日志并恢复配置，再决定安装。使用当前版本的部署入口，避免直接覆盖其他版本文件。
