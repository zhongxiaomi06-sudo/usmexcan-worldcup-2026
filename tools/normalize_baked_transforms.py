#!/usr/bin/env python3
import json
from pathlib import Path

import bpy
from mathutils import Matrix

ROOT = Path(__file__).resolve().parents[1]
SHOPS = ["cafe-b", "market-c", "bakery-d", "bookstore-e", "pharmacy-f"]


def main():
    for shop in SHOPS:
        for part in ["architecture", "furniture", "service", "props"]:
            path = ROOT / "build/joker-street/photoreal/shops" / shop / "baked" / f"{part}.glb"
            bpy.ops.wm.read_factory_settings(use_empty=True)
            bpy.ops.import_scene.gltf(filepath=str(path))
            bpy.context.view_layer.update()
            for obj in bpy.context.scene.objects:
                if obj.type == "MESH":
                    obj.data.transform(obj.matrix_world)
                    obj.matrix_world = Matrix.Identity(4)
            bpy.context.view_layer.update()
            bpy.ops.object.select_all(action="SELECT")
            bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True, export_yup=True, export_apply=False, export_materials="EXPORT", export_texcoords=True, export_normals=True, export_cameras=False, export_lights=False)
            print(json.dumps({"normalized": str(path.relative_to(ROOT)), "bytes": path.stat().st_size}), flush=True)


if __name__ == "__main__":
    main()
