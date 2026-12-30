#!/usr/bin/env python3
"""fix_env.py — 环境参数修正:火星天空盒 → 球场白日,雾色去蓝。

读 exported/world-cup/env.json,产出 build/world-cup/env-param-overrides.json
(文件名对齐编辑器 settings/env-param-overrides.json,可直接覆盖回项目)。

TODO: SKYBOX_URI / REFLECTION_URI 为占位,世界杯天空盒资源就绪后替换。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

SKYBOX_URI = "hamlet-ugc/aigc_editor/StadiumSky_day01.tga"  # TODO: 替换为真实资源
REFLECTION_URI = "hamlet-ugc/aigc_editor/StadiumSky_day01.tga"  # TODO: 同上

# 球场正午光照调校(相对 MarsWorld 原值的 diff)
PARAM_OVERRIDES = {
    "skyboxTextureUri": {"type": "cubeimage", "uri": SKYBOX_URI},
    "reflectionTextureUri": {"type": "cubeimage", "uri": REFLECTION_URI},
    "skyboxRotationX": 0,
    "skyboxRotationZ": 0,
    "mainLightColor": "#FFFFFF",
    "mainLightStrength": 1.6,
    "mainLightPitch": 55,
    "mainLightYaw": 135,
    "fogColor": "#CFE8F5",
    "startFog": 300,
    "endFog": 900,
    "vignette": False,
}


def fix_env(env: dict) -> dict:
    params = env["overrides"]["official"]["env_sun"]["params"]
    params.update(PARAM_OVERRIDES)
    return env


def main(argv: list[str]) -> int:
    src = Path(argv[1]) if len(argv) > 1 else Path("exported/world-cup/env.json")
    out = Path(argv[2]) if len(argv) > 2 else Path("build/world-cup/env-param-overrides.json")
    env = json.loads(src.read_text(encoding="utf-8"))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(fix_env(env), ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"已写出: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
