#!/usr/bin/env python3
"""Safely expose the existing World Cup project in the official project list."""

from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import tempfile
import time
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any


TARGET_ID = "project_wxxc7tqh"
EXPECTED_WORLD_ID = "10187185461762"
EXPECTED_NODE_COUNT = 51
EXPECTED_AIGC_COUNT = 42
EXPECTED_MODULE_COUNT = 7
DESIRED_NAME = "美加墨世界杯"
REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_COVER = REPO_ROOT / "assets/project-covers/world-cup-stadium.jpg"
DEFAULT_MODULE_RECORD = REPO_ROOT / "exported/world-cup/registered-modules.json"
DEFAULT_PROJECTS_ROOT = Path.home() / "Library/Application Support/AI World Creator/projects"


class ValidationError(RuntimeError):
    pass


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValidationError(f"Cannot read valid JSON: {path}") from exc


def load_scene(scene_path: Path) -> dict[str, Any]:
    try:
        with zipfile.ZipFile(scene_path) as archive:
            return json.loads(archive.read("SerializePcgData.json"))
    except (OSError, zipfile.BadZipFile, KeyError, json.JSONDecodeError) as exc:
        raise ValidationError(f"Cannot read scene identity: {scene_path}") from exc


def encode_cover(cover_path: Path) -> str:
    data = cover_path.read_bytes()
    if len(data) < 4 or not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
        raise ValidationError("Approved cover is not a valid JPEG container")
    return "data:image/jpeg;base64," + base64.b64encode(data).decode("ascii")


def atomic_write_json(path: Path, value: Any) -> None:
    mode = path.stat().st_mode
    payload = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temp_path = Path(handle.name)
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    try:
        os.chmod(temp_path, mode)
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)


def validate_identity(projects_root: Path, module_record: Path = DEFAULT_MODULE_RECORD) -> dict[str, Any]:
    target = projects_root / TARGET_ID
    if not target.is_dir():
        raise ValidationError(f"Target directory is missing: {target}")
    world = load_json(target / "world-config.json")
    if str(world.get("worldId")) != EXPECTED_WORLD_ID:
        raise ValidationError("World ID mismatch; refusing to mutate")
    scene = load_scene(target / "scene.data")
    nodes = scene.get("nodeTransformDatas")
    if not isinstance(nodes, list) or len(nodes) != EXPECTED_NODE_COUNT:
        raise ValidationError("Scene node count mismatch; refusing to mutate")
    aigc_count = sum(1 for node in nodes if isinstance(node, dict) and node.get("aigcModelData") is not None)
    if aigc_count != EXPECTED_AIGC_COUNT:
        raise ValidationError("AIGC instance count mismatch; refusing to mutate")
    module_data = load_json(module_record)
    modules = module_data.get("modules") if isinstance(module_data, dict) else module_data
    if not isinstance(modules, list) or len(modules) != EXPECTED_MODULE_COUNT:
        raise ValidationError("Registered module count mismatch; refusing to mutate")
    return {"world_id": EXPECTED_WORLD_ID, "nodes": len(nodes), "aigc_instances": aigc_count, "modules": len(modules)}


def execute(
    projects_root: Path,
    cover_path: Path,
    *,
    apply: bool,
    now_ms: int | None = None,
    module_record: Path = DEFAULT_MODULE_RECORD,
) -> dict[str, Any]:
    identity = validate_identity(projects_root, module_record)
    target = projects_root / TARGET_ID
    project_path = target / "project.json"
    registry_path = projects_root / "projects.json"
    project = load_json(project_path)
    registry = load_json(registry_path)
    if not isinstance(project, dict) or not isinstance(registry, list):
        raise ValidationError("Unexpected project metadata schema")
    matches = [entry for entry in registry if isinstance(entry, dict) and Path(entry.get("projectPath", "")).name == TARGET_ID]
    if len(matches) != 1:
        raise ValidationError("Expected exactly one target registry entry")

    cover_uri = encode_cover(cover_path)
    desired_project = dict(project)
    desired_project.update({"name": DESIRED_NAME, "cover": cover_uri})
    desired_registry = [dict(entry) if isinstance(entry, dict) else entry for entry in registry]
    target_entry = next(entry for entry in desired_registry if isinstance(entry, dict) and Path(entry.get("projectPath", "")).name == TARGET_ID)
    current_max = max(int(entry.get("latestEditTime", 0)) for entry in registry if isinstance(entry, dict))
    actual_ms = int(time.time() * 1000) if now_ms is None else int(now_ms)
    latest_edit_time = max(actual_ms, current_max + 1)
    target_entry["latestEditTime"] = latest_edit_time

    report: dict[str, Any] = {
        **identity,
        "applied": False,
        "name": DESIRED_NAME,
        "latest_edit_time": latest_edit_time,
        "project_path": str(project_path),
        "registry_path": str(registry_path),
    }
    if not apply:
        return report

    stamp = datetime.fromtimestamp(actual_ms / 1000).strftime("%Y%m%d-%H%M%S-%f")
    backup_dir = projects_root.parent / "backups" / f"project-listing-{stamp}"
    backup_dir.mkdir(parents=True, exist_ok=False)
    shutil.copy2(project_path, backup_dir / "project.json")
    shutil.copy2(registry_path, backup_dir / "projects.json")
    try:
        atomic_write_json(project_path, desired_project)
        atomic_write_json(registry_path, desired_registry)
    except Exception:
        shutil.copy2(backup_dir / "project.json", project_path)
        shutil.copy2(backup_dir / "projects.json", registry_path)
        raise
    report.update({"applied": True, "backup_dir": str(backup_dir)})
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--apply", action="store_true")
    parser.add_argument("--projects-root", type=Path, default=DEFAULT_PROJECTS_ROOT)
    parser.add_argument("--cover", type=Path, default=DEFAULT_COVER)
    args = parser.parse_args()
    try:
        report = execute(args.projects_root, args.cover, apply=args.apply)
    except (ValidationError, OSError) as exc:
        print(f"ERROR: {exc}")
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
