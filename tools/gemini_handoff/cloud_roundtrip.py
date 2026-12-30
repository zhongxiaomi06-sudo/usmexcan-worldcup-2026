"""Verify Google Drive File Provider transfers, restores, cache eviction, controlled release, and handoff doc sync."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time
import zipfile
import Foundation as F

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs/gemini-handoff"
STATE = DOC / "cloud-transfer-status.json"
RELEASED_PATH = DOC / "cloud-released-files.json"
CLEANED_CACHES_PATH = DOC / "cleaned-caches.json"
CANDIDATES_PATH = DOC / "cloud-candidates.csv"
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
        raise RuntimeError(f"Expected exactly one GoogleDrive mount, found {len(mounts)}")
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
        F.NSURLUbiquitousItemDownloadingErrorKey,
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
    transient_since: float | None = None
    while time.monotonic() < deadline:
        last = resource_values(path)
        if last.get(str(F.NSURLUbiquitousItemIsUploadedKey)) is True and last.get(str(F.NSURLUbiquitousItemIsUploadingKey)) is False:
            return last
        err = last.get(str(F.NSURLUbiquitousItemUploadingErrorKey))
        if err:
            err_s = str(err)
            if ("4099" in err_s or "-1004" in err_s or "invalidated" in err_s) and (transient_since is None or time.monotonic() - transient_since < 60.0):
                transient_since = transient_since or time.monotonic()
                time.sleep(1.5)
                continue
            raise RuntimeError(f"Upload error for {path}: {err}")
        transient_since = None
        time.sleep(0.5)
    raise TimeoutError(f"Timed out waiting for upload of {path}; last={last}")


def evict_cache(path: Path, timeout_s: float = 60.0) -> tuple[bool, dict[str, object]]:
    url = F.NSURL.fileURLWithPath_(str(path))
    deadline = time.monotonic() + timeout_s
    last_err = None
    success = False
    while time.monotonic() < deadline:
        success, error = F.NSFileManager.defaultManager().evictUbiquitousItemAtURL_error_(url, None)
        if not error and success:
            break
        last_err = error
        time.sleep(1.0)
    else:
        if last_err:
            raise RuntimeError(f"Evict failed for {path}: {last_err}")

    last = resource_values(path)
    while time.monotonic() < deadline:
        last = resource_values(path)
        blocks = path.lstat().st_blocks
        if last.get(str(F.NSURLUbiquitousItemIsDownloadedKey)) is False or blocks == 0:
            last["localBlocks"] = blocks
            return bool(success), last
        time.sleep(0.3)
    last["localBlocks"] = path.lstat().st_blocks
    return bool(success), last


def download_and_verify(path: Path, expected_bytes: int, expected_sha256: str, timeout_s: float = 300.0) -> dict[str, object]:
    url = F.NSURL.fileURLWithPath_(str(path))
    ok, err = F.NSFileManager.defaultManager().startDownloadingUbiquitousItemAtURL_error_(url, None)
    if err or not ok:
        raise RuntimeError(f"startDownloading failed for {path}: {err}")
    deadline = time.monotonic() + timeout_s
    last: dict[str, object] = {}
    while time.monotonic() < deadline:
        last = resource_values(path)
        dl_err = last.get(str(F.NSURLUbiquitousItemDownloadingErrorKey))
        if dl_err:
            raise RuntimeError(f"Download error for {path}: {dl_err}")
        status = last.get(str(F.NSURLUbiquitousItemDownloadingStatusKey))
        ready = last.get(str(F.NSURLUbiquitousItemIsDownloadedKey)) is True or status == str(F.NSURLUbiquitousItemDownloadingStatusCurrent)
        if ready and (expected_bytes == 0 or path.lstat().st_blocks > 0):
            break
        time.sleep(0.4)
    else:
        raise TimeoutError(f"Timed out downloading {path}; last={last}")

    restored_bytes, restored_sha = sha256_file(path)
    matched = restored_bytes == expected_bytes and restored_sha == expected_sha256
    return {
        "downloadStatus": last,
        "restoredBytes": restored_bytes,
        "restoredSha256": restored_sha,
        "matched": matched,
    }


def roundtrip_verify_file(src: Path | None, remote_path: Path, expected_bytes: int, expected_sha256: str, timeout_s: float = 600.0) -> dict[str, object]:
    if src is not None:
        remote_path.parent.mkdir(parents=True, exist_ok=True)
        need_copy = True
        if remote_path.exists():
            try:
                cur_status = resource_values(remote_path)
                if cur_status.get(str(F.NSURLUbiquitousItemIsUploadedKey)) is True and remote_path.lstat().st_size == expected_bytes:
                    need_copy = False
            except Exception:
                need_copy = True
        if need_copy:
            shutil.copy2(src, remote_path)

    uploaded_status = wait_uploaded(remote_path, timeout_s=timeout_s)
    time.sleep(1.0)
    evicted_ok, after_evict = evict_cache(remote_path)
    evict_cleared = after_evict.get(str(F.NSURLUbiquitousItemIsDownloadedKey)) is False or after_evict.get("localBlocks") == 0
    if not evicted_ok or not evict_cleared:
        raise RuntimeError(f"Cache eviction did not clear local download state for {remote_path}: {after_evict}")

    dl_info = download_and_verify(remote_path, expected_bytes, expected_sha256, timeout_s=timeout_s)
    if not dl_info["matched"]:
        raise RuntimeError(f"Restore mismatch for {remote_path}: {dl_info}")

    re_evict_ok, final_status = evict_cache(remote_path)
    final_cleared = final_status.get(str(F.NSURLUbiquitousItemIsDownloadedKey)) is False or final_status.get("localBlocks") == 0
    return {
        "remoteVerified": True,
        "downloadVerified": True,
        "restoreVerified": True,
        "cloudCacheReleased": bool(re_evict_ok and final_cleared),
        "restoredBytes": dl_info["restoredBytes"],
        "restoredSha256": dl_info["restoredSha256"],
        "uploadedStatus": uploaded_status,
        "finalCloudStatus": final_status,
    }


def upload_and_evict(src: Path, remote_path: Path, timeout_s: float = 300.0) -> tuple[int, str, bool]:
    src_bytes, src_sha = sha256_file(src)
    remote_path.parent.mkdir(parents=True, exist_ok=True)
    need_copy = True
    if remote_path.exists() and remote_path.lstat().st_size == src_bytes:
        try:
            st = resource_values(remote_path)
            if st.get(str(F.NSURLUbiquitousItemIsUploadedKey)) is True:
                need_copy = False
        except Exception:
            need_copy = True
    if need_copy:
        shutil.copy2(src, remote_path)
    wait_uploaded(remote_path, timeout_s=timeout_s)
    evicted_ok = True
    if src_bytes >= 64 * 1024:
        evicted_ok, _ = evict_cache(remote_path)
    return src_bytes, src_sha, evicted_ok


def cmd_probe() -> int:
    drive_root = resolve_drive_root()
    state = json.loads(STATE.read_text(encoding="utf-8"))
    relative = Path(state["destinationRelative"])
    if relative.is_absolute() or ".." in relative.parts or relative.parts[:2] != ("造世界交付", "handoff"):
        raise RuntimeError(f"Unexpected destination: {relative}")
    folder = drive_root / relative

    for record in state["stagedFiles"]:
        path = folder / record["name"]
        if path.parent != folder or not path.exists():
            raise RuntimeError(f"Missing staged cloud file: {path}")
        observed = wait_uploaded(path, timeout_s=60.0)
        record["providerStatus"] = observed
        record["remoteVerified"] = True
        if record["name"] == "cloud-roundtrip-probe.bin":
            info = roundtrip_verify_file(None, path, int(record["bytes"]), record["sha256"], timeout_s=90.0)
            record["cacheEvictionRequested"] = True
            record["afterEviction"] = info["finalCloudStatus"]
            record["restoredBytes"] = info["restoredBytes"]
            record["restoredSha256"] = info["restoredSha256"]
            record["downloadVerified"] = info["downloadVerified"]
            record["restoreVerified"] = info["restoreVerified"]
            record["cloudCacheReleased"] = info["cloudCacheReleased"]

    state["checkedAt"] = now_iso()
    state["remoteVerified"] = all(r.get("remoteVerified") for r in state["stagedFiles"])
    probe = next(r for r in state["stagedFiles"] if r["name"] == "cloud-roundtrip-probe.bin")
    state["restoreVerified"] = bool(probe.get("restoreVerified"))
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "remoteVerified": state["remoteVerified"],
        "restoreVerified": state["restoreVerified"],
        "probeRestoredSha256": probe.get("restoredSha256"),
        "cloudCacheReleased": probe.get("cloudCacheReleased"),
    }, ensure_ascii=False, indent=2))
    return 0 if state["restoreVerified"] else 75


def load_released() -> dict[str, object]:
    if RELEASED_PATH.exists():
        return json.loads(RELEASED_PATH.read_text(encoding="utf-8"))
    return {"schemaVersion": 1, "updatedAt": now_iso(), "files": {}}


def save_released(data: dict[str, object]) -> None:
    data["updatedAt"] = now_iso()
    RELEASED_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def update_candidates_csv(released_map: dict[str, object]) -> None:
    if not CANDIDATES_PATH.exists():
        return
    with CANDIDATES_PATH.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    fieldnames = list(rows[0].keys()) if rows else []
    if not rows:
        return
    if "localReleased" not in fieldnames:
        fieldnames.append("localReleased")
    if "remoteRelativePath" not in fieldnames:
        fieldnames.append("remoteRelativePath")
    for row in rows:
        rec = released_map.get(row["path"])
        if rec:
            row["cloudUploadVerified"] = "true" if rec.get("remoteVerified") else "false"
            row["restoreVerified"] = "true" if rec.get("restoreVerified") else "false"
            row["safeToRelease"] = "true" if rec.get("localReleased") else "false"
            row["localReleased"] = "true" if rec.get("localReleased") else "false"
            row["remoteRelativePath"] = str(rec.get("remoteRelativePath", ""))
        else:
            row.setdefault("localReleased", "false")
            row.setdefault("remoteRelativePath", "")
    with CANDIDATES_PATH.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def iter_tier1_release_items() -> list[tuple[str, Path, str, str]]:
    """Return strictly audited local redundant/archive files: (world, local_path, remote_rel, rationale)."""
    stamp = "20261118-archive"
    items: list[tuple[str, Path, str, str]] = []

    # 1. Mexico early backup zips + unreferenced high-poly tpose glb
    for rel in [
        "build/fresh-world/backups/worldcup-district.zip",
        "build/fresh-world/backups/worldcup-district-final.zip",
        "build/fresh-world/assets/kimi-player-home-tpose.glb",
    ]:
        p = ROOT / rel
        if p.is_file():
            items.append(("mexico", p, f"造世界交付/mexico/{stamp}/{p.relative_to(ROOT / 'build/fresh-world').as_posix()}", "historical-backup-or-replaced-master"))

    # 2. Taiwan heavy raw GIS/DEM/video/audio sources (already extracted into output/ and .srt)
    tw_sources = ROOT / "build/taiwan-gis/sources"
    for rel in [
        "build/taiwan-gis/sources/taiwan-latest-free.gpkg.zip",
        "build/taiwan-gis/sources/osm/taiwan.gpkg",
        "build/taiwan-gis/sources/production-notes.mp4",
        "build/taiwan-gis/sources/production-notes-audio.wav",
        "build/taiwan-gis/sources/production-notes-audio.m4a",
    ]:
        p = ROOT / rel
        if p.is_file():
            items.append(("taiwan", p, f"造世界交付/taiwan/{stamp}/{p.relative_to(ROOT / 'build/taiwan-gis').as_posix()}", "extracted-raw-gis-or-media"))
    if (tw_sources / "copernicus").is_dir():
        for tif in sorted((tw_sources / "copernicus").glob("*.tif")):
            items.append(("taiwan", tif, f"造世界交付/taiwan/{stamp}/{tif.relative_to(ROOT / 'build/taiwan-gis').as_posix()}", "extracted-copernicus-dem"))

    # 3. Middle East large video & oversized master glb (>64MiB platform cap; optimized runtime glbs retained)
    for rel in [
        "build/joker-street/reference/source.mp4",
        "build/joker-street/assets/joker-master.glb",
    ]:
        p = ROOT / rel
        if p.is_file():
            items.append(("middle-east", p, f"造世界交付/middle-east/{stamp}/{p.relative_to(ROOT / 'build/joker-street').as_posix()}", "extracted-video-or-oversized-master"))

    # 4. All Blender automatic previous-save .blend1 backups (only when primary .blend exists)
    for b1 in sorted((ROOT / "build").rglob("*.blend1")):
        if not b1.with_suffix(".blend").is_file():
            continue
        rel = b1.relative_to(ROOT).as_posix()
        if rel.startswith("build/fresh-world/"):
            w = "mexico"
        elif rel.startswith("build/taiwan-gis/"):
            w = "taiwan"
        elif rel.startswith("build/joker-street/"):
            w = "middle-east"
        else:
            continue
        items.append((w, b1, f"造世界交付/{w}/{stamp}/blend1/{b1.relative_to(ROOT / 'build').as_posix()}", "blender-auto-backup-blend1"))

    return items


def archive_legacy_build_dirs(drive_root: Path, released_data: dict[str, object]) -> list[dict[str, object]]:
    """Archive legacy build/ validation dirs from Oct 2026 as per-dir ZIPs, roundtrip verify, then release."""
    legacy_dirs = [
        "modeling-comparison", "motion-verified", "playtest-motion", "full-match",
        "blender-diagnostics", "kimi-vscode-acceptance", "official-mcp-validation",
        "weather-verified", "weather-repro", "kimi-mcp-validation", "mcp",
        "ningbo-university", "review-covers", "variant-a", "variant-1mod",
        "world-cup", "structure-validation",
    ]
    stamp = "20261118-archive"
    tmp_dir = ROOT / "build/gemini/tmp-legacy-zips"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    results = []
    try:
        for dname in legacy_dirs:
            src_dir = ROOT / "build" / dname
            zip_name = f"legacy-build-{dname}.zip"
            remote_rel = f"造世界交付/handoff/legacy-builds/{stamp}/{zip_name}"
            remote_path = drive_root / remote_rel
            if not src_dir.is_dir():
                if f"build/{dname}" not in released_data.get("legacyDirs", {}) and remote_path.exists():
                    wait_uploaded(remote_path, timeout_s=120.0)
                    evict_cache(remote_path)
                    url = F.NSURL.fileURLWithPath_(str(remote_path))
                    F.NSFileManager.defaultManager().startDownloadingUbiquitousItemAtURL_error_(url, None)
                    for _ in range(300):
                        rv = resource_values(remote_path)
                        if (rv.get(str(F.NSURLUbiquitousItemIsDownloadedKey)) is True or rv.get(str(F.NSURLUbiquitousItemDownloadingStatusKey)) == str(F.NSURLUbiquitousItemDownloadingStatusCurrent)) and remote_path.lstat().st_blocks > 0:
                            break
                        time.sleep(0.4)
                    z_bytes, z_sha = sha256_file(remote_path)
                    with zipfile.ZipFile(remote_path) as z:
                        assert z.testzip() is None
                        raw_bytes = sum(i.file_size for i in z.infolist() if not i.is_dir())
                        file_count = sum(1 for i in z.infolist() if not i.is_dir())
                    evict_ok, _ = evict_cache(remote_path)
                    rec = {
                        "world": "legacy",
                        "path": f"build/{dname}",
                        "rawBytes": raw_bytes,
                        "fileCount": file_count,
                        "archiveZipBytes": z_bytes,
                        "sha256": z_sha,
                        "remoteRelativePath": remote_rel,
                        "remoteVerified": True,
                        "downloadVerified": True,
                        "restoreVerified": True,
                        "cloudCacheReleased": bool(evict_ok),
                        "localReleased": True,
                        "rationale": "legacy-october-experiment-dir",
                        "releasedAt": now_iso(),
                    }
                    released_data.setdefault("legacyDirs", {})[f"build/{dname}"] = rec
                    save_released(released_data)
                    print(json.dumps({"backfilledLegacyDir": dname, "rawMiB": round(raw_bytes / 1024**2, 2), "restoreVerified": True}, ensure_ascii=False), flush=True)
                continue
            tmp_zip = tmp_dir / zip_name
            file_count = 0
            raw_bytes = 0
            with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED) as z:
                for p in sorted(src_dir.rglob("*")):
                    if p.is_file() and not p.is_symlink():
                        raw_bytes += p.stat().st_size
                        file_count += 1
                        z.write(p, p.relative_to(ROOT / "build").as_posix())
            z_bytes, z_sha = sha256_file(tmp_zip)
            timeout = max(180.0, z_bytes / (256 * 1024))
            info = roundtrip_verify_file(tmp_zip, remote_path, z_bytes, z_sha, timeout_s=timeout)
            tmp_zip.unlink()
            if info["restoreVerified"]:
                shutil.rmtree(src_dir)
            rec = {
                "world": "legacy",
                "path": f"build/{dname}",
                "rawBytes": raw_bytes,
                "fileCount": file_count,
                "archiveZipBytes": z_bytes,
                "sha256": z_sha,
                "remoteRelativePath": remote_rel,
                "remoteVerified": True,
                "downloadVerified": True,
                "restoreVerified": bool(info["restoreVerified"]),
                "cloudCacheReleased": bool(info["cloudCacheReleased"]),
                "localReleased": bool(info["restoreVerified"]),
                "rationale": "legacy-october-experiment-dir",
                "releasedAt": now_iso(),
            }
            released_data.setdefault("legacyDirs", {})[f"build/{dname}"] = rec
            save_released(released_data)
            results.append(rec)
            print(json.dumps({"archivedLegacyDir": dname, "rawMiB": round(raw_bytes / 1024**2, 2), "restoreVerified": rec["restoreVerified"]}, ensure_ascii=False), flush=True)
    finally:
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)
    return list(released_data.get("legacyDirs", {}).values())


def clean_whisper_caches() -> dict[str, object]:
    """Remove third-party HuggingFace Whisper cache & Whisper pip packages after transcription (.srt preserved)."""
    srt = ROOT / "build/taiwan-gis/sources/he-yi-dang-gui.ai-zh.srt"
    if not srt.is_file():
        raise RuntimeError("Missing transcribed .srt; refusing to clean Whisper caches")

    removed = []
    freed_bytes = 0

    models_dir = ROOT / "build/taiwan-gis/models"
    if models_dir.is_dir():
        b = sum(p.stat().st_size for p in models_dir.rglob("*") if p.is_file() and not p.is_symlink())
        shutil.rmtree(models_dir)
        freed_bytes += b
        removed.append({"path": "build/taiwan-gis/models", "bytes": b, "source": "HuggingFace Systran/faster-whisper-base"})

    py_dir = ROOT / "build/taiwan-gis/python"
    whisper_pkgs = [
        "onnxruntime", "onnxruntime-1.32.0.dist-info",
        "av", "av-19.0.2.dist-info",
        "tokenizers", "tokenizers-0.23.0.dist-info",
        "hf_xet", "hf_xet-1.8.0.dist-info",
        "huggingface_hub", "huggingface_hub-2.4.0.dist-info",
        "ctranslate2", "ctranslate2-4.9.0.dist-info",
        "faster_whisper", "faster_whisper-1.2.1.dist-info",
    ]
    if py_dir.is_dir():
        for name in list(py_dir.iterdir()):
            if name.name in whisper_pkgs or any(name.name.startswith(p + "-") and name.name.endswith(".dist-info") for p in ["onnxruntime", "av", "tokenizers", "hf_xet", "huggingface_hub", "ctranslate2", "faster_whisper"]):
                if name.is_dir():
                    b = sum(p.stat().st_size for p in name.rglob("*") if p.is_file() and not p.is_symlink())
                    shutil.rmtree(name)
                else:
                    b = name.stat().st_size
                    name.unlink()
                freed_bytes += b
                removed.append({"path": f"build/taiwan-gis/python/{name.name}", "bytes": b, "source": "PyPI Whisper transcription dependency"})

    record = {
        "cleanedAt": now_iso(),
        "preservedTranscript": "build/taiwan-gis/sources/he-yi-dang-gui.ai-zh.srt",
        "freedBytes": freed_bytes,
        "freedMiB": round(freed_bytes / 1024**2, 2),
        "items": removed,
        "note": "Public third-party HuggingFace model & PyPI wheels only; GIS packages (pyogrio/rasterio/pyproj/shapely/numpy/PIL) preserved.",
    }
    if CLEANED_CACHES_PATH.exists():
        prev = json.loads(CLEANED_CACHES_PATH.read_text(encoding="utf-8"))
        prev_items = {x["path"]: x for x in prev.get("items", [])}
        for x in removed:
            prev_items[x["path"]] = x
        record["items"] = list(prev_items.values())
        record["freedBytes"] = sum(x["bytes"] for x in record["items"])
        record["freedMiB"] = round(record["freedBytes"] / 1024**2, 2)
    CLEANED_CACHES_PATH.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return record


def cmd_archive_release() -> int:
    drive_root = resolve_drive_root()
    released_data = load_released()
    released_files: dict[str, dict[str, object]] = released_data.setdefault("files", {})

    # Free public third-party Whisper model & pip wheels first so disk headroom rises safely.
    whisper_info = clean_whisper_caches()
    print(json.dumps({"cleanedWhisperMiB": whisper_info["freedMiB"]}, ensure_ascii=False), flush=True)

    manifests_dir = DOC / "manifests"
    manifests_dir.mkdir(parents=True, exist_ok=True)
    legacy_recs = archive_legacy_build_dirs(drive_root, released_data)
    if legacy_recs:
        m_leg = {"schemaVersion": 1, "world": "legacy-builds", "createdAt": now_iso(), "files": legacy_recs}
        m_local = manifests_dir / "legacy-builds-released-manifest.json"
        m_local.write_text(json.dumps(m_leg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        m_remote = drive_root / "造世界交付/handoff/legacy-builds/20261118-archive/manifest.json"
        shutil.copy2(m_local, m_remote)
        wait_uploaded(m_remote, timeout_s=60.0)
        save_released(released_data)

    # Process verified individual releases from smallest to largest to maximize disk headroom.
    items = sorted(iter_tier1_release_items(), key=lambda x: x[1].stat().st_size)
    manifests_by_world: dict[str, list[dict[str, object]]] = {}
    for world, local_path, remote_rel, rationale in items:
        rel_repo = local_path.relative_to(ROOT).as_posix()
        src_bytes, src_sha = sha256_file(local_path)
        remote_path = drive_root / remote_rel
        timeout = max(180.0, src_bytes / (256 * 1024))
        info = roundtrip_verify_file(local_path, remote_path, src_bytes, src_sha, timeout_s=timeout)
        if not info["restoreVerified"]:
            raise RuntimeError(f"Refusing to release unverified file: {rel_repo}")
        local_path.unlink()
        rec = {
            "world": world,
            "path": rel_repo,
            "bytes": src_bytes,
            "sha256": src_sha,
            "remoteRelativePath": remote_rel,
            "remoteVerified": True,
            "downloadVerified": True,
            "restoreVerified": True,
            "cloudCacheReleased": bool(info["cloudCacheReleased"]),
            "localReleased": True,
            "rationale": rationale,
            "releasedAt": now_iso(),
        }
        released_files[rel_repo] = rec
        manifests_by_world.setdefault(world, []).append(rec)
        save_released(released_data)
        print(json.dumps({"released": rel_repo, "MiB": round(src_bytes / 1024**2, 2), "sha256": src_sha[:12]}, ensure_ascii=False), flush=True)

    # Write per-world manifests to Drive and docs/gemini-handoff/manifests/ from full released state
    all_by_world: dict[str, list[dict[str, object]]] = {}
    for rec in released_files.values():
        all_by_world.setdefault(str(rec["world"]), []).append(rec)
    for world, recs in all_by_world.items():
        m_doc = {
            "schemaVersion": 1,
            "world": world,
            "createdAt": now_iso(),
            "files": sorted(recs, key=lambda x: str(x["path"])),
        }
        m_local = manifests_dir / f"{world}-released-manifest.json"
        m_local.write_text(json.dumps(m_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        m_remote = drive_root / f"造世界交付/{world}/20261118-archive/manifest.json"
        m_remote.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(m_local, m_remote)
        wait_uploaded(m_remote, timeout_s=60.0)

    save_released(released_data)
    update_candidates_csv(released_files)

    # Update cloud-transfer-status.json summary
    state = json.loads(STATE.read_text(encoding="utf-8"))
    total_released_bytes = sum(r["bytes"] for r in released_files.values()) + sum(r["rawBytes"] for r in released_data.get("legacyDirs", {}).values())
    state["checkedAt"] = now_iso()
    state["localReleased"] = len(released_files) > 0
    state["archiveSummary"] = {
        "releasedFilesCount": len(released_files),
        "releasedLegacyDirsCount": len(released_data.get("legacyDirs", {})),
        "releasedBytesFromCloudVerified": total_released_bytes,
        "cleanedThirdPartyCacheBytes": whisper_info["freedBytes"],
        "freeDiskGiB": round(shutil.disk_usage(ROOT).free / 1024**3, 2),
    }
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(state["archiveSummary"], ensure_ascii=False, indent=2))
    return 0


def wait_uploaded_batch(paths: list[Path], timeout_s: float = 600.0) -> None:
    pending = list(paths)
    deadline = time.monotonic() + timeout_s
    transient_since: dict[Path, float] = {}
    while pending and time.monotonic() < deadline:
        next_pending = []
        for p in pending:
            rv = resource_values(p)
            if rv.get(str(F.NSURLUbiquitousItemIsUploadedKey)) is True and rv.get(str(F.NSURLUbiquitousItemIsUploadingKey)) is False:
                transient_since.pop(p, None)
                continue
            err = rv.get(str(F.NSURLUbiquitousItemUploadingErrorKey))
            if err:
                err_s = str(err)
                if "4099" in err_s or "-1004" in err_s or "invalidated" in err_s:
                    ts = transient_since.setdefault(p, time.monotonic())
                    if time.monotonic() - ts < 60.0:
                        next_pending.append(p)
                        continue
                raise RuntimeError(f"Upload error for {p}: {err}")
            next_pending.append(p)
        pending = next_pending
        if pending:
            time.sleep(0.5)
    if pending:
        raise TimeoutError(f"Timed out waiting for {len(pending)} uploads; first={pending[0]}")


def cmd_backup_live() -> int:
    """Back up live author sources, wprefabs, and active project configs to Drive as verified snapshots without deleting local files."""
    drive_root = resolve_drive_root()
    stamp = "20261118-live-snapshot"
    skip_tokens = ("chrome-gui", "session.json", "cookie", "oauth", "token", "auth-", "qr.", "qrcode", "__pycache__", ".ds_store")

    world_sources: dict[str, list[tuple[Path, str, str]]] = {"mexico": [], "taiwan": [], "middle-east": []}
    repo_subs = [
        ("mexico", "build/fresh-world"),
        ("mexico", "exported"),
        ("mexico", "assets"),
        ("taiwan", "build/taiwan-gis/output"),
        ("taiwan", "build/taiwan-gis/work"),
        ("taiwan", "build/taiwan-gis/sources"),
        ("middle-east", "build/joker-street"),
    ]
    for w, sub in repo_subs:
        base = ROOT / sub
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*")):
            if not p.is_file() or p.is_symlink():
                continue
            rel = p.relative_to(ROOT).as_posix()
            if any(x in rel.lower() for x in skip_tokens) or rel.endswith(".pyc"):
                continue
            world_sources[w].append((p, f"repo/{rel}", rel))

    projects = {
        "mexico": ("project-44aee3bf-f547-4cc1-92fd-a6ea8d689451", "workspace_86cm0r4z", ["worldcup-mexico"]),
        "taiwan": ("project-cc19042d-cf6c-4f9a-b336-8ff4c94af843", "workspace_v9ufj7r1", ["taiwan-island", "taiwan-island-collision-fix", "taiwan-shop-interiors", "taiwan-shop-nodes"]),
        "middle-east": ("project-2190a2ac-0d38-42ce-95d1-3125e9174e2c", "workspace_1g9ek2je", ["tel_aviv_reference"]),
    }
    awc_projects = Path.home() / "Library/Application Support/AI World Creator/projects"
    for w, (proj_id, ws_id, prefabs) in projects.items():
        proj_root = awc_projects / proj_id
        if not proj_root.is_dir():
            continue
        for fname in ["project.json", "world-config.json", "scene.data"]:
            fp = proj_root / fname
            if fp.is_file():
                world_sources[w].append((fp, f"creator-project/{fname}", f"$AWC_PROJECTS/{proj_id}/{fname}"))
        scripts_dir = proj_root / "scripts"
        if scripts_dir.is_dir():
            for p in sorted(scripts_dir.rglob("*")):
                if p.is_file() and not p.is_symlink() and not p.name.startswith("."):
                    rel_s = p.relative_to(scripts_dir).as_posix()
                    world_sources[w].append((p, f"creator-project/scripts/{rel_s}", f"$AWC_PROJECTS/{proj_id}/scripts/{rel_s}"))
        for pf in prefabs:
            pf_dir = proj_root / "ai-sessions" / ws_id / "wprefabs" / pf
            if pf_dir.is_dir():
                for p in sorted(pf_dir.rglob("*")):
                    if p.is_file() and not p.is_symlink() and not p.name.startswith("."):
                        rel_p = p.relative_to(pf_dir).as_posix()
                        world_sources[w].append((p, f"creator-project/wprefabs/{pf}/{rel_p}", f"$AWC_PROJECTS/{proj_id}/ai-sessions/{ws_id}/wprefabs/{pf}/{rel_p}"))

    tmp_dir = ROOT / "build/gemini/tmp-live-zips"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    local_manifests = ROOT / "build/gemini/manifests"
    local_manifests.mkdir(parents=True, exist_ok=True)
    summary_dir = DOC / "manifests"
    summary_dir.mkdir(parents=True, exist_ok=True)
    summary: dict[str, dict[str, object]] = {}

    try:
        for w, entries in world_sources.items():
            zip_name = f"{w}-live-backup.zip"
            tmp_zip = tmp_dir / zip_name
            file_records: list[dict[str, object]] = []
            raw_total = 0
            with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED) as z:
                for src, arc_name, label in entries:
                    b, sha = sha256_file(src)
                    raw_total += b
                    z.write(src, arc_name)
                    file_records.append({"sourcePath": label, "archivePath": arc_name, "bytes": b, "sha256": sha})

            z_bytes, z_sha = sha256_file(tmp_zip)
            remote_rel = f"造世界交付/{w}/{stamp}/{zip_name}"
            remote_path = drive_root / remote_rel
            timeout = max(240.0, z_bytes / (256 * 1024))
            info = roundtrip_verify_file(tmp_zip, remote_path, z_bytes, z_sha, timeout_s=timeout)
            tmp_zip.unlink()

            # Also upload key browsable preview/wprefab files directly alongside the snapshot ZIP
            browsable: list[dict[str, object]] = []
            direct_picks = [
                (src, arc_name, label)
                for src, arc_name, label in entries
                if src.name.endswith(".wprefab") or src.name in {"world-preview.md", "worldcup-map-outline-design.md", "overview-current.png", "six-shop-clean-runtime.png", "awc-full-stadium.png"}
            ]
            if direct_picks:
                staged_direct = []
                for src, arc_name, label in direct_picks:
                    b, sha = sha256_file(src)
                    dr_rel = f"造世界交付/{w}/{stamp}/key-files/{Path(arc_name).name}"
                    dr_path = drive_root / dr_rel
                    dr_path.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dr_path)
                    staged_direct.append((dr_path, dr_rel, label, b, sha))
                wait_uploaded_batch([x[0] for x in staged_direct], timeout_s=180.0)
                for dr_path, dr_rel, label, b, sha in staged_direct:
                    if b >= 256 * 1024:
                        evict_cache(dr_path)
                    browsable.append({"sourcePath": label, "remoteRelativePath": dr_rel, "bytes": b, "sha256": sha, "remoteVerified": True})

            manifest_doc = {
                "schemaVersion": 1,
                "world": w,
                "backupKind": "live-author-and-repo-sources-retained-locally",
                "createdAt": now_iso(),
                "archiveZip": {
                    "remoteRelativePath": remote_rel,
                    "bytes": z_bytes,
                    "sha256": z_sha,
                    "remoteVerified": True,
                    "downloadVerified": True,
                    "restoreVerified": bool(info["restoreVerified"]),
                    "cloudCacheReleased": bool(info["cloudCacheReleased"]),
                    "localReleased": False,
                },
                "rawFileCount": len(file_records),
                "rawTotalBytes": raw_total,
                "browsableKeyFiles": browsable,
                "files": file_records,
            }
            m_local = local_manifests / f"{w}-live-backup-manifest.json"
            m_local.write_text(json.dumps(manifest_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            m_remote = drive_root / f"造世界交付/{w}/{stamp}/manifest.json"
            shutil.copy2(m_local, m_remote)
            wait_uploaded(m_remote, timeout_s=60.0)

            summary[w] = {
                "rawFileCount": len(file_records),
                "rawTotalMiB": round(raw_total / 1024**2, 2),
                "archiveZipRemoteRelativePath": remote_rel,
                "archiveZipBytes": z_bytes,
                "archiveZipSha256": z_sha,
                "remoteVerified": True,
                "restoreVerified": bool(info["restoreVerified"]),
                "cloudCacheReleased": bool(info["cloudCacheReleased"]),
                "localReleased": False,
                "browsableKeyFileCount": len(browsable),
                "fullManifestLocal": m_local.relative_to(ROOT).as_posix(),
                "fullManifestRemote": f"造世界交付/{w}/{stamp}/manifest.json",
            }
            print(json.dumps({"world": w, **summary[w]}, ensure_ascii=False), flush=True)
    finally:
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)

    summary_doc = {
        "schemaVersion": 1,
        "createdAt": now_iso(),
        "localSourcesRetained": True,
        "worlds": summary,
    }
    (summary_dir / "live-backup-summary.json").write_text(json.dumps(summary_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"liveBackupSummary": summary, "freeDiskGiB": round(shutil.disk_usage(ROOT).free / 1024**3, 2)}, ensure_ascii=False, indent=2))
    return 0


def sync_docs_to_drive(create_snapshot: bool = True) -> dict[str, object]:
    import package
    import validate

    package.main()
    validate.main()

    drive_root = resolve_drive_root()
    latest_dir = drive_root / "造世界交付/handoff/latest"
    latest_dir.mkdir(parents=True, exist_ok=True)

    manifest = json.loads((DOC / "package-manifest.json").read_text(encoding="utf-8"))
    files_to_sync: list[tuple[Path, str]] = [(ROOT / rec["path"], rec["path"]) for rec in manifest["files"]]
    for extra in [
        "docs/gemini-handoff/gemini-three-world-handoff.zip",
        "docs/gemini-handoff/package-manifest.json",
        "docs/gemini-handoff/package-sha256.txt",
    ]:
        files_to_sync.append((ROOT / extra, extra))

    desired_rels = {rel for _, rel in files_to_sync}
    for existing in sorted(latest_dir.rglob("*"), reverse=True):
        if existing.is_file():
            rel = existing.relative_to(latest_dir).as_posix()
            if rel not in desired_rels:
                existing.unlink()
        elif existing.is_dir():
            try:
                existing.rmdir()
            except OSError:
                pass

    copied = 0
    synced_paths: list[Path] = []
    for src, rel in files_to_sync:
        dst = latest_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        src_bytes, src_sha = sha256_file(src)
        need_copy = True
        if dst.exists() and dst.lstat().st_size == src_bytes:
            try:
                if resource_values(dst).get(str(F.NSURLUbiquitousItemIsDownloadedKey)) is True:
                    _, dst_sha = sha256_file(dst)
                    if dst_sha == src_sha:
                        need_copy = False
            except Exception:
                pass
        if need_copy:
            shutil.copy2(src, dst)
            copied += 1
        synced_paths.append(dst)

    for dst in synced_paths:
        wait_uploaded(dst, timeout_s=120.0)

    snapshot_rel = None
    if create_snapshot:
        stamp = datetime.now(SHANGHAI).strftime("%Y%m%d-%H%M%S")
        snapshot_rel = f"造世界交付/handoff/snapshots/{stamp}"
        snap_dir = drive_root / snapshot_rel
        snap_dir.mkdir(parents=True, exist_ok=True)
        for name in ("gemini-three-world-handoff.zip", "package-manifest.json", "package-sha256.txt"):
            src = DOC / name
            dst = snap_dir / name
            shutil.copy2(src, dst)
            wait_uploaded(dst, timeout_s=120.0)

    sync_receipt = {
        "syncedAt": now_iso(),
        "latestRelative": "造世界交付/handoff/latest",
        "snapshotRelative": snapshot_rel,
        "syncedFileCount": len(synced_paths),
        "updatedOrCopiedCount": copied,
        "remoteVerified": True,
    }
    receipt_path = ROOT / "build/gemini/cloud-doc-sync.json"
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(json.dumps(sync_receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return sync_receipt


def main() -> int:
    parser = argparse.ArgumentParser(description="Google Drive File Provider verification & doc sync")
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("probe", help="Verify 1MiB probe upload, cache eviction, download restore, and SHA-256")
    sub.add_parser("archive-release", help="Upload Tier-1 redundant archives, verify cloud restore SHA-256, and release local copies")
    sub.add_parser("backup-live", help="Back up live active author and project sources to Drive while keeping local copies")
    sync_p = sub.add_parser("sync-docs", help="Package, validate, and sync handoff docs to Drive latest/")
    sync_p.add_argument("--no-snapshot", action="store_true")

    args = parser.parse_args()
    if args.cmd in (None, "probe"):
        return cmd_probe()
    if args.cmd == "archive-release":
        return cmd_archive_release()
    if args.cmd == "backup-live":
        return cmd_backup_live()
    if args.cmd == "sync-docs":
        info = sync_docs_to_drive(create_snapshot=not args.no_snapshot)
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
