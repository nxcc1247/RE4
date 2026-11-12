# 生化危机4 原版：现代操作 MOD

面向 Nintendo Switch《生化危机 4》原版 **1.0.2** 的补丁开发仓库，Title ID：`010099A00BC1E000`。保存 ARM64 汇编、补丁构建与核验脚本、历次修改记录，以及安装和回退工具。

## 当前版本

- 正式版：**RE4 Modern Controls v1.0**（2026-11-08，内部构建 P4R18 V6，tag `modern-controls-v1.0`）。加入全向移动、自由视角、移动瞄准射击和移动换弹，优化右肩取景、贴墙镜头及动作衔接；关闭体感瞄准。已安装到 Switch，五个载荷回读一致（安装事务 `c26dda00`）。
- 开发中：**v1.1**，进度见 [V1.1 检查点](docs/V1.1-CHECKPOINT.md)。
- 文档：[正式版说明](work/codex/crm-p4-r18/README.md)、[功能与视频简介](work/codex/crm-p4-r18/RELEASE-NOTES.txt)、[验证范围](work/codex/crm-p4-r18/VALIDATION.md)。模拟器覆盖范围与主机安装校验不等于全部场景的实机体验验证。
- 旧版本名（P3R9、P4R1、DS4、P4R17……）对应什么，见 [版本对照](docs/版本对照.md)。

## 协作开发

`main` 包含 v1.1 开发源码和 P4R1 冻结基线。从 `main` 新建个人分支，再用 Pull Request 提交修改。从 P4R1 开始改时，先看[开发地图](handoff/开发地图.md)和[交接说明](handoff/README.md)。

| 要找的内容 | 位置 |
| --- | --- |
| v1.1 镜头、瞄准和小刀开发 | [work/codex/crm-p4-r18](work/codex/crm-p4-r18) |
| P4R1 汇编、构建和测试 | [work/codex/crm-p4-r1](work/codex/crm-p4-r1) |
| P4R1 冻结索引、四个 IPS 和源码快照 | [mods/crm-p4-r1](mods/crm-p4-r1) |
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

需要全程离线安装依赖时，从 Releases 下载 `RE4-CRM-P4R1-NoGame-DevKit.zip`，解压后运行包内的 `START-WINDOWS.cmd`。

其他版本的脚本里写有原工作机的绝对路径（`D:\RE4` 等），部分构建和原生回放还需要自行取得的游戏文件；换电脑使用前先看该版本的说明和脚本。

## 目录

| 路径 | 内容 |
| --- | --- |
| `work/codex/` | 各版本汇编、Python/PowerShell 工具、离线测试与证据。版本目录之间有构建依赖，不要改名或移动 |
| `work/codex/early-c-series/` | CRM-P1 之前已停用的 C1~C3 实验 |
| `mods/` | 按白名单保存的补丁及清单 |
| `tools/` | 共享的补丁、分析和部署脚本 |
| `handoff/` | 开发交接说明与打包工具 |
| `docs/` | 版本对照、v1.1 检查点；`docs/history/` 是 11-05 环境搭建记录和 DS4 时期的开发入口 |
| `COLLAB.md` | 修改、安装、实机反馈和待办记录 |
| `VERSIONING.md` | 历史版本与验证边界 |

## 上传范围

Git 保留提交历史、工程源码、构建和测试脚本，以及已冻结的补丁和证据。原始交接 ZIP 放在 Releases。`game/`、`pcgame/`、`ref/`、本地密钥、聊天记录和缓存保存在原工作机。

原有历史作者署名保留；新增提交使用 `nxcc1247 <3599729613@qq.com>`。第三方材料及补丁所涉及的权利归相应权利人，本仓库尚未指定统一开源许可证。
