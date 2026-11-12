from pathlib import Path
from datetime import datetime,timezone,timedelta
import json,hashlib,shutil
O=Path(__file__).parent;M=Path(r'D:\RE4\mods\crm-p3');p=Path(r'D:\RE4\COLLAB.md')
receipt=Path((O/'deployments/latest-receipt.txt').read_text().strip());r=json.loads(receipt.read_text(encoding='utf-8-sig'))
m=json.loads((M/'manifest.json').read_text());status=json.loads((receipt.parent/'post-install-status.json').read_text(encoding='utf-8-sig'))
assert r['State']=='installed-and-readback-verified' and len(r['Baseline'])==5
active=[x for x in status if x['Active']];assert len(active)==3
for x in m['modules']:
    matches=[i for i in active if i['Module']==x['name'] and i['SHA256']==x['patch_sha256'] and i['ActualName']==x['patch_file'] and i['Folder']=='RE4-CRM-P3']
    assert len(matches)==1,x['name']
shutil.copyfile(M/'manifest.json',receipt.parent/'frozen-manifest.json')
shutil.copyfile(M/'manage-crm-p3.ps1',receipt.parent/'frozen-manage-crm-p3.ps1')
progress={'patch_id':'RE4-CRM-P3','receipt':str(receipt),'transaction_id':r['Id'],'hardware_verified':False,
  'deployed_modules':[{k:x[k] for k in ('name','patch_sha256')} for x in m['modules']],
  'steps':[{'id':i+1,'name':n,'status':'pending'} for i,n in enumerate(['普通P2走跑及追踪相机','右杆和体感站定瞄准/射击','八向移动瞄准/射击','举枪解除与相机朝向过渡','墙角坡道台阶碰撞','换弹/菜单/互动/受击过场恢复','读档及回滚验证'])]}
(receipt.parent/'hardware-test-progress.json').write_text(json.dumps(progress,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
stamp=datetime.now(timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M')
entry=f'''\n### {stamp} · Codex · P3三模块安装及独立回读完成，开始逐项实机测试

- Install返回`All modules installed and sole-active readback verified`，事务`{r['Id']}`，receipt `{receipt}`，InstalledAt `{r['InstalledAt']}`。随后独立Status回读确认main/sdk/subsdk0各仅一份P3活动，全部与冻结manifest哈希一致。结果`post-install-status.json`及原manifest/安装器快照已存同事务目录。
- 原P2 main与旧gyro的4份辅助副本均已按原目录备份并改成无效名字；C1/C2/P1/旧gyro main继续停用。未删文件、未覆盖已有补丁、未修改存档/romfs。回滚将按同事务恢复5份原活动文件（P2+原辅助副本），不能直接另开旧体感main混用。
- 三IPS仍为已登记main2775B / sdk1707B / subsdk2062B；安装器SHA256 `{m['installer_sha256']}`。**这里只确认部署/回读，P3实机功能尚待用户反馈，hardware_verified仍false。**
- 已建立`hardware-test-progress.json`，现在只发第1项：退出DBI、完全关闭旧RE4后重启，空地不举枪检查八向走跑/停止、右杆相机，以及略高略远视角是否稳定。得到结果后再测站定体感及移动射击，不再逐项重装探针。Little Code Sauce保持现场勿并发改动。

'''
s=p.read_text(encoding='utf-8-sig');marker='## 日志（新的写在最上面）\n';p.write_text(s.replace(marker,marker+entry,1),encoding='utf-8')
release=json.loads((O/'release.json').read_text());release.update(status='installed; all three module readbacks verified; hardware checks pending',receipt=str(receipt),transaction_id=r['Id'])
(O/'release.json').write_text(json.dumps(release,indent=2)+'\n')
delivery=Path(r'C:\Users\Administrator\Documents\Codex\2026-11-05\new-chat\outputs')
(delivery/'RE4-CRM-P3-STATUS.txt').write_text('CRM-P3已部署，三个模块回读校验通过；游戏内功能尚待逐项实测。\n'+json.dumps(release,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
print(json.dumps({'installed':True,'transaction_id':r['Id'],'receipt':str(receipt),'active_modules':[x['Module'] for x in active],'next_test':1},indent=2))
