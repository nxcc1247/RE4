"""Independently replay both real IPS sets; permit only audited new slots and three ordinary camera calls."""
import hashlib
import json
import sys
from pathlib import Path

WORK=Path(__file__).resolve().parent
ROOT=WORK.parents[2]
sys.path[:0]=[str(ROOT/"work/codex/pydeps"),str(ROOT/"work/codex/crm-p4-r2-test")]
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
from prepare_external import patched

def require(test, message):
    if not test:
        raise ValueError(message)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def read(path):
    return json.loads(path.read_bytes())

def check(candidate):
    fix=ROOT/"mods/crm-p4-r2-fix"
    p4=ROOT/"work/codex/crm-p4-r1"
    baseline=read(fix/"manifest.json")
    previous={m["name"]:m for m in baseline["modules"]}
    require(digest((fix/"manifest.json").read_bytes())=="aa1a89e05c74bfac3cb0c8893990442a0dc0846fc3c6996eb48d16aeab183eff","Wrong base")
    manifest=read(candidate/"manifest.json")
    require(manifest["base"]==baseline["id"] and manifest["title_id"]==baseline["title_id"] and
            manifest["id"]=="RE4-CRM-P4R2-Fix2" and len(manifest["modules"])==4,"Candidate identity")
    layout=read(candidate/"layout.json")
    sites={int(k,16) for k in layout["ordinary_hooks"]}
    require(sites=={0x655954,0x1d3448,0x320448},"Unintended hook")
    main=previous["main"]["patch_file"]
    original=(ROOT/"game/main_102_flat.bin").read_bytes()
    require(digest(original)=="c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3","Wrong native main")
    base_image=patched(original,(fix/main).read_bytes())
    new_image=patched(original,(candidate/main).read_bytes())
    expected=bytearray(base_image)
    slots=layout["used_slots"]
    alloc=read(p4/"r4-islands-audit.json")
    require(len(slots)==len(set(slots)) and set(slots)<=set(alloc["eligible_offsets"]),"Unverified slot")
    for pc in slots:
        require(pc%16==4 and not any(original[pc:pc+12]) and not any(base_image[pc:pc+12]),"Occupied slot")
        expected[pc:pc+12]=new_image[pc:pc+12]
    decoder=Cs(CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN)
    decoder.detail=True
    for pc in sites:
        instructions=list(decoder.disasm(bytes(new_image[pc:pc+4]),pc))
        require(len(instructions)==1 and instructions[0].mnemonic=="bl","Wrong redirect instruction")
        label=layout["ordinary_hooks"][hex(pc)]
        require(instructions[0].operands[-1].imm==layout["symbols"][label],"Redirect target mismatch")
        expected[pc:pc+4]=new_image[pc:pc+4]
    require(expected==new_image,"Changes in main outside the three calls and new code")
    hashes={}
    for m in manifest["modules"]:
        prev=previous[m["name"]]
        require(prev["patch_file"]==m["patch_file"] and prev["module_id"]==m["module_id"],"Wrong module identity")
        data=(candidate/m["patch_file"]).read_bytes()
        require(digest(data)==m["patch_sha256"] and len(data)==m["patch_size"],"Payload differs")
        if m["name"]!="main":require(data==(fix/m["patch_file"]).read_bytes(),"Helper changed")
        hashes[m["name"]]=digest(data)
    require(set(hashes)==set(previous),"Missing module")
    return {"passed":True,"modules":hashes,"manifest_sha256":digest((candidate/"manifest.json").read_bytes()),
            "redirected_calls":sorted(hex(pc) for pc in sites),"audit_slots":len(slots)}

if __name__=="__main__":
    import argparse
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("candidate",type=Path)
    cli.add_argument("--output",type=Path)
    args=cli.parse_args()
    result=check(args.candidate)
    if args.output:
        args.output.write_bytes((json.dumps(result,indent=2)+"\n").encode())
    print(json.dumps(result))

