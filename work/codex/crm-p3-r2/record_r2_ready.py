from pathlib import Path
from datetime import datetime,timezone,timedelta
import json
O=Path(__file__).parent
now=datetime.now(timezone(timedelta(hours=8))).isoformat()
release=json.loads((O/'release.json').read_text(encoding='utf-8'))
plan=json.loads((O/'revision-plan.json').read_text(encoding='utf-8'))
plan.update(status='integrated candidate frozen; offline verified; waiting for DBI connection',updated_at=now,
 hardware='R1 remains installed; R2 not deployed; read-only device probe found no Switch MTP',
 uncertainties=['Real animation, ammunition updates, collision geometry and feel require hardware testing',
 'Native aim/reload clips retained; no new lower-body strafe/reverse animation'],release=release)
(O/'revision-plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
deployment=dict(status='planned, not executed',created_at=now,
 previous_transaction='573b200f42954232bafaad7cc2ce0053',
 previous_manifest_sha256='39a20e3e318f44558cfe70a99801e467aa20624aeadb0afd23896a940da1a6b7',
 previous_installer_sha256='df3f3ae1086855cf2187c653bab2bfe6d42b133628967295179cbde1bbe78f13',
 next_manifest_sha256=release['manifest_sha256'],next_installer_sha256=release['installer_sha256'],
 prerequisite='User fully exits RE4 and confirms DBI MTP connected',
 steps=['Validate frozen R2 payloads locally; independently read R1 Status and check all three module hashes',
 'Use frozen R1 installer Rollback with original receipt; verify exact five-entry P2/helper baseline',
 'Install R2 three modules in one transaction',
 'Independently run R2 Status; verify only three R2 files active with exact frozen hashes',
 'Snapshot manifest, installer, receipt and status; then ask for concentrated camera/aim/reload tests'],
 on_failure='Stop on any uncertain readback; do not launch game or layer a new install over unknown state; use recorded transaction recovery')
(O/'deployment-plan.json').write_text(json.dumps(deployment,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
progress=dict(id='RE4-CRM-P3R2',status='not deployed',updated_at=now,hardware_verified=False,
 tests={x:'not tested' for x in ['camera orbit/framing/hold','ordinary walk/run','gyro/right-stick aim',
 'eight-way moving aim/fire','moving reload and ammunition completion','terrain/menu/scene recovery','device rollback']})
(O/'hardware-test-progress.json').write_text(json.dumps(progress,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
entry=f'''### {now[:16].replace('T',' ')} · Codex · P3R2相机、移动瞄准与移动换弹整合冻结，等待一次DBI连接

- 按用户本轮要求完成：普通上下视角改为以躯干高度1050为枢轴的镜头位置轨道；默认水平深度2700，相对R1的3000缩短10%，默认眼位约2058.8（旧1815），俯视约20.49°。保留左右手动环绕/肩侧构图、平滑追随和上下松手保持；普通走跑保留P2。原本特别高的个别姿态表不保证继续抬高。
- 修复移动瞄准原门控仅接受camera11的遗漏，常规枪械cameraA/11均支持。左杆位移与右杆/体感瞄准分离；新增原换弹phase4/sub0..3移动，松开举枪仍仅在真实换弹状态内放行。换弹结束立即按原生后继状态重查；原动画、弹药逻辑和碰撞链未改写，未新增下半身动画，可能滑步。
- RX布局main1912/1968、SDK1696/1696、subSDK1820/1848；RW状态仍320B，无新增cave或扩张。三模块源/二进制独立审查一致，26组门控/清理/相机调用链通过。轨道39192例、真实相机组合626帧、P2输入7166/相机7182、原输入continuation162、aim dispatcher264970、gyro258+SDK68、原生aim core648调用通过。换弹独立525464门控/128原生转移/16完成边界/52QFPS，以及集成2359296对照/144原生换弹-输入-移动管线通过。明确不把离线仿真当成真实动画/地图/线程证明。
- 67安装故障模拟通过；正式R2三payload在PowerShell5.1默认/显式manifest预检通过。冻结R1→五份P2基线→R2安装→回滚完整假MTP链两种扩展名显示行为均通过，4次直接混装均提前拒绝、无真实设备访问。报告`work\\codex\\crm-p3-r2\\upgrade-r1-r2-results.json`。
- 正式包`mods\\crm-p3-r2`，manifest SHA256 `{release['manifest_sha256']}`；installer `{release['installer_sha256']}`。交付ZIP `{release['archive']}`，SHA256 `{release['zip_sha256']}`。包内源码/证据已冻结，offline_verified=true、hardware_verified=false，不重建覆盖。
- **当前主机仍R1事务573b200f42954232bafaad7cc2ce0053；本轮尚未部署。** 只读检查Switch MTP数量0。下一步让用户完全退出RE4后开DBI/MTP；同一次连接先独立确认R1活动文件，用其冻结安装器/receipt回滚并校验五份P2基线，然后R2 Install及独立Status，逐模块回读哈希。具体步骤`deployment-plan.json`。Little Code Sauce可按此接手；不得与root并发部署。
- 安装后集中测试相机取景/俯仰保持、右杆/体感+八向移动瞄准射击、移动换弹及弹药完成，再根据实际反馈优化。不再发分散探针版本。

'''
p=Path(r'D:\RE4\COLLAB.md');text=p.read_text(encoding='utf-8');marker='## 日志（新的写在最上面）\n'
assert text.count(marker)==1
p.write_text(text.replace(marker,marker+'\n'+entry,1),encoding='utf-8')
print(json.dumps({'status':plan['status'],'collab_updated':True,'at':now},ensure_ascii=False))
