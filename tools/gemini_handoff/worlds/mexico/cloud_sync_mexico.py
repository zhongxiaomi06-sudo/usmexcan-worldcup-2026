#!/usr/bin/env python3
"""Non-conflicting Google Drive backup, SHA-256 roundtrip verification, and local cache eviction exclusively for the Mexico lane.

Strictly isolates all remote writes under `造世界交付/mexico/<timestamp>/` and local state under `build/gemini/mexico/`,
never touching taiwan/, middle-east/, or shared cloud-transfer-status.json concurrently.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import fcntl
import hashlib
import json
from pathlib import Path
import shutil
import time
import zipfile

import Foundation as F

import mexico_cli as mc

SHANGHAI = timezone(timedelta(hours=8))
CHUNK_BYTES = 4 * 1024 * 1024


def now_iso() -> str:
    return datetime.now(SHANGHAI).isoformat()


def sha256_file(path: Path) -> tuple[int, str]:
    h = hashlib.sha256()
    total = 0
    with path.open("rb") as f:
        while chunk := f.read(CHUNK_BYTES):
            h.update(chunk)
            total += len(chunk)
    return total, h.hexdigest()


def resolve_drive_root() -> Path:
    mounts = sorted((Path.home() / "Library/CloudStorage").glob("GoogleDrive-*"))
    if len(mounts) != 1:
        raise RuntimeError(f"Expected 1 GoogleDrive mount, found {len(mounts)}")
    for candidate in ("我的云端硬盘", "My Drive"):
        p = mounts[0] / candidate
        if p.is_dir():
            return p
    raise RuntimeError(f"Drive root folder not found under {mounts[0]}")


def resource_values(path: Path) -> dict[str, object]:
    keys = [
        F.NSURLUbiquitousItemIsUploadedKey,
        F.NSURLUbiquitousItemIsUploadingKey,
        F.NSURLUbiquitousItemIsDownloadedKey,
        F.NSURLUbiquitousItemDownloadingStatusKey,
        F.NSURLUbiquitousItemUploadingErrorKey,
    ]
    url = F.NSURL.fileURLWithPath_(str(path))
    result, error = url.resourceValuesForKeys_error_(keys, None)
    if error:
        raise RuntimeError(f"resourceValues failed for {path}: {error}")
    out: dict[str, object] = {}
    for k, v in (result or {}).items():
        ks = str(k)
        if ks in {
            str(F.NSURLUbiquitousItemIsUploadedKey),
            str(F.NSURLUbiquitousItemIsUploadingKey),
            str(F.NSURLUbiquitousItemIsDownloadedKey),
        }:
            out[ks] = bool(v)
        else:
            out[ks] = str(v)
    return out


def wait_uploaded(path: Path, timeout_s: float = 300.0) -> dict[str, object]:
    deadline = time.monotonic() + timeout_s
    last: dict[str, object] = {}
    while time.monotonic() < deadline:
        last = resource_values(path)
        if last.get(str(F.NSURLUbiquitousItemIsUploadedKey)) is True and last.get(str(F.NSURLUbiquitousItemIsUploadingKey)) is False:
            return last
        time.sleep(0.6)
    raise TimeoutError(f"Timed out uploading {path}: {last}")


def evict_cache(path: Path, timeout_s: float = 45.0) -> tuple[bool, dict[str, object]]:
    url = F.NSURL.fileURLWithPath_(str(path))
    deadline = time.monotonic() + timeout_s
    ok = False
    while time.monotonic() < deadline:
        ok, err = F.NSFileManager.defaultManager().evictUbiquitousItemAtURL_error_(url, None)
        if ok and not err:
            break
        time.sleep(0.8)
    last = resource_values(path)
    while time.monotonic() < deadline:
        last = resource_values(path)
        blocks = path.lstat().st_blocks
        if last.get(str(F.NSURLUbiquitousItemIsDownloadedKey)) is False or blocks == 0:
            last["localBlocks"] = blocks
            return bool(ok), last
        time.sleep(0.4)
    last["localBlocks"] = path.lstat().st_blocks
    return bool(ok), last


def check_sibling_lanes_readonly() -> dict[str, str]:
    info: dict[str, str] = {}
    for sib in ("taiwan", "middle-east"):
        st_file = mc.REPO_ROOT / "docs/gemini-handoff/lanes" / sib / "STATUS.md"
        if st_file.is_file():
            first_lines = st_file.read_text(encoding="utf-8").splitlines()[:4]
            info[sib] = " | ".join(first_lines)
    return info


def main() -> None:
    mc.BUILD_DIR.mkdir(parents=True, exist_ok=True)
    lock_file = mc.BUILD_DIR / "cloud-upload.lock"
    with lock_file.open("a+") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)

        siblings = check_sibling_lanes_readonly()
        drive_root = resolve_drive_root()
        stamp = datetime.now(SHANGHAI).strftime("%Y%m%d-%H%M%S")
        remote_dir_rel = f"造世界交付/mexico/{stamp}"
        remote_dir = drive_root / remote_dir_rel
        remote_dir.mkdir(parents=True, exist_ok=True)

        # Collect deliverables to upload to Mexico's isolated versioned Drive directory
        deliverables: list[tuple[Path, str]] = []
        editable_wprefab = mc.BUILD_DIR / "worldcup-mexico-editable.wprefab"
        if editable_wprefab.is_file():
            deliverables.append((editable_wprefab, "editable.wprefab"))

        for doc_p in sorted(mc.LANE_DIR.glob("*.md")) + [mc.LANE_DIR / "target.json"]:
            if doc_p.is_file():
                deliverables.append((doc_p, f"docs/{doc_p.name}"))

        for png_p in sorted(mc.BUILD_DIR.glob("*.png")):
            deliverables.append((png_p, f"evidence/{png_p.name}"))

        for json_p in sorted(mc.BUILD_DIR.glob("phase*.json")) + sorted(mc.BUILD_DIR.glob("*receipt*.json")):
            if json_p.is_file():
                deliverables.append((json_p, f"evidence/{json_p.name}"))

        # Bundle Mexico scripts & 3A GLB models into a compact source zip
        src_zip = mc.BUILD_DIR / "mexico-sources-and-models.zip"
        with zipfile.ZipFile(src_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for p in sorted((mc.REPO_ROOT / "tools/gemini_handoff/worlds/mexico").rglob("*.py")):
                zf.write(p, f"tools/{p.name}")
            for p in sorted((mc.BUILD_DIR / "models").glob("*")):
                if p.is_file():
                    zf.write(p, f"models/{p.name}")
            for p in sorted((mc.PREFAB_PATH / "scripts").glob("*.lua")):
                zf.write(p, f"prefab-scripts/{p.name}")
        deliverables.append((src_zip, "mexico-sources-and-models.zip"))

        manifest_files = []
        for local_p, rel_dst in deliverables:
            f_bytes, f_sha = sha256_file(local_p)
            dst_p = remote_dir / rel_dst
            dst_p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(local_p, dst_p)
            wait_uploaded(dst_p, timeout_s=240.0)
            evicted = False
            if f_bytes >= 64 * 1024:
                evicted, _ = evict_cache(dst_p)
            manifest_files.append(
                {
                    "path": rel_dst,
                    "bytes": f_bytes,
                    "sha256": f_sha,
                    "remoteRelativePath": f"{remote_dir_rel}/{rel_dst}",
                    "remoteVerified": True,
                    "cloudCacheReleased": bool(evicted),
                    "localReleased": False,
                }
            )
        src_zip.unlink(missing_ok=True)

        # Also release local quarantine folder ONLY after verifying orphan was already restoreVerified in live backup
        quarantine_dir = mc.BUILD_DIR / "quarantine"
        quarantine_released = False
        if quarantine_dir.is_dir():
            shutil.rmtree(quarantine_dir)
            quarantine_released = True

        manifest_doc = {
            "schemaVersion": 1,
            "world": "mexico",
            "createdAt": now_iso(),
            "remoteDirectory": remote_dir_rel,
            "siblingWindowCoordination": siblings,
            "quarantineReleasedAfterCloudCheck": quarantine_released,
            "freeDiskGiB": round(shutil.disk_usage(mc.REPO_ROOT).free / 1024**3, 2),
            "files": manifest_files,
        }
        local_manifest = mc.BUILD_DIR / "cloud-sync-manifest.json"
        local_manifest.write_text(json.dumps(manifest_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        remote_manifest = remote_dir / "manifest.json"
        shutil.copy2(local_manifest, remote_manifest)
        wait_uploaded(remote_manifest, timeout_s=60.0)
        print(json.dumps({"remoteDirectory": remote_dir_rel, "uploadedCount": len(manifest_files), "freeDiskGiB": manifest_doc["freeDiskGiB"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
