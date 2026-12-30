#!/usr/bin/env python3
"""Build, check, and apply ZAIZAI (仔仔) 8-action scene-adapted playerAnimatorData + AvatarAnimProxy."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import uuid

import mexico_cli as mc

BASE_VERSION = "hamlet-player-uri-072c65d682a3fae2"
CONTROLLER_SCRIPT_TEMPLATE = mc.REPO_ROOT / "docs/gemini-handoff/reference/player-animation-controller.lua"


def make_patch() -> dict:
    # Verified official ZAIZAI humanoid actions from zaizai-action-catalog.json (all style="gagas")
    assets = [
        {
            "assetId": "mex.idle",
            "uri": "hamlet-ugc/aigc_editor/dev/unity/8787225656578.glb",
            "style": "gagas",
            "clips": [{"animationIndex": 0, "animationName": "MexIdle", "loop": True}],
        },
        {
            "assetId": "mex.cheer",
            "uri": "hamlet-ugc/aigc_editor/dev/unity/8787225649410.glb",
            "style": "gagas",
            "clips": [{"animationIndex": 0, "animationName": "MexCheer", "loop": False}],
        },
        {
            "assetId": "mex.sigh",
            "uri": "hamlet-ugc/aigc_editor/dev/unity/8787225654018.glb",
            "style": "gagas",
            "clips": [{"animationIndex": 0, "animationName": "MexSigh", "loop": False}],
        },
        {
            "assetId": "mex.wave",
            "uri": "hamlet-ugc/aigc_editor/dev/unity/8787225658882.glb",
            "style": "gagas",
            "clips": [{"animationIndex": 0, "animationName": "MexWave", "loop": False}],
        },
        {
            "assetId": "mex.talk",
            "uri": "hamlet-ugc/aigc_editor/dev/unity/8787225647874.glb",
            "style": "gagas",
            "clips": [{"animationIndex": 0, "animationName": "MexTalk", "loop": True}],
        },
        {
            "assetId": "mex.dance",
            "uri": "hamlet-ugc/aigc_editor/dev/unity/8787225643266.glb",
            "style": "gagas",
            "clips": [{"animationIndex": 0, "animationName": "MexDance", "loop": True}],
        },
        {
            "assetId": "mex.photo",
            "uri": "hamlet-ugc/aigc_editor/dev/unity/8787225654786.glb",
            "style": "gagas",
            "clips": [{"animationIndex": 0, "animationName": "MexPhoto", "loop": False}],
        },
    ]

    # Action IDs:
    # 1 = MexKick (builtin action_stomp for athletic pitch strike/tackle)
    # 2 = MexCheer (欢呼_01 - Goal celebration / Fan cheer)
    # 3 = MexSigh  (拍头_01 - Conceded goal / Missed penalty)
    # 4 = MexWave  (打招呼_02 - Greeting NPC on approach)
    # 5 = MexTalk  (说话_01 - Active NPC dialogue)
    # 6 = MexDance (扭动身体_01 - Mariachi stage fiesta dance)
    # 7 = MexPhoto (自拍_01 - Trophy / Pyramid / Sun Stone landmark selfie)
    action_specs = [
        (1, "MexKick", {"kind": "clip", "assetId": "hamlet.player.default.animations", "clipName": "action_stomp"}, False),
        (2, "MexCheer", {"kind": "clip", "assetId": "mex.cheer", "clipName": "MexCheer"}, True),
        (3, "MexSigh", {"kind": "clip", "assetId": "mex.sigh", "clipName": "MexSigh"}, True),
        (4, "MexWave", {"kind": "clip", "assetId": "mex.wave", "clipName": "MexWave"}, True),
        (5, "MexTalk", {"kind": "clip", "assetId": "mex.talk", "clipName": "MexTalk"}, True),
        (6, "MexDance", {"kind": "clip", "assetId": "mex.dance", "clipName": "MexDance"}, True),
        (7, "MexPhoto", {"kind": "clip", "assetId": "mex.photo", "clipName": "MexPhoto"}, True),
    ]

    child_nodes = [
        "state:Base_0/Grounded",
        "state:Base_0/Airborne",
        "smref:Base_0/Swimming",
        "smref:Base_0/Flying",
    ]
    nodes_patch = {}
    transitions_patch = {}

    for code, name, motion, interrupt_on_forward in action_specs:
        sid = f"state:Base_0/{name}"
        child_nodes.append(sid)
        nodes_patch[sid] = {
            "$add": True,
            "id": sid,
            "type": "state",
            "name": name,
            "stateMachine": "sm:Base_0",
            "speed": 1.15 if code == 1 else 1.0,
            "mirror": False,
            "motion": motion,
        }
        enter_conds = [{"parameter": "MexAction", "mode": "Equals", "threshold": code}]
        if code != 1:
            enter_conds.append({"parameter": "OnGround", "mode": "If", "threshold": 0})
        enter_id = f"tr:state:Base_0/Grounded:to_{name}"
        transitions_patch[enter_id] = {
            "$add": True,
            "id": enter_id,
            "scopeStateMachine": "sm:Base_0",
            "from": "state:Base_0/Grounded",
            "to": sid,
            "hasExitTime": False,
            "exitTime": 0.9,
            "duration": 0.12,
            "fixedDuration": True,
            "canTransitionToSelf": False,
            "conditions": enter_conds,
        }
        reset_id = f"tr:{sid}:to_Grounded_reset"
        transitions_patch[reset_id] = {
            "$add": True,
            "id": reset_id,
            "scopeStateMachine": "sm:Base_0",
            "from": sid,
            "to": "state:Base_0/Grounded",
            "hasExitTime": False,
            "exitTime": 0.9,
            "duration": 0.15,
            "fixedDuration": True,
            "canTransitionToSelf": False,
            "conditions": [{"parameter": "MexAction", "mode": "NotEqual", "threshold": code}],
        }
        jump_id = f"tr:{sid}:to_Airborne_jump"
        transitions_patch[jump_id] = {
            "$add": True,
            "id": jump_id,
            "scopeStateMachine": "sm:Base_0",
            "from": sid,
            "to": "state:Base_0/Airborne",
            "hasExitTime": False,
            "exitTime": 0.9,
            "duration": 0.10,
            "fixedDuration": True,
            "canTransitionToSelf": False,
            "conditions": [{"parameter": "OnGround", "mode": "IfNot", "threshold": 0}],
        }
        if interrupt_on_forward:
            move_id = f"tr:{sid}:to_Grounded_move"
            transitions_patch[move_id] = {
                "$add": True,
                "id": move_id,
                "scopeStateMachine": "sm:Base_0",
                "from": sid,
                "to": "state:Base_0/Grounded",
                "hasExitTime": False,
                "exitTime": 0.9,
                "duration": 0.12,
                "fixedDuration": True,
                "canTransitionToSelf": False,
                "conditions": [{"parameter": "Forward", "mode": "Greater", "threshold": 0.12}],
            }

    return {
        "baseVersion": BASE_VERSION,
        "controllerKey": "player.default",
        "clips": [],
        "assets": assets,
        "patch": {
            "motions": {
                "builtin:f70b9c3131322d34e9e23436619605d3:7400000": {
                    "kind": "clip",
                    "assetId": "mex.idle",
                    "clipName": "MexIdle",
                }
            },
            "parameters": {
                "MexAction": {"$add": True, "type": "Int", "default": 0},
            },
            "stateMachines": {
                "sm:Base_0": {
                    "childNodes": child_nodes,
                }
            },
            "nodes": nodes_patch,
            "transitions": transitions_patch,
        },
    }


def main() -> None:
    inst = mc.discover_mexico_instance()
    patch = make_patch()

    # Save patch inside workspace docs for CLI check/build, and mirror to build/gemini/mexico
    ws_docs = mc.PREFAB_PATH / "docs"
    ws_docs.mkdir(parents=True, exist_ok=True)
    patch_ws_path = ws_docs / "mexico-player-animation.patch.json"
    out_ws_path = ws_docs / "player-animation.json"
    patch_ws_path.write_text(json.dumps(patch, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (mc.BUILD_DIR / "mexico-player-animation.patch.json").write_text(
        json.dumps(patch, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    chk = mc.run_awc(
        "authoring",
        "player",
        "animation",
        "check",
        "--workspace",
        str(mc.WORKSPACE_PATH),
        "--file",
        str(patch_ws_path),
        instance_id=inst,
    )
    print("player animation check OK:", json.dumps(chk, ensure_ascii=False)[:400])

    bld = mc.run_awc(
        "authoring",
        "player",
        "animation",
        "build",
        "--workspace",
        str(mc.WORKSPACE_PATH),
        "--file",
        str(patch_ws_path),
        "--out",
        str(out_ws_path),
        instance_id=inst,
    )
    print("player animation build OK:", json.dumps(bld, ensure_ascii=False)[:400])

    built_json = json.loads(out_ws_path.read_text(encoding="utf-8"))
    shutil.copy2(out_ws_path, mc.BUILD_DIR / "player-animation-built.json")
    # Remove large intermediate docs inside prefab so prefab stays lean; playerAnimatorData is saved into prefab.json!
    out_ws_path.unlink(missing_ok=True)
    patch_ws_path.unlink(missing_ok=True)

    player_anim_data = built_json.get("playerAnimatorData") or built_json.get("data", {}).get("playerAnimatorData")
    assert isinstance(player_anim_data, dict), f"Missing playerAnimatorData dict, keys={list(built_json.keys())}"
    ctrl_lua_src = CONTROLLER_SCRIPT_TEMPLATE.read_text(encoding="utf-8")

    # Apply playerAnimatorData + create/reuse unique AvatarAnimProxy at root (parent: null) and bind controller script
    req_id = f"mexico-zaizai-anim-{uuid.uuid4().hex[:8]}"
    exec_js = mc.BUILD_DIR / f"{req_id}.js"
    js_code = f"""
await scene.document.setPlayerAnimation({json.dumps(player_anim_data, ensure_ascii=False)});
const queried = await scene.nodes.query({{name: {{equals: "AvatarAnimProxy"}}}});
let proxyHandle = null;
for (const item of (queried.items || [])) {{
  if (item.name === "AvatarAnimProxy") {{
    proxyHandle = item.handle;
    break;
  }}
}}
if (!proxyHandle) {{
  proxyHandle = await scene.nodes.create({{name: "AvatarAnimProxy", parent: null}});
}}
const bindingsResp = await scene.scripts.bindings([proxyHandle]);
let hasInit = false;
for (const b of (bindingsResp.items || [])) {{
  if ((b.filePath || "").includes("player_animation_controller")) {{
    hasInit = true;
  }}
}}
let initScriptId = null;
if (!hasInit) {{
  const scr = await scene.scripts.create({{
    path: "player_animation_controller.lua",
    content: {json.dumps(ctrl_lua_src, ensure_ascii=False)}
  }});
  initScriptId = typeof scr === "string" ? scr : (scr.id || scr.handle);
  await scene.scripts.bind({{nodes: [proxyHandle], script: initScriptId}});
}}
return {{proxyHandle, initScriptId, hasInit}};
"""
    exec_js.write_text(js_code.strip() + "\n", encoding="utf-8")
    rev = mc.current_revision(inst)
    applied = mc.run_awc(
        "authoring",
        "prefab",
        "execute",
        mc.PREFAB_ID,
        "--file",
        str(exec_js),
        "--revision",
        rev,
        "--workspace-id",
        mc.WORKSPACE_ID,
        "--request-id",
        req_id,
        instance_id=inst,
    )
    print("Applied ZAIZAI playerAnimatorData + AvatarAnimProxy:", json.dumps(applied["data"]["result"], ensure_ascii=False))
    (mc.BUILD_DIR / "phase2-zaizai-anim-receipt.json").write_text(
        json.dumps(applied, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
