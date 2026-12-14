# 生化危机4 原版：现代操作 MOD

**RE4 Modern Controls v1.0 正式版** · Switch 原版 1.0.2 · 2026-11-08

为原版加入全向移动、自由视角、移动瞄准射击和移动换弹，优化右肩取景、贴墙镜头及动作衔接。功能说明与视频简介见 [RELEASE-NOTES.txt](RELEASE-NOTES.txt)。

发布包为 `RE4-Modern-Controls-v1.0.zip`。已安装 P4R18 V6 的用户无需重新安装：v1.0 是同一套游戏载荷的正式名称，内部构建编号保留用于追溯。发布元数据统一维护在 `release-info.json`。

本版已完成本轮模拟器回归，并已安装到 Switch、回读校验通过。实际覆盖范围及限制见 [VALIDATION.md](VALIDATION.md)，安装和回退见 [INSTALL-P4R18.txt](INSTALL-P4R18.txt)（发布包中名为 `INSTALL.txt`），迭代过程见 [P4R18-STATUS.md](P4R18-STATUS.md)。

当前版本固定右肩，关闭体感瞄准。右侧空间不足时先压缩横向偏移；极近后墙采用随俯仰变化的紧凑右肩机位，斜墙限制时沿该方向收近。收枪后的近墙保护防止镜头被挤进人物，并保持向前的注视点。

使用 `python tools/build_right.py <D盘输出目录>` 构建正式包；加 `--telemetry` 构建模拟器诊断包。需要 Zig、Python 的 lz4/capstone/unicorn，以及 `CRM_NSO_DIR` 指向本人导出的 1.0.2 ExeFS。缓存和临时目录请放 D 盘。

完成实际验证后使用 `python tools/package_right.py <构建目录> <新的D盘交付目录>` 打包；脚本校验载荷哈希、两个平台目录及 ZIP 内容，不打包游戏或模拟器凭据。

下方为导入的 P4R17 历史说明；其中左肩和体感版不属于当前版本。历史 `release/` 目录保留用于回退。

---

生化危机 4（Switch，TID 010099A00BC1E000，必须是 1.0.2 更新）的镜头改进。在 DS4（P4R1 + DS 系列 + P4R2 改动）的基础上，新增代码模块 `subsdk1`，做了以下改动：

- 人物右侧贴墙时换成左肩视角，跟随和开镜都是；离墙后换回。
- 开镜画面看向枪口的瞄准点；开镜和关镜有平滑过渡。
- 游戏内部的相机保持原生，只替换显示出来的画面，所以 P4R1 的瞄准和关镜逻辑不受影响。
- 修复：开镜瞬间如果还在拨右摇杆，身体会多转 40~60°，导致镜头和枪口错开。

## 包

| 目录 | 说明 |
|---|---|
| `release/RE4-CRM-P4R17-NoGyro` | 推荐。关掉体感瞄准（体感开镜有已知跳变，见交接文档） |
| `release/RE4-CRM-P4R17` | 保留 P4R1/DS4 的体感瞄准 |
| `p4r17-test/out`、`p4r17-test/nogyro` | 调试版，带逐帧日志（svcOutputDebugString），只用于 Eden，不要装到真机 |

每个 release 包都有两种目录：`atmosphere/` 给大气层真机用，`eden/` 给 Eden 模拟器用。

## 安装

先移除其他 RE4 的 exefs 补丁和模组。改文件夹名不算禁用。

- **大气层**：把包里的 `atmosphere` 文件夹合并到 SD 卡根目录。
  - 4 个 `.ips` 放在 `atmosphere/exefs_patches/<包名>/`。
  - `subsdk1` 放在 `atmosphere/contents/010099A00BC1E000/exefs/`。
- **Eden**：把包里 `eden/<包名>` 整个文件夹放到 `<Eden user>/load/010099A00BC1E000/` 下。

## 状态

- 只在 PC 的 Eden 0.2.1 上验证过，没上过真机。
- 模块按 Eden 实测的加载位置工作（main + 0x23B8000）；位置不对时，主程序会退回原生行为，不会进入模块。
- release 版就是调试版去掉日志输出后的同一份代码，但 release 版本身没在 Eden 里跑过。

开发、构建、测试方法和已查清的游戏机制，见 [docs/HANDOFF.md](docs/HANDOFF.md)。
