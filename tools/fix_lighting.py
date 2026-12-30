#!/usr/bin/env python3
"""fix_lighting.py — 修复场景光影:火星天空盒 → 球场白日,光角/雾色/暗角调校。

两处一起写(编辑器关闭时):
  1. scene.data 的 envParamJson(当前生效值,扁平结构)
  2. settings/env-param-overrides.json(编辑器模板覆盖格式,fix_env.py 的目标格式)

问题清单(2026-10-15 实测):
  - skyboxTextureUri / reflectionTextureUri = MarsWorld_sky01.tga(火星,与主题不符)
  - 主光色偏暖黄、强度 1.4 偏弱 → 画面灰平
  - 雾色偏蓝、暗角深蓝 → 远景发色不对
用法: python3 tools/fix_lighting.py [--apply]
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

PROJECT = Path.home() / "Library/Application Support/AI World Creator/projects/project_wxxc7tqh"
ROOT = Path(__file__).resolve().parent.parent
BACKUP_DIR = ROOT / "exported" / "backups"

SKYBOX_URI = "hamlet-ugc/aigc_editor/MarsWorld_sky01.tga"  # 当前可用晴空占位资源，主题天空就绪后替换

# envParamJson 扁平字段 → 新值
ENV_PATCH = {
    "skyboxTextureUri": SKYBOX_URI,
    "reflectionTextureUri": SKYBOX_URI,
    "mainLightColor": {"r": 1.0, "g": 1.0, "b": 1.0, "a": 1.0},
    "mainLightStrength": 1.6,
    "mainLightDir": {"x": 55.0, "y": 135.0, "z": 0.0},   # x=pitch y=yaw(与 flarePitch/Yaw 同构)
    "flarePitch": 55.0,
    "flareYaw": 135.0,
    "fogColor": {"r": 0.812, "g": 0.910, "b": 0.961, "a": 1.0},  # #CFE8F5
    "startFog": 300.0,
    "endFog": 900.0,
    "Vignette": False,
    "characterAmbientEnable": False,
    "characterStrenght": 3.7,
    "characterLightColor": {"r": 1.0, "g": 0.890, "b": 0.776, "a": 1.0},  # #FFE3C6
}

# env-param-overrides.json 模板格式(键名与扁平结构不同)
OVERRIDES_PATCH = {
    "skyboxTextureUri": {"type": "cubeimage", "uri": SKYBOX_URI},
    "reflectionTextureUri": {"type": "cubeimage", "uri": SKYBOX_URI},
    "skyboxRotationX": 0, "skyboxRotationY": 0, "skyboxRotationZ": 0,
    "flareEnable": True, "flareAsset": 4,
    "mainLightColor": "#FFFFFF",
    "mainLightStrength": 1.6,
    "mainLightPitch": 55,
    "mainLightYaw": 135,
    "shadowStrength": 1,
    "characterAmbientEnable": False,
    "characterLightColor": "#FFE3C6",
    "characterStrenght": 3.7,
    "fogEnable": True,
    "fogColor": "#CFE8F5",
    "startFog": 300,
    "endFog": 900,
    "vignette": False,
}


def editor_is_running() -> bool:
    return subprocess.run(
        ["pgrep", "-f", "/造世界编辑器.app/Contents/MacOS/"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ).returncode == 0


def main() -> int:
    apply = "--apply" in sys.argv
    scene_path = PROJECT / "scene.data"
    scene = load_scene_data(scene_path)
    env = json.loads(scene.pcg["envParamJson"])
    changed = {k: {"old": env.get(k), "new": v} for k, v in ENV_PATCH.items() if env.get(k) != v}
    print(json.dumps({"apply": apply, "changedKeys": sorted(changed.keys())}, ensure_ascii=False, indent=2))
    for k in ("skyboxTextureUri", "mainLightDir", "mainLightStrength", "fogColor"):
        if k in changed:
            print(f"  {k}: {json.dumps(changed[k]['old'])} -> {json.dumps(changed[k]['new'])}")

    if not apply:
        print("dry-run：加 --apply 才会写回")
        return 0
    if editor_is_running():
        print("拒绝写入:编辑器正在运行。", file=sys.stderr)
        return 2

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(scene_path, BACKUP_DIR / f"scene.data.{time.strftime('%Y%m%d-%H%M%S')}.bak")
    env.update(ENV_PATCH)
    scene.pcg["envParamJson"] = json.dumps(env)
    scene_path.write_bytes(write_scene_data(scene))

    # settings/env-param-overrides.json
    ov_path = PROJECT / "settings" / "env-param-overrides.json"
    ov = json.loads(ov_path.read_text(encoding="utf-8")) if ov_path.is_file() else {"version": 1, "selected": {"scope": "official", "templateId": "env_sun"}, "overrides": {"official": {}, "user": {}}}
    shutil.copy2(ov_path, BACKUP_DIR / f"env-param-overrides.{time.strftime('%Y%m%d-%H%M%S')}.bak")
    ov.setdefault("overrides", {}).setdefault("official", {}).setdefault("env_sun", {}).setdefault("params", {}).update(OVERRIDES_PATCH)
    ov_path.write_text(json.dumps(ov, ensure_ascii=False, indent=2), encoding="utf-8")
    print("已写回 scene.data envParamJson + settings/env-param-overrides.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
