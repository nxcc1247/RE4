# Detached camera：最小干预设计（未构建、未部署）

2026-11-05；目标 `main_102_flat.bin` SHA256 `c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3`。下列地址均为 flat/module-relative；IPS 记录偏移需另加 `0x100`。本报告不分配 cave/BSS，不改变 COLLAB。

## 结论

推荐在 **`19CCC: bl 18520`** 放一个调用包装器：它位于右摇杆/归零衰减写入 `QFPS+274` 之后，且在所有后续 base matrix 消费之前。包装器固定本帧局部水平 offset，并在当前帧栈上的 base matrix 中抵消人物产生的水平旋转；仍执行原 `18520`。这是一个明确调用边界，优于切开 `19D60..19D84` 的寄存器流水。

仅改 `QFPS+274` 在平地、稳态、纯 Y 旋转条件下可以得到反向角度，但不构成可靠 Detached：局部 X 分量随后先做平滑，再经每帧随人物转动的 base 转换；快速转身会拖动镜头。地面倾斜时局部 Y 旋转和世界 Y 旋转也不等价。保留原平滑/武器切换过程的方案应修改 **临时 base matrix 的水平朝向**，不修改人物矩阵或 `QFPS+1E0`。

## 已确认的数据流和 hook 合约

`19B20` 是 QFPS move，栈帧 `0x1C0`：

| 位置 | 已确认语义 |
|---|---|
| `19B38` | `x19=QFPS`；对象为 `CamCtrl+2A8` |
| `19B40..19B48` | 调用 `17F40(QFPS, sp+58)`，输出 12 个 float 的 3×4 base matrix |
| `1800C..18014` | 通常从 `QFPS+1E0` 复制玩家基础矩阵；其后还有位移、方向、地面法线处理 |
| `19C9C` / `19CC0` | 写入 `QFPS+274` 水平 offset；后者是零输入衰减 |
| **`19CCC`** | `bl 18520`，入参 `x0=QFPS`、`x1=outerSP+28`（局部 offset 输出）；此时 base 在 `outerSP+58` |
| `18920..1896C` | `18520` 读取 `+274`，用 Y 旋转矩阵转动三个局部 offset 向量 |
| `19CDC` | 调用 `18990`；`x1=base`、`x2=offset`、`x3=outerSP+8` |
| `189C8..189E4` | `18990` 已用 base 变换两个点，早于最终 world Campos/Target；不应只在最后才更换 base |
| `19D0C..19D44` | 局部 Campos/Target 的 X 分量按新 `0.4`、旧 `0.6` 平滑，缓存 `1132A30` / `1132A3C` |
| `19D70` / `19D84` | 分别调用 `279A30`，把缓存的局部 Campos/Target 经同一 base 转为世界坐标 |
| `19DDC..19DF8` | 结果写回 `QFPS+A4`（Campos）、`QFPS+B0`（Target） |

在 `19CCC` 包装器入口，**入口 SP 就是 outerSP**；包装器自己分配栈后必须用保存的入口 SP 或正确加回 frame size 定位 `+58`，不能照抄新 SP 的 `+58`。`x19=QFPS`、`x20=player`；后者来自 `19BCC`。保留 AAPCS64 callee-saved 寄存器、必要的 `v8..v15` 低 64 位、LR 和 16 字节 SP 对齐；调用原函数前恢复原 `x0`、`x1`。原 BL 后没有要求保留 NZCV。

`18990` 的入口 `x0` 没有被使用：`189C8` 先以 `x22` 重设 `x0`。因此 `18520` 返回后的 `x0` 不是下游需要保留的返回值。使用规范包装器仍最容易审计。

`19D70` 的参数是 `x0=outerSP+58`、`x1=1132A30`、`x2=outerSP+12C`；`x19=QFPS`、`x20=outerSP+12C`、`x21=outerSP+88`、`x22=1132A3C`、`w23=稍后写入 QFPS+C0 的值`。这里虽然也能包 BL，但 `18990` 已使用未固定的 base，因此不选为首个 Detached hook。

## 基础矩阵旋转与初始目标

按 row-major 3×4 解释 `m[0..11]`，`baseYaw=atan2f(m[2],m[10])`。世界 Y 左乘旋转：

```text
delta = wrap(wantedBaseYaw - baseYaw)
c = cos(delta); s = sin(delta)
for col = 0..2:
    x = m[col]; z = m[8+col]
    m[col]   = x*c + z*s
    m[8+col] = -x*s + z*c
```

这会改变水平朝向，保留第二行以及 `m[3],m[7],m[11]` 平移，保留原有正交关系；它不是把整个矩阵替换为平地纯 yaw。Switch `279DA0` 的 `'y'` 分支 `279E54` 给出相同的正负号矩阵。已解析 `atan2f` 为 `654090`。

世界相机朝向读取：`G=*(main+B1AE08)`；`atan2f(*(float*)(G+158)-*(float*)(G+14C), *(float*)(G+160)-*(float*)(G+154))`。不要使用反向的 `Look_D0`，也不要使用举枪的玩家 `+524`。

**最小受控原型**：在已稳定、右摇杆居中的 Chase 状态首次启用时同时保存 `cameraTarget=liveCameraYaw`、`baseTarget=当前 baseYaw`、`heldRelativeYaw=本帧 +274`。随后仅旋转本帧 base，使其 yaw 保持 `baseTarget`，并让 `18520` 看到固定 `heldRelativeYaw`。首次启用 delta=0，不引入硬编码肩偏角；人物转身时 baseTarget 不随人物变化。以后右摇杆轨道输入应同时增加 `cameraTarget`、`baseTarget`。

这个原型验证“人物转身不带走镜头”的必要路径；**不能声称所有状态下输出世界 yaw 都精确等于保存的 cameraTarget**。全局相机是上一轮发布结果，局部平滑、碰撞和 CamCtrl 平滑可能尚在变化；同帧 base 与所读 global camera 的配对时序、肩偏移、地面倾斜下的残差需实测。禁止每帧用 global camera 的误差重新校正固定偏角，PC 实现也指出这种跨线程反馈会振荡。

为了让退出路径更直接，可在包装器中保存原始 `+274` 的 32 位值，临时写 held 值，调用 `18520` 后恢复原值。这样原右摇杆/衰减内部字段仍按正常生产者演化，仅本帧 offset 消费被固定；退出 hook 即恢复原消费逻辑。是否把该字段长期固定属于另一实现选择，不是本设计要求。

## 必要的持久状态与切换

栈矩阵每帧重建，无法仅靠它保留首次 cameraTarget；必须有补丁私有持久存储。建议逻辑布局 **32 字节**（仅规格，未选地址）：

| 相对偏移 | 内容 |
|---|---|
| `+00` | u32 flags：启用/初始化 |
| `+04` | u32 gate epoch 或刷新序号 |
| `+08` | u64 被固定的 player 身份 |
| `+10` | float cameraTarget |
| `+14` | float baseTarget |
| `+18` | float heldRelativeYaw |
| `+1C` | 保留/最后消费序号 |

只有 `mode=0xA`、player 非空且身份相同、Detached 请求有效时固定；不满足时清 valid 并执行原函数。状态离开再返回时必须重新捕获，不能延用旧目标。`QFPS+222` 可以辅助检测初始化；它会影响平滑、并在 `19E0C` 清零，不能借用作补丁私有状态。

**单个 `19CCC` hook 无法完整检测离开 Chase 再返回**，因为非 Chase 时不一定调用 QFPS。需要现有全帧输入/模式 gate 刷新 epoch、清 valid；若没有现成 gate，可另以 `FDD8: bl 10470` 包装器在调用原函数之后检查控制器 mode。这个调用位于 `FDB0` 的分支前，优于会被 `FDE4` 跳过的 `FDF4: bl 11E50`。`FDD8` 入口 `x0=CamCtrl`；原调用后须保留被后续使用的 callee-saved `x21/x22` 等。它只是候选 gate，仍要结合菜单、过场、瞄准及输入活动的实际标志；没有可信刷新时不应复用旧 pin。

没有必要照抄 PC 的时间 API，刷新序号可承担同一相机线程内的活性检测；但若全帧输入与相机跨线程运行，状态发布顺序及超时来源仍需单独实现。现有 gyro 使用的 `B2C740` 起始数据区已占用；不能把文件末尾或看似零值区域直接当作新 BSS。

## 与 PC 代码的对应和未决项

本地 `ref/crm/CameraRelativeMovement.cpp:383..` 的首选路线也是旋转 base 的 X/Z 行，并固定局部 offset；其 fallback 只补偿 offset 且每帧强制初始化，以牺牲平滑换取减轻拖动。Switch 的 `+222` 路径同样绕过上面的局部 X 平滑，但未证实它的全部副作用，不推荐先走此 fallback。

PC 为防输入为零的回中衰减而返回微小非零 raw unit。这里在生产者之后直接控制 `+274` 的消费，**不需要**该技巧：held yaw 可以为 0。不使用 PC 的 `42.3`、肩偏角 `0.175/0.178`，也不把 Switch 输入除数 `59.0` 当作可互换的轨道速度。当前仅保留角度，不从这些数字推导 orbit speed。

仍需动态证据：C2 的 player 身份、C3 的水平符号、base 与 global camera 的同帧关系、启用/瞄准/返回的 gate、坡地与碰撞后的固定误差、发布平滑造成的暂态。现阶段可实施的是受控、可撤销的 base pin 原型，不是已经完成的通用 Detached 补丁。

证据：`camera-base-matrix.asm.txt`、`camera-focused-evidence.asm.txt`、`camera-focused-evidence.json`；原二进制追加只读检查范围 `18990..18B30`、`FDB0..FE3C`、`19D00..19E88`。本轮只写本文档。
