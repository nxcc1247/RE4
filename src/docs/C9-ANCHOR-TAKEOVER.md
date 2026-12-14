# C9 特殊瞄准 anchor 接管修复（v1.1 增补）

状态：源码与离线证据完成，仅本地提交；未做 Eden/实机验收，未推送。

## 一、缺陷（真实代码路径可复现）

`module/src/special_view.c` 的 `CRM_SV_ANCHOR`（捕获瞄准前的显示视线后，
把画面钉在捕获目标上、等原生 ready 镜头稳定）原来只有三个出口：

1. `wstate+0x28` 的 native control 变化超过 `SV_CONTROL_EPS`；
2. native 显示视角 `|Δyaw|+|Δpitch| < SV_SETTLE_EPS` 连续 3 帧且 ≥6 帧；
3. 90 帧兜底（1.5 s）。

`wstate+0x28` 是**纵向**控制量（`crm_c8_prepare` 由 `atan2(dy, h)` 写入，
`special_view.h` 记为 native control）。横向右杆输入不经过它，而横向输入让
native yaw 每帧都变，于是出口 1、2 都不成立，画面被钉在捕获目标上直到
90 帧 —— 玩家持续转向时视角最长 1.5 s 不跟随。

同一段代码在**触发帧**上用「本帧 native」重算 `off = desired - native` 并输出
`desired`，所以纵向输入触发接管的那一帧，本帧 native 的位移被吸收进新
offset，画面这一步完全不动（吞掉第一帧输入）。

冻结日志（只读，`evidence/c8-grenade-low-rs.log`，1837 条 cam 记录）说明为什么
不能用画面推断输入：按下瞄准后 body yaw `-28.7° → -17.4°` 后恒定，而 native
显示 yaw 从 `-16.6°` 漂到 `-9.3°`（每 5 帧步长 `3.1/1.6/0.8/0.5/0.2/0.05°`
单调衰减）—— 自动 ready 本身就会让 native yaw 连续变化，**native yaw 变化
不能证明玩家输入**。同时 `P+0x524`（aim 相对 yaw）在特殊武器全程为 0，也不能
当横向输入源。

## 二、输入信号（复用已验证接口，不猜偏移）

P4R1 普通举枪的 anchor（`work/codex/crm-p4-r1/changes/aim-view.S`）判断真实
右杆用的是 `bl right_camera_vector`：SDK poll 映射后的物理右杆 + 原生径向死区。
本修复直接调用**产物里已经存在的同一 helper**，不重读 PAD、不重做 layout 映射、
不重写死区：

- 入口 `main+0x2B5A68`（DS4 gate wrapper；`main+0x2B5A6C` 是它内部
  `right_vector_response` 尾部，不是可调用入口）。
- 返回 `w0=1` 表示超出死区（`8/63` 满量程）的真实输入，`s0/s1` 为两轴份额
  （本处不用）。中性 `0/63`、死区内 `7/63` 返回 0。
- 数据指针 `main+B25DD0`（layout int，0=默认 layout，1=备用 layout）与
  `main+B25DA8`（PAD 基址）；默认 layout s8 pair 在 `PAD+8`，备用在 `PAD+0xC0`；
  `B2CCC0=0` 时 helper 自己回落到 PAD（同一死区）。
- 构建指纹：入口两个机器字必须是 `0x17F5322B`、`0x14000046`；不一致时不调用，
  anchor 退回原有出口（不会执行未知代码）。调用前还校验两个指针非空且字对齐
  （helper 会解引用它们）。

实测（本机构建产物 + Unicorn，`right_stick_call.py` 探针）：中性 0、`7/63` 0、
`±30/63 X` 1、`+30/63 Y` 1，备用 layout 同样成立。

## 三、修复（`module/src/special_view.c`）

- `struct crm_sv_input` 新增 `int right_stick`（= helper 的 w0，同一相机帧），
  由 `crm.c` 在每帧最后一个显示拷贝、仅 anchor 阶段调用一次。
- anchor 接管条件：`wstate+0x28` 变化（纵向/体感），或 `right_stick` 为 1；
  外加原有 settle 与 90 帧兜底。**native 相机自身的变化永远不算输入**。
- 接管帧的 offset：**只有真实输入接管**（`wstate+0x28` 变化或 `right_stick=1`）
  且已有上一完整帧标定时，才取上一相机帧的 `held_yaw/held_pitch`，触发帧自身的
  native 位移立即显示，不被吞掉。若没有上一帧（预按已推杆的第一帧），或出口是
  空闲 settle / 90 帧 timeout，则取**当帧**的 `desired - native`：该帧仍显示原来
  的预按视线（首帧 21.4/17.4 继承），下一帧才开始跟随 native。一帧内更早的中间
  显示拷贝不参与标定，只有该帧最后一个拷贝更新 `held`。
- 保留：首次抬起继承（`g_shown_ray`）、scope 原生不加第三人称偏移、
  release/scope/换身份/换房/generation 清理、快速再举新 epoch。

默认 P4R18 路径未受影响：`special_view.c` 只在 `-DCRM_SPECIAL_VIEW=1` 时参与
编译，`crm.c` 的新增代码全在 `#if CRM_SPECIAL_VIEW` 内；用 HEAD 源码重建的
默认模块与本次构建逐字节相同（`9e186431…`），四个默认 IPS 与原基线一致。

## 四、测试

- `module/test/test_special_view.c`（host，`-Werror`）：native yaw 连续变化 +
  `right_stick=0` 必须继续继承；`right_stick=1` 首帧接管；预按推杆时首帧继承
  21.4/17.4、第二帧才按 native delta 跟随；中立输入持续 native yaw 到 90 帧时
  超时帧保持原视线、下一帧才跟随；同一帧 intermediate copy 不覆盖 final 的标定；
  纵向 control 步进不吞位移；衰减自动 ready 完整继承后 settle 交接。
- `tools/test_c9_anchor_takeover.py`（Unicorn，真实 payload + 真实 318F50 包装
  + 真实 `crm_display_hook` + 真实 `right_camera_vector`）：helper 中性/死区/
  左右上下；native yaw 连续变化但无输入 → 保持继承，且 90 帧超时帧保持原视线；
  真实 PAD 输入 → 首帧接管、触发帧保留 native 步进（左右方向用 yaw delta 断言）、
  之后 1:1 跟随且不再钉住；备用 layout；预按推杆首帧继承；layout 指针为空 /
  指纹不符 → 不调用、不接管、不崩溃；scope/release/快速再举。
- `tools/build_right.py` 在 `--candidate9` 时执行
  `special-view-takeover-tests`；已有 `special-view-wrapper-tests` 的 fixture
  显式把上述两个指针置 0（模拟器里无有效映射），因此 helper 被跳过。

旧代码（`build/candidate-9/module/subsdk1.elf`）上该 wrapper 测试 12 项 FAIL；
新代码全 PASS。

## 五、残余风险

- helper 位于 `main+0x2B5A68`，只在带 P4R1 主补丁的产物里存在；指纹不符时本
  功能自动降级为旧行为（anchor 只靠 settle/90 帧），不会误调。
- `B25DD0/B25DA8` 指针只在 native 输入初始化后才有效；无效时降级。真实游戏里
  这两个指针由原生输入层填写，P4R1 普通瞄准同样无条件使用，暴露面一致。
- DS4 自定义 raise/tail gate 生效期间 helper 会返回 0（与 P4R1 相同的抑制语义），
  那段时间横向接管依赖 `wstate+0x28` 与 settle/90 帧。
- 未验证：Eden 实机的手雷/狙击举起、scope 进出、快速再举、贴墙；本轮不做。
