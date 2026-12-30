#!/usr/bin/env python3
"""Configure and verify 7-clip ugcAnimatorData on all 21 AI football players (10 Home + 11 Away)."""
from __future__ import annotations

import json
from pathlib import Path
import uuid

import mexico_cli as mc

EXPECTED_CLIPS = [
    {"name": "Idle", "loop": True},
    {"name": "Run", "loop": True},
    {"name": "Kick", "loop": False},
    {"name": "SlideTackle", "loop": False},
    {"name": "GoalkeeperDive", "loop": False},
    {"name": "Header", "loop": False},
    {"name": "Celebrate", "loop": False},
]
EXPECTED_NAMES = {c["name"] for c in EXPECTED_CLIPS}


def run_skill(inst: str, skill_id: str, op_id: str, exec_id: str, argv: list[str]) -> dict:
    res = mc.run_awc(
        "authoring",
        "skill",
        "run",
        skill_id,
        "--workspace",
        str(mc.WORKSPACE_PATH),
        "--prefab",
        mc.PREFAB_ID,
        "--operation-id",
        op_id,
        "--execution-id",
        exec_id,
        "--argv",
        json.dumps(argv, ensure_ascii=False),
        instance_id=inst,
    )
    payload = res.get("data", res)
    if isinstance(payload, dict) and payload.get("exitCode", 0) != 0:
        raise RuntimeError(f"Skill {skill_id} failed: {payload}")
    if isinstance(payload, dict) and isinstance(payload.get("stdout"), str) and payload["stdout"].strip():
        return json.loads(payload["stdout"])
    if isinstance(payload, dict) and isinstance(payload.get("result"), dict):
        return payload["result"]
    return payload


def main() -> None:
    inst = mc.discover_mexico_instance()
    home_nodes = [(f"fresh-home-{i:02d}", f"n{3256 + i}") for i in range(1, 11)]
    away_nodes = [(f"fresh-away-{i:02d}", f"n{3266 + i}") for i in range(1, 12)]
    all_nodes = [h for _, h in home_nodes + away_nodes]

    # Step 1: Read current ugcAnimatorData across all 21 players
    before = mc.run_awc(
        "authoring",
        "prefab",
        "read",
        mc.PREFAB_ID,
        "components.get",
        "--args",
        json.dumps([{"nodes": all_nodes, "type": "ugcAnimatorData"}]),
        "--workspace-id",
        mc.WORKSPACE_ID,
        instance_id=inst,
    )
    before_map = {item["node"]: item["values"] is not None for item in before["data"]["result"]["items"]}
    print("Before binding configured count:", sum(before_map.values()), "/ 21")

    req_id = f"mexico-21players-anim-{uuid.uuid4().hex[:8]}"
    op_res = mc.run_awc(
        "authoring",
        "skill",
        "operation",
        "start",
        "--workspace",
        str(mc.WORKSPACE_PATH),
        "--prefab",
        mc.PREFAB_ID,
        "--request-id",
        req_id,
        "--intent",
        "正式生成并绑定墨西哥主队与客队21名AI球员的7动作控制器",
        instance_id=inst,
    )
    op_id = op_res.get("data", op_res)["operationId"]

    tmp_exec_dir = mc.BUILD_DIR / "anim-js"
    tmp_exec_dir.mkdir(parents=True, exist_ok=True)

    try:
        # Step 2: Generate official config on ONE Home player (n3260) and ONE Away player (n3267) if not yet bound
        for sample_label, sample_name, sample_handle in [
            ("home", "fresh-home-04", "n3260"),
            ("away", "fresh-away-01", "n3267"),
        ]:
            if before_map.get(sample_handle):
                print(f"Representative {sample_name} ({sample_handle}) already bound; reusing.")
                continue
            inspected = run_skill(
                inst,
                "inspect-instance-animations",
                op_id,
                f"inspect-{sample_name}",
                ["--config", json.dumps({"prefabId": mc.PREFAB_ID, "nodeHandle": sample_handle})],
            )
            found_names = {c["name"] for c in inspected["animations"]}
            if found_names != EXPECTED_NAMES:
                raise RuntimeError(f"Clip mismatch on {sample_name} ({sample_handle}): {sorted(found_names)}")

            rel_out = f"wprefabs/{mc.PREFAB_ID}/.tmp/scene-execute/{sample_name}-{req_id}.js"
            cfg = {
                "prefabId": mc.PREFAB_ID,
                "nodeHandle": sample_handle,
                "localClips": EXPECTED_CLIPS,
                "options": {"defaultStateName": "Idle"},
            }
            gen_receipt = run_skill(
                inst,
                "generate-animation-config",
                op_id,
                f"gen-{sample_name}",
                ["--config", json.dumps(cfg, ensure_ascii=False), "--output", rel_out],
            )
            js_path = mc.WORKSPACE_PATH / rel_out
            rev = mc.current_revision(inst)
            exec_res = mc.run_awc(
                "authoring",
                "prefab",
                "execute",
                mc.PREFAB_ID,
                "--file",
                str(js_path),
                "--revision",
                rev,
                "--workspace-id",
                mc.WORKSPACE_ID,
                "--request-id",
                f"{req_id}-single-{sample_label}",
                instance_id=inst,
            )
            before_map[sample_handle] = True
            print(f"Single representative {sample_name} ({sample_handle}) bound OK; clips={gen_receipt.get('animationNames')}, rev={exec_res['data']['revision'][:12]}")

        # Step 3: Read back verified official values from n3260 (Home) and n3267 (Away)
        verified_pair = mc.run_awc(
            "authoring",
            "prefab",
            "read",
            mc.PREFAB_ID,
            "components.get",
            "--args",
            json.dumps([{"nodes": ["n3260", "n3267"], "type": "ugcAnimatorData"}]),
            "--workspace-id",
            mc.WORKSPACE_ID,
            instance_id=inst,
        )["data"]["result"]["items"]
        home_values = next(x["values"] for x in verified_pair if x["node"] == "n3260")
        away_values = next(x["values"] for x in verified_pair if x["node"] == "n3267")
        assert home_values is not None and away_values is not None

        # Step 4: Use scene.components.add on nodes missing ugcAnimatorData (root cause of Component presence mismatch!)
        missing_home = [h for _, h in home_nodes if not before_map.get(h)]
        missing_away = [h for _, h in away_nodes if not before_map.get(h)]

        if missing_home or missing_away:
            batch_js = tmp_exec_dir / f"apply-remaining-players-{req_id}.js"
            js_lines = []
            if missing_home:
                op_h = {"nodes": missing_home, "type": "ugcAnimatorData", "values": home_values}
                js_lines.append(f"await scene.components.add({json.dumps(op_h, ensure_ascii=False)});")
            if missing_away:
                op_a = {"nodes": missing_away, "type": "ugcAnimatorData", "values": away_values}
                js_lines.append(f"await scene.components.add({json.dumps(op_a, ensure_ascii=False)});")
            js_lines.append(f"return {{homeAdded: {len(missing_home)}, awayAdded: {len(missing_away)}}};")
            batch_js.write_text("\n".join(js_lines) + "\n", encoding="utf-8")

            rev = mc.current_revision(inst)
            batch_res = mc.run_awc(
                "authoring",
                "prefab",
                "execute",
                mc.PREFAB_ID,
                "--file",
                str(batch_js),
                "--revision",
                rev,
                "--workspace-id",
                mc.WORKSPACE_ID,
                "--request-id",
                f"{req_id}-batch-all",
                instance_id=inst,
            )
            print("Batch add result:", batch_res["data"]["result"])

        # Clean up temporary .tmp/scene-execute files inside wprefab so prefab stays lean
        tmp_inside = mc.PREFAB_PATH / ".tmp"
        if tmp_inside.is_dir():
            for f in tmp_inside.rglob("*.js"):
                f.unlink(missing_ok=True)
    finally:
        mc.run_awc("authoring", "skill", "operation", "finish", op_id, instance_id=inst)

    # Step 5: Read back all 21 nodes and assert 21/21 configured with 7 clips!
    after = mc.run_awc(
        "authoring",
        "prefab",
        "read",
        mc.PREFAB_ID,
        "components.get",
        "--args",
        json.dumps([{"nodes": all_nodes, "type": "ugcAnimatorData"}]),
        "--workspace-id",
        mc.WORKSPACE_ID,
        instance_id=inst,
    )
    items = after["data"]["result"]["items"]
    summary = []
    for item in items:
        v = item["values"]
        assert v is not None, f"Node {item['node']} still has null ugcAnimatorData!"
        clips = [c["animationName"] for c in v["animationAssets"][0]["clips"]]
        assert set(clips) == EXPECTED_NAMES, f"Node {item['node']} clips mismatch: {clips}"
        summary.append(
            {
                "node": item["node"],
                "uri": v["animationAssets"][0]["assetData"]["uri"],
                "assetId": v["embeddedAnimationAssetId"],
                "clips": clips,
            }
        )

    receipt = {
        "requestId": req_id,
        "operationId": op_id,
        "revision": after["data"]["revision"],
        "configuredCount": len(summary),
        "players": summary,
    }
    out_file = mc.BUILD_DIR / "phase1-21players-animation-receipt.json"
    out_file.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"VERIFIED: {len(summary)}/21 AI players bound with 7 animations! Receipt: {out_file}")


if __name__ == "__main__":
    main()
