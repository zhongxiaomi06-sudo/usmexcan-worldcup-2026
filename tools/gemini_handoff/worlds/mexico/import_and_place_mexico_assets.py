#!/usr/bin/env python3
"""Import, check, archive, and assemble the 8 Mexican 3A landmark & prop models into worldcup-mexico."""
from __future__ import annotations

import json
import math
from pathlib import Path
import uuid

import mexico_cli as mc

MODELS_DIR = mc.BUILD_DIR / "models"

ASSET_SPECS = [
    ("model-mex-sunstone-arch", "mex-sunstone-arch.glb", "阿兹特克太阳石凯旋门"),
    ("model-mex-mariachi-kiosk", "mex-mariachi-kiosk.glb", "玛利亚奇八角音乐舞台"),
    ("model-mex-taqueria-facade", "mex-taqueria-facade.glb", "墨西哥塔可彩绘商铺门廊"),
    ("model-mex-pyramid-sol", "mex-pyramid-sol.glb", "特奥蒂瓦坎太阳金字塔"),
    ("model-mex-lucha-ring", "mex-lucha-ring.glb", "卢查自由摔角竞技擂台"),
    ("model-mex-trophy-podium", "mex-trophy-podium.glb", "2026大力神杯打卡圣坛"),
    ("model-mex-papel-arch", "mex-papel-arch.glb", "墨西哥剪纸彩旗街巷跨架"),
    ("model-mex-sun-medallion", "mex-sun-medallion.glb", "阿兹特克太阳金徽"),
]


def quat_y(deg: float) -> dict[str, float]:
    rad = math.radians(deg) * 0.5
    return {"x": 0.0, "y": round(math.sin(rad), 7), "z": 0.0, "w": round(math.cos(rad), 7)}


def main() -> None:
    inst = mc.discover_mexico_instance()
    receipt_path = mc.BUILD_DIR / "phase3-model-uris.json"
    uris: dict[str, dict] = json.loads(receipt_path.read_text(encoding="utf-8")) if receipt_path.exists() else {}

    for res_id, fname, display_name in ASSET_SPECS:
        glb_path = MODELS_DIR / fname
        assert glb_path.is_file(), f"Missing GLB: {glb_path}"
        entry = uris.get(res_id, {})
        res_dir = mc.PREFAB_PATH / "assets/models" / res_id

        if not res_dir.exists():
            imp = mc.run_awc(
                "authoring",
                "resource",
                "model",
                "import",
                res_id,
                "--prefab",
                mc.PREFAB_ID,
                "--workspace-id",
                mc.WORKSPACE_ID,
                "--glb",
                str(glb_path),
                instance_id=inst,
            )
            entry["import"] = imp
            # Update displayName in meta.json for editor clarity
            meta_p = res_dir / "meta.json"
            if meta_p.is_file():
                meta = json.loads(meta_p.read_text(encoding="utf-8"))
                meta["displayName"] = display_name
                meta_p.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        if "uri" not in entry:
            chk = mc.run_awc(
                "authoring",
                "resource",
                "model",
                "check",
                res_id,
                "--prefab",
                mc.PREFAB_ID,
                "--workspace-id",
                mc.WORKSPACE_ID,
                instance_id=inst,
            )
            arc = mc.run_awc(
                "authoring",
                "resource",
                "archive",
                res_id,
                "--kind",
                "model",
                "--prefab",
                mc.PREFAB_ID,
                "--workspace-id",
                mc.WORKSPACE_ID,
                instance_id=inst,
            )
            data = arc.get("data", arc)
            uri = data.get("uri") or data.get("result", {}).get("uri")
            if not uri:
                res_json = json.loads((res_dir / "package/resource.json").read_text(encoding="utf-8"))
                uri = res_json.get("uri")
            assert uri, f"No archive URI for {res_id}: {arc}"
            entry["check"] = {"ok": chk.get("ok", True)}
            entry["uri"] = uri
            uris[res_id] = entry
            receipt_path.write_text(json.dumps(uris, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Archived {res_id} ({display_name}) -> {entry['uri'][-26:]}")

    # Placements in n1 (worldcup-root) local coordinates (World = Local + (128, 0, 128))
    placements = [
        ("mex-arch-west", uris["model-mex-sunstone-arch"]["uri"], -68.0, 0.02, 0.0, 90.0, True),
        ("mex-arch-south", uris["model-mex-sunstone-arch"]["uri"], 0.0, 0.02, 108.0, 0.0, True),
        ("mex-mariachi-stage", uris["model-mex-mariachi-kiosk"]["uri"], -98.0, 0.02, 0.0, 90.0, True),
        ("mex-shop-taqueria", uris["model-mex-taqueria-facade"]["uri"], -93.5, 0.02, -18.0, -90.0, True),
        ("mex-shop-horchata", uris["model-mex-taqueria-facade"]["uri"], -93.5, 0.02, 0.0, -90.0, True),
        ("mex-shop-tricolor", uris["model-mex-taqueria-facade"]["uri"], -93.5, 0.02, 18.0, -90.0, True),
        ("mex-pyramid-sol", uris["model-mex-pyramid-sol"]["uri"], 0.0, 0.02, -96.0, 0.0, True),
        ("mex-lucha-ring", uris["model-mex-lucha-ring"]["uri"], 88.0, 0.02, 96.0, 0.0, True),
        ("mex-trophy-shrine-east", uris["model-mex-trophy-podium"]["uri"], 88.0, 0.02, 0.0, -90.0, True),
        ("mex-trophy-shrine-mirador", uris["model-mex-trophy-podium"]["uri"], -96.0, 0.02, -96.0, 135.0, True),
        ("mex-papel-west-1", uris["model-mex-papel-arch"]["uri"], -80.0, 0.02, -14.0, 90.0, False),
        ("mex-papel-west-2", uris["model-mex-papel-arch"]["uri"], -80.0, 0.02, 0.0, 90.0, False),
        ("mex-papel-west-3", uris["model-mex-papel-arch"]["uri"], -80.0, 0.02, 14.0, 90.0, False),
        ("mex-papel-north-1", uris["model-mex-papel-arch"]["uri"], 0.0, 0.02, 54.0, 0.0, False),
    ]

    crown_handles = [
        "n923", "n942", "n961", "n980", "n999", "n1018",
        "n1826", "n1845", "n1864", "n1883", "n1902", "n1921", "n1940", "n1959",
    ]
    medallion_uri = uris["model-mex-sun-medallion"]["uri"]

    # Execute in small batches of 4 so each Scene SDK transaction completes well within QuickJS timeout
    # Step A: Open central royal avenue barriers
    avenue_id = f"mexico-open-avenue-{uuid.uuid4().hex[:6]}"
    avenue_js = mc.BUILD_DIR / f"{avenue_id}.js"
    avenue_js.write_text(
        "\n".join(
            [
                "await scene.transforms.set({nodes: ['n2008'], space: 'local', scope: 'subtree', value: {position: {x: -60, y: 0.02, z: -28}, rotation: {x:0,y:0,z:0,w:1}, scale: {x:1,y:1,z:1}}});",
                "await scene.transforms.set({nodes: ['n2015'], space: 'local', scope: 'subtree', value: {position: {x: -72, y: 0.02, z: 28}, rotation: {x:0,y:0,z:0,w:1}, scale: {x:1,y:1,z:1}}});",
                "return {avenueOpened: true};",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    mc.run_awc(
        "authoring", "prefab", "execute", mc.PREFAB_ID,
        "--file", str(avenue_js), "--revision", mc.current_revision(inst),
        "--workspace-id", mc.WORKSPACE_ID, "--request-id", avenue_id, instance_id=inst,
    )

    # Step B: Place 14 Mexican 3A landmark instances in batches of 3
    all_placed = []
    batch_sz = 3
    for b_idx in range(0, len(placements), batch_sz):
        chunk = placements[b_idx : b_idx + batch_sz]
        js_lines = [
            "const placed = [];",
            "async function upsertLandmark(name, uri, x, y, z, rot, collide) {",
            "  const existing = await scene.nodes.query({subtree: 'n1', name: {equals: name}});",
            "  let root = (existing.items && existing.items[0]) ? existing.items[0].handle : null;",
            "  if (!root) {",
            "    const inst = await scene.assets.instantiateModel({resource: uri, parent: 'n1', name});",
            "    root = inst.root || inst.handle || inst;",
            "  }",
            "  await scene.transforms.set({nodes: [root], space: 'local', scope: 'subtree', value: {position: {x, y, z}, rotation: rot, scale: {x: 1, y: 1, z: 1}}});",
            "  if (collide) {",
            "    const cur = await scene.components.get({nodes: [root], type: 'physicsColliderData'});",
            "    const hasCol = cur.items && cur.items[0] && cur.items[0].values !== null;",
            "    const colVal = {enableCollision: true, enableRigidBody: false};",
            "    if (hasCol) { await scene.components.set({nodes: [root], type: 'physicsColliderData', values: colVal}); }",
            "    else { await scene.components.add({nodes: [root], type: 'physicsColliderData', values: colVal}); }",
            "  }",
            "  placed.push({name, root});",
            "}",
        ]
        for name, uri, x, y, z, yaw_deg, col in chunk:
            js_lines.append(
                f"await upsertLandmark({json.dumps(name)}, {json.dumps(uri)}, {x}, {y}, {z}, {json.dumps(quat_y(yaw_deg))}, {'true' if col else 'false'});"
            )
        js_lines.append("return {placed};")
        req_id = f"mexico-landmarks-b{b_idx // batch_sz}-{uuid.uuid4().hex[:6]}"
        js_file = mc.BUILD_DIR / f"{req_id}.js"
        js_file.write_text("\n".join(js_lines) + "\n", encoding="utf-8")
        res = mc.run_awc(
            "authoring", "prefab", "execute", mc.PREFAB_ID,
            "--file", str(js_file), "--revision", mc.current_revision(inst),
            "--workspace-id", mc.WORKSPACE_ID, "--request-id", req_id, instance_id=inst,
        )
        batch_placed = res["data"]["result"]["placed"]
        all_placed.extend(batch_placed)
        print(f"Landmark batch {b_idx // batch_sz}: {[p['name'] for p in batch_placed]}")

    # Step C: Replace 14 medieval crowns with Azteca Golden Sun Medallions in batches of 4
    all_medallions = []
    m_batch_sz = 4
    for m_idx in range(0, len(crown_handles), m_batch_sz):
        c_chunk = list(enumerate(crown_handles, 1))[m_idx : m_idx + m_batch_sz]
        js_lines = ["const medallions = [];"]
        for idx, _ch in c_chunk:
            cname = f"kingdom-crown-{idx}"
            js_lines.extend(
                [
                    f"{{ const q = await scene.nodes.query({{subtree: 'n1', name: {{equals: {json.dumps(cname)}}}}});",
                    "  if (q.items && q.items[0]) {",
                    f"    const r = await scene.assets.replaceModel({{root: q.items[0].handle, replacement: {json.dumps(medallion_uri)}}});",
                    f"    medallions.push({{name: {json.dumps(cname)}, root: r.root}});",
                    "  }",
                    "}",
                ]
            )
        js_lines.append("return {medallions};")
        req_id = f"mexico-medallions-b{m_idx // m_batch_sz}-{uuid.uuid4().hex[:6]}"
        js_file = mc.BUILD_DIR / f"{req_id}.js"
        js_file.write_text("\n".join(js_lines) + "\n", encoding="utf-8")
        res = mc.run_awc(
            "authoring", "prefab", "execute", mc.PREFAB_ID,
            "--file", str(js_file), "--revision", mc.current_revision(inst),
            "--workspace-id", mc.WORKSPACE_ID, "--request-id", req_id, instance_id=inst,
        )
        m_items = res["data"]["result"]["medallions"]
        all_medallions.extend(m_items)
        print(f"Medallion batch {m_idx // m_batch_sz}: {[m['name'] for m in m_items]}")

    receipt = {"placed": all_placed, "medallions": all_medallions, "finalRevision": mc.current_revision(inst)}
    (mc.BUILD_DIR / "phase3-placement-receipt.json").write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"COMPLETE: Placed {len(all_placed)} landmarks & replaced {len(all_medallions)}/14 Sun Medallions!")


if __name__ == "__main__":
    main()
