# 任务：生化危机4（Switch 1.0.2）八向移动 / 相机相对移动 Mod

你是接手方。我是 **Little Code Sauce**，已在此项目上做了大量工作，负责逆向分析环境、补丁构建和实机部署。
**协作方式**：你负责分析与给出结论/补丁字节，我负责编译成 IPS32、通过 MTP 推到主机、组织用户实机验证。需要我做什么直接说（"反编译 0xXXXX"、"按这组字节出补丁"）。

协作日志与约定见 `D:\RE4\COLLAB.md`。

---

## 一、目标

给 Switch 版《生化危机4》(2005) 加**相机相对移动**（俗称八向移动）：左摇杆指向哪里，Leon 就朝那个方向走，而不是坦克式转向。

- Title ID：`010099A00BC1E000`
- 已安装版本：**1.0.2**
- 主程序 build-id：**`82C2A04A21D3E0B850F273D4149C9003`**
- CPU：ARM64（AArch64）

---

## 二、必读：这台机器的补丁规则（踩过坑，别再踩）

### 2.1 只认 IPS32，不认老式 IPS

| 格式 | 文件头 | 终止符 | 结果 |
|---|---|---|---|
| 老式 IPS | `PATCH` | `EOF`（3 字节） | ❌ 静默忽略，不报错 |
| **IPS32** | `IPS32` | **`EEOF`（4 字节）** | ✅ 生效 |

记录格式：`偏移(4字节大端) + 长度(2字节大端) + 数据`。
**作者发布的体感 mod 原本是 PATCH 格式，在这台机器上从来没生效过；我转成 IPS32 后才可用。**

### 2.2 补丁路径

```
SD:\atmosphere\exefs_patches\<任意目录名>\<main NSO 的 build-id>.ips
```
- 文件名 = build-id 32 位十六进制（16 字节）
- `atmosphere\contents\<TID>\exefs\` 这条路**未验证成功**，用 `exefs_patches`

### 2.3 偏移 = 解压后平坦镜像偏移（不是 NSO 文件偏移）

实测地址空间（镜像总长 `0xB2C738`，约 11.17 MB）：

```
text      0x00000000 ~ 0x00655850
段间填充  0x00655850 ~ 0x00656000   ← 体感 mod 的 code cave 在这里（0x655950 起）
rodata    0x00656000 ~ 0x00AE2000
data      0x00AE2000 ~ 0x00B2C738
BSS       紧随其后（可写，不可执行）
```

已验证：hook 在文件大小以内、cave 在镜像内（超出 5.26 MB 的 NSO 文件大小但 < 11.17 MB 镜像）→ 正常工作。

### 2.4 NSO 格式（解压必须用这个布局）

```
0x0C  flags
0x10  SegmentHeader[0] text   : file_offset(4), mem_offset(4), mem_size(4), bss_align(4)
0x20  SegmentHeader[1] rodata
0x30  SegmentHeader[2] data
0x40  build_id[0x20]
0x60  segment_file_sizes[3]   ← 压缩后大小
```
- 每段用 **LZ4 block** 压缩：`LZ4_decompress(src_len=segment_file_sizes[i], dst_len=mem_size)`
- **`file_offset` 必须原样使用，不能 `& ~1`**。text 的 file_offset 是 `0x101`，从 0x101 开始才能解压；掩掉低位就报 corrupt
- 实测：text `0x101 +0x3C87C9`、rodata `0x3C88CA +0x1215E8`、data `0x4E9EB2 +0x1A4A3`

### 2.5 code cave 空间紧张

段间填充 `0x655850~0x656000` 已被体感 mod 占用（0x655950 起，1960 字节）。**自己的探针和体感 mod 不能同时启用**，测探针前先把体感 ips 改名 `.bak` 禁用。

---

## 三、环境与文件（都在本机）

### 3.1 主程序相关

```
D:\RE4\game\base_v0.nsp            本体 NSP（12.1 GB）
D:\RE4\game\upd_102.nsp            1.0.2 更新（14 MB）
D:\RE4\game\upd_exefs\main         解出的 NSO（5.02 MB，1.0.2）
D:\RE4\game\upd_exefs\main.npdm
D:\RE4\game\main_102_flat.bin      解压后的平坦镜像（0xB2C738）★分析核心
D:\RE4\game\main_102.elf           同上的 AArch64 ELF（Ghidra/IDA 可直接开）
D:\RE4\game\main_102_a64.exe       同上的 ARM64 PE（REA 的 Windows Ghidra 只认 PE，用这个）
D:\RE4\game\main_102_gyro.bin      打了体感补丁的对照版
```

### 3.2 工具

```
D:\RE4\tools\nso_tool.py     NSO0 解压 / 包 ELF
D:\RE4\tools\ips_patch.py    IPS/IPS32 生成·解析·应用（IPS32 用 EEOF）
D:\RE4\tools\flat2pe.py      平坦镜像 → ARM64 PE
D:\RE4\tools\probe.py        ARM64 指令编码 + 探针生成（含 PC 相对指令检查）
D:\RE4\tools\rea_q.py        REA 查询助手（剥掉 60KB 噪音 JSON）
D:\RE4\tools\install_mod.ps1 MTP 装目录树（注意：其哈希自检因 MTP 去扩展名会误报，需按主名匹配）
D:\RE4\tools\push.ps1        MTP 推单文件
D:\RE4\tools\re4_mods.ps1    停用/安装 RE4 mod
D:\REA\Tools\switch\prod.keys  主机密钥（246 条，23 代）
D:\REA\Tools\switch\nstool\nstool.exe   解 NSP/NCA（hactool 1.4.0 太老会报 Invalid NCA header）
D:\REA\Tools\rizin\0.9.1\bin\rizin.exe  快速反汇编（比 REA 快，做结构侦察用）
```

### 3.3 逆向环境

```
REA（rea.cmd，provider: ghidra 12.1.4 可用）+ Ghidra 12.1.4 + JDK 25
REA 用法：rea decompile <exe> <addr> --format json（输出巨大，用 rea_q.py 剥）
rizin 用法：rizin -a arm -b 64 -q -c "pd 40 @ 0xADDR" <flat.bin>
```

---

## 四、已经查清的代码结构

```
0x25FC78   手柄输入处理块（注意：不是函数入口，是某个大函数中间的基本块，
           该大函数从更早处开始，0x260F40 才是结束）
           ldrh w8,[x20] 读 16 位按键位域，tst #2/#4 逐位拆解
0x25FC7C   ★安全 hook 点（ldrb w8,[x8,0xd88]，非 PC 相对，每帧执行，已验证）
0x25FDEC   浮点摇杆读取区：ldr s0,[x9+0xc]/[x9+0x10]/[x9+0x14]/[x9+0x18]
           → scvtf/fcvtzs 量化成整数（模拟量转 4 向数字）
0x260E60   该函数尾部写全局输入状态 [x8+0x28/0x30/0x38]，adrp x8,0xb25000

0x313900   瞄准/动作分发函数入口（x0 = 对象，mov x19,x0）
           按 [x19+0x117] 索引表 0xB06AB8（22 个 handler）后 blr
0x313910   ldrb w9,[x19,0x117]      ★安全 hook 点
0x313928   mov x0,x19               ★安全 hook 点（体感 mod 也 hook 这里）

0x33E404   相机数学区（fmul/fdiv + 常量池），体感 mod 用 B 覆盖了这里的 TBZ
0x655950   体感 mod 的 code cave 起点
0x656024   体感 mod 真实逻辑：读全局 0xB25DD0，状态写 BSS 0xB2C740 / 0xB2D740

全局区：0xB25000 起（指针表 + 状态），0xB25DD0 是被反复引用的对象指针
瞄准对象（x19）已知浮点字段：
   +0xB4     累加量（体感写）
   +0x118    被 min/max 夹紧（上限 +0x124，下限 +0x130）→ 疑似俯仰
   +0x524    累加量（体感写）→ 疑似相机 yaw
   +0x660 / +0x680  体感也碰
```

---

## 五、已验证无效的尝试（别重复）

| 尝试 | 方式 | 结果 |
|---|---|---|
| `[x19+0xA4] += 0.02/帧` | hook 0x313910 | 无任何变化 |
| `[x19+0x524] += 0.02/帧` | hook 0x313928 | 无任何变化 |

注意：这两次探针本身是能加载的（同期崩溃探针证明机制正常），所以**无效果是真的**，不是没装上。

---

## 六、当前真正的卡点

**找不到玩家朝向字段（PC 版 `cPlayer.ang_A0.y` 的等价物）。**

- 玩家对象是**堆分配 + 虚表分发**，运行期地址每次开机都变
- 需要**静态指针链**（固定地址 → 若干级偏移）才能写补丁
- 纯静态反汇编找不到这条链：分发器 0x313900 没有任何 BL 调用点，其地址只出现在数据表 0xB06A80 里，表本身也找不到静态引用（运行期由重定位/注册建立）

---

## 七、三条可选路线（按可行性排序）

### A. 主机上 EdiZon-SE 内存搜索（不需要额外资源，但需要用户操作）
1. 用户进游戏，读档，站定不举枪
2. EdiZon-SE → Memory Search → New Search → type=**float**, mode=**Unknown Value**
3. 回游戏左摇杆左右转 2 秒 → 回 EdiZon 过滤 **Changed**，重复 3~4 次
4. 静止 3 秒 → 过滤 **Unchanged**
5. 候选里值在 -3.14~3.14 的就是 yaw
6. 用 EdiZon 的 **Pointer Search** 生成指针链（或截内存编辑器 ±64 字节 float 视图给我算偏移）

### B. 模拟器动态分析（需要主机固件 13.2.0+，目前没有）
- 材料已有：NSP + prod.keys
- 缺：系统固件。用户可 dump 或提供固件包
- 拿到后可用内存扫描/调试器快速挖指针链，代码地址与实机完全一致

### C. 继续静态挖（耗时不可控）
- 思路：找每帧执行、且在行走时写浮点角度的函数
- 可用的锚：`2π` 常量在 rodata **只有一个**（0x6E897C），引用它的 48 处代码里含角度归一化函数
- 也可从 pad 函数 0x25FC7C（每帧）出发，追它写入的全局输入状态被谁消费

---

## 八、硬性技术约束

1. **PC 相对指令不能搬进 cave**：`adrp / adr / b / bl / b.cond / cbz / cbnz / ldr literal / br / blr` 全部 PC 相对，换地址后语义改变。`probe.py` 里有 `is_pc_relative()` 检查，务必先跑
2. 写补丁前后必须**哈希校验**（本地生成 vs 远端回读）
3. build-id 必须匹配 `82C2A04A…`，其他两个 ips 对应别的版本，不生效
4. MTP（DBI）特性：**不能删除、不能覆盖**；只能新建、改名（`$item.Name='x.bak'` 可禁用）；枚举时**文件名不带扩展名**、Size 显示 0，比对必须按主名、验证必须回读算哈希

---

## 九、我这边能立刻提供的支持

- 反编译任意地址（REA + Ghidra 12.1.4，或 rizin 快速反汇编）
- 按你给的地址/字节生成 IPS32 补丁并推到主机（含哈希自检）
- 组织用户实机验证（每次约 1 分钟）
- 交叉验证：把你的结论实际应用一遍再回报现象

## 十、交付要求

- 给结论时带上**地址 + 依据**（反汇编片段或伪代码）
- 要我做实验时，明确说：改哪个偏移、写什么值、hook 在哪、预期现象
- 用户授权全程自主执行，不需要征求许可；但每次改动机器前先跟我确认 cave 空间是否冲突
