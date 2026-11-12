"""Write an applyable camera-only diff against the current integration workspace."""
from pathlib import Path
import difflib

HERE=Path(__file__).resolve().parent
R6=HERE.parents[1]/"crm-p3-r6"
INTEGRATION=HERE.parent
FILES=("camera-p3.S","camera-transition-core.S","camera-transition-wrappers.S","camera-actions.S",
       "wall-postcollision.S","camera-r4-final-publish-clearance.S","input-main-islands.S","aim-subsdk.S","pitch-sdk.S")
patch=[]
def diff(name,old,new):
    patch.extend(difflib.unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),
                                     fromfile=("a/"+name if old else "/dev/null"),tofile="b/"+name))
for name in FILES:
    diff(name,(R6/name).read_text(encoding="utf-8"),(HERE/"candidate"/name).read_text(encoding="utf-8"))
diff("aim-release.S","",(HERE/"aim-release.S").read_text(encoding="utf-8"))
name="build_layout.py"
old=(INTEGRATION/name).read_text(encoding="utf-8")
assert "SOURCE_FILES=" in old and "plan=build_r4_islands.allocate(ISLAND_FILES)" in old
new=old.replace("SOURCE_FILES=","ISLAND_FILES.append('aim-release.S')\nSOURCE_FILES=",1)
keys=("sa={'gyro_sdk_style'","ua={'r6_reload_ref_delta'")
assert all(k in new for k in keys)
new=new.replace(keys[0],"sa={'main_r7_camera_gate':isym['r7_camera_gate'],'gyro_sdk_style'",1)
new=new.replace(keys[1],"ua={'r7_reentry_offset':isym['r7_reentry_heading'],'r6_reload_ref_delta'",1)
diff(name,old,new)
name="build_patch.py"
old=(INTEGRATION/name).read_text(encoding="utf-8")
key="(0x11f70,'r6_vault_controller_join'"
assert old.count(key)==1
diff(name,old,old.replace(key,"(0x11f70,'r7_controller_join'"))
(HERE/"camera-delta.patch").write_bytes("".join(patch).encode("utf-8"))
