# 生化危机4 原版：现代操作 MOD

面向 Nintendo Switch《生化危机 4》原版 **1.0.2** 的补丁开发仓库，Title ID：`010099A00BC1E000`。保存 ARM64 汇编、补丁构建与核验脚本、历次修改记录，以及安装和回退工具。

## 当前版本

- 正式版为 **v1.1.1**。包含体感瞄准、标准与现代键位、自动 QTE 和直接拾取。v1.1.1 还修复了村庄灰屏和手枪弹道偏差。详见[正式版说明](work/codex/crm-p4-r18/RELEASE-v1.1.1.md)和[兼容说明](work/codex/crm-p4-r18/COMPATIBILITY-v1.1.1.md)。
- **v1.2 测试版**将现代操作接到正篇里昂、可操作的阿什莉、艾达两个篇章和佣兵五位角色的共用入口。持枪角色共用普通瞄准过渡、上下限位和体感输入，受击后保留视角。人物面对镜头时，推左摇杆就边走边转身，很快朝向镜头看的方向。举刀和换弹时都能左右侧步，上身随脚步转移重心。修复艾达举刀时手臂被拉长的问题。平时跑步和换弹奔跑都能边移动边掉头，按摇杆方向继续跑。艾达的爆炸弩也支持移动装箭。背包可以一键整理，也能登记八件快捷武器。战斗换枪和背包登记都用游戏自带的半透明武器图标，按十字排列，每个方向由内到外两格。体感灵敏度可调十档。包内附有 Switch 和 Eden 两种安装目录。[按键与测试说明](work/codex/crm-p4-r18/RELEASE-v1.2-test.md) · [测试版安装包](https://github.com/nxcc1247/RE4/releases/tag/test-v1.2-knife-strafe-20261126)
- 之前的里昂测试版改善了艾什莉在身后时里昂低头举刀、收刀的镜头，以及受击后立刻走动时镜头停住再追上来的问题。TMP 朝下开第一枪时激光突然下跳、转向连射时子弹偏离激光的问题也已修正。栓动步枪和半自动步枪都支持边走边换弹，现代键位下走动时按 B 即可。测试包也包含先前的自动 QTE 修复。[Switch 测试包与更新说明](https://github.com/nxcc1247/RE4/releases/tag/modern-controls-leon-rifle-camera-20261119)
- 旧版本名（P3R9、P4R1、DS4、P4R17……）对应什么，见 [版本对照](docs/版本对照.md)。

## 协作开发

`main` 包含现代操作的最新源码和 P4R1 冻结基线。已完成的工作按[协作约定](AGENTS.md)合并并推送到 `main`。从 P4R1 开始改时，先看[开发地图](handoff/开发地图.md)和[交接说明](handoff/README.md)。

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

## 许可协议与严禁商用声明

本项目采用**最严格的非商业个人自用许可（保留所有权利 / All Rights Reserved）**，详见仓库根目录 [LICENSE](LICENSE)。

- **本项目不是开源软件**：仅允许个人在自己合法拥有的设备上出于非商业目的免费游玩或学习研究。
- **严禁任何直接或间接商业用途**：禁止出售、倒卖（闲鱼/淘宝/拼多多/海外平台等）、收费下载、付费网盘/付费群/赞赏解锁、打包进收费整合包或预装机/SD 卡、以及有偿代装服务。
- **严禁未经授权的二次分发、搬运、整合与衍生发布**：无论是否收费，未经作者本人事前书面授权，禁止重新上传或打包分发本项目源码、补丁（`.ips`、`subsdk1`）及衍生产物；推荐分享仅允许附带本仓库/作者官方发布链接。
- 原有历史作者署名保留；新增提交使用 `nxcc1247 <3599729613@qq.com>`。原版游戏及第三方材料所涉及的权利归各自权利人所有。
