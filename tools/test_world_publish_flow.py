#!/usr/bin/env python3

from __future__ import annotations

import copy
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from world_publish_flow import (  # noqa: E402
    MODULES,
    SafetyError,
    collect_status,
    load_identities,
    main,
    patch_project,
    replace_scene_references,
)
from zaoworld.export import SceneData, write_scene_data  # noqa: E402


OLD_URIS = {
    MODULES[0]: "tos/aigc/10406052245506.glb",
    MODULES[1]: "tos/aigc/10406052245570.glb",
    MODULES[2]: "tos/aigc/10406052245576.glb",
}


def identity_doc() -> dict:
    return {
        "modules": [
            {
                "resourceId": resource_id,
                "assetID": f"new-{index}",
                "uri": f"tos/aigc/new-{index}.glb",
            }
            for index, resource_id in enumerate(MODULES, start=1)
        ]
    }


def target_node(resource_id: str, index: int) -> dict:
    old_uri = OLD_URIS[resource_id]
    if resource_id == MODULES[1] and index == 0:
        name = "AI球员-阿根廷-1"
    else:
        name = f"{resource_id}-{index}" if index else resource_id
    return {
        "id": 1000 + index,
        "nodeName": name,
        "parentId": 42,
        "pos": {"x": index, "y": 0, "z": -index},
        "rot": {"x": 0, "y": 0, "z": 0, "w": 1},
        "scale": {"x": 1, "y": 1, "z": 1},
        "runtimeScriptBindings": [{"scriptId": "game.lua"}],
        "aigcModelData": {"uri": old_uri, "meshRefId": 0, "opType": 5},
        "assetData": {"uri": old_uri, "assetID": old_uri.rsplit("/", 1)[-1][:-4]},
        "glbSliceData": {"sourceUri": old_uri, "slicePath": [], "opType": 5},
    }


def sample_pcg() -> dict:
    nodes = []
    for index in range(24):
        nodes.append(target_node(MODULES[0], index))
    for index in range(3):
        node = target_node(MODULES[1], 100 + index)
        if index == 0:
            node["nodeName"] = "AI球员-阿根廷-1"
        nodes.append(node)
    for index in range(3):
        nodes.append(target_node(MODULES[2], 200 + index))
    nodes.append({"id": 9999, "nodeName": "用户自己的树", "pos": {"x": 9}, "assetData": None})
    return {
        "nodeTransformDatas": nodes,
        "runtimeScripts": {
            "game.lua": {
                "content": "return true",
                "isModuleScript": False,
                "referenceName": "game.lua",
                "referencePath": "",
            }
        },
    }


def strip_identity(node: dict) -> dict:
    clone = copy.deepcopy(node)
    for container, field in (
        ("aigcModelData", "uri"),
        ("assetData", "uri"),
        ("assetData", "assetID"),
        ("glbSliceData", "sourceUri"),
        ("aigcModelData", "opType"),
        ("glbSliceData", "opType"),
    ):
        value = clone.get(container)
        if isinstance(value, dict):
            value.pop(field, None)
    return clone


class IdentityTests(unittest.TestCase):
    def test_requires_all_three_identities(self) -> None:
        doc = identity_doc()
        doc["modules"].pop()
        with self.assertRaises(ValueError):
            load_identities(doc)

    def test_accepts_glb_uri_alias(self) -> None:
        doc = identity_doc()
        doc["modules"][0]["glbUri"] = doc["modules"][0].pop("uri")
        parsed = load_identities(doc)
        self.assertEqual(parsed[MODULES[0]]["uri"], "tos/aigc/new-1.glb")


class ReplacementTests(unittest.TestCase):
    def test_replaces_30_nodes_without_touching_other_data(self) -> None:
        pcg = sample_pcg()
        before = copy.deepcopy(pcg)
        identities = load_identities(identity_doc())

        result = replace_scene_references(pcg, identities)

        self.assertEqual(result["changedNodes"], 30)
        self.assertEqual(result["changedFields"], 180)
        self.assertEqual(len(pcg["nodeTransformDatas"]), len(before["nodeTransformDatas"]))
        for old_node, new_node in zip(before["nodeTransformDatas"], pcg["nodeTransformDatas"]):
            self.assertEqual(strip_identity(old_node), strip_identity(new_node))
        self.assertEqual(pcg["nodeTransformDatas"][-1], before["nodeTransformDatas"][-1])


class ProjectTests(unittest.TestCase):
    def make_project(self, root: Path) -> Path:
        project = root / "project_test"
        project.mkdir()
        (project / "world-config.json").write_text(
            json.dumps(
                {
                    "worldId": "123",
                    "worldType": "avatar",
                    "quickPreview": {"lastUpdatedTimestamp": 7, "qrCodeImage": "secret-image"},
                }
            ),
            encoding="utf-8",
        )
        (project / "project.json").write_text('{"name":"test"}', encoding="utf-8")
        scene = SceneData(pcg=sample_pcg())
        (project / "scene.data").write_bytes(write_scene_data(scene))
        return project

    def make_assets(self, root: Path) -> Path:
        assets = root / "exported" / "world-cup" / "modules"
        for resource_id in MODULES:
            path = assets / resource_id / "model.glb"
            path.parent.mkdir(parents=True)
            path.write_bytes(b"glTF-test-" + resource_id.encode())
        return assets

    def test_status_is_read_only_and_reports_needs_import(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            project = self.make_project(root)
            assets = self.make_assets(root)
            scene_path = project / "scene.data"
            before = hashlib.sha256(scene_path.read_bytes()).hexdigest()

            report = collect_status(project, assets_root=assets, editor_running=False)

            after = hashlib.sha256(scene_path.read_bytes()).hexdigest()
            self.assertEqual(report["stage"], "NEEDS_IMPORT")
            self.assertEqual(report["scene"]["managedNodeCount"], 30)
            self.assertEqual(before, after)
            self.assertNotIn("secret-image", json.dumps(report))

    def test_status_with_identity_map_is_ready_to_patch(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            project = self.make_project(root)
            assets = self.make_assets(root)
            report = collect_status(
                project,
                identities=load_identities(identity_doc()),
                assets_root=assets,
                editor_running=False,
            )
            self.assertEqual(report["stage"], "READY_TO_PATCH")

    def test_status_recognizes_preview_newer_than_scene(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            project = self.make_project(root)
            assets = self.make_assets(root)
            identities = load_identities(identity_doc())
            patch_project(project, identities, apply=True, editor_running=False, backup_dir=root / "b")
            world_path = project / "world-config.json"
            world = json.loads(world_path.read_text(encoding="utf-8"))
            world["quickPreview"]["lastUpdatedTimestamp"] = (
                (project / "scene.data").stat().st_mtime_ns // 1_000_000 + 1
            )
            world_path.write_text(json.dumps(world), encoding="utf-8")
            report = collect_status(
                project,
                identities=identities,
                assets_root=assets,
                log_path=root / "missing.log",
                editor_running=True,
            )
            self.assertEqual(report["stage"], "PREVIEW_READY")
            self.assertTrue(report["preview"]["freshForScene"])

    def test_fresh_preview_takes_precedence_over_scene_ready_log(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            project = self.make_project(root)
            assets = self.make_assets(root)
            identities = load_identities(identity_doc())
            patch_project(project, identities, apply=True, editor_running=False, backup_dir=root / "b")
            scene_path = project / "scene.data"
            world_path = project / "world-config.json"
            world = json.loads(world_path.read_text(encoding="utf-8"))
            world["quickPreview"]["lastUpdatedTimestamp"] = scene_path.stat().st_mtime_ns // 1_000_000 + 1
            world_path.write_text(json.dumps(world), encoding="utf-8")
            log_path = root / "editor.log"
            log_path.write_text("scene initialized", encoding="utf-8")
            report = collect_status(
                project,
                identities=identities,
                assets_root=assets,
                log_path=log_path,
                editor_running=True,
            )
            self.assertEqual(report["stage"], "PREVIEW_READY")

    def test_apply_refuses_when_editor_is_running(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            project = self.make_project(root)
            identities = load_identities(identity_doc())
            with self.assertRaises(SafetyError):
                patch_project(project, identities, apply=True, editor_running=True)

    def test_dry_run_does_not_write_and_apply_creates_backup(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            project = self.make_project(root)
            identities = load_identities(identity_doc())
            scene_path = project / "scene.data"
            before = hashlib.sha256(scene_path.read_bytes()).hexdigest()

            dry = patch_project(project, identities, apply=False, editor_running=False)
            self.assertEqual(before, hashlib.sha256(scene_path.read_bytes()).hexdigest())
            self.assertFalse(dry["applied"])

            result = patch_project(
                project,
                identities,
                apply=True,
                editor_running=False,
                backup_dir=root / "backups",
            )
            self.assertTrue(result["applied"])
            self.assertTrue(Path(result["backup"]).is_file())
            self.assertNotEqual(before, hashlib.sha256(scene_path.read_bytes()).hexdigest())

    def test_new_uri_asset_error_blocks_and_publish_success_is_distinct(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            project = self.make_project(root)
            assets = self.make_assets(root)
            identities = load_identities(identity_doc())
            patch_project(project, identities, apply=True, editor_running=False, backup_dir=root / "b")

            blocked_log = root / "blocked.log"
            blocked_log.write_text("asset-cache HTTP/1.1 500 tos/aigc/new-1.glb", encoding="utf-8")
            blocked = collect_status(
                project, identities=identities, assets_root=assets, log_path=blocked_log, editor_running=False
            )
            self.assertEqual(blocked["stage"], "BLOCKED_ASSET")

            success_log = root / "success.log"
            success_log.write_text("上传虚拟世界成功 remote processing state=3", encoding="utf-8")
            published = collect_status(
                project, identities=identities, assets_root=assets, log_path=success_log, editor_running=False
            )
            self.assertEqual(published["stage"], "PUBLISHED")

    def test_atomic_replace_failure_leaves_original_scene_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            project = self.make_project(root)
            identities = load_identities(identity_doc())
            scene_path = project / "scene.data"
            before = scene_path.read_bytes()

            with mock.patch("world_publish_flow.os.replace", side_effect=OSError("simulated")):
                with self.assertRaises(OSError):
                    patch_project(
                        project,
                        identities,
                        apply=True,
                        editor_running=False,
                        backup_dir=root / "backups",
                    )

            self.assertEqual(scene_path.read_bytes(), before)
            self.assertEqual(len(list((root / "backups").glob("*.data"))), 1)

    def test_cli_invalid_identity_returns_contract_error_code(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            identity_path = Path(td) / "bad.json"
            identity_path.write_text('{"modules": []}', encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                code = main(
                    [
                        "patch",
                        "--project",
                        td,
                        "--identities",
                        str(identity_path),
                    ]
                )
            report = json.loads(output.getvalue())
            self.assertEqual(code, 2)
            self.assertFalse(report["ok"])
            self.assertEqual(report["errorType"], "input")


if __name__ == "__main__":
    unittest.main()
