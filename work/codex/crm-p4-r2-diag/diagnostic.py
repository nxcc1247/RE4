"""Generate a version-bound read-only Atmosphere dmnt diagnostic and decode its framed log."""
import argparse
import hashlib
import json
import math
import re
import struct
from collections import Counter
from pathlib import Path

ROOT = Path("D:/RE4")
HERE = Path(__file__).resolve().parent
PROG = "010099A00BC1E000"
BID = "82C2A04A21D3E0B8"
NAME = BID + ".txt"
MASTER = "{RE4 P4R2 Fix Input Readback v1}"
MANIFEST = "aa1a89e05c74bfac3cb0c8893990442a0dc0846fc3c6996eb48d16aeab183eff"
MAIN = "1498626e84eb3f76ae01479b74156747d73bf99a50dee127bc19e15d85e14a5d"
FLAT = "c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3"
LOG = "0000000e.log"
BEGIN = int.from_bytes(b"RE4P2SM1","big")
END = int.from_bytes(b"RE4P2EN1","big")
MISSING = 0xfedcba9876543210
UPSTREAM = "6b0c077b4c608a3a2ee712b8dc35fee87ceb62e8"
DOC = f"https://github.com/Atmosphere-NX/Atmosphere/blob/{UPSTREAM}/docs/features/cheats.md#code-type-0xfff-debug-log"
CPP = f"https://github.com/Atmosphere-NX/Atmosphere/blob/{UPSTREAM}/stratosphere/dmnt/source/cheat/impl/dmnt_cheat_vm.cpp"
HOOKS = {
    0x22149c:0x97f7ff1b, 0x28b048:0x17f5f4d7,
    0x1e9f64:0x17f8e8b4, 0x29fec4:0x17f61170,
}
POINTERS = {0xb25dd0:0x11c7d68, 0xb25da8:0x124ec38, 0xb25dc0:0x124e9c8,0xb27160:0xaff39c}
CORE = ["trigger_epoch","epoch_route","published_r","publication","frame_r","frame_l","selector",
        "pad_r","pad_alt","mid_r","mid_alt","lock_pin","cam_yaws","r_active_target","core_epoch_end","matched_mid_r"]
# After the core, secondary snapshots can differ in sampling time. Do not use them to certify a core.
STATIC = [
    ("hid_hook",0x22149c,4),("wall_hook",0x28b048,4),("left_hook",0x1e9f64,4),("right_hook",0x29fec4,4),
    ("selector_ptr",0xb25dd0,8),("pad_ptr",0xb25da8,8),("mid_ptr",0xb25dc0,8),
    ("pre_remap_r",0xb2c7b8,8),("left_normalized",0xb2c7b0,8),("input_type_ptr",0xb27160,8),
    ("raw_l_valid",0xb2cc28,4),("pin_owner",0xb2c748,8),("r_owner",0xb2ce38,8),
    ("transition_flags",0xb2cc50,4),("pitch_valid",0xb2c800,8),("input_epoch",0xb2c75c,4),
    ("sdk_entry",0xb2c7a0,8),("subsdk_entry",0xb2c7a8,8),("pending_l",0xb2cc08,8),("pending_r",0xb2ccc8,8),
    ("p_ptr",0x113b398,8),("g_ptr",0xb1ae08,8)]
FIELDS=CORE + [s[0] for s in STATIC] + ["input_type","player_yaw","eye_xy","eye_z_target_x","target_yz","secondary_epoch_end"]

def require(ok, message):
    if not ok: raise ValueError(message)

def h(data): return hashlib.sha256(data).hexdigest()

def verify_bundle():
    bundle=ROOT/"mods/crm-p4-r2-fix"
    manifest=(bundle/"manifest.json").read_bytes()
    require(h(manifest)==MANIFEST, "Local Fix manifest differs")
    m=json.loads(manifest.decode("utf-8-sig")); require(m["title_id"]==PROG, "Title differs")
    row=next(r for r in m["modules"] if r["name"]=="main")
    require(row["module_id"][:16]==BID and row["patch_sha256"]==MAIN,"Build identity differs")
    nso=(ROOT/"game/upd_exefs/main").read_bytes()
    require(nso[:4]==b"NSO0" and nso[0x40:0x60].hex().upper()==row["module_id"],"Original 1.0.2 main differs")
    flat=(ROOT/"game/main_102_flat.bin").read_bytes(); require(h(flat)==FLAT,"Source main differs")
    for addr,expected in POINTERS.items():
        require(struct.unpack_from("<Q",flat,addr)[0]==expected and struct.pack("<QQQ",addr,1027,expected) in flat,
                f"Unconfirmed AArch64 RELATIVE relocation at {addr:#x}")
    patch=(bundle/row["patch_file"]).read_bytes();require(h(patch)==MAIN,"Fix payload differs")
    out=bytearray(flat);off=5
    require(patch[:5]==b"IPS32" and patch[-4:]==b"EEOF","Bad IPS32")
    while off<len(patch)-4:
        a,n=struct.unpack_from(">IH",patch,off);off+=6;a-=256
        if n: data=patch[off:off+n];off+=n
        else:
            n,b=struct.unpack_from(">HB",patch,off);off+=3;data=bytes([b])*n
        require(n>0 and len(data)==n and 0<=a<a+n<=len(out),"Bad patch span")
        out[a:a+n]=data
    require(off==len(patch)-4 and all(struct.unpack_from("<I",out,a)[0]==v for a,v in HOOKS.items()),
            "Unexpected actual hook words")
    return m

def load_main(dst,width,addr): return [0x50000000|width<<24|dst<<16, addr]
def deref(dst,width,src,offset):
    if dst==src: return [0x50001000|width<<24|dst<<16,offset]
    return [0x50002000|width<<24|dst<<16|src<<8,offset]
def imm(reg,value): return [0x40000000|reg<<16,value>>32,value&0xffffffff]
def flog(reg): return [0xfff8e400|reg<<4]
def fmain(width,addr): return [0xfff0e000|width<<16,addr]
def fptr(width,reg,off): return [0xfff0e200|width<<16|reg<<4,off]
def reg_nonzero(reg): return [0xc0860400|reg<<12,0,0]
def word_lines():
    lines=[
        [0xc4000000,0,0x2000],load_main(0,4,0xb2ccc0),imm(15,BEGIN),flog(15),
        load_main(1,8,0xb2ccc0),load_main(2,8,0xb2cce0),load_main(3,8,0xb2cce8),
        load_main(4,8,0xb2ccd8),load_main(5,8,0xb2cc20),load_main(6,8,0xb25dd0),deref(6,4,6,0),
        load_main(7,8,0xb25da8),deref(8,2,7,0xc0),deref(7,2,7,8),
        load_main(9,8,0xb25dc0),deref(10,2,9,0x26c),deref(9,2,9,8),
        load_main(11,8,0xb2c740),load_main(12,8,0xb2c750),load_main(13,8,0xb2ce48),
        load_main(15,2,0xb2ccf0),load_main(14,4,0xb2ccc0),
    ]
    lines += [flog(k) for k in range(16)]
    lines += [fmain(width,addr) for _,addr,width in STATIC]
    lines += [load_main(2,8,0xb27160),fptr(4,2,0)]
    # These pointers are allowed to be absent on title/load. Preserve fixed record length on either branch.
    lines += [load_main(2,8,0x113b398),reg_nonzero(2),fptr(4,2,0xb4),[0x21000000],imm(3,MISSING),flog(3),[0x20000000]]
    lines += [load_main(2,8,0xb1ae08),reg_nonzero(2)]
    lines += [fptr(8,2,k) for k in (0x14c,0x154,0x15c)]
    lines += [[0x21000000],imm(3,MISSING),flog(3),flog(3),flog(3),[0x20000000]]
    lines += [fmain(4,0xb2ccc0),imm(15,END),flog(15),[0x20000000],[0xc230ffff]]
    require(sum(map(len,lines))<=256,"Cheat VM per-entry opcode limit")
    return lines

def code():
    return (MASTER+"\n"+"\n".join(" ".join(f"{w:08X}" for w in line) for line in word_lines())+"\n").encode("ascii")

def schema():
    return dict(version=1,id=PROG,build_id_prefix=BID,main_patch_sha256=MAIN,source_main_sha256=FLAT,
        master=MASTER,code_sha256=h(code()),trigger="D-pad Up edge (C4, auto-repeat 0), irrespective of poll epoch",
        static_vm_registers_used=False,
        begin=f"{BEGIN:016x}",end=f"{END:016x}",unavailable=f"{MISSING:016x}",file=LOG,
        record_lines=len(FIELDS)+2,fields=FIELDS,sources=[DOC,CPP],
        instruction_words={f"main+{k:#x}":f"{v:08x}" for k,v in HOOKS.items()})
def write_once(path,data):
    if path.exists(): require(path.read_bytes()==data,"Existing different file: "+str(path))
    else: path.write_bytes(data)

def s32(n):return (n&0x7fffffff)-(n&0x80000000)
def pale(x):return [s32(x),s32(x>>32)]
def sb(x):return (x&127)-(x&128)
def pair8(x):return [sb(x),sb(x>>8)]
def flt(x):
    f=struct.unpack("<f",struct.pack("<I",x&0xffffffff))[0]
    return f if math.isfinite(f) else str(f)
def fpair(x):return [flt(x),flt(x>>32)]
def fmtptr(x):return f"0x{x:016x}" if x else None

def interpret(raw):
    q=dict(zip(FIELDS,raw,strict=True))
    begin=q["epoch_route"]&0xffffffff;pub=q["publication"]&0xffffffff
    route=q["epoch_route"]>>32;israw=q["publication"]>>32
    ptr_values={k:q[k+"_ptr"] for k in ("pad","mid","selector","input_type")}
    base_guesses=[ptr_values[k]-POINTERS[a] for k,a in (("pad",0xb25da8),("mid",0xb25dc0),("selector",0xb25dd0),("input_type",0xb27160))]
    reloc_ok=len(set(base_guesses))==1 and base_guesses[0]>0 and not (base_guesses[0]&4095)
    fix=all(q[name]==v for name,v in zip(("hid_hook","wall_hook","left_hook","right_hook"),HOOKS.values()))
    core_stable=begin==q["core_epoch_end"]
    pad=pair8(q["pad_r"]);alt=pair8(q["pad_alt"]);matched=pair8(q["matched_mid_r"])
    published=pale(q["published_r"]);selector=q["selector"]
    secondary_stable=core_stable and begin==q["secondary_epoch_end"]
    if not (core_stable and reloc_ok and fix):source="unconfirmed";effective=None
    elif selector==1: source="native_alternate";effective=alt
    elif begin==0:source="native_primary_no_poll";effective=pad
    elif pub!=begin:source="unpublished_zero";effective=[0,0]
    elif not israw:source="native_primary";effective=pad
    elif matched!=pad:source="native_mapped_changed";effective=pad
    else:source="raw_publication";effective=published
    view=[None]*6
    if all(q[k]!=MISSING for k in ("eye_xy","eye_z_target_x","target_yz")):
        view=fpair(q["eye_xy"])+fpair(q["eye_z_target_x"])+fpair(q["target_yz"])
    yaw=None
    if all(isinstance(v,float) for v in view):
        dx,dz=view[3]-view[0],view[5]-view[2]
        if abs(dx)+abs(dz)>1e-6:yaw=math.atan2(dx,dz)
    return dict(trigger_epoch=q["trigger_epoch"],epoch=begin,published_epoch=pub,route=route,published_raw=israw,
        core_coherent=core_stable,secondary_same_epoch=secondary_stable,loaded_fix_hook_match=fix,
        loaded_hook_words={k:f"{q[k]:08x}" for k in ("hid_hook","wall_hook","left_hook","right_hook")},
        valid_relocation_group=reloc_ok,input_type=q["input_type"],input_type_ptr=fmtptr(q["input_type_ptr"]),source=source,effective_right=effective,
        unit=("s32 raw" if source=="raw_publication" else ("s8 native" if source.startswith("native_") else None)),
        selector=selector,pad_primary_s8=pad,pad_alternate_s8=alt,mid_primary_s8=pair8(q["mid_r"]),mid_alternate_s8=pair8(q["mid_alt"]),
        captured_l_s32=pale(q["frame_l"]),captured_r_s32=pale(q["frame_r"]),published_r_s32=published,
        pending_l_s32=pale(q["pending_l"]),pending_r_s32=pale(q["pending_r"]),pre_remap_r_s32=pale(q["pre_remap_r"]),
        normalized_l_s32=pale(q["left_normalized"]),left_valid=q["raw_l_valid"],match_mid_r_s8=matched,
        pin=q["lock_pin"]>>32,lock=q["lock_pin"]&0xffffffff,pin_owner=fmtptr(q["pin_owner"]),
        cached_yaw_radians=fpair(q["cam_yaws"]),manual_r_owner=fmtptr(q["r_owner"]),
        manual_r_active=q["r_active_target"]&0xffffffff,manual_r_target_rad=flt(q["r_active_target"]>>32),
        transition_flags=f"0x{q['transition_flags']:08x}",held_pitch_rad=flt(q["pitch_valid"]),pitch_valid=q["pitch_valid"]>>32,
        camera_input_epoch=q["input_epoch"],sdk_entry=fmtptr(q["sdk_entry"]),subsdk_entry=fmtptr(q["subsdk_entry"]),
        current_player=fmtptr(q["p_ptr"]),global_game=fmtptr(q["g_ptr"]),current_player_yaw=None if q["player_yaw"]==MISSING else flt(q["player_yaw"]),
        published_eye_target=view,published_yaw_rad=yaw)

def decode(data):
    lines=data.splitlines(); frames=[]; warnings=[]; body=None
    for idx,line in enumerate(lines,1):
        if not re.fullmatch(rb"[0-9a-fA-F]{16}",line):
            warnings.append(f"line {idx}: invalid record")
            body=None;continue
        value=int(line,16)
        if value==BEGIN:
            if body is not None:warnings.append(f"line {idx}: previous incomplete record")
            body=[];continue
        if body is None: continue
        if value==END:
            if len(body)==len(FIELDS):frames.append(interpret(body))
            else: warnings.append(f"line {idx}: {len(body)} values instead of {len(FIELDS)}")
            body=None
        else:body.append(value)
    if body is not None:warnings.append("trailing incomplete record")
    return dict(records=len(frames),fix_hook_match_records=sum(f["loaded_fix_hook_match"] for f in frames),
        coherent_core_records=sum(f["core_coherent"] for f in frames),sources=dict(Counter(f["source"] for f in frames)),
        warnings=warnings,frames=frames)

def main():
    p=argparse.ArgumentParser(description=__doc__);g=p.add_subparsers(dest="action",required=True)
    g.add_parser("build");v=g.add_parser("verify");v.add_argument("cheat",type=Path,nargs="?",default=HERE/NAME)
    d=g.add_parser("decode");d.add_argument("log",type=Path);d.add_argument("--output",type=Path)
    args=p.parse_args()
    if args.action in ("build","verify"):
        verify_bundle()
        if args.action=="build":
            write_once(HERE/NAME,code())
            write_once(HERE/"schema.json",(json.dumps(schema(),indent=2)+"\n").encode())
        else:require(args.cheat.read_bytes()==code(),"Cheat differs from pinned read-only program")
        print(json.dumps(schema()))
    else:
        result=decode(args.log.read_bytes())
        if args.output:args.output.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
        print(json.dumps({k:v for k,v in result.items() if k!="frames"}))
if __name__=="__main__":main()
