"""Offline verification on D:. The real DBI discovery path is never called."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json, os, shutil, sys
sys.dont_write_bytecode=True
import diag_operator as op
from sd_transport import Model,ShellSD,digest
HERE=Path(__file__).resolve().parent
DIAG=b"{RE4 P4R2 Fix Input Readback v1}\r\n40000000 00000000 00000001\r\nFFF4E400\r\nC230FFFF\r\n"
BASE=b"[Original ordinary]\r\n40010000 00000000 00000000\n[Another existing]\r\n40020000 00000000 00000000"
LOGFRAME=(f"{op.BEGIN:016x}\n0000000000000001\n{op.END:016x}\n").encode()
def check(v,msg):
    if not v:raise AssertionError(msg)
def prime(root,old=None,log=None):
    (root/"atmosphere/contents").mkdir(parents=True)
    for n,blob in [(op.CHEAT,old),(op.LOG,log)]:
        if blob is not None:
            p=root/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(blob)
    conf=root/op.TITLE/"config.ini";conf.parent.mkdir(parents=True,exist_ok=True)
    conf.write_bytes(b"[override_config]\r\ncheat_enable_key=!R\r\n")
    ef=root/op.TITLE/"exefs/main";ef.parent.mkdir();ef.write_bytes(b"model only")
    f=root/"atmosphere/config/system_settings.ini";f.parent.mkdir()
    f.write_bytes(b"[atmosphere]\ndmnt_cheats_enabled_by_default=u8!0x0\n")
def tree(root):
    return {p.relative_to(root).as_posix():p.read_bytes() if p.is_file() else None for p in root.rglob("*")}
def expect_refusal(call,why):
    try:call()
    except (ValueError,OSError):return
    raise AssertionError("Expected refusal: "+why)
def go(sd,session):
    return op.install(sd,session,DIAG,digest(DIAG),op.BEGIN,3)
def scenario(root,old,log,append=LOGFRAME,shell=False):
    sdroot=root/"sd";work=root/"session";work.mkdir(parents=True);prime(sdroot,old,log)
    before=tree(sdroot);sd=ShellSD(work,sdroot) if shell else Model(sdroot,work)
    a=go(sd,work);check(a["state"]=="installed" and a["loading"]["launch_cheat_enable_key"]=="!R","install")
    check(a["exefs_inventory"][op.TITLE+"/exefs/main"]["bytes"]==10,"metadata inventory")
    check((sdroot/op.CHEAT).read_bytes()==op.merge(old,DIAG,digest(DIAG)),"merged file")
    with (sdroot/op.LOG).open("ab") as w:w.write(append)
    check(go(sd,work)["state"]=="installed","idempotent install with appended log")
    r=op.collect_remove(sd,work)
    check(r["state"]=="removed" and (work/"capture.log").read_bytes()==append,"capture exact suffix")
    check(tree(sdroot)==before,"all player-owned bytes and folders restored")
    check(op.collect_remove(sd,work)["state"]=="removed","idempotent removal")
def conflict_cases(root):
    root.mkdir();bads=[b"{someone else}\n40000000 0A000000 00000000", b"[bad\nDEAD",
        b"[empty]", b"\xef\xbb\xbf[utf8 bom]\nC230FFFF",b"[long]\n"+b"00000000\n"*257,
        b"[log collision]\nFFF4E400",b"".join(b"["+str(i).encode()+b"]\n"+b"00000000 "*256+b"\n" for i in range(4))]
    for i,data in enumerate(bads):
        sdroot=root/("sd"+str(i));work=root/("session"+str(i));work.mkdir();prime(sdroot,data)
        before=tree(sdroot)
        expect_refusal(lambda:go(Model(sdroot,work),work),i);check(tree(sdroot)==before,"preflight mutation")
    expect_refusal(lambda:op.merge(BASE,DIAG,"0"*64),"unexpected checksum")
    # Refuse the unsigned/cut register-reset tail when other regular codes are present.
    text=DIAG.replace(b"C230FFFF",b"FFF4E400")
    expect_refusal(lambda:op.merge(BASE,text,digest(text)),"register leakage")
def changed(root):
    sdroot=root/"sd";work=root/"session";work.mkdir(parents=True);prime(sdroot,BASE,b"player prefix")
    sd=Model(sdroot,work);go(sd,work)
    mine=(sdroot/op.CHEAT).read_bytes()
    (sdroot/op.CHEAT).write_bytes(mine+b"\n[user edit]\nC230FFFF")
    expect_refusal(lambda:op.collect_remove(sd,work),"concurrent cheat edit")
    check((sdroot/op.CHEAT).read_bytes().endswith(b"[user edit]\nC230FFFF"),"concurrent edit lost")
    (sdroot/op.CHEAT).write_bytes(mine)
    (sdroot/op.LOG).write_bytes(b"player prefix"+b"00000000DEADBEEF\n")
    expect_refusal(lambda:op.collect_remove(sd,work),"unattributed log")
    check((sdroot/op.CHEAT).read_bytes()==BASE,"original cheat not restored on bad log")
    check((sdroot/op.LOG).read_bytes()==b"player prefix00000000DEADBEEF\n","unattributed log removed")
def interrupted(root):
    class Flaky(Model):
        def __init__(self,d,w,t):
            super().__init__(d,w);self.count=0;self.t=t
        def bump(self):
            self.count+=1
            if self.count==self.t:raise OSError("injected response loss")
        def put(self,*a):
            super().put(*a);self.bump()
        def move(self,*a):
            super().move(*a);self.bump()
        def retire(self,*a):
            super().retire(*a);self.bump()
    for number in range(1,9):
        wd=root/str(number);sdroot=wd/"sd";work=wd/"session";work.mkdir(parents=True);prime(sdroot,BASE)
        before=tree(sdroot);f=Flaky(sdroot,work,number)
        try:go(f,work)
        except OSError:pass
        sd=Model(sdroot,work);go(sd,work)
        with (sdroot/op.LOG).open("ab") as w:w.write(LOGFRAME)
        f=Flaky(sdroot,work,number)
        try:op.collect_remove(f,work)
        except OSError:pass
        r=op.collect_remove(sd,work)
        check(r["state"]=="removed" and tree(sdroot)==before,number)
def main():
    results=[]
    with TemporaryDirectory(dir=HERE,prefix="local-test-") as t:
        d=Path(t)
        for i,(base,log,suffix) in enumerate([(None,None,LOGFRAME),(BASE,b"user log\n",LOGFRAME*2),
                                               (b"",b"",b""),(BASE,b"no newline",LOGFRAME+b"524534")]):
            scenario(d/f"round-{i}",base,log,suffix)
            results.append("model install/collect/restore "+str(i+1))
        conflict_cases(d/"conflict");results.append("master, syntax, capacity, reserved log and digest exclusions")
        changed(d/"changed");results.append("concurrent content remains intact")
        interrupted(d/"interrupt");results.append("16 injected interruption/resume checks")
        scenario(d/"shell-check",BASE,b"log from player\n",shell=True);results.append("real Windows Shell API on a local simulated SD")
        scenario(d/"shell-blank",None,None,shell=True);results.append("real Windows Shell API on a local missing cheat/log")
    doc={"passed":True,"tests":results,"switch_accessed":False}
    op.dump(HERE/"offline-tests.json",doc);print(json.dumps(doc))
if __name__=="__main__":main()

