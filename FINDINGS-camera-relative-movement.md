# PC 端 RE4 八方向移动 MOD —— 找到了，且开源

查证时间：2026-11-05
查询方式：ikuuu 代理 → Nexus GraphQL API（绕 Cloudflare）→ GitHub 源码

---

## 一、结论

**有。而且是完整的、开源的、两条模式都做了。**

| 项 | 值 |
|---|---|
| 名称 | **re4_tweaks - Camera-Relative Movement** |
| 作者 | DonSakurexxx |
| 版本 | 0.8（2026-10-24 发布，2026-11-03 更新） |
| 平台 | PC / RE4 UHD（Steam 254700） |
| 页面 | https://www.nexusmods.com/residentevil4/mods/950 |
| **源码** | **https://github.com/Moonlight-Starlight/re4_tweaks_crm**（分支 `CameraRelativeMovementVK`） |
| 许可 | Zlib（允许修改再发布，但须明确标注非官方版） |
| 依赖 | 仅支持 XInput 手柄（或 Steam Input 映射成 XInput 的） |

## 二、两种模式（官方原文）

> **Chase camera mode** — The camera follows Leon as in the base game. Lean the left stick to steer, push it down to walk backwards.
> **Detached camera mode** — The right stick orbits a camera that stays put when Leon turns. **The left stick moves him in every direction.**

- **Chase**：相机跟随，左摇杆倾角转向，往下推是后退走（不是转身）
- **Detached**：右摇杆环绕一个**固定在原位的相机**，左摇杆**全方向移动** ← 这就是纯八向 / 自由移动

可调项：转向响应、最大转身速度、摇杆漂移死区、相机环绕速度、跑动半径。
作者注明：**瞄准逻辑未改动**；实验性，可能有 bug。

## 三、技术实现（这才是最有价值的部分）

源码已下载到 `D:\RE4\ref\crm\`：
```
CameraRelativeMovement.cpp   19,102 字节
CameraRelativeMovement.h      6,417 字节
```

### 3.1 注入点
```
PadXInputRead 内部
  ↓ ControllerTweaks.cpp 的 StoreRawAnalog hook 抓到原始的摇杆字
  ↓ CameraRelativeMovement_ProcessStick 直接把 Leon 的 ang_A0.y 改到目标朝向
  ↓ 再把左摇杆重写成「纯前进 / 纯后退 / 中性」
  ↓ 游戏自己的坦克转向逻辑就永远不会被触发
```

### 3.2 关键游戏结构偏移（原作者实测）
```
原始手柄内存布局（相对 hook 看到的 esi）：
  -0x48  u16  按键位
  -0x46  u8   左扳机
  -0x44  s16  左摇杆 X
  -0x42  s16  左摇杆 Y
  -0x40  s16  右摇杆 X

CameraControl::r0_34  = 0x0A 追尾相机 / 0x11 瞄准相机
cPlayer::ang_A0.y     = 玩家朝向（yaw）
deltaTime_70          = 1.0 等于 30 FPS 的一帧
```

### 3.3 Chase 模式数学
```
target = cameraYaw - 0.175(肩部偏移) - stickAngle
err    = wrap(target - playerYaw)
step   = clamp(err * (1 - (1-turnGain)^dt), ±maxTurnRate*dt)
newYaw = playerYaw + step
forward = (转向后剩余误差 < facingThreshold)
```

### 3.4 Detached 模式数学
```
CameraQuasiFPS::calcDepressionRatio 把右摇杆值 v 转成相机 yaw 偏移：
  offset = (-v / C_RANGE) * 1.0471976   C_RANGE = 42.3
  → 1 个单位 ≈ π 弧度

反向求值，用于把相机钉在目标世界朝向：
  u = -(camTarget - (baseYaw + 0.175)) / (127/42.3 * 1.0471976)
  u 不能正好是 0（游戏把 0 当作「右摇杆空闲」，只会衰减旧偏移），所以最小给 1e-6
```

### 3.5 状态门控（防穿模/防动画打架）
代码里明确排除的状态：
- `STA_SUB_SCRN` / `STA_TITLE` / `STA_TYPEWRITER`（UI 激活）
- 脚本事件接管（壁灯跳跃等），用 `PlGetStatus` 的状态位判断
- `r_no_0_FC != 0`（受伤/死亡/剧情/事件）
- `r_no_1_FD` 索引 `Pl_func_move_tbl`：悬崖下落、攀爬、梯子、推雕像/箱子等忽略左摇杆的状态
- `KeyStop`（游戏自己的输入锁，如商人开场）

### 3.6 线程注意
> 手柄处理（ProcessStick）和相机跑在不同线程，所以肩部偏移必须用**常量**，不能每帧读实测相机 yaw 去校正 —— 作者原话：会「把相机绕起来」。

## 四、PC 使用方式

1. Nexus 下载 `re4_tweaks - Camera-Relative Movement` 0.8
2. 解压 `dinput8.dll` + `dinput8.ini` 到 `Steam\steamapps\common\Resident Evil 4\Bin32\`
3. 进游戏按 **F1** 打开配置菜单 → **Controller 标签页**
4. 选 Chase 或 Detached，调转向响应 / 环绕速度 / 跑动半径

## 五、对 Switch 版的意义

**这份源码几乎就是 Switch 版的施工图。**

| 要素 | PC 现状 | Switch 需要做的 |
|---|---|---|
| 算法 | ✅ 纯数学，零依赖（`.h` 可直接复用） | 直接照抄 |
| 注入点 | PadXInputRead（x86 内联 hook） | 找 ARM64 的 PadRead 等价函数 |
| 玩家朝向 | `ang_A0.y`（已知偏移 0xA0 区域内） | 重新定位（结构布局不同） |
| 相机 | `CameraQuasiFPS::calcDepressionRatio` | 重新定位 |
| 状态门控 | 已有完整状态名清单 | 靠这些名字去 ARM64 侧 trace |
| 打包 | dll 注入 | IPS 补丁 + 代码洞（cave） |

**难度不降反升的地方**：IPS 只能写机器码，不能写 C++。要实现同样逻辑，得在 NSO 里找一段空白区域塞 ARM64 代码（code cave），再把 PadRead 的调用跳过去，算完再跳回来。工作量比 PC 的 dll 大一个数量级。

**难度降低的地方**：不再是盲找——原作者已经把「要 hook 哪个函数、改哪个字段、跳哪些状态」全写清楚了，我按这份清单去 ARM64 侧逐个对号入座即可。

## 六、已落盘资料

```
D:\RE4\ref\
├── re4_gyro_aim_for_ns.zip          Switch 陀螺仪 mod（IPS + romfs 样本）
├── gyro\                            Switch 侧 IPS 结构已解析
├── crm\CameraRelativeMovement.cpp   PC 版 CRM 完整实现（19 KB）
├── crm\CameraRelativeMovement.h     PC 版 CRM 纯数学（6.4 KB）
└── web\
    ├── nexus950.html                Nexus 页面
    ├── mod950.json                  GraphQL 完整元数据
    └── pcgw_re4.html               PCGamingWiki RE4 UHD（含 mod 清单）
```
