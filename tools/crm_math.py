#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CameraRelativeMovement 数学层 —— 从 PC 版 .h 移植（纯数学，无游戏依赖）

来源：Moonlight-Starlight/re4_tweaks_crm 分支 CameraRelativeMovementVK
      D:\\RE4\\ref\\crm\\CameraRelativeMovement.h

作用：
  - 先在 PC 上用真实参数验证算法行为
  - 之后把同样的公式翻成 ARM64 汇编/机器码，塞进 Switch NSO 的 code cave

约定：
  yaw 单位弧度；左摇杆右推会「减小」玩家 ang_A0.y
  左摇杆 x 右为正、y 上为正，范围 [-1, 1]
  dt 是游戏的 deltaTime，1.0 = 30 FPS 的一帧
"""
import math

PI = math.pi
SHOULDER_OFFSET = 0.175   # 相机 yaw 减 Leon yaw（追尾相机稳定时的实测值 0.167~0.184）


class Config:
    def __init__(self, **kw):
        self.deadzone = 0.25          # 左摇杆模长低于此值视为中立
        self.turn_gain = 0.10         # 每 30FPS 帧闭合的剩余角度误差比例
        self.max_turn_rate = 0.20     # 每 30FPS 帧最大转角（弧度）
        self.facing_threshold = 1.22  # 只有进入该角度内才开始走
        self.shoulder_offset = SHOULDER_OFFSET
        self.drift_left = 0.0         # 左摇杆左/右方向的漂移忽略量
        self.drift_right = 0.0
        self.backpedal = True         # Chase: 摇杆后区后退走；Detached: 全方向前进
        self.rear_enter = 2.0         # 进入后区的角度（约 115°）
        self.rear_exit = 1.8          # 退出后区的角度（约 103°）
        for k, v in kw.items():
            setattr(self, k, v)


class State:
    def __init__(self):
        self.in_rear = False


class Output:
    def __init__(self):
        self.active = False
        self.new_yaw = 0.0
        self.forward = False
        self.backward = False


def wrap_angle(a):
    a = math.fmod(a, 2.0 * PI)
    if a > PI:
        a -= 2.0 * PI
    elif a <= -PI:
        a += 2.0 * PI
    return a


def detached_config(c):
    """Detached 模式：无肩部偏移，全方向前行"""
    c2 = Config(**{k: getattr(c, k) for k in dir(c) if not k.startswith('_') and not callable(getattr(c, k))})
    c2.shoulder_offset = 0.0
    c2.backpedal = False
    return c2


def remove_drift(x, drift_left, drift_right):
    drift = drift_left if x < 0.0 else drift_right
    a = abs(x)
    if a <= drift:
        return 0.0
    a = (a - drift) / (1.0 - drift)
    return -a if x < 0.0 else a


def update(st, stick_x, stick_y, camera_yaw, player_yaw, dt, cfg=None):
    """核心：算出新的玩家 yaw，以及该给游戏报「前进/后退/中立」"""
    cfg = cfg or Config()
    out = Output()
    out.new_yaw = player_yaw

    if math.hypot(stick_x, stick_y) < cfg.deadzone:
        st.in_rear = False
        return out

    x = remove_drift(stick_x, cfg.drift_left, cfg.drift_right)
    stick_angle = math.atan2(x, stick_y)   # 0 = 上，正 = 右，±pi = 下
    abs_angle = abs(stick_angle)

    if not cfg.backpedal:
        st.in_rear = False
    elif not st.in_rear and abs_angle > cfg.rear_enter:
        st.in_rear = True
    elif st.in_rear and abs_angle < cfg.rear_exit:
        st.in_rear = False

    k = 1.0 - math.pow(1.0 - cfg.turn_gain, dt)
    max_step = cfg.max_turn_rate * dt
    out.active = True

    if st.in_rear:
        # 后退：保持面向，摇杆横向分量用来转身（转向率，不追目标角，避免和游戏自身的
        # 「后+跑=快速转身」打架）
        side = math.atan2(x, -stick_y)
        step = max(-max_step, min(max_step, -side * k))
        out.new_yaw = wrap_angle(player_yaw + step)
        out.backward = True
        return out

    # 追尾：朝「相对于实时相机」的摇杆方向转（减掉肩部偏移，稳定时正好是 Leon 的朝向）
    target = wrap_angle(camera_yaw - cfg.shoulder_offset - stick_angle)
    err = wrap_angle(target - player_yaw)
    step = max(-max_step, min(max_step, err * k))

    # 直走：忽略微小误差，避免相机稳定过程让他左右找方向
    if x == 0.0 and abs(err) < 0.04:
        step = 0.0

    out.new_yaw = wrap_angle(player_yaw + step)
    out.forward = abs(err - step) < cfg.facing_threshold
    return out


# ---------------- Detached 相机相关 ----------------

# CameraQuasiFPS::calcDepressionRatio 把右摇杆值 v 转成相机 yaw 偏移：
#   offset = (-v / C_RANGE) * 1.0471976   C_RANGE = 42.3
C_RANGE = 42.3
RATIO_PER_UNIT = (127.0 / C_RANGE) * 1.0471976


def matrix_yaw(m02, m22):
    """玩家矩阵 Z 轴的 yaw（与 ang_A0.y 同约定）"""
    return math.atan2(m02, m22)


def pinned_camera_offset_unit(camera_target, base_yaw):
    """求让相机停在 camera_target 的右摇杆单位值。不能正好 0（游戏把 0 当摇杆空闲）"""
    u = -wrap_angle(camera_target - (base_yaw + SHOULDER_OFFSET)) / RATIO_PER_UNIT
    u = max(-1.0, min(1.0, u))
    return 1e-6 if u == 0.0 else u


def orbit_step(rx, speed, dt, deadzone=0.20):
    """右摇杆 X → 相机 yaw 变化。平方响应便于微调，右推相机右转（yaw 减小）"""
    a = abs(rx)
    if a <= deadzone:
        return 0.0
    v = min((a - deadzone) / (1.0 - deadzone), 1.0)
    return (-1.0 if rx > 0.0 else 1.0) * v * v * speed * dt


def run_by_tilt(was_running, stick_x, stick_y, run_radius, deadzone=0.25):
    """左摇杆超过 run_radius 开始跑，掉到低 0.10 才停，避免边缘抖动"""
    if run_radius >= 0.995:
        return False
    tilt = math.hypot(stick_x, stick_y)
    exit_radius = max(deadzone + 0.05, run_radius - 0.10)
    return tilt > exit_radius if was_running else tilt >= run_radius


# ---------------- 自检 ----------------

def selftest():
    ok = 0
    fail = 0

    def check(name, cond, detail=""):
        nonlocal ok, fail
        if cond:
            ok += 1
            print("  [OK ] %s %s" % (name, detail))
        else:
            fail += 1
            print("  [BAD] %s %s" % (name, detail))

    print("=== 自检 ===")

    # 1. 中立
    st = State()
    o = update(st, 0.0, 0.0, 0.0, 0.0, 1.0)
    check("中立摇杆不激活", not o.active and not o.forward and not o.backward)

    # 2. 直走：摇杆正上，相机 yaw 与玩家一致 → yaw 不变，报前进
    st = State()
    o = update(st, 0.0, 1.0, SHOULDER_OFFSET, 0.0, 1.0)
    check("摇杆正上 + 相机对齐 → 前进", o.active and o.forward and abs(o.new_yaw) < 1e-6,
          "yaw=%.6f" % o.new_yaw)

    # 3. 右推：应该朝相机右侧转（yaw 减小）
    st = State()
    yaw = 0.0
    for _ in range(30):
        o = update(st, 1.0, 0.0, SHOULDER_OFFSET, yaw, 1.0)
        yaw = o.new_yaw
    check("持续右推 → yaw 收敛到 -pi/2 附近", abs(abs(wrap_angle(yaw)) - PI / 2) < 0.15,
          "yaw=%.4f (期望 ≈ %.4f)" % (yaw, -PI / 2))

    # 4. 后推：进入后区，报后退，面向基本不变
    st = State()
    yaw = 0.0
    for _ in range(10):
        o = update(st, 0.0, -1.0, SHOULDER_OFFSET, yaw, 1.0)
        yaw = o.new_yaw
    check("摇杆正下 → 后退且面向几乎不变", o.backward and abs(yaw) < 0.6, "yaw=%.4f" % yaw)

    # 5. 最大转角限速
    st = State()
    o = update(st, 1.0, 0.0, SHOULDER_OFFSET + PI, 0.0, 1.0, Config(turn_gain=1.0))
    check("单帧转角不超过 maxTurnRate", abs(o.new_yaw) <= 0.2001, "Δ=%.4f" % o.new_yaw)

    # 6. 死区
    st = State()
    o = update(st, 0.1, 0.1, 0.0, 0.0, 1.0)
    check("死区内不激活", not o.active, "模长=%.3f" % math.hypot(0.1, 0.1))

    # 7. Detached：全方向前进（后推最终也 forward，且永不 backward）
    #    注意：转身需要多帧累计，单帧 180° 转不过来，所以要迭代到稳定
    cfg = detached_config(Config())
    st = State()
    yaw = 0.0
    saw_backward = False
    for _ in range(60):
        o = update(st, 0.0, -1.0, 0.0, yaw, 1.0, cfg)
        yaw = o.new_yaw
        saw_backward = saw_backward or o.backward
    check("Detached 后推 → 最终 forward 且从不 backward",
          o.forward and not saw_backward,
          "yaw=%.4f forward=%s" % (yaw, o.forward))

    # 8. 漂移去除
    check("漂移去除边界", remove_drift(0.10, 0.15, 0.15) == 0.0 and
          abs(remove_drift(1.0, 0.15, 0.15) - 1.0) < 1e-9)

    # 9. 相机钉住：反算单位值能还原目标
    for target in (-1.2, -0.3, 0.0, 0.45, 1.1):
        u = pinned_camera_offset_unit(target, 0.0)
        back = u * RATIO_PER_UNIT
        check("pin 反算 %.2f" % target, abs(abs(wrap_angle(back)) - abs(wrap_angle(target - SHOULDER_OFFSET))) < 1e-3,
              "u=%.6f" % u)

    # 10. 摇杆单位 → 相机偏移量级
    check("1 单位 ≈ pi 弧度", abs(RATIO_PER_UNIT - PI) < 0.05, "%.4f" % RATIO_PER_UNIT)

    print("\n结果: %d 通过 / %d 失败" % (ok, fail))
    return fail == 0


if __name__ == "__main__":
    import sys
    sys.exit(0 if selftest() else 1)
