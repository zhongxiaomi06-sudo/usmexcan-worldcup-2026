import json
from pathlib import Path
import sys

import bpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from texture_kingdom_map import apply_base_color_factors, glb_audit


INPUT = ROOT / "build/fresh-world/district-assets/map-kingdom-textured.glb"
OUTPUT = ROOT / "build/fresh-world/district-assets/map-kingdom-colored-optimized.glb"


def fingerprint(objects):
    triangles = []
    for obj in objects:
        if obj.type != "MESH":
            continue
        mesh = obj.data
        mesh.calc_loop_triangles()
        for triangle in mesh.loop_triangles:
            points = sorted(tuple(round(value, 4) for value in (obj.matrix_world @ mesh.vertices[index].co)) for index in triangle.vertices)
            triangles.append(points)
    return sorted(triangles)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(INPUT))
    source_objects = list(bpy.context.scene.objects)
    source_meshes = [obj for obj in source_objects if obj.type == "MESH"]
    before = fingerprint(source_meshes)
    groups = {}
    for obj in source_meshes:
        if len(obj.data.materials) != 1:
            raise RuntimeError(f"Expected one material per mesh: {obj.name}")
        groups.setdefault(obj.data.materials[0].name, []).append(obj)
    for material_name, objects in sorted(groups.items()):
        bpy.ops.object.select_all(action="DESELECT")
        for obj in objects:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = objects[0]
        if len(objects) > 1:
            bpy.ops.object.join()
    joined_meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    after = fingerprint(joined_meshes)
    if before != after:
        raise RuntimeError("World-space triangle fingerprint changed while joining meshes")
    materials = sorted({material for obj in joined_meshes for material in obj.data.materials}, key=lambda item: item.name)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in bpy.context.scene.objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = joined_meshes[0]
    bpy.ops.export_scene.gltf(
        filepath=str(OUTPUT),
        export_format="GLB",
        use_selection=True,
        export_apply=False,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_extras=True,
        export_cameras=False,
        export_lights=False,
        export_animations=False,
        export_yup=True,
    )
    apply_base_color_factors(OUTPUT, materials)
    audit = glb_audit(OUTPUT)
    if audit["textured_materials_with_base_color_factor"] != audit["textured_material_count"]:
        raise RuntimeError(f"Material color export failed: {audit}")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(OUTPUT))
    exported = fingerprint(list(bpy.context.scene.objects))
    if before != exported:
        raise RuntimeError("World-space triangle fingerprint changed after GLB round trip")
    stats = {
        "source_mesh_count": len(source_meshes),
        "optimized_mesh_count": len(joined_meshes),
        "source_node_count": len(source_objects),
        "optimized_node_count": len(bpy.context.scene.objects),
        "triangle_count": len(before),
        "geometry_fingerprint_equal": True,
        "glb": audit,
    }
    stats_path = OUTPUT.with_name("map-kingdom-colored-optimized-stats.json")
    stats_path.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main()
