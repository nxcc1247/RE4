# 早期 C 系列（2026-11-05，已停用）

CRM-P1 之前的单项实验和调研笔记，原来散放在 `work/codex/` 根目录。C1~C3 已全部停用，后续版本不依赖这里的任何文件。

| 文件 | 内容 |
| --- | --- |
| `prepare_turn_probe.py`、`build_c1_ips32.py` | C1：前进转向符号补丁的规格和 IPS 构建 |
| `build_c2_pointer_gate.py` | C2：玩家指针门 |
| `build_c3_camera_sign.py` | C3：镜头水平方向符号 |
| `deploy_c*_mtp.ps1`、`disable_c*_mtp.ps1`、`backup_c1_mtp.ps1` | C1~C3 通过 MTP 部署、停用、备份 |
| `camera_evidence.py`、`capture_movement_gate_evidence.py`、`scan_input_refs.py` | 镜头、移动门、输入引用的反汇编取证 |
| `camera-yaw-next.md`、`detached-camera-design.md`、`movement-gate-next.md`、`input-consumers.md` | 镜头和输入的调研笔记，CRM-P3 的设计文档引用过 |

**脚本里的路径故意没改。** 这些脚本仍然读写 `D:\RE4\work\codex\` 下未进 git 的产物（`pydeps`、`mtp-c*-20261105`、`C1-forward-turn-sign.json` 等），那些文件还在原来的位置，所以从这里运行照样能找到。`COLLAB.md` 历史日志里提到这些文件时写的是旧位置，现在都在本目录。
