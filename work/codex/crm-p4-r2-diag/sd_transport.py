"""The transaction code uses the same restricted operations against a model SD and DBI."""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path, PurePosixPath
import shutil, subprocess, tempfile, time, uuid

def digest(data):
    return sha256(data).hexdigest()
def must(ok, reason):
    if not ok:
        raise ValueError(str(reason))
def parts(name):
    p=PurePosixPath(name)
    must(isinstance(name,str) and not p.is_absolute() and all(x not in (".","..") for x in p.parts)
         and "\\" not in name and ":" not in name and str(p)==name, "Unsafe SD name")
    return p.parts
@dataclass
class Entry:
    name:str
    size:int
    directory:bool

class Model:
    def __init__(self,root,work):
        self.root=Path(root).resolve()
        self.work=Path(work).resolve()
    def path(self,rel):
        p=self.root.joinpath(*parts(rel)).resolve()
        must(p.is_relative_to(self.root),"Path escaped simulated SD")
        return p
    def stat(self,rel):
        p=self.path(rel)
        return Entry(p.name,p.stat().st_size if p.is_file() else 0,p.is_dir()) if p.exists() else None
    def ensure(self,rel):
        p=self.path(rel);p.mkdir(exist_ok=True);must(p.is_dir(),rel)
    def read(self,rel,cap):
        p=self.path(rel)
        must(p.is_file() and p.stat().st_size<=cap, str(rel)+" exceeds allowed size or is not a file")
        b=p.read_bytes();must(len(b)<=cap,rel)
        return b
    def put(self,rel,data):
        p=self.path(rel)
        with p.open("xb") as stream:stream.write(data)
        must(self.read(rel,len(data))==data,rel)
    def move(self,src,dst,expected):
        a,b=self.path(src),self.path(dst)
        must(a.is_file() and not b.exists() and digest(self.read(src,a.stat().st_size))==expected, "Rename precondition: "+src)
        a.rename(b);must(digest(self.read(dst,b.stat().st_size))==expected, dst)
    def retire(self,rel,expected,cap):
        p=self.path(rel);must(digest(self.read(rel,cap))==expected, "Retire precondition: "+rel)
        # Preserve it locally. There is no recursive delete operation in the adapter.
        dst=self.work/("removed-"+uuid.uuid4().hex)
        dst.mkdir();out=dst/p.name
        shutil.move(str(p),str(out));must(out.is_file() and digest(out.read_bytes())==expected and not p.exists(), rel)
    def remove_empty(self,rel):
        p=self.path(rel)
        if p.is_dir() and not any(p.iterdir()):p.rmdir()

class ShellSD:
    """One Windows Shell COM connection, no standard Windows delete dialogs."""
    def __init__(self,work,shell_test_root=None):
        import comtypes.client
        self.shell=comtypes.client.CreateObject("Shell.Application",dynamic=True)
        self.work=Path(work)
        self.is_dbi = shell_test_root is None
        if shell_test_root:
            self.root=self.shell.NameSpace(str(Path(shell_test_root).resolve()))
        else:
            pc=self.shell.NameSpace(17)
            found=[i for i in self.items(pc) if i.Name=="Switch"]
            must(len(found)==1,"Connect one Switch with DBI Run MTP responder; no SD files changed")
            cards=[s for s in self.items(found[0].GetFolder) if s.IsFolder and "SD Card" in s.Name and "install" not in s.Name.lower()]
            must(len(cards)==1,"No unique DBI SD Card")
            self.root=cards[0].GetFolder
        must(self.root is not None,"No Shell folder")
    @staticmethod
    def items(folder):
        children=folder.Items()
        return [children.Item(i) for i in range(children.Count)]
    @staticmethod
    def actual_name(item):
        try:
            name=item.ExtendedProperty("System.FileName")
            if isinstance(name,str) and name: return name
        except (AttributeError,OSError): pass
        return None
    def matches(self,folder,leaf):
        stem=PurePosixPath(leaf).stem
        out=[]
        for item in self.items(folder):
            actual=self.actual_name(item)
            if actual:
                if actual.casefold()==leaf.casefold():out.append(item)
            elif item.Name.casefold()==leaf.casefold() or (not item.IsFolder and item.Name.casefold()==stem.casefold()):
                out.append(item)
        must(len(out)<=1,"Ambiguous Shell item: "+leaf)
        return out[0] if out else None
    def folder(self,dirs):
        obj=self.root
        for leaf in dirs:
            item=self.matches(obj,leaf)
            if not item:return None
            must(item.IsFolder,"Expected folder: "+leaf)
            obj=item.GetFolder
        return obj
    def item(self,rel):
        n=parts(rel);parent=self.folder(n[:-1])
        return self.matches(parent,n[-1]) if parent is not None else None
    def stat(self,rel):
        item=self.item(rel)
        if item is None:return None
        directory=bool(item.IsFolder)
        try:
            # DBI's shell namespace can report Size=0 for nonempty files.
            # System.Size is the WPD byte count used by Explorer's properties.
            value=item.ExtendedProperty("System.Size") if not directory else 0
            size=int(value if value is not None and value!="" else item.Size)
        except (TypeError,ValueError,AttributeError): size=-1
        return Entry(self.actual_name(item) or item.Name,size,directory)
    def wait(self,predicate,reason):
        deadline=time.monotonic()+10
        while True:
            value=predicate()
            if value:return value
            if time.monotonic()>=deadline:raise OSError(reason)
            time.sleep(.12)
    def ensure(self,rel):
        n=parts(rel);item=self.item(rel)
        if not item:
            parent=self.folder(n[:-1]);must(parent is not None,rel)
            parent.NewFolder(n[-1],0x414)
            item=self.wait(lambda:self.item(rel),"DBI mkdir timeout: "+rel)
        must(item.IsFolder,rel)
    def read(self,rel,cap):
        item=self.item(rel);meta=self.stat(rel)
        must(meta and not meta.directory and 0<=meta.size<=cap,"Unknown or oversized DBI file: "+rel)
        name=parts(rel)[-1]
        with tempfile.TemporaryDirectory(dir=self.work,prefix="read-") as tmp:
            dest=self.shell.NameSpace(tmp)
            dest.CopyHere(item,0x414)
            p=Path(tmp)/name
            # A namespace may hide extensions, but the physical copy must have
            # the intended real filename. Require two equal samples and its size.
            previous=None
            def complete():
                nonlocal previous
                if not p.is_file() or p.stat().st_size!=meta.size: return False
                try: b=p.read_bytes()
                except OSError:return False
                if len(b)!=meta.size:return False
                h=digest(b)
                if h==previous:return (b,)
                previous=h
                return False
            return self.wait(complete,"Incomplete/mismatched MTP readback: "+rel)[0]
    def put(self,rel,data):
        must(self.item(rel) is None,"MTP target exists; will not overwrite: "+rel)
        n=parts(rel);parent=self.folder(n[:-1]);must(parent is not None,rel)
        with tempfile.TemporaryDirectory(dir=self.work,prefix="send-") as tmp:
            f=Path(tmp)/n[-1];f.write_bytes(data)
            if self.is_dbi:
                tool=Path(__file__).with_name("mtp_upload.ps1")
                subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-ExecutionPolicy","Bypass","-File",
                                str(tool),"-LocalFile",str(f),"-Target",rel],check=True,timeout=18)
            else:
                item=self.shell.NameSpace(tmp).ParseName(n[-1]);parent.CopyHere(item,0x414)
            self.wait(lambda:self.item(rel),"MTP staging timeout: "+rel)
            must(self.read(rel,len(data))==data, "New MTP data differs: "+rel)
    def move(self,src,dst,expected):
        a,b=parts(src),parts(dst);m=self.stat(src)
        must(a[:-1]==b[:-1] and m and not m.directory and self.item(dst) is None,"MTP rename precondition: "+src)
        must(digest(self.read(src,m.size))==expected, "Source changed before MTP rename: "+src)
        item=self.item(src)
        if item.Name.casefold()==a[-1].casefold(): target=b[-1]
        elif item.Name.casefold()==PurePosixPath(a[-1]).stem.casefold() and PurePosixPath(a[-1]).suffix.casefold()==PurePosixPath(b[-1]).suffix.casefold():
            target=PurePosixPath(b[-1]).stem
        else:
            # The caller always uses the original extension for staging and backup
            # names. Atmosphere only selects its exact build filename.
            raise ValueError("Unrecognized Shell hidden-extension rename: "+src)
        item.Name=target
        self.wait(lambda:self.item(dst) and self.item(src) is None,"MTP rename timeout: "+src)
        must(digest(self.read(dst,m.size))==expected, "Renamed MTP file differs")
    def retire(self,rel,expected,cap):
        must(digest(self.read(rel,cap))==expected, "Refusing to remove changed MTP file")
        folder=self.work/("removed-"+uuid.uuid4().hex);folder.mkdir()
        self.shell.NameSpace(str(folder)).MoveHere(self.item(rel),0x414)
        local=folder/parts(rel)[-1]
        self.wait(lambda: local.is_file() and self.item(rel) is None and digest(local.read_bytes())==expected,
                  "Could not archive transaction-owned MTP file: "+rel)
    def remove_empty(self,rel):
        item=self.item(rel)
        if item is None or not item.IsFolder or self.items(item.GetFolder): return
        folder=self.work/("empty-"+uuid.uuid4().hex);folder.mkdir()
        self.shell.NameSpace(str(folder)).MoveHere(item,0x414)
        self.wait(lambda:self.item(rel) is None and (folder/parts(rel)[-1]).is_dir(),"Could not archive empty diagnostic folder: "+rel)

