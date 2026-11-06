"""Execute actual supplied IPS at the camera-return and fire hooks. No Switch or MTP access."""
from pathlib import Path
from types import SimpleNamespace
import argparse, functools, hashlib, importlib.util, json, math, struct, sys
sys.dont_write_bytecode = True
WORK = Path(__file__).resolve().parent
ROOT = Path("D:/RE4")
P4 = ROOT / "work/codex/crm-p4-r1"
sys.path[:0] = [str(ROOT/"work/codex/pydeps"), str(ROOT/"tools")]
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE, UcError
from unicorn import arm64_const as ar
from ips_patch import parse_ips

NAMES = ("main", "sdk","subsdk0","rtld")
ORIGINALS = {"main":ROOT/"game/main_102_flat.bin", "sdk":ROOT/"work/codex/crm-p3/gyro-sdk-flat.bin",
             "subsdk0":ROOT/"work/codex/crm-p3/gyro-subsdk0-flat.bin","rtld":ROOT/"work/codex/crm-p3-r5/rtld-r3-flat.bin"}
BASE_MAN = json.loads((ROOT/"mods/crm-p4-r1/manifest.json").read_bytes())
ROWS = {m["name"]:m for m in BASE_MAN["modules"]}
SYMS = {n:json.loads((P4/f"integrated-{n}-symbols.json").read_bytes()) for n in NAMES}
def load(name, path):
    s = importlib.util.spec_from_file_location(name,path)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m
def sha(data):
    return hashlib.sha256(data).hexdigest()
def package(directory, symbol_path=None):
    patched, patches, hashes = {}, {}, {}
    for name in NAMES:
        f = ORIGINALS[name].read_bytes()
        assert sha(f)==ROWS[name]["source_flat_sha256"]
        raw = (directory / ROWS[name]["patch_file"]).read_bytes()
        kind, chunks = parse_ips(raw)
        assert kind=="IPS32"
        edits = [(k-0x100,v) for k,v in chunks]
        result = bytearray(f)
        for k,v in edits:
            assert 0<=k<k+len(v)<=len(f)
            result[k:k+len(v)] = v
        patched[name],patches[name],hashes[name] = bytes(result),edits,sha(raw)
    symbols=dict(SYMS)
    if symbol_path:
        symbols["main"]=json.loads(symbol_path.read_bytes())
    return SimpleNamespace(patched=patched,patches=patches,symbols=symbols,meta={"patch_sha256":hashes},manifest=BASE_MAN)
def vector(a,b):
    return tuple(y-x for x,y in zip(a,b))
def near(a,b,tol=.1):
    return all(math.isfinite(v) and abs(v-w)<tol for v,w in zip(a,b))
def transform(m,p):
    return tuple(sum(a*b for a,b in zip(row[:3],p))+row[3] for row in m)
def hit_fraction(frm,to,planes):
    hits=[]
    for axis,cut in planes:
        delta=to[axis]-frm[axis]
        if delta:
            t=(cut-frm[axis])/delta
            if 0<=t<=1: hits.append(t)
    return min(hits) if hits else None
def solved_eye(matrix,close,eye,planes):
    start, end = transform(matrix,close), transform(matrix,eye)
    # Native frustum clearance intentionally represented by the analytic 40-unit inset.
    slices=[(ax,c+(40 if start[ax]>c else -40)) for ax,c in planes]
    t=hit_fraction(start,end,slices)
    return eye if t is None else tuple(x+t*(y-x) for x,y in zip(close,eye))
def round_page(n):
    return (n+0xfff)&~0xfff
def reg(n):
    return getattr(ar,"UC_ARM64_REG_X"+str(n)) if n<29 else (ar.UC_ARM64_REG_FP if n==29 else ar.UC_ARM64_REG_LR)
EYE=(-583.,1889.,-835.)
CLOSE=(-260.,1630.,-130.)
TARGET=(-65.,1340.,1480.)
REST=((1,0,0,5000.),(0,1,0,100.),(0,0,1,-3000.))
IDENT=((1,0,0,0.),(0,1,0,0.),(0,0,1,0.))

class WallRun:
    """Native camera call + original P4R1 postcollision code + test extension.
    Only actor gates and the room ray use controlled results. The matrix transform executes natively.
    """
    def __init__(self,pkg,base):
        self.b=base
        self.symbols=pkg.symbols["main"]
        self.sbase=base+0x4000000
        self.ubase=base+0x8000000
        self.stack=base+0x3000000+0x8000
        self.p=base+0x2000000
        self.u=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
        for name,address in (("main",base),("sdk",self.sbase),("subsdk0",self.ubase)):
            blob=pkg.patched[name]
            self.u.mem_map(address,round_page(max(len(blob),0x1280000 if name=="main" else 0)))
            self.u.mem_write(address,blob)
        self.u.mem_map(self.stack-0x8000,0x10000)
        self.u.mem_map(self.p,0x10000)
        self.u.hook_add(UC_HOOK_CODE,self.step)
    def write(self,address,fmt,*values):
        self.u.mem_write(address,struct.pack("<"+fmt,*values))
    def read(self,address,fmt):
        return struct.unpack("<"+fmt,self.u.mem_read(address,struct.calcsize("<"+fmt)))
    def step(self,u,pc,size,userdata):
        rel=pc-self.b
        if rel in (0x19ce4,):
            self.returned=True;u.emu_stop();return
        def ret(value=None):
            if value is not None:u.reg_write(reg(0),value)
            u.reg_write(ar.UC_ARM64_REG_PC,u.reg_read(ar.UC_ARM64_REG_LR))
        gates={self.symbols["r7_camera_gate"]:"free",self.symbols["r6_vault_gate"]:"vault",self.symbols["r8_view_identity"]:"held"}
        if rel in gates:
            which=gates[rel];self.calls.append(which)
            if self.mode.startswith("actual-"):
                return
            if which=="held" and self.mode=="foreign":
                ret(self.p+0x100)
            else:
                ret(self.p if self.mode==which else 0)
        if rel==0x279a30:self.calls.append("matrix")
        if rel==0x10940:
            self.calls.append("ray")
            coordinates=[struct.unpack("<f",struct.pack("<I",u.reg_read(ar.UC_ARM64_REG_S0+i)))[0] for i in range(6)]
            a,b=coordinates[:3],coordinates[3:]
            fraction=hit_fraction(a,b,self.planes) if self.forced_hit is None else self.forced_hit
            if fraction is not None:
                p=[x+fraction*(y-x) for x,y in zip(a,b)]
                self.write(u.reg_read(reg(0)),"3f",*p)
            for i in range(8):u.reg_write(ar.UC_ARM64_REG_Q0+i,int.from_bytes(b"\xaa"*16,"little"))
            ret(int(fraction is not None))
    def run(self,name,mode,planes,eye=EYE,close=CLOSE,mtx=REST,alter=None,sub=True,sdk=True,forced_hit=None,poison=False):
        self.u.mem_write(self.stack-0x200,b"\x00"*0x500)
        self.u.mem_write(self.b+0xb2c740,b"\x00"*0x8b0)
        hold=mode in ("held","foreign","actual-held","actual-foreign")
        self.u.mem_write(self.p,b"\x00"*0x10000)
        self.write(self.p+0x114,"H",0x600 if hold else 0x100)
        if mode.startswith("actual-"):
            game,control,gun=self.p+0x4000,self.p+0x1000,self.p+0x2000
            self.write(self.b+0x113b398,"Q",self.p)
            self.write(self.b+0xb1ae08,"Q",game)
            self.write(self.b+0x124ec50,"Q",16 if hold else 0)
            self.write(self.b+0x113176c,"B",0xA)
            self.write(game+0x28,"B",3)
            self.write(game+0x5020,"I",0x10001)
            self.write(self.p+0x938,"Q",control)
            self.write(control+0x38,"Q",gun)
            self.write(gun+0x3f8,"Q",self.p if mode!="actual-foreign" else self.p+0x100)
            self.write(self.b+0x1265a28,"Q",self.b+0x31cc60)
        if poison:
            self.u.mem_write(self.stack-0x180,struct.pack("<I",0x7fc12345)*(0x180//4))
        self.planes,self.mode,self.forced_hit=planes,mode,forced_hit
        self.calls=[];self.returned=False
        native=tuple(alter) if alter is not None else solved_eye(mtx,close,eye,planes)
        for offset,values in ((8,native),(0x14,TARGET),(0x28,eye),(0x34,close),(0x40,TARGET)):
            self.write(self.stack+offset,"3f",*values)
        for i,row in enumerate(mtx):self.write(self.stack+0x58+i*16,"4f",*row)
        self.write(self.b+0xb2c7a0,"Q",self.sbase+0x4e7960 if sdk else 0)
        self.write(self.b+0xb2c7a8,"Q",self.ubase+0x3418cc if sub else 0)
        self.write(self.b+0xb2c744,"I",1);self.write(self.b+0xb2c748,"Q",self.p)
        self.write(self.b+0xb2c7e8,"Q",self.sbase+0x4e7960)
        self.u.reg_write(ar.UC_ARM64_REG_SP,self.stack)
        self.u.reg_write(ar.UC_ARM64_REG_FPSR,0x08000081)
        expected={}
        for i in range(19,30):
            expected[i]=self.p if i==20 else 0xcafe0000+i
            self.u.reg_write(reg(i),expected[i])
        preserved=[0xfefefe0000+i for i in range(8,16)]
        for i,v in zip(range(8,16),preserved):self.u.reg_write(ar.UC_ARM64_REG_D0+i,v)
        error=None
        try:self.u.emu_start(self.b+0x19ce0,self.b+0x19ce8,count=20000)
        except UcError as exc:error=f"{exc} at {self.u.reg_read(ar.UC_ARM64_REG_PC):#x}"
        e,t=self.read(self.stack+8,"3f"),self.read(self.stack+0x14,"3f")
        def safe(vals):return [round(v,5) if math.isfinite(v) else str(v) for v in vals]
        abi= self.u.reg_read(ar.UC_ARM64_REG_SP)==self.stack and all(self.u.reg_read(reg(i))==v for i,v in expected.items()) and all(self.u.reg_read(ar.UC_ARM64_REG_D0+i)==v for i,v in zip(range(8,16),preserved)) and self.u.reg_read(ar.UC_ARM64_REG_LR)==self.b+0x19ce4
        output=dict(test=name,mode=mode,eye=safe(e),native=safe(native),target=safe(t),calls=self.calls,returned=self.returned,error=error,abi=abi,
                    fpsr_restored=self.u.reg_read(ar.UC_ARM64_REG_FPSR)==0x08000081,
                    finite=all(math.isfinite(v) for v in e+t),keeps_view=near(vector(e,t),vector(eye,TARGET)),
                    eye_is_native=near(e,native),target_is_native=near(t,TARGET),depth_preserved=near(e[1:],eye[1:]),
                    replay=struct.pack("<I",self.u.reg_read(ar.UC_ARM64_REG_S1))==struct.pack("<f",e[0]))
        return output
def walls(pkg,base):
    r=WallRun(pkg,base);scenes=[]
    def case(name,mode,planes,checks,**kw):
        row=r.run(name,mode,planes,**kw)
        flags=[k for k in checks if not row[k]]
        row["failures"]=flags+[k for k,ok in (("return",row["returned"]),("finite",row["finite"]),("abi",row["abi"]),("s1_replay",row["replay"])) if not ok]
        scenes.append(row)
    right=[(0,4600.)];rear=[(2,-3500.)];corner=right+rear
    case("open-aim","held",[],["eye_is_native","target_is_native"])
    case("side-wall-aim","held",right,["depth_preserved","keeps_view"])
    case("fourth-lane-nan","held",rear,["keeps_view"],poison=True)
    for x in (-510.,-465.,-420.,-375.,-335.):
        case("sliding-wall-depth-"+str(int(x)),"held",[(0,5000.+x)],["depth_preserved","keeps_view"])
    case("back-wall-aim","held",rear,["keeps_view"])
    case("two-walls-aim","held",corner,["keeps_view"])
    case("pure-depth-collision","held",[(2,-300.)],["keeps_view"],
         eye=(0.,400.,-400.),close=(0.,250.,-50.),mtx=IDENT)
    case("normal-walking-wall","free",right,["eye_is_native","keeps_view"])
    case("vault-wall","vault",right,["eye_is_native","keeps_view"])
    case("native-owner-held","actual-held",right,["depth_preserved","keeps_view"])
    case("native-owner-swapped","actual-foreign",right,["eye_is_native","target_is_native"])
    case("native-owner-walking","actual-free",right,["eye_is_native","keeps_view"])
    case("protected-action-wall","none",right,["eye_is_native","target_is_native"])
    case("wrong-player-wall","foreign",right,["eye_is_native","target_is_native"])
    case("missing-submodule","held",right,["eye_is_native","target_is_native"],sub=False)
    case("missing-sdk-only","held",right,["eye_is_native","target_is_native"],sdk=False)
    # The native original can report initial contact at a wall even on a 0/near-zero segment.
    # Aim at x=1,y=0,z=0, solved Eye.x equals close.x=0 so the extra ray has identical endpoints.
    case("coincident-endpoint-hit","held",[],["eye_is_native","target_is_native"],eye=(1.,0.,0.),close=(0.,0.,0.),alter=(0.,0.,0.),mtx=IDENT,forced_hit=0.)
    case("subnormal-length","held",[],["eye_is_native","target_is_native"],eye=(1.,1e-24,0.),close=(0.,0.,0.),alter=(0.,0.,0.),mtx=IDENT,forced_hit=0.)
    case("nonfinite-ray-hit","held",right,["eye_is_native","target_is_native","fpsr_restored"],forced_hit=float("nan"))
    case("out-of-range-hit-near","held",right,["keeps_view","fpsr_restored"],forced_hit=-.25)
    case("out-of-range-hit-far","held",right,["keeps_view","fpsr_restored"],forced_hit=1.25)
    for r in scenes:
        if r["test"] in ("back-wall-aim","two-walls-aim") and (r["eye"][2] < -500.1 or r["eye"][2]>-130.):
            r["failures"].append("eye_outside_near_wall")
        if r["test"] in ("normal-walking-wall","native-owner-walking","vault-wall") and "ray" in r["calls"]:r["failures"].append("non_aim_extra_ray")
        if r["test"]=="out-of-range-hit-near" and not near(r["eye"],CLOSE):r["failures"].append("fraction_below_zero")
        if r["test"]=="out-of-range-hit-far" and not near(r["eye"],(r["native"][0],EYE[1],EYE[2])):r["failures"].append("fraction_above_one")
    return scenes

def fire_trace(pkg):
    # Exercise P4R1's actual draw/fire/joint fixture with the candidate IPS used as its release.
    hd=P4/"aim-review"
    sys.path.insert(0,str(hd))
    fmod=load("p4r2_actual_fire_driver",hd/"hand-firing-test.py")
    fmod.V="p4r1";fmod.h.official10=lambda:pkg
    outs=[]
    for key in ("wep01","wep07","wep11"):
        eye=(150.,1750.,-2400.);tilt=-.32
        direction=(0.,math.sin(tilt),math.cos(tilt));wall=1100.
        f=fmod.Fire(key,1.,eye,direction,wall)
        initial=f.entry()
        first=None; rows=[];events=[]
        def obs(u,pc,size,data):
            if pc in (0x4eb218,0x4fa8d8,0x4fc914,0x530564,0x54ff34):
                events.append((f.elapsed,hex(pc),f.val(0xb2cd20+0x6c)))
        f.u.hook_add(UC_HOOK_CODE,obs)
        for i in range(38):
            f.sensor(200+i,0.,0.)
            f.trigger=first is not None and i+1==first+1
            f.input_step()
            q=f.frames[-1];hit=fmod.cast(q,wall)
            if hit is not None and first is None:first=i+1
            rows.append((i+1,q["state"],fmod.h.p["read3"](f,f.bone(10)+0x80),fmod.h.p["read3"](f,f.bone(16)+0x80)))
        after=[v for v in events if v[1]=="0x530564"]
        all_finite=all(math.isfinite(x) for row in rows for joint in row[2:] for x in joint)
        outs.append(dict(weapon=key,downward_pitch=tilt,first_laser_frame=first,actual_projectile_traces=len(f.shots),actual_damage_queries=f.damage,
                         fire_hook_visits=len(after),fired_after_laser=bool(f.shots and first),finite_joints=all_finite,
                         poses=[[i,list(r),list(l)] for i,state,r,l in rows],events=events))
    return outs

def compare_fire(reference_path, traces):
    reference=json.loads(reference_path.read_bytes())["fire"]
    baseline={r["weapon"]:r for r in reference}
    results=[]
    for row in traces:
        old=baseline[row["weapon"]]
        flags=[]
        for name in ("first_laser_frame","actual_projectile_traces","actual_damage_queries","fire_hook_visits"):
            if row[name]!=old[name]:flags.append(name)
        delta=max(math.dist(now[j],prior[j])
                  for now,prior in zip(row["poses"],old["poses"],strict=True) for j in (1,2))
        if delta>0.001:flags.append("hand_trajectory")
        if [list(event) for event in row["events"]] != old["events"]:flags.append("solver_or_render_trace")
        results.append({"weapon":row["weapon"],"max_hand_world_unit_delta":delta,"differences":flags})
    return results

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("bundle",type=Path);p.add_argument("--output",type=Path,required=True);p.add_argument("--with-fire",action="store_true");p.add_argument("--allow-baseline-failures",action="store_true");p.add_argument("--main-symbols",type=Path);p.add_argument("--fire-reference",type=Path)
    a=p.parse_args();pkg=package(a.bundle,a.main_symbols)
    report=dict(modules=pkg.meta["patch_sha256"],scope="Unicorn actual ARM64, native matrix transform, original final caller. Actor classification and room ray are controlled. Real rooms need Switch.",wall_cases={hex(base):walls(pkg,base) for base in (0x100000000,0x7100000000)})
    if a.with_fire:report["fire"]=fire_trace(pkg)
    failures=[(address,row["test"],row["failures"]) for address,cases in report["wall_cases"].items() for row in cases if row["failures"]]
    if a.with_fire:
        failures += [("fire",f["weapon"],"fire publication") for f in report["fire"] if not (f["fired_after_laser"] and f["finite_joints"] and f["actual_damage_queries"])]
    if a.fire_reference:
        report["fire_vs_test"]=compare_fire(a.fire_reference,report["fire"])
        failures += [("fire",r["weapon"],r["differences"]) for r in report["fire_vs_test"] if r["differences"]]
    report["failures"]=failures
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(dict(output=str(a.output),failed=failures),ensure_ascii=True))
    if failures and not a.allow_baseline_failures:raise SystemExit(1)

