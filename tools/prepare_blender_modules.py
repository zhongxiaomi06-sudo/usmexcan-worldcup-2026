#!/usr/bin/env python3
"""Add the official runtime-module envelope to Blender benchmark GLBs."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gen_props import make_extras
from zaoworld.glb import load_glb, save_glb
from zaoworld.validate import validate_glb

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "build/modeling-comparison/blender"
OUT = ROOT / "build/modeling-comparison/blender-runtime"
ASSETS = {
    "football": ("blender-football", "Blender 足球"),
    "goal": ("blender-goal", "Blender 球门"),
    "player": ("blender-player", "Blender 球员"),
    "stand": ("blender-stand", "Blender 看台"),
}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for filename, (resource_id, display_name) in ASSETS.items():
        glb = load_glb(SRC / f"{filename}.glb")
        glb.json.setdefault("asset", {}).setdefault("extras", {})["gameGenRuntimeModule"] = make_extras(
            resource_id, display_name, "Kimi Blender 参数化基准模型"
        )["gameGenRuntimeModule"]
        target = OUT / f"{filename}.glb"
        save_glb(glb, target)
        report = validate_glb(target)
        if not report.ok:
            raise ValueError(f"{filename} validation failed")
        print(f"{filename}: {target.stat().st_size} bytes, runtime metadata added")


if __name__ == "__main__":
    main()
