"""Stage exactly the four reviewed IPS files of the supplied P4R2 test ZIP."""
import argparse
import hashlib
import json
import re
import zipfile
from pathlib import Path

WORK = Path(__file__).resolve().parent
ROOT = WORK.parents[2]
BASE = ROOT / "mods/crm-p4-r1"
DEST = ROOT / "mods/crm-p4-r2-test"
BUILD = "RE4-CRM-P4R2-Test"
ARCHIVE_HASH = "5e778a41162d86f9fc0619a573d9cfdc782cf0482928abcf9220d632db787ecb"
BASE_HASH = "5179cb63de947adbf4988f2dec6a9145789bd95729d71088f164e4690250af4f"
RECEIPT_HASH = "27af7e2df53347ce03b3d8d17611779e6ca3382c80990795fe94e488acf872b5"
OLD_MANAGER_HASH = "1c06fde49f345dd9685ba6ae0aa85282650f0c58d021690bc2990fda526df288"
FLATS = {
    "main": ROOT / "game/main_102_flat.bin",
    "sdk": ROOT / "work/codex/crm-p3/gyro-sdk-flat.bin",
    "subsdk0": ROOT / "work/codex/crm-p3/gyro-subsdk0-flat.bin",
    "rtld": ROOT / "work/codex/crm-p3-r5/rtld-r3-flat.bin",
}
# Flat offsets and allocated lengths independently bounded by the pinned P4R1 release.
CAVES = {"main": (0x655FB0, 60, 0x656000), "sdk": (0x4E7F58, 164, 0x4E8000),
         "subsdk0": (0x341F54, 168, 0x342000)}
POINTS = {0x5D95A4, 0x5D95A8, 0x5D6358, 0x5D7114, 0x5D7198,
          0x5D7284, 0x4EB218, 0x530564, 0x290B1C}

def require(ok, message):
    if not ok:
        raise ValueError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def emit(path, data):
    if isinstance(data, dict):
        data = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        require(path.read_bytes() == data, f"Existing file differs: {path.name}")
    else:
        with path.open("xb") as dst:
            dst.write(data)

def patched(source, data):
    require(data[:5] == b"IPS32" and data[-4:] == b"EEOF", "Bad IPS32 framing")
    out = bytearray(source)
    pos, end, intervals = 5, len(data) - 4, []
    while pos < end:
        require(pos + 6 <= end, "Truncated record")
        off = int.from_bytes(data[pos:pos + 4], "big") - 0x100
        length = int.from_bytes(data[pos + 4:pos + 6], "big")
        pos += 6
        if length:
            require(pos + length <= end, "Truncated literal")
            value = data[pos:pos + length]
            pos += length
        else:
            require(pos + 3 <= end, "Truncated RLE")
            length = int.from_bytes(data[pos:pos + 2], "big")
            value = data[pos + 2:pos + 3] * length
            pos += 3
        require(length and 0 <= off < off + length <= len(source), "Out-of-range patch")
        intervals.append((off, off + length))
        out[off:off + length] = value
    intervals.sort()
    require(all(a[1] <= b[0] for a, b in zip(intervals, intervals[1:])), "Overlapping records")
    return out

def adapt_manager(modules, manifest_hash):
    original = BASE / "manage-crm-p4r1.ps1"
    require(sha(original.read_bytes()) == OLD_MANAGER_HASH, "Unexpected P4R1 manager")
    data = original.read_text(encoding="utf-8-sig")
    data = data.replace("crm-p4-r1\\deployments", "crm-p4-r2-test\\deployments")
    data = data.replace("P4R1", "P4R2-Test").replace("CRM4R1", "CRM4R2T")
    data = data.replace("P3R9", "P4R1").replace("R9", "P4R1")
    data = data.replace("55b4604bb67f9fec5ec335d72b0e380b15a6ef29360fda98965d557aacaad1b5", RECEIPT_HASH)
    data = data.replace("P3 main still active", "Test main still active").replace(
        "P3 active without", "Test active without").replace("Ambiguous P3 folder", "Ambiguous test folder")
    rows = ["$previousFiles=@{"]
    for m in modules:
        rows.append("    '%(name)s'=[pscustomobject]@{File='%(patch_file)s';"
                    "SHA256='%(patch_sha256)s';Bytes=%(patch_size)d}" % m)
    rows.append("}")
    data, count = re.subn(r"(?ms)^\$previousFiles=@\{.*?^\}", "\n".join(rows), data)
    require(count == 1, "Previous release table not found")
    old_rule = "$manifest.offline_verified -ne $true"
    require(data.count(old_rule) == 1, "Manager validation predicate changed")
    data = data.replace(old_rule, f"$manifest.payload_verified -ne $true -or $manifest.test_build -ne $true "
                                  f"-or $manifestHash -cne '{manifest_hash}'")
    data = data.replace("Manifest is not offline-verified for RE4 CRM P4R2-Test", "Test manifest identity mismatch")
    # Keep the inventory already read independently after activation. Reopening
    # MTP for another identical Status pass unnecessarily occupies the user's DBI.
    old_final = "    Assert-NewSet @(Inventory | Where-Object {$_.Active})"
    require(data.count(old_final) == 1, "Final inventory point missing")
    save_final = "Write-Atomic (Join-Path (Split-Path -Parent $script:receiptPath) 'post-install-status.json') (ConvertTo-Json -InputObject $final -Depth 6)"
    data = data.replace(old_final, "    $final=@(Inventory | Where-Object {$_.Active})\n"
                        "    Assert-NewSet $final\n    " + save_final)
    data = data.replace("            Assert-NewSet $active\n", "            Assert-NewSet $active\n"
                        "            $final=$active\n            " + save_final + "\n")
    return data.replace("\n", "\r\n").encode("utf-8-sig")

def prepare(archive):
    require(sha(archive.read_bytes()) == ARCHIVE_HASH, "External ZIP changed")
    require(sha((BASE / "manifest.json").read_bytes()) == BASE_HASH, "Unexpected P4R1 release")
    base = json.loads((BASE / "manifest.json").read_text(encoding="utf-8-sig"))
    modules, payloads, reports = [], {}, {}
    prefix = f"atmosphere/exefs_patches/{BUILD}/"
    with zipfile.ZipFile(archive) as z:
        require(len(set(z.namelist())) == len(z.namelist()) and z.testzip() is None, "Bad archive")
        require({n for n in z.namelist() if n.startswith("atmosphere/")} ==
                {prefix + m["patch_file"] for m in base["modules"]}, "Unexpected SD content")
        report = json.loads(z.read("source/p4r2-build.json").decode("utf-8-sig"))
        require(report["id"] == BUILD and report["base"] == base["id"], "Wrong target or base")
        edits = report["edits"]
        require(len(edits) == len(POINTS) and {int(e["flat"], 16) for e in edits} == POINTS, "Unexpected edits")
        for m in base["modules"]:
            name, leaf = m["name"], m["patch_file"]
            old_patch, new_patch = (BASE / leaf).read_bytes(), z.read(prefix + leaf)
            require(sha(old_patch) == m["patch_sha256"] and sha(new_patch) == report["sha256"][name], name)
            flat = FLATS[name].read_bytes()
            require(sha(flat) == m["source_flat_sha256"], f"Different original module: {name}")
            before, after = patched(flat, old_patch), patched(flat, new_patch)
            expected = before.copy()
            if name == "main":
                for edit in edits:
                    off = int(edit["flat"], 16)
                    old = int(edit["old"], 16).to_bytes(4, "little")
                    require(before[off:off + 4] == old, f"Wrong baseline word at {off:x}")
                    expected[off:off + 4] = int(edit["new"], 16).to_bytes(4, "little")
            if name in CAVES:
                off, count, limit = CAVES[name]
                decl = report["caves"][name]
                require(int(decl["at"], 16) == off and decl["added_bytes"] == count and
                        off + count <= limit and limit <= len(flat), f"Code range: {name}")
                require(not any(flat[off:off + count]) and not any(before[off:off + count]),
                        f"Allocation overlaps pre-existing code: {name}")
                require(any(after[off:off + count]), f"Missing new code: {name}")
                expected[off:off + count] = after[off:off + count]
            else:
                require(old_patch == new_patch, "Unexpected rtld change")
            require(expected == after, f"Patched image differs outside declared changes: {name}")
            modules.append(dict(name=name, module_id=m["module_id"], patch_file=leaf,
                                patch_sha256=sha(new_patch), patch_size=len(new_patch)))
            reports[name] = dict(flat_sha256=sha(flat), baseline_patched_sha256=sha(before),
                                 candidate_patched_sha256=sha(after))
            payloads[leaf] = new_patch
    manifest = dict(schema_version=1, id=BUILD, base=base["id"], title_id=base["title_id"],
                    archive_sha256=ARCHIVE_HASH, baseline_manifest_sha256=BASE_HASH,
                    test_build=True, payload_verified=True, hardware_verified=False, modules=modules)
    manifest_data = (json.dumps(manifest, indent=2) + "\n").encode()
    manager = adapt_manager(base["modules"], sha(manifest_data))
    for leaf, data in payloads.items():
        emit(DEST / leaf, data)
    emit(DEST / "manifest.json", manifest_data)
    emit(WORK / "manage-test.ps1", manager)
    emit(WORK / "payload-verification.json", dict(archive_sha256=ARCHIVE_HASH, baseline_receipt_sha256=RECEIPT_HASH,
         manifest_sha256=sha(manifest_data), manager_sha256=sha(manager), reviewed_main_edits=len(POINTS),
         added_code_bytes={n:s[1] for n,s in CAVES.items()}, modules=reports, third_party_code_executed=False))
    print(f"{BUILD}: 4 module identities checked, nine edits and three allocations reproduced; " +
          f"manifest {sha(manifest_data)}, manager {sha(manager)}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    prepare(parser.parse_args().zip)
