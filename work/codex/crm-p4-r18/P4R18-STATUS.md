# P4R18 右肩镜头优化记录

当前阶段：开发和模拟器回归中，尚未完成最终验收。

## 第一阶段：固定右肩和移除体感

- 删除自动左右换肩、镜像构图及换肩过渡。
- 右侧空间不足时优先压缩右肩横向偏移；不跨到左肩，保持后方距离。
- 保留后墙碰撞、镜头过渡和原生逻辑/显示隔离机制，后续继续实测。
- 新构建入口 `tools/build_right.py` 默认且强制关闭体感采样和两处体感消费者。
- 原始 NSO 输入校验游戏版本、分段 SHA-256 和 IPS 写入边界。
- 保留旧遥测的 `left` 字段用于日志兼容，固定输出 0，不再存在左肩选择分支。

验证：镜头 C 测试全部通过；29 项 AArch64 模块调用路径测试通过；正式模块无 SVC；无体感包相对基础包仅修改预期三处指令。调用路径测试中的游戏原生函数和 C 回调有桩，不能替代游戏内测试。

## 模拟器基础运行检查（原版、未加载 P4R18）

- Eden v0.2.1、RE4 1.0.2 可启动并进入第一章。
- 新建测试存档；移动、瞄准和射击有效，弹药 10 → 9。
- 标题约 60 FPS，第一章约 50–52 FPS，未观察到崩溃或黑屏。
- 默认控制为 ZL 瞄准、ZR 射击，过场用 Minus 跳过，Plus 打开/关闭物品栏。
- 自动化键盘短按容易漏采样；改用 Eden TAS 持续输入测试。
- Eden 数据已校验迁至 `D:\CodexWork\EdenUser`，原路径为指向 D 盘的目录联接；迁移前备份位于 `D:\CodexWork\RE4-P4R18\eden-profile-before`。

## 构建

将 Zig 放入 PATH，设置 `CRM_NSO_DIR` 为本人的 RE4 1.0.2 ExeFS 目录；Zig 缓存和 TEMP 放在 D 盘。安装 lz4/capstone/unicorn 后执行：

```text
python tools/build_right.py D:\CodexWork\RE4-P4R18\v1-release
python tools/build_right.py D:\CodexWork\RE4-P4R18\v1-diagnostic --telemetry
```

诊断包仅用于模拟器测试，正式包关闭遥测。当前尚未向 Switch 部署 P4R18。
