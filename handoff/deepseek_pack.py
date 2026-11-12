"""Package the RE4 handoff without game images, credentials, or device access."""
from pathlib import Path, PurePosixPath
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import zipfile
from datetime import datetime, timezone, timedelta

ROOT = Path(__file__).resolve().parents[1]
DEVKIT = 'RE4-CRM-P4R1-NoGame-DevKit.zip'
BASE_HASH = 'e4d4c65dc83c6aadf8ed5da8980dce1e23f405e4e7c57d01d41f99cbdbbef588'
EXTERNAL = Path(r'D:\xwechat_files\wxid_3xohrafhwz4n12_076d\msg\file\2026-11\RE4-CRM-P4R2-Test.zip')
EXTERNAL_HASH = '5e778a41162d86f9fc0619a573d9cfdc782cf0482928abcf9220d632db787ecb'
FINAL = Path('work/codex/crm-p4-r2-test/deployments/20261107-031118-ac81a7b8/p4r1-final-readback.json')
FINAL_HASH = 'efeef8439c6444ce90daef0ec1746a71a21d11dd7cc9f6e10631b3fe14ed144f'
TEXT = {'.py', '.ps1', '.s', '.md', '.txt', '.json', '.cpp', '.hpp', '.h', '.cmd', '.out', '.err', '.log'}
ALLOWED = TEXT | {'.ips'}
FORBIDDEN = {'.nsp', '.xci', '.nca', '.nso', '.npdm', '.elf', '.exe', '.keys', '.pem', '.pfx'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def checked_name(name):
    p = PurePosixPath(name)
    if p.is_absolute() or '..' in p.parts or '\\' in name or ':' in name:
        raise ValueError('Unsafe member name: ' + name)
    return p


def inspect_archive(path, expected):
    if sha(path.read_bytes()) != expected:
        raise ValueError('Unexpected archive identity: ' + path.name)
    with zipfile.ZipFile(path) as archive:
        if archive.testzip() is not None:
            raise ValueError('Corrupt archive: ' + path.name)
        for item in archive.infolist():
            p = checked_name(item.filename)
            if p.suffix.lower() in FORBIDDEN or p.name.lower() in {'prod.keys', 'title.keys', '.env'}:
                raise ValueError('Disallowed nested member: ' + item.filename)


VERIFY = r'''"""Read-only package integrity check. Run before extracting the baseline project."""
from pathlib import Path, PurePosixPath
import hashlib, json
root = Path(__file__).resolve().parent
index = json.loads((root / 'HANDOFF-INDEX.json').read_text(encoding='utf-8'))
for name, expected in index['files'].items():
    rel = PurePosixPath(name)
    if rel.is_absolute() or '..' in rel.parts or '\\' in name or ':' in name:
        raise SystemExit('Unsafe name: ' + name)
    path = (root / rel).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise SystemExit('Missing file: ' + name)
    data = path.read_bytes()
    if len(data) != expected['bytes'] or hashlib.sha256(data).hexdigest() != expected['sha256']:
        raise SystemExit('File changed: ' + name)
print('Verified', len(index['files']), 'files. No device operation was performed.')
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    stage, output = args.stage.resolve(), args.output.resolve()
    if stage.drive.lower() != 'd:' or output.drive.lower() != 'd:':
        raise ValueError('All output must be on D:')
    if stage.exists() or output.exists():
        raise ValueError('Choose new staging and output paths')
    inspect_archive(ROOT / 'outputs' / DEVKIT, BASE_HASH)
    inspect_archive(EXTERNAL, EXTERNAL_HASH)
    final_bytes = (ROOT / FINAL).read_bytes()
    if sha(final_bytes) != FINAL_HASH:
        raise ValueError('Rollback evidence changed')
    final = json.loads(final_bytes.decode('utf-8-sig'))
    for module in final['final_active_modules']:
        readback = ROOT / FINAL.parent / module['local_readback']
        data = readback.read_bytes()
        if sha(data) != module['sha256'] or len(data) != module['bytes']:
            raise ValueError('Rollback readback mismatch: ' + module['module'])

    stage.mkdir(parents=True)
    selected, excluded = {}, []

    def add_data(data, name, origin):
        checked_name(name)
        if name in selected:
            raise ValueError('Duplicate destination: ' + name)
        if Path(name).suffix.lower() in TEXT:
            for pattern in (rb'sk-[A-Za-z0-9_-]{24,}', rb'(?:SCT|sctp)[A-Za-z0-9]{24,}', rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'):
                if re.search(pattern, data):
                    raise ValueError('Possible credential; inspect without printing: ' + name)
        destination = stage / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
        selected[name] = {'bytes': len(data), 'sha256': sha(data), 'origin': origin}

    def add_file(source, name):
        add_data(source.read_bytes(), name, str(source))

    def add_tree(source, destination):
        for file in sorted(source.rglob('*')):
            if not file.is_file():
                continue
            rel = file.relative_to(source)
            if file.suffix.lower() not in ALLOWED or '__pycache__' in rel.parts:
                excluded.append(str(file))
                continue
            if not file.resolve().is_relative_to(source.resolve()):
                raise ValueError('Unexpected link: ' + str(file))
            add_file(file, destination + '/' + rel.as_posix())

    add_file(ROOT / 'outputs' / DEVKIT, 'baseline/' + DEVKIT)
    add_file(EXTERNAL, 'external/' + EXTERNAL.name)
    for source, name in [
        ('DEEPSEEK-HANDOFF.md', 'START-HERE.md'),
        ('DEEPSEEK-REQUIREMENTS.md', 'USER-REQUIREMENTS.md'),
        ('DEEPSEEK-BUG-TIMELINE.md', 'BUG-TIMELINE.md'),
        ('deepseek_pack.py', 'packaging/deepseek_pack.py'),
    ]:
        add_file(ROOT / 'handoff' / source, name)
    for name in ['COLLAB.md', 'VERSIONING.md', '.gitattributes', '.gitignore']:
        add_file(ROOT / name, 'latest/RE4/' + name)
    # 早期文档已移到 docs/history/，包内仍放在原来的根目录位置
    for name in ['HANDOFF-TO-CODEX.md', 'FINDINGS-camera-relative-movement.md', 'HOW-TO-GET-MAIN.md', 'PIPELINE-NOTES.md', 'STATUS.md']:
        add_file(ROOT / 'docs' / 'history' / name, 'latest/RE4/' + name)
    for area in ['crm-p4-r2-test', 'crm-p4-r2-fix', 'crm-p4-r2-fix2', 'crm-p4-r2-diag']:
        add_tree(ROOT / 'work/codex' / area, 'latest/RE4/work/codex/' + area)
        if (ROOT / 'mods' / area).is_dir():
            add_tree(ROOT / 'mods' / area, 'latest/RE4/mods/' + area)
    p4receipt = Path('work/codex/crm-p4-r1/deployments/20261107-000344-ac187cd3')
    add_tree(ROOT / p4receipt, 'latest/RE4/' + p4receipt.as_posix())
    add_tree(Path(r'D:\CodexWork\RE4-r2-input'), 'research/RE4-r2-input')
    for name in ['RE4-CRM-P4R2-Fix-SD.zip', 'RE4-CRM-P4R2-Fix2-SD.zip']:
        add_file(ROOT / 'outputs' / name, 'historical-packages/' + name)

    video_root = Path(r'D:\xwechat_files\wxid_3xohrafhwz4n12_076d\msg\video\2026-11')
    media = [
        (video_root / '6c134cc9b4cfb805bad1e023c2c6c679.mp4', '6–8 秒贴墙相机；用户要求避免大改整体视角。'),
        (video_root / '293b6b0d3b68bfc07c07e9ee91d73412.mp4', 'R6 解除瞄准后左下异常偏移，白点不可见。'),
        (video_root / '99384a7deba79a53ad7eb5e968fcf627.mp4', '用户纠正为解除瞄准末尾移动右杆触发瞬移；不是左杆。'),
        (video_root / '9381d8d733d6b03b2895243ab7f9de7b.mp4', '多种武器举枪手抖、镭射短暂错位，散弹枪近处右偏。'),
        (video_root / '9d74c88dc5fe394019266bd18463c5a4.mp4', 'R9 后手枪起手和瞄准取景参考，随后版本命名为 P4R1。'),
        (video_root / '45889b2ac27d81b12a67632a46cdcb0d.mp4', 'P4R1 开发期补充，举枪起手体感延迟等当前问题参考。'),
        (Path(r'D:\xwechat_files\wxid_3xohrafhwz4n12_076d\temp\RWTemp\2026-11\cd2ef684227eb6dfbd63eafdf614b6ef\7d623994fd6bbbc7aec90b3e5d3aa08f.png'), '外部 agent 的 Test 改动说明截图；其推测与通过声称需要独立验证。'),
        (Path(r'C:\Users\ADMINI~1\AppData\Local\Temp\codex-clipboard-b5fd319c-f3d2-4486-b869-c0ad8a5e5fd2.jpg'), '用户圈出的脚部穿模照片；后续已明确接受并暂不继续修复。'),
    ]
    media_index = []
    for path, note in media:
        present = path.is_file()
        name = 'media/' + path.name
        if present:
            add_file(path, name)
        media_index.append({'file': name, 'included': present, 'source': str(path), 'context': note})
    add_data(encoded(media_index), 'MEDIA-INDEX.json', 'User-provided files and conversation context')

    git_head = subprocess.check_output(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], text=True).strip()
    git_log = subprocess.check_output(['git', '-C', str(ROOT), 'log', '-30', '--format=%h %s'], encoding='utf-8')
    add_data(git_log.encode('utf-8'), 'history/COMMITS.txt', 'Local Git history; no author identities')
    state = {'project': str(ROOT), 'git_head_before_handoff': git_head, 'current_device_state': final,
             'diagnostic_state': 'removed', 'diagnostic_added_log_bytes': 0,
             'gameplay_after_rollback': 'not yet reported',
             'recipient_thread': '01a1b0e7-f0dd-71c1-b8fb-de8d84a57f28',
             'no_device_operation_during_packaging': True}
    add_data(encoded(state), 'CURRENT-STATE.json', 'Verified rollback evidence and current task state')
    add_data(VERIFY.encode('utf-8'), 'VERIFY-PACKAGE.py', 'Standard-library read-only verifier')
    index = {'created_at': datetime.now(timezone(timedelta(hours=8))).isoformat(),
             'purpose': 'RE4 P4R1 baseline and failed R2 attempts handed to the DEEPSEEK chat',
             'excluded': excluded, 'files': selected,
             'baseline_nested_files': 3101, 'baseline_sha256': BASE_HASH,
             'exclusions': ['game images and assets', 'credentials', 'system-wide configuration snapshots', 'bytecode and caches']}
    (stage / 'HANDOFF-INDEX.json').write_bytes(encoded(index))
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, 'x', zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for file in sorted(stage.rglob('*')):
            if file.is_file():
                archive.write(file, stage.name + '/' + file.relative_to(stage).as_posix())
    with zipfile.ZipFile(output) as archive:
        expected = {stage.name + '/' + name for name in selected} | {stage.name + '/HANDOFF-INDEX.json'}
        if set(archive.namelist()) != expected or archive.testzip() is not None:
            raise ValueError('Final archive inventory mismatch')
        for name, record in selected.items():
            data = archive.read(stage.name + '/' + name)
            if sha(data) != record['sha256'] or len(data) != record['bytes']:
                raise ValueError('Final ZIP mismatch: ' + name)
    release = {'archive': str(output), 'stage': str(stage), 'bytes': output.stat().st_size,
               'sha256': sha(output.read_bytes()), 'indexed_files': len(selected),
               'zip_members': len(selected) + 1, 'included_media': sum(m['included'] for m in media_index),
               'source_git_head': git_head, 'device_state': 'P4R1 restored',
               'verified_all_archive_members': True, 'delivery_status': 'ready'}
    (ROOT / 'handoff/deepseek-release.json').write_bytes(encoded(release))
    print(json.dumps(release, ensure_ascii=False))


if __name__ == '__main__':
    main()
