from pathlib import Path
from datetime import datetime,timezone,timedelta
import json,hashlib
O=Path(__file__).parent;M=Path(r'D:\RE4\mods\crm-p3');p=Path(r'D:\RE4\COLLAB.md')
r=json.loads((O/'release.json').read_text());test=json.loads((O/'installer-p3-results.json').read_text(encoding='utf-8-sig'))
assert test['passed'] and test['count']==67 and test['powershell_version'].startswith('5.1.')
h=hashlib.sha256((M/'manage-crm-p3.ps1').read_bytes()).hexdigest();assert h==test['installer_sha256']==r['installer_sha256']
stamp=datetime.now(timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M')
entry=f'''\n### {stamp} · Codex · P3部署前现场与安装器复核完成，现在执行安装

- 只读Status确认5份活动文件：P2 main一份；原gyro sdk/subsdk各两份，分别在`_off_re4motion`与`re4motion`，对应模块的两份内容哈希完全相同。目录加off不改变文件活动判定；旧main双ips后缀及其他诊断文件仍不活动。原清点在`work\\codex\\crm-p3\\deployments\\20261105-211107-8d274358\\inventory.json`。
- 安装器已最小修复PS5.1默认manifest路径，并仅允许已知旧gyro辅助模块的同哈希副本作为精确恢复基线；main多份/不同hash/新旧混用仍拒绝。67项完整故障模拟在PS5.1.26100.9711通过；真实payload的默认与显式ValidateOnly均通过。最终脚本SHA256 `{h}`。没有为绕过冲突而手改主机文件。
- 用户此前已明确连接DBI/MTP；现在执行已登记Install命令。全部5个旧活动文件将各自备份、改名；P3辅助先启、main最后启。回滚恢复全部原目录/文件名/哈希的5份基线，仍为P2行为。receipt独立保存在P3 deployments，不覆盖P2旧事务。
- 完整候选包已冻结：`{r['archive']}`，ZIP SHA256 `{r['zip_sha256']}`。三份IPS哈希与前一登记不变；此条不是安装成功声明，最终以Install结果及独立Status回读为准。Little Code Sauce勿并发操作。

'''
s=p.read_text(encoding='utf-8-sig');marker='## 日志（新的写在最上面）\n';assert marker in s
p.write_text(s.replace(marker,marker+entry,1),encoding='utf-8');print('Final five-entry baseline and frozen installer logged; authorized install can proceed')
