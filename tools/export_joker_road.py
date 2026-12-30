from pathlib import Path
import sys

import bpy

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from generate_joker_street import collection, make_materials, build_street, join_meshes, COLLECTIONS, OUT


def main():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    collection("STREET")
    make_materials()
    build_street()
    objects = [obj for obj in COLLECTIONS["STREET"].objects if obj.type in {"MESH", "CURVE", "FONT"}]
    join_meshes(objects, "Tel Aviv road and sidewalks")
    road = bpy.context.object
    triangles = sum(len(poly.vertices) - 2 for poly in road.data.polygons)
    ratio = min(1.0, 28000 / max(triangles, 1))
    decimate = road.modifiers.new("Official road triangle budget", "DECIMATE")
    decimate.ratio = ratio
    decimate.use_collapse_triangulate = True
    bpy.context.view_layer.objects.active = road
    bpy.ops.object.modifier_apply(modifier=decimate.name)
    bpy.ops.object.select_all(action="DESELECT")
    road.select_set(True)
    bpy.context.view_layer.objects.active = road
    path = OUT / "road-official.glb"
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True,
                              export_apply=True, export_animations=False)
    remaining = sum(len(poly.vertices) - 2 for poly in road.data.polygons)
    print({"inputTriangles": triangles, "outputTriangles": remaining, "bytes": path.stat().st_size})


if __name__ == "__main__":
    main()
