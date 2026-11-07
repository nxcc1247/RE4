# RE4 Switch 1.0.2 —— 逆向管线打通记录

时间：2026-11-05 14:05

## 一、拿到的东西

SD 卡上导出的密钥（Lockpick_RCM，从虚拟 NAND）：
```
E:\switch\prod.keys     15 KB   246 条，master_key / titlekek / key_area_key 各 23 代
E:\switch\title.keys    20 KB
→ 已复制到 D:\REA\Tools\switch\
```

## 二、密钥 → 主程序

| 步骤 | 工具 | 结果 |
|---|---|---|
| 解 NSP 容器 | hactool 1.4.0 | ❌ `Invalid NCA header`（版本太老，不支持新密钥代次） |
| 解 NSP 容器 | **nstool 1.9.2** | ✅ 成功 |
| 解 Program NCA → ExeFS | nstool | ✅ |

产出（`D:\RE4\game\upd_exefs\`）：
```
main        5.02 MB   ← 主程序 NSO
main.npdm   1.5 KB
rtld        7.2 KB
sdk         4.87 MB
subsdk0     3.19 MB
```

**build-id：`82C2A04A21D3E0B850F273D4149C9003`**

## 三、关键巧合：与陀螺仪 mod 支持的版本完全一致

我之前下载的 `Re4_Gyro_Aim_for_NS` 里有三个 IPS：
```
2E8D3A967B3539EB77F50D1647380378CD481ACF.ips
82C2A04A21D3E0B850F273D4149C9003.ips   ← 和你这台机器的 1.0.2 完全对应
F7C7B7A90ECDC2D41C97508CC7236B8AF973B76C.ips
```

**意义**：这个 mod 是「已证明能在这版上运行」的样板。它的补丁点全是真地址，
可以直接当坐标系用，不用盲猜。

## 四、NSO 解压（自己写的工具）

`D:\RE4\tools\nso_tool.py`

真实头布局（从 shuffle2/nx2elf 源码确认）：
```
0x0C  flags
0x10  SegmentHeader[0] text  : file_offset, mem_offset, mem_size, bss_align
0x20  SegmentHeader[1] rodata
0x30  SegmentHeader[2] data
0x40  gnu_build_id[32]
0x60  segment_file_sizes[3]   ← 压缩后大小
```
解压用 LZ4_decompress_safe(src_len=segment_file_sizes[i], dst_len=mem_size)。

**坑**：`file_offset` 要**原样使用**，不能 `& ~1`。
text 的 file_offset 是 `0x101`，从 `0x101` 开始才能解压成功；掩掉低位就报 corrupt。

实测结果：
```
text    file 0x00000101 +0x003C87C9 -> mem 0x00000000 +0x00655850  LZ4
rodata  file 0x003C88CA +0x001215E8 -> mem 0x00656000 +0x0048BBCC  LZ4
data    file 0x004E9EB2 +0x0001A4A3 -> mem 0x00AE2000 +0x0004A738  LZ4
平坦镜像 0xB2C738 (11.17 MB)
```

产出：
```
D:\RE4\game\main_102_flat.bin   平坦镜像（IPS 的坐标系就是它）
D:\RE4\game\main_102.elf        包成 AArch64 ELF，Ghidra/IDA 可直接开
D:\RE4\game\main_102_gyro.bin   打了陀螺仪补丁的版本（对照用）
```

## 五、陀螺仪 mod 的补丁结构（已完整解析）

36 条记录，34 处是 4 字节指令替换，全部跳到 **code cave 0x00655950**：

```
0x25FC78  BL 0x655950     主入口
0x33E404  B  0x655970
0x33E4C0  B  0x655994
0x33E4D8  B  0x6559C4
0x2F0124  BL 0x655D60
0x4E4DD0  BL 0x655E48     ← 2 处引用 0x4E4964
0x313928  BL 0x655AD8     ← 7 处引用（0x31CE08/0x3214A8/0x327298/0x335358/0x343168/0x3454E8）
...
0x655950  1960 字节数据块 ← code cave（写在 text 尾部 padding 0x655850~0x656000 之间）
```

**这就是 Switch 版 mod 的标准做法，和我之前的判断一致**：
改 4 字节跳转 → 代码塞进段间填充区 → 算完跳回原处。

## 六、cave 里的真实代码（rizin 反汇编片段）

```
0x655950  stp   fp, lr, [sp, -0x20]!
0x655954  mov   fp, sp
0x655958  bl    0x25f780          ; 调游戏原函数
0x65595c  str   x0, [sp, 0x10]
0x655960  bl    0x655f4c          ; 调自己的辅助函数
0x655964  ldr   x0, [sp, 0x10]
0x655968  ldp   fp, lr, [sp], 0x20
0x65596c  ret

0x655970  adrp  x16, 0xb2c000     ; ← 取全局变量区
0x655974  add   x16, x16, 0x740
0x655978  ldr   s31, [x16, 4]
0x65597c  ldr   w16, [x16, 0x4c]
0x655980  cbz   w16, 0x655988
0x655984  fmov  s3, wzr
0x655988  fadd  s3, s3, s31
0x65598c  fadd  s4, s5, s3
0x655990  b     0x33e408          ; 跳回原流程
```

**信息量很大**：
- 全局变量区在 `0xB2C000 + 0x740`（即 0xB2C740 起），正好在 data 段尾部空余处
- 陀螺仪开关判断 `[x16+0x4C]`
- 相机 yaw 累加在 `[x19+0xB4]`、`[x19+0x524]`
- 浮点常量池在 `0x6E9000 + 0x6C4`（rodata）

## 七、下一步

```
1. REA/Ghidra 加载 main_102.elf（AArch64，11.17 MB）
2. 以 34 个补丁点 + cave 为坐标，认出：
   - 手柄读取函数（PadRead 等价）
   - 相机 yaw 计算函数
   - 玩家朝向 ang_A0.y 的写入点
   - 移动状态机的分支
3. 用 crm_math.py 的公式（14 项自检已过）生成 ARM64 代码
4. 另起 cave（0x655850 之后还有空位，或 0xB2C740 之后）
5. ips_patch.py make 生成 IPS → SD:\atmosphere\contents\010099A00BC1E000\exefs\82C2A04A...ips
6. 实机测试
```

## 八、工具清单（本轮新增）

```
D:\REA\Tools\switch\nstool\nstool.exe         1.9.2   解 NSP/NCA/NSO（比 hactool 新）
D:\REA\Tools\switch\prod.keys                246 条密钥
D:\RE4\tools\nso_tool.py                     NSO 解压 + 包 ELF
D:\RE4\tools\ips_patch.py                    IPS 生成/解析/应用（已验证往返一致）
D:\RE4\tools\crm_math.py                     相机相对移动算法（14 项自检通过）
```

---

# 九、2026-11-05 15:00 —— 无操作补丁实机通过 + 地址空间三方确认

## 9.1 实机验证结果

无操作 trampoline 补丁装进 `SD:\atmosphere\contents\010099A00BC1E000\exefs\` 后，
游戏正常运行、手感无变化 → **补丁加载链路、cave 地址、指令还原全部正确**。

## 9.2 三方坐标系一致（关键）

| 来源 | 地址 | 值 |
|---|---|---|
| SD 上已有的 cheat 文件 | `0x00299978` | 原值 `B8006288` |
| 我自己解压的平坦镜像 | `0x00299978` | `0xB8006288` |

cheat 地址 = IPS 偏移 = 平坦镜像偏移。**同一个坐标系**，以后不用担心换算。

cheat 文件：`SD:\atmosphere\contents\010099A00BC1E000\cheats\82C2A04A21D3E0B8.txt`

## 9.3 已知的代码地图

```
0x25FC78   手柄输入函数入口（ldrh w8,[x20] 读 16 位按键位域；tst #2/#4 逐位拆解）
0x25FC7C   ✅ 安全 hook 点（ldrb w8,[x8,0xd88]，非 PC 相对）
0x25FDEC   浮点摇杆量读取区：ldr s0,[x9+0xc] / [x9+0x10] / [x9+0x14] / [x9+0x18]
           → scvtf/fcvtzs 量化成整数（对应 PC 版"模拟量转 4 向数字"）
0x260E60   输入函数尾部：str 写全局输入状态 [x8+0x28/0x30/0x38]，adrp x8,0xb25000
0x313928   ×7 处调用同一 cave 函数；此处 x19 = 瞄准/相机对象
0x33E404   陀螺仪另一 hook（B 替换 TBZ，条件改写）
0x656024   陀螺仪真实逻辑：读全局 0xB25DD0，状态写 0xB2C740 / 0xB2D740（BSS 当变量区）
0x655850~0x656000  text 尾部填充 = 可用 code cave（陀螺仪占前 1960 字节）

全局区：0xB25000 起（指针表 + 状态），0xB25DD0 是一个被反复引用的对象指针
瞄准/相机对象字段：+0xB4（累加量）、+0x524（累加量，疑似相机 yaw）、
                   +0x117、+0x118（被 min/max 夹紧，疑似俯仰）、+0x124/+0x130（夹紧上下限）、+0x13C（缩放）
```

## 9.4 踩坑记录

**adrp 不能搬进 cave。** 第一版 hook 在 `0x25FC78` 的 `adrp x8,0x11c7000`，
搬进 cave 后 PC 变了，反汇编成 `adrp x8,0x15bd000` —— adrp/adr/b/bl/b.cond/cbz/cbnz/ldr-literal/br 全是 PC 相对，
必须 hook 在非 PC 相对指令上。已在生成脚本里加检查：

```python
def is_pc_relative(w):
    if (w & 0x1F000000) == 0x10000000: return "adr/adrp"
    if (w & 0x7C000000) == 0x14000000: return "b/bl"
    if (w & 0xFF000010) == 0x54000000: return "b.cond"
    if (w & 0x7E000000) == 0x34000000: return "cbz/cbnz"
    if (w & 0x3B000000) == 0x18000000: return "ldr literal"
    return None
```

## 9.5 下一步（剩余工作量）

```
1. 从 0xB25000 全局区里定位 cPlayer 对象指针
2. 在 cPlayer 里定位朝向 yaw（float）
3. 从输入函数里拿到左摇杆浮点原始值（[x9+0xc] / [x9+0x10]）
4. 相机 yaw 从瞄准对象 +0x524 或 +0xB4 取
5. 用 crm_math.py 的公式写 ARM64 代码（纯整数+浮点，约 150~250 条指令）
6. 塞进 0x655850 之后的空位（陀螺仪用完前 1960 字节，后面还有约 0）
   —— 空间不够就扩到 data 段末尾 0xB2C738 之后的 BSS
7. 生成 IPS → 实机测
```
---

# 十、2026-11-05 17:00 —— 根因确定：只认 IPS32

## 10.1 决定性发现

| 补丁 | 格式/终止符 | 结果 |
|---|---|---|
| 我的崩溃探针 / T1 探针 | IPS32 + EEOF | ✅ 生效（崩了） |
| 我的第一版探针（contents 路径） | PATCH + EOF | ❌ 无效 |
| 陀螺仪 mod 原版（re4motion） | PATCH + EOF | ❌ 无效 |
| 陀螺仪 mod 转 IPS32 后 | IPS32 + EEOF | ✅ **实机生效，体感可用** |

结论：**这台机器的 Atmosphere 只应用 IPS32 格式，老式 PATCH/EOF 全部静默忽略。**
文件头必须是 `IPS32`，终止符必须是 `EEOF`（4 字节），偏移 4 字节大端。

## 10.2 有效部署路径

```
SD:\atmosphere\exefs_patches\<任意目录名>\<main NSO 的 build-id>.ips
```
- build-id 32 位十六进制（16 字节），大小写不敏感（exFAT）
- 我试过 `atmosphere\contents\<TID>\exefs\`，配合 PATCH 无效；IPS32 未在该路径验证

## 10.3 已验证的地址空间

- IPS 偏移 = 解压后平坦镜像偏移（不是 NSO 文件偏移）
- 可写范围覆盖整个镜像：text 0x0~0x655850、段间填充 0x655850~0x656000、rodata、data
- 实测：hook 在文件内、cave 在镜像内（超出 5.26MB 文件大小但 < 11.17MB 镜像）→ 正常工作

## 10.4 工具链（全部可用）

```
nso_tool.py      NSO0 解压 / 包 ELF（真实头布局，file_offset 原样使用不能掩位）
ips_patch.py     IPS/IPS32 生成+解析+应用（IPS32 用 EEOF）
flat2pe.py       平坦镜像 → ARM64 PE（让 Windows Ghidra 能加载）
probe.py         ARM64 指令编码 + 探针补丁生成
install_mod.ps1  MTP 装目录树 + 回读哈希自检
push.ps1         MTP 推单文件
```

## 10.5 MTP 注意事项（DBI）

- MTP **不能覆盖**同名文件；先 `$item.Name='xxx.bak'` 改名可禁用（重命名可用）
- MTP **不能删除**（InvokeVerb('Delete') 静默失败）
- MTP 枚举远端文件名**不带扩展名**（`common_j` 而非 `common_j.fnt`），比对必须按主名
- 远端 Size 常显示 0，需回读文件算哈希才算验证

## 10.6 当前实机状态

```
re4motion\82C2A04A21D3E0B850F273D4149C9003.ips   IPS32（由原 PATCH 转换）  体感可用 ✅
re4motion\disabled-patchver.ips.bak              原 PATCH 版，已禁用
romfs 已装 29 个文件（font 4 + imagepackhd 14 + ss 11）
原汉化 romfs（etc/option/text）已不在卡上，如需恢复须重装汉化包
```

## 10.7 下一步（八向移动）

体感 mod 的 36 个 hook 点现已证明是活的，可作为可靠锚点：

1. 用二分法逐组禁用它的记录，找出哪一个 hook 真正驱动相机 yaw
2. 在那处读相机 yaw，配合 crm_math.py 的公式算目标朝向
3. 仍需解决：玩家朝向字段（cPlayer 的 ang_A0.y 等价物）
4. 候选手段：在活的 hook 上下文里扫描 [x19+0x0..0x800] 的浮点字段，写已知值观察朝向变化