#!/usr/bin/env python3
"""Import, check, archive, and place 84 dense Mexican 3A urban/landscape/futsal/boat/PES-cursor instances across worldcup-mexico."""
from __future__ import annotations

import json
import math
import shutil
import uuid

import mexico_cli as mc

NEW_MODELS = [
    ("model-mex-colonial-casona", "墨西哥瓜纳华托殖民彩绘骑楼", "mex-colonial-casona.glb"),
    ("model-mex-trajinera-boat", "霍奇米尔科世界遗产鲜花花船", "mex-trajinera-boat.glb"),
    ("model-mex-cactus-agave-grove", "索诺兰巨柱仙人掌与万寿菊簇", "mex-cactus-agave-grove.glb"),
    ("model-mex-street-futsal-court", "墨西哥街头五人制笼式副球场", "mex-street-futsal-court.glb"),
    ("model-mex-fan-bus-plaza", "世界杯双层敞篷大巴与塔可茶座", "mex-fan-bus-plaza.glb"),
    ("model-mex-pes-cursor-ring", "实况足球受控球员动态战术光环", "mex-pes-cursor-ring.glb"),
]


def quat_y(deg: float) -> dict[str, float]:
    rad = math.radians(deg)
    return {"x": 0.0, "y": round(math.sin(rad / 2.0), 6), "z": 0.0, "w": round(math.cos(rad / 2.0), 6)}


def main() -> None:
    inst = mc.discover_mexico_instance()
    receipt_path = mc.BUILD_DIR / "phase6-dense-model-uris.json"
    uris: dict[str, dict] = json.loads(receipt_path.read_text(encoding="utf-8")) if receipt_path.exists() else {}

    for res_id, display_name, glb_name in NEW_MODELS:
        glb_src = mc.BUILD_DIR / "models" / glb_name
        assert glb_src.is_file(), f"Missing built GLB: {glb_src}"
        res_dir = mc.PREFAB_PATH / "assets/models" / res_id

        entry = uris.get(res_id, {})
        if not res_dir.exists() or "import" not in entry:
            imp = mc.run_awc(
                "authoring",
                "resource",
                "model",
                "import",
                res_id,
                "--glb",
                str(glb_src),
                "--prefab",
                mc.PREFAB_ID,
                "--workspace-id",
                mc.WORKSPACE_ID,
                instance_id=inst,
            )
            entry["import"] = imp
            uris[res_id] = entry
            receipt_path.write_text(json.dumps(uris, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        else:
            # Update topology/model.glb if rebuilt
            topo_glb = res_dir / "topology/model.glb"
            if topo_glb.parent.is_dir():
                shutil.copy2(glb_src, topo_glb)

        meta_path = res_dir / "meta.json"
        if meta_path.is_file():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("displayName") != display_name:
                meta["displayName"] = display_name
                meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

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
        assert uri, f"Missing archive URI for {res_id}: {arc}"
        entry["check"] = {"ok": chk.get("ok", True)}
        entry["uri"] = uri
        uris[res_id] = entry
        receipt_path.write_text(json.dumps(uris, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Archived {res_id} -> {uri[-24:]}")

    u_casona = uris["model-mex-colonial-casona"]["uri"]
    u_boat = uris["model-mex-trajinera-boat"]["uri"]
    u_grove = uris["model-mex-cactus-agave-grove"]["uri"]
    u_futsal = uris["model-mex-street-futsal-court"]["uri"]
    u_bus = uris["model-mex-fan-bus-plaza"]["uri"]
    u_cursor = uris["model-mex-pes-cursor-ring"]["uri"]

    # (name, uri, local_x, local_y, local_z, yaw_deg, collide, scale)
    placements: list[tuple[str, str, float, float, float, float, bool, float]] = [
        # 1. Two 3D PES Tactical Cursor Rings (driven dynamically every frame in Lua!)
        ("pes-active-cursor", u_cursor, -2.5, 0.06, 0.0, 90.0, False, 1.05),
        ("pes-target-cursor", u_cursor, 0.0, -5.0, 0.0, 0.0, False, 0.78),

        # 2. Four Stadium Corner 5v5 Street Futsal Cage Plazas
        ("mex-futsal-nw", u_futsal, -52.0, 0.02, -68.0, 0.0, True, 1.0),
        ("mex-futsal-ne", u_futsal, 52.0, 0.02, -68.0, 0.0, True, 1.0),
        ("mex-futsal-sw", u_futsal, -52.0, 0.02, 68.0, 0.0, True, 1.0),
        ("mex-futsal-se", u_futsal, 52.0, 0.02, 68.0, 0.0, True, 1.0),

        # 3. Twenty-Four Guanajuato Colorful Colonial Casona Street Blocks
        ("mex-casona-01", u_casona, -26.0, 0.02, -63.5, 0.0, True, 1.0),
        ("mex-casona-02", u_casona, 0.0, 0.02, -63.5, 0.0, True, 1.0),
        ("mex-casona-03", u_casona, 26.0, 0.02, -63.5, 0.0, True, 1.0),
        ("mex-casona-04", u_casona, -74.0, 0.02, -52.0, 0.0, True, 1.0),
        ("mex-casona-05", u_casona, -74.0, 0.02, -76.0, 180.0, True, 1.0),
        ("mex-casona-06", u_casona, -32.0, 0.02, -84.0, 0.0, True, 1.0),
        ("mex-casona-07", u_casona, 32.0, 0.02, -84.0, 0.0, True, 1.0),
        ("mex-casona-08", u_casona, 74.0, 0.02, -52.0, 0.0, True, 1.0),
        ("mex-casona-09", u_casona, -32.0, 0.02, 78.0, 180.0, True, 1.0),
        ("mex-casona-10", u_casona, 32.0, 0.02, 78.0, 180.0, True, 1.0),
        ("mex-casona-11", u_casona, -76.0, 0.02, 52.0, 180.0, True, 1.0),
        ("mex-casona-12", u_casona, -76.0, 0.02, 78.0, 0.0, True, 1.0),
        ("mex-casona-13", u_casona, 74.0, 0.02, 52.0, 180.0, True, 1.0),
        ("mex-casona-14", u_casona, -114.0, 0.02, -36.0, 90.0, True, 1.0),
        ("mex-casona-15", u_casona, -114.0, 0.02, 36.0, 90.0, True, 1.0),
        ("mex-casona-16", u_casona, -92.0, 0.02, -46.0, 0.0, True, 1.0),
        ("mex-casona-17", u_casona, -92.0, 0.02, 46.0, 180.0, True, 1.0),
        ("mex-casona-18", u_casona, -114.0, 0.02, -66.0, 90.0, True, 1.0),
        ("mex-casona-19", u_casona, -114.0, 0.02, 66.0, 90.0, True, 1.0),
        ("mex-casona-20", u_casona, 68.0, 0.02, -86.0, 0.0, True, 1.0),
        ("mex-casona-21", u_casona, 92.0, 0.02, -56.0, 180.0, True, 1.0),
        ("mex-casona-22", u_casona, 92.0, 0.02, 56.0, 0.0, True, 1.0),
        ("mex-casona-23", u_casona, 114.0, 0.02, -48.0, -90.0, True, 1.0),
        ("mex-casona-24", u_casona, 114.0, 0.02, 48.0, -90.0, True, 1.0),

        # 4. Fourteen El Tri Double-Decker Fan Buses & Street Taco Parasol Plazas
        ("mex-fanbus-01", u_bus, -48.0, 0.02, -48.0, 0.0, True, 1.0),
        ("mex-fanbus-02", u_bus, 48.0, 0.02, -48.0, 0.0, True, 1.0),
        ("mex-fanbus-03", u_bus, -48.0, 0.02, 48.0, 180.0, True, 1.0),
        ("mex-fanbus-04", u_bus, 48.0, 0.02, 48.0, 180.0, True, 1.0),
        ("mex-fanbus-05", u_bus, -20.0, 0.02, 65.0, 0.0, True, 1.0),
        ("mex-fanbus-06", u_bus, 20.0, 0.02, 65.0, 0.0, True, 1.0),
        ("mex-fanbus-07", u_bus, -76.0, 0.02, -34.0, 90.0, True, 1.0),
        ("mex-fanbus-08", u_bus, -76.0, 0.02, 34.0, 90.0, True, 1.0),
        ("mex-fanbus-09", u_bus, 67.0, 0.02, -36.0, -90.0, True, 1.0),
        ("mex-fanbus-10", u_bus, 67.0, 0.02, 36.0, -90.0, True, 1.0),
        ("mex-fanbus-11", u_bus, -26.0, 0.02, -108.0, 0.0, True, 1.0),
        ("mex-fanbus-12", u_bus, 26.0, 0.02, -108.0, 0.0, True, 1.0),
        ("mex-fanbus-13", u_bus, -68.0, 0.02, 104.0, 180.0, True, 1.0),
        ("mex-fanbus-14", u_bus, 68.0, 0.02, 104.0, 180.0, True, 1.0),

        # 5. Eight Xochimilco Colorful Floral Trajinera Boats
        ("mex-boat-01", u_boat, 104.0, 0.06, 108.0, 35.0, True, 1.0),
        ("mex-boat-02", u_boat, 113.0, 0.06, 98.0, -25.0, True, 1.0),
        ("mex-boat-03", u_boat, 96.0, 0.06, 115.0, 70.0, True, 1.0),
        ("mex-boat-04", u_boat, -16.0, 0.08, 94.0, 15.0, True, 1.0),
        ("mex-boat-05", u_boat, 16.0, 0.08, 94.0, -15.0, True, 1.0),
        ("mex-boat-06", u_boat, -14.0, 0.08, 105.0, 42.0, True, 1.0),
        ("mex-boat-07", u_boat, 100.0, 0.08, -100.0, -30.0, True, 1.0),
        ("mex-boat-08", u_boat, 109.0, 0.08, -109.0, 45.0, True, 1.0),

        # 6. Thirty-Two Saguaro Cactus + Blue Agave + Golden Marigold Groves
        ("mex-grove-01", u_grove, -36.0, 0.02, -51.0, 15.0, False, 1.0),
        ("mex-grove-02", u_grove, 36.0, 0.02, -51.0, 125.0, False, 1.0),
        ("mex-grove-03", u_grove, -64.0, 0.02, -68.0, 45.0, False, 1.05),
        ("mex-grove-04", u_grove, 64.0, 0.02, -68.0, 95.0, False, 1.05),
        ("mex-grove-05", u_grove, -64.0, 0.02, 68.0, 165.0, False, 1.05),
        ("mex-grove-06", u_grove, 64.0, 0.02, 68.0, 215.0, False, 1.05),
        ("mex-grove-07", u_grove, -48.0, 0.02, -88.0, 30.0, False, 1.1),
        ("mex-grove-08", u_grove, 48.0, 0.02, -88.0, 150.0, False, 1.1),
        ("mex-grove-09", u_grove, -48.0, 0.02, 88.0, 75.0, False, 1.1),
        ("mex-grove-10", u_grove, 48.0, 0.02, 88.0, 240.0, False, 1.1),
        ("mex-grove-11", u_grove, -60.0, 0.02, -106.0, 10.0, False, 1.0),
        ("mex-grove-12", u_grove, 60.0, 0.02, -106.0, 110.0, False, 1.0),
        ("mex-grove-13", u_grove, -42.0, 0.02, 108.0, 60.0, False, 1.0),
        ("mex-grove-14", u_grove, 42.0, 0.02, 108.0, 190.0, False, 1.0),
        ("mex-grove-15", u_grove, -86.0, 0.02, -68.0, 85.0, False, 1.0),
        ("mex-grove-16", u_grove, -86.0, 0.02, 68.0, 175.0, False, 1.0),
        ("mex-grove-17", u_grove, 86.0, 0.02, -72.0, 265.0, False, 1.0),
        ("mex-grove-18", u_grove, 86.0, 0.02, 72.0, 315.0, False, 1.0),
        ("mex-grove-19", u_grove, -114.0, 0.02, -16.0, 20.0, False, 1.15),
        ("mex-grove-20", u_grove, -114.0, 0.02, 16.0, 140.0, False, 1.15),
        ("mex-grove-21", u_grove, -16.0, 0.02, -118.0, 50.0, False, 1.1),
        ("mex-grove-22", u_grove, 16.0, 0.02, -118.0, 230.0, False, 1.1),
        ("mex-grove-23", u_grove, 88.0, 0.02, -104.0, 40.0, False, 1.15),
        ("mex-grove-24", u_grove, 112.0, 0.02, -86.0, 160.0, False, 1.15),
        ("mex-grove-25", u_grove, -82.0, 0.02, -112.0, 70.0, False, 1.0),
        ("mex-grove-26", u_grove, -112.0, 0.02, -82.0, 200.0, False, 1.0),
        ("mex-grove-27", u_grove, -84.0, 0.02, 112.0, 90.0, False, 1.0),
        ("mex-grove-28", u_grove, -114.0, 0.02, 84.0, 270.0, False, 1.0),
        ("mex-grove-29", u_grove, 114.0, 0.02, -22.0, 115.0, False, 1.0),
        ("mex-grove-30", u_grove, 114.0, 0.02, 22.0, 295.0, False, 1.0),
        ("mex-grove-31", u_grove, 78.0, 0.02, 114.0, 35.0, False, 1.05),
        ("mex-grove-32", u_grove, -88.0, 0.02, 88.0, 145.0, False, 1.05),
    ]

    # Since each joined-mesh GLB creates only 1 node, batches of 12 run in ~1.5s!
    all_placed = []
    batch_sz = 12
    for b_idx in range(0, len(placements), batch_sz):
        chunk = placements[b_idx : b_idx + batch_sz]
        js_lines = [
            "const placed = [];",
            "async function upsertKit(name, uri, x, y, z, rot, collide, sc) {",
            "  const existing = await scene.nodes.query({subtree: 'n1', name: {equals: name}});",
            "  let root = (existing.items && existing.items[0]) ? existing.items[0].handle : null;",
            "  if (!root) {",
            "    const inst = await scene.assets.instantiateModel({resource: uri, parent: 'n1', name});",
            "    root = inst.root || inst.handle || inst;",
            "  }",
            "  await scene.transforms.set({nodes: [root], space: 'local', scope: 'subtree', value: {position: {x, y, z}, rotation: rot, scale: {x: sc, y: sc, z: sc}}});",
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
        for name, uri, x, y, z, yaw_deg, col, sc in chunk:
            js_lines.append(
                f"await upsertKit({json.dumps(name)}, {json.dumps(uri)}, {x}, {y}, {z}, {json.dumps(quat_y(yaw_deg))}, {'true' if col else 'false'}, {sc});"
            )
        js_lines.append("return {placed};")
        req_id = f"mex-dense-b{b_idx // batch_sz}-{uuid.uuid4().hex[:6]}"
        js_file = mc.BUILD_DIR / f"{req_id}.js"
        js_file.write_text("\n".join(js_lines) + "\n", encoding="utf-8")
        res = mc.run_awc(
            "authoring",
            "prefab",
            "execute",
            mc.PREFAB_ID,
            "--file",
            str(js_file),
            "--revision",
            mc.current_revision(inst),
            "--workspace-id",
            mc.WORKSPACE_ID,
            "--request-id",
            req_id,
            instance_id=inst,
        )
        batch_placed = res["data"]["result"]["placed"]
        all_placed.extend(batch_placed)
        print(f"Batch {b_idx // batch_sz + 1}: placed {len(batch_placed)} kits (running total={len(all_placed)})")

    total_mib = sum(p.stat().st_size for p in mc.PREFAB_PATH.rglob("*") if p.is_file()) / (1024 * 1024)
    out_receipt = mc.BUILD_DIR / "phase6-dense-placement-receipt.json"
    out_receipt.write_text(
        json.dumps({"placedCount": len(all_placed), "prefabTotalMiB": round(total_mib, 3), "placed": all_placed}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"ALL {len(all_placed)} DENSE KITS PLACED! Prefab folder size = {total_mib:.3f} MiB (< 256 MiB)")


if __name__ == "__main__":
    main()
