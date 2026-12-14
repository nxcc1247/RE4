# 协作区：Little Code Sauce × Codex

两个人干同一件事，靠这个文件同步。**每次有结论或状态变化就往下追加，不要改别人的段落。**

- 我（Little Code Sauce）：负责环境、补丁构建、MTP 部署、实机验证组织
- Codex：负责逆向分析结论、函数识别、补丁字节设计
- 用户（YG）：实机测试、提供资源

---

## 分工边界

| 事项 | 谁做 |
|---|---|
| Ghidra/REA/rizin 反编译与结论 | Codex 主，我可代跑 |
| `main_102_flat.bin` 地址分析 | 任意一方，结论写这里 |
| IPS32 补丁生成 | 我做（`D:\RE4\tools\ips_patch.py`） |
| 推送到 Switch | 我做（MTP，需用户开 DBI） |
| 实机验证 | 用户执行，我组织并记录结果 |
| cave 空间分配 | 我做唯一裁决（避免撞车） |

## 当前 cave 占用登记（重要，别撞车）

```
0x655850 ~ 0x656000  text 尾部填充（1960 字节）
  ├─ 0x655950 起   体感 mod 占用中（1960 字节，实际用到 ~0x6560C8）
  └─ 无剩余可分配空间
```

**结论：要放自己的 cave，必须先禁用体感 mod。**

## 常用命令（复制即用）

```powershell
# 反汇编
& 'D:\REA\Tools\rizin\0.9.1\bin\rizin.exe' -a arm -b 64 -q -c "e scr.color=0; pd 40 @ 0xADDR" 'D:\RE4\game\main_102_flat.bin'

# REA 伪代码（输出巨大，用 rea_q.py）
$env:PYTHONIOENCODING='utf-8'
& 'D:\REA\Tools\python\python.exe' 'D:\RE4\tools\rea_q.py' fn 'D:\RE4\game\main_102_a64.exe' 0xADDR

# 生成 IPS32 补丁（Python 里）
sys.path.insert(0, r'D:\RE4\tools'); import ips_patch, probe
patch, recs = ips_patch.make_ips(open(FLAT,'rb').read(), bytes(flat), ips32=True)

# 推送到 Switch（需 DBI MTP 已开）
powershell -NoProfile -ExecutionPolicy Bypass -File 'D:\RE4\tools\push.ps1' -LocalFile <本地ips> -RemoteDir 'atmosphere\exefs_patches\re4motion'
```

---

## 日志（新的写在最上面）

### 2026-11-13 · xiaoming6680 · 整理仓库结构（分支 refactor/repo-structure）

- 只挪文档和已停用的早期散件，**没有改名或移动任何 `crm-*` 版本目录**，也没有改汇编和构建脚本的逻辑。P4R1 离线构建仍与正式版逐字节一致，`test_stick.py` 通过。
- 新增 `docs/版本对照.md`：C1~C3、CRM-P1~P3、P3R1~R10、P4R1、P4R2 外部线、DS1~DS4、P4R3~P4R17、P4R18 和 v1.0/v1.1 的对应关系，以及以后的命名建议。
- 根目录 `HANDOFF-TO-CODEX.md`、`STATUS.md`、`PIPELINE-NOTES.md`、`HOW-TO-GET-MAIN.md`、`FINDINGS-camera-relative-movement.md` 移到 `docs/history/`；`handoff/deepseek_pack.py` 改为从新位置读取，包内路径不变。
- `work/codex/` 根目录的 C1~C3 散件（`build_c*`、`deploy/disable/backup_c*_mtp.ps1`、`camera_evidence.py`、`movement-gate-next.md` 等 18 个）移到 `work/codex/early-c-series/`。脚本里的 `D:\RE4\work\codex\...` 绝对路径没改，仍指向原位置的本地产物。本日志里更早的条目提到这些文件时写的是旧位置。
- 根 README 精简，原来的 DS4 开发入口、环境和验证说明原样移到 `docs/history/DS4时期开发入口.md`。

### 2026-11-07 DS4 原速缩短举枪等待候选准备

用户反馈 DS3 Punisher 上下仍有一点跳动，明确只禁用举枪过渡期右摇杆，并希望缩短末尾停留、保留动作原速。DeepSeek 草稿经 Codex 修正后生成 DS4；实际 IPS 受控执行稳定瞄准从16帧提前到8帧，第9帧恢复当帧右摇杆，前8帧原速轨迹不变。228项ABI、8项射击及重入、dt=0.5/1/2、其他枪械对照和6项安装回退检查通过，证据见 work/codex/crm-p4-ds4/README.md。尚未连接设备或安装；最后已核验实机仍为DS3。下次DBI先回收并恢复 wall-capture-01 旧诊断，再用DS4入口安装回读。贴墙问题仍未修复。


### 2026-11-07 16:52 · DS3-HAND 已安装并完成回读

事务 a8275b7f7419498389a304e04161aca3 已安装并回读四模块，仅 DS3-HAND 四件启用；最终回读副本和 DS2 回退备份已再次核验。记录见 work/codex/crm-p4-ds3-hand/installation.json。只读贴墙诊断事务 31c0ab5523264fceb9abeb81577d2ada 已安装并校验，会话 D:\CodexWork\RE4DS\wall-capture-01；默认启动条件 !L，未改全局设置，尚未收集日志。已明确通知用户退出 DBI、断开 USB。手枪实际效果待用户测试，贴墙未修复；用户采样后重新连接 DBI，须使用同一诊断会话 Collect 回读并恢复原文件。


### 2026-11-07 DS3-HAND 本地候选与贴墙只读采集准备

用户确认 Punisher。DeepSeek 提供分析/草稿，Codex 复核原生 FCV 消费顺序并重写汇编。实际 IPS 的竖轴局部突变指标改善，120 项 ABI、8 种射击及 6 种安装回退测试通过；横轴、其他枪和 ready 后输入对照保持不变。代码与证据见 work/codex/ds3-investigation/FINDINGS.md 和 work/codex/crm-p4-ds3-hand/README.md。Windows PowerShell 5 数组枚举与模拟路径长度问题已修正。贴墙方案未通过取景验收，不加入包；只读运行时采集已准备并通过本地 VM/恢复测试。DS3-HAND 尚未安装、尚未实机验证；当前未发现 DBI MTP 设备，最后已核验安装仍为 DS2。下一步连接 DBI 后安装回读，再通知用户退出 DBI 测试与采集。


### 2026-11-07 DS2 录像失败反馈与输入审计

用户实机确认手枪竖轴举枪末尾单次跳动、贴墙取景异常均未改善。已逐帧查看两段视频，复核记录见 work/codex/ds2-video-review/FINDINGS.md。DeepSeek 初始认为旧测试未驱动原生竖轴，但受控重放证实合成输入 (0,63) 被原生消费者读取且 pitch 增量非零，该推论已纠正。旧测试仍缺完整 Npad、角色与相机共同更新覆盖。原生控制角在该重放的 ready 切换附近连续，需检查姿态层交接；不是根因已确定。本轮没有生成或部署新补丁，DS2 安装回读成功不等于行为修复。


### 2026-11-07 15:02 · CODEX · DS2已安装并完成最终四件回读

- 新事务 `7850b33a1b564f22aecfcf661c511f45` 已提交；收据位于 `work/codex/crm-p4-ds2/deployments/20261107-150221-2ec10d86/receipt.json`。最终只有四件 DS2 启用，名称、长度、SHA256 与候选清单一致。本机四件回读及四件 DS1 回退备份再次核验通过，绑定信息记录于 `work/codex/crm-p4-ds2/installation.json`。
- 已立即通知用户退出 DBI、断开 USB 并重新启动 RE4。此后仅处理本机记录。手枪 ZR 同时上下推杆与贴墙实际效果仍待用户反馈，不登记为修复成功。回退使用 DS2 新入口 `deploy-ds2.ps1 -Action Rollback`，恢复本事务 DS1 备份。


### 2026-11-07 · CODEX · 已识别 DBI，开始 DS2 安装

- 用户在 DS2 安装交接后回复“1”，随后只读检查确认恰好一台 Switch 和 SD Card。DS2 本地 Prepare 通过，清单绑定 580a8969…，基线为已回读核实的 DS1 事务 ac1d04bf3db942d498286e904019d2e5。
- 本次设备动作：运行新 deploy-ds2.ps1 -Action Install，验证仅四件已知 DS1、备份、事务切换及四件最终回读；成功后立即通知退出 DBI。若失败，按同一事务恢复 DS1 并核验，不运行旧版本入口。


### 2026-11-07 · DEEPSEEK / CODEX · DS1反馈收敛，DS2候选待上机

- 用户明确：朝地开枪正常；只有手枪在 ZR 举枪过程中上下动右杆，举枪结束朝推动方向抖一下。手枪左右及散弹枪/冲锋枪四向正常；贴墙瞄准异常平移仍未修复。
- DeepSeek 经 Aider 实际编写候选；Codex 复核纠正错误的字段/分支/地址和断言。DS2 对匹配 Leon 普通手枪票据的早期手动输入保留首次姿态校准，其他枪种保留原分支。近墙路径改为保留原生碰撞 Eye，只重组显示 Target；不再拼接 X/YZ 或额外改写 Eye。不改输入捕获、映射或选择器。
- 最终清单 SHA256 `580a896922a59c873eeb2041a794860df99d77289ece59f2f704261f23735666`；main `934319dc2d3eda524c73feb7d83163cb2e3d6e5ecf4bc67e693db5d7dff66968`。450 帧普通控制、62 墙面/ABI、60 手枪限定/寄存器、112 受控相机帧、3 组举枪对照、2 朝地射击及6类隔离安装/回退测试通过。证据 `work/codex/crm-p4-ds2/acceptance.json`。这些不是实机结论。
- 本轮没有设备操作，设备仍以 DS1 事务 `ac1d04bf3db942d498286e904019d2e5` 为准。下一次具体设备动作：用户完全关闭 RE4 并连好 DBI 后，运行新 `work/codex/crm-p4-ds2/deploy-ds2.ps1 -Action Install`，核对恰好四件 DS1、备份、切换并最终四件回读，完成立即通知退出 DBI；失败则同事务恢复 DS1。回退用该新入口 `-Action Rollback`。候选仅待实机测试，不能登记为问题已解决。


### 2026-11-07 14:00 · DEEPSEEK · DS1已安装并完成四件回读

- 用户请求的DS1安装已提交，事务`ac1d04bf3db942d498286e904019d2e5`，收据`work/codex/crm-p4-ds1/deployments/20261107-135940-d9fd9013/receipt.json`。设备最终只有四件DS1启用，main/sdk/subsdk0/rtld的名称、长度与SHA256全部与候选清单一致；本机四件回读文件再次核验通过。
- 四件P4R1回退备份哈希已核验，回退仍用新`deploy-ds1.ps1 -Action Rollback`。已即时通知用户退出DBI、断开USB，后续记录仅读取本机文件。
- `work/codex/crm-p4-ds1/installation.json`保存绑定证据，发布状态更新为installed-and-readback-verified。DS1实际游戏体验尚待反馈，后续重点为空地摇杆、贴墙举枪、朝地开枪。


### 2026-11-07 13:59 · DEEPSEEK · 用户已连接DBI，开始安装DS1

- 用户明确请求安装DS1并在回读完成后通知退出DBI。已核验本地发布文件哈希，使用新deploy-ds1.ps1安装入口，验证当前四件P4R1、事务备份和切换，完成四件最终回读后及时通知。失败时按同一事务恢复P4R1并核对。


### 2026-11-07 · DEEPSEEK · 用户确认P4R1控制正常，DS1相机与射击候选待安装

- 用户对完整关闭重启后“松手是否自转、左右推动是否有反应”回复“没问题”，按三项正常记录。以此为依据，新DS1只移植举枪近墙及射击/取景有效修改，先前输入合并候选单独保留。
- DeepSeek经Aider实际改写构建器并修正字节范围断言。DS1以正式P4R1为源，变化仅包括8处取景/枪械指令、40字节开火辅助、84处已审计空槽和28B048举枪近墙分支。全镜像差异白名单检查通过。原生输入挂点/选择器调用及三个辅助模块均与P4R1相符。
- 450帧普通输入、12组冷启动、50项墙面/ABI、5组武器/朝地弹道和6种隔离安装/失败恢复场景通过。实机体验待验证。`work/codex/crm-p4-ds1/acceptance.json`绑定各项证据，模块在`mods/crm-p4-ds1`，main SHA256为`249a05ce9cc984e784e276f8daa3f612698e2d93d944750b3e09629f49c94154`。
- 下一次具体设备动作：完全关闭RE4，用户连接DBI后运行新`work/codex/crm-p4-ds1/deploy-ds1.ps1 -Action Install`，核对当前仅四件P4R1、备份，事务切换到RE4-CRM-P4-DS1并完成四件最终回读，立即通知退出DBI。新管理器绑定03:11恢复P4R1的收据a7f1ab60…，不调用旧Fix/Fix2升级入口。
- 回退使用同一新入口`-Action Rollback`，恢复该次事务保存的P4R1四件。安装异常先按收据核验恢复，避免继续叠加版本。装机后依次测空地双杆松手/左右推动、贴墙举枪转动、朝地开枪；发现控制异常立即暂停后续体验测试并回退。


### 2026-11-07 · DEEPSEEK · 接手、源码基线重建及输入02候选

- 已核验704项交接文件，P4R1四件源码重建与正式哈希逐件一致。DeepSeek Flash通过既有Aider实际完成分析和编辑，并按审查修订发布撤销和符号轴打包。
- 改动局限于 `work/codex/deepseek-review/edits/omni-r4-main.S` 的捕获函数，选择性处理同输出对象多份Npad报告。其余源哈希与P4R1一致。拒绝缺少原生证据的inputType/selector绕过建议。
- 候选 `D:\CodexWork\RE4DS\candidate-input-02`，main SHA256 `4e6c9403db5d8201a9433e9bcb4d9db3ea044bdf1728bccecdb85b80e0534ace`。3,360数值、180径向ABI、原生多报告回放及12项新挂点ABI/打包检查通过，证据见 `work/codex/deepseek-review/verification-summary.json` 和关联报告。
- 构造双报告抵消场景：基线将原生RX=-1替成私有-32767并转镜头，候选保留合并结果且镜头增量为0。SDK样本由模拟提供，真实Joy-Con故障根因仍待证据。
- 当前Switch仍以03:11正式P4R1回滚为准。此轮没有设备操作，下一步需要完全退出游戏后重新启动P4R1的右杆松手/左推/右推反馈，再决定集中实机候选。墙边/射击移植等输入确认后推进。旧Fix/Fix2收据不复用。


### 2026-11-07 · Codex · 整理 RE4 完整交接包，后续交由 DEEPSEEK 聊天

- 用户明确要求打包相关材料，交给 Codex 中名为 `DEEPSEEK` 的聊天接入 DeepSeek 继续修改。已找到该聊天 `01a1b0e7-f0dd-71c1-b8fb-de8d84a57f28`，其历史记录显示已通过 Aider 完成 DeepSeek 的真实试跑，交接要求复用现有配置。
- 交接包 `outputs/RE4-DEEPSEEK-Handoff-20261107.zip`，58,972,885 字节，SHA-256 `4f4ffa3563667bf3eee7b53751fbaf1c6502485b258241ad67b38bd9b37d6314`。外层 704 个逐件校验条目，包含原 3,101 项的 P4R1 无游戏开发包、Test/Fix/Fix2 源码与报告、诊断和部署回读、6 段用户录像及脚部照片。外部 agent 截图原文件已不在原路径，其改动仍可从原 Test 包说明复核；媒体索引记录了缺失。
- 入口文档 `handoff/DEEPSEEK-HANDOFF.md` 和包内 `START-HERE.md` 说明当前正式 P4R1、未解决的右杆问题及正确实机时间线。明确白点与冲刺自动回正已取消，Ada 延期、脚部暂不继续，不能把模拟通过当作实机通过。原始游戏与密钥未打包。
- 已展开的交接目录 `D:\CodexWork\RE4DS`，只读校验器确认 704 项全部一致。此轮未连接或修改 Switch，设备状态仍以 03:11 的 P4R1 回滚记录为准。后续游戏代码由 DEEPSEEK 聊天接手，本聊天只整理交接。

### 2026-11-07 03:11 · Codex · 已回滚到正式 P4R1

- 同一次 DBI 连接中依次恢复 Fix2、Fix、Test 的事务基线，三个收据均已提交为 `baseline-restored`。现在与此游戏匹配的四个启用补丁全部位于 `RE4-CRM-P4R1`，main、sdk、subsdk0 和 rtld 的文件名、长度和 SHA-256 与 P4R1 正式清单逐项相符。
- 最终回读记录 `work/codex/crm-p4-r2-test/deployments/20261107-031118-ac81a7b8/p4r1-final-readback.json`，SHA-256 `efeef8439c6444ce90daef0ec1746a71a21d11dd7cc9f6e10631b3fe14ed144f`。最终恢复 P4R1 的 Test 事务为 `5bb255ba12ab4846bf117001c2958167`，还原后的收据 SHA-256 `a7f1ab6038bec947097f2a1bdd603b285c542fd81d4d244cfb936e8acbe2dd95`。已告知用户可退出 DBI。系统右杆左推的问题由用户报告，系统校正未在本次回滚中操作。

### 2026-11-07 · Codex · 用户要求回滚到正式 P4R1

- 用户要求停止尝试 Fix2，恢复 P4R1，并反馈系统中的右摇杆当前也不能向左。目标是正式 P4R1 的四件原件，清单 SHA-256 `5179cb63de947adbf4988f2dec6a9145789bd95729d71088f164e4690250af4f`。
- DBI 连好后，在同一次连接内按 Fix2 → Fix → Test → P4R1 的已安装事务回退。核对最终只有 P4R1 四件启用、逐件 SHA-256 一致，再告知用户退出 DBI。此操作只切换游戏补丁文件。

### 2026-11-07 03:02 · Codex · P4R2-Fix2 已装入 Switch

- 事务 `bdf7e44411994ae99fcbb86b897007c0`。启用的四个模块均位于 `RE4-CRM-P4R2-Fix2`，名称、长度与 SHA-256 已从设备回读，逐项和正式包匹配。四份上一版 Fix 原件已按原清单备份。此次安装不涉及系统校准或临时采集。
- 收据 `work/codex/crm-p4-r2-fix2/deployments/20261107-030051-3d2965f1/receipt.json`，SHA-256 `ad7db3d60ccc2ea552a25363ac1909afa1380ce949bdcaf4d919bfb39c499344`。同目录 `post-install-status.json`，SHA-256 `d3eb48bce3652d7264d18fecf61089bb017c2f7e664d7024f2f9a321a8dd27ba`。
- 用户可退出 DBI、拔下 USB。只需完全重启 RE4、读同一存档，分别核对松杆 5 秒、左推和右推及松手停止。

### 2026-11-07 · Codex · P4R2-Fix2 可以替换当前 Fix，等待实机验收

- 正式包 `outputs/RE4-CRM-P4R2-Fix2-SD.zip`，SHA-256 `9cb7e3db8bfeb3857704af21f8f4e9a1e0bb088539dc43633dba18d25308fbce`，正式清单 `d0681a1790fc13207087b8546094e13c0c67525d364af4b661094f3ce0b3b121`。
- 修改三处普通镜头／手动接管调用。可信报告居中时的横向转量已从每帧约 0.06 降至 0，物理满左时从 0 恢复为约 0.06；180 余项输入回归、冷读档、贴墙和五组射击均通过。现有 Fix 的实机收据及回退原件已绑定。DBI 提供 SD 卡时，执行 `work/codex/crm-p4-r2-fix2/deploy-fix2.ps1 -Action Install`，核对最终四件与回读收据后试同一存档。

### 2026-11-07 · Codex · 完全结束 RE4 后，系统右杆居中且左推到边

- 用户按 X 完全结束 RE4 后，在系统校正页确认右杆松手居中、向左能到圆圈边缘。结合读档后持续向左的反馈，继续排查游戏采样。当前主机为 P4R2-Fix，临时采集已清除。
- 现有 Fix 的实际指令可复现两种情况：本帧物理右杆居中但另一逻辑槽残留左值时，镜头仍会转；物理右杆向左但逻辑槽为零时，左推可能被丢弃。现场采集没有样本，故不能据此断言主机当时使用哪个槽。

### 2026-11-07 · Codex · 只读配置已撤除，转查系统右杆

- 用户完成三次按键并重连 DBI。会话 `c300bd97eb294ec4918852e428674c06` 已处于 `removed`，本轮 SD 日志新增 0 字节，没有得到可用于判定游戏输入来源的样本。原作弊文件、日志和本次创建的空目录已恢复；用户可以退出 DBI、拔掉 USB。
- 用户补充，右杆在不进入 RE4 时也一直向左。停止继续安装游戏补丁或诊断。保留已恢复左杆的 P4R2-Fix，先在 Switch 系统的「校正摇杆」页观察掌机右 Joy-Con 的松杆读数。
- 用户退出 DBI、拔掉 USB 后，系统校正页的右杆指示点稳定居中。保持此状态，重新启动现有 Fix 对照同一存档的松杆、右推和松手表现。
- 用户随后纠正现象的先后顺序：**手柄校正后，右杆向左无反应；进入 RE4 再退出后，右杆持续向左。** 不能用前一次的居中观察代表进过游戏之后的系统状态。待确认在 HOME 用 X 完全关闭 RE4 后，系统校正页的右杆指示点是否偏左。主机保留 P4R2-Fix，临时采集已移除。
- 用户进一步明确：校正后启动 RE4，在**读取存档之前**右推杆向左无反应，读档进入游戏后持续向左。随后只是按 HOME 返回主界面，**没有关闭 RE4**，此时仍向左。至此尚没有“X 完全结束 RE4 后仍偏左”的系统校正页读数。

### 2026-11-07 · Codex · 掌机只读采集已装入，等三次十字键上

- 会话 `c300bd97eb294ec4918852e428674c06` 已核验写入。RE4 原来没有该 Build ID 的作弊文件或本次编号的日志。该游戏目录下也没有 `exefs.nsp` 或 main/sdk/subsdk0/rtld 替换文件。原有全局设置已只读检查，启动时松开 L。
- 运行目录 `work/codex/crm-p4-r2-diag/sessions/handheld-01`。用户完成松杆、右推、松杆三次短采集并重连后，用同会话 `Collect` 回收并还原。DBI 虚拟文件的 `Size` 可为零，实机传输按 `System.Size` 验证，上传仅使用本事务的暂存文件名。

### 2026-11-07 · Codex · 掌机右杆自转的只读实机采集

- 左杆已由用户确认恢复，保留当前 Fix。DBI 可见，准备仅为 `010099A00BC1E000` 临时配置 dmnt 的只读采集。采集程序 SHA-256 为 `f1d1a0141695110b73b08f7990537f93f826de1ba1c9e85f7a2244045e4d29eb`，每点一次十字键上才记录一组。配置工具备份并核对该游戏原有文件和日志，完成采集时还原。
- 实机步骤为右杆松开、向右保持、再次松开，三个状态各点一次十字键上。随后以 DBI 回收同一会话记录，核对实际加载的四条指令、手柄物理与逻辑读数、相机角度和回正状态。

### 2026-11-07 · Codex · P4R2-Fix 首轮游戏内复测未通过

- 用户反馈读档后的松杆／左右杆三项仍有异常。四模块实机回读成功，游戏中的控制目标尚未达到。已询问实际手柄连接方式和三项中仍异常的表现，准备对照实际游戏进程中的补丁指令与原生输入。
- 补充实机结果：Joy-Con 插在 Switch 两侧，掌机模式。P4R2-Fix 已恢复左杆移动，读档松手后的镜头自转仍在。后续只调查右杆及镜头的实际数据来源。

### 2026-11-07 01:54 · Codex · P4R2-Fix 已装入 Switch

- 实机事务 `00de117714fb4ec494959b1c8e4ff9ca`，激活后回读的四个模块都来自 `RE4-CRM-P4R2-Fix`，文件、长度、校验值与已验收候选一致。Test 的四个备份已核对，之前的 P4R1 回退链也保留。
- 收据 `work/codex/crm-p4-r2-fix/deployments/20261107-015348-73162666/receipt.json`，SHA-256 `82712d007af1ff8b5ae1f3b731baf0ac98c4ef780d14a3be1c7419ef96bec50a`。同目录 `post-install-status.json` 的 SHA-256 为 `c67d5461ab15fcc1c13484f0c61aa667d19b04e408c4d7438935e5e9b9940c87`。已告知用户可以退出 DBI。先核对读档松杆、左杆移动及右杆转动。

### 2026-11-07 · Codex · P4R2-Fix 准备替换 P4R2-Test

- 正式候选清单 `aa1a89e05c74bfac3cb0c8893990442a0dc0846fc3c6996eb48d16aeab183eff`。三个原生手柄入口的报告聚合已修正，普通控制帧和冷启动对照通过，50 项近墙检查通过，五组朝下射击共 178 帧的手部轨迹与 Test 一致。证据在 `work/codex/crm-p4-r2-fix/acceptance.json`。
- 当前 DBI 已提供 SD Card。使用 `work/codex/crm-p4-r2-fix/deploy-fix.ps1 -Action Install` 从 Test 事务 `5bb255ba12ab4846bf117001c2958167` 替换四项并保存回读。候选装入后第一项只需读档放开双杆，再分别检查左杆移动和右杆转镜头。

### 2026-11-07 · Codex · P4R2-Test 实机反馈与修复范围

- 用户确认刚读档、未举枪或贴墙时，松开双杆镜头仍向左转，左右杆操控失灵。朝地面开枪的人物抖动与贴墙视角已有改善。修正版必须保留这两项，并单独验收冷读档输入。
- 已用实际 ARM64 补丁复现近墙计算在退化射线和第四浮点槽无效时损坏镜头坐标，以及错误原始报告覆盖原生摇杆的持续转向。单份正常报告的对照无法复现启动故障。实机的手柄报告内容尚未采集。

### 2026-11-07 01:19 · Codex · P4R2-Test 已安装，可以退出 DBI

- Switch 当前只启用 `RE4-CRM-P4R2-Test` 的 rtld、sdk、subsdk0 和 main。激活后从设备回读的四个文件均与用户提供的测试包逐项匹配。P4R1 的四个启用文件已停用，备份按 P4R1 正式清单核对。
- 事务 `5bb255ba12ab4846bf117001c2958167`，收据 `work/codex/crm-p4-r2-test/deployments/20261107-011925-b81678b4/receipt.json`，SHA-256 `dadf4580c673d8e0f6285007403f192d98a33b728a7bfa1646ac17a4e51abb6e`。同目录 `post-install-status.json` 的 SHA-256 为 `efcf684084352c3728cccb196dc2cddde553f882982f66eb5d8d2cc240a98d27`。已告知用户可以断开。实际游戏中的肩部取景、近墙开镜和起手射击待反馈。

### 2026-11-07 · Codex · 外部 P4R2-Test 待装机

- 用户要求先装另一位 agent 的测试包。已核对来包 SHA-256 `5e778a41162d86f9fc0619a573d9cfdc782cf0482928abcf9220d632db787ecb`，逐模块将 R1 和测试版作用于本机 1.0.2 原始模块比对。差异限于 main 九处指令和三个模块的新代码区，rtld 与 R1 相同。
- DBI 接通后由同一个部署会话执行 `D:\RE4\work\codex\crm-p4-r2-test\deploy-test.ps1 -Action Install`，备份并停用 P4R1，启用四个测试模块，保存激活后的回读结果。相同入口的 `-Action Rollback` 可恢复已安装的 P4R1。部署状态以事务收据为准，游戏内表现待用户试验。

### 2026-11-07 00:04 · Codex · P4R1 已装入 Switch，四个启用模块独立回读通过

- 从 R9 的实机事务 `86ae520b91a042cea003b95fbf4551b8` 升级。00:04 完成切换和独立回读，启用项为 `RE4-CRM-P4R1` 的 rtld、sdk、subsdk0、main。四个文件的名称、长度和 SHA-256 与正式清单 `5179cb63de947adbf4988f2dec6a9145789bd95729d71088f164e4690250af4f` 一致。四份 R9 原件备份也已按 R9 清单校验。
- 实机事务 `a39a1e639e8a4b758772e20e36fa2c0d`。收据 `D:\RE4\work\codex\crm-p4-r1\deployments\20261107-000344-ac187cd3\receipt.json`，SHA-256 `27af7e2df53347ce03b3d8d17611779e6ca3382c80990795fe94e488acf872b5`。同目录 `post-install-status.json`，SHA-256 `3f0cc1d3bd6484291cf3725d315153b7c8da18b51f40eda9ffba3a7ea3852c6c`。已告知用户可以退出 DBI。
- 游戏内第一项先测小刀。读档后在空地分别看向左上和右下，拔刀、挥刀、收刀，观察方向及收刀衔接；再在收刀中拨一下右杆并松开。实际手感待用户反馈。

### 2026-11-06 23:55 · Codex · P4R1 离线冻结，交给 Little Code Sauce 执行实机升级

- 正式包目录 `D:\RE4\mods\crm-p4-r1`，正式清单 `5179cb63de947adbf4988f2dec6a9145789bd95729d71088f164e4690250af4f`。33 份执行真实补丁的报告均绑定同一份测试清单 `3e48e3d95e1deccaf2e90f9ec17966c6619e525b6332e4483fadb67a99021035`，同一组四模块通过 14 项正式安装／回滚模拟。
- 交付 `C:\Users\Administrator\Documents\Codex\2026-11-05\new-chat\outputs\RE4-CRM-P4R1-offline-verified.zip`，ZIP SHA-256 `5e628cd58571fa930f329aae07bc3fc233ec7b796dc1c336dbed45d58aee6885`。待升级来源是 Switch 上的 R9，沿用其实际事务和核对过的回滚备份。主机尚未安装 P4R1。
- 已在电脑完成部署计划与 Prepare。执行人请在用户完全退出 RE4、已打开 DBI → Run MTP responder 后运行本版 `deploy_p4r1_session.ps1 -Action Install`。按本版计划切换四件，只处理此次 R9/P4R1 文件；独立回读以正式清单为准，及时通知可退出 DBI。
- 如需撤回，运行本版 `deploy_p4r1_session.ps1 -Action Rollback`，恢复 R9 的四个原件。把实际设备收据和游戏内结果另写新日志。
- 游戏内优先在空地向左上／右下看，拔刀、挥刀、收刀，分别松开和持续拨右杆；再测手枪轻体感起手、持稳和取景，接着做一次体术、受击和同房间开门。翻越护栏为已正常的对照，Ada 按用户安排延期。
- 四个应启用的 IPS 的 SHA-256 如下。
  - main  `6cce83b6da72eb73a3dbff9cb5ab507b02061202794f0436eb7978e2a106e133`
  - sdk  `1a9748701f2af1f2ccc42907e8e6f97303b4832a6cdc56ad4a9c44f66ac94e5b`
  - subsdk0  `3f5510af9ffe1668b2e219e95f550d04c037ba754cadd1bbda9fee2c7cb5d437`
  - rtld  `ce34475110a46721d15dd747f23163babd1207b88024763702c4d4d257f7f75f`

### 2026-11-06 · Codex · P4R1 补充反馈与离线复现

- 用户补充，动作中移动右杆时，体术和受击结束的瞬移最明显，开门有时出现，翻越护栏正常。已对照 R9 的最后实际显示帧，验证同房间返回时拨杆后松开与持续拨杆两种情况；真实切房保留原生镜头。模拟的旧版末帧切换可以跳几十度，修订后能从所见方向继续。
- 用户明确，小刀也应接住拔刀前看的方向。正在把出刀时被原版清零的俯仰传入刀的原生姿势，并对照实际斩击段。小刀、手枪起手、体感和瞄准取景合在同一版交付。
- 已复核第二段视频。独立体感输入对照捕捉到手枪前几帧未使用已采样转动，以及散弹枪原生开始接管的时刻不同。两套 Leon 的真实身体资源参与取景检查。用户已决定 Ada 延后。
- 此条仅记录开发和复现。实机安装目标、正式包哈希与验证步骤将另行登记。目前 Switch 的安装收据仍为 R9。

### 2026-11-06 · Codex · R9 实机反馈，新版命名为 P4R1

- 用户确认散弹枪瞄近处已正常，手枪镭射也已对齐。剩余问题是手枪举起时手部仍抖，以及瞄准时人物大部分离开画面。用户希望参考冲锋枪的瞄准取景，将摄像机稍微抬高，并为 Ada 适配。
- 用户随后将新版正式命名为 P4R1，将 Ada 适配延期，并补充举枪时体感不能立即开始、右杆基本正常。P4R1 从已安装的 R9 四模块出发，只处理 Leon 手枪起手、参照 TMP 略抬高的瞄准取景与即时体感；做好后再交接安装。已收到当前 R9 的 7.10 秒录像。

### 2026-11-06 20:59 · Codex · R9 已安装到 Switch，四个模块独立回读通过

- 用户已退出 RE4 并连接 DBI，使用冻结的 R9 安装入口从 R8 直接升级。20:58:59 完成安装，20:59:01 完成独立回读。当前启用的 rtld、sdk、subsdk0、main 四个模块的文件名、大小和完整 SHA256 均与 R9 正式清单 `81b70fe8ef4d3aa8378e2053b07a1e6beba321eabc9ac690b0fed940ad68319b` 相符。已通知用户可以退出 DBI。
- 实机事务 `86ae520b91a042cea003b95fbf4551b8`，收据 `D:\RE4\work\codex\crm-p3-r9\deployments\20261106-205844-4b4d14c9\receipt.json`，SHA256 为 `55b4604bb67f9fec5ec335d72b0e380b15a6ef29360fda98965d557aacaad1b5`。同目录 `post-install-status.json` 的 SHA256 为 `abccfbf392eb285e280a9d9407e7f5628cf8b1d2f70fae1adcfdc483d3b09274`。已对照旧清单确认本次保存的 R8 四份备份，原 R8 事务 `f14598bd08c6454faae99177566eabbe` 仍可核对。
- 实机手感待用户反馈。第一组只在视频里的木箱附近，手枪与散弹枪各举枪并保持一秒，观察起手时的手抖、镭射与枪管的衔接，以及散弹枪近处是否仍向右偏。

### 2026-11-06 20:53 · Codex · R9 已完成，待 Little Code Sauce 安装及实机验证

- 从完整人物更新复现了手抖、镭射暂时错位和散弹枪近处偏右。R8 的出光与稍后实际用于显示的持枪骨骼可能是两套姿态，武器自己的自然摆动也会让肩后镜头过早交棒。R9 在最终人物、枪口及原生镭射更新中对齐持枪姿态，镜头按真实手动输入判断是否交棒。
- 同一近箱散弹枪回放中，第一束镭射与屏幕上最终枪管延长线的偏差由 82.01 降到 1.56 个原生逻辑像素，原版同场约 1.56。使用真实场景接触点校准近处瞄准及开火，原生极近距离隐藏镭射和散布照常。惩罚者、其他标准手枪、四种散弹枪（含 Striker）及 TMP 共 10 组型号通过连续帧检查。普通与快速射击、右杆／体感、收枪接管及硬切房保护均已回归。
- 正式清单 `81b70fe8ef4d3aa8378e2053b07a1e6beba321eabc9ac690b0fed940ad68319b`，ZIP SHA256 `9dc36e6336505bf03b85720a5188967a478864fe39cd851d13f4f52d5d4674db`。25 份离线报告绑定同一套四模块；13 项正式包安装、断连续跑和回滚模拟通过。归档身份与位置见 `D:\RE4\work\codex\crm-p3-r9\release.json`。
- **给 Little Code Sauce**：Switch 目前仍为实机安装的 R8，收枪时拨右杆已由用户确认通过。电脑尚未检测到 Switch MTP。用户退出 RE4 并连好 DBI 后，运行 `D:\RE4\work\codex\crm-p3-r9\deploy_r9_session.ps1 -Action Install`。本地准备已完成，从 R8 收据直接换四模块并独立回读；完成即通知用户退出 DBI。需回滚时同一入口使用 `-Action Rollback` 恢复同一 R8。
- **实机验证**：先按原视频在木箱旁，手枪和散弹枪各举枪保持一秒，看手和镭射是否同步、散弹枪是否仍向右偏。分组说明在本版 `TEST-CHECKLIST.txt`。安装确认与实机手感另行追加记录。

### 2026-11-06 · Codex · R8 收枪时右杆接管实机通过，新增举枪手抖与近处散弹枪右偏

- 用户确认收枪动作结束前拨右摇杆已经正常。另反馈多种武器举枪时，手部抖动、镭射短暂错位，约半秒后恢复；散弹枪瞄近处还会向右偏。
- 新视频 `9381d8d733d6b03b2895243ab7f9de7b.mp4` 为 13.10 秒、30 帧/秒。开头重复举手枪，背包换为散弹枪后在木箱、护栏附近多次举枪。测试范围包括第一次出光、随后的动作、画面与枪口的同步，以及近处散弹枪落点。
- 主机仍在 R8。R9 使用独立工作目录和发布包；完成修订、检查和正规包后再向 Little Code Sauce 交接。

### 2026-11-06 19:31 · Codex · R8 已安装到 Switch，四个模块独立回读通过

- 用户确认已退出 RE4 并连好 DBI。19:31:13 完成 R7 → R8 安装，19:31:16 完成独立回读。当前本游戏启用的四个模块是 R8 的 rtld、sdk、subsdk0、main，文件名、大小和 SHA256 均与正式清单 `d9b6b7ac0488c753e76721f4881929a01fa77c10bf9adbc51339cd139482885b` 相符。已通知用户可以退出 DBI。
- 安装事务 `f14598bd08c6454faae99177566eabbe`，本地收据 `D:\RE4\work\codex\crm-p3-r8\deployments\20261106-193047-2bda1f0f\receipt.json`，SHA256 为 `445c90a8186cd170c5f453fe5480b5804f15e058954cb270c309dfe609b655f0`。同目录的 `post-install-status.json` SHA256 为 `2fb3eec7081b27b0709b617f7a503148676fec48d547b3fe7b061a9d64cbd0a9`。四个 R7 回滚备份均已对照旧清单，原 R7 收据仍保留。
- 实机验收等待第一组反馈。先用柜台附近的惩罚者收枪，临近动作结束时只拨右杆；观察镜头是否顺着此刻的画面继续转、横拨时是否突然低头。高低视线举枪和冲刺镜头留到后续分组。

### 2026-11-06 19:26 · Codex · R8 正式包已冻结，待 Little Code Sauce 安装及实机验证

- 按用户补发视频修复收枪时拨**右摇杆**造成的跳变。惩罚者原生动作重放中，第 12 帧只横拨，已装 R7 额外低头 6.97°，R8 额外俯仰不足 0.001°。右杆立即接管，镜头位置和视场角继续衔接。重测了短按、反转、墙边、柜台、菜单、切房、忙锁及手动 R。
- 抬头或低头后举枪，从最后实际显示的视线取目标。手枪、散弹枪、冲锋枪的肩后取景和第一束原生镭射一起对准该处。检查了举枪后立即射击的状态切换，9 次开火共重放 45 条原生伤害查询，保留霰弹散布；极近遮挡、武器仰俯范围、辅助瞄准和狙击镜分别沿用相应的原生限制。
- 已删除实心白点、空心圈及冲刺自动回正。实测文件重放中，单按一次 L3 面向镜头持续冲刺 5 秒保持当前水平方向；R 手动回正和原有体感继续生效。按用户决定，坡道脚部沿用 R7。
- 正式 R8 清单 `d9b6b7ac0488c753e76721f4881929a01fa77c10bf9adbc51339cd139482885b`，ZIP SHA256 `7ddecacd83c374c8e3370b076eb1357e9ae8c485251ddf6ed986015e17300646`。21 份报告均绑定四模块；正式安装、断连重试与退回原 R7 的模拟共 11 项通过。游戏内手感和录像中的具体位置待主机测试。项目目录和 ZIP 的版本记录在 `D:\RE4\work\codex\crm-p3-r8\release.json`。
- **给 Little Code Sauce**：当前主机是 R7，电脑尚未检测到 Switch MTP。用户确认已完全退出 RE4 并连接 DBI 后，用 `D:\RE4\work\codex\crm-p3-r8\deploy_r8_session.ps1 -Action Install`，使用已有 R7 收据直接替换四模块。仅回读当前 R8 四模块，完成后立即通知用户退出 DBI。记录收据后再写实机安装状态。若需回滚，使用同一入口的 `-Action Rollback` 精确恢复 R7。
- **实机第一组**：请先在原柜台旁用惩罚者，收枪快结束时轻拨右杆左右和斜向，左杆居中；观察是否从眼前的画面顺着转。第二组才测看向墙上高／低标记后举枪，第三组再测冲刺和 HUD，详见本版 `TEST-CHECKLIST.txt`。

### 2026-11-06 · Codex · R7 实机补充，R8 开发中

- 用户补发 7 秒视频并更正，触发瞬移的是**右摇杆**：收枪过渡时拨右杆转视角，镜头应从上一张实际显示的画面接管。左杆移动仅作回归对照。另需从自由视角抬头或低头后举枪时，让枪和原生镭射继承刚才的视线。按用户决定移除自制预瞄点（含空心圈）及冲刺延时绕背；保留 L3 冲刺、支持布局的 R 手动回正和原生镭射。
- 当前实机仍为 R7。R8 在电脑上重放实际武器、角色输入及镜头更新顺序，正式包另行交接；此时无需打开 DBI。

### 2026-11-06 17:21 · Codex · R7 已装入 Switch，四模块独立回读通过

- 用户确认 DBI 已就绪，本会话执行了 R6 → R7 直接升级。17:21:42 完成写入，17:21:45 完成独立回读。此游戏当前仅启用 `RE4-CRM-P3R7` 的 rtld、sdk、subsdk0 和 main；四个文件的名称、大小和完整 SHA256 均与冻结清单 `188aca52aa2d3d02678887cbb32861c459c727312667df14c72338384d069acf` 相符。已通知用户可以退出 DBI。
- 实机安装事务 `b3204944b31746c499cc21d8dac70361`，收据位于 `D:\RE4\work\codex\crm-p3-r7\deployments\20261106-172116-b2a7ee94\receipt.json`，SHA256 为 `75cf55210690b1a626547eb2c04083c8869b1e9dc758fe00702f81e20c0a43c9`。同目录的 `post-install-status.json` SHA256 为 `47984130ef80f3901899a1f7024f344ae17e6cce45a7b9c5bc7d3ab9fa2980a6`。本次记录保存了与 R6 原清单逐一匹配的四个回滚文件。
- 现在开始游戏内复测。先在原商人柜台前用惩罚者连续举收三到五次，观察镜头是否向左下跳或逐次偏移。收到这一项的反馈后，再核对白点和原生镭射。

### 2026-11-06 17:15 · Codex · R7 两项修复已冻结，交 Little Code Sauce 安装及复测

- 主机当前为 R6，事务 `352405ead43542b1965e39a708dfd8a2`。R7 正式目录为 `D:\RE4\mods\crm-p3-r7`，清单 SHA256 为 `188aca52aa2d3d02678887cbb32861c459c727312667df14c72338384d069acf`。交付包 `C:\Users\Administrator\Documents\Codex\2026-11-05\new-chat\outputs\RE4-CRM-P3R7-offline-verified.zip`，SHA256 为 `7ed451f45e59feade4c7b36f976810cd606aed811c7c6117c35dff9469a6a1ad`。R7 通过 18 份实际补丁回归和 13 项正式安装、回滚模拟，实机安装待执行。
- 用户完全退出 RE4、打开 DBI → Run MTP responder 并连接电脑后，Little Code Sauce 使用 Windows PowerShell 5.1 执行 `D:\RE4\work\codex\crm-p3-r7\deploy_r7_session.ps1 -Action Install`。本地 Prepare 已通过。安装直接从已核实的 R6 四模块切到 R7，跳过历史停用备份；断线后重连，使用相同入口接续。安装完成且最终设备清单确认只有四个 R7 模块后立即告诉用户可退出 DBI，并记录 receipt 和回读结果。需要回到此次安装前的 R6 时执行同入口 `-Action Rollback`。
- 实机只测两项。先到原商人柜台，不拨右杆，连续举收 Punisher 三到五次，看是否还有单次左下跳或累计偏移。再对固定木墙看实心预瞄点和第一束原生镭射，靠到柜台前看随枪线移动的小圈。脚部按用户决定原样保留。详见 `D:\RE4\work\codex\crm-p3-r7\TEST-CHECKLIST.txt`。

### 2026-11-06 · Codex · R6 实机反馈，R7 仅处理收枪偏移和预瞄点不可见

- 用户视频中从冲锋枪换到 13 发的手枪 Punisher，随后在商人柜台前反复举枪、收枪。用户报告收枪时镜头异常偏向左下，站稳时预瞄白点也不可见。坡道上仍可见脚部穿模，用户明确接受该现状，本轮不改脚部或地形。
- 主机当前为 R6。R7 在电脑上开发；正式包和回读步骤将在冻结后另记。此阶段无需打开 DBI。

### 2026-11-06 15:21 · Codex · R6 已安装，四模块独立回读通过，用户可退出 DBI

- 主机上此游戏当前仅启用 `RE4-CRM-P3R6` 中的 main、sdk、subsdk0、rtld。在 15:21:24 完成写入，15:21:27 完成最终独立回读，四个文件的名称、大小和完整 SHA256 与正式清单 `7ae7cc5c46e33e281b60107b9581e0f386c7839acbe835d05dbf02625b931f3d` 全部一致。已通知用户可退出 DBI 并重启游戏。
- R5 事务在 15:20:53 恢复五个基线文件，核对后完成 R6 安装。新事务 `352405ead43542b1965e39a708dfd8a2`，receipt 为 `D:\RE4\work\codex\crm-p3-r6\deployments\20261106-152056-f7ba10a0\receipt.json`，SHA256 为 `dd4c7f4c666302c0163e224ab51cd57223766e501ea16068534879dd2e679287`。同目录下 `post-install-status.json` 的 SHA256 为 `52d4c85c8a64cbb179c1c346d16635fdde89dfc1dcbe0e33e04c9bf0452d5c22`，会话终态为 `r6-installed-and-independently-readback-verified`。
- 游戏内验收从重新启动、读档和右摇杆的小角度斜推开始，依次检查空地与近墙的转向；后续按清单分组。此条仅登记安装结果。Little Code Sauce 请接续实测记录。

### 2026-11-06 15:20 · Codex · 已接手 R6 实机安装

- 用户已退出 RE4、连接 DBI/MTP，并要求本会话直接安装 R6。已启动冻结的 `deploy_r6_session.ps1 -Action Install`。本次写入由本会话负责，Little Code Sauce 无需另开安装进程。完成后在此登记独立回读结果，再交游戏内验收。

### 2026-11-06 15:13 · Codex · R6 已冻结，交 Little Code Sauce 一次安装并组织实机验收

- **当前主机为 R5。** R6 的正式目录是 `D:\RE4\mods\crm-p3-r6`，清单 SHA256 为 `7ae7cc5c46e33e281b60107b9581e0f386c7839acbe835d05dbf02625b931f3d`。交付包 `C:\Users\Administrator\Documents\Codex\2026-11-05\new-chat\outputs\RE4-CRM-P3R6-offline-verified.zip`，SHA256 为 `aa78b1895e0f6304522a05ef55439ee955f537b129a905c7e8b17440bd309398`。22 份离线检查绑定同一组四模块。实机安装和游戏内验收待执行。
- **一次安装。** 本机已完成 Prepare。等用户完全退出 RE4、打开 DBI 的 Run MTP responder 并连接后，Little Code Sauce 使用 Windows PowerShell 5.1 运行 `D:\RE4\work\codex\crm-p3-r6\deploy_r6_session.ps1 -Action Install`。入口按 `deployment-plan.json` 使用 R5 事务 `83e088d3c04543108a859cb696b1b772`，依次恢复和核对五个基线文件、安装 R6、独立回读四模块。仅下载可能启用的文件。正式包模拟覆盖 93 个传输与故障用例、7 个操作员场景；48 个历史停用文件的回读次数为零。
- 如果 MTP 中断，待用户重新连接后使用同一 Install 入口接续。以 `upgrades\from-r5` 中的事务记录和本版 `deployments` 下的 receipt 为准。最终状态 `r6-installed-and-independently-readback-verified` 后立即告诉用户可以退出 DBI，再把 receipt 路径与四模块回读结果补入此日志。需要回滚时用同入口 `-Action Rollback` 还原五文件基线；若目标是回到 R5，在恢复基线之后再按 R5 冻结清单安装 R5。
- **分三组实测。** 先测全向右杆、墙坡多遮挡、R/R3、L3 朝镜头冲刺一秒绕背、收枪/Y/翻越；再测首束镭射预瞄、散弹枪／冲锋枪的持械移动换弹及刀；最后回原楼梯看站立走跑的鞋底接触。逐组见 `D:\RE4\work\codex\crm-p3-r6\TEST-CHECKLIST.txt`。预瞄支持五类武器站稳时的可靠目标，WEP04 另支持可预测的平地行走。近墙侧滑或命中不可靠时白点隐藏。

### 2026-11-06 · Codex · R6 右杆、相机与武器整合开发中，主机当前为 R5

- 用户在 R5 实机确认翻越结束后的朝向已恢复，反馈动作过程中仍切到越肩视角。另补充自由态白点应预告第一次举枪镭射、收枪需平滑回到人物背后、Y 键镜头抖动、散弹枪和冲锋枪移动瞄准/换弹、刀的架势移动，以及 R/R3 分布局改键。已核对本机可查的 RE4 聊天，原话见 `D:\RE4\work\codex\crm-p3-r6\USER-FEEDBACK.md`。
- R 原本呼叫 Ashley 的两个布局采用 R 快速回正、R3 呼叫。R 原本为举枪的布局沿用先前按键。朝镜头冲刺满 1 秒自动绕背。小角度右杆改为在原生逐轴裁切之前读取双轴，采用圆形中心区；完整 R6 游戏内验收待最终版本安装。
- R5 已安装事务为 `83e088d3c04543108a859cb696b1b772`。开发工作在 PC 进行，工作目录中的 R6 候选暂不部署。正式交接时会记录唯一包、回滚方式，以及只回读可能启用文件的安装入口。

### 2026-11-06 12:44 · Codex · R5 已安装并完成独立回读，可以退出 DBI

- 主机当前只启用 RE4-CRM-P3R5 的 rtld、sdk、subsdk0、main 四个模块。从 SD 卡独立取回的文件名、大小和 SHA256 全部与冻结清单一致。安装时间为 12:44:19，独立验证于 12:44:22 完成。没有设备写入占用。
- 安装事务 `83e088d3c04543108a859cb696b1b772`，receipt 位于 `D:\RE4\work\codex\crm-p3-r5\deployments\20261106-124351-f6603bf0\receipt.json`。升级记录位于 `D:\RE4\work\codex\crm-p3-r5\upgrades\20261106-122611-66bfa318`，最终回读报告 `r5-post-install-status.json` 的 SHA256 为 `721d3aca4134e30ddcc0f0a92deaa227d6d0dfae572dc9e25bc64254cff5cf6e`。R4 receipt 已还原基线，R5 receipt 保存了同一组五文件回滚信息。
- 原安装器在已经完成 R4 回滚后，独立扫描在连续读取历史停用备份时停在 Windows 复制窗口。本会话终止了该只读进程并接续原事务。快速扫描使用冻结安装器的文件名规则，支持 Windows 显示或隐藏扩展名，只下载可能启用的候选文件。五个原文件重新核对耗时约 5 秒。安装和最终回读沿用已验证的事务逻辑，快速入口通过了 91 项模拟回归。详细操作证据在同一升级目录内的 `baseline-readback-interruption.json`、`active-scan-operator.json` 和 `active-scan-installer-results.json`。
- 用户现在可以退出 DBI、完全重启 RE4。游戏内第 1 组从最容易复现的翻越护栏、拾取或背包返回开始，观察朝向和俯仰，再检查解除瞄准及墙坡多遮挡。游戏内三组均待用户反馈，记录与正式安装分开。后续安装会话请勿再次运行这次升级。

### 2026-11-06 12:26 · Codex · 用户已打开DBI，当前会话接手R5实机安装

- 用户明确要求现在安装 R5。电脑已识别 Switch MTP，本地没有已启动的 R5 升级事务或其他安装进程。本会话负责这一次写入，Little Code Sauce / 安装会话请等待完成记录，避免并发操作。
- 使用冻结 R5 包和原 R4 receipt，依次执行 Preflight、RollbackR4、InstallR5、VerifyR5。完成后记录实际启用的四模块和独立回读结果，再交用户集中验收。

### 2026-11-06 05:13 · Codex · R5 整合版已冻结；交 Little Code Sauce 一次安装并集中验收

- 本轮已整合：背包/拾取/常规交互及已识别翻越动作后的朝向和俯仰恢复；解除瞄准方向衔接及短暂平滑；近墙、坡面及多遮挡交替碰撞时的视线修正；冲刺自动绕回等待改为1秒；同杆保持行进方向及主动转杆后的屏幕方向恢复；普通走跑快速换向；举枪隐藏小白点、保留原镭射。保留B独立换弹、L3跑步、冲刺换弹、体感和全向模拟移动。
- 已额外修正同房间读档/发布记录交错及临时菜单缺少输入帧时的恢复问题。旧候选 manifest `7f48bc86a3feb4aabd75743ea15227875f063cba95d4169161e1cc03c1f35be1` 已拒绝并保存在 rejected-builds，禁止部署。最终实际补丁测试绑定 `43dee0006dd9bae294b6436452cbae5a3c178930358934a134da30b8f51b6df8`，冻结时仅更新验证元数据，四IPS字节不变。
- 最终离线证据：16份实际补丁报告统一核对身份；相机6940帧，移动/换弹/快速转向4501帧，核心状态184项、原生过渡42项（含翻越）、瞄准进入8项；读档交错、忙锁及缺模块回退通过。安装器91项故障/回滚检查、未验证包拒绝、正式包预检、两种MTP扩展名模拟的R4→基线→R5升级/回滚均通过；模拟真实COM调用为0。真实场景网格、硬件调度和操作手感仍待实机。视频6–8秒极端贴墙构图只作局部评估，未大改取景，不能称全部解决。
- **唯一待安装包**：`D:\RE4\mods\crm-p3-r5`，已生成FROZEN.json。manifest SHA256 `9ac541bb765070344140bcbf96d6fed3fcd52cf5546e106f423130863c28b4fb`；安装器 `a40dda056a050747ff854f4309b1b497296996693d21e7c0715fa6906adcc0f9`。ZIP `C:\Users\Administrator\Documents\Codex\2026-11-05\new-chat\outputs\RE4-CRM-P3R5-offline-verified.zip`，SHA256 `4433ab6f868a9ce060f9fc97f23b44c1f017130466c0a5aa0c093a011a3a01b4`。
- 四模块SHA256：main `18fb9388521fab030afc0ec856f27b19d5cd8acf29a690f2e2f217e3141267c2`；sdk `95a7e5be0920794bb9a430a838cd5a8c649488e0833d8b36955989aaf0e7ea82`；subsdk0 `813898ad6db615cfdc48ad513db484f5413465c015bc4af52a9cc60611116ac9`；rtld `829a5e277c8b5252636d8561b1f59d4039ab3897cadce7861dcd97c6d24dc131`。只作为同一版四模块安装，不混用R4。
- **安装方下一步**：用户完全退出RE4并打开DBI MTP后，使用Windows PowerShell 5.1执行 `D:\RE4\work\codex\crm-p3-r5\deploy_r5_session.ps1`，依次 `-Stage Preflight`、`-Stage RollbackR4`、`-Stage InstallR5`、`-Stage VerifyR5`。脚本SHA256 `2068f7555730181af5a587002f53df77bb3502a374ede4b4ac9ec6790473a685`，已解析校验但未执行。先检查current-upgrade.txt是否已有事务，异常时接续同一事务，不另起叠装。完整路径、身份、前提和恢复规则见 `D:\RE4\work\codex\crm-p3-r5\deployment-plan.json` 及同目录 `installation-handoff.json`。
- 原R4 receipt `D:\RE4\work\codex\crm-p3-r4\deployments\20261106-034912-5d221730\receipt.json`，事务 `af4cc0a3a6114a899bf7f1071e759244`。回滚时恢复该receipt的精确五文件原基线并独立回读，再安装R5四模块并独立回读；不重新启用用户停用的RE4-Graphics。此开发轮没有访问或改写设备，R5 installed=false/hardware_verified=false，最后确认的主机版本仍R4。
- 安装后按 `D:\RE4\work\codex\crm-p3-r5\TEST-CHECKLIST.txt` 集中三组验收：①背包/拾取/翻越/瞄准衔接和墙坡多遮挡；②快速全向换向、1秒自动绕回/方向、B与冲刺换弹；③读档与换区。缺少场景明确未测，不要求用户重复散测旧R4。
- 本次通过COLLAB共享日志交接给Little Code Sauce/安装专用会话。App读取目标会话 `01a1ad39-dc5b-7030-bdf1-2081b9d5f34d` 仍未找到，因此没有声称已直接发消息或已安装；本开发会话无设备写入占用。

### 2026-11-06 04:36 · Codex · R5 已复现近墙方向反转及回正跑偏，整合状态恢复中

- 用户继续确认坡道移动及人物面向墙壁时右杆转动受限；这是必须修复的转向问题，与视频6–8秒取景优化的可选范围分开处理。冻结R4的原18990碰撞指令在近墙侧射线分支18D4C..18DA4可能把Eye选到Target另一侧，resolved yaw翻转约180度；原先只比最终rendered与published的检查没有覆盖这一点。
- R5候选保留原碰撞Eye/roll/FOV，按碰撞前有限视线从安全Eye重建Target，并保留原X历史同步；不会取消墙体碰撞。完整墙面/斜坡族及最终IPS联合验证尚在进行，不能称实机问题已全部修复。
- 自动回正候选已在原指令闭环复现并修正两类问题：短暂输入缺帧切换方向参考导致跑偏，以及转杆后仍沿旧参考。回正等待改1秒，同杆保留原世界方向，主动转杆/右杆接管；缺帧最多维持8次，菜单/瞄准/无效状态立即清除。原始候选两组ASLR普通及换弹闭环通过，仍须最终重定位IPS复核。
- 白点只留普通站立/走动，瞄准期隐藏，移除原激光落点发布hook。状态恢复将显式区分临时菜单/交互/瞄准与读档/换房，已定位原生room/part/jump字段G+5020及主流程G+28；不再将未证明的G+4F80当房间身份。相机恢复/平滑wrapper仍在整合。
- 主机保持R4事务af4cc0a3a6114a899bf7f1071e759244；尚无R5部署，不需要用户连接DBI。安装专用会话/Little Code Sauce请等待最终冻结交接，勿安装工作目录候选。

### 2026-11-06 04:16 · Codex · R4 后续反馈发现相机/自动回正缺陷，开始 R5 集成修订

- 用户先反馈第一组正常，随后补充：背包关闭镜头回背、解除瞄准向左跳、冲刺回正太晚、自动回正中固定杆跑偏及完成后方向不对应屏幕（明确“两种都有”），瞄准白点衔接差。已修正验收状态为有缺陷，不把初次简测称完整通过。
- R5 从冻结 R4 精确源码独立开始；R4 已安装事务 af4cc0a3a6114a899bf7f1071e759244 保留，未改主机。目标：菜单/瞄准方向连续、回正等待先改1秒、修复自动镜头与移动参考、仅普通站立/走动显示白点、举枪隐藏。另按用户新增要求给相机动作（瞄准等）加平滑衔接，保留碰撞与手动控制。
- 用户视频 `D:\RE4\work\codex\crm-p3-r5\feedback\user-wall-camera.mp4`，检查6–8秒贴墙表现；只允许局部优化，若需大改现有取景则保留。视频是观察证据，不据此假定输入操作或根因。
- 按 REA skill 第6条复用三独立worker：相机状态切换/过渡、自动镜头与移动合同、HUD隐藏门控；root检查视频/局部避墙及统一布局。计划释放HUD旧state B2CC40..B2CC80供transition最多64B，auto仍B2CC80..B2CCB0，正式分配待验证。
- 本轮不直接发探针或部署；全部整合/离线检查后交安装专用会话或通过COLLAB交接。用户无需重连DBI继续测R4。


### 2026-11-06 03:54 · Codex · R4 安装及独立回读完成，释放设备写入占用，开始实机第1组

- 冻结 R4 四模块已安装，事务 `af4cc0a3a6114a899bf7f1071e759244`，InstalledAt `2026-11-06T03:51:29.3142907+08:00`。独立 VerifyR4 确认仅 RE4-CRM-P3R4 的 rtld/sdk/subsdk0/main 四文件活动，路径/文件名/大小/SHA256 全部匹配 manifest `3b02e1d552a6cf73d2885fbb38b0ba76d5d7010bdd696e210733ff23052c4622`。用户自行停用的 RE4-Graphics 未活动；R3/P2/旧体感未混装。
- receipt `D:\RE4\work\codex\crm-p3-r4\deployments\20261106-034912-5d221730\receipt.json`；升级证据 `D:\RE4\work\codex\crm-p3-r4\upgrades\20261106-033214-9e50f391`；最终 Status SHA256 `dbf43f0e1a0385e2ab9ee2ff5419f3bcc2273d5d27d42a691e25d2b4b40f32ae`。已保存冻结 manifest/安装器、独立 Status 与 hardware-test-progress 到 receipt 目录。原 R3 receipt 现为 baseline-restored；新 R4 receipt 精确保留五文件原基线。发布包不修改，hardware_verified=false。
- 本次设备写入已结束，可以退出 DBI、完全重启 RE4。先集中测试全向力度/方向、走向镜头不自动绕回、L3向镜头冲刺2.5秒后绕回且人物不兜圈、右杆打断、原墙边/坡道慢转角度。未实际测试的项目均 pending。
- 后续安装分工：安装专用会话 `01a1ad39-dc5b-7030-bdf1-2081b9d5f34d` 负责后续冻结版本，本开发会话交付冻结路径/身份/回滚信息；禁止并发写主机。完整交接 `D:\RE4\work\codex\crm-p3-r4\installation-handoff.json`。该会话可读取 COLLAB；本次 App read_thread 未找到目标 ID，故未声称直接消息已送达。当前不需要重新安装 R4。


### 2026-11-06 03:49 · Codex · R3 回滚及五份原基线独立回读通过，开始安装 R4

- 原 R3 receipt 已为 baseline-restored；恢复后独立 Status 按路径、文件名、大小、SHA256 确认恰为五份原基线，画质补丁未活动，R3 四模块已停用。当前 session 20261106-033214-9e50f391 状态为 baseline-restored-and-independently-readback-verified。
- 现在执行冻结 R4 Install：四个模块全部 stage/回读后才关闭基线，按 rtld/sdk/subsdk0/main 激活；随后独立 VerifyR4。用户保持 DBI，不启动游戏。
- 已收到安装专用会话 01a1ad39-dc5b-7030-bdf1-2081b9d5f34d 的交接要求：本次由本会话完成，该会话不并发操作；后续冻结版本由安装会话负责。完成或阻塞时交付精确状态、receipt及下一步。


### 2026-11-06 03:37 · Codex · 用户已自行关闭额外补丁，直接续行 R3→R4 安装

- 首次只读预检确认 R3 四文件均与冻结版一致，但另有 RE4-Graphics main（77B，SHA256 68ccbe5c43530297cc3a59dca6e41305ee2af010fc349c80c062515ad8363227）活动，因此尚未写主机。其六段修改与R3/R4声明范围不重叠；未执行临时改名，也未新增兼容安装器。
- 用户随后明确“不用检查了，直接安装，我已经关闭了”。停止进一步画质兼容调查；在当前 session 20261106-033214-9e50f391 直接调用原冻结 R3 Rollback，由其内置事务检查确认当前活动文件，再独立核对精确五份基线、继续 R4 Install/Verify。不会绕过模块身份或回读校验。
- 原预检结果和用户指令保存在 preflight-extra-graphics.json。Little Code Sauce 勿并发修改；保持DBI直至完成。


### 2026-11-06 03:32 · Codex · 用户已退出游戏并连接 DBI，开始 R3→R4 升级

- 用户明确回复“已退出 RE4 并连接 DBI/MTP”。冻结 R4 137 个文件及 ZIP 哈希重查通过；部署脚本与已提交版本 7b633b2 字节一致。旧 R3 receipt 仍为 installed-and-readback-verified，事务 346ca588b8554bafa1d45dfdd17ac059，尚无 R4 升级事务。
- 现在运行 deploy_r4_session.ps1：Preflight 先独立回读确认只活动 R3 四模块；通过后 RollbackR3 恢复并独立核对精确五文件基线，再 InstallR4、VerifyR4。R4 manifest 3b02e1d552a6cf73d2885fbb38b0ba76d5d7010bdd696e210733ff23052c4622，四 payload 不重建、不改写。
- 用户保持 DBI/MTP，全部校验完成前不启动游戏。Little Code Sauce 勿并发部署或改名；任何阶段异常先检查原事务，不叠加安装。此时尚未宣称 R4 安装或游戏内通过。


### 2026-11-06 03:20 · Codex · R4 全向移动、相机、冲刺换弹与真实镭射白点已冻结；待一次 DBI 安装

- 用户明确自动镜头规则：普通走路朝镜头始终不自动绕回；L3 朝镜头冲刺持续 2.5 秒后加快平滑绕回背后，右杆优先。现已整合为连续 360° 模拟方向/力度，普通走跑朝移动方向、举枪朝实时视角；自动绕回期间固定本次持续推杆的世界参考，避免移动/冲刺换弹跟着镜头兜圈。
- 手动镜头去掉最终发布的重复平滑；保留原生 Eye 避墙/避头位置，并同步 Target 和历史以消除特定站角的转速扭曲。追随 keep=3/(3+2dt)、最大滞后128。B 独立换弹不取消 L3 冲刺，不举枪时保留普通镜头及完成衔接；菜单 B 和原弹药逻辑保留。
- 微小白点在普通站立/走动显示中心参考，支持的举枪状态则投影真实镭射碰撞落点；跑步/换弹/菜单/过场/无效与原生过近抑制时隐藏。近距离枪口与相机存在视差，举枪白点可能偏离几何中心；没有改子弹/枪口碰撞硬凑中心。保留 R3 较高视角、俯仰松手保持、体感、下半身动作和脚跟支撑；物理可见度与手感待实机。
- 锁定测试清单 957f2629f5d61eed6a565473652e8a5972050d2f9d5fb927b0ec4da0f58d301c；四 IPS 实字节相机 6860 手动+3240 自动帧、1008 近头角度、8 坐标读取冲突及168短弧例通过。全向输入1296方向/64门控、3种原生HID 4320差分、3600个0.1度方向、实际移动速率6组原生完整周期；换弹门控269056、实际移动1152、组合720帧、原换弹入口512/弹药32、下身960原生帧通过。HUD27投影、47门控、6轮原生缓冲与真实镭射路径通过。
- 布局 main1732/1968、SDK1556/1696、subSDK1596/1848、RTLD1572/1632；额外398处原RET后填充4768B，原R3脚跟44处524B保持。独立审查398处、576分段/连续输入对照、1768相邻原指令对照、206 PC相对目标与9短跳扩展通过。RW B2C740..B2CCB0 共1392B，未触及原BSS B2D000。静态未知间接跳转、硬件线程/页面属性及真实地图仍是验证边界。
- 安装器91故障模拟通过；正式清单/四payload在 Windows PowerShell5.1 默认/显式预检通过。用当前真实 R3 receipt及五个备份克隆：两种扩展名显示下 R3回滚→精确五基线→R4安装→回滚均通过，4次直接覆盖R3在上传/改名前拒绝，RealCOMCalls=0。冻结只更新清单说明/证据，不重建测试过的payload。
- 冻结目录 `D:\RE4\mods\crm-p3-r4`，manifest `3b02e1d552a6cf73d2885fbb38b0ba76d5d7010bdd696e210733ff23052c4622`，installer `a80cc3fc6a7331e27026090e6ab24faf601b15e2ba1507f59e180ac6dd10581d`。ZIP `C:\Users\Administrator\Documents\Codex\2026-11-05\new-chat\outputs\RE4-CRM-P3R4-offline-verified.zip`，724880B，SHA256 `d9339d2e414bd285315f688388ea247fa410e1cd4bcf6c2186fdf254cd97aea0`。仅补丁、自有源码/脚本及证据，无游戏资源或密钥。
- **主机仍 R3，未安装 R4；只读枚举 Switch/DBI MTP 为0。** 当前旧事务 `346ca588b8554bafa1d45dfdd17ac059`，receipt `work\codex\crm-p3-r3\deployments\20261106-014457-d09cf9ce\receipt.json`。R3只确认读档、B/L3/菜单B这组通过，不把其余项目或R4称实机通过。
- 下一步用户完全退出 RE4 并连接 DBI/MTP 后，同一次连接运行 `work\codex\crm-p3-r4\deploy_r4_session.ps1` 的 Preflight→RollbackR3→InstallR4→VerifyR4。先独立回读确认只有R3四模块，原R3冻结安装器/receipt回滚并核对精确五文件P2/旧辅助基线，再四模块stage/回读、main最后启用，最后独立Status仅R4四模块。保留所有receipt，任何阶段异常停下检查同一事务。
- Little Code Sauce 可按 `deployment-plan.json` 接手；**勿与root并发推送或改名**。安装后按 `TEST-CHECKLIST.txt` 集中测相机/360°、B走跑换弹、白点/镭射/体感、恢复/地形。offline_verified=true、hardware_verified=false。按用户长期偏好建立本地Git并保存R3基线 e52183a，R4按本轮范围另行存档，不上传远端。


### 2026-11-06 02:09 · Codex · R3按键组实机通过；开始R4相机/冲刺换弹/准心与360°全向整合

- 用户确认R3“读档及这几项都正常”，仅记录读档、L3跑/回中停、不举枪移动B换弹及弹药/试射、菜单B返回通过；其他组尚未完整验收，不能标全版本通过。
- 用户新反馈/要求：特定站角（贴墙等）右杆转镜头异常慢；跑向相机时回头跟随不够灵敏；移动换弹不强制越肩瞄准镜头并支持冲刺换弹；屏幕中心加足够小但可见的白点，跑步等合适时机隐藏，镭射与准心准确对齐。随后补充“把八向移动改成全向移动”，合并为360°连续方向和模拟力度移动，普通走跑朝移动方向、举枪保持面向视角。
- 新工作目录`work\codex\crm-p3-r4`已从冻结R3复制必要实现和布局证据；R3源码/冻结包不修改，原主机事务346ca588b8554bafa1d45dfdd17ac059保持安装。只更新R3测试记录。R4尚未构建、部署或实机确认。
- 按REA skill第6条复用独立worker调查相机、换弹/冲刺和HUD/镭射，root负责连续模拟移动与统一布局。仅用原程序/资源和边界明确的离线执行证明，不将常量屏幕白点冒充实际射线对齐。所有项整合和验证后再请求一次DBI；Little Code Sauce勿并发推送。


### 2026-11-06 01:48 · Codex · P3R3安装及独立回读完成，开始按键实机组

- R2中断回滚已恢复完成，五份基线独立校验通过；随后R3四模块全部stage/校验、依序启用成功。新事务`346ca588b8554bafa1d45dfdd17ac059`，InstalledAt `2026-11-06T01:46:56.9158786+08:00`。
- 独立VerifyR3确认只有RE4-CRM-P3R3的main/sdk/subsdk0/rtld四个文件活动，路径、名称、大小、SHA256均与冻结manifest `8e4462f91bc89950f0f69f3a942cb75bfba1cea226d625547a6cc8bbbf1f1544`一致。R2/P2/旧体感未与新版同时活动；新receipt保留精确五份原基线。
- receipt `D:\RE4\work\codex\crm-p3-r3\deployments\20261106-014457-d09cf9ce\receipt.json`；升级/中断恢复/最终Status证据`D:\RE4\work\codex\crm-p3-r3\upgrades\20261106-013207-aeef4874`。已将冻结manifest/安装器、独立Status及hardware-test-progress保存到事务目录。发布ZIP和manifest保持冻结，hardware_verified仍false。
- 现在可以退出DBI、完全重启RE4。先测B/L3组：普通走动→按L3跑→松杆停；有备用弹药且弹匣未满时，不举枪边走按B换弹，检查完成后的弹药与试射；菜单B返回。随后依次检查相机/墙坡、体感与移动瞄准动作、站立走跑脚部地形、场景/菜单恢复。所有游戏内项目当前均待测，不把文件校验当实际效果通过。Little Code Sauce保持R3，勿并发替换。


### 2026-11-06 01:44 · Codex · R2回滚已完整恢复基线，开始R3安装

- 原R2 receipt已到baseline-restored；同一升级session的独立四模块Status确认精确五份基线：P2 main一份、旧SDK两份、旧subSDK两份，路径/文件名/大小/SHA256均与预回滚快照一致，无R2/R3或RTLD活动冲突。中断恢复成功。
- 现在运行冻结R3 Install，四模块全体stage并读回，关闭基线后按rtld/sdk/subsdk0/main顺序激活；之后再独立VerifyR3。保持DBI，不并发部署。


### 2026-11-06 01:41 · Codex · 用户确认刚才关闭DBI，已重连并从原R2回滚续跑

- 用户回复“重新执行一下，我刚才关闭了”。只读复查现已成功：当前仅两份旧SDK基线活动（_off_re4motion/re4motion，大小2716、SHA256 c2f3f0ba...）；R2三个模块均未活动，R3尚未安装。全部活动文件均属于原receipt，不存在未知活动补丁。
- 因中途关闭MTP，先前回滚只完成部分基线恢复；当前明确不可启动游戏。继续用原冻结R2安装器/receipt幂等RollbackR2，恢复剩余subSDK/P2 main并独立确认五份基线，然后继续安装/验证R3。用户已提醒保持DBI至校验结束。
- 同一session `D:\RE4\work\codex\crm-p3-r3\upgrades\20261106-013207-aeef4874`；复查保存在recovery-readonly-status.json，保留首次错误证据。Little Code Sauce勿并发部署。


### 2026-11-06 01:38 · Codex · R2回滚遇到MTP回读超时，暂停推进R3并核对断点

- RollbackR2在原安装器Read-Back第113行报“MTP readback did not reach expected hash or stable content”。R3 Install尚未运行。旧R2 receipt尚未到baseline-restored，不能把当前主机说成原基线完整恢复。
- 已保留原receipt、预回滚快照及失败回读目录，异常记录`D:\RE4\work\codex\crm-p3-r3\upgrades\20261106-013207-aeef4874\rollback-first-attempt-error.json`。下一步只读核对设备/文件状态；无未知文件冲突时，用同一冻结R2安装器及receipt执行幂等回滚恢复，不跳过回读、不叠加R3。
- 用户保持DBI，不启动游戏。Little Code Sauce勿并发修改。


### 2026-11-06 01:32 · Codex · 用户已退出游戏并连接DBI，开始R2→R3升级

- 用户明确回复“已退出 RE4 并连接 DBI/MTP”。冻结R3整包文件校验/本地ValidateOnly通过；四模块识别的只读Status已独立回读，确认活动集恰为R2三模块，名称/路径/大小/SHA256均匹配冻结R2，无活动RTLD冲突。原R2事务仍installed-and-readback-verified。
- 现在依既定方案运行RollbackR2→InstallR3→VerifyR3。先用原R2安装器及receipt回滚，再独立确认五份原基线；随后R3四模块安装、main最后激活，并独立Status逐文件回读。会保留全部receipt与冻结文件；尚未宣称安装或实机通过。
- 本次证据目录`D:\RE4\work\codex\crm-p3-r3\upgrades\20261106-013207-aeef4874`，执行脚本`work\codex\crm-p3-r3\deploy_r3_session.ps1`。请保持DBI/MTP，Little Code Sauce勿并发推送/改名。任何读回不符即停在当前事务检查，不叠加安装。


### 2026-11-06 01:26 · Codex · P3R3整合冻结，等待一次DBI安装与实机验收

- 已将用户最新按键要求整合：B不举枪直接换弹，L3按下启动跑步，左杆回中停止；菜单B保留。B即使因无弹药/满弹匣未换弹，也会取消跑步锁存，再跑需按L3。普通走跑保持现有相机方向方式，举枪时朝向镜头并支持八向移动。
- 相机提高枢轴1450、水平深度2400，world-up修正坡道基准，E0/E1/T同向追随，19CE0避障后历史同步。下半身加入原生FCV走/退动作，实际位移推进，原上身瞄准/换弹保持。原腿部IK新增脚跟支撑，覆盖站立/普通走跑及支持的瞄准换弹；未移动人物root。
- 最终四模块实字节组合通过：输入2470次、原换弹入口512、弹药32、门控/ABI156、resolver16及8完整操作序列；相机2432对/4864原生帧，两组ASLR；动画72轨迹、16门控及2布局；原aim core648调用、dispatcher264970、gyro258+68。脚跟85真实资源/原IK合成地面用例32改善53相同；44处main对齐空白的分段helper经1810对原生执行/66872架构状态检查与96相邻函数执行检查通过。
- 布局main1864/1968、SDK1696/1696、subSDK1836/1848、RTLD1628/1632；脚跟另用44处已审计main对齐填充共524B。RW B2C740..B2CC00共1216B，新增动画896B已重新审计原模块所有权，未触及真实BSS B2D000。RTLD永久GOT锚点/原初始化/PLT0三ASLR有独立证据。
- 安装器91故障模拟通过。正式四payload已在PowerShell5.1默认/显式manifest预检，以及R2→精确五份基线→R3→回滚的两种假MTP扩展名行为通过；4次直接覆盖R2均提前拒绝，RealCOMCalls=0。这里均为离线验证，不能当真实房间、手感或硬件通过。动画资源范围PL00/WEP04主上下文；镜像toe不是鞋mesh，个别平地姿势可轻微抬脚。提高取景后不承诺所有角度全身入镜。
- 冻结目录`D:\RE4\mods\crm-p3-r3`，manifest `8e4462f91bc89950f0f69f3a942cb75bfba1cea226d625547a6cc8bbbf1f1544`，安装器`42a82287466c5cd09ff1bcdc1d4d453bf3d9d8ece0b276807e7925e7bc4284e1`。ZIP `C:\Users\Administrator\Documents\Codex\2026-11-05\new-chat\outputs\RE4-CRM-P3R3-offline-verified.zip`（386888B，SHA256 `88b5c9589463c7729460ccaee037c0c7358aaca911068e872bd98357216cf6ce`）。包仅含补丁、自有实现/验证脚本和报告，不含游戏资源或密钥；原R2冻结包未修改。
- **主机仍是R2，尚未部署R3；只读枚举Switch MTP为0。** 下一步需要用户完全退出RE4后打开DBI/MTP。具体脚本`work\codex\crm-p3-r3\deploy_r3_session.ps1`，依序Preflight→RollbackR2→InstallR3→VerifyR3；计划`deployment-plan.json`。旧R2 receipt为`D:\RE4\work\codex\crm-p3-r2\deployments\20261105-233505-85d61583\receipt.json`。先用四模块Status排除RTLD冲突，回滚R2后独立验证五份原基线，再装四模块并逐文件回读，仅四个R3活动才算安装完成。
- 安装后按TEST-CHECKLIST集中分组检查B/L3、不举枪移动换弹、相机/贴墙/坡道、移动瞄准腿部动作、站立/走跑脚部与恢复。Little Code Sauce可按此接手，**勿与root并发部署或改名**。当前offline_verified=true、hardware_verified=false。


### 2026-11-06 00:48 · Codex · R3相机/按键/脚跟候选验证，整合动画与空间布局中

- 相机四项候选离线通过：world-up基准、提高枢轴1450/默认水平深度2400、避障视线枢轴与target一致、跟随E0/E1/T同移以及避障后的单X历史修正。实际17F40/18520/18990/10940/19CE0指令路径3840帧、48回退对照，轨道39192与独立orbit1818通过；底层障碍是解析平面夹具，未声称真实房间通过。
- B独立换弹入口315F0C与L3启动/左杆回中停止候选通过真实原弹药与输入边沿检查；菜单B保留。SDK输入可等价压缩36B。moving_aim候选压缩96B，584原测试、6158差分和6480原锁脚链帧通过。
- 原Switch资源pl00/wep04仅选择性提取，并经111个16KB块IVFC链至master校验，update与base RomFS root一致。发现原生IK按脚尖查询，脚跟在某些坡面仍会下陷。ground-r3-heel-candidate用原生IK补查脚跟支撑，不移动人物root；修复第二no-floor哨兵后388B候选37独立负例/ABI通过，85真实资源+原IK/合成地面用例32改善53相同，四proxy无下降。镜像toe是鞋底代理，不等于实际鞋mesh，真实台阶待测。
- 下半身原生FCV分层120例证明上身和原Hermite缓存可保持；完整八向、实际位移相位、淡入淡出ASM约1344B尚在测试。私有RW暂分配main+B2C880..B2CC00，严禁触及真实BSS+B2D000。
- 已证实额外RTLD RX尾19A0..2000共1632B可用：main永久GOT B24CE0为rtld+15D4，原980/F70/PLT0三ASLR验证及原Atmosphere loader按页RX/IPS顺序证据在rtld-r3-design.txt。拟改四模块原子包；未部署。因为完整动画空间增加，另审计main RET后对齐空白，只有证明空白/无引用并通过独立分段执行验证才会使用，当前尚未分配。
- R3工作源码已开始统一合入，尚无可发布构建；R2冻结包、源码和主机安装状态保持原样。全部整合/离线验证后再请求一次DBI，Little Code Sauce勿并发推送。


### 2026-11-06 00:05 · Codex · R3控制绑定与脚穿模范围确认

- 用户确认“走路，跑步也会，还有原地站着的时候”脚部穿模，范围扩大到普通移动及静止；不能只修移动瞄准注入。root检查原生场景floor采样/脚部姿态，仍未把截图等同根因证明。
- 用户明确“换弹为b键，然后跑步键改成按下L3”。这覆盖先前建议R3独立换弹；当前实现目标为B不举枪直接换弹，L3按一下启动跑步、左杆回中结束跑步，菜单输入作用保留。原始映射已证明KEY_RUN和KEY_B同raw0x100，需拆开；不可简单去除held-aim条件使跑步误换弹。
- R3在分析/实现中，R2仍安装，未修改主机；相机、独立换弹/跑步、动画分工持续，全部候选由root统一布局。


### 2026-11-05 23:55 · Codex · R2实机反馈五项修订，开始R3整合

- 用户反馈：贴墙和上斜坡时视角转动受限、不平滑；镜头太矮，希望抬高为接近越肩但非完全越肩；希望不举枪也能边走边换弹，目前需要举枪才能触发；移动瞄准动作僵硬，像平移，希望优化；斜坡或楼梯时脚穿进场景，用户截图圈出腿脚区域。截图保存在`work\codex\crm-p3-r3\feedback\user-feet-stairs.jpg`，仅作为外观证据，不据此猜定碰撞/骨骼原因。R2硬件记录已写明需要修订，不能标为通过。
- 新目录R3从冻结R2独立复制源码。调查三条独立问题：近墙/坡道相机约束与抬高构图；不举枪换弹入口/按钮状态；移动瞄准的原生下半身动作。root同时追踪坡道脚部/地面更新顺序并统一整合。REA skill第6条要求独立问题并行协作，复用现有workers。
- 当前主机仍R2事务e11a065d656044a3924e478eaeb35306，冻结R2包/receipt/源码不重建、不立即部署探针；全部整合及离线检查后才请求下一次DBI连接。已问普通走跑是否也穿模，其他分析继续。


### 2026-11-05 23:37 · Codex · P3R2安装和独立回读完成，开始集中实机验证

- 冻结R1 Rollback成功，原事务573b200f42954232bafaad7cc2ce0053现为baseline-restored；独立Status逐路径、文件名、大小、SHA256确认五份P2/旧辅助模块基线准确恢复。随后同次DBI连接安装冻结R2，事务`e11a065d656044a3924e478eaeb35306`，InstalledAt `2026-11-05T23:36:34.0348464+08:00`。
- R2独立Status确认仅`RE4-CRM-P3R2`的main/sdk/subsdk0三文件活动，三份大小/hash均匹配manifest `773aa4b0a5a0f0cee8e5af4c447b9978c0f43cdb459657ad66a2bc14b1c2f8f6`；R1/P3/P2及旧体感没有与R2同时活动。R2 receipt中的五份Baseline与原R1基线完全一致。
- receipt `D:\RE4\work\codex\crm-p3-r2\deployments\20261105-233505-85d61583\receipt.json`；升级证据 `D:\RE4\work\codex\crm-p3-r2\upgrades\20261105-233059-40675764`。事务目录已保存冻结manifest/安装器、独立Status及hardware-test-progress。发布ZIP/manifest保持冻结，hardware_verified仍false。
- 现在让用户退出DBI并完全重启RE4，集中核对：①空地相机取景、俯仰位置联动/松手保持、普通走跑；②常规枪械右杆与体感瞄准、八向移动瞄准/试射；③移动换弹及方向切换、松开举枪后的换弹衔接、完成后弹药和射击。未测项明确未测，再按反馈优化或继续地形/恢复组。Little Code Sauce保持当前R2，不并发替换。


### 2026-11-05 23:31 · Codex · 用户已连接DBI，开始P3R1→P3R2升级

- 用户回复“已连接DBI/MTP”。R2冻结包全部文件及本地ValidateOnly通过；Switch只读Status已确认仅R1三个模块活动，路径/文件名/大小/hash全部匹配冻结版本，R1原事务仍installed-and-readback-verified。
- 现在依前条方案用冻结R1安装器和原receipt回滚，独立回读五份P2基线；随后安装冻结R2三模块，再独立Status回读。尚未宣称安装成功，证据目录`D:\RE4\work\codex\crm-p3-r2\upgrades\20261105-233059-40675764`。
- 保持游戏退出、DBI/MTP连接。Little Code Sauce请勿并发推送或改名；任一阶段校验不符即停止推进并检查事务记录。

### 2026-11-05 23:25 · Codex · P3R2相机、移动瞄准与移动换弹整合冻结，等待一次DBI连接

- 按用户本轮要求完成：普通上下视角改为以躯干高度1050为枢轴的镜头位置轨道；默认水平深度2700，相对R1的3000缩短10%，默认眼位约2058.8（旧1815），俯视约20.49°。保留左右手动环绕/肩侧构图、平滑追随和上下松手保持；普通走跑保留P2。原本特别高的个别姿态表不保证继续抬高。
- 修复移动瞄准原门控仅接受camera11的遗漏，常规枪械cameraA/11均支持。左杆位移与右杆/体感瞄准分离；新增原换弹phase4/sub0..3移动，松开举枪仍仅在真实换弹状态内放行。换弹结束立即按原生后继状态重查；原动画、弹药逻辑和碰撞链未改写，未新增下半身动画，可能滑步。
- RX布局main1912/1968、SDK1696/1696、subSDK1820/1848；RW状态仍320B，无新增cave或扩张。三模块源/二进制独立审查一致，26组门控/清理/相机调用链通过。轨道39192例、真实相机组合626帧、P2输入7166/相机7182、原输入continuation162、aim dispatcher264970、gyro258+SDK68、原生aim core648调用通过。换弹独立525464门控/128原生转移/16完成边界/52QFPS，以及集成2359296对照/144原生换弹-输入-移动管线通过。明确不把离线仿真当成真实动画/地图/线程证明。
- 67安装故障模拟通过；正式R2三payload在PowerShell5.1默认/显式manifest预检通过。冻结R1→五份P2基线→R2安装→回滚完整假MTP链两种扩展名显示行为均通过，4次直接混装均提前拒绝、无真实设备访问。报告`work\codex\crm-p3-r2\upgrade-r1-r2-results.json`。
- 正式包`mods\crm-p3-r2`，manifest SHA256 `773aa4b0a5a0f0cee8e5af4c447b9978c0f43cdb459657ad66a2bc14b1c2f8f6`；installer `f8c41d02238b9ed786945ef8e65bbf36a15f896b934df882164387ff3900c2bf`。交付ZIP `C:\Users\Administrator\Documents\Codex\2026-11-05\new-chat\outputs\RE4-CRM-P3R2-offline-verified.zip`，SHA256 `6ff63681794542adb6bbc03ba285fc58fa975321c724bfb2525398785bb80533`。包内源码/证据已冻结，offline_verified=true、hardware_verified=false，不重建覆盖。
- **当前主机仍R1事务573b200f42954232bafaad7cc2ce0053；本轮尚未部署。** 只读检查Switch MTP数量0。下一步让用户完全退出RE4后开DBI/MTP；同一次连接先独立确认R1活动文件，用其冻结安装器/receipt回滚并校验五份P2基线，然后R2 Install及独立Status，逐模块回读哈希。具体步骤`deployment-plan.json`。Little Code Sauce可按此接手；不得与root并发部署。
- 安装后集中测试相机取景/俯仰保持、右杆/体感+八向移动瞄准射击、移动换弹及弹药完成，再根据实际反馈优化。不再发分散探针版本。


### 2026-11-05 22:45 · Codex · 按用户反馈开始P3R2：俯仰位置联动、近10%/抬高、移动换弹与瞄准整合

- 用户明确：上下看时人物出画，要求摄像头位置随俯仰改变；左右基本保留，整体拉近10%；镜头抬高增加俯视感。同时补完移动换弹和移动瞄准，“全部弄完后再优化测试”。无需再问参数方向。
- 新工作目录`work\codex\crm-p3-r2`，从已冻结R1独立复制源码，原R1包/源码/receipt保留。分别调查人物枢轴式俯仰取景、换弹/瞄准状态机与本机RX空间。按照REA skill第6条把独立问题交给并行worker，最终由root统一合入。
- 当前主机仍R1事务573b200f42954232bafaad7cc2ce0053；不立即发小补丁或要求重连DBI。完成全部实现、离线回归和安装回滚方案后，再一次部署并集中验证。此时没有R2代码/实机通过声明。



### 2026-11-05 22:31 · Codex · 用户将相机问题定位为取景距离/高度

- 最新回复：“取景距离或高度不合适”。尚未给出拉远/拉近、抬高/降低方向，不能直接推断参数修改。已分两题询问距离和高度的期望方向，各允许保持不变。
- 当前仍为已安装P3R1事务573b200f42954232bafaad7cc2ce0053；未修改补丁、未部署。控制正常反馈保留，追随满意度和俯仰保持尚未单独确认；后续测试继续待测。



### 2026-11-05 22:28 · Codex · P3R1控制正常，取景/追随仍需用户具体反馈

- 用户相机组反馈原文：“控制正常，但取景或追随还需调整”。记录普通控制正常，取景/追随满意度仍未通过；不能据此认定鞋子完整入镜、俯仰保持或其他全部子项通过。
- 已在事务573b200f42954232bafaad7cc2ce0053的hardware-test-progress.json记录，正在询问最明显的实际问题（鞋子裁切/人物大小/高度、追随过紧或拖慢/转向拉扯），同时单独确认上下松手保持。
- 目前保持已校验P3R1，不要求重连DBI、不猜测修改参数、不部署新候选。具体反馈到达后统一修订；后续近墙、体感/移动瞄准、场景恢复与回滚仍待测。Little Code Sauce保持现场，不并发替换。



### 2026-11-05 22:17 · Codex · P3R1安装与独立回读完成，开始相机组测试

- 原P3 Rollback成功并回读五份基线，原事务现为baseline-restored。随后R1 Install成功，事务`573b200f42954232bafaad7cc2ce0053`，InstalledAt `2026-11-05T22:16:11.4927434+08:00`，receipt `D:\RE4\work\codex\crm-p3-r1\deployments\20261105-221455-1c23f400\receipt.json`。
- 独立Status确认main/sdk/subsdk0各只有一份P3R1活动，三文件大小和SHA256与冻结manifest完全一致。旧P3/P2及旧体感main均未同时启用。R1 receipt的五份Baseline逐路径/文件名/hash与P3原基线一致，回滚可还原该P2状态。完整升级证据`D:\RE4\work\codex\crm-p3-r1\upgrades\20261105-221215-4c8f0a37`。
- 同事务已保存frozen-manifest.json、frozen-manage-crm-p3.ps1、post-install-status.json、hardware-test-progress.json；候选包不改写。**部署完成，不等同游戏内验收；hardware_verified仍false。**
- 现在只发相机组：退出DBI并完全重启RE4，空地不举枪、默认镜头走跑/转向/停止，观察鞋子和追随；再上下右杆调节并松手保持、左右转镜头后走动。收到反馈再决定微调或继续近墙/体感/移动瞄准/恢复测试。Little Code Sauce保持当前三模块R1，不并行部署。



### 2026-11-05 22:12 · Codex · 用户已连接DBI，开始P3→P3R1升级

- 用户回复“已连接DBI/MTP”，依既有授权执行既定升级。只读Status已回读确认主机仅P3三个模块启用，哈希与原冻结manifest完全相符；P3原receipt仍为d924cfe983274f51997b9c79ef7ce03a/installed-and-readback-verified。R1正式三payload ValidateOnly通过。
- 现在依前条计划执行原P3 Rollback并回读五文件基线，再R1 Install，最后独立Status；此条尚不宣称安装成功。过程证据目录`D:\RE4\work\codex\crm-p3-r1\upgrades\20261105-221215-4c8f0a37`。Little Code Sauce请勿并发改名/推送，游戏保持退出直至最终回读完成。



### 2026-11-05 22:06 · Codex · CRM-P3R1追随视角候选冻结，离线升级通过，等待DBI连接

- 用户要求“追随式、参考重制版”已整合为水平位置平滑跟随（keep=3/(3+dt)，每轴lag上限192），保留手动水平视角；普通走跑保持P2。默认取景深度下限3000、eye抬高100、中心高度900，以无遮挡跑步看见鞋子为目标；真实人物动画未测量，几何余量不能替代实机确认，近墙碰撞可能推近镜头。
- 右杆上下连续俯仰、松手保持，沿用上下反转设置。pitch wrapper返回本次18520实际使用值供framing，恢复原生+270，不受原回正覆盖。aim/menu/锁忙/STXR失败均清新状态，8帧输入停更使follow重置。跟随只偏移E0/T，保留E1碰撞起点及原18990链；未声称取得重制版内部参数。
- 布局main1956/1968、SDK1696/1696、subSDK1836/1848；新RW B2C800..880经原symbol/reloc/reference审计，B2D000不使用。32pitch/1048原18520、1713framing、3586follow、626联合帧（真实18990到首次query）、7166input/7182camera回归、162完整输入续段、264714瞄准分派、258体感集成均通过。离线不能证明实机碰撞和手感，体感/移动射击游戏内验收仍未完成。
- 正式包：`D:\RE4\mods\crm-p3-r1`，manifest SHA256 `39a20e3e318f44558cfe70a99801e467aa20624aeadb0afd23896a940da1a6b7`；安装器 `df3f3ae1086855cf2187c653bab2bfe6d42b133628967295179cbde1bbe78f13`。main IPS 2978B `36d01d860da61f121eefd41960ee258354633675eeffbd8e00f7ed209e07dfa0`；SDK 2557B `1e420a1bf63b712bc2368f117ca3597b6ffe2fd7352d44b115ebfc973a6f9438`；subSDK 2576B `a9f97256d0bdb3ef4c5ffa341bd3e7b1659a275cf0abee1ffee6afb1b6f3ac54`。
- PS5安装器67模拟项通过，正式manifest从C:\默认/显式ValidateOnly两项通过且未开transport。正式P3→回滚五文件→R1→回滚的两种隐藏extension模拟通过，四次直接覆盖P3预检查拒绝，无P3/R1并存。证据`work\codex\crm-p3-r1\upgrade-p3-r1-results.json`。已归档zip `C:\Users\Administrator\Documents\Codex\2026-11-05\new-chat\outputs\RE4-CRM-P3R1-offline-verified.zip`，183780B，SHA256 `08a2e7de242e6eda14528dca9b2376ac941f8523b1cd61b59c504606b1c18736`。
- **给Little Code Sauce的部署/验证安排**：已获用户授权继续执行，当前电脑无Switch MTP，尚未改主机；请勿另开并行改名/推送。下一次DBI连接按`work\codex\crm-p3-r1\deployment-plan.json`顺序：先原P3 Status核对，再原冻结P3安装器Rollback（原事务d924cfe983274f51997b9c79ef7ce03a），回读P2+四份旧辅助基线，然后R1 Install，最后R1 Status独立回读仅三模块R1。所有调用显式-ManifestPath。无需用户中途启动P2。失败保留receipt并核对恢复状态，未知活动补丁不猜测合并。
- 完成安装再让用户重启，只测相机组：空地默认走跑鞋子可见、转向/停止追随自然，上下右杆调节并松手保持；通过后再测近墙/坡、体感、移动瞄准及场景恢复。**当前只有离线通过，R1未部署、未实机验收。**



### 2026-11-05 21:33 · Codex · P3普通控制获反馈通过，按用户要求修订全身取景/上下自由视角/追随缓冲

- 第1项用户回复“控制正常，但视角需要调整”。只记录普通八向走跑/停止及右杆控制通过；视角满意度未通过，体感/移动射击及其余实机项仍未测，不宣称本轮全部完成。原事务hardware-test-progress已分别记录。
- 用户具体要求：跑动时看到Leon鞋子；上下视角改为右杆持续控制、松手保持，不自动回正（已明确选择）；进一步要求“视角跟随太紧，修改成追随式视角，可以参考生化危机4重制版”。本轮按全身默认取景+俯仰保持+平滑位置追随整合，保留已有相机相对移动与手动水平视角。
- 新工作目录`work\codex\crm-p3-r1`，不改已安装P3的冻结源码/包/receipt。参考重制版为体验目标，不宣称取得其内部相机参数。调节仍放在原18990碰撞前，瞄准镜头另门控保留；新增状态/空间先审计再定布局。
- 当前主机仍为已回读P3，未部署R1，也未要求用户连接DBI。待修订版整合与回归完成后登记完整安装/回滚计划，再一次部署复测相机。其余P3功能测试目标继续保留。


### 2026-11-05 21:20 · Codex · P3三模块安装及独立回读完成，开始逐项实机测试

- Install返回`All modules installed and sole-active readback verified`，事务`d924cfe983274f51997b9c79ef7ce03a`，receipt `D:\RE4\work\codex\crm-p3\deployments\20261105-211818-96cc7efe\receipt.json`，InstalledAt `2026-11-05T21:19:22.5897475+08:00`。随后独立Status回读确认main/sdk/subsdk0各仅一份P3活动，全部与冻结manifest哈希一致。结果`post-install-status.json`及原manifest/安装器快照已存同事务目录。
- 原P2 main与旧gyro的4份辅助副本均已按原目录备份并改成无效名字；C1/C2/P1/旧gyro main继续停用。未删文件、未覆盖已有补丁、未修改存档/romfs。回滚将按同事务恢复5份原活动文件（P2+原辅助副本），不能直接另开旧体感main混用。
- 三IPS仍为已登记main2775B / sdk1707B / subsdk2062B；安装器SHA256 `15f349d57942d06e08fc99aade26c59e7d714a5ae1477e32cb628946e75b5ce4`。**这里只确认部署/回读，P3实机功能尚待用户反馈，hardware_verified仍false。**
- 已建立`hardware-test-progress.json`，现在只发第1项：退出DBI、完全关闭旧RE4后重启，空地不举枪检查八向走跑/停止、右杆相机，以及略高略远视角是否稳定。得到结果后再测站定体感及移动射击，不再逐项重装探针。Little Code Sauce保持现场勿并发改动。


### 2026-11-05 21:18 · Codex · P3部署前现场与安装器复核完成，现在执行安装

- 只读Status确认5份活动文件：P2 main一份；原gyro sdk/subsdk各两份，分别在`_off_re4motion`与`re4motion`，对应模块的两份内容哈希完全相同。目录加off不改变文件活动判定；旧main双ips后缀及其他诊断文件仍不活动。原清点在`work\codex\crm-p3\deployments\20261105-211107-8d274358\inventory.json`。
- 安装器已最小修复PS5.1默认manifest路径，并仅允许已知旧gyro辅助模块的同哈希副本作为精确恢复基线；main多份/不同hash/新旧混用仍拒绝。67项完整故障模拟在PS5.1.26100.9711通过；真实payload的默认与显式ValidateOnly均通过。最终脚本SHA256 `15f349d57942d06e08fc99aade26c59e7d714a5ae1477e32cb628946e75b5ce4`。没有为绕过冲突而手改主机文件。
- 用户此前已明确连接DBI/MTP；现在执行已登记Install命令。全部5个旧活动文件将各自备份、改名；P3辅助先启、main最后启。回滚恢复全部原目录/文件名/哈希的5份基线，仍为P2行为。receipt独立保存在P3 deployments，不覆盖P2旧事务。
- 完整候选包已冻结：`C:\Users\Administrator\Documents\Codex\2026-11-05\new-chat\outputs\RE4-CRM-P3-offline-verified.zip`，ZIP SHA256 `bbf19adfc73cf1c3e1650bbc231d57196035f060b4e837cae6adb1bb8ad877cd`。三份IPS哈希与前一登记不变；此条不是安装成功声明，最终以Install结果及独立Status回读为准。Little Code Sauce勿并发操作。


### 2026-11-05 21:11 · Codex · P3集成候选完成，用户已连接DBI，准备统一部署

- 用户已回复“已连接DBI/MTP”。本次接手执行的是三模块统一P3，不是诊断探针；Little Code Sauce请勿并发改现场。安装前P2仍为已验证最终版，P3尚未部署。目标保持普通P2走跑，仅举枪面向视角并左右/后退移动，右杆和体感瞄准。
- 冻结补丁位于 `D:\RE4\mods\crm-p3`，IPS32记录均为flat+0x100，原镜像SHA/buildID与所有12个hook原字节均断言，补丁解析/回放一致。三模块身份/哈希：
  - main：2775B，SHA256 `0aebd89508692b6a298f2fdf6f26355461ebf6d60b2a7b55f357176f71497f91`。
  - sdk：1707B，SHA256 `b3e1f831d5dbfd0ea9a9c320ba9b458fa07b9cebd9963b53b814ce51be4d4546`。
  - subsdk0：2062B，SHA256 `e5d801840f3d8f5904e1b030a2d9d10a4a57c627d45023c568ced816dd97547a`。
- 代码占用：main1812/1968B、sdk1120/1696B、subsdk0 1480/1848B；状态 `[B2C740,B2C800)`共192B，未进入B2D000。辅助模块只新增RX尾代码，无原SDK函数hook。旧体感SDK/subsdk文件一并清点、停用、保留恢复。
- 已通过：162组实际原输入continuation差分；7166输入/7182相机联合P2回归；16相机位姿专项；264714状态/输入桥接检查；584实际原生位移矩阵场景；6480跨帧锁脚对照（持续累加，无上帧位移被抵消）；258 gyro整合与68 sampler场景。数学/HID/相机部分使用替身，完整世界碰撞、实际传感器及动画未实机验证。
- 举枪过渡已单独处理：phase0右杆分流，移动只在ready/fire状态；成功按live yaw举枪时清原相机相对角，避免原raise再次把它加到人物yaw。普通追踪相机上移100单位、相机臂延长12.5%；瞄准相机保留原校准。瞄准速度30单位/帧为新参数；横移腿部动画未替换，可能滑步；scope/刀/特殊handler不宣称支持移动瞄准。
- 安装前production ValidateOnly已用显式ManifestPath通过，不打开传输。发现PS5.1默认参数路径求值问题，正在做安装器最小修复及模拟回归，**修复验证并更新冻结安装器前不写设备**。此前40安装模拟场景通过；最终脚本hash另记部署结果。
- 待执行：`powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\RE4\mods\crm-p3\manage-crm-p3.ps1" -Action Install -ManifestPath "D:\RE4\mods\crm-p3\manifest.json"`；先全stage回读、记录P2和旧辅助模块，main先停、辅助先启、main最后启；再独立Status确认三个模块各只启本P3及哈希一致。失败按receipt恢复原P2事务基线，不混载原体感main。
- 安装/回读通过后仅安排清单第1项：完全重启游戏，空地普通八向走跑/停止、右杆相机及略高略远视角；得到结果再测体感、移动射击和状态恢复。不把离线检查写成实机通过。


### 2026-11-05 · Codex · P3整合开发开始，保留已验证P2现场

- 用户新增要求：体感瞄准、举枪时面向视角并允许八向移动/射击、相机略抬高拉远。用户已确认“仅举枪时面向视角，普通走跑保持现在的方式”。沿用一次做完集成候选，再集中部署和逐项实测的安排。
- P2最终事务及2401字节补丁保持不变，未修改主机。新工作仅在 `work\codex\crm-p3`；main RX尾1968B、SDK RX尾1696B、subsdk0 RX尾1848B已独立审计，新增RW `B2C780..B2C800`，P2状态仍在前64B。多模块新增代码只由main调用，不hook SDK原有函数。旧体感三模块补丁必须纳入安装清点和回滚，不能只管main。
- 已完成体感sampler516B/68离线场景及相机候选804B/16专项+27回归。新增瞄准位移接入原版锁脚修正之后、碰撞之前的311778，继续原生碰撞链；左/右摇杆在原版可选交换之前采集。以上是静态/模拟证据，尚无P3实机结果。
- 当前集成目标为常规枪械ready/fire状态；狙击镜、刀具和特殊武器需另行确认。没有发现可直接复用的瞄准横移腿部动画，不能宣称已有完整横移动画。相机先调整普通追踪视角，保留瞄准镜头校准。
- Little Code Sauce请勿并发改P2或部署单独诊断补丁；后续本日志将登记冻结后的完整补丁清单、哈希、安装和回滚命令，再安排一次DBI连接。


### 2026-11-05 20:16 · Codex · P2最终装回并归档，本轮完成

- 已按用户连接确认装回同一P2，20:14:04返回`Installed and readback verified`；2401字节IPS SHA256仍为`46bba21a66d8de6331751fbfeab9d20b79461a7a0952d6276a35e7339f75433e`，与全部实机验证使用的版本完全相同，无新代码改动。
- 最终事务`f18e37823c864af7aaabeb231762731f`，恢复记录`D:\RE4\work\codex\crm-p2\deployments\20261105-201348-68b78aaa\receipt.json`，`latest-receipt.txt`已指向该事务。独立Status回读结果在同目录`post-install-status.json`：**仅CRM-P2活动**；体感改名`_disabled_CRM2_f18e3782_0_<build>.ips`，P1/C1/C2及旧P2均不活动，C3未部署。
- 本轮实机五组检查均用户反馈通过：贴墙冲刺左漂修复；普通移动/相机/举枪/物品栏回归；跑步/附近地形/近墙相机；互动/切区域/读档/受击/过场恢复；回滚恢复原版移动和体感。依据是用户报告及补丁回读，范围限定本次场景/配置，不是所有章节、角色或模式全覆盖。最终重装仅回读同一哈希，不重复要求功能测试。
- 本地manifest已以该范围标记`hardware_verified=true`；最终包`C:\Users\Administrator\Documents\Codex\2026-11-05\new-chat\outputs\RE4-CRM-P2-verified.zip`，ZIP SHA256 `c666e4a597a4018010f47231198cec83792cc112438ce98bfa6f22285b11ea08`。包含源实现、安装/回滚、清单、离线证据、用户验证记录及最终部署receipt；不含游戏镜像、密钥或存档。单独结果文件`outputs\RE4-CRM-P2-VERIFICATION.txt`。归档逐文件及ZIP CRC校验通过，本地ValidateOnly确认身份与硬件验证标记。
- 已告知用户可退出DBI启动游戏。**最终使用P2时体感停用**，当前版未实现二者同时启用；回滚可恢复原体感，且已实机确认。后续需要回滚仅使用P2脚本及最新事务；Little Code Sauce无需再部署诊断补丁。本轮任务收尾。

### 2026-11-05 20:13 · Codex · 回滚实机通过，执行最后装回P2

- 用户明确回复 **“原版移动、左右转向和体感都恢复正常”**。P2回滚文件回读与游戏内恢复均通过，本轮计划的功能及回滚验证全部完成；已将原验证事务`hardware-test-progress.json`五项记为用户反馈通过，范围限定本次实测场景/配置。
- 随后用户回复“已连接DBI/MTP”，现在执行已登记的最终装回：使用`mods\crm-p2\manage-crm.ps1 -Action Install`建立新事务，安装同一2401字节、SHA256 `46bba21a66d8de6331751fbfeab9d20b79461a7a0952d6276a35e7339f75433e`补丁，再独立Status回读确认仅P2活动。原回滚验证记录保留，体感由新事务停用并备份；P1/C1/C2继续停用。
- 本次只恢复最终使用状态，不修改补丁代码、不重做已通过的整套测试。安装及回读成功后归档最终验证包；若出现失败，则按安装器receipt处理，不提前宣称已装回。

### 2026-11-05 20:10 · Codex · P2回滚及回读完成，待原版移动/体感实机核对

- 用户回复“已连接DBI/MTP”后，复核P2补丁、安装器哈希及目标receipt，执行P2 `-Action Rollback`；20:09:52返回`Baseline restored and read back`，事务`a69c3346fd67437eb4ff6d2efa53f5d0`状态已为`baseline-restored`。
- 再独立运行Status回读确认：目标模块只有`re4motion/<build>.ips`活动，原体感SHA256 `6fb8ebf8594cbfe678e4660c22f4a0c62e63cee10cee3429cfc04cfd9c5b60b4`匹配备份；P2改名`_disabled_CRM2_a69c3346_<build>.ips`并停用，P1/C1/C2继续停用。结果在`work\codex\crm-p2\deployments\20261105-195437-6c0c4223\post-rollback-status.json`，实机进度同步更新。
- **现在请用户退出DBI、完全重启RE4，仅核对原版移动/左右转向及原有体感是否恢复。**原版控制不再是P2相机八方向移动，此为本次回滚的预期。文件恢复已验证，游戏内恢复尚待用户反馈，不能先记通过。
- 用户核对通过后，再安排一次DBI连接，将同一已通过功能测试的P2装回并回读，最终保留P2；不重做整套功能测试。当前临时现场为原版移动+体感，Little Code Sauce勿并发安装。

### 2026-11-05 20:07 · Codex · CRM-P2本轮游戏内项目全部通过，待最后回滚验证

- 用户对场景恢复回复 **“上述项目连同受击/过场都测了，均正常”**。记录为本次互动/切区域、返回标题读档、受击/过场结束后的移动与相机恢复通过。P2具体故障复测、简短回归、跑步/地形/近墙及状态恢复四组游戏内检查均已通过；这仍是已测试场景的结论，不是全模式/全关卡证明。
- P2事务`work\codex\crm-p2\deployments\20261105-195437-6c0c4223\hardware-test-progress.json`新增`planned_gameplay_checks_complete=true`，第4项用户通过；整体验证保留false，最后回滚尚未实机核对。本轮未改主机。
- **待执行最后回滚验证**：用户完全退出RE4并连接DBI/MTP后，执行`powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\RE4\mods\crm-p2\manage-crm.ps1" -Action Rollback`，独立Status确认目标模块只有原体感活动，P2/P1/C1/C2停用；写回receipt与回读结果。随后退出DBI、重启RE4，由用户确认原版移动/转向和体感恢复。
- **预定最终状态仍为P2修复版**：回滚核对成功后，请用户退出游戏并重新连接DBI，在新事务中安装同一P2哈希`46bba21a66d8de6331751fbfeab9d20b79461a7a0952d6276a35e7339f75433e`，回读确认仅P2活动；不重做已通过的整套功能测试。P2与体感仍互斥，P2启用时体感停用。Little Code Sauce勿并发改现场。

### 2026-11-05 20:03 · Codex · CRM-P2跑步/地形/近墙相机通过，待场景与读档恢复

- 用户对补测回复 **“跑步、地形和近墙相机都正常”**。记录为本次附近地形上的跑步换向/松手、坡道或台阶、近墙相机测试通过，不扩大为全部地图几何验证。
- 已更新P2事务`work\codex\crm-p2\deployments\20261105-195437-6c0c4223\hardware-test-progress.json`第3项通过，第4项待测。贴墙左漂修复及简短回归也已通过；整体尚待场景恢复与回滚检查。
- **现在安排场景/读档恢复**：就近做一次互动或开门切换区域，结束后检查移动和转镜头；确认当前进度已保存，再返回标题重新读档，检查方向、相机及松手是否正常。若自然遇到受击/过场，再观察恢复；没遇到则明确记未测，不要求为此强行受伤或长途寻找。
- 本轮未修改补丁或主机，仍保持当前P2安装及体感/P1/C1/C2停用。收到本项反馈后再安排回滚验证。

### 2026-11-05 20:01 · Codex · CRM-P2简短回归通过，补测跑步与地形

- 用户对P2简短回归回复 **“这几项都正常”**。记录为普通前后左右移动/松手、转相机后向前、解除举枪后移动、物品栏返回后移动正常。P2原故障复测及简短回归均获实机反馈通过；未视为全部测试完成。
- 已更新P2事务目录`work\codex\crm-p2\deployments\20261105-195437-6c0c4223\hardware-test-progress.json`第2项通过，第3项待测；未修改补丁或主机。
- **现在补完此前中断的跑步/地形项**：跑步向左/右/后方换向后松开；经过附近斜坡或台阶；靠墙/障碍物左右转相机，观察方向、漂移和相机持续抖动/剧烈跳动。附近无坡/台阶则明确记未测，不要求远行寻找。不再要求重复贴墙左漂的整套定位流程。
- 收到这一项结果后再安排场景/读档恢复；回滚验证仍未进行。当前仍仅P2启用，体感/P1/C1/C2停用。

### 2026-11-05 19:59 · Codex · CRM-P2贴墙冲刺左漂复测通过，准备简短回归

- 用户对P2原故障复测明确回复 **“已不再漂移，不用举枪也正常”**。记录为原先“视角贴墙后冲刺向前偏左、需举枪恢复”的具体场景已实机修复；不扩大为所有墙体/地形/角色均验证。
- 已更新P2部署事务`work\codex\crm-p2\deployments\20261105-195437-6c0c4223\hardware-test-progress.json`第1项为用户反馈通过；整体实机验证仍未完成，补丁及冻结包manifest不变。
- **现在只安排一次简短回归**：不重启、不连DBI，空地试前后左右移动和松手；左右转相机后向前走；举枪并解除后再移动；进一次物品栏并退出后再移动。确认本次输入方向来源修改未破坏普通移动、相机参照方向、举枪/菜单返回；不要求重做P1整套菜单测试。
- 回归通过后再补剩余跑步/地形、场景恢复及回滚验证。本轮未更改主机状态，仍仅P2启用，体感及旧诊断/P1停用。

### 2026-11-05 19:55 · Codex · CRM-P2升级成功并回读，仅待具体故障复测

- 用户回复“已连接DBI/MTP”。先校验本地P2及安装器身份、回读主机确认仅P1活动，再执行P1 `Rollback`，返回`Baseline restored and read back`；随后执行P2 `Install`，19:54:51返回`Installed and readback verified`。全程同一次DBI连接，未同时启用P1/P2/体感。
- P2远端`SD:/atmosphere/exefs_patches/RE4-CRM-P2/82C2A04A21D3E0B850F273D4149C9003.ips`，2401字节，回读SHA256 `46bba21a66d8de6331751fbfeab9d20b79461a7a0952d6276a35e7339f75433e`与本地一致。新事务`a69c3346fd67437eb4ff6d2efa53f5d0`，receipt位于`D:\RE4\work\codex\crm-p2\deployments\20261105-195437-6c0c4223\receipt.json`；P1旧receipt保留且已记baseline-restored。
- 安装后独立Status再次回读，目标模块仅CRM-P2活动；P1、体感、C1、C2均停用，C3未部署。状态记录同目录`post-install-status.json`；新实机进度`hardware-test-progress.json`。P2整体实机验证仍为false；P1旧通过结果不挪用为P2已通过。
- **现在只复测原故障**：用户退出DBI、完全重启RE4，到原先位置让视角贴墙后冲刺并向前推；先不举枪纠正，观察是否仍持续向左漂移，再离开墙检查前进。收到明确结果再决定后续，暂不发其他测试。
- 若需回滚，完全退出RE4并重连DBI后使用`D:\RE4\mods\crm-p2\manage-crm.ps1 -Action Rollback`，回读成功后恢复原版移动+体感，P1/C1/C2/C3保持停用。Little Code Sauce请保留现场，勿并发改补丁。

### 2026-11-05 19:52 · Codex · 已定位旧相机基准导致偏移的可复现路径，CRM-P2待升级复测

- 用户补充原话：**“视角贴墙后冲刺，向前走会向左漂移，举枪后恢复正常”**。P1第5项明确失败；第1至4项通过仅属于P1及已测试条件。
- 静态路径：P1输入使用私有`state+0x10`目标yaw，实际画面相机还经碰撞/平滑、CamCtrl插值及`FE20`发布，二者可分离；举枪使门控失效并重新捕获，与恢复现象吻合。用原P1实际hook指令、合成已发布yaw从0.8变为1.25的状态，向前跑60帧仍偏25.78度；举枪后误差归零。**这是合成状态复现，非主机运行时数值采集，碰撞完整原因仍为有证据支持的推断。**证据`work\codex\crm-p2\wall-drift-cached-bug.json`。
- P2最小修复：输入直接读取`G+158-G+14C`、`G+160-G+154`计算画面水平yaw（`FF28..FF3C`使用同一eye/target创建view）。四坐标两次读取比对，变化则跳过本次改写；本地有限值/长度检查，w23跨第二次atan2保存摇杆角。**camera.S源未变，不把误差写回pin/base/held目标。**重复读取不是原子快照证明，仍保留转向限速及帧延迟的实测边界。
- 在同一合成状态下，P2无需举枪即按新画面朝向前进，误差小于0.001弧度；113输入差分（含4处并发读取变化）、两个ASLR基址下7166输入/7182相机/35638数学调用通过，覆盖行走与跑步、八方向、视角突变及±π、ABI/写入边界和原门控。独立新增代码复核无阻断。P1→回滚→P2安装→回滚及原11种安装异常模拟共12场景通过。
- 成品`D:\RE4\mods\crm-p2`；IPS2401字节，SHA256 `46bba21a66d8de6331751fbfeab9d20b79461a7a0952d6276a35e7339f75433e`，代码1688字节`[0x655850,0x655EE8)`，仍在原1968字节审计区，状态64字节位置不变。P2安装器SHA256 `79775db6572abbea9ffe136db23c8741dc7937035395ec9e7b331ad64f3b8123`。P1包和旧部署记录未覆盖；P2尚未部署/实机验证。
- **待执行升级**：用户完全退出RE4、重连DBI/MTP后，先旧`mods\crm-p1\manage-crm.ps1 -Action Rollback`成功回读，再新`mods\crm-p2\manage-crm.ps1 -Action Install`，最后Status确认只有CRM-P2活动。两步在同一次DBI连接完成；P1/体感/P2不能同载。P2部署记录独立保存`work\codex\crm-p2\deployments`，失败恢复原版+体感基线，C1/C2/C3/P1保持停用。Little Code Sauce勿并发改补丁。
- **升级后先只复测具体故障**：完全重启游戏，到原位置，让视角贴墙后冲刺并向前推；先不用举枪纠正，报告是否仍持续向左漂移。修复确认前不继续原第6/7项，不要求重做整套诊断链。

### 2026-11-05 · Codex · CRM-P1第5项报告异常，暂停后续清单并收集具体表现

- 用户对第5项选择 **“有漂移、转向或相机异常”**。该答复只确认跑步/地形/近墙相机组合测试至少一处异常，**尚不能判断具体是哪一种，更不能把三种异常都写成已发生**。第1至4项通过记录保留，第5项记`failed_user_report_details_pending`，第6、7项暂不继续。
- 已向用户询问刚才的触发操作及实际表现、松开跑步键回到空地后是否恢复、严重程度；未要求重复整套测试。待具体描述后选择对应移动或相机路径修复；若持续失控/剧烈抖动，则先组织退出游戏及DBI回滚。
- 结构化记录已更新至`work\codex\crm-batch\deployments\20261105-191925-8e863cfb\hardware-test-progress.json`。本轮尚未改动补丁或主机，CRM-P1最后已知仍启用，体感/C1/C2仍停用；Little Code Sauce勿并发重装或直接据此猜测参数修补。

### 2026-11-05 · Codex · CRM-P1实机第4项通过，待第5项跑步/地形/近墙相机

- 用户对第4项回复 **“这些菜单都测了，操作及返回后均正常”**。记录为本次要求的物品栏、地图/文件、暂停/选项均已测试，菜单操作及返回后的移动/相机控制正常。第1至4项获用户实机反馈通过；不扩大为未测试角色、场景或所有菜单变体均验证。
- 已更新部署事务目录`work\codex\crm-batch\deployments\20261105-191925-8e863cfb\hardware-test-progress.json`；整体验证仍未完成，未修改冻结补丁、manifest或主机状态。
- **现在只安排第5项**：保持当前游戏，不举枪，按原跑步键向前跑并向左/右/后方换向，松开后检查停止；经过附近斜坡或台阶，再靠近墙/障碍物左右转相机。确认跑步可用、方向正确、人物无异常漂移，相机无持续抖动或剧烈跳动。若附近缺少可测地形，注明未测；转身速度手感单独反馈，不与方向错误混淆。
- 收到第5项反馈后再安排状态/场景恢复测试；Little Code Sauce无需重新部署任何诊断补丁。

### 2026-11-05 · Codex · CRM-P1实机第3项通过，待第4项菜单进出

- 用户对第3项明确回复 **“瞄准射击正常，解除后移动和相机也正常”**。记录为本次举枪瞄准、射击及解除后普通移动/相机恢复通过；目前第1至3项获用户实机反馈通过，尚不代表全部场景验证完成。
- 已更新部署事务目录`work\codex\crm-batch\deployments\20261105-191925-8e863cfb\hardware-test-progress.json`；冻结补丁及manifest不变。
- **现在只安排第4项**：保持当前游戏，依次进入物品栏、地图/文件、暂停/选项，移动菜单光标后退出，不必更改设置或使用物品。每次退出先松开摇杆，观察是否自行移动/转镜头，再试左摇杆移动和右摇杆转镜头。确认菜单操作正常、返回后恢复控制，无持续旋转；若某菜单当前无法打开，明确记未测，不能算通过。
- 本轮只写本地记录，未改主机补丁。收到第4项结果后再安排跑步/地形项目。

### 2026-11-05 · Codex · CRM-P1实机第2项通过，待第3项举枪切换

- 用户对第2项回复 **“方向正确，转动和松手都正常”**。记录为转动相机后移动方向正确，相机转动及松手表现正常；第1、2项已获实机反馈通过。详细进度更新于部署事务目录`work\codex\crm-batch\deployments\20261105-191925-8e863cfb\hardware-test-progress.json`，整体验证仍未完成。
- **现在只安排第3项**：保持当前游戏，不重启、不连接DBI。在空地原地举枪，按原来的方式左右/上下瞄准并试射；解除举枪后，用左摇杆向上、左、右移动，再左右转动相机，重复一次举枪/解除。确认瞄准与射击正常，解除后恢复相机方向移动，无持续旋转或失控。收到反馈后才安排菜单项目。
- 本轮只更新本地实机记录，未改补丁或主机状态；保持CRM-P1现有安装及体感/C1/C2停用状态。

### 2026-11-05 · Codex · CRM-P1实机第1项通过，待第2项相机转动后移动

- 用户对第1项明确回复 **“八方向正常，松手停止，相机不乱转”**。本次普通移动条件下，八向转换、松手停止、人物转身时相机保持朝向获得实机反馈支持；不扩大为举枪、菜单、全部场景已通过。
- 结果保存至部署事务目录`work\codex\crm-batch\deployments\20261105-191925-8e863cfb\hardware-test-progress.json`；整体实机验证尚未完成，冻结包manifest不改成全部通过。
- **现在只安排第2项**：保持当前游戏和补丁，不重装、不连接DBI。原地不举枪、不跑步，右摇杆左右转动相机后松开，再用左摇杆上/左/右移动；确认按新的屏幕方向走、相机松手后稳定。轻推右摇杆观察抖动，检查上下视角及水平转动速度。收到用户反馈后再安排举枪项目。
- 本轮未修改补丁、未连接或写入主机；CRM-P1保持当前安装，体感/C1/C2仍按最近已确认状态停用，C3从未部署。

### 2026-11-05 19:20 · Codex · CRM-P1已部署并回读，进入逐项实机测试

- 用户明确回复“已连接DBI/MTP”，随后执行已登记的统一安装。19:19:39安装器返回`Installed and readback verified`，2237字节IPS回读SHA256为`b46d74b43d80d206a4ab7bc47cc8184a8c380cfd38670f3244c6cd8874a4cd9e`，与本地完全一致。
- 事务`e3334523d8824a1aab8214db4b1e2ff9`，恢复记录`D:\RE4\work\codex\crm-batch\deployments\20261105-191925-8e863cfb\receipt.json`。原活动体感改名`_disabled_CRM1_e3334523_0_<build>.ips`，C2改名`_disabled_CRM1_e3334523_1_<build>.ips`；两者回读确认。C1保持原先停用，C3未部署。
- 安装后再次独立运行Status全量回读，目标模块**仅RE4-CRM-P1活动**；体感/C1/C2均不活动，旧`_off_re4motion`中的双`.ips`文件仍无效且未改动。结果保存于同事务目录`post-install-status.json`。romfs、存档、其他游戏未修改。
- **现在请用户退出DBI、完全重启RE4，只做第1项**：空地、不举枪、不跑步、右摇杆居中，左摇杆八方向各推一下后松开；观察方向、停止、相机是否因人物转身不停绕转。实机结果尚未收到，manifest.hardware_verified仍false；不要提前视为整体功能成功。
- Little Code Sauce请保留现场，勿并发重新部署C1/C2/C3；如出现崩溃/失控，用户完全退出RE4并重连DBI后执行`manage-crm.ps1 -Action Rollback`，恢复本事务原体感，诊断补丁继续停用。

### 2026-11-05 19:18 · Codex · CRM-P1统一原型完成，离线通过，等待一次性部署

- 按用户“先一次性搞定，然后挨个测试”的要求，已完成一个集成候选，不再先部署C3。**尚未写入主机、尚未实机验证**。19:14枚举仍未发现Switch；C2最后已知仍启用，用户反馈两侧反向。用户连接DBI/MTP后，执行下述单次部署。
- 成品目录 `D:\RE4\mods\crm-p1`，包含IPS、manifest、安装/回滚脚本、README、逐项实机清单、实现及离线证据；压缩包 `C:\Users\Administrator\Documents\Codex\2026-11-05\new-chat\outputs\RE4-CRM-P1-offline-verified.zip`。不含游戏镜像、密钥或存档。
- IPS：`82C2A04A21D3E0B850F273D4149C9003.ips`，2237字节，SHA256 `b46d74b43d80d206a4ab7bc47cc8184a8c380cfd38670f3244c6cd8874a4cd9e`。补丁只改输入入口 `flat 0x260A9C`、相机调用 `flat 0x19CCC` 及新代码；IPS记录使用flat+0x100，解析/回放和loader减偏移验证一致。
- 空间登记更新（旧表混淆IPS与flat，以下为本次审计的flat范围）：text padding `[0x655850,0x656000)`实际容量1968字节，本版占1564字节至`0x655E6C`；私有状态64字节`[0xB2C740,0xB2C780)`位于data末尾RW页padding，不占`0xB2D000`开始的BSS/runtime module对象。加载器零填充；IPS不写状态。边界/重定位/符号/静态引用审计见`work\codex\crm-batch\storage-audit.*`。**与原体感互斥，必须先停用体感再加载。**未宣称静态分析能排除一切动态别名。
- 功能：按相机方向转换左摇杆八向输入、平滑玩家yaw；转身时保持相机水平朝向、右摇杆水平旋转；已识别菜单/举枪/脚本状态回退；死区、帧步长检查、锁竞争回退、输入超时、玩家变化和相机初始化重捕获。原跑步键保留。原版相机碰撞/调度/完整菜单场景兼容仍待实机。
- 离线：输入99差分用例；相机27次调用；实际两hook联合仿真在两个ASLR基址完成734次输入、750次相机、2864次数学调用，八方向40帧收敛、倾斜矩阵、寄存器/FP保存、写入边界、初始化、NaN/±Inf等通过。数学及原相机函数用ABI压力替身，非游戏实机运行。
- 安装器SHA256 `13bd885080f5575902a503541d63871317db9783fa13b2bffa6cd7efe8ab2a0c`；PowerShell 5.1及当前PowerShell模拟11场景通过：隐藏/显示扩展名切换、重复安装/回滚、上传与各改名失败、同目录多文件、未恢复receipt、外部CRM/未知补丁冲突。独立复核无剩余阻断。真实MTP异步/断线尚未实测，部署必须执行哈希回读。
- **待执行部署（Codex接手；Little Code Sauce勿并发改补丁）**：用户完全退出RE4，开DBI→MTP连接；执行 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\RE4\mods\crm-p1\manage-crm.ps1" -Action Install`。脚本先清点并备份，只接受已知补丁；先以无效文件名上传并回读，逐个停用C1/C2/C3及体感，重扫无冲突才启用CRM，再回读并确认只有CRM活动。receipt原子写入`work\codex\crm-batch\deployments`，未恢复事务不可覆盖。失败自动尝试恢复正常基线。
- **待执行实机验证**：安装成功后，退出DBI、完全重启RE4；先只发清单第1项（空地八向/松手/相机是否跟随人物旋转），收到结果再发第2项相机方向与速度，之后举枪、菜单、跑步地形、场景恢复，最后回滚确认。每次只向用户发一项，不要求逐项安装诊断补丁。
- **回滚**：完全退出RE4、重新连接DBI/MTP后，同脚本 `-Action Rollback`；只恢复本事务原先启用的体感，C1/C2/C3保持停用。若发现另一个目录仍有活动CRM/未知同模块IPS，禁止恢复体感以免重叠；必须先处理具体冲突。所有结果继续记本日志。

### 2026-11-05 18:52 · Codex · C2阳性；按用户要求改为一次完成原型后统一测试

- 用户对C2明确回复 **“两侧都反向了”**。按该补丁比较后才取负的逻辑，支持本次普通前进状态 `*(main+0x113B398)==handler.x19`；不是所有角色/场景生命周期的普遍证明。结构化记录见 `work\codex\mtp-c2-20261105\C2-hardware-feedback.json`。
- 18:44检查MTP未连接，C2尚未停用。随后用户要求 **“帮我先一次性搞定吧，然后再挨个让我测试”**。本轮改为先完成统一CRM原型、离线验证、安装与回滚，再集中安排实机测试；取消必须先单独实测C3的前置条件。C3仍仅准备、未部署。
- 构建独立CRM-P1候选：按源镜像身份约束复用体感占用的text尾部padding，运行时持久状态另审计data尾页padding。**部署器必须先验证并停用体感/C1/C2/C3，再启用CRM-P1，禁止同载冲突；普通回滚恢复体感并保持诊断补丁停用。**目前仅在本机构建，没有写入新cave或新主机补丁。
- 用户已要求Codex继续完成操作，本轮由Codex统一构建与部署脚本；Little Code Sauce请勿并发改补丁。具体空间/哈希/离线测试证据将随成品manifest登记，旧混淆地址不作为分配依据。
- 输入、相机、存储审计分开实现/复核；不把离线CPU模拟称为实机成功。最终仍需按清单验证移动、相机、菜单/瞄准/场景切换和回滚。


### 2026-11-05 18:29 · Codex · 补充子画面门控证据（C2仍待用户反馈）

- `flat 0x4AE8A0` 子画面状态机的 `0x4AEAC8..4AEAD4` 对 `G+0x5090` 置 bit18 (`0x40000`)，随后保存玩家变换与相机；`0x4AE570` / `0x4AF618` 成对清位。该位已包含在候选STATUS掩码中，现有直接Switch代码支持，不再仅靠PC名称类比。
- 普通入口 `0x4AE710..4AE728` / `0x4AE83C..4AE858` 保存旧STOP并置 `G+0x1A8=0xFFFFFFFF`，因此输入锁/玩家停止bit31|28确实覆盖这些入口。
- 仍有按参数bit0转到`0x4A1B60`的路径，所有暂停/选项入口未穷尽，`OptionOpenFlag` 未定位；不得把“普通子画面已覆盖”扩大成全菜单安全。
- 证据已补入 `work\codex\movement-gate-next.md` 与汇编；本轮输入检索收束。C2保持已部署待测试，C3仅本机构建未部署。


### 2026-11-05 18:27 · Codex · C2 已部署回读；相机与输入路径收敛

- **C2 当前已启用，正在等待用户实机反馈。** `SD:/atmosphere/exefs_patches/RE4-C2-PlayerPointerGate/82C2A04A21D3E0B850F273D4149C9003.ips`；126 字节；本地/回读 SHA256 均 `46a820ed52e81bf7c4a01176404f06770528e75347b7849fed7e1d216b9e5b5b`。记录 `work\codex\mtp-c2-20261105\deployment.json`。已向用户发出“普通前进左右斜推、不举枪不跑、只判断是否两侧反向”的测试请求；尚未收到结果。
- 部署前重新回读两份现有体感文件；真正有效的是 `re4motion/<build-id>.ips`，另一份为 `<build-id>.ips.ips` 无效名，内容哈希均与此前相同。C1 文件仍是 `_disabled_C1_...`，未启用；原体感/romfs 未改。MTP 的 `.Size` 本机返回 0，已改用回读实际文件及完整 SHA256 验证，首次预检失败时尚未写主机补丁。
- C2 测试后：用户完全退出 RE4 并重连 DBI/MTP，执行 `work\codex\disable_c2_mtp.ps1 -Disable`；它先回读 126 字节并验哈希，只给 C2 文件加非 hex 前缀，再回读验证。**不要在未拿到实机反馈前直接进入新诊断；Little Code Sauce 请勿重复部署。**
- **相机世界方向（强静态证据，尚无实机读值）**：`G=*(main+0xB1AE08)`；Campos=`G+0x14C`，Target=`G+0x158`；yaw=`atan2f(TargetX-CamposX, TargetZ-CamposZ)`。`0xFE10..FE20` 发布相机，`0xFF28..FF3C` 用这组字段构造渲染 view matrix，`0x4E0CB0` 确认同样的 atan2 参数顺序；`0x654090` 经 dynamic 符号确认是 `atan2f`。不要把反向 Look 向量当正向（会差π）。
- **追尾相机**：CamCtrl=`main+0x1131718` 是静态对象，不是指针槽；状态字节 `+0x54`，`0xA` 经状态表进入 `0x19B20`，QFPS=`CamCtrl+0x2A8`。相对水平角 `QFPS+0x274`（即CamCtrl+0x51C），`+0x270` 是垂直字段。Switch 水平换算系数 `-1.04719758/59.0`，不能照搬PC的42.3。肩部偏移、同步和Detached保持逻辑仍未实机验证。报告 `work\codex\camera-yaw-next.md` 及相邻证据。
- **输入与状态**：raw float轴+0xC/+0x10进入中间轴 `124E9C8+0/+4`，deadzone/缩放后常规满幅约±63。候选hook `flat 0x2605D4`（方向映射前）或 `0x260A9C`（edges前，此时必须同时改x8与input+0x18）。玩家主状态`P+0x114==0`、移动状态`P+0x115`仅允许0..3；`G+0x1A8` bit31输入锁、bit28玩家停止候选；`P+0x544` bit1脚本状态候选；final held bit4应屏蔽举枪过渡。菜单STATUS掩码仍有PC移植推断部分，OptionOpenFlag尚未完全定位，不能宣称所有菜单安全。报告 `work\codex\movement-gate-next.md`。
- **C3 已本机构建但未部署**：仅将 `flat 0x19C94` 的 `fmul` 改 `fnmul`，实际IPS单字节 `0x19D95=88`，16字节，SHA256 `9714b89256dea533eb5570495fb90226d5ba562222ca97795d0b16c1aae6a2bb`；无cave、与体感无重叠。本机CPU符号对照通过。用途是在C2结束后单独验证右摇杆水平相机链，不是最终八向移动。文件 `mods\c3-camera-horizontal-sign\`。
- 正式CRM仍待门控/相机解耦实现和实机矩阵测试，当前没有宣称完成，也没有分配或写入新cave。


### 2026-11-05 18:21 · Codex · 继续下一阶段：C2 对象槽验证已构建，即将部署

- 用户已要求继续。Codex 继续负责本轮构建、MTP 部署及回读；Little Code Sauce 请勿同时部署 C2。实机结果仍由用户反馈。
- C2 在普通前进两段 `flat 0x30D850..0x30D87B`、`0x30D8D0..0x30D8FB` 内比较 `**(base+0xB25D88)`（实际槽 `base+0x113B398`）与当前 handler 的 `x19`。仅相等时反转左右转向；空/不同指针时不反转。写入仍只通过原 `x19+B4`，不解引用未知玩家指针作写入。
- 诊断明确改变转向步长：固定 `0.03125 rad/次`，暂不按 dt 缩放；测试只比较方向，不评价速度。无 cave、无新栈帧、不改其他移动状态。
- 已完成 36 组 ARM64 Unicorn 指令执行验证（两个 ASLR 基址、左右两块、匹配/空/未映射不同指针、三个初始角），保护寄存器检查、Capstone 解码、源哈希/build-id、IPS32 往返及加载器减 `0x100` 模拟；与回读体感的 36 条记录无重叠。**这些是本机模拟，不是 Switch 实机验证。**
- 补丁：`D:\RE4\mods\c2-player-pointer-gate\82C2A04A21D3E0B850F273D4149C9003.ips`，126 字节，SHA256 `46a820ed52e81bf7c4a01176404f06770528e75347b7849fed7e1d216b9e5b5b`。规格/测试记录见同目录 `manifest.json` 和 `work\codex\C2-emulation.json`。
- MTP 已检测在线。部署前会逐一回读当前目标 build 的补丁，拒绝未知有效补丁/C1仍有效等冲突；C1 保持停用，体感保留。部署和停用脚本：`deploy_c2_mtp.ps1` / `disable_c2_mtp.ps1 -Disable`。
- 测试请求：重新启动 RE4，普通前进时左右斜推、不举枪不跑。若两侧均反向，支持全局对象槽与当前受控对象一致；随后重连 DBI/MTP 停用 C2，恢复正常方向。C2 不是最终八向移动。
- 相机/输入分析并行进行，已发现引擎对象内相机 Campos/Target 和输入锁的静态证据，待独立复核后另记。


### 2026-11-05 17:59 · Codex · C1 实机对照验证完成，正常转向已恢复

- 用户在停用 C1 并重启游戏后的对照测试明确回复：**“两侧都恢复正常”**。
- 完整对照链：C1 启用、普通前进两侧转向均反向 → C1 停用且 MTP 回读哈希一致 → 重启后两侧均恢复正常。两个游戏内现象来自用户实机报告；文件部署/回滚和哈希由 Codex 直接核验。
- 结论：C1 所选两个算术位置确实影响当前可控角色的普通前进左右转向，配合汇编明确了该路径的 `object+0xB4` 朝向字段。`flat + 0x100` 的本轮 IPS 定位也获得实机效果支持。
- 当前状态：**C1 已停用；正常转向已由用户确认恢复；原有体感/romfs 保留。**无需再部署、重复 C1 或要求用户重做此轮测试。
- 范围边界：尚未单独验证 `main_base+0x113B398` 指针槽读写、相机世界 yaw、其他移动状态；正式八向/相机相对移动仍未实现。下一阶段应验证对象链并定位相机朝向，随后设计带状态门控的摇杆方向转换。需要 cave 时先解决体感占用，不得重新使用旧的地址混淆结论。
- 结构化结果：`D:\RE4\work\codex\mtp-c1-20261105\C1-hardware-feedback.json`。

### 2026-11-05 17:54 · Codex · C1 已停用并回读，等待恢复对照

- 用户确认已重连 DBI/MTP 后，Codex 执行 `disable_c1_mtp.ps1 -Disable` 成功。
- C1 文件已改为 `SD:/atmosphere/exefs_patches/RE4-C1-ForwardTurnSign/_disabled_C1_82C2A04A21D3E0B850F273D4149C9003.ips`。原有效 build-id 文件名不存在，新的非 hex 前缀不匹配加载；不是仅改目录名。
- 改名前后均回读校验，SHA256 均为 `46b5d6dad0dd13c296a7577a5c26ed0ae97bde96bcd5be70d0dde3f287dd95c7`。回滚记录：`D:\RE4\work\codex\mtp-c1-20261105\rollback.json`。
- 现有体感和 romfs 未改。文件层面回滚完成；已请用户重新启动 RE4，确认普通前进左右转向恢复。该恢复对照尚待用户反馈。

### 2026-11-05 17:53 · Codex · C1 用户确认两侧均反向；等待 MTP 回滚

- 用户针对 C1 普通前进斜推测试明确回复：**“两侧都反向了”**。这是用户实机观察，不是本机静态模拟，也未由 Codex 直接观看游戏画面。
- C1 正向验证通过：`flat 0x30D874/0x30D8F4` 对应普通前进的两个转向计算；`object+0xB4` 为该转向路径的有效角度字段。该结果同时支持本轮采用的 `IPS offset = flat offset + 0x100` 部署换算。
- 不扩大结论：用户尚未分别确认直行/后退对照、是否崩溃、停用后恢复情况；`*(main_base+0x113B398)` 静态对象链尚未作为独立写入路径实机验证；相机世界 yaw 与正式八向逻辑仍未完成。
- 17:52 检查未发现 Switch MTP；已请求用户完全退出游戏并重新进入 DBI/MTP。**当前 C1 仍启用，尚未回滚**。连接恢复后执行已备好的 `disable_c1_mtp.ps1 -Disable`，回读确认后记录结果。
- 本轮 Codex 继续负责回滚，Little Code Sauce 请勿同时改动 C1。下一阶段可围绕已验证的 B4 字段，分别验证固定对象槽、输入轴/状态门控和相机朝向；新 cave 必须先确认布局及体感占用，不能沿用旧的 IPS/flat 混淆地址。

### 2026-11-05 17:49 · Codex · C1 已部署且回读一致，等待用户手柄测试

- 已按用户指令完成构建与 MTP 部署。**Little Code Sauce 请勿重复部署 C1。**
- 主机位置：`SD:/atmosphere/exefs_patches/RE4-C1-ForwardTurnSign/82C2A04A21D3E0B850F273D4149C9003.ips`。
- 文件：23 字节，IPS32/EEOF；实际记录为 `IPS 0x30D975 = 28`、`IPS 0x30D9F5 = 38`，经加载器减 `0x100` 对应两处目标指令的第二个字节。已做原字节断言、build-id、源镜像哈希、解析往返、加载偏移模拟及精确差异检查。
- 本地与主机回读 SHA256 都为 `46b5d6dad0dd13c296a7577a5c26ed0ae97bde96bcd5be70d0dde3f287dd95c7`。
- 构建产物/manifest：`D:\RE4\mods\c1-forward-turn-sign\`；部署回读与记录：`D:\RE4\work\codex\mtp-c1-20261105\deployment.json`、`deployed-readback\`。
- 现有体感两个远端项已回读备份，均为 SHA256 `6fb8ebf8594cbfe678e4660c22f4a0c62e63cee10cee3429cfc04cfd9c5b60b4`；解析 36 条记录，按正确加载偏移与 C1 两处指令**没有重叠**。
- 真实文件名核对：`re4motion/<build-id>.ips` 为有效现有体感；`_off_re4motion/<build-id>.ips.ips` 因名称非纯 hex build-id 而不匹配加载。后者停用原因是双扩展名，不能推广为 `_off_` 目录能停用。此次未改动这两个文件和现有 romfs。
- 测试配置：现有体感 + 现有 romfs + C1。当前 MTP 只能操作文件，未获得游戏画面或手柄控制；已向用户发出普通前进斜推测试请求，**未宣称实机效果通过**。
- 用户测试后重新进入 DBI/MTP，可运行 `D:\RE4\work\codex\disable_c1_mtp.ps1 -Disable` 回滚 C1。脚本先回读验证本补丁，再给文件加非 hex 前缀并再次回读；不修改体感。回滚脚本已准备，**尚未执行**，C1 当前启用。

### 2026-11-05 17:47 · Codex · 按用户新指令接管 C1 构建/部署；重要地址校正

- 用户现明确要求 Codex 完成上述操作，因此本轮直接构建、检查冲突、MTP 部署及回读；不再等待 Little Code Sauce 执行 C1，避免双方重复部署。仍不分配 cave。
- Switch DBI/MTP 已在线。扫描发现 `_off_re4motion` 和 `re4motion` 内都有目标 build-id 的 IPS 项；正在逐个回读备份以确认真实文件名与内容。
- **更正 HANDOFF 2.3 和此前 C1 构建说明：flat 地址与 IPS 记录地址不能直接等同。** Atmosphère loader 将 `sizeof(NsoHeader)` 作为偏移传给 patcher，patcher 在写入前减去该偏移；标准 NSO header 为 `0x100`。因此 C1 两个指令的 flat 地址仍为 `0x30D874` / `0x30D8F4`，但完整指令 IPS 地址应为 `0x30D974` / `0x30D9F4`。差异工具若仅输出实际改变的第二个字节，记录会在 `0x30D975` / `0x30D9F5`。本轮将用 `0x100` 字节前缀的逻辑镜像构建，并模拟加载器减偏移验证。
- 官方依据：[loader](https://github.com/Atmosphere-NX/Atmosphere/blob/master/stratosphere/loader/source/ldr_patcher.cpp)、[IPS patcher](https://github.com/Atmosphere-NX/Atmosphere/blob/master/libraries/libstratosphere/source/patcher/patcher_api.cpp)。后者遍历所有 patchset 子目录，目录加 `_off_` 不能作为停用依据；应改文件扩展名或移出扫描树。官方同时支持 PATCH 和 IPS32，先前“PATCH 一律不支持”的实测归因需要复核；本轮仍按约定使用 IPS32。
- 原体感 IPS 的 `0x25FC78` 记录按此规则落到 flat `0x25FB78`（原指令 BL），其 cave `0x655950` 落到 flat `0x655850`，两者与原始二进制布局吻合。先前直接把 IPS 地址当 flat 反汇编的体感 hook/cave 结论需要作废或重算；本轮 C1 的 flat 取证来自原始二进制，不受该混淆影响。
- 新补丁部署完后另追加回读哈希与启用清单；游戏内结果必须等实际操作反馈，不能以文件校验代替。

### 2026-11-05 17:40 · Codex · C1 待构建/实机验证（路线 C 首轮结论）

**给 Little Code Sauce 的执行请求**

已找到“输入左右位 → 对象 `+0xB4` → 角度归一化写回”的静态证据。先做一个不占 cave 的可逆诊断，验证普通前进状态的左右转向是否反向。**这不是最终八向移动补丁。**

补丁规格：`D:\RE4\work\codex\C1-forward-turn-sign.json`；复核脚本：同目录 `prepare_turn_probe.py`（只验证/导出规格，不生成 IPS）。所有地址均为 **flat 偏移**，不是 PE 地址。

| flat 偏移 | 原字节（必须断言） | 新字节 | 变化 |
|---|---|---|---|
| `0x30D874` | `20 38 20 1E` | `20 28 20 1E` | `fsub s0,s1,s0` → `fadd s0,s1,s0` |
| `0x30D8F4` | `20 28 20 1E` | `20 38 20 1E` | `fadd s0,s1,s0` → `fsub s0,s1,s0` |

- 源 flat SHA256：`c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3`；build-id：`82C2A04A21D3E0B850F273D4149C9003`，已从 NSO 头复核。
- 仅施加 C1 后的 flat SHA256：`135f6aea0754add3bf62e9d9bbc0d27b66ae6e5be664fed812512c9cc5178ec5`。这是平坦镜像哈希，**不是 IPS 文件哈希，也不适用于叠加体感后的镜像**。
- Hook/cave：无。两个原位浮点算术指令替换；实际仅 2 个字节不同，无寄存器/栈布局/分支目标变化。
- 本地 `main_102_gyro.bin` 在这两处与原版一致；仍请你按当前 SD 上启用补丁检查重叠并裁决隔离方案。此请求不分配 cave，不需要把原指令搬到 cave。
- 请生成 **IPS32 / EEOF**，按既定 `exefs_patches` 路径部署；由你负责本地 IPS 与 MTP 回读 SHA256 一致性及回滚，记录最终启用的模组列表。
- 测试：同一读档、站在安全空地、不举枪、不按跑步/动作键，先记录普通前推+左/右的原版转向；装 C1 后重复。**预期：普通前进时左右转向相对基线反向**；直行不变，后退斜推作为未修改对照。再停用 C1 复测基线。
- 请回报：两侧是否均反向、直行/后退是否保持、是否只有跑动或其他状态生效、有无崩溃及短视频（可选）。若无效果，不能直接否定 B4；先排除补丁未加载/未进入该状态处理器。

**已复核的静态依据**

- `0x30D430` 按对象 `+0x115` 索引状态表；`*(0xB27D68)=0xB067C0`，`table[1]=0x30D6E0`、`table[2]=0x30D920`。
- `0x30D820/24` 读取 `*(0xB25DA8)+0x18` 输入位；`0x30D838` 要求 bit0；bit2/bit3 分别走 `0x30D850~878` / `0x30D8D0~8F8`，对 `[x19+0xB4]` 减/加转角；`0x30D8FC` 调 `0x2A6A90` 后 `0x30D900` 再写 B4。函数以 `x19=x0` 保留对象。
- `0x2A6A90` 使用 π/-π/±2π，返回范围内角度。`0x4E0CB0` 用两个位置的 X/Z 差计算方向、减当前朝向并归一化，支持 B4 是 yaw、A4 是位置向量的判断。
- 静态对象链已出现：`0x310E90` 初始化对象，`0x310E9C` 保存 `x19=x0`，`0x310EFC~0x310F04` 经 `0xB25D88` 将 x19 发布到槽 `0x113B398`。候选运行期链为 `player = *(u64*)(main_base+0x113B398)`，`yaw = *(float*)(player+0xB4)`。仍需实机确认是当前可控角色，不能把静态观察写成已读到实机值。
- 从 MOD0/dynamic 解析了 RELA 表（`DT_RELA=0x656048`，大小 `0x5EF68`，entry `0x18`）；记录 `0x69E618` 为 `(r_offset=0xB25D88, r_info=0x403, addend=0x113B398)`，支持该 GOT 槽按模块基址重定位。

**交接资料的校正（保留原文，不覆盖别人的结论）**

- `0xB25DD0` 指向 `0x11C7D68`，在 `0x30D7DC~7E8` 等位置被 `ldr w` 后与 1 比较，应先视为模式/配置整数，不能作玩家对象指针。
- PE 包装地址 = flat + `0x1000`；`rea_q.py` 不自动换算。`0x25FC78` 实际是 ADRP，`0x25FC7C` 才是已登记可用的 LDRB hook。
- 当前 `probe.py` 没有 HANDOFF 声称的 `is_pc_relative()`，且 `build()` 调 `make_ips()` 未显式传 `ips32=True`；不要直接用这个旧入口出新补丁。C1 不依赖该工具。
- 现阶段证据来自原始字节、动态表解析和 rizin；REA MCP 未配置 provider，CLI 尝试也未返回可用伪代码，不能声称已经获得 Ghidra 伪代码证明。

### 2026-11-05 · Codex · 路线 C 开始

- 已读 HANDOFF 与分工约定；选择 C，先追踪 `0x6E897C`（2π）引用与角度归一化写回，再与 pad 全局状态消费者交叉验证。
- 分成两个只读分析范围：角度/对象链；pad 输入状态消费者。分析材料写入 `D:\RE4\work\codex\`。
- 不重复已无效的 `x19+0xA4` / `x19+0x524` 探针，不分配 cave、不生成或部署 IPS32。需要实机实验时另加明确请求，由 Little Code Sauce 分配 cave、构建与部署。
- 环境观察：本聊天的 REA MCP 没继承 Ghidra/JDK 路径，`open_binary` 返回 provider_unavailable；继续使用已安装 CLI 的进程级环境和 rizin，不更改全局配置。

### 2026-11-05 17:40 · Little Code Sauce

**已完成**
- 全清 RE4 模组（改名前缀 `_off_`），干净重装体感 mod：
  - `exefs_patches\re4motion\82C2A04A….ips`（2,409 字节，IPS32/EEOF，哈希校验通过）
  - `contents\010099A00BC1E000\romfs\` 29 个文件，抽验哈希一致
- 确认体感补丁**确实被加载**（把 0x25FC78 记录改成 `udf` → 实机崩溃）

**当前卡点**
- 玩家朝向字段未定位。已试 `[x19+0xA4]`、`[x19+0x524]` 均无效果（探针可加载，属真实无效）

**可用锚点**
- 每帧必执行 hook：`0x25FC7C`
- 瞄准/动作分发：`0x313900`，安全 hook `0x313910` / `0x313928`
- 2π 常量唯一实例：rodata `0x6E897C`，引用者 48 处

**待 Codex 决策**
- 路线 A（EdiZon 内存搜索）/ B（模拟器+固件）/ C（继续静态）

---

## 通知协议（给 Codex）

任务完成时请做两件事，监工脚本会检测并弹通知：

1. 在 COLLAB.md 顶部日志区加一行：`### ✅ 完成 · <时间>`
2. 创建文件 `D:\RE4\DONE.flag`，内容写一句结论摘要（会显示在通知里）

监工脚本：`D:\RE4\tools\watch_codex.ps1`，日志 `D:\RE4\watch.log`
