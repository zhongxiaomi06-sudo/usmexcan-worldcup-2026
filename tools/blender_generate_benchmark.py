"""Blender background benchmark assets for the Douyin native-model comparison.

Run: blender -b -P tools/blender_generate_benchmark.py
Outputs only under build/modeling-comparison/blender/.
"""
from pathlib import Path
import json
import math

import bpy

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "modeling-comparison" / "blender"
OUT.mkdir(parents=True, exist_ok=True)


def material(name, color):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = 0.7
    return mat


WHITE = material("benchmark-white", (0.92, 0.92, 0.92))
BLACK = material("benchmark-black", (0.035, 0.035, 0.035))
BLUE = material("benchmark-blue", (0.04, 0.2, 0.65))
RED = material("benchmark-red", (0.75, 0.05, 0.08))
GREY = material("benchmark-grey", (0.35, 0.38, 0.42))
NET = material("benchmark-net", (0.65, 0.75, 0.68))


def reset():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for mesh in list(bpy.data.meshes):
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)


def finish(obj, name, mat):
    obj.name = name
    obj.data.materials.append(mat)
    return obj


def cube(name, loc, scale, mat):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.object
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(obj, name, mat)


def sphere(name, loc, radius, mat, segments=16, rings=8):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings, radius=radius, location=loc)
    return finish(bpy.context.object, name, mat)


def cylinder_between(name, a, b, radius, mat, vertices=10):
    ax, ay, az = a
    bx, by, bz = b
    dx, dy, dz = bx - ax, by - ay, bz - az
    length = math.sqrt(dx * dx + dy * dy + dz * dz)
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=length,
                                      location=((ax + bx) / 2, (ay + by) / 2, (az + bz) / 2))
    obj = bpy.context.object
    obj.rotation_euler = (math.acos(dz / length), 0, -math.atan2(dx, dy))
    return finish(obj, name, mat)


def football():
    ball = sphere("football", (0, 0, 0.25), 0.25, WHITE, 16, 8)
    ball.data.materials.append(BLACK)
    for poly in ball.data.polygons:
        poly.material_index = 1 if poly.index % 7 in (0, 1) else 0


def goal():
    for x in (-3.66, 3.66):
        cylinder_between("goal-post", (x, 0, 0), (x, 0, 2.44), 0.06, WHITE)
        cylinder_between("back-support", (x, 0, 2.44), (x, 1.5, 0), 0.035, WHITE)
    cylinder_between("crossbar", (-3.66, 0, 2.44), (3.66, 0, 2.44), 0.06, WHITE)
    for i in range(15):
        x = -3.66 + i * 7.32 / 14
        cylinder_between("net-vertical", (x, 1.5, 0), (x, 0, 2.44), 0.008, NET, 6)
    for i in range(6):
        z = i * 2.44 / 5
        cylinder_between("net-horizontal", (-3.66, 1.5 * (1 - z / 2.44), z),
                         (3.66, 1.5 * (1 - z / 2.44), z), 0.008, NET, 6)


def player():
    sphere("player-head", (0, 0, 1.58), 0.16, WHITE)
    cube("player-body", (0, 0, 1.05), (0.42, 0.25, 0.62), BLUE)
    for side in (-1, 1):
        cylinder_between("player-arm", (side * 0.25, 0, 1.28), (side * 0.34, 0, 0.78), 0.065, WHITE)
        cylinder_between("player-leg", (side * 0.12, 0, 0.76), (side * 0.14, 0, 0.12), 0.075, BLACK)
        cube("player-boot", (side * 0.14, -0.06, 0.07), (0.16, 0.28, 0.12), BLACK)


def stand():
    for row in range(4):
        cube("stand-step", (0, row * 0.8, 0.25 + row * 0.35), (10, 0.8, 0.5 + row * 0.7), GREY)
        for seat in range(12):
            cube("stand-seat", (-4.55 + seat * 0.83, row * 0.8, 0.62 + row * 0.7),
                 (0.55, 0.45, 0.22), BLUE if row % 2 == 0 else RED)


def export_and_render(name, camera_loc, target):
    bpy.ops.object.select_all(action="SELECT")
    # Keep one mesh per asset for the official runtime while preserving materials.
    bpy.ops.object.join()
    path = OUT / f"{name}.glb"
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True,
                              export_apply=True, export_animations=False)
    mesh_objects = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    stats = {
        "route": "blender",
        "asset": name,
        "file": path.name,
        "bytes": path.stat().st_size,
        "meshes": len(mesh_objects),
        "vertices": sum(len(o.data.vertices) for o in mesh_objects),
        "triangles": sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in mesh_objects),
        "materials": len({m.name for o in mesh_objects for m in o.data.materials if m}),
        "animations": 0,
        "origin": "ground-center",
        "units": "meters",
    }
    bpy.ops.object.camera_add(location=camera_loc)
    camera = bpy.context.object
    direction = mathutils_vector(target) - camera.location
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = camera
    bpy.ops.object.light_add(type="AREA", location=(2, -3, 6))
    light = bpy.context.object
    light.data.energy = 900
    light.rotation_euler = (math.radians(25), 0, math.radians(25))
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.render.resolution_x = 512
    scene.render.resolution_y = 512
    scene.render.resolution_percentage = 100
    scene.render.filepath = str(OUT / f"{name}.png")
    bpy.ops.render.render(write_still=True)
    return stats


def mathutils_vector(value):
    from mathutils import Vector
    return Vector(value)


def main():
    manifest = []
    for name, builder, camera, target in (
        ("football", football, (0.8, -1.2, 0.8), (0, 0, 0.25)),
        ("goal", goal, (9, -12, 7), (0, 0.5, 1.1)),
        ("player", player, (2.8, -4, 2.4), (0, 0, 0.9)),
        ("stand", stand, (12, -14, 10), (0, 1.2, 1.2)),
    ):
        reset()
        builder()
        manifest.append(export_and_render(name, camera, target))
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({"status": "generated", "assets": manifest}))


if __name__ == "__main__":
    main()
