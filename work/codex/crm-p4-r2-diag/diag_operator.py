"""Temporary RE4 dmnt diagnostics. Use DBI only while the game is fully closed."""
from pathlib import Path, PurePosixPath
import argparse, contextlib, ctypes, hashlib, json, msvcrt, os, re, sys, tempfile, uuid
from ctypes import wintypes
from sd_transport import Model, ShellSD, digest, must

ROOT=Path(__file__).resolve().parent
ATM="atmosphere"
TITLE=ATM+"/contents/010099A00BC1E000"
CHEAT=TITLE+"/cheats/82C2A04A21D3E0B8.txt"
LOG=ATM+"/cheat_vm_logs/0000000e.log"
MASTER=b"RE4 P4R2 Fix Input Readback v1"
PIN="f1d1a0141695110b73b08f7990537f93f826de1ba1c9e85f7a2244045e4d29eb"
BEGIN=0x5245345032534d31
END=0x5245345032454e31
CHEAT_LIMIT=65535
LOG_LIMIT=32*1024*1024
FLAGS=[TITLE+"/flags/cheats.enabled",TITLE+"/flags/cheats.disabled"]
TXT_HASH=re.compile("[a-f0-9]{64}")
HEXLINE=re.compile(rb"[0-9A-Fa-f]{16}\n")
OVERRIDES=[TITLE+"/exefs.nsp"]+[TITLE+"/exefs/"+n for n in ("main","sdk","subsdk0","rtld")]

def dump(path,value):
    tmp=path.with_name(path.name+"."+uuid.uuid4().hex+".tmp")
    tmp.write_text(json.dumps(value,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    os.replace(tmp,path)

def ranges(blob):
    # A conservative subset of dmnt ParseCheats: single line names and complete
    # 32-bit words. Keep original byte order and every original byte separately.
    must(len(blob)<=CHEAT_LIMIT,"Cheat file >= Atmosphere's 64 KiB text buffer")
    token=re.compile(rb"\s+|\[([^\]\r\n]+)\]|\{([^}\r\n]+)\}|([0-9A-Fa-f]{8})")
    i=0;sections=[]
    while i<len(blob):
        m=token.match(blob,i)
        must(m is not None,"Unsupported existing cheat syntax at byte "+str(i))
        i=m.end()
        if m.group(1) or m.group(2):
            name=m.group(1) or m.group(2)
            must(len(name)<64 and b"\0" not in name,"Unsupported or oversized cheat label")
            sections.append([bool(m.group(2)),name,[]])
        elif m.group(3):
            must(sections,"Opcode before first cheat heading")
            sections[-1][2].append(int(m.group(3),16))
    must(all(0<len(s[2])<=256 for s in sections),"Empty cheat or per-cheat size > 256 words")
    must(sum(not s[0] for s in sections)<=127 and sum(s[0] for s in sections)<=1,"Cheat slots exhausted or duplicate master")
    must(sum(len(s[2]) for s in sections)<=1024,"Worst-case loaded program > 1024 words")
    return sections

def merge(old,diag,sha):
    must(TXT_HASH.fullmatch(sha) and digest(diag)==sha,"Diagnostic checksum differs from reviewed file")
    sections=ranges(diag)
    must(len(sections)==1 and sections[0][0] and sections[0][1]==MASTER,"Diagnostic must be the sole expected master")
    ordinary=ranges(old or b"")
    must(not any(s[0] for s in ordinary),"Existing master present; original cheat file left intact")
    must(not any(s[1]==MASTER for s in ordinary),"Diagnostic name already in use")
    must(not ordinary or sections[0][2][-1]==0xc230ffff,"Master must clear all work registers before existing ordinary cheats")
    for _,_,ops in ordinary:
        # Scan even operands conservatively. A false positive refuses installation.
        must(not any(v>>20==0xfff and (v>>12)&15==14 for v in ops),"Existing cheats may use log ID E")
    must(not any(v>>24==0xc3 for v in sections[0][2]),"Only the approved static-register-free diagnostic is supported")
    joined=(old or b"")+(b"\r\n" if old and not old.endswith((b"\r",b"\n")) else b"")+diag
    must(len(ranges(joined))==len(ordinary)+1,"Merged code did not parse")
    return joined

def get(sd,rel,limit):
    return sd.read(rel,limit) if sd.stat(rel) is not None else None

def desc(blob):
    return None if blob is None else {"sha256":digest(blob),"bytes":len(blob)}

def ini_value(blob,section,key):
    if blob is None:return None
    try:st=blob.decode("utf-8-sig")
    except UnicodeError:raise ValueError("Unsupported config encoding; no changes made")
    sec="";found=[]
    for line in st.splitlines():
        s=line.split(";",1)[0].split("#",1)[0].strip()
        if not s:continue
        if s.startswith("[") and s.endswith("]"):sec=s[1:-1].strip().lower();continue
        if sec==section and "=" in s:
            k,v=s.split("=",1)
            if k.strip().lower()==key:found.append(v.strip())
    must(len(found)<=1,"Duplicate "+key+" in configuration")
    return found[0] if found else None

def configuration(sd):
    c=get(sd,TITLE+"/config.ini",CHEAT_LIMIT);g=get(sd,ATM+"/config/override_config.ini",CHEAT_LIMIT)
    s=get(sd,ATM+"/config/system_settings.ini",CHEAT_LIMIT)
    key=ini_value(c,"override_config","cheat_enable_key")
    if key is None:key=ini_value(g,"default_config","cheat_enable_key")
    if key is None:key="!L"
    must(re.fullmatch(r"!?[A-Za-z0-9+_ -]+|!",key),"Unrecognized cheat_enable_key; no settings were changed")
    return dict(launch_cheat_enable_key=key,default_regular_cheats=ini_value(s,"atmosphere","dmnt_cheats_enabled_by_default"),
                always_save_toggles=ini_value(s,"atmosphere","dmnt_always_save_cheat_toggles"),
                flags={name:sd.stat(name) is not None for name in FLAGS},toggles=desc(get(sd,TITLE+"/cheats/toggles.txt",CHEAT_LIMIT)),
                global_settings_modified=False)

def inventory(sd):
    # Name and size only. Never copy an NSO/NSP or patched executable.
    result={}
    for name in OVERRIDES:
        entry=sd.stat(name)
        result[name]=None if entry is None else {"name":entry.name,"bytes":entry.size,"directory":entry.directory}
    return result

def write_snapshot(work,name,data):
    if data is not None:
        p=work/name
        with p.open("xb") as stream:stream.write(data)
        must(p.read_bytes()==data,p)
    return desc(data)

def saved(work,record,name):
    descriptor=record["snapshots"][name]
    if descriptor is None:return None
    blob=(work/name).read_bytes();must(desc(blob)==descriptor,"Local evidence changed: "+name)
    return blob
def hashof(data):
    return None if data is None else digest(data)
def transient(path,tx,tag,kind):
    p=PurePosixPath(path)
    return str(p.with_name("p4diag-"+tx+"-"+tag+"-"+kind+p.suffix))
def cleanup(sd,rel,sha,cap):
    if sd.stat(rel) is not None:
        must(sha is not None,"Unexpected staging file: "+rel)
        sd.retire(rel,sha,cap)

def replace(sd,rel,before,after,tx,tag,cap):
    a,b=hashof(before),hashof(after)
    if a==b:
        must(get(sd,rel,cap)==before,"Target changed externally: "+rel)
        return
    stage=transient(rel,tx,tag,"staged")
    hold=transient(rel,tx,tag,"hold")
    current=hashof(get(sd,rel,cap))
    pending=hashof(get(sd,stage,cap))
    prior=hashof(get(sd,hold,cap))
    must(pending in (None,b) and prior in (None,a),"Unknown transaction staging content")
    if current!=b:
        must(current==a or (current is None and prior==a),"Concurrent modification; will not overwrite "+rel)
        if after is not None and pending is None:sd.put(stage,after)
        if current is not None:
            must(prior is None,"Both original and retired path exist; refusing overwrite")
            sd.move(rel,hold,a)
        if after is not None:sd.move(stage,rel,b)
    must(hashof(get(sd,rel,cap))==b,"Post-transaction readback differs: "+rel)
    cleanup(sd,hold,a,cap)
    cleanup(sd,stage,b,cap)

def folder_chain(record,sd,rel,work):
    s=""
    for leaf in PurePosixPath(rel).parent.parts:
        s=(s+"/" if s else "")+leaf
        e=sd.stat(s)
        if e is None:
            must(s!=ATM,"Atmosphere directory is missing")
            if s not in record["created_dirs"]:
                record["created_dirs"].append(s);dump(work/"receipt.json",record)
            sd.ensure(s)
        else:must(e.directory,"Not a directory: "+s)

@contextlib.contextmanager
def operator_lock():
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.CreateMutexW.argtypes=[ctypes.c_void_p,wintypes.BOOL,wintypes.LPCWSTR];kernel.CreateMutexW.restype=wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD];kernel.WaitForSingleObject.restype=wintypes.DWORD
    kernel.ReleaseMutex.argtypes=[wintypes.HANDLE];kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    mutex=kernel.CreateMutexW(None,False,"Local\\RE4-R6-Upgrade")
    must(mutex,"Cannot create deployment lock")
    held=kernel.WaitForSingleObject(mutex,0) in (0,128)
    try:
        must(held,"Another RE4 installation is active");yield
    finally:
        if held:kernel.ReleaseMutex(mutex)
        kernel.CloseHandle(mutex)

def prepare(sd,work,diag,expected,magic,frame_words):
    rcpt=work/"receipt.json"
    if rcpt.exists():
        r=json.loads(rcpt.read_bytes())
        must(r["target"]==CHEAT and r["log"]==LOG and r["diag_sha256"]==expected and hashof(diag)==expected and r["magic"]==magic and r["frame_words"]==frame_words,"Session identifies another build")
        return r
    old=get(sd,CHEAT,CHEAT_LIMIT)
    merged=merge(old,diag,expected)
    original_log=get(sd,LOG,LOG_LIMIT)
    overrides=inventory(sd);config=configuration(sd);staging_id=uuid.uuid4().hex
    # For a new file use a tiny private prefix. MTP stacks sometimes omit empty
    # files; this prefix is never passed as VM records to the decoder.
    logbase=original_log if original_log is not None else ("RE4-DIAG "+staging_id+"\n").encode("ascii")
    data={"original-cheats.bin":old,"active-cheats.bin":merged,"original-log.bin":original_log,"log-base.bin":logbase}
    snapshots={k:write_snapshot(work,k,v) for k,v in data.items()}
    r=dict(format=1,state="prepared",target=CHEAT,log=LOG,transaction=staging_id,diag_sha256=expected,
           master=MASTER.decode(),magic=magic,frame_words=frame_words,snapshots=snapshots,created_dirs=[],exefs_inventory=overrides,loading=config)
    dump(rcpt,r);return r

def install(sd,work,diag,expected,magic,frame_words):
    must(magic==BEGIN and 3<=frame_words<=256,"Unsupported diagnostic frame contract")
    r=prepare(sd,work,diag,expected,magic,frame_words)
    must(r["state"] in ("prepared","installing","installed"),"This session is no longer installable")
    old=saved(work,r,"original-cheats.bin");active=saved(work,r,"active-cheats.bin")
    logold=saved(work,r,"original-log.bin");logbase=saved(work,r,"log-base.bin")
    if r["state"]=="installed":
        remote=get(sd,LOG,LOG_LIMIT)
        must(get(sd,CHEAT,CHEAT_LIMIT)==active and remote is not None and remote.startswith(logbase),"Installed state differs")
        return r
    r["state"]="installing";dump(work/"receipt.json",r)
    folder_chain(r,sd,LOG,work);folder_chain(r,sd,CHEAT,work)
    replace(sd,LOG,logold,logbase,r["transaction"],"in-log",LOG_LIMIT)
    replace(sd,CHEAT,old,active,r["transaction"],"in-cheat",CHEAT_LIMIT)
    r["state"]="installed";dump(work/"receipt.json",r)
    return r

def samples(suffix,magic,frame_words):
    if not suffix:return True
    complete,sep,partial=suffix.rpartition(b"\n")
    if not sep:return False
    lines=(complete+b"\n").splitlines(keepends=True)
    if not all(HEXLINE.fullmatch(line) for line in lines):return False
    if partial and (len(partial)>16 or re.fullmatch(rb"[0-9a-fA-F]+",partial) is None):return False
    for i,line in enumerate(lines):
        value=int(line.strip(),16);pos=i%frame_words
        if pos==0 and value!=magic:return False
        if pos==frame_words-1 and value!=END:return False
    return True

def collect_remove(sd,work):
    r=json.loads((work/"receipt.json").read_bytes())
    must(r["target"]==CHEAT and r["log"]==LOG and r["format"]==1,"Wrong session receipt")
    possible={ATM+"/contents",TITLE,TITLE+"/cheats",ATM+"/cheat_vm_logs"}
    must(re.fullmatch(r"[a-f0-9]{32}",r["transaction"]) and set(r["created_dirs"])<=possible and r["magic"]==BEGIN,"Invalid transaction journal")
    if r["state"]=="removed":return r
    active=saved(work,r,"active-cheats.bin");old=saved(work,r,"original-cheats.bin")
    logbase=saved(work,r,"log-base.bin");logold=saved(work,r,"original-log.bin")
    tx=r["transaction"]
    # Complete a logged partial install only when its own staging can prove
    # ownership; this also normalizes a crash between retiring and activating.
    if r["state"] in ("prepared","installing"):
        folder_chain(r,sd,LOG,work);folder_chain(r,sd,CHEAT,work)
        replace(sd,LOG,logold,logbase,tx,"in-log",LOG_LIMIT)
        replace(sd,CHEAT,old,active,tx,"in-cheat",CHEAT_LIMIT)
    if r["state"]!="removing":
        r["state"]="removing";dump(work/"receipt.json",r)
    current=get(sd,CHEAT,CHEAT_LIMIT)
    if current not in (old,active,None):
        # Do not remove or rewrite concurrent player edits.
        raise ValueError("Cheat file was edited externally; leaving it intact")
    replace(sd,CHEAT,active,old,tx,"out-cheat",CHEAT_LIMIT)
    must(get(sd,CHEAT,CHEAT_LIMIT)==old,"Original cheat file not restored")
    if "collected" not in r:
        now=get(sd,LOG,LOG_LIMIT)
        must(now is not None and now.startswith(logbase),"Log prefix was replaced; cheat restored, log left intact")
        suffix=now[len(logbase):]
        out=work/"capture.log"
        if out.exists():must(out.read_bytes()==suffix,"A different capture already exists")
        else:out.write_bytes(suffix)
        must(samples(suffix,r["magic"],r["frame_words"]),"Unrecognized log framing; original cheat restored and log preserved")
        r["collected"]={"offset":len(logbase),"bytes":len(suffix),"sha256":digest(suffix),
                        "complete_frames":suffix.count(b"\n")//r["frame_words"],"remote_whole_sha256":digest(now)}
        dump(work/"receipt.json",r)
    suffix=(work/"capture.log").read_bytes()
    must(digest(suffix)==r["collected"]["sha256"],"Saved capture changed")
    replace(sd,LOG,logbase+suffix,logold,tx,"out-log",LOG_LIMIT)
    must(get(sd,LOG,LOG_LIMIT)==logold,"Log restoration failed")
    for folder in reversed(r["created_dirs"]):sd.remove_empty(folder)
    r["state"]="removed";dump(work/"receipt.json",r)
    return r

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("Install","Collect","Remove"));p.add_argument("--session",required=True,type=Path)
    run=p.add_mutually_exclusive_group(required=True);run.add_argument("--dbi",action="store_true");run.add_argument("--model-sd",type=Path);run.add_argument("--shell-model-sd",type=Path)
    p.add_argument("--diag",type=Path,default=ROOT/"82C2A04A21D3E0B8.txt")
    p.add_argument("--sha256",default=PIN);p.add_argument("--magic",type=lambda s:int(s,0),default=BEGIN)
    p.add_argument("--frame-words",type=int,default=46)
    a=p.parse_args();work=a.session.resolve()
    must(work.drive.upper()=="D:","Run evidence and temporary files must be on D:")
    work.mkdir(parents=True,exist_ok=True)
    if a.action=="Install":
        must(a.sha256==PIN and a.frame_words==46 and a.magic==BEGIN,"Only the reviewed, frozen RE4 v1 master is accepted")
        diag=a.diag.read_bytes();merge(None,diag,a.sha256)
    with operator_lock():
        sd=Model(a.model_sd,work) if a.model_sd else ShellSD(work,a.shell_model_sd)
        if a.action=="Install":r=install(sd,work,diag,a.sha256,a.magic,a.frame_words)
        else:r=collect_remove(sd,work)
    print(json.dumps({k:r.get(k) for k in ("state","transaction","exefs_inventory","loading","collected")},ensure_ascii=True))
if __name__=="__main__":
    try:main()
    except (ValueError,OSError) as e:raise SystemExit(str(e))

