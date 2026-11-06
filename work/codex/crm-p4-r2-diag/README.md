# P4R2-Fix 掌机右杆实机采集

用户已确认，在 Joy-Con 插在 Switch 两侧的掌机模式下，P4R2-Fix 恢复了左杆，松开右杆后镜头还会自转。这套临时配置用 Atmosphère 的只读日志指令核对运行中的补丁、手柄输入和镜头状态。

读档后，在空地不举枪。右杆松开时点一次十字键上，右杆向右推住时点一次，松开后再点一次。每次点按都要松开，中间不需要打开菜单。

单次会话使用 D 盘下同一目录保存事务和原件。依次使用 `diag_operator.py Install --dbi --session <目录>` 和 `diag_operator.py Collect --dbi --session <同一目录>`。第二步会收取本轮记录、还原原有作弊文件和日志。随后运行 `diagnostic.py decode <会话目录>/capture.log`。安装使用的固定文本哈希见 `schema.json`。掌机首轮部署的全局设置要求正常启动游戏时松开 L。

字段、签名与判断方法见 `FIELD-MAP.md` 和 `results-matrix.md`。收集到的实际选择器、已发布摇杆值和相机角度优先于离线复现。

采集格式采用 Atmosphère 官方的按键条件和日志操作码。[Atmosphère 作弊虚拟机文档](https://github.com/Atmosphere-NX/Atmosphere/blob/6b0c077b4c608a3a2ee712b8dc35fee87ceb62e8/docs/features/cheats.md)
