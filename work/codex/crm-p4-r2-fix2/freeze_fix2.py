"""Freeze the accepted Fix2 against the independently read back, installed Fix."""
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import argparse
import hashlib
import io
import json
import os
import re
import uuid

HERE = Path(__file__).resolve().parent
OLD_ID = "RE4-CRM-P4R2-Fix"
NEW_ID = "RE4-CRM-P4R2-Fix2"
TITLE = "010099A00BC1E000"
OLD_MANIFEST = "aa1a89e05c74bfac3cb0c8893990442a0dc0846fc3c6996eb48d16aeab183eff"
OLD_MANAGER = "2f08714c919df00025388b3b90af0efce81d60f5743811a442df07729f953beb"
OLD_RECEIPT = "82712d007af1ff8b5ae1f3b731baf0ac98c4ef780d14a3be1c7419ef96bec50a"
OLD_POST = "c67d5461ab15fcc1c13484f0c61aa667d19b04e408c4d7438935e5e9b9940c87"
OLD_TX = "00de117714fb4ec494959b1c8e4ff9ca"
OLD_RUN = "20261107-015348-73162666"
MODULES = ("main", "sdk", "subsdk0", "rtld")
ZIP_NAME = "RE4-CRM-P4R2-Fix2-SD.zip"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def unpack(data):
    return json.loads(data.decode("utf-8-sig"))

def checked(path, expected):
    data=path.read_bytes()
    require(sha(data)==expected,"Changed input: "+str(path))
    return data

def ips32(data):
    require(data[:5]==b"IPS32" and data[-4:]==b"EEOF","Invalid IPS32 boundary")
    position=5;end=len(data)-4;ranges=[]
    while position<end:
        require(position+6<=end,"Truncated IPS32 header")
        off=int.from_bytes(data[position:position+4],"big")
        length=int.from_bytes(data[position+4:position+6],"big")
        position+=6
        if not length:
            require(position+3<=end,"Truncated RLE")
            length=int.from_bytes(data[position:position+2],"big")
            position+=3
        else:
            require(position+length<=end,"Truncated IPS32 bytes")
            position+=length
        require(off>=0x100 and length>0 and off+length<=2**32,"Invalid IPS32 interval")
        ranges.append((off,off+length))
    ranges.sort()
    require(ranges and all(a[1]<=b[0] for a,b in zip(ranges,ranges[1:])),"Overlapping IPS32")
    require(position==end,"Invalid final IPS32 boundary")

def rows(manifest):
    found={m["name"]:m for m in manifest["modules"]}
    require(len(manifest["modules"])==4 and set(found)==set(MODULES),"Four unique modules required")
    for row in found.values():
        leaf=row["patch_file"]
        require(re.fullmatch(r"(?:[0-9A-F]{2}){1,32}\.ips",leaf) is not None and
                row["module_id"]==leaf[:-4].ljust(64,"0"),"Invalid module name or leaf")
    return found

def source(root):
    src=root/"mods/crm-p4-r2-fix";work=root/"work/codex/crm-p4-r2-fix"
    data=checked(src/"manifest.json",OLD_MANIFEST);old=unpack(data)
    require(old["id"]==OLD_ID and old["title_id"]==TITLE,"Wrong Fix release")
    receipt=work/"deployments"/OLD_RUN/"receipt.json"
    current=(work/"deployments/latest-receipt.txt").read_text(encoding="utf-8-sig").strip()
    require(Path(current).resolve()==receipt.resolve(),"Source Fix receipt is no longer latest")
    record=unpack(checked(receipt,OLD_RECEIPT))
    post=unpack(checked(receipt.with_name("post-install-status.json"),OLD_POST))
    require(record["Id"]==OLD_TX and record["Bundle"]==OLD_ID and record["State"]=="installed-and-readback-verified" and
            record["ManifestSHA256"]==OLD_MANIFEST,"Installed source Fix does not match")
    source_rows=rows(old)
    require(len(record["Modules"])==len(post)==4,"Four source receipt entries required")
    for key,m in source_rows.items():
        correct=lambda e,field,nfield:e[field]==key and e[nfield]==m["patch_file"] and e["SHA256"]==m["patch_sha256"] and e["Bytes"]==m["patch_size"]
        require(len([z for z in record["Modules"] if correct(z,"Name","File") and z["ModuleId"]==m["module_id"] and z["Activated"]])==1,key)
        require(len([z for z in post if correct(z,"Module","ActualName") and z["Active"] and z["Folder"]==OLD_ID])==1,key)
        blob=checked(src/m["patch_file"],m["patch_sha256"]);require(len(blob)==m["patch_size"],key)
    manager=checked(work/"manage-fix.ps1",OLD_MANAGER).decode("utf-8-sig").replace("\r\n","\n")
    return source_rows,manager

def candidate_files(candidate,acceptance,old,model_only):
    manifest_data=(candidate/"manifest.json").read_bytes();new=unpack(manifest_data)
    require(new["id"]==NEW_ID and new["title_id"]==TITLE and new["schema_version"]==1 and
            new["test_build"] is True and new["payload_verified"] is True and bool(new.get("test_fixture_only"))==model_only,"Wrong candidate identity/flags")
    new_rows=rows(new);payload={}
    for n,m in new_rows.items():
        require(m["module_id"]==old[n]["module_id"] and m["patch_file"]==old[n]["patch_file"],"Wrong target: "+n)
        data=checked(candidate/m["patch_file"],m["patch_sha256"])
        require(len(data)==m["patch_size"],"Unexpected candidate length: "+n)
        ips32(data);payload[m["patch_file"]]=data
    require(new_rows["main"]["patch_sha256"]!=old["main"]["patch_sha256"],"Fix2 must include the right-stick revision")
    acc=acceptance.read_bytes();test=unpack(acc)
    require(test["passed"] is True and test["manifest_sha256"]==sha(manifest_data),"Acceptance differs")
    require(test["modules"]=={n:m["patch_sha256"] for n,m in new_rows.items()},"Acceptance does not bind all four unique IPS")
    return manifest_data,payload,acc

def once(s,old,new):
    require(s.count(old)==1,"Manager boundary changed: "+old)
    return s.replace(old,new)

def render_manager(original,old,target_sha):
    # Source is an exact SHA-pinned, previously deployed manager. Preserve the
    # shared mutex, ordering, collision handling and fast final inventory.
    s=original.replace("crm-p4-r2-fix\\deployments","crm-p4-r2-fix2\\deployments")
    s=s.replace("P4R2-Fix","P4R2-Fix2").replace("P4R2-Test","P4R2-Fix").replace("CRM4R2F","CRM4R2F2")
    s=once(s,OLD_MANIFEST,target_sha)
    s=once(s,"dadf4580c673d8e0f6285007403f192d98a33b728a7bfa1646ac17a4e51abb6e",OLD_RECEIPT)
    table=["$previousFiles=@{"]
    for n in MODULES:
        m=old[n]
        table.append("    '%(name)s'=[pscustomobject]@{File='%(patch_file)s';SHA256='%(patch_sha256)s';Bytes=%(patch_size)d}" % m)
    table.append("}")
    s,count=re.subn(r"(?ms)^\$previousFiles=@\{.*?^\}","\n".join(table),s);require(count==1,"Baseline table changed")
    # Re-use the existing rollback verification pass, saving its results
    # without another readback or a separate MTP connection.
    s=once(s,"    Assert-BaselineSet @(Inventory | Where-Object {$_.Active})",
           "    $restored=@(Inventory | Where-Object {$_.Active})\n    Assert-BaselineSet $restored\n"
           "    Write-Atomic (Join-Path (Split-Path -Parent $script:receiptPath) 'post-rollback-status.json') (ConvertTo-Json -InputObject $restored -Depth 6)")
    s=once(s,"$advertised=try {[long]$Item.Size} catch {0}",
           "$advertised=try {$sz=$Item.ExtendedProperty('System.Size'); if ($null -ne $sz -and [string]$sz -ne '') {[long]$sz} else {[long]$Item.Size}} catch {try {[long]$Item.Size} catch {0}}")
    return s.replace("\n","\r\n").encode("utf-8-sig")

def archive(payload):
    mem=io.BytesIO()
    with ZipFile(mem,"w") as z:
        for leaf,data in sorted(payload.items()):
            info=ZipInfo(f"atmosphere/exefs_patches/{NEW_ID}/{leaf}",(2026,11,7,0,0,0))
            info.create_system=3;info.external_attr=0o100644<<16
            z.writestr(info,data,compress_type=ZIP_DEFLATED,compresslevel=9)
    raw=mem.getvalue()
    with ZipFile(io.BytesIO(raw)) as z:
        names={f"atmosphere/exefs_patches/{NEW_ID}/{x}":v for x,v in payload.items()}
        require(len(z.namelist())==4 and set(z.namelist())==set(names) and z.testzip() is None,"Invalid SD ZIP")
        for n,v in names.items():require(z.read(n)==v,n)
    return raw

def publish_all(files):
    # Complete conflict preflight before writing any deliverable, and publish
    # release.json last. An interrupted run can be repeated without replacing files.
    for p,data in files.items():
        require(not p.exists() or (p.is_file() and p.read_bytes()==data),"Existing file belongs to a different release: "+str(p))
    for p,data in files.items():
        if p.exists():continue
        p.parent.mkdir(parents=True,exist_ok=True)
        t=p.with_name(p.name+"."+uuid.uuid4().hex+".tmp")
        try:
            with t.open("xb") as f:f.write(data)
            t.rename(p)
        finally:t.unlink(missing_ok=True)

def freeze(candidate,acceptance,project,output,*,model_only=False):
    old,template=source(project)
    manifest,payload,acc=candidate_files(candidate,acceptance,old,model_only)
    mgr=render_manager(template,old,sha(manifest))
    if model_only:
        text=mgr.decode("utf-8-sig");anchor="$managerMutex=[Threading.Mutex]"
        fence="if ((Get-Command New-Object).CommandType -ne 'Function' -or -not ('MtpP3Fixture' -as [type])) {throw 'Simulation-only manager: physical transport prohibited'}\r\n"
        mgr=once(text,anchor,fence+anchor).encode("utf-8-sig")
    sd=archive(payload)
    text=(HERE/"deploy-fix2.template.ps1").read_text(encoding="utf-8-sig")
    for k,v in dict(SOURCE_RECEIPT=OLD_RECEIPT,SOURCE_POST=OLD_POST,SOURCE_MANIFEST=OLD_MANIFEST,
                    MANIFEST=sha(manifest),MANAGER=sha(mgr),ACCEPTANCE=sha(acc),ZIP=sha(sd)).items():
        token="@@"+k+"@@";require(token in text,token);text=text.replace(token,v)
    require("@@" not in text,"Unknown operator substitution")
    operator=text.replace("\n","\r\n").encode("utf-8-sig")
    dst=output/"mods/crm-p4-r2-fix2";work=output/"work/codex/crm-p4-r2-fix2"
    release=dict(id=NEW_ID,baseline=OLD_ID,baseline_transaction=OLD_TX,baseline_manifest_sha256=OLD_MANIFEST,
                 baseline_receipt_sha256=OLD_RECEIPT,baseline_final_readback_sha256=OLD_POST,
                 manifest_sha256=sha(manifest),manager_sha256=sha(mgr),operator_sha256=sha(operator),
                 acceptance_sha256=sha(acc),sd_zip="outputs/"+ZIP_NAME,sd_sha256=sha(sd))
    files={dst/"manifest.json":manifest,**{dst/k:v for k,v in payload.items()},
           work/"manage-fix2.ps1":mgr,work/"deploy-fix2.ps1":operator,work/"acceptance.json":acc,
           output/"outputs"/ZIP_NAME:sd,work/"release.json":(json.dumps(release,indent=2)+"\n").encode()}
    publish_all(files)
    return release

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("candidate",type=Path);p.add_argument("--acceptance",type=Path,required=True)
    p.add_argument("--project-root",type=Path,default=Path("D:/RE4"));p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    print(json.dumps(freeze(args.candidate.resolve(),args.acceptance.resolve(),args.project_root.resolve(),args.output.resolve()),indent=2))

