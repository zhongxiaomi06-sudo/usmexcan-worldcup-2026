#!/usr/bin/env python3
"""美加墨世界杯官方发布流程的只读检测与安全场景引用替换。"""

from __future__ import annotations

import argparse
import base64
import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from zaoworld.export import load_scene_data, write_scene_data
from zaoworld.scene_build import normalize_runtime_scripts


MODULES = (
    "module-world-cup-2026-stadium-ad-board",
    "module-argentina-soccer-player",
    "module-speed-boost-shoe",
)
EXPECTED_COUNTS = {MODULES[0]: 24, MODULES[1]: 3, MODULES[2]: 3}
IDENTITY_FIELDS = (
    ("aigcModelData", "uri"),
    ("assetData", "uri"),
    ("assetData", "assetID"),
    ("glbSliceData", "sourceUri"),
)
STYLE_FIELDS = (
    ("aigcModelData", "opType"),
    ("glbSliceData", "opType"),
)
MODULE_STYLE = 2  # ResourceStyleEnum.Minimal；5 是 CardTree，会触发 Leaves/Trunk 校验
DEFAULT_ASSETS_ROOT = Path(__file__).resolve().parents[1] / "exported/world-cup/modules"
DEFAULT_BACKUP_ROOT = Path(__file__).resolve().parents[1] / "exported/backups"
DEFAULT_LOG_PATH = Path.home() / "Library/Logs/造世界编辑器/main.log"


class SafetyError(RuntimeError):
    """写入安全门禁未通过。"""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def load_identities(source: dict[str, Any] | str | Path) -> dict[str, dict[str, str]]:
    if isinstance(source, (str, Path)):
        document = json.loads(Path(source).expanduser().read_text(encoding="utf-8"))
    else:
        document = source
    rows = document.get("modules") if isinstance(document, dict) else None
    if not isinstance(rows, list):
        raise ValueError("身份文件必须包含 modules 数组")

    result: dict[str, dict[str, str]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        resource_id = str(row.get("resourceId", "")).strip()
        if resource_id not in MODULES:
            continue
        uri = str(row.get("uri") or row.get("glbUri") or "").strip()
        asset_id = str(row.get("assetID") or "").strip()
        if not uri or not asset_id:
            raise ValueError(f"{resource_id} 缺少 uri/glbUri 或 assetID")
        if resource_id in result:
            raise ValueError(f"身份文件重复包含 {resource_id}")
        result[resource_id] = {"resourceId": resource_id, "uri": uri, "assetID": asset_id}

    missing = [resource_id for resource_id in MODULES if resource_id not in result]
    if missing:
        raise ValueError("身份文件缺少模组: " + ", ".join(missing))
    return result


def module_for_node(node: dict[str, Any]) -> str | None:
    name = str(node.get("nodeName") or "")
    if name.startswith(MODULES[0]):
        return MODULES[0]
    if name.startswith(MODULES[2]):
        return MODULES[2]
    if name.startswith(MODULES[1]) or name.startswith("AI球员-"):
        return MODULES[1]
    return None


def managed_counts(pcg: dict[str, Any]) -> Counter[str]:
    counts: Counter[str] = Counter()
    for node in pcg.get("nodeTransformDatas", []):
        if isinstance(node, dict) and (resource_id := module_for_node(node)):
            counts[resource_id] += 1
    return counts


def replace_scene_references(
    pcg: dict[str, Any], identities: dict[str, dict[str, str]]
) -> dict[str, Any]:
    changed_nodes = 0
    changed_fields = 0
    counts: Counter[str] = Counter()
    changes: list[dict[str, Any]] = []

    for node in pcg.get("nodeTransformDatas", []):
        if not isinstance(node, dict):
            continue
        resource_id = module_for_node(node)
        if not resource_id:
            continue
        counts[resource_id] += 1
        identity = identities[resource_id]
        node_changes: dict[str, dict[str, Any]] = {}
        for container, field in IDENTITY_FIELDS:
            target = node.get(container)
            if not isinstance(target, dict):
                continue
            new_value = identity["assetID"] if field == "assetID" else identity["uri"]
            old_value = target.get(field)
            if old_value != new_value:
                target[field] = new_value
                changed_fields += 1
                node_changes[f"{container}.{field}"] = {
                    "before": str(old_value) if old_value is not None else "",
                    "after": new_value,
                }
        for container, field in STYLE_FIELDS:
            target = node.get(container)
            if not isinstance(target, dict):
                continue
            old_value = target.get(field)
            if old_value != MODULE_STYLE:
                target[field] = MODULE_STYLE
                changed_fields += 1
                node_changes[f"{container}.{field}"] = {
                    "before": old_value,
                    "after": MODULE_STYLE,
                }
        if node_changes:
            changed_nodes += 1
            changes.append(
                {
                    "nodeId": node.get("id"),
                    "nodeName": node.get("nodeName"),
                    "module": resource_id,
                    "fields": node_changes,
                }
            )
    return {
        "changedNodes": changed_nodes,
        "changedFields": changed_fields,
        "matchedByModule": {resource_id: counts[resource_id] for resource_id in MODULES},
        "changes": changes,
    }


def editor_is_running() -> bool:
    result = subprocess.run(
        ["pgrep", "-f", "/造世界编辑器.app/Contents/MacOS/"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return result.returncode == 0


def _redacted_log_evidence(log_text: str, identities: dict[str, dict[str, str]] | None) -> dict[str, bool]:
    lower = log_text.lower()
    candidate_uris = [item["uri"] for item in (identities or {}).values()]
    has_target_uri = not candidate_uris or any(uri in log_text for uri in candidate_uris)
    asset_error = has_target_uri and "asset-cache" in lower and any(
        marker in lower for marker in (" 404", " 500", "http/1.1 404", "http/1.1 500", "资源不存在")
    )
    published = any(
        marker in lower
        for marker in ("上传虚拟世界成功", "upload virtual world success", "remote processing state=3")
    )
    publishing = not published and any(
        marker in lower for marker in ("上传中", "worldpackandupload", "remote processing state=1")
    )
    scene_ready = any(marker in lower for marker in ("场景初始化完成", "scene initialized", "scene ready"))
    return {
        "assetErrorForCurrentIdentity": asset_error,
        "formalPublishSucceeded": published,
        "formalPublishInProgress": publishing,
        "sceneReady": scene_ready,
    }


def _all_scene_fields_match(pcg: dict[str, Any], identities: dict[str, dict[str, str]]) -> bool:
    found = 0
    for node in pcg.get("nodeTransformDatas", []):
        if not isinstance(node, dict) or not (resource_id := module_for_node(node)):
            continue
        found += 1
        identity = identities[resource_id]
        for container, field in IDENTITY_FIELDS:
            target = node.get(container)
            if not isinstance(target, dict):
                return False
            expected = identity["assetID"] if field == "assetID" else identity["uri"]
            if target.get(field) != expected:
                return False
        for container, field in STYLE_FIELDS:
            target = node.get(container)
            if not isinstance(target, dict) or target.get(field) != MODULE_STYLE:
                return False
    return found > 0


def _qr_hash(value: Any) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        payload = base64.b64decode(value, validate=False)
    except (ValueError, TypeError):
        payload = value.encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def collect_status(
    project: str | Path,
    *,
    identities: dict[str, dict[str, str]] | None = None,
    assets_root: str | Path = DEFAULT_ASSETS_ROOT,
    log_path: str | Path | None = None,
    editor_running: bool | None = None,
) -> dict[str, Any]:
    project_path = Path(project).expanduser().resolve()
    assets_path = Path(assets_root).expanduser().resolve()
    scene_path = project_path / "scene.data"
    world_path = project_path / "world-config.json"
    missing_files = [str(path) for path in (scene_path, world_path) if not path.is_file()]

    modules = []
    for resource_id in MODULES:
        model = assets_path / resource_id / "model.glb"
        modules.append(
            {
                "resourceId": resource_id,
                "modelPath": str(model),
                "exists": model.is_file(),
                "bytes": model.stat().st_size if model.is_file() else None,
                "sha256": sha256_file(model) if model.is_file() else None,
            }
        )
    if not all(item["exists"] for item in modules):
        missing_files.extend(item["modelPath"] for item in modules if not item["exists"])

    pcg: dict[str, Any] = {}
    scene_summary: dict[str, Any] = {"exists": scene_path.is_file()}
    counts: Counter[str] = Counter()
    if scene_path.is_file():
        scene = load_scene_data(scene_path)
        pcg = scene.pcg
        counts = managed_counts(pcg)
        scene_summary.update(
            {
                "sha256": sha256_file(scene_path),
                "nodeCount": len(pcg.get("nodeTransformDatas", [])),
                "managedNodeCount": sum(counts.values()),
                "managedByModule": {resource_id: counts[resource_id] for resource_id in MODULES},
            }
        )

    world: dict[str, Any] = {}
    if world_path.is_file():
        world = json.loads(world_path.read_text(encoding="utf-8"))
    quick = world.get("quickPreview") if isinstance(world.get("quickPreview"), dict) else {}
    preview = {
        "lastUpdatedTimestamp": quick.get("lastUpdatedTimestamp"),
        "qrSha256": _qr_hash(quick.get("qrCodeImage")),
    }
    preview_timestamp = quick.get("lastUpdatedTimestamp")
    preview["freshForScene"] = bool(
        scene_path.is_file()
        and isinstance(preview_timestamp, (int, float))
        and preview_timestamp >= scene_path.stat().st_mtime_ns // 1_000_000
        and preview["qrSha256"]
    )

    log_text = ""
    used_log = None
    candidate_log = Path(log_path).expanduser() if log_path else DEFAULT_LOG_PATH
    if candidate_log:
        candidate = candidate_log.resolve()
        if candidate.is_file():
            used_log = str(candidate)
            with candidate.open("rb") as handle:
                handle.seek(max(0, candidate.stat().st_size - 1024 * 1024))
                log_text = handle.read().decode("utf-8", errors="replace")
    log_evidence = _redacted_log_evidence(log_text, identities)
    log_evidence["freshForScene"] = bool(
        used_log
        and scene_path.is_file()
        and Path(used_log).stat().st_mtime_ns >= scene_path.stat().st_mtime_ns
    )
    if not log_evidence["freshForScene"]:
        log_evidence["formalPublishSucceeded"] = False
        log_evidence["formalPublishInProgress"] = False
        log_evidence["sceneReady"] = False
    running = editor_is_running() if editor_running is None else editor_running

    blockers: list[str] = []
    evidence: list[str] = []
    if missing_files:
        stage = "MISSING_INPUT"
        blockers.append("缺少项目文件或三个 GLB 中至少一个")
        next_action = "补齐报告中列出的缺失文件。"
    elif identities is None:
        stage = "NEEDS_IMPORT"
        blockers.append("尚未提供官方导入产生的三模组新 URI/assetID")
        next_action = "在官方资产面板一次选择并导入 3 个 GLB，然后保存新 URI/assetID。"
    elif not _all_scene_fields_match(pcg, identities):
        if running:
            stage = "BLOCKED_EDITOR_RUNNING"
            blockers.append("编辑器仍在运行，禁止直接修改 scene.data")
            next_action = "正常退出造世界编辑器，再执行带 --apply 的原位替换。"
        else:
            stage = "READY_TO_PATCH"
            next_action = "先运行 patch 预演，确认 30 个目标节点后再加 --apply。"
    elif log_evidence["assetErrorForCurrentIdentity"]:
        stage = "BLOCKED_ASSET"
        blockers.append("最新日志显示当次新 URI 仍有 asset-cache 4xx/5xx 或资源不存在")
        next_action = "回到官方资产面板确认导入成功并重新取得可用 URI。"
    elif log_evidence["formalPublishSucceeded"]:
        stage = "PUBLISHED"
        next_action = "从管理世界和手机端跨会话重进，完成最终持久性验证。"
    elif log_evidence["formalPublishInProgress"]:
        stage = "PUBLISHING"
        next_action = "等待官方远程处理完成，不要把上传已发起当成发布成功。"
    elif preview["freshForScene"]:
        stage = "PREVIEW_READY"
        next_action = "手机预览已基于当前 scene.data 更新；最小构建/预览链路通过。"
    elif log_evidence["sceneReady"]:
        stage = "READY_TO_PUBLISH"
        next_action = "在顶栏执行上传虚拟世界，并观察远程处理与审核结果。"
    else:
        stage = "NEEDS_EDITOR_VERIFY"
        next_action = "重新打开美加墨世界杯，确认场景完成初始化并采集当次日志。"

    if all(item["exists"] for item in modules):
        evidence.append("三个导出 GLB 均存在且已计算 SHA-256")
    if scene_path.is_file():
        evidence.append(f"scene.data 含 {sum(counts.values())} 个项目目标节点")
    if used_log:
        evidence.append("已解析指定日志末尾 1 MiB；报告未包含原始凭据或二维码")

    return {
        "schemaVersion": 1,
        "ok": not missing_files,
        "checkedAt": now_iso(),
        "command": "status",
        "projectPath": str(project_path),
        "worldId": str(world.get("worldId")) if world.get("worldId") is not None else None,
        "stage": stage,
        "editorRunning": running,
        "modules": modules,
        "scene": scene_summary,
        "preview": preview,
        "log": {"path": used_log, **log_evidence},
        "evidence": evidence,
        "blockers": blockers,
        "missing": missing_files,
        "nextAction": next_action,
    }


def _without_controlled_fields(pcg: dict[str, Any]) -> dict[str, Any]:
    clone = copy.deepcopy(pcg)
    for node in clone.get("nodeTransformDatas", []):
        if not isinstance(node, dict) or not module_for_node(node):
            continue
        for container, field in IDENTITY_FIELDS + STYLE_FIELDS:
            target = node.get(container)
            if isinstance(target, dict):
                target.pop(field, None)
    return clone


def patch_project(
    project: str | Path,
    identities: dict[str, dict[str, str]],
    *,
    apply: bool = False,
    editor_running: bool | None = None,
    backup_dir: str | Path = DEFAULT_BACKUP_ROOT,
) -> dict[str, Any]:
    project_path = Path(project).expanduser().resolve()
    scene_path = project_path / "scene.data"
    if not scene_path.is_file():
        raise ValueError(f"scene.data 不存在: {scene_path}")
    running = editor_is_running() if editor_running is None else editor_running
    if apply and running:
        raise SafetyError("造世界编辑器仍在运行；已拒绝修改 scene.data")

    scene = load_scene_data(scene_path)
    original_pcg = copy.deepcopy(scene.pcg)
    expected_pcg = copy.deepcopy(original_pcg)
    normalize_runtime_scripts(expected_pcg)
    counts = managed_counts(scene.pcg)
    observed = {resource_id: counts[resource_id] for resource_id in MODULES}
    if apply and observed != EXPECTED_COUNTS:
        raise SafetyError(f"目标节点分布异常，预期 {EXPECTED_COUNTS}，实际 {observed}")
    result = replace_scene_references(scene.pcg, identities)
    runtime_result = normalize_runtime_scripts(scene.pcg)
    before_hash = sha256_file(scene_path)
    response: dict[str, Any] = {
        "schemaVersion": 1,
        "ok": True,
        "checkedAt": now_iso(),
        "command": "patch",
        "projectPath": str(project_path),
        "applied": False,
        "editorRunning": running,
        "beforeSha256": before_hash,
        **result,
        "runtimeScripts": runtime_result,
    }
    if not apply:
        response["nextAction"] = "确认预演只命中 30 个目标节点，退出编辑器后加 --apply。"
        return response

    if (
        result["changedNodes"] == 0
        and runtime_result["changedScripts"] == 0
        and runtime_result["changedBindings"] == 0
        and runtime_result["changedContents"] == 0
    ):
        response["afterSha256"] = before_hash
        response["nextAction"] = "场景已使用该身份映射；重新打开编辑器验证加载。"
        return response

    backups = Path(backup_dir).expanduser().resolve()
    backups.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S-%f")
    backup = backups / f"{project_path.name}-scene-{stamp}.data"
    shutil.copy2(scene_path, backup)
    response["backup"] = str(backup)

    payload = write_scene_data(scene)
    temp_name = ""
    try:
        descriptor, temp_name = tempfile.mkstemp(prefix=".scene.", suffix=".tmp", dir=scene_path.parent)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        candidate = load_scene_data(temp_name)
        if _without_controlled_fields(candidate.pcg) != _without_controlled_fields(expected_pcg):
            raise SafetyError("写前校验失败：除受控身份/风格字段外出现变化")
        os.replace(temp_name, scene_path)
        temp_name = ""
        written = load_scene_data(scene_path)
        if _without_controlled_fields(written.pcg) != _without_controlled_fields(expected_pcg):
            raise SafetyError("写后回读失败：除受控身份/风格字段外出现变化")
        if not _all_scene_fields_match(written.pcg, identities):
            raise SafetyError("写后回读失败：目标身份未全部生效")
    except Exception:
        if scene_path.exists() and sha256_file(scene_path) != before_hash:
            shutil.copy2(backup, scene_path)
        raise
    finally:
        if temp_name:
            Path(temp_name).unlink(missing_ok=True)

    response["applied"] = True
    response["afterSha256"] = sha256_file(scene_path)
    response["nextAction"] = "重新打开项目，确认场景加载完成并检查当次 asset-cache 日志。"
    return response


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    status = subparsers.add_parser("status", help="只读检测当前进度")
    status.add_argument("--project", required=True)
    status.add_argument("--identities")
    status.add_argument("--log")
    status.add_argument("--assets-root", default=str(DEFAULT_ASSETS_ROOT))

    patch = subparsers.add_parser("patch", help="预演或应用场景资源身份替换")
    patch.add_argument("--project", required=True)
    patch.add_argument("--identities", required=True)
    patch.add_argument("--apply", action="store_true")
    patch.add_argument("--backup-dir", default=str(DEFAULT_BACKUP_ROOT))
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        identities = load_identities(args.identities) if getattr(args, "identities", None) else None
        if args.command == "status":
            report = collect_status(
                args.project,
                identities=identities,
                assets_root=args.assets_root,
                log_path=args.log,
            )
            exit_code = 0 if report["stage"] != "MISSING_INPUT" else 2
        else:
            report = patch_project(
                args.project,
                identities or {},
                apply=args.apply,
                backup_dir=args.backup_dir,
            )
            exit_code = 0
    except SafetyError as exc:
        report = {"schemaVersion": 1, "ok": False, "error": str(exc), "errorType": "safety"}
        exit_code = 3
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        report = {"schemaVersion": 1, "ok": False, "error": str(exc), "errorType": "input"}
        exit_code = 2
    except Exception as exc:  # 保守兜底：不输出栈或环境信息
        report = {"schemaVersion": 1, "ok": False, "error": str(exc), "errorType": "write"}
        exit_code = 4
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
