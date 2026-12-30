from pathlib import Path
import json
import math
import random
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_fresh_assets as base

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "fresh-world" / "assets"
OUT.mkdir(parents=True, exist_ok=True)

WHITE = base.material("pro-white", (0.94, 0.97, 1.0))
BLACK = base.material("pro-black", (0.015, 0.02, 0.03))
HOME = base.material("pro-home-green", (0.015, 0.34, 0.16))
AWAY = base.material("pro-away-blue", (0.025, 0.12, 0.65))
GOLD = base.material("pro-gold", (0.96, 0.64, 0.12), 0.25)
SKIN = base.material("pro-skin", (0.72, 0.46, 0.28))
NET = base.material("pro-net", (0.72, 0.82, 0.8))
STAND = base.material("pro-stand", (0.055, 0.075, 0.12))
METAL = base.material("pro-metal", (0.19, 0.24, 0.3), 0.55)
RED = base.material("pro-red", (0.72, 0.035, 0.05))
BLUE = base.material("pro-blue", (0.025, 0.25, 0.75))
LIGHT = base.material("pro-light", (0.9, 0.96, 1.0))
light_shader = LIGHT.node_tree.nodes.get("Principled BSDF")
light_shader.inputs["Emission Color"].default_value = (0.75, 0.88, 1.0, 1)
light_shader.inputs["Emission Strength"].default_value = 5.0


def text(name, body, loc, size, mat, rotation=(math.pi / 2, 0, 0)):
    bpy.ops.object.text_add(location=loc, rotation=rotation)
    obj = bpy.context.object
    obj.name = name
    obj.data.body = body
    obj.data.align_x = "CENTER"
    obj.data.align_y = "CENTER"
    obj.data.size = size
    obj.data.extrude = 0.006
    obj.data.bevel_depth = 0.002
    obj.data.materials.append(mat)
    bpy.ops.object.convert(target="MESH")
    return bpy.context.object


def goal():
    for x in (-3.66, 3.66):
        base.cylinder("pro-goal-post", (x, 0, 0), (x, 0, 2.44), 0.065, WHITE, 20)
        base.cylinder("pro-goal-support", (x, 0, 2.44), (x, 1.8, 0.08), 0.045, WHITE, 16)
    base.cylinder("pro-goal-crossbar", (-3.66, 0, 2.44), (3.66, 0, 2.44), 0.065, WHITE, 20)
    for index in range(31):
        x = -3.66 + index * 7.32 / 30
        base.cylinder("pro-net-back-v", (x, 1.8, 0.08), (x, 0, 2.44), 0.007, NET, 6)
    for index in range(13):
        z = index * 2.44 / 12
        base.cylinder("pro-net-back-h", (-3.66, 1.8 * (1 - z / 2.44), z),
                      (3.66, 1.8 * (1 - z / 2.44), z), 0.007, NET, 6)
    for x in (-3.66, 3.66):
        for index in range(13):
            z = index * 2.44 / 12
            base.cylinder("pro-net-side", (x, 0, z), (x, 1.8 * (1 - z / 2.44), z), 0.007, NET, 6)
        for index in range(9):
            y = index * 1.8 / 8
            base.cylinder("pro-net-side-v", (x, y, 0.05), (x, y * (1 - 0.95), 2.44 * (1 - y / 1.8)), 0.007, NET, 6)


def player_action(rig, name, keys):
    action = bpy.data.actions.new(name)
    rig.animation_data_create()
    rig.animation_data.action = action
    for frame, poses in keys:
        for bone_name, rotation in poses.items():
            bone = rig.pose.bones[bone_name]
            bone.rotation_mode = "XYZ"
            bone.rotation_euler = rotation
            bone.keyframe_insert(data_path="rotation_euler", frame=frame, group=bone_name)
    track = rig.animation_data.nla_tracks.new()
    track.name = name
    track.strips.new(name, 1, action)
    track.mute = True
    rig.animation_data.action = None
    for bone in rig.pose.bones:
        bone.rotation_euler = (0, 0, 0)


def player(shirt, number):
    bpy.ops.object.armature_add(enter_editmode=True, location=(0, 0, 0))
    rig = bpy.context.object
    rig.name = "pro-player-rig"
    rig.data.edit_bones.remove(rig.data.edit_bones[0])
    bone_specs = {
        "Root": (None, (0, 0, 0), (0, 0, 0.65)),
        "Spine": ("Root", (0, 0, 0.65), (0, 0, 1.42)),
        "Head": ("Spine", (0, 0, 1.42), (0, 0, 1.78)),
    }
    for suffix, side in (("L", 1), ("R", -1)):
        shoulder = (side * 0.27, 0, 1.32)
        elbow = (side * 0.34, -0.01, 1.08)
        wrist = (side * 0.38, -0.03, 0.88)
        hip = (side * 0.12, 0, 0.72)
        knee = (side * 0.13, 0, 0.43)
        ankle = (side * 0.14, 0, 0.17)
        bone_specs[f"UpperArm.{suffix}"] = ("Spine", shoulder, elbow)
        bone_specs[f"LowerArm.{suffix}"] = (f"UpperArm.{suffix}", elbow, wrist)
        bone_specs[f"UpperLeg.{suffix}"] = ("Root", hip, knee)
        bone_specs[f"LowerLeg.{suffix}"] = (f"UpperLeg.{suffix}", knee, ankle)
        bone_specs[f"Foot.{suffix}"] = (f"LowerLeg.{suffix}", ankle, (side * 0.14, -0.18, 0.1))
    for name, (_, head, tail) in bone_specs.items():
        bone = rig.data.edit_bones.new(name)
        bone.head = head
        bone.tail = tail
    for name, (parent, _, _) in bone_specs.items():
        if parent:
            rig.data.edit_bones[name].parent = rig.data.edit_bones[parent]
    bpy.ops.object.mode_set(mode="OBJECT")

    def bind(obj, bone_name):
        group = obj.vertex_groups.new(name=bone_name)
        group.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")
        modifier = obj.modifiers.new("pro-player-skin", "ARMATURE")
        modifier.object = rig
        obj.parent = rig
        return obj

    bind(base.sphere("pro-player-head", (0, 0, 1.63), 0.155, SKIN, 24, 16), "Head")
    bind(base.sphere("pro-player-hair", (0, 0.025, 1.71), 0.145, BLACK, 20, 12), "Head")
    bind(base.cube("pro-player-shirt", (0, 0, 1.1), (0.47, 0.29, 0.62), shirt, 0.07), "Spine")
    bind(base.cube("pro-player-shirt-band", (0, -0.151, 0.89), (0.46, 0.015, 0.055), WHITE), "Spine")
    bind(base.cube("pro-player-shorts", (0, 0, 0.72), (0.42, 0.29, 0.25), WHITE if shirt == HOME else BLACK, 0.04), "Root")
    bind(text("pro-player-number", str(number), (0, -0.158, 1.16), 0.22, WHITE), "Spine")
    for suffix, side in (("L", 1), ("R", -1)):
        shoulder = (side * 0.27, 0, 1.32)
        elbow = (side * 0.34, -0.01, 1.08)
        wrist = (side * 0.38, -0.03, 0.88)
        hip = (side * 0.12, 0, 0.72)
        knee = (side * 0.13, 0, 0.43)
        ankle = (side * 0.14, 0, 0.17)
        bind(base.cylinder("pro-player-upper-arm", shoulder, elbow, 0.064, shirt, 14), f"UpperArm.{suffix}")
        bind(base.cylinder("pro-player-lower-arm", elbow, wrist, 0.052, SKIN, 14), f"LowerArm.{suffix}")
        bind(base.sphere("pro-player-hand", wrist, 0.065, SKIN, 12, 8), f"LowerArm.{suffix}")
        bind(base.cylinder("pro-player-upper-leg", hip, knee, 0.08, SKIN, 14), f"UpperLeg.{suffix}")
        bind(base.cylinder("pro-player-lower-leg", knee, ankle, 0.068, SKIN, 14), f"LowerLeg.{suffix}")
        bind(base.cylinder("pro-player-sock", (side * 0.135, 0, 0.32), ankle, 0.074, shirt, 14), f"LowerLeg.{suffix}")
        bind(base.cube("pro-player-boot", (side * 0.14, -0.065, 0.075), (0.17, 0.31, 0.13), BLACK, 0.035), f"Foot.{suffix}")

    player_action(rig, "Idle", [
        (1, {"UpperArm.L": (0, 0, 0), "UpperArm.R": (0, 0, 0)}),
        (24, {"UpperArm.L": (0.025, 0, 0), "UpperArm.R": (-0.025, 0, 0)}),
        (48, {"UpperArm.L": (0, 0, 0), "UpperArm.R": (0, 0, 0)}),
    ])
    run_keys = []
    for frame, phase in ((1, 0), (9, math.pi / 2), (17, math.pi), (25, 3 * math.pi / 2), (33, 2 * math.pi)):
        swing = 0.68 * math.cos(phase)
        run_keys.append((frame, {
            "UpperLeg.L": (swing, 0, 0),
            "UpperLeg.R": (-swing, 0, 0),
            "LowerLeg.L": (0.32 * (1 + math.sin(phase)), 0, 0),
            "LowerLeg.R": (0.32 * (1 - math.sin(phase)), 0, 0),
            "UpperArm.L": (-0.58 * swing, 0, 0),
            "UpperArm.R": (0.58 * swing, 0, 0),
            "LowerArm.L": (-0.22, 0, 0),
            "LowerArm.R": (-0.22, 0, 0),
        }))
    player_action(rig, "Run", run_keys)
    player_action(rig, "Kick", [
        (1, {"UpperLeg.R": (0, 0, 0), "LowerLeg.R": (0, 0, 0)}),
        (5, {"UpperLeg.R": (-0.55, 0, 0), "LowerLeg.R": (0.5, 0, 0), "UpperArm.L": (0.35, 0, 0)}),
        (8, {"UpperLeg.R": (1.0, 0, 0), "LowerLeg.R": (-0.25, 0, 0), "UpperArm.L": (-0.45, 0, 0)}),
        (11, {"UpperLeg.R": (0.35, 0, 0), "UpperArm.R": (0.25, 0, 0)}),
        (17, {"UpperLeg.R": (0, 0, 0), "LowerLeg.R": (0, 0, 0)}),
    ])
    bpy.context.scene.frame_start = 1
    bpy.context.scene.frame_end = 48
    bpy.context.scene.render.fps = 24


def stand():
    crowd_colors = [HOME, AWAY, WHITE, GOLD, RED, BLUE]
    for row in range(7):
        base.cube("pro-stand-step", (0, row * 0.78, 0.25 + row * 0.34), (23, 0.84, 0.5 + row * 0.68), STAND)
        for seat in range(28):
            x = -10.65 + seat * 0.79
            y = row * 0.78
            z = 0.65 + row * 0.68
            color = crowd_colors[(seat + row * 3) % len(crowd_colors)]
            base.cube("pro-seat", (x, y, z), (0.54, 0.46, 0.18), color)
            if (seat + row) % 6:
                base.cube("pro-fan-body", (x, y, z + 0.29), (0.29, 0.22, 0.37), color, 0.035)
                base.sphere("pro-fan-head", (x, y, z + 0.56), 0.105, SKIN, 10, 6)
    for x in (-10.8, -5.4, 0, 5.4, 10.8):
        base.cylinder("pro-roof-support", (x, 5.2, 0), (x, 5.2, 5.2), 0.08, METAL, 16)
        base.cylinder("pro-roof-brace", (x, 5.2, 3.8), (x, 2.8, 5.2), 0.06, METAL, 12)
    for index in range(6):
        base.cube("pro-roof-panel", (-9.6 + index * 3.84, 4.1, 5.25), (3.82, 3.6, 0.14), METAL)
        base.cube("pro-roof-light", (-9.6 + index * 3.84, 2.5, 5.1), (1.1, 0.18, 0.1), LIGHT)
    base.cube("pro-stand-sign", (0, 5.55, 3.6), (10.8, 0.12, 0.85), HOME)
    text("pro-stand-sign-text", "WORLD CUP 2026", (0, 5.47, 3.61), 0.62, WHITE)


def board():
    base.cube("pro-board-frame", (0, 0, 0.75), (7.4, 0.18, 1.5), METAL, 0.05)
    base.cube("pro-board-screen", (0, -0.11, 0.75), (7.15, 0.04, 1.27), BLACK)
    text("pro-board-title", "WORLD CUP 2026", (0, -0.145, 0.9), 0.44, WHITE)
    text("pro-board-subtitle", "USA  CANADA  MEXICO", (0, -0.146, 0.5), 0.21, GOLD)


def scoreboard():
    base.cube("pro-score-frame", (0, 0, 3.4), (12, 0.55, 5.3), METAL, 0.12)
    base.cube("pro-score-screen", (0, -0.3, 3.4), (11.5, 0.08, 4.75), BLACK)
    text("pro-score-title", "WORLD CUP", (0, -0.36, 5.1), 0.75, GOLD)
    text("pro-score-home", "NORTH AMERICA", (-2.8, -0.36, 3.75), 0.38, HOME)
    text("pro-score-away", "WORLD XI", (2.8, -0.36, 3.75), 0.38, AWAY)
    text("pro-score-digits", "0 : 0", (0, -0.36, 2.65), 1.15, WHITE)
    text("pro-score-time", "90:00", (0, -0.36, 1.55), 0.6, GOLD)
    for x in (-4.6, 4.6):
        base.cylinder("pro-score-support", (x, 0, 0), (x, 0, 1.25), 0.17, METAL, 20)


def light_tower():
    base.cylinder("pro-tower-pole", (0, 0, 0), (0, 0, 11.5), 0.18, METAL, 20)
    base.cube("pro-tower-head", (0, 0, 11.6), (3.3, 0.5, 1.35), METAL, 0.08)
    for x in (-1.1, 0, 1.1):
        for z in (11.3, 11.85):
            base.cube("pro-tower-lamp", (x, -0.3, z), (0.75, 0.08, 0.38), LIGHT, 0.035)
    base.cube("pro-tower-base", (0, 0, 0.25), (1.1, 1.1, 0.5), STAND, 0.08)


def export_asset(name, builder, camera, target, animated=False):
    base.reset()
    builder()
    bpy.ops.object.select_all(action="SELECT")
    if not animated:
        bpy.ops.object.join()
    path = OUT / f"{name}.glb"
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True,
                              export_apply=False, export_animations=animated,
                              export_animation_mode="NLA_TRACKS")
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    stats = {
        "asset": name,
        "bytes": path.stat().st_size,
        "vertices": sum(len(obj.data.vertices) for obj in meshes),
        "triangles": sum(len(poly.vertices) - 2 for obj in meshes for poly in obj.data.polygons),
        "materials": len({mat.name for obj in meshes for mat in obj.data.materials}),
        "animated": animated,
    }
    bpy.ops.object.camera_add(location=camera)
    cam = bpy.context.object
    cam.rotation_euler = (Vector(target) - cam.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = cam
    bpy.ops.object.light_add(type="AREA", location=(3, -4, 8))
    bpy.context.object.data.energy = 1400
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.render.resolution_x = 800
    scene.render.resolution_y = 600
    scene.render.resolution_percentage = 100
    scene.render.filepath = str(OUT / f"{name}.png")
    bpy.ops.render.render(write_still=True)
    return stats


def main():
    specs = [
        ("goal", goal, (9, -12, 7), (0, 0.6, 1.1), False),
        ("player-home", lambda: player(HOME, 10), (2.8, -4, 2.4), (0, 0, 0.95), True),
        ("player-away", lambda: player(AWAY, 7), (2.8, -4, 2.4), (0, 0, 0.95), True),
        ("stand", stand, (26, -29, 17), (0, 2.5, 2.3), False),
        ("board", board, (8, -11, 5), (0, 0, 0.8), False),
        ("scoreboard", scoreboard, (16, -21, 9), (0, 0, 3), False),
        ("light-tower", light_tower, (15, -19, 10), (0, 0, 5.7), False),
    ]
    manifest = [export_asset(*spec) for spec in specs]
    (OUT / "pro-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({"status": "generated", "assets": manifest}))


if __name__ == "__main__":
    main()
