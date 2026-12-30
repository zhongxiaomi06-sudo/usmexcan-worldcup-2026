from pathlib import Path
import sys

import bpy

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from generate_joker_street import collection, make_materials, car, COLLECTIONS, OUT


def main():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    collection("STREET")
    make_materials()
    car(0, 0, __import__("generate_joker_street").M["carwhite"], -1)
    objects = [obj for obj in COLLECTIONS["STREET"].objects if obj.type in {"MESH", "CURVE", "FONT"}]
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.convert(target="MESH")
    bpy.ops.object.join()
    model = bpy.context.object
    model.name = "Traffic compact car"
    bpy.ops.export_scene.gltf(filepath=str(OUT / "traffic-car.glb"), export_format="GLB",
                              use_selection=True, export_apply=True, export_animations=False)
    triangles = sum(len(poly.vertices) - 2 for poly in model.data.polygons)
    print({"triangles": triangles, "bytes": (OUT / "traffic-car.glb").stat().st_size})


if __name__ == "__main__":
    main()
