"""Create camera-only integration files from a supplied R6/R7 baseline.

Everything written by this script is inside camera-review. No production
source, builder, package, or device is modified.
"""
from pathlib import Path
import argparse
import shutil

HERE=Path(__file__).resolve().parent
R6=HERE.parents[1]/"crm-p3-r6"


def change(source,before,after,count=1):
    assert source.count(before)==count,(before,source.count(before))
    return source.replace(before,after)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",type=Path,default=R6)
    args=parser.parse_args()
    out=HERE/"candidate"
    out.mkdir(exist_ok=True)
    for path in args.source.glob("*.S"):
        shutil.copyfile(path,out/path.name)
    for name in ("build_r4_islands.py","build_ground_islands.py","asm_util.py","ground-islands.json",
                 "r4-islands-audit.json","moving-r3-compact-islands-audit.json","moving-r3-compact-islands-whitelist.json","modules-r3.json",
                 "release_metadata_r6.py","r6-state-scan.json"):
        p=args.source/name
        if p.exists():
            shutil.copyfile(p,out/name)
    shutil.copyfile(HERE/"aim-release.S",out/"aim-release.S")
    def transform(name,func):
        src=(args.source/name).read_text(encoding="utf-8")
        (out/name).write_text(func(src),encoding="utf-8")
    transform("camera-p3.S",lambda x:change(change(x,"    bl crm_gate\n","    bl r7_camera_gate\n",3 if x.count("    bl crm_gate\n")==3 else 2),
                "    bl camera_r5_prepare\n","    bl r7_release_prepare\n"))
    for name in ("wall-postcollision.S","camera-r4-final-publish-clearance.S"):
        transform(name,lambda x:change(x,"    bl crm_gate\n","    bl r7_camera_gate\n"))
    transform("pitch-sdk.S",lambda x:change(x,"pitch_gate_offset: .word main_crm_gate","pitch_gate_offset: .word main_r7_camera_gate"))
    def core(x):
        x=change(x,"    add x8, x8, #0xde0\n    str wzr, [x8, #0x68]",
                 "    add x8, x8, #0xde0\n    str xzr, [x8, #0x120]\n    str wzr, [x8, #0x68]")
        x=change(x,"r6_restore_clamp_pitch:\n    fmov s3, #0.375","r6_restore_clamp_pitch:\n    fmov s3, #1.0")
        x=change(x,"    tbz w8, #3, camera_r5_align_done\n",
                 "    tbnz w8, #5, r7_align_release\n    tbz w8, #3, camera_r5_align_done\nr7_align_release:\n")
        return change(x,"    fsub s7, s1, s7\n    b r6_ease_points",
                      "    fsub s7, s1, s7\n    str x30, [sp, #-16]!\n    bl r7_release_fov\n    ldr x30, [sp], #16\n    b r6_ease_points")
    transform("camera-transition-core.S",core)
    def wrappers(x):
        x=change(x,"    cbnz w13, camera_r5_class_hard\n    ldrb w8, [x1, #0x115]\n",
                 "    cbnz w13, camera_r5_class_hard\n    ldrb w8, [x1, #0x115]\n    cmp w8, #3\n    b.hi r7_class_active_player\n    b r7_classify_gun_press\nr7_class_active_player:\n")
        x=change(x,"    cmp w8, #0xA\n    b.ne camera_r5_class_aim\n",
                 "    cmp w8, #0xA\n    b.eq r7_class_chase\n    cbnz x11, camera_r5_class_free\n    b camera_r5_class_aim\nr7_class_chase:\n")
        return change(x,"    ldr w22, [x21, #0x50C]\n    bl crm_gate","    ldr w22, [x21, #0x50C]\n    bl r7_camera_gate")
    transform("camera-transition-wrappers.S",wrappers)
    def inputs(x):
        x=change(x,"cbnz x20, input_try_lock\n","cbnz x20, input_try_lock\nbl r7_lower_gate\ncbnz x0, input_try_lock\n")
        return change(x,"cbz x20, input_invalidate\n",
                      "cbnz x20, r7_input_ordinary\nb r7_input_camera_only\nr7_input_ordinary:\n")
    transform("input-main-islands.S",inputs)
    def aim(x):
        x=change(x,"aim_r6_seed_view:\n","aim_r6_seed_view:\n    mov x0, x20\n    mov x1, x21\n    ldr w16, aim_r7_reentry_offset\n    add x16, x19, x16\n    blr x16\n    cbnz w0, aim_r7_seed_ready\n")
        x=change(x,"    str s0, [x20, #0xb4]","aim_r7_seed_ready:\n    str s0, [x20, #0xb4]")
        return x+"\naim_r7_reentry_offset: .word r7_reentry_offset\n"
    transform("aim-subsdk.S",aim)
    transform("camera-actions.S",lambda x:change(x,"    cbnz x0, r6_hold_exit\n    bl crm_gate",
                                                "    cbnz x0, r6_hold_exit\n    bl r7_camera_gate"))
    def layout(x):
        x=change(x,"'preview-r6-main.S']","'preview-r6-main.S','aim-release.S']")
        x=change(x,"'main_crm_gate':isym['crm_gate']","'main_crm_gate':isym['crm_gate'],'main_r7_camera_gate':isym['r7_camera_gate']")
        return change(x,"ua={'r6_reload_ref_delta'","ua={'r7_reentry_offset':isym['r7_reentry_heading'],'r6_reload_ref_delta'")
    transform("build_layout.py",layout)
    def patch(x):
        x=change(x,"(0x11f70,'r6_vault_controller_join'","(0x11f70,'r7_controller_join'")
        x=change(x,"OUT=P/'mods/crm-p3-r6'","OUT=O/'private-package'")
        x=x.replace("O.parent/'crm-p3/","P/'work/codex/crm-p3/").replace("O.parent/'crm-p3-r5/","P/'work/codex/crm-p3-r5/")
        return x
    transform("build_patch.py",patch)
    print(out)


if __name__=="__main__":
    main()
