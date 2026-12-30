#!/usr/bin/env python3
"""Structural release gate for the playable World Cup scene; no editor writes."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SCENE = Path.home() / "Library/Application Support/AI World Creator/projects/project_wxxc7tqh/scene.data"
EXPECTED_BLENDER = {"blender-football", "blender-goal", "blender-player", "blender-stand"}
EXPECTED_AI = {
    "AI球员-1", "AI球员-2", "AI球员-3",
    *(f"full-match-home-{i:02}" for i in [*range(1, 10), 11]),
    *(f"full-match-away-{i:02}" for i in [1, *range(5, 12)]),
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("scene", nargs="?", type=Path, default=DEFAULT_SCENE)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    raw = args.scene.read_bytes()
    checks = []

    def check(name, ok, detail):
        checks.append({"name": name, "status": "passed" if ok else "failed", "detail": detail})

    with zipfile.ZipFile(args.scene) as zf:
        check("zip_integrity", zf.testzip() is None, "scene.data ZIP readable")
        pcg = json.loads(zf.read("SerializePcgData.json"))
    nodes = pcg["nodeTransformDatas"]
    by_name = {}
    for node in nodes:
        by_name.setdefault(node.get("nodeName"), []).append(node)
    check("node_count", len(nodes) == 74, {"expected": 74, "actual": len(nodes)})
    check("unique_node_ids", len({n["id"] for n in nodes}) == len(nodes), "node IDs unique")
    check("spawn_count", sum(n.get("tag") == "BornPoint" for n in nodes) == 1, "one spawn")
    check("player_structure", all(name in by_name for name in EXPECTED_AI), "21 AI nodes plus local avatar")
    check("blender_structure", all(name in by_name and by_name[name][0].get("isActive", True)
                                  for name in EXPECTED_BLENDER),
          "four Blender nodes active for the verified build")
    check("goal_structure", len(by_name.get("module-goal", [])) == 2, "two goals")
    check("corner_flags", len(by_name.get("module-corner-flag", [])) == 4, "four corner flags")
    check("stands", len(by_name.get("module-stand", [])) == 4, "four stands")
    check("ball", len(by_name.get("module-football", [])) == 1, "one ball")

    missing = [n.get("nodeName") for n in nodes if n.get("assetData") and
               (not n["assetData"].get("uri") or not n["assetData"].get("assetID"))]
    check("asset_identity", not missing, {"missing": missing})
    scripts = pcg.get("runtimeScripts", {})
    broken = []
    for node in nodes:
        for binding in node.get("runtimeScriptBindings") or []:
            if binding.get("scriptId") not in scripts:
                broken.append({"node": node.get("nodeName"), "script": binding.get("scriptId")})
    check("script_references", not broken, {"broken": broken})
    bound = {n.get("nodeName"): len(n.get("runtimeScriptBindings") or []) for n in nodes if n.get("runtimeScriptBindings")}
    check("playable_bindings", not bound, {"sceneBindings": bound, "runtime": "embedded GLB scripts"})
    check("ai_motion_enabled", all(by_name[name][0]["assetData"]["assetID"] == "11339919484162" for name in EXPECTED_AI),
          "21 players use the registered motion-enabled GLB")
    expected_scale = 1.8 / 1.8811709880828857
    check("player_scale", all(abs(by_name[name][0]["scale"]["y"] - expected_scale) < 0.0001 for name in EXPECTED_AI),
          {"targetHeightMeters": 1.8, "scale": expected_scale})
    check("ai_not_blocking", all((by_name[name][0].get("physicsColliderData") or {}).get("enableCollision") is False
                                 for name in EXPECTED_AI), "AI colliders do not block the local avatar")
    ball = by_name["module-football"][0]
    physics = ball.get("physicsColliderData") or {}
    check("ball_collision", physics.get("enableCollision") is True and physics.get("enableRigidBody") is True
          and physics.get("useGravity") is True and physics.get("isKinematic") is False, physics)
    spawn = next(n for n in nodes if n.get("tag") == "BornPoint")
    distance = ((spawn["pos"]["x"] - 128) ** 2 + (spawn["pos"]["z"] - 128) ** 2) ** 0.5
    check("spawn_near_ball", distance <= 5 and spawn["pos"]["y"] > 70, {"distance": distance, "y": spawn["pos"]["y"]})
    env = json.loads(pcg.get("envParamJson", "{}"))
    check("lighting", env.get("skyboxTextureUri") == "hamlet-ugc/aigc_editor/MarsWorld_sky01.tga"
          and abs(env.get("mainLightStrength", 0) - 1.6) < 0.01,
          {"skybox": env.get("skyboxTextureUri"), "strength": env.get("mainLightStrength")})
    check("clear_weather", env.get("weatherEffectEnable") is False,
          {"weatherEffectEnable": env.get("weatherEffectEnable"), "mode": "clear-day"})
    qr = ROOT / "build/modeling-comparison/mobile-preview-qr.png"
    check("mobile_preview_entry", qr.is_file() and qr.stat().st_size > 10000, str(qr))

    report = {"status": "passed" if all(c["status"] == "passed" for c in checks) else "failed",
              "scene": str(args.scene), "sha256": hashlib.sha256(raw).hexdigest(), "checks": checks,
              "visualRuntimeBoundary": "Structural checks do not prove every asset renders or full football rules work."}
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
