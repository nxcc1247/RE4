# 生化危机 4 原版现代操作 MOD v1.1

适用于 Nintendo Switch《生化危机 4》原版 1.0.2。使用 Atmosphère 加载，游戏 Title ID 为 `010099A00BC1E000`。

## 本次更新

- 加入体感瞄准，支持普通举枪和狙击镜。狙击镜开镜过渡完成后生效，举刀时停用。体感默认开启，可在游戏控制设置里关闭。
- 游戏控制设置新增「标准」和「现代」两套键位，首次使用默认「标准」。切换到现代键位后，艾什莉躲藏提示会跟随实际按键。
- 「自动 QTE」子菜单可分别开启「自动关卡 QTE」「自动解围 QTE」和「自动头目 QTE」，三项默认关闭。「自动头目 QTE」覆盖村长木屋开场的闪避。
- 举枪时左右移动右摇杆，镜头会同步跟随。改善拔刀和开火时的动作衔接，并修正 Red9 的激光与弹道偏差。
- 拾取物品时直接收取，提示会显示物品名称、数量和可用的物品模型。背包空间不足时进入整理界面，取消拾取会将物品留在原处。完成整理后直接返回游戏。

## 安装或升级

1. 在 Switch 上完全退出游戏。解压 `RE4-Modern-Controls-v1.1-Switch.zip`。
2. 如果安装过旧版现代操作 MOD，把它的补丁文件夹移出 SD 卡的 `atmosphere/exefs_patches/`。常见文件夹名为 `RE4-Modern-Controls` 或 `RE4-Modern-Controls-v1.0`。备份原有的 `atmosphere/contents/010099A00BC1E000/exefs/subsdk1`。
3. 把压缩包中的 `atmosphere` 文件夹复制到 SD 卡根目录并合并。同一版本应有四个 IPS 文件和一个 `subsdk1`。
4. 结束文件传输后重新启动游戏。在游戏的控制设置里调整体感、键位方案和自动 QTE。

## 卸载

完全退出游戏，将 `atmosphere/exefs_patches/RE4-Modern-Controls/` 和此 MOD 安装的 `atmosphere/contents/010099A00BC1E000/exefs/subsdk1` 移出 SD 卡上的加载路径。需要回到先前版本时，将第 2 步备份的文件恢复到原位。

Switch 实机已确认村长木屋开场闪避和拾取数量显示。武器包和高清中文包的共存安装方法见随包附带的《兼容 MOD 说明》。
