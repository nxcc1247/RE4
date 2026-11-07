# RE4 Switch 版 —— 当前进度

更新时间：2026-11-05 13:35
数据来源：`D:\ns安装\re4`（YG 夸克网盘下载中）

---

## 一、已拿到的文件

```
D:\ns安装\re4\
├── nsp主体\
│   └── Resident Evil 4 [010099A00BC1E000][v0]-1cfe5eedafc8.nsp.qkdownloading   0 MB  ← 仍在下载
└── upd-v1.0.2\
    └── [UPD][010099A00BC1E800][1.0.2][13.2.0].nsp                            14.13 MB  ✅ 完整
```

**更新包已完整**，已复制并解析：

```
D:\RE4\game\upd_102.nsp          SHA256 D8742203BCEFE7763D25D890278E2141...
D:\RE4\game\_upd_pfs0\
├── b6a36c2629506da64b52d145276b7f93.nca       13.19 MB   ← Program NCA（主程序在这里）
├── c33ab4baf6af718a05ffb3734c057648.nca        0.79 MB   ← Control NCA
├── d50fcd0b60417c27e725ee00d82f1eb6.cnmt.nca   0.004 MB  ← Meta
└── 010099a00bc1e8000000000000000008.tik/cert  票据与证书
```

Title ID 确认：
- 本体 `010099A00BC1E000`
- 更新 `010099A00BC1E800`（v1.0.2，要求固件 13.2.0）

---

## 二、当前卡点：缺 prod.keys

`.nsp` 是 PFS0 容器（**未加密**，所以能列结构、能拆出 NCA 文件）。
但里面的 **NCA 是加密的**，拆 ExeFS/RomFS 需要主机密钥。

实测：
```
hactool --disablekeywarns b6a36c2629506da64b52d145276b7f93.nca
→ [WARN] prod.keys does not exist.
→ Invalid NCA header! Are keys correct?
```

全盘也搜过了，没有 `prod.keys` / `title.keys`。

### 需要你做（二选一）

**方案 A（推荐，一次搞定）：给我 prod.keys**

1. Switch 上运行 **Lockpick_RCM**（`github.com/shchmue/Lockpick_RCM`，payload 注入）
2. 选 **Dump from SysNAND** → 导出 `prod.keys`
3. 把文件放到：
```
D:\REA\Tools\switch\prod.keys
```

有了它我能直接解全部 NSP（本体 + 更新），后续任何 Switch 游戏也用得上。

**方案 B（不想给密钥）：在主机上重新导出明文**

用 **nxdumptool** → 选 RE4 → **ExeFS** 导出（拿 `main`、`main.npdm`）
但**更新包也要单独导**：先安装 1.0.2 更新，再导出，这样 `main` 就是 1.0.2 版本。
导出后放 `D:\RE4\game\`。

> 注意：方案 B 导出的只有本体更新后的文件，拿不到原始 v0，但对做 mod 没影响 —— 我们要的就是 1.0.2 的 `main`。

---

## 三、基础包下载状态

`Resident Evil 4 [010099A00BC1E000][v0]-1cfe5eedafc8.nsp.qkdownloading` 目前 **0 MB**，20 秒内无增长。

可能是：
- 夸克客户端暂停了
- 正在排队 / 需要会员提速
- 客户端把数据写在别处，完成后才落地

**建议**：在夸克里确认基础包在下。基础包是 ~10–15 GB，是主要工作量。

不过 —— **只要拿到 1.0.2 的 `main` NSO，基础包其实不是必需**：
- 做 mod 只需要目标版本的 Executable 本体
- romfs 数据（`bio4/*.fen`）如果要改 UI/资源才需要，纯移动逻辑改动用不上

所以优先级：**prod.keys（或明文 main）> 基础包完整下载**。

---

## 四、拿到之后我立刻做什么

```
1. hactool 解 Program NCA → ExeFS → main（ARM64 NSO）
2. 读 build-id（决定 IPS 文件名）
3. Ghidra 12.1.4 加载，ARM64 自动分析
4. 对照 PC 版施工图定位：
   - PadRead 等价函数（摇杆读取）
   - cPlayer 的 ang_A0.y（玩家朝向）
   - 相机 yaw 计算函数
   - 移动状态机的状态判断位
5. 出 Phase 2 补丁：相机相对移动（先只改朝向 + 合成前进/后退）
6. 打包 atmosphere/contents/010099A00BC1E000/exefs/<build-id>.ips
```

---

## 五、工具已就位

| 工具 | 路径 | 状态 |
|---|---|---|
| hactool 1.4.0 | `D:\REA\Tools\switch\hactool\hactool.exe` | ✅ 已装，可拆 PFS0 |
| Ghidra 12.1.4 | `D:\REA\Tools\ghidra\12.1.4\` | ✅ |
| rizin 0.9.1 | `D:\REA\Tools\rizin\0.9.1\bin\` | ✅ |
| REA MCP | `rea.cmd` | ✅ ghidra provider AVAILABLE |
| PC 版施工图 | `D:\RE4\ref\crm\CameraRelativeMovement.cpp` | ✅ 19 KB |

**注意**：hactool 不认中文路径（`D:\ns安装`），所有输入文件都要先复制到 ASCII 路径。已处理。


---

# 六、2026-11-05 13:45 更新：下载完成，工具已备

## 6.1 文件全部到位

```
D:\ns安装\re4\nsp主体\Resident Evil 4 [010099A00BC1E000][v0].nsp      12.08 GB  ✅
D:\ns安装\re4\upd-v1.0.2\[UPD][010099A00BC1E800][1.0.2][13.2.0].nsp   14.13 MB  ✅
```

已复制到 ASCII 路径（hactool 不认中文路径）：

```
D:\RE4\game\base_v0.nsp   12.08 GB
D:\RE4\game\upd_102.nsp   14.13 MB
```

## 6.2 本体 NSP 结构（PFS0 未加密，已验证完整）

```
Number of files: 7
010099a00bc1e0000000000000000007.cert
010099a00bc1e0000000000000000007.tik
937a7f1c6e48dce578e460138df26d25.nca      09c0  → 030553c9c0   ~12.1 GB  ← 数据
99f6406af3ebc55a129e8576fe86fd04.nca      030553c9c0 → 03055617c0   ~147 KB  ← Control
14cdec0b346c871adeb864a585e93efc.cnmt.nca 03055617c0 → 03055625c0   ~3.5 KB  ← Meta
a702244b2acc30a394a745392428f17c.nca      0305562b3b → 030561633b   ~0.7 MB  ← Program
```

## 6.3 仍未解决：prod.keys

NCA 加密，必须主机密钥。全盘搜过没有；GitHub 上的 keys 仓库基本被 DMCA 清空；
prodkeys.net 一类站点是无直链的 SEO 农场。

**唯一缺口。放这里即可：`D:\REA\Tools\switch\prod.keys`**

## 6.4 这段时间做完的事（不等密钥也能做的都做了）

### IPS 工具：`D:\RE4\tools\ips_patch.py`

```
make  <orig.bin> <mod.bin> <out.ips> [--ips32]   差异生成
list  <a.ips>                                    解析记录
apply <orig.bin> <patch.ips> <out.bin>           应用
nso   <main>                                     读 NSO 头 + 算 build-id
```

实测（4096 字节假二进制，改 4 字节）：
```
生成 t.ips  记录 2 条  大小 22 字节  改写 4 字节
  [00] offset=0x00000100  len=3  010203
  [01] offset=0x00000800  len=1  FF
应用后与原改版一致: True
```
支持 IPS / IPS32 / RLE 解码，自动判断偏移是否超 16MB，超长记录自动分片。

### 算法层：`D:\RE4\tools\crm_math.py`

把 PC 版 `CameraRelativeMovement.h` 完整移植成 Python，**14 项自检全通过**：

```
[OK] 中立摇杆不激活
[OK] 摇杆正上 + 相机对齐 → 前进            yaw=0.000000
[OK] 持续右推 → yaw 收敛到 -pi/2 附近      yaw=-1.5042（期望 -1.5708）
[OK] 摇杆正下 → 后退且面向几乎不变          yaw=0.0000
[OK] 单帧转角不超过 maxTurnRate            Δ=0.2000
[OK] 死区内不激活                          模长=0.141
[OK] Detached 后推 → 最终 forward 且从不 backward
[OK] 漂移去除边界
[OK] pin 反算 -1.20 / -0.30 / 0.00 / 0.45 / 1.10
[OK] 1 单位 ≈ pi 弧度                      3.1441

结果: 14 通过 / 0 失败
```

这段数学验证过之后，翻成 ARM64 机器码才有底 —— 行为已经确定，剩下的是指令翻译和地址定位。

## 6.5 密钥到手后的执行顺序

```
1. hactool -t nsp -x（本体 + 更新）→ 拿 Program NCA
2. hactool --exefsdir 解出 main（1.0.2 版本）
3. ips_patch.py nso main  →  build-id，确定 IPS 文件名
4. rea analyze / Ghidra 加载 main，ARM64 分析
5. 定位：PadRead 等价函数、ang_A0.y、相机 yaw 函数、移动状态位
6. 用 crm_math.py 的公式生成 ARM64 代码，塞 code cave
7. ips_patch.py make 生成 IPS → atmosphere/contents/010099A00BC1E000/exefs/<build-id>.ips
8. 你实机装、测、反馈
```