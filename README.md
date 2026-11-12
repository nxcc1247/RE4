# 生化危机4 原版：现代操作 MOD

面向 Nintendo Switch《生化危机 4》原版 **1.0.2** 的本地补丁开发仓库，Title ID：`010099A00BC1E000`。保存 ARM64 汇编、补丁构建与核验脚本、历次修改记录，以及安装和回退工具。

## 协作开发

默认分支 `main` 包含 v1.1 开发源码和 P4R1 冻结基线。要从 P4R1 开始，先看[开发地图](handoff/开发地图.md)和[交接说明](handoff/README.md)。从 `main` 新建个人分支，再用 Pull Request 提交修改。

| 要找的内容 | 位置 |
| --- | --- |
| P4R1 汇编、构建和测试 | [work/codex/crm-p4-r1](work/codex/crm-p4-r1) |
| P4R1 冻结索引、四个 IPS 和源码快照 | [mods/crm-p4-r1](mods/crm-p4-r1) |
| v1.1 镜头、瞄准和小刀开发 | [work/codex/crm-p4-r18](work/codex/crm-p4-r18) |
| P4R1 离线 DevKit、完整 DeepSeek 交接包和历史安装 ZIP | [私有仓库 Releases](https://github.com/nxcc1247/RE4/releases/tag/p4r1-handoff) |

在 Windows 上，用 Python 3.12 可以从 Git 克隆直接重建 P4R1。以下命令会安装固定版本的 Python 依赖，再生成并测试四个 IPS。

```powershell
git -c core.longpaths=true clone https://github.com/nxcc1247/RE4.git
cd RE4
git config core.longpaths true
py -3.12 -m venv .handoff-venv
.\.handoff-venv\Scripts\python.exe -m pip install -r handoff/requirements.txt
.\.handoff-venv\Scripts\python.exe -B handoff/offline_build.py --expect-baseline --output build/p4r1-baseline
.\.handoff-venv\Scripts\python.exe -B handoff/test_stick.py --candidate build/p4r1-baseline
```

需要全程离线安装依赖时，从 Releases 下载 `RE4-CRM-P4R1-NoGame-DevKit.zip`，解压后运行包内的 `START-WINDOWS.cmd`。原始 ZIP 保留 Windows wheels 和完整的交接文件索引。

## 当前状态

- 当前正式版本：**RE4 Modern Controls v1.0**（2026-11-08）；内部构建 P4R18 V6，发布标签 `modern-controls-v1.0`。v1.1 仍处于开发阶段。
- 加入全向移动、自由视角、移动瞄准射击和移动换弹，优化右肩取景、贴墙镜头及动作衔接；当前版本关闭体感瞄准。
- 已安装到 Switch，五个载荷回读一致，安装事务 `c26dda00`。正式命名不改变载荷，已装 P4R18 V6 无需重装。
- 当前文档入口：[正式版说明](work/codex/crm-p4-r18/README.md)、[功能与视频简介](work/codex/crm-p4-r18/RELEASE-NOTES.txt)、[验证范围](work/codex/crm-p4-r18/VALIDATION.md)。模拟器覆盖范围与主机安装校验不等同于全部场景的实机体验验证。

下方 DS 系列开发入口和环境说明保留作为历史资料；当前安装与发布以以上正式版文档为准。

## 从哪里开始

1. 阅读 [版本记录](VERSIONING.md) 和 [协作日志](COLLAB.md)，确认目标版本与已安装版本。
2. 阅读 [DS4 候选说明](work/codex/crm-p4-ds4/README.md)，了解行为范围、测试与回退条件。
3. 分析源码时从 `work/codex/ds4-investigation/` 开始；历史修订保存在各自目录中，不能混装。

## 目录

| 路径 | 内容 |
| --- | --- |
| `work/codex/` | 各版本汇编、Python/PowerShell 工具、离线测试与证据 |
| `mods/` | 按现有白名单保存的补丁及清单 |
| `tools/` | 共享的补丁、分析和部署脚本 |
| `handoff/` | 开发交接说明与打包工具 |
| `COLLAB.md` | 修改、安装、实机反馈和待办记录 |
| `VERSIONING.md` | 历史版本与验证边界 |

## 本地开发环境

现有工程使用 Windows、PowerShell 和 Python，原工作路径为 `D:\RE4`。脚本中有本机绝对路径，换电脑后需要按实际环境调整。

不同脚本按需依赖 ARM64 汇编/反汇编和 Unicorn 等工具。P4R1 可以按上面的步骤离线重建，部分其他版本的构建与原生回放依赖用户自行取得的游戏文件。先查看目标版本的脚本导入、路径和说明，再配置对应依赖。

只准备 DS4 安装资料、检查本地前提时，可从项目根目录运行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File work/codex/crm-p4-ds4/deploy-ds4.ps1 -Action Prepare
```

`Prepare` 需要原工作机的候选文件和部署记录。不要在陌生设备上直接运行 `Install`；旧版本安装收据也不能代替当前设备状态。

## 验证与设备操作

DS4 已记录 228 项 ABI/范围检查、8 项射击与重入检查以及 6 类安装回退模拟；详见版本 README 与 `acceptance.json`。这些是离线受控验证，不能等同完整游戏或物理手柄验证。

安装前完全退出游戏，核对版本清单、四模块哈希和对应回退文件。设备上仍有上一轮贴墙诊断会话，下一次操作应先按 DS4 README 回收日志并恢复配置，再决定安装。使用当前版本的部署入口，避免直接覆盖其他版本文件。

## 上传范围

Git 保留现有提交历史、工程源码、构建和测试脚本，以及已冻结的补丁和证据。原始交接 ZIP 放在 Releases。`game/`、`pcgame/`、`ref/`、本地密钥、聊天记录和缓存保存在原工作机。

原有历史作者署名保留；新增提交使用 `nxcc1247 <3599729613@qq.com>`。第三方材料及补丁所涉及的权利归相应权利人，本仓库尚未指定统一开源许可证。
