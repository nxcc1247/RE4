"""Relink only the ordinary-camera right-stick entries on top of the installed P4R2-Fix."""
from pathlib import Path
import argparse
import importlib.util
import json
import sys
import tempfile

WORK=Path(__file__).resolve().parent
ROOT=WORK.parents[2]
PREV=WORK.parent/"crm-p4-r2-fix"
BUNDLE=ROOT/"mods/crm-p4-r2-fix"
FORMAL="aa1a89e05c74bfac3cb0c8893990442a0dc0846fc3c6996eb48d16aeab183eff"
FIX_MAIN="1498626e84eb3f76ae01479b74156747d73bf99a50dee127bc19e15d85e14a5d"
ID="RE4-CRM-P4R2-Fix2"
spec=importlib.util.spec_from_file_location("p4r2_base_build",PREV/"build_fix.py")
base=importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
check,sha,read,save=base.check,base.sha,base.read,base.save
P4=base.P4
SITES={
    0x655954:("4580f197","right_camera_vector"),
    0x1d3448:("278a0394","right_input_vector"),
    0x320448:("2756fe97","right_input_vector"),
}

def build(out):
    check(not sys.flags.optimize,"Enable assertions when assembling audited islands")
    check(not out.exists(),"Select an unused output directory")
    current=read(BUNDLE/"manifest.json")
    check(sha((BUNDLE/"manifest.json").read_bytes())==FORMAL and current["id"]=="RE4-CRM-P4R2-Fix","Wrong installed Fix")
    p4_islands=read(P4/"r4-islands.json")
    p4_ground=read(P4/"ground-islands.json")
    old_sites={c["offset"] for table in (p4_islands,p4_ground) for c in table["chunks"]}
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="right-source-",dir=out.parent) as scratch:
        temp=Path(scratch)
        prev=temp/"baseline"
        base.build(prev)
        # The published baseline stores the four IPS, not the temporary layout.
        # Rebuild and match all four before reserving the previous release's slots.
        check((prev/"manifest.json").read_bytes()==(BUNDLE/"manifest.json").read_bytes(),"Fix manifest has drifted")
        for m in current["modules"]:
            check(sha((prev/m["patch_file"]).read_bytes())==sha((BUNDLE/m["patch_file"]).read_bytes())==m["patch_sha256"],"Fix identity differs")
        old_sites.update(read(prev/"layout.json")["used_slots"])
        audit=(P4/"r4-islands-audit.json").read_bytes()
        p4_manifest=read(base.BASE/"manifest.json")
        check(sha(audit)==p4_manifest["r4_islands"]["audit_sha256"],"Padding audit differs")
        (temp/"r4-islands-audit.json").write_bytes(audit)
        save(temp/"ground-islands.json",{"chunks":[{"offset":i} for i in sorted(old_sites)]})
        name="right-physical.S"
        (temp/name).write_bytes((WORK/name).read_bytes())
        base.islands.O=temp
        code=base.islands.build([name],write=False)
    check(not old_sites.intersection(c["offset"] for c in code["chunks"]),"Overlapping helper slots")
    original=(ROOT/"game/main_102_flat.bin").read_bytes()
    check(sha(original)=="c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3","Wrong 1.0.2 image")
    main=next(m for m in current["modules"] if m["name"]=="main")
    old=(BUNDLE/main["patch_file"]).read_bytes()
    check(sha(old)==FIX_MAIN,"Wrong Fix main")
    image=base.apply(original,old)
    for chunk in code["chunks"]:
        pc,raw=chunk["offset"],bytes.fromhex(chunk["new_hex"])
        check(not any(image[pc:pc+len(raw)]),"Allocated slot is not empty")
        image[pc:pc+len(raw)]=raw
    route=read(WORK/"right-hooks.json")
    sites={int(k,16):v for k,v in route.items()}
    check(set(sites)==set(SITES),"Only the three ordinary call sites may change")
    for pc,label in sites.items():
        expected,old_label=SITES[pc]
        check(image[pc:pc+4].hex()==expected and base.branch(pc,p4_islands["symbols"][old_label],True).hex()==expected,
              f"Old caller has moved: {pc:#x}")
        image[pc:pc+4]=base.branch(pc,code["symbols"][label],True)
    hdr=bytes(256)
    patch,_=base.ips_patch.make_ips(hdr+original,hdr+image,ips32=True)
    check(base.apply(original,patch)==image,"Reapplying the IPS did not reproduce the build")
    stage=out.with_name(out.name+".building")
    stage.mkdir()
    rows=[]
    for m in current["modules"]:
        data=patch if m["name"]=="main" else (BUNDLE/m["patch_file"]).read_bytes()
        rows.append(dict(m,patch_size=len(data),patch_sha256=sha(data)))
        save(stage/m["patch_file"],data)
    save(stage/"manifest.json",dict(schema_version=1,id=ID,title_id=current["title_id"],base=current["id"],
                                    test_build=True,payload_verified=True,hardware_verified=False,modules=rows))
    save(stage/"layout.json",dict(symbols=code["symbols"],used_slots=[c["offset"] for c in code["chunks"]],
         ordinary_hooks=route,source_sha256=code["source_files"],baseline_manifest_sha256=FORMAL))
    stage.rename(out)
    print(ID,rows[0]["patch_sha256"],len(code["chunks"]),"new slots")

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output",type=Path)
    build(cli.parse_args().output.resolve())

