"""Build a guarded P4R2 fix from indexed P4R1 sources and the reviewed Test payload."""
import argparse
import hashlib
import json
import struct
import sys
import tempfile
from pathlib import Path

WORK = Path(__file__).resolve().parent
ROOT = WORK.parents[2]
P4 = ROOT / "work/codex/crm-p4-r1"
TEST = ROOT / "mods/crm-p4-r2-test"
BASE = ROOT / "mods/crm-p4-r1"
NAME = "RE4-CRM-P4-DS2"
sys.path[:0] = [str(P4), str(ROOT / "work/codex/pydeps"), str(ROOT / "tools")]
import build_r4_islands as islands
import ips_patch

def check(ok, message):
    if not ok:
        raise ValueError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def read(path):
    return json.loads(path.read_bytes().decode("utf-8-sig"))

def save(path, data):
    if isinstance(data, dict):
        data=(json.dumps(data, indent=2)+"\n").encode()
    path.write_bytes(data)

def apply(flat, data):
    kind, records = ips_patch.parse_ips(data)
    check(kind=="IPS32","Wrong patch type")
    result=bytearray(flat)
    for off,value in records:
        pos=off-0x100
        check(0<=pos<pos+len(value)<=len(result),"Bad record")
        result[pos:pos+len(value)]=value
    return result

def branch(src,dst,link=False):
    delta=dst-src
    check(delta%4==0 and -(1<<27)<=delta<(1<<27),"Branch out of range")
    return struct.pack("<I",(0x94000000 if link else 0x14000000)|((delta//4)&0x3ffffff))

def build(out):
    check(not sys.flags.optimize and not out.exists(),"Select a fresh destination and enable asserts")
    base=read(BASE/"manifest.json")
    ext=read(TEST/"manifest.json")
    check(sha((BASE/"manifest.json").read_bytes())=="5179cb63de947adbf4988f2dec6a9145789bd95729d71088f164e4690250af4f","P4R1 changed")
    check(sha((TEST/"manifest.json").read_bytes())=="0aa90e0035516bd03e4d79f4d9e96b2f60ba0b645f76c8080beb9af92bbdc1ba","P4R2-Test changed")
    original=(ROOT/"game/main_102_flat.bin").read_bytes()
    main=next(m for m in base["modules"] if m["name"]=="main")
    check(sha(original)==main["source_flat_sha256"],"Wrong main image")
    audit=(P4/"r4-islands-audit.json").read_bytes()
    check(sha(audit)==base["r4_islands"]["audit_sha256"],"Wrong padding audit")
    old_r4=read(P4/"r4-islands.json")
    old_ground=read(P4/"ground-islands.json")
    old_sites={c["offset"] for old in (old_ground,old_r4) for c in old["chunks"]}
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="r2-link-",dir=out.parent) as tmp:
        local=Path(tmp)
        sources=["wall-native.S","manual-handgun.S"]
        for n in sources:
            (local/n).write_bytes((WORK/n).read_bytes())
        (local/"r4-islands-audit.json").write_bytes(audit)
        # The original linker excludes every occupied RET slot passed in this list.
        save(local/"ground-islands.json",{"chunks":[{"offset":p} for p in sorted(old_sites)]})
        islands.O=local
        new=islands.build(sources,write=False)
    check(not any(c["offset"] in old_sites for c in new["chunks"]),"Old code overlap")
    check(sha((BASE/main["patch_file"]).read_bytes())==main["patch_sha256"],"P4R1 main differs")
    r1=apply(original,(BASE/main["patch_file"]).read_bytes())
    test_main=next(m for m in ext["modules"] if m["name"]=="main")
    ext_bytes=(TEST/main["patch_file"]).read_bytes()
    check(sha(ext_bytes)==test_main["patch_sha256"],"External main changed")
    r2=apply(original,ext_bytes)
    candidate=r1.copy()
    # Keep Test's six framing words and its two gun-solver/fire words verbatim.
    gun_edits=[0x5D95A4,0x5D95A8,0x5D6358,0x5D7114,0x5D7198,0x5D7284,0x4EB218,0x530564]
    for off in gun_edits:
        check(r1[off:off+4]!=r2[off:off+4],f"Missing gun edit at {off:#x}")
        candidate[off:off+4]=r2[off:off+4]
    for off in gun_edits:
        check(candidate[off:off+4]==r2[off:off+4],f"Gun word mismatch at {off:#x}")
    check(not any(r1[0x655FB0:0x655FD8]),"Firing helper overlaps baseline")
    candidate[0x655FB0:0x655FD8]=r2[0x655FB0:0x655FD8]
    check(candidate[0x655FB0:0x655FD8]==r2[0x655FB0:0x655FD8],"Firing helper mismatch")
    # Two reviewed B-redirect edits on top of P4R1: replace the phase2
    # manual cancellation and warm raise manual skip with branches to
    # ds2_first_manual / ds2_warm_manual. Those helpers only diverge for
    # Leon ordinary handguns (per p4r1_entry_hand ticket); all other
    # firearms tail-call the exact original instruction.
    # NOTE: pending vertical stick regression validation.
    manual_sites=[
        (0x4e2d04,"082b0c35","ds2_first_manual","Phase2 manual cancellation helper"),
        (0x5331a4,"28ce0735","ds2_warm_manual","Warm raise manual skip helper"),
    ]
    manual_edits=[]
    for off,expected,label,rationale in manual_sites:
        check(r1[off:off+4].hex()==expected,f"P4R1 manual word differs at {off:#x}")
        check(candidate[off:off+4].hex()==expected,f"Candidate pre-edit word differs at {off:#x}")
        new_word=branch(off,new["symbols"][label]).hex()
        candidate[off:off+4]=bytes.fromhex(new_word)
        check(candidate[off:off+4].hex()==new_word,f"Manual word mismatch at {off:#x}")
        manual_edits.append((off,expected,new_word,rationale))
    for chunk in new["chunks"]:
        pos=chunk["offset"]
        value=bytes.fromhex(chunk["new_hex"])
        check(not any(candidate[pos:pos+len(value)]),"Candidate padding occupied")
        candidate[pos:pos+len(value)]=value
        check(candidate[pos:pos+len(value)]==value,f"Chunk mismatch at {pos:#x}")
    check(candidate[0x290b1c:0x290b20]==bytes.fromhex("22000014"),"Shared RET changed")
    # DS1 keeps only the held-camera wall hook; no input capture or selector edits.
    redirects=[(0x28b048,"80d602b4","r2_wall_select",False)]
    for off,expected,label,link in redirects:
        check(candidate[off:off+4].hex()==expected,"Original redirect word differs at "+hex(off))
        candidate[off:off+4]=branch(off,new["symbols"][label],link)
    # Strict byte-diff whitelist: only gun/framing words, firing helper,
    # audited new chunks and the wall branch may differ from P4R1.
    allowed=set()
    for off in gun_edits:
        allowed.update(range(off,off+4))
    allowed.update(range(0x655FB0,0x655FD8))
    for off,_,_,_ in manual_edits:
        allowed.update(range(off,off+4))
    for chunk in new["chunks"]:
        allowed.update(range(chunk["offset"],chunk["offset"]+len(bytes.fromhex(chunk["new_hex"]))))
    for off,_,_,_ in redirects:
        allowed.update(range(off,off+4))
    diffs=[i for i in range(len(original)) if candidate[i]!=r1[i]]
    stray=[i for i in diffs if i not in allowed]
    check(not stray,"Unwhitelisted byte diff at "+hex(stray[0]) if stray else "Unwhitelisted diff")
    check(0<len(diffs)<=len(allowed),"Diff count out of bounds")
    # Original input hooks and Fix2 sites must be byte-identical to P4R1.
    preserved=dict(input_hooks={},fix2_sites={})
    for pc in (0x22149c,0x22193c,0x221df0):
        check(original[pc:pc+4].hex()=="9a1a0079","Unexpected native HID store")
        check(candidate[pc:pc+4]==r1[pc:pc+4],"Input hook differs from P4R1 at "+hex(pc))
        preserved["input_hooks"][hex(pc)]=candidate[pc:pc+4].hex()
    for pc in (0x655954,0x1d3448,0x320448):
        check(candidate[pc:pc+4]==r1[pc:pc+4],"Fix2 site differs from P4R1 at "+hex(pc))
        preserved["fix2_sites"][hex(pc)]=candidate[pc:pc+4].hex()
    verification=dict(byte_diff_whitelist=dict(
        gun_words=[hex(x) for x in gun_edits],
        firing_helper=[hex(0x655FB0),hex(0x655FD8)],
        manual_raise_edits=[dict(offset=hex(off),expected=expected,new=new_word,rationale=rationale)
                            for off,expected,new_word,rationale in manual_edits],
        new_chunks=[{"offset":hex(c["offset"]),"size":len(bytes.fromhex(c["new_hex"]))} for c in new["chunks"]],
        wall_branch=hex(0x28b048)), diff_count=len(diffs), allowed_byte_count=len(allowed),
        preserved=preserved, input_hooks_untouched=True, fix2_sites_untouched=True)
    header=bytes(0x100)
    raw,_=ips_patch.make_ips(header+original,header+candidate,ips32=True)
    check(apply(original,raw)==candidate,"IPS round trip differs")
    stage=out.with_name(out.name+".building")
    stage.mkdir()
    rows=[]
    for m in base["modules"]:
        contents=(BASE/m["patch_file"]).read_bytes()
        check(sha(contents)==m["patch_sha256"],f"Different {m['name']} reference")
        if m["name"]=="main":
            contents=raw
        rows.append(dict(name=m["name"],module_id=m["module_id"],patch_file=m["patch_file"],
                         patch_size=len(contents),patch_sha256=sha(contents)))
        save(stage/m["patch_file"], contents)
    save(stage/"manifest.json",dict(schema_version=1,id=NAME,title_id=base["title_id"],
         base=base["id"],imported_shooting_source=ext["id"],test_build=True,payload_verified=True,
         hardware_verified=False,modules=rows))
    save(stage/"layout.json",dict(symbols=new["symbols"],used_slots=[c["offset"] for c in new["chunks"]],
         redirects=[{"at":hex(a),"expected":b,"label":n,"link":link} for a,b,n,link in redirects],
         source_hashes=new["source_files"],patch_bytes=new["patch_bytes"],
         inherited_gun_words=[hex(x) for x in gun_edits],
         wall_native=dict(source="wall-native.S",retains_solved_native_eye=True,
                          changes_display_target_only=True),
         manual_raise_edits=[dict(offset=hex(off),expected=expected,new=new_word,rationale=rationale)
                             for off,expected,new_word,rationale in manual_edits],
         verification=verification))
    stage.rename(out)
    print(NAME,[(m["name"],m["patch_sha256"]) for m in rows],len(new["chunks"]),"new slots")

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out",type=Path)
    build(parser.parse_args().out.resolve())
