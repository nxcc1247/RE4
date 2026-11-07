from pathlib import Path
from datetime import datetime,timezone,timedelta
import hashlib,json,shutil
O=Path(__file__).parent;OLD=O.parent/'crm-p3'
names=['asm_util.py','shared-main.S','camera-p3.S','bridges-main.S','gyro-main.S','gyro-sdk.S','input-sdk.S','aim-subsdk.S','moving-aim.S',
       'build_layout.py','build_patch.py','gyro-modules.json','gyro-storage-audit.txt','gyro-storage-scan.json','test_p2_preservation.py',
       'aim-dispatch-test.py','aim-movement-test.py','aim-anchor-test.py','gyro-sdk-test.py','gyro-main-test.py','camera-p3-local-check.py',
       'test_installer_p3.ps1','manage-crm-p3.ps1','test_input_continuation.py']
copied={}
for name in names:
    src=OLD/name;dst=O/name
    if not dst.exists():shutil.copyfile(src,dst)
    copied[name]=hashlib.sha256(src.read_bytes()).hexdigest()
(O/'baseline-source.json').write_text(json.dumps({'source':'frozen CRM-P3','files':copied},indent=2)+'\n')
receipt=Path((OLD/'deployments/latest-receipt.txt').read_text().strip())
progress_path=receipt.parent/'hardware-test-progress.json'
progress=json.loads(progress_path.read_text(encoding='utf-8-sig'))
step=progress['steps'][0]
step.update(status='controls_passed_camera_revision_requested',user_feedback='控制正常，但视角需要调整',
    controls='passed_user_report',camera='revision_requested',requested_changes=[
      '跑动默认取景看见Leon鞋子','右摇杆上下连续抬头低头，松手保持、不自动回正','更宽松平滑的追随式视角，参考生化危机4重制版的感觉'])
progress['hardware_verified']=False
progress_path.write_text(json.dumps(progress,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
now=datetime.now(timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M')
entry=f'''\n### {now} · Codex · P3普通控制获反馈通过，按用户要求修订全身取景/上下自由视角/追随缓冲

- 第1项用户回复“控制正常，但视角需要调整”。只记录普通八向走跑/停止及右杆控制通过；视角满意度未通过，体感/移动射击及其余实机项仍未测，不宣称本轮全部完成。原事务hardware-test-progress已分别记录。
- 用户具体要求：跑动时看到Leon鞋子；上下视角改为右杆持续控制、松手保持，不自动回正（已明确选择）；进一步要求“视角跟随太紧，修改成追随式视角，可以参考生化危机4重制版”。本轮按全身默认取景+俯仰保持+平滑位置追随整合，保留已有相机相对移动与手动水平视角。
- 新工作目录`work\\codex\\crm-p3-r1`，不改已安装P3的冻结源码/包/receipt。参考重制版为体验目标，不宣称取得其内部相机参数。调节仍放在原18990碰撞前，瞄准镜头另门控保留；新增状态/空间先审计再定布局。
- 当前主机仍为已回读P3，未部署R1，也未要求用户连接DBI。待修订版整合与回归完成后登记完整安装/回滚计划，再一次部署复测相机。其余P3功能测试目标继续保留。

'''
p=Path(r'D:\RE4\COLLAB.md');s=p.read_text(encoding='utf-8-sig');marker='## 日志（新的写在最上面）\n'
if 'P3普通控制获反馈通过，按用户要求修订全身取景/上下自由视角/追随缓冲' not in s:
    p.write_text(s.replace(marker,marker+entry,1),encoding='utf-8')
print('R1 baseline copied; P3 controls feedback and camera requirements recorded; no device changes')
