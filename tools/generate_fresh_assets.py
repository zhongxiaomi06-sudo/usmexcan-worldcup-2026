from pathlib import Path
import json
import math

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "fresh-world" / "assets"
OUT.mkdir(parents=True, exist_ok=True)


def material(name, color, metallic=0.0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = 0.65
    shader.inputs["Metallic"].default_value = metallic
    return mat


WHITE = material("fresh-white", (0.94, 0.96, 1.0))
BLACK = material("fresh-black", (0.018, 0.025, 0.04))
HOME = material("fresh-home-blue", (0.02, 0.2, 0.82))
AWAY = material("fresh-away-red", (0.88, 0.035, 0.055))
GOLD = material("fresh-gold", (1.0, 0.62, 0.06), 0.25)
NET = material("fresh-net", (0.65, 0.78, 0.72))
STAND = material("fresh-stand", (0.12, 0.16, 0.23))
SEAT = material("fresh-seat", (0.03, 0.55, 0.75))
BOARD = material("fresh-board", (0.08, 0.025, 0.24))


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


def cube(name, loc, size, mat, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.object
    obj.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    finish(obj, name, mat)
    if bevel:
        modifier = obj.modifiers.new("soft-edges", "BEVEL")
        modifier.width = bevel
        modifier.segments = 2
        bpy.ops.object.modifier_apply(modifier=modifier.name)
    return obj


def sphere(name, loc, radius, mat, segments=20, rings=12):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings, radius=radius, location=loc)
    return finish(bpy.context.object, name, mat)


def cylinder(name, a, b, radius, mat, vertices=12):
    ax, ay, az = a
    bx, by, bz = b
    dx, dy, dz = bx - ax, by - ay, bz - az
    length = math.sqrt(dx * dx + dy * dy + dz * dz)
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=length,
                                      location=((ax + bx) / 2, (ay + by) / 2, (az + bz) / 2))
    obj = bpy.context.object
    obj.rotation_euler = Vector((dx, dy, dz)).to_track_quat("Z", "Y").to_euler()
    return finish(obj, name, mat)


def pitch():
    grass_a = material("fresh-pitch-a", (0.055, 0.34, 0.15))
    grass_b = material("fresh-pitch-b", (0.07, 0.42, 0.19))
    cube("fresh-pitch-base", (0, 0, -0.12), (105, 68, 0.24), grass_a)
    for index in range(15):
        cube("fresh-pitch-stripe", (-49 + index * 7, 0, 0.005), (7, 68, 0.01), grass_a if index % 2 else grass_b)

    def stripe(name, loc, size):
        return cube(name, loc, size, WHITE)

    stripe("fresh-touchline-north", (0, 34, 0.025), (105.2, 0.12, 0.035))
    stripe("fresh-touchline-south", (0, -34, 0.025), (105.2, 0.12, 0.035))
    stripe("fresh-goal-line-left", (-52.5, 0, 0.025), (0.12, 68.2, 0.035))
    stripe("fresh-goal-line-right", (52.5, 0, 0.025), (0.12, 68.2, 0.035))
    stripe("fresh-halfway", (0, 0, 0.025), (0.12, 68, 0.035))
    for index in range(64):
        a = index * math.tau / 64
        b = (index + 1) * math.tau / 64
        cylinder("fresh-center-circle", (9.15 * math.cos(a), 9.15 * math.sin(a), 0.035),
                 (9.15 * math.cos(b), 9.15 * math.sin(b), 0.035), 0.06, WHITE, 6)
    cylinder("fresh-center-spot", (0, 0, 0.025), (0, 0, 0.055), 0.14, WHITE, 16)
    for side in (-1, 1):
        goal_x = side * 52.5
        penalty_x = side * 36.0
        goal_area_x = side * 47.0
        for y in (-20.16, 20.16):
            stripe("fresh-penalty-box-side", ((goal_x + penalty_x) / 2, y, 0.025), (16.5, 0.12, 0.035))
        stripe("fresh-penalty-box-inner", (penalty_x, 0, 0.025), (0.12, 40.32, 0.035))
        for y in (-9.16, 9.16):
            stripe("fresh-goal-area-side", ((goal_x + goal_area_x) / 2, y, 0.025), (5.5, 0.12, 0.035))
        stripe("fresh-goal-area-inner", (goal_area_x, 0, 0.025), (0.12, 18.32, 0.035))
        spot_x = side * 41.5
        cylinder("fresh-penalty-spot", (spot_x, 0, 0.025), (spot_x, 0, 0.055), 0.14, WHITE, 16)


def football():
    ball = sphere("fresh-football", (0, 0, 0.24), 0.24, WHITE, 24, 16)
    ball.data.materials.append(BLACK)
    for polygon in ball.data.polygons:
        polygon.material_index = 1 if polygon.index % 9 in (0, 1, 5) else 0


def goal():
    for x in (-3.66, 3.66):
        cylinder("fresh-goal-post", (x, 0, 0), (x, 0, 2.44), 0.07, WHITE)
        cylinder("fresh-goal-support", (x, 0, 2.44), (x, 1.8, 0.08), 0.04, WHITE)
    cylinder("fresh-goal-crossbar", (-3.66, 0, 2.44), (3.66, 0, 2.44), 0.07, WHITE)
    for index in range(19):
        x = -3.66 + index * 7.32 / 18
        cylinder("fresh-goal-net-v", (x, 1.8, 0.08), (x, 0, 2.44), 0.009, NET, 6)
    for index in range(7):
        z = index * 2.44 / 6
        cylinder("fresh-goal-net-h", (-3.66, 1.8 * (1 - z / 2.44), z),
                 (3.66, 1.8 * (1 - z / 2.44), z), 0.009, NET, 6)


def player(shirt):
    sphere("fresh-player-head", (0, 0, 1.59), 0.16, GOLD, 16, 10)
    cube("fresh-player-shirt", (0, 0, 1.08), (0.46, 0.28, 0.64), shirt, 0.05)
    cube("fresh-player-shorts", (0, 0, 0.72), (0.4, 0.27, 0.22), BLACK, 0.03)
    for side in (-1, 1):
        cylinder("fresh-player-arm", (side * 0.28, 0, 1.32), (side * 0.36, 0, 0.86), 0.065, GOLD)
        cylinder("fresh-player-leg", (side * 0.12, 0, 0.66), (side * 0.14, 0, 0.13), 0.075, WHITE)
        cube("fresh-player-boot", (side * 0.14, -0.06, 0.08), (0.17, 0.3, 0.13), BLACK, 0.025)


def stand():
    for row in range(5):
        cube("fresh-stand-step", (0, row * 0.85, 0.25 + row * 0.36), (18, 0.86, 0.5 + row * 0.72), STAND)
        for seat in range(20):
            cube("fresh-stand-seat", (-8.55 + seat * 0.9, row * 0.85, 0.64 + row * 0.72),
                 (0.58, 0.48, 0.24), HOME if (seat + row) % 3 else AWAY)


def corner_flag():
    cylinder("fresh-flag-pole", (0, 0, 0), (0, 0, 1.7), 0.025, WHITE)
    cube("fresh-flag", (0.28, 0, 1.46), (0.56, 0.035, 0.38), GOLD)


def board():
    cube("fresh-board-frame", (0, 0, 0.65), (5.8, 0.18, 1.3), WHITE, 0.04)
    cube("fresh-board-face", (0, -0.105, 0.65), (5.55, 0.04, 1.06), BOARD, 0.02)
    for x in (-2.2, 0, 2.2):
        cube("fresh-board-mark", (x, -0.135, 0.65), (0.85, 0.025, 0.16), GOLD)


def export_asset(name, builder, camera, target):
    reset()
    builder()
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.join()
    path = OUT / f"{name}.glb"
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True,
                              export_apply=True, export_animations=False)
    mesh = next(obj for obj in bpy.context.scene.objects if obj.type == "MESH")
    stats = {
        "asset": name,
        "bytes": path.stat().st_size,
        "vertices": len(mesh.data.vertices),
        "triangles": sum(len(poly.vertices) - 2 for poly in mesh.data.polygons),
        "materials": len(mesh.data.materials),
    }
    bpy.ops.object.camera_add(location=camera)
    cam = bpy.context.object
    cam.rotation_euler = (Vector(target) - cam.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = cam
    bpy.ops.object.light_add(type="AREA", location=(3, -4, 7))
    bpy.context.object.data.energy = 1100
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.render.resolution_x = 640
    scene.render.resolution_y = 480
    scene.render.resolution_percentage = 100
    scene.render.filepath = str(OUT / f"{name}.png")
    bpy.ops.render.render(write_still=True)
    return stats


def main():
    specs = [
        ("pitch", pitch, (90, -110, 100), (0, 0, 0)),
        ("football", football, (0.9, -1.3, 0.9), (0, 0, 0.24)),
        ("goal", goal, (9, -12, 7), (0, 0.6, 1.1)),
        ("player-home", lambda: player(HOME), (2.8, -4, 2.4), (0, 0, 0.9)),
        ("player-away", lambda: player(AWAY), (2.8, -4, 2.4), (0, 0, 0.9)),
        ("stand", stand, (20, -23, 15), (0, 1.5, 1.5)),
        ("corner-flag", corner_flag, (3, -4, 2.7), (0.1, 0, 0.8)),
        ("board", board, (7, -10, 5), (0, 0, 0.65)),
    ]
    manifest = [export_asset(*spec) for spec in specs]
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({"status": "generated", "assets": manifest}))


if __name__ == "__main__":
    main()
