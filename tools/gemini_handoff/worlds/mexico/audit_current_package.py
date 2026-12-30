#!/usr/bin/env python3
"""Audit the Mexico package locally, without editing authors or contacting services.

Default: emit JSON to stdout. --out writes a new receipt under build/gemini/mexico
and refuses to replace an existing receipt. Remote resource addresses are never emitted.
"""

from __future__ import annotations

import argparse
import copy
from datetime import datetime
import hashlib
import json
from pathlib import Path
import zipfile
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[4]
LANE = ROOT / "docs/gemini-handoff/lanes/mexico"
BUILD = ROOT / "build/gemini/mexico"
LOCAL_TIME = ZoneInfo("Asia/Shanghai")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def remote_strings(value):
    """Collect whole resource-address values, excluding code and encoded JSON strings."""
    if isinstance(value, dict):
        for item in value.values():
            yield from remote_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from remote_strings(item)
    elif isinstance(value, str) and value.startswith(("hamlet-ugc/", "tos-cn-")):
        yield value


def basename(value: str | None) -> str | None:
    return value.rsplit("/", 1)[-1] if value else None


def file_fact(path: Path) -> dict:
    data = path.read_bytes()
    return {
        "bytes": len(data),
        "sha256": sha(data),
        "modifiedAt": datetime.fromtimestamp(path.stat().st_mtime, LOCAL_TIME).isoformat(),
    }


def audit() -> dict:
    started = datetime.now(LOCAL_TIME).isoformat()
    target = read_json(LANE / "target.json")
    if target["world"] != "mexico" or target["prefabId"] != "worldcup-mexico":
        raise ValueError("Target is not the authorized Mexico prefab")
    project = Path(target["projectRoot"])
    author = project / "ai-sessions" / target["workspaceId"] / "wprefabs" / target["prefabId"]
    package = author / "package/prefab.wprefab"
    exported = BUILD / "worldcup-mexico-editable.wprefab"
    # Fingerprint every input used for byte comparisons both before and after the audit.
    watched = [package, exported, author / "prefab.json"]
    watched += sorted((author / "scripts").glob("*.lua"))
    watched += sorted(f for f in (author / "assets/audio").rglob("*") if f.is_file())
    before = {str(f): file_fact(f) for f in watched}
    package_data = package.read_bytes()
    export_data = exported.read_bytes()
    source = read_json(author / "prefab.json")
    failures = []
    with zipfile.ZipFile(package) as archive:
        bad_entry = archive.testzip()
        parsed = {}
        json_checks = []
        for name in archive.namelist():
            if name.endswith(".json"):
                parsed[name] = json.loads(archive.read(name))
                json_checks.append({"entry": name, "parseable": True})
        built = parsed["SerializePcgData.json"]
        audio_checks = []
        for name in archive.namelist():
            if name.startswith("ai-author/assets/audio/"):
                relative = name.removeprefix("ai-author/")
                local = author / relative
                packed_data = archive.read(name)
                equal = local.is_file() and local.read_bytes() == packed_data
                audio_checks.append({"path": relative, "bytes": len(packed_data), "byteEqual": equal})
                if not equal:
                    failures.append("embedded_audio_differs:" + relative)
        entries = len(archive.namelist())
    if bad_entry:
        failures.append("zip_crc_failure")
    if package_data != export_data:
        failures.append("export_differs_from_author_package")

    scripts = []
    bundled_scripts = []
    source_scripts = source["runtimeScripts"]
    built_script_keys = set(built["runtimeScripts"])
    source_script_keys = set(source_scripts)
    missing_script_keys = sorted(source_script_keys - built_script_keys)
    additional_script_keys = sorted(built_script_keys - source_script_keys)
    if missing_script_keys or additional_script_keys:
        failures.append("runtime_script_key_sets_differ")
    for key, script in built["runtimeScripts"].items():
        name = basename(script.get("referencePath")) or basename(key)
        local = author / "scripts" / name
        content = script.get("content", "").encode("utf-8")
        if local.is_file():
            equal = local.read_bytes() == content
            scripts.append({"name": name, "bytes": len(content), "sha256": sha(content), "byteEqual": equal})
            if not equal:
                failures.append("runtime_script_differs:" + name)
        else:
            equal = script.get("content") == source_scripts.get(key, {}).get("content")
            bundled_scripts.append({"name": name, "bytes": len(content), "contentEqualAuthor": equal})
            if not equal:
                failures.append("builtin_script_differs:" + name)

    source_nodes = {n["id"]: n for n in source["nodeTransformDatas"]}
    built_nodes = {n["id"]: n for n in built["nodeTransformDatas"]}
    added = sorted(built_nodes.keys() - source_nodes.keys())
    removed = sorted(source_nodes.keys() - built_nodes.keys())
    changed = []
    unexpected = []
    wrapper = added[0] if len(added) == 1 else None
    for key in sorted(source_nodes.keys() & built_nodes.keys()):
        if source_nodes[key] == built_nodes[key]:
            continue
        normalized = copy.deepcopy(built_nodes[key])
        old_parent = source_nodes[key].get("basic", {}).get("parentId")
        new_parent = normalized.get("basic", {}).get("parentId")
        if old_parent == 0 and new_parent == wrapper:
            normalized["basic"]["parentId"] = old_parent
        allowed = normalized == source_nodes[key]
        changed.append({"id": key, "oldParentId": old_parent, "builtParentId": new_parent, "wrapperReparentOnly": allowed})
        if not allowed:
            unexpected.append(key)
    wrapper_ok = wrapper is not None and built_nodes[wrapper].get("basic", {}).get("parentId") == 0
    structural_ok = wrapper_ok and not removed and not unexpected
    if not structural_ok:
        failures.append("unexpected_built_node_structure")
    other_fields = [k for k in source if k not in {"nodeTransformDatas", "runtimeScripts"} and source[k] != built.get(k)]
    if other_fields:
        failures.append("other_serialized_fields_differ")

    references = list(remote_strings(built))
    unique_refs = set(references)
    local_publications = set()
    for f in author.glob("assets/*/*/package/resource.json"):
        local_publications.update(remote_strings(read_json(f)))
    matched_refs = unique_refs & local_publications
    unmatched_refs = unique_refs - local_publications
    source_files = [f for f in author.rglob("*") if f.is_file()]
    total_bytes = sum(f.stat().st_size for f in source_files)
    limit_bytes = 256 * 1024 * 1024

    receipt = read_json(BUILD / "phase5-build-archive-receipt.json")
    root_table = read_json(BUILD / "main-scene-imported-roots.json")
    runtime = read_json(BUILD / "phase5-runtime-verification-receipt.json")
    cloud = read_json(BUILD / "cloud-sync-manifest.json")
    dense = read_json(BUILD / "phase6-dense-placement-receipt.json")
    archive_data = receipt.get("resultArchive", {}).get("data", {})
    current_archive = basename(archive_data.get("uri"))
    export_receipt = receipt.get("export", {}).get("data", {})
    export_aliases = {exported.name, "editable.wprefab"}
    cloud_matches = [f for f in cloud["files"]
                     if any(basename(f.get(field, "")) in export_aliases
                            for field in ("path", "remoteRelativePath"))]
    cloud_file = cloud_matches[0] if len(cloud_matches) == 1 else {}
    cloud_record_found = len(cloud_matches) == 1
    cloud_export_matches = (cloud_record_found and cloud_file.get("sha256") == sha(export_data)
                            and cloud_file.get("bytes") == len(export_data))
    runtime_archive = basename(runtime.get("wprefabUri"))
    conflicts = []
    if basename(root_table.get("uri")) != current_archive:
        conflicts.append("local_scene_root_table_refers_to_previous_archive")
    if runtime_archive != current_archive:
        conflicts.append("runtime_receipt_refers_to_previous_archive")
    if not cloud_record_found:
        conflicts.append("cloud_manifest_export_record_missing_or_ambiguous")
    elif not cloud_export_matches:
        conflicts.append("cloud_manifest_hashes_previous_export")
    if receipt.get("build", {}).get("data", {}).get("displayName") == "worldcup-pro":
        conflicts.append("build_display_name_retains_worldcup-pro")
    if receipt.get("prefabTotalMiB") != dense.get("prefabTotalMiB"):
        conflicts.append("historical_directory_size_receipts_use_different_values")
    after = {str(f): file_fact(f) for f in watched}
    concurrent_changes = [str(Path(k).relative_to(author)) if Path(k).is_relative_to(author) else Path(k).name
                          for k in before if before[k]["sha256"] != after[k]["sha256"]]
    if concurrent_changes:
        failures.append("audited_input_changed_during_check")
    expected = {"projectScripts": 12, "embeddedAudioFiles": 15, "uniqueWholeValueResourceRefs": 49}
    observed = {"projectScripts": len(scripts), "embeddedAudioFiles": len(audio_checks), "uniqueWholeValueResourceRefs": len(unique_refs)}
    for k, value in expected.items():
        if observed[k] != value:
            conflicts.append("baseline_count_changed:" + k)
    if export_receipt.get("sha256") != sha(export_data) or export_receipt.get("bytes") != len(export_data):
        conflicts.append("export_receipt_does_not_match_current_export")
    return {
        "schema": "mexico-current-package-audit-v1",
        "checkedAt": started,
        "finishedAt": datetime.now(LOCAL_TIME).isoformat(),
        "timezone": "Asia/Shanghai",
        "operation": "local-read-only; optional new receipt only",
        "target": {"projectRoot": str(project), "workspaceId": target["workspaceId"], "prefabId": target["prefabId"]},
        "package": {"path": str(package), **before[str(package)], "sha256After": after[str(package)]["sha256"],
                    "zipEntries": entries, "crcPassed": bad_entry is None, "jsonEntries": json_checks},
        "export": {"path": str(exported), **before[str(exported)], "sha256After": after[str(exported)]["sha256"],
                   "byteEqualAuthorPackage": package_data == export_data},
        "concurrencyGuard": {"watchedFiles": len(watched), "hashesStable": not concurrent_changes, "changedFiles": concurrent_changes,
                             "limitation": "Checks audited source/package/audio files; does not lock the editor or assert an online revision."},
        "projectScripts": scripts,
        "runtimeScriptKeys": {"authorCount": len(source_script_keys), "builtCount": len(built_script_keys),
                              "missingFromBuilt": missing_script_keys, "addedInBuilt": additional_script_keys,
                              "sameKeySet": source_script_keys == built_script_keys},
        "bundledAndOfficialScripts": bundled_scripts,
        "embeddedAudioFiles": audio_checks,
        "nodeSerialization": {"authorCount": len(source_nodes), "builtCount": len(built_nodes),
                              "addedIds": added, "removedIds": removed, "changedNodes": changed,
                              "wrapperName": built_nodes.get(wrapper, {}).get("basic", {}).get("nodeName"),
                              "onlyBuildWrapperChanges": structural_ok, "otherFieldsDiffering": other_fields},
        "dependencySummary": {"wholeValueRemoteReferenceOccurrences": len(references), "uniqueWholeValueRemoteReferences": len(unique_refs),
                              "withLocalPublicationMetadata": len(matched_refs), "withoutLocalPublicationMetadata": len(unmatched_refs),
                              "unmatchedResourceBasenames": sorted(basename(v) for v in unmatched_refs),
                              "selfContainedOfflineArchive": False, "remoteAvailabilityVerified": False,
                              "limitation": "Counts whole URI field values only; does not parse encoded JSON/code strings or download dependencies. Local metadata does not prove remote recoverability."},
        "authorDirectory": {"regularFiles": len(source_files), "logicalBytes": total_bytes, "logicalMiB": round(total_bytes / 1024**2, 6),
                            "recordedLimitBytes": limit_bytes, "remainingLogicalBytes": limit_bytes - total_bytes,
                            "measurement": "Sum of local regular-file st_size including package, topology, and .tmp; not exported ZIP size, published capacity, disk allocation, or Runtime memory."},
        "evidence": {"buildReceipt": "phase5-build-archive-receipt.json", "validateRevision": receipt.get("validate", {}).get("data", {}).get("revision"),
                     "currentArchiveBasename": current_archive, "archiveCreatedAtUtc": archive_data.get("createdAtUtc"),
                     "buildRevisionRecordedSeparately": False,
                     "rootTableArchiveBasename": basename(root_table.get("uri")), "rootTableRequestId": root_table.get("requestId"),
                     "runtimeArchiveBasename": runtime_archive, "runtimeId": runtime.get("runtimeId"),
                     "cloudManifestCreatedAt": cloud.get("createdAt"),
                     "cloudExportRecordFound": cloud_record_found,
                     "cloudExportRecordBasename": basename(cloud_file.get("path")),
                     "cloudExportBytes": cloud_file.get("bytes"), "cloudExportSha256": cloud_file.get("sha256"),
                     "cloudMatchesCurrentExport": cloud_export_matches,
                     "buildReceiptAuthorMiB": receipt.get("prefabTotalMiB"), "denseReceiptAuthorMiB": dense.get("prefabTotalMiB")},
        "baselineCounts": {"expected": expected, "observed": observed},
        "conflicts": conflicts,
        "checkFailures": failures,
        "unknowns": ["Current online revision and actual scene roots were not queried by this local tool.",
                     "Original scene import mexico-pes-scene-import-328620e5 remains unverified by this audit.",
                     "Current package Runtime input, animation playback, coverage/walkability, collision rules, main-scene save, and cloud restore were not verified.",
                     "Remote dependencies were not downloaded or checked for access."],
        "claims": {"localPackageChecksPassed": not failures, "editorStarted": False, "runtimeStarted": False,
                   "authorModified": False, "onlineValidationPerformed": False, "finalDeliveryVerified": False},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="New receipt within build/gemini/mexico; refuses overwrite")
    args = parser.parse_args()
    out = args.out.resolve() if args.out else None
    if out and (not out.is_relative_to(BUILD.resolve()) or out == BUILD.resolve()):
        parser.error("--out must be a file within build/gemini/mexico")
    if out and out.exists():
        parser.error("Refusing to overwrite an existing receipt")
    result = audit()
    encoded = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if out:
        with out.open("x", encoding="utf-8") as stream:
            stream.write(encoded)
    else:
        print(encoded, end="")
    return 0 if not result["checkFailures"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
