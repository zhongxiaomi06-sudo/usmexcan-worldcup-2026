#!/usr/bin/env python3
"""inject_gameplay.py — 把 gameplay/lua 的模组内嵌脚本注入 exported 的 GLB。

适用通道:.mix 成品包(GLB 原样打包,内嵌脚本随之进编辑器)。
注意:场景里按云 uri 引用的实例加载的是上传版 GLB,内嵌改动不生效——
场景级玩法请走 build_pitch.py 的 runtimeScripts 通道。

当前注入规则:
    module-speed-boost-shoe: 移除 pi-auto-pickup.lua,注入 pickup_timed.lua

用法:
    python3 tools/inject_gameplay.py           # 注入 exported/world-cup/modules
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from zaoworld.glb import load_glb, save_glb
from zaoworld.inject import inject_script, remove_script

ROOT = Path(__file__).resolve().parent.parent
MODULES = ROOT / "exported" / "world-cup" / "modules"
LUA = ROOT / "gameplay" / "lua"

RULES = {
    "module-speed-boost-shoe": {
        "remove": ["pi-auto-pickup.lua"],
        "inject": ["pickup_timed.lua"],
    },
    "module-argentina-soccer-player": {
        "remove": [],
        "inject": ["playable_ai.lua"],
    },
    "module-football": {
        "remove": ["football_module.lua", "playtest_input.lua"],
        "inject": ["playable_football.lua", "playable_match.lua"],
    },
}


def main() -> int:
    for resource_id, rule in RULES.items():
        glb_path = MODULES / resource_id / "model.glb"
        if not glb_path.exists():
            print(f"跳过(无此模组): {resource_id}")
            continue
        glb = load_glb(glb_path)
        for sid in rule["remove"]:
            if remove_script(glb, sid):
                print(f"  移除 {sid}")
        for lua_file in rule["inject"]:
            src = (LUA / lua_file).read_text(encoding="utf-8")
            inject_script(glb, lua_file, src)
            print(f"  注入 {lua_file}")
        save_glb(glb, glb_path)
        print(f"已写回: {glb_path}(hash={glb.meta.get('runtimeBehaviorSourceHash', '')[:24]}...)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
