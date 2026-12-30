#!/usr/bin/env python3
"""place_props.py — 把世界杯道具(球/球门/角旗/看台)摆进项目场景。

布局(世界坐标,高原地形,球场中心 128,128 —— 见 docs/full-pipeline.md):
  足球      (128, 采样+0.25, 128)
  球门×2    (75.5,·,128) 开口朝场心 / (180.5,·,128) 旋转 180°
  角旗×4    (128±52.5,·,128±34)
  看台×4    南(128,·,84) 北(128,·,172) 西(64,·,128,转90°) 东(192,·,128,转90°)

幂等:先清掉这些 resourceId 的旧节点再重摆。
安全:编辑器运行时拒写;写前备份 exported/backups/。
用法: python3 tools/place_props.py [--apply]
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from zaoworld.export import load_scene_data, write_scene_data
from zaoworld.heightmap import read_heightmap
from zaoworld.scene_build import place_module

ROOT = Path(__file__).resolve().parent.parent
PROJECT = Path.home() / "Library/Application Support/AI World Creator/projects/project_wxxc7tqh"
REGISTERED = ROOT / "exported" / "world-cup" / "registered-modules.json"
BACKUP_DIR = ROOT / "exported" / "backups"

CX = CZ = 128.0
HALF_L, HALF_W = 52.5, 34.0

PROP_IDS = ("module-football", "module-goal", "module-corner-flag", "module-stand")

# (resourceId, dx, dz, rot_y_deg, y_extra)
PLACEMENTS = [
    ("module-football", 0, 0, 0.0, 0.25),
    ("module-goal", -HALF_L, 0, 0.0, 0.0),          # 左门,开口朝 +x(场心)
    ("module-goal", HALF_L, 0, 180.0, 0.0),         # 右门,开口朝 -x(场心)
    ("module-corner-flag", -HALF_L, -HALF_W, 0.0, 0.0),
    ("module-corner-flag", -HALF_L, HALF_W, 0.0, 0.0),
    ("module-corner-flag", HALF_L, -HALF_W, 0.0, 0.0),
    ("module-corner-flag", HALF_L, HALF_W, 0.0, 0.0),
    ("module-stand", 0, -44, 0.0, 0.0),             # 南看台
    ("module-stand", 0, 44, 180.0, 0.0),            # 北看台
    ("module-stand", -64, 0, 90.0, 0.0),            # 西看台
    ("module-stand", 64, 0, -90.0, 0.0),            # 东看台
]


def editor_is_running() -> bool:
    return subprocess.run(
        ["pgrep", "-f", "/造世界编辑器.app/Contents/MacOS/"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ).returncode == 0


def main() -> int:
    apply = "--apply" in sys.argv
    identities = {m["resourceId"]: m for m in json.loads(REGISTERED.read_text(encoding="utf-8"))["modules"]}
    missing = [r for r in PROP_IDS if r not in identities]
    if missing:
        print(f"缺少注册身份: {missing}", file=sys.stderr)
        return 1

    scene_path = PROJECT / "scene.data"
    scene = load_scene_data(scene_path)
    pcg = scene.pcg
    nodes = pcg["nodeTransformDatas"]

    # 高度采样
    size, heights = read_heightmap(scene.heightmap)

    def ground_y(x: float, z: float) -> float:
        ix = max(0, min(size - 1, int(round(x))))
        iz = max(0, min(size - 1, int(round(z))))
        return heights[iz * size + ix] * 256.0

    # 幂等清理
    before = len(nodes)
    nodes[:] = [n for n in nodes if not any((n.get("nodeName") or "").startswith(r) for r in PROP_IDS)]
    removed = before - len(nodes)

    prop_parent = 0
    for n in nodes:
        if n.get("tag") == "Spawner":
            prop_parent = n["id"]

    placed = []
    for rid, dx, dz, rot, y_extra in PLACEMENTS:
        x, z = CX + dx, CZ + dz
        y = ground_y(x, z) + y_extra
        idn = identities[rid]
        place_module(
            pcg, rid,
            pos=(x, y, z), rot_y_deg=rot,
            uri=idn["glbUri"], asset_id=idn["assetID"],
            parent_id=prop_parent,
        )
        placed.append({"rid": rid, "pos": [x, round(y, 2), z], "rot": rot})

    print(json.dumps({"apply": apply, "removedOld": removed, "placed": placed}, ensure_ascii=False, indent=2))

    if not apply:
        print("dry-run：加 --apply 才会写回 scene.data")
        return 0
    if editor_is_running():
        print("拒绝写入:编辑器正在运行。", file=sys.stderr)
        return 2
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    backup = BACKUP_DIR / f"scene.data.{time.strftime('%Y%m%d-%H%M%S')}.bak"
    shutil.copy2(scene_path, backup)
    scene_path.write_bytes(write_scene_data(scene))
    print(f"已写回 scene.data,备份: {backup}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
