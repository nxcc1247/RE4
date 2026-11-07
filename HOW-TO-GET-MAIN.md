# Switch 版 RE4 mod —— 你要做的操作（逐步）

更新时间：2026-11-05
目标：让我拿到 **1.0.2 版本的 `main`（ARM64 主程序）**

我已经把工具下好了：
```
D:\REA\Tools\switch\nxdumptool.nro                    2.69 MB
D:\REA\Tools\switch\TegraRcmGUI\TegraRcmGUI.exe       8.89 MB（便携版，含驱动）
```

---

## 选一条路走（A 推荐）

| 路线 | 要不要 keys | 工作量 | 说明 |
|---|---|---|---|
| **A. nxdumptool 导 ExeFS 明文** | ❌ 不要 | 5 分钟 | 推荐。直接出 `main` |
| B. Lockpick_RCM 导 prod.keys | ✅ 要 | 5 分钟 | GitHub 上 Lockpick 仓库已被 DMCA 下架，得另找 payload |

**先走 A。** 走不通再来 B。

---

# 路线 A：nxdumptool 直接导明文（推荐）

## A1. 把 nxdumptool 放进 Switch

1. Switch 关机，取出 SD 卡，插到电脑
2. 在 SD 卡根目录建文件夹 `switch`（已有就跳过）
3. 把 `D:\REA\Tools\switch\nxdumptool.nro` 复制到 `SD:\switch\nxdumptool.nro`
4. SD 卡插回 Switch

## A2. 确认游戏已经更新到 1.0.2

**这一步不能跳。** 我要的是 1.0.2 的 `main`。

1. 开机进 Atmosphere（你的破解系统）
2. 安装更新包：`D:\ns安装\re4\upd-v1.0.2\[UPD][010099A00BC1E800][1.0.2][13.2.0].nsp`
   - 用你平时的安装方式（Goldleaf / DBI / Tinfoil / Awoo 都行）
   - 装完在游戏图标上按 + → 确认版本显示 **1.0.2**
3. 如果已经是 1.0.2，跳过

## A3. 运行 nxdumptool 导出

1. 在 Switch 上从相册（Album）进 homebrew menu，运行 **nxdumptool**
2. 选 **Nintendo Switch SD Card**（或 "Dump installed SD card / eMMC content"）
3. 找到 **Resident Evil 4**（Title ID `010099A00BC1E000`）
4. 选 **ExeFS** → 确认导出
   - 输出：`main`、`main.npdm`（明文，不需要 keys）
   - 保存位置一般是你选的目标目录，例如 `SD:\switch\nxdumptool\`
5. （可选）再选 **RomFS** 导出 —— 后面要改 UI/资源才用到，第一次可以先不导
6. 退出 nxdumptool

## A4. 拷回电脑

Switch 关机，取 SD 卡，插电脑，把导出的 `main` 和 `main.npdm` 复制到：

```
D:\RE4\game\main
D:\RE4\game\main.npdm
```

然后告诉我「导好了」。

---

## A3 备选：nxdumptool 界面找不到 ExeFS

nxdumptool 不同版本菜单名略有差异，找这些关键词：

- `ExeFS` / `Program` / `NCA` → 导出程序分区
- 有的版本是：选游戏 → **Browse content** → 选类型为 **Program** 的 NCA → **Extract ExeFS**

只要最后得到 `main` 和 `main.npdm` 两个文件就对了。

---

# 路线 B：导 prod.keys（A 走不通时）

## 问题

GitHub 上 `shchmue/Lockpick_RCM` 已经被 DMCA 下架（API 返回 451）。需要另找 payload。

## B1. 找 Lockpick_RCM 的 payload（`Lockpick_RCM.bin`）

可去的方向：
- 你平时下载 Switch 资源的地方（91wii / 品技 / 各种 payload 包里通常带）
- 关键词：`Lockpick_RCM.bin`、`Lockpick_RCM payload`
- B 站/贴吧教程帖常附网盘链接

## B2. 注入 payload

**方式 1：已经有 Hekate 引导（最常见）**

1. Switch 进 RCM 模式（关机 → 插注入器/短接 → 按住音量+ 再按电源）
2. 注入 Hekate
3. Hekate 菜单 → **Payloads** → 选 `Lockpick_RCM.bin`

**方式 2：用我下好的 TegraRcmGUI**

1. 运行 `D:\REA\Tools\switch\TegraRcmGUI\InstallDriver.exe` 装驱动（一次）
2. 运行 `TegraRcmGUI.exe`
3. Switch 进 RCM 模式，USB 连电脑，软件显示绿色 "RCM OK"
4. 点文件夹图标选 `Lockpick_RCM.bin` → **Inject payload**

## B3. 导出 keys

1. Lockpick 启动后选 **Dump from SysNAND**
2. 导出完成，keys 存到 SD 卡（路径类似 `SD:\switch\prod.keys` 或 `SD:\prod.keys`）
3. 拷到电脑，放到：
```
D:\REA\Tools\switch\prod.keys
```

---

# 验收标准（我会自己验）

## 路线 A 到手后我执行

```
1. ips_patch.py nso D:\RE4\game\main
   → 打印 NSO 头信息 + build-id（决定 IPS 文件名）
2. rea analyze / Ghidra 加载
3. 定位 PadRead、ang_A0.y、相机函数
4. 出 Phase 2 补丁
```

## 路线 B 到手后我执行

```
1. hactool -t nsp -x 解本体 + 更新 → Program NCA
2. hactool --exefsdir 解出 main
3. 后面同上
```

---

# 常见问题

**Q：一定要装 1.0.2 更新吗？**
要。mod 补丁是按 `main` 的 build-id 命名的，1.0.2 的 main 和 1.0.0 不一样，补丁不能混用。

**Q：导出会损坏主机吗？**
不会。nxdumptool 是只读导出，不改主机任何东西。

**Q：能只给我 xci 吗？**
xci 也是加密的，一样要 keys。明文导出最省事。

**Q：RomFS 一定要导吗？**
第一次不用。做移动逻辑只碰程序代码。等要改 UI 文字（比如选项里的新菜单项）才需要。

**Q：SD 卡插电脑我看不到怎么办？**
SD 卡在 Switch 里是 FAT32/exFAT，Windows 直接能读。如果读不到，可能是卡坏了或在 Switch 里没弹干净 —— 重新插一次。

---

# 你给我什么，我做什么（一览）

| 你给 | 我立刻做 |
|---|---|
| `D:\RE4\game\main` + `main.npdm` | 出 build-id → Ghidra 分析 → 定位 hook 点 → 出 IPS |
| `D:\REA\Tools\switch\prod.keys` | 自己解 NSP → 拿到 main → 同上 |
| 两个都给 | 一样，用哪个都行 |
