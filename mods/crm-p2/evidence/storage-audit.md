# CRM 独立版本的代码/状态存储审计

审计日期：2026-11-05。只读分析，未分配、部署或修改 Switch。目标 flat SHA256：`c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3`。复现脚本：`audit_storage.py`；完整机器结果：`storage-audit.json`。

## 结论与准确边界

候选 **64 字节状态区 `[main+0xB2C740, main+0xB2C780)` 有强静态依据可作为独立补丁私有状态**：它不在已初始化 data 中，也不在 MOD0 声明的游戏 BSS 中，而是在两者之间、已映射为 RW 且由 loader 清零的尾页填充内。检查原始镜像未发现指向这 64 字节的重定位、动态符号、对齐指针或本报告限定范围内的直接地址访问。这个结论不是单凭“值为零”。

代码区 **`[main+0x655850, main+0x656000)` 是 RX 尾页填充，容量准确为 `0x7B0 = 1968` 字节**。旧日志写的 1960 是当前体感补丁实际记录长度，不是整段容量。原体感记录覆盖 `[0x655850,0x655FF8)`，最后 8 字节不在该记录里。

两个候选范围都与当前体感补丁的代码或状态发生占用冲突。**独立 CRM 与体感不可同时启用**；安装器应以回读内容识别并停用原体感，保存可逆文件状态，拒绝未知同 build-id 活跃补丁。此次审计本身不宣布任何分配，也不改变现有补丁。

这里的“可用”是有段布局、loader 和静态引用支持的补丁设计判断；不是形式化证明程序永远不会经动态计算写入这些地址，也不是实机内存权限采样。

## NSO 与 MOD0 的独立布局证据

| 范围/字段 | 原始文件中的事实 |
|---|---|
| NSO text | memory offset `0`，size `0x655850` |
| NSO rodata | memory offset `0x656000`，size `0x48BBCC` |
| NSO data | memory offset `0xAE2000`，size `0x4A738` |
| initialized data end | `0xAE2000 + 0x4A738 = 0xB2C738`，与 flat 长度一致 |
| NSO BSS allocation size | header `+0x3C = 0x11938C8`，加 data end 得 `0x1CC0000` |
| MOD0 所在地址 | flat `0x8`（由 flat `+4` 取到） |
| MOD0 BSS start | `0x8 + *(s32*)(MOD0+8) = 0xB2D000` |
| MOD0 BSS end | `0x8 + *(s32*)(MOD0+12) = 0x1CBF100` |
| MOD0 runtime module object | `0x8 + *(s32*)(MOD0+24) = 0xB2D000` |
| data 尾页填充 | `[0xB2C738,0xB2D000)`，2248 字节 |
| 拟用状态范围 | `[0xB2C740,0xB2C780)`，64 字节，16 字节对齐 |

尤其不要把 `MOD0+8` 的值 `0xB2CFF8` 直接当绝对 BSS 起点；它是相对 MOD0 地址 `0x8` 的偏移。runtime module object 同样位于 `0xB2D000`，不是 `0xB2C740`。

## loader 权限与初始化顺序

已读取 Atmosphère 官方 [`ldr_process_creation.cpp`](https://raw.githubusercontent.com/Atmosphere-NX/Atmosphere/master/stratosphere/loader/source/ldr_process_creation.cpp)：

- 506–520 行计算 NSO 总尺寸并按页对齐。
- 646–652 行清零 text 与 rodata 间隙，以及 initialized data end 至 NSO allocation end。
- 658–661 行在清零、段哈希检查之后应用 IPS。
- 663–675 行把 `AlignUp(text_size, 0x1000)` 映射 RX，把 `AlignUp(rw_size+bss_size,0x1000)` 映射 RW。

因此本镜像中 text 的 RX 页覆盖到 `0x656000`（不含），state 位于 data/BSS 的 RW 映射内。state 默认依靠进程启动时的 loader 清零，不需要把未知已有游戏 BSS 强行清零。原始 flat 没有 state 的文件字节；若构建器生成逻辑镜像包含 state 初始化记录，必须独立模拟 loader 的 padding 行为，不能把超出原始 flat 长度直接判成非法或假装是原文件字节。

当前源码与实机安装 Atmosphère 版本未逐字比对；这是官方 loader 规则加原 NSO 头推导出的权限事实，不是本机直接捕获到的 Switch 内存图。

## 原程序引用检查与边界指针

脚本解析整个 DT_RELA 和 PLT relocation 表、动态符号表，并扫描全部原 text 直接分支，以及原文件 8 字节对齐指针。对两个拟用区间：

- 没有重定位 destination/addend 命中。
- 没有动态符号定义范围重叠。
- 没有对齐 64 位原始指针落入。
- 没有直接分支目标进入代码尾填充。
- 从邻近 ADRP 起始、在 24 条指令内跟踪常量 ADD 和无索引访存，没有对 state 或 code padding 的引用候选。

**整个 data 尾部并不是完全没有地址引用。** 原始 GOT 的 `B25B48/B25B58/B25B68/B25B78/B25B80/B25B88/B25B90` 都含 `0xB2C738`（恰好为 initialized data 的终点）。这 7 个地址由 RELATIVE relocation 建立。它们没有落入拟用 state。

已继续检查这些边界指针的消费者，而非忽略：

- `0x30..0x168` 初始化代码把它们作为边界参数交给 `0x653C60`；经 PLT/dynsym 解析确认导入名为 `__nnmusl_init_dso`。
- `0x170..0x1A0` 对应 `__nnmusl_fini_dso`（`0x653C70`）。
- `GOT B25B98 = 0xB2C620`，`GOT B25B90 = 0xB2C738`；`0x124..0x158` 的初始化函数数组循环使用 `< end` 比较，并在到达末端时退出，不解引用 end 之后的 state。
- 原始 data 尾部确为这组已初始化函数指针数据，未延长到候选 state。

消费者反汇编存于 `storage-boundary-references.asm.txt`。导入 SDK 的 `__nnmusl_init_dso` 函数体不在本次 main 镜像范围内，所以不声称已穷尽它的所有内部访存；这是静态占用审计的明确边界。

## 构建与安装约束

1. 严格锁定上述源 flat SHA256 和目标 NSO build-id；不要把地址推广到别的版本。
2. 代码写入必须满足 `0x655850 <= begin < end <= 0x656000`；最后可用字节是 `0x655FFF`。
3. 状态读写必须在 `[0xB2C740,0xB2C780)` 内；不要借用 `0xB2D000` 的 runtime module object，也不要照搬 gyro 更远的 `0xB2D740` 缓冲区。
4. state 锁、valid、玩家身份及计数器都以每次新进程零状态启动；菜单/场景切换失效仍由原型 gate 负责。
5. 禁用 gyro/C2/C3 等诊断或冲突补丁，读取实际 MTP 文件名和完整哈希，再安装独立 CRM；保留原补丁以回滚。

若后续版本的段布局或引用检查不再满足这些条件，应停止复用该尾页并重新审计。另找零字节或任意游戏 BSS 不是更稳妥替代。私有 heap 分配也需要一个经过审计的持久指针槽和初始化/清理时机，不能自动解决所有权问题。
