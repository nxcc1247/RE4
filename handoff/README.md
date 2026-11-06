# RE4 Switch P4R1 开发交接包

**这份工程可以在没有 RE4 游戏本体的电脑上修改源码、生成四个 IPS 和 SD 安装 ZIP。** 它以 Switch 版 1.0.2 的已安装版本 RE4-CRM-P4R1 为基线，面向 Leon。游戏 ID 为 `010099A00BC1E000`。

## 第一次打开

Windows 64 位安装 Python 3.12 后，解压到普通文件夹，双击根目录的 **`START-WINDOWS.cmd`**。它会校验交接包、用随包的三个 wheel 在本地创建 Python 环境、重建基线，再执行一项摇杆测试。成功时，`build/baseline/` 内有四个补丁和可解压到 SD 卡根目录的 ZIP。重复启动会用新的输出目录。

原版游戏、NSP、NSO、密钥、模型和 SD 卡备份均留在原机。Windows 构建从本地 wheel 安装依赖，基线构建和摇杆测试可全程断网。工程可以放在任意盘符。

## 让下一个 agent 从哪里改

1. **先读 `handoff/开发地图.md`。** 它列出了镜头、拔刀、体感、移动、按键和换弹各自对应的源文件。
2. 推荐新建 `edits/`，从 `work/codex/crm-p4-r1/` 复制要改的 `.S` 到里面，保留原名，然后编辑。已有文件可替换，新 `.S` 文件可作为 main 的代码片段参与链接。
3. 在工程根目录运行下面两条命令。每个 `--output` 指向一个新目录。

```powershell
.\.handoff-venv\Scripts\python.exe handoff/offline_build.py --overlay edits --output build/change-01
.\.handoff-venv\Scripts\python.exe handoff/test_stick.py --candidate build/change-01
```

`build/change-01/RE4-CRM-P4R1-candidate-SD.zip` 是新候选包。`build-report.json` 记录改动过的源码、空间用量以及每个 IPS 是否和实装版相同。`main-symbols.json` 给出这次重新布局后的标签地址。

也可以直接编辑 `work/codex/crm-p4-r1/changes/`。根目录展开的 `.S` 亦可修改。如果同一源文件的两份副本都改了，构建器会要求先解决冲突。`--overlay` 明确覆盖同名文件，便于保留原版对照。

## 手动重建基线

Windows 的 `START-WINDOWS.cmd` 已经包含以下校验。使用其他已安装依赖的环境时，在工程根目录执行：

```sh
python handoff/verify_handoff.py
python handoff/offline_build.py --expect-baseline --output build/reproduced
python handoff/test_stick.py --candidate build/reproduced
```

`--expect-baseline` 对四个 IPS 分别做逐字节比较。`test_stick.py` 直接执行生成的 main IPS 里的 ARM64 摇杆函数，检查两个加载地址下的 3,360 个数值用例和 180 个寄存器／调用约定用例。只要改动不涉及摇杆曲线，这项测试可以继续作为回归。Linux/macOS 可按本机平台安装 `handoff/requirements.txt` 中的三个版本；此次实际验证使用 Windows x64、Python 3.12。

## 工程内容与验证边界

| 位置 | 用途 |
| --- | --- |
| `work/codex/crm-p4-r1/` | P4R1 完整汇编、构建器、测试驱动和实际报告。 |
| `mods/crm-p4-r1/` | 已发布的四件 IPS、冻结索引、源代码快照及证据。 |
| `mods/` 与 `work/codex/crm-p3*/` | 从前代继承的版本、R9 对照、相机与武器测试夹具。 |
| `handoff/RE4-CRM-P4R1-SD.zip` | 已安装版本，可用于分发或恢复基线。 |
| `handoff/context.json`、`status.json`、`validation.json` | 可用挂点、版本和实装状态、无游戏构建验收。 |
| `COLLAB.md`、`VERSIONING.md` | 项目历史和实机反馈；早期路线记录按日期阅读。 |

构建器使用已核验的原始指令、四块代码区和可用填充位置，可以复现完整补丁或编译自己的改动。**需要观察整段原版游戏流程、碰撞、动作或真实体感时，仍需带游戏的验证环境或 Switch。** 随包的 33 项整包报告及 14 项安装／回滚模拟记录属于原发布版本；新候选应按改动重新验收。新增原版挂点或扩大可写内存前，需要单独补充该版本的原始字节和状态取证。

P4R1 在 2026-11-07 已安装到 Switch，四件独立回读一致。游戏内的小刀、体感和交互手感还在等用户复测。Ada 按用户安排延期。
