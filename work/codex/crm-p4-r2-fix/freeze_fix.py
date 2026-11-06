"""Freeze a verified Fix build and derive the DBI transaction from the installed test manager."""
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import argparse
import hashlib
import json
import re

W=Path(__file__).resolve().parent
ROOT=W.parents[2]
OLD=W.parent/"crm-p4-r2-test"
OLD_ID="RE4-CRM-P4R2-Test"
NEW_ID="RE4-CRM-P4R2-Fix"
TARGET=ROOT/"mods/crm-p4-r2-fix"
TEST_MANIFEST="0aa90e0035516bd03e4d79f4d9e96b2f60ba0b645f76c8080beb9af92bbdc1ba"
TEST_RECEIPT="dadf4580c673d8e0f6285007403f192d98a33b728a7bfa1646ac17a4e51abb6e"
def sha(data):
    return hashlib.sha256(data).hexdigest()
def check(ok,message):
    if not ok:raise ValueError(message)
def write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():check(path.read_bytes()==data,"Existing release differs: "+path.name)
    else:
        with path.open("xb") as f:f.write(data)
def freeze(candidate):
    src_manifest=(candidate/"manifest.json").read_bytes()
    verified=json.loads(src_manifest)
    check(verified["id"]==NEW_ID and len(verified["modules"])==4,"Not a complete Fix candidate")
    acceptance=json.loads((W/"acceptance.json").read_bytes())
    check(acceptance["passed"] and acceptance["manifest_sha256"]==sha(src_manifest),"Acceptance does not match candidate")
    src_old=(ROOT/"mods/crm-p4-r2-test/manifest.json").read_bytes()
    check(sha(src_old)==TEST_MANIFEST,"Unexpected installed test manifest")
    trans=OLD/"deployments/20261107-011925-b81678b4/receipt.json"
    check(sha(trans.read_bytes())==TEST_RECEIPT,"Unexpected installed test receipt")
    test=json.loads(src_old)
    original=(OLD/"manage-test.ps1").read_bytes()
    check(sha(original)=="2cc03f7d38b15f5c4de21df4895ebe8cb1926fbdb517331018f83d7877651875","Wrong manager template")
    mgr=original.decode("utf-8-sig").replace("\r\n","\n")
    mgr=mgr.replace("Is-P4R1Entry","Is-PreviousEntry").replace("Assert-P4R1Set","Assert-PreviousSet")
    mgr=mgr.replace("crm-p4-r2-test\\deployments","crm-p4-r2-fix\\deployments")
    mgr=mgr.replace("P4R2-Test","P4R2-Fix").replace("P4R1","P4R2-Test").replace("CRM4R2T","CRM4R2F")
    mgr=mgr.replace(TEST_MANIFEST,sha(src_manifest)).replace("27af7e2df53347ce03b3d8d17611779e6ca3382c80990795fe94e488acf872b5",TEST_RECEIPT)
    rows=["$previousFiles=@{"]
    for m in test["modules"]:
        rows.append("    '%(name)s'=[pscustomobject]@{File='%(patch_file)s';SHA256='%(patch_sha256)s';Bytes=%(patch_size)d}"%m)
    rows.append("}")
    mgr,count=re.subn(r"(?ms)^\$previousFiles=@\{.*?^\}","\n".join(rows),mgr)
    check(count==1,"Missing baseline table")
    mgr=mgr.replace("\n","\r\n").encode("utf-8-sig")
    old_operator=OLD/"deploy-test.ps1"
    check(sha(old_operator.read_bytes())=="ec095fb1e677d54dbb775b183e64bf98e63f7f5d6933229dcc6cf266fe1b966b","Different installed operator")
    operator=old_operator.read_text(encoding="utf-8-sig")
    # Keep the same P4R1-tested single final inventory and rollback receipts with this exact pair.
    operator=operator.replace("crm-p4-r2-test","crm-p4-r2-fix").replace("crm-p4-r1","crm-p4-r2-test")
    operator=operator.replace("P4R2-Test","P4R2-Fix").replace("P4R1","P4R2-Test")
    operator=operator.replace("manage-test.ps1","manage-fix.ps1").replace("payload-verification.json","release.json")
    operator=operator.replace("20261107-000344-ac187cd3","20261107-011925-b81678b4").replace("a39a1e639e8a4b758772e20e36fa2c0d","5bb255ba12ab4846bf117001c2958167")
    operator=operator.replace(TEST_MANIFEST,sha(src_manifest)).replace("5179cb63de947adbf4988f2dec6a9145789bd95729d71088f164e4690250af4f",TEST_MANIFEST)
    operator=operator.replace("27af7e2df53347ce03b3d8d17611779e6ca3382c80990795fe94e488acf872b5",TEST_RECEIPT)
    contents={}
    for m in verified["modules"]:
        data=(candidate/m["patch_file"]).read_bytes()
        check(sha(data)==m["patch_sha256"] and len(data)==m["patch_size"],m["name"])
        contents[m["patch_file"]]=data
    for leaf,data in contents.items():
        write(TARGET/leaf,data)
    write(TARGET/"manifest.json",src_manifest)
    write(W/"manage-fix.ps1",mgr)
    operator_data=operator.encode()
    write(W/"deploy-fix.ps1",operator_data)
    from io import BytesIO
    dest=BytesIO()
    with ZipFile(dest,"w",compression=ZIP_DEFLATED) as z:
        for leaf,data in sorted(contents.items()):
            info=ZipInfo(f"atmosphere/exefs_patches/{NEW_ID}/{leaf}",(2026,11,7,0,0,0))
            info.external_attr=0o100644<<16
            z.writestr(info,data,compress_type=ZIP_DEFLATED,compresslevel=9)
    sd=ROOT/"outputs/RE4-CRM-P4R2-Fix-SD.zip"
    write(sd,dest.getvalue())
    release=dict(id=NEW_ID,baseline=OLD_ID,baseline_receipt_sha256=TEST_RECEIPT,
                 manifest_sha256=sha(src_manifest),manager_sha256=sha(mgr),operator_sha256=sha(operator_data),
                 sd_zip=sd.relative_to(ROOT).as_posix(),sd_sha256=sha(dest.getvalue()),
                 acceptance_sha256=sha((W/"acceptance.json").read_bytes()))
    write(W/"release.json",(json.dumps(release,indent=2)+"\n").encode())
    print(json.dumps(release))
if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate",type=Path)
    freeze(parser.parse_args().candidate.resolve())
