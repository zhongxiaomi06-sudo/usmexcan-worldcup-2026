import json
import tempfile
import unittest
import zipfile
from pathlib import Path

import update_project_listing as upl


class ProjectListingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "projects"
        self.target = self.root / upl.TARGET_ID
        self.target.mkdir(parents=True)
        (self.target / "project.json").write_text(
            json.dumps({"name": "我的项目", "cover": "blank.png", "creator": {"version": "1.0.0"}, "keep": 7}),
            encoding="utf-8",
        )
        (self.target / "world-config.json").write_text(
            json.dumps({"worldId": upl.EXPECTED_WORLD_ID}), encoding="utf-8"
        )
        nodes = []
        for index in range(upl.EXPECTED_NODE_COUNT):
            nodes.append({"id": index, "aigcModelData": {} if index < upl.EXPECTED_AIGC_COUNT else None})
        with zipfile.ZipFile(self.target / "scene.data", "w") as archive:
            archive.writestr("SerializePcgData.json", json.dumps({"nodeTransformDatas": nodes}))
        (self.root / "projects.json").write_text(
            json.dumps([
                {"projectPath": str(self.target), "latestOpenTime": 10, "latestEditTime": 20, "uid": "preserve"},
                {"projectPath": str(self.root / "other"), "latestOpenTime": 30, "latestEditTime": 40},
            ]),
            encoding="utf-8",
        )
        self.cover = Path(self.tmp.name) / "cover.jpg"
        self.cover.write_bytes(b"\xff\xd8test-jpeg\xff\xd9")
        modules = [
            {"resourceId": f"module-{index}", "assetID": str(index), "glbUri": f"uri/{index}"}
            for index in range(upl.EXPECTED_MODULE_COUNT)
        ]
        self.module_record = Path(self.tmp.name) / "registered-modules.json"
        self.module_record.write_text(json.dumps({"modules": modules}), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_check_is_read_only_and_reports_guards(self):
        before = (self.target / "project.json").read_bytes()
        report = upl.execute(self.root, self.cover, apply=False, now_ms=100, module_record=self.module_record)
        self.assertEqual(before, (self.target / "project.json").read_bytes())
        self.assertEqual(report["nodes"], 51)
        self.assertEqual(report["aigc_instances"], 42)
        self.assertEqual(report["modules"], upl.EXPECTED_MODULE_COUNT)
        self.assertFalse(report["applied"])

    def test_apply_preserves_fields_and_other_registry_entries(self):
        report = upl.execute(self.root, self.cover, apply=True, now_ms=100, module_record=self.module_record)
        project = json.loads((self.target / "project.json").read_text(encoding="utf-8"))
        registry = json.loads((self.root / "projects.json").read_text(encoding="utf-8"))
        self.assertEqual(project["name"], upl.DESIRED_NAME)
        self.assertTrue(project["cover"].startswith("data:image/jpeg;base64,"))
        self.assertEqual(project["creator"], {"version": "1.0.0"})
        self.assertEqual(project["keep"], 7)
        self.assertEqual(registry[0]["uid"], "preserve")
        self.assertEqual(registry[0]["latestOpenTime"], 10)
        self.assertEqual(registry[0]["latestEditTime"], 100)
        self.assertEqual(registry[1]["latestEditTime"], 40)
        backup = Path(report["backup_dir"])
        self.assertTrue((backup / "project.json").is_file())
        self.assertTrue((backup / "projects.json").is_file())

    def test_identity_mismatch_aborts_without_backup(self):
        (self.target / "world-config.json").write_text(json.dumps({"worldId": "wrong"}), encoding="utf-8")
        with self.assertRaises(upl.ValidationError):
            upl.execute(self.root, self.cover, apply=True, now_ms=100, module_record=self.module_record)
        self.assertEqual(json.loads((self.target / "project.json").read_text())["name"], "我的项目")

    def test_edit_time_is_strictly_newest(self):
        report = upl.execute(self.root, self.cover, apply=True, now_ms=35, module_record=self.module_record)
        registry = json.loads((self.root / "projects.json").read_text(encoding="utf-8"))
        self.assertEqual(registry[0]["latestEditTime"], 41)
        self.assertEqual(report["latest_edit_time"], 41)


if __name__ == "__main__":
    unittest.main()
