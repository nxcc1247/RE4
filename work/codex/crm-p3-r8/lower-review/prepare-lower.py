"""Build a private, ordinary R8 IPS candidate and a narrowly scoped merge diff."""
from pathlib import Path
import difflib
import shutil

HERE=Path(__file__).resolve().parent
SRC=HERE.parent
OUT=HERE/"candidate"


def replace(s,old,new):
    assert s.count(old)==1,(old,s.count(old))
    return s.replace(old,new)


def main():
    OUT.mkdir(exist_ok=True)
    for p in SRC.glob("*.S"):
        shutil.copyfile(p,OUT/p.name)
    for p in ("build_layout.py","build_patch.py","asm_util.py","build_r4_islands.py","build_ground_islands.py",
              "release_metadata_r8.py","r4-islands-audit.json","ground-islands.json","modules-r3.json",
              "moving-r3-compact-islands-audit.json","moving-r3-compact-islands-whitelist.json","r8-state-scan.json"):
        shutil.copyfile(SRC/p,OUT/p)
    patch=[]
    def change(name,func):
        original=(SRC/name).read_text(encoding="utf-8")
        candidate=func(original)
        (OUT/name).write_text(candidate,encoding="utf-8")
        patch.extend(difflib.unified_diff(original.splitlines(keepends=True),candidate.splitlines(keepends=True),
                    fromfile="a/"+name,tofile="b/"+name))
    def camera(s):
        s=replace(s,"    bl r6_rear_step\n","    bl r8_lower_manual_step\n")
        return replace(s,"    bl camera_r5_ease\n","    bl r8_lower_manual_ease\n")
    change("camera-p3.S",camera)
    change("aim-release.S",lambda s:replace(s,"r7_reentry_heading:\n    adrp x8, 0xb2c000\n    ldr w9, [x8, #0xc50]\n",
                        "r7_reentry_heading:\n    adrp x8, 0xb2c000\n    ldr w9, [x8, #0xc50]\n    tbnz w9, #7, r7_reentry_no\n"))
    change("camera-actions.S",lambda s:replace(s,"    ldr w10, [x9, #0x68]\n    cbz w10, r6_hold_no\n",
              "    ldr w10, [x9, #0x68]\n    cbnz w10, r8_hold_release_ready\n    ldr w10, [x8, #0xc50]\n"
              "    and w10, w10, #0x30\n    cmp w10, #0x30\n    b.ne r6_hold_no\nr8_hold_release_ready:\n"))
    change("build_layout.py",lambda s:replace(s,"SOURCE_FILES=MAIN_FILES","ISLAND_FILES.append('lower-manual.S')\nSOURCE_FILES=MAIN_FILES"))
    new=(HERE/"lower-manual.S").read_text(encoding="utf-8")
    (OUT/"lower-manual.S").write_text(new,encoding="utf-8")
    patch.extend(difflib.unified_diff([],new.splitlines(keepends=True),fromfile="/dev/null",tofile="b/lower-manual.S"))
    (HERE/"lower-manual.patch").write_bytes("".join(patch).encode())
    builder=(OUT/"build_patch.py").read_text(encoding="utf-8")
    builder=replace(builder,"OUT=P/'mods/crm-p3-r8'","OUT=O/'private-package'")
    builder=builder.replace("O.parent/'crm-p3/","P/'work/codex/crm-p3/").replace("O.parent/'crm-p3-r5/","P/'work/codex/crm-p3-r5/")
    builder=builder.replace("O.parent/'crm-p3-r7/","P/'work/codex/crm-p3-r7/").replace("O.parent/'crm-p3-r6/","P/'work/codex/crm-p3-r6/")
    (OUT/"build_patch.py").write_text(builder,encoding="utf-8")
    metadata=(OUT/"release_metadata_r8.py").read_text(encoding="utf-8")
    metadata=metadata.replace("Path(__file__).parent.parent/'crm-p3-r7/release-manifest.json'",
                              "Path(r'D:\\RE4\\work\\codex\\crm-p3-r7\\release-manifest.json')")
    (OUT/"release_metadata_r8.py").write_text(metadata,encoding="utf-8")


if __name__=="__main__":main()
