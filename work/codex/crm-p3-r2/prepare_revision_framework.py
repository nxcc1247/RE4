from pathlib import Path
import json
O=Path(__file__).parent;OLD=O.parent/'crm-p3'
# Work only in the revision checkout. Installed P3 manifest/receipt remain frozen.
script=(OLD/'manage-crm-p3.ps1').read_text(encoding='utf-8-sig')
script=script.replace('RE4-CRM-P3','RE4-CRM-P3R1').replace("'CRM-P3'","'CRM-P3R1'").replace('_CRM3_','_CRM3R1_')
script=script.replace('crm-p3\\deployments','crm-p3-r1\\deployments')
(O/'manage-crm-p3.ps1').write_text(script,encoding='utf-8-sig')
t=(OLD/'test_installer_p3.ps1').read_text(encoding='utf-8-sig')
t=t.replace('RE4-CRM-P3','RE4-CRM-P3R1').replace("'CRM-P3'","'CRM-P3R1'").replace('_CRM3_','_CRM3R1_')
(O/'test_installer_p3.ps1').write_text(t,encoding='utf-8-sig')
b=(OLD/'build_patch.py').read_text()
b=b.replace("OUT=P/'mods/crm-p3'","OUT=P/'mods/crm-p3-r1'")
b=b.replace("O/'gyro-sdk-flat.bin'","O.parent/'crm-p3/gyro-sdk-flat.bin'").replace("O/'gyro-subsdk0-flat.bin'","O.parent/'crm-p3/gyro-subsdk0-flat.bin'")
b=b.replace("'RE4-CRM-P3'","'RE4-CRM-P3R1'")
b=b.replace("'bytes':192","'bytes':320").replace("'end_exclusive':'0xb2c800'","'end_exclusive':'0xb2c880'")
(O/'build_patch.py').write_text(b)
plan={'id':'RE4-CRM-P3R1','status':'in development, not deployed','previous_transaction':'d924cfe983274f51997b9c79ef7ce03a',
    'requirements':['full-body neutral running frame including shoes','right-stick vertical movement accumulates and stays after release','bounded pre-collision position following'],
    'new_state':{'pitch':'0xb2c800..0xb2c818','follow':'0xb2c820..0xb2c860','audit':'camera-state-scan.json'},
    'upgrade':'Same DBI connection: frozen P3 Rollback/readback -> R1 Install/readback. Failure leaves or restores validated P2 baseline.',
    'preserve':['frozen P3 code/package/receipt','P2 ordinary movement','P3 gyro/moving-aim implementation; hardware tests still pending'],
    'reference':{'official_gameplay':'https://blog.playstation.com/2023/02/23/resident-evil-4-trailer-debuts-new-action-gameplay-announces-mercenaries-mode-demo/',
                 'scope':'Remake is a feel reference; internal damping constants are not provided by this primary source'}}
(O/'revision-plan.json').write_text(json.dumps(plan,indent=2)+'\n')
print('Prepared isolated R1 installer/build framework; no device mutation')
