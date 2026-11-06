# 掌机双 Joy-Con 松杆自转的只读判读

适用范围为已安装的 P4R2-Fix，main 的 SHA-256 为 `1498626e84eb3f76ae01479b74156747d73bf99a50dee127bc19e15d85e14a5d`。用户确认左杆已恢复，当前要定位的是双杆放开后仍持续向左转。以下只读取游戏运行内存，不需要更改 FOV 或再次安装用于诊断的补丁。

## 取样

地址以当前进程 main NSO 的 ASLR 基址为零点。不要使用上一进程的绝对地址。先核对 main+22149c 为 `1bfff797`、main+28b048 为 `d7f4f517`、main+29fec4 为 `7011f617`，再看动态数据。现场若出现 `f20cff97`、`80d602b4`、`4cfd60d3`，运行的指令与当前 Fix 不同。若再见 main+290b1c 为 `2f150f14`，该段是旧 Test；`22000014` 则与 R1/Fix 共通。

至少比较多个不同 poll generation。先在平地读档，双杆静置，然后只缓慢左右推动右杆，再松手。保留每个样本时间、epoch 与是否推杆。私有通道开始、结束分别读一次 generation；epoch 变化的样本放弃，总是按有符号类型解释摇杆。避免在菜单或切场景时混合不同的 player/camera owner。

| 项目 | main 相对位置 |
| --- | --- |
| 模组输入来源 | B2CC00 HID 输出 owner，B2CC08 左原始二轴，B2CCC8 右原始二轴，B2CC10 描述符 owner。B2CCC0 是 poll generation，B2CCC4 路由，B2CCE0 当前发布的右二轴，B2CCE8 发布 generation，B2CCEC raw 有效，B2CCF0 发布时的原生 XY。 |
| 原生输入 | selector 为 u32(*u64(B25DD0))，inputType 为 u32(*u64(B27160))。MID = *u64(B25DC0)，普通右 MID+8/+9、另一布局右 MID+26c/+26d；PAD = *u64(B25DA8)，普通右 PAD+8/+9、另一布局右 PAD+c0/+c1 均为 i8。原生 260bfc..260c2c 仅在 inputType=2 时将这些 MID 槽拷贝到 PAD。 |
| 镜头与角色 | B2C744 有效 pin，B2C748 owner 应等于 *u64(113B398)，B2C75c 输入世代，B2C760 最近相机世代，B2C764 陈旧计数；B2C750/B2C754 为两个 f32 持有的 yaw。全局 G=*u64(B1AE08)，G+14c..160 是 (E.x,E.y,E.z,T.x,T.y,T.z)，实际发布的水平角用 atan2(T.x−E.x,T.z−E.z) 并按 2π 解绕。 |
| R 与收枪回正 | B2CE30 请求 ticket、B2CE34 已消费 ticket、B2CE48 kind（0 空，1 R，2 收枪）、B2CE4c 保存目标 yaw；MID+10/+14 分别为之前/当前物理按钮，bit 5 为 R。 |

## 解释与后续最小修改

| 只读样本 | 可得结论 | 针对证据的最小修改 |
| --- | --- | --- |
| Build ID 正确但三条签名不属 Fix | 本进程不是所部署的 Fix。先确认是真正退出再启动。 | 保留当前输入代码。只核对当前进程 ID、Build ID 和 SD 上标题专属 exefs.nsp、exefs/main、模拟/虚拟 NAND 与其他匹配 IPS 的实际挂载。 |
| selector=1，普通两杆/PAD+8 归零，刚取得的两杆归零，PAD+c0 或 MID+26c 保持显著左值。回正 kind=0，held 与世界 yaw 随其持续变化 | alternate 摄像机通道在驱动水平旋转。实测正式 Fix 的 raw [0,0] 与普通 PAD [0,0] 时，给 alternate PAD [-63,0] 会令每帧 yaw +0.06；selector=0 同组为零。 | 如果 MID 已归零而 PAD 仍旧，按当前世代、inputType 与最新 MID+26c 对齐 alternate 的普通相机读取，拒绝旧 PAD。如果 MID 与 PAD 都是旧值，先定位 alternate 真实生产者及所属设备/场景。只有已有当前已连接物理所有者、来源明确且松杆时旧 alternate 单独驱动的情况下才隔离它，并保留原布局里真实的 alternate 输入及举枪瞄准。 |
| selector!=1，CCEC=1，CCF0 匹配 PAD，发布右 X 不为零且 held/world yaw 依其方向 | 已验证的默认 raw 数据驱动镜头。若输出大小接近死区，很小的偏移也可能在游戏中累积。 | 比对 idle 与手动左右全过程的原始值、合并值、原生 MID、PAD，优先修实际错误 owner、归零或重连路径。若只见持续偏置，再比较系统摇杆校准，不先扩大所有手柄死区。 |
| selector!=1，CCEC=0 或 CCF0 与 PAD 不匹配，PAD+8 持续非零；同一世代 MID+8 已归零或 inputType!=2 | 默认回退读到了原生逻辑槽，可能陈旧。 | 修普通相机读取的 freshness，只在本轮合法路径使用当前相映射的原生右杆；无样本或没有本轮发布时返回零，下次有效帧立即恢复。 |
| R tickets 持续递增或 kind=1/2，held yaw 朝 target 更新，原生两杆静置 | 需要区分真实按 R 与错误继承的回正。一次回正以固定 yaw 为目标并会停止；无限旋转还要核对目标、owner 和 ticket 是否重开。 | 若无 R 上升沿却反复排队，仅修物理 R 边沿/加载交接；若 kind=2 残留且并未举枪，仅清上一角色/旧房间的收枪 episode。保留手动 R 正常功能。 |
| 常规/alternate 输入均零、kind=0，held yaw 不动而世界 Eye/Target 继续绕 | 自转来自所观察的持有角之后，或该时刻普通相机未拥有最终视图。 | 比较 pin/owner、输入世代、陈旧计数与 G 的真实发布；pin=0 或超过 stale 阈值时去查 native camera_original/状态恢复。如果 pin 与 owner 正确且 held 稳定，查最终混合/动作相机的写入来源，勿再更动已恢复的左杆。 |
| 三种输入都零、kind=0、held yaw 本身持续变化 | 还有一个持有角写入者，例如相机重新捕获变动的世界方向。 | 以 pin、player 身份、G 中的方向及本帧 stale 变化区分重新捕获、保护分支与动作回正。只修实测的写入点。 |

普通相机的手动增量来自 main+655bcc 的每时间单位 -0.06；持续输入时需结合帧时间比较。枪的 gyro yaw/pitch 消费在原生 33E3xx/33E8xx 瞄准函数，普通空地不举枪时不直接写该手动源。不要从单个异步样本推出持续角速度，也不要用菜单阶段替代自由移动阶段的现场状态。

官方加载器说明及实现见 [Atmosphère loader](https://github.com/Atmosphere-NX/Atmosphere/blob/master/docs/components/modules/loader.md) 与 [IPS 匹配器](https://github.com/Atmosphere-NX/Atmosphere/blob/master/libraries/libstratosphere/source/patcher/patcher_api.cpp)。

