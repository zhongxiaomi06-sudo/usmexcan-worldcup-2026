import bpy
import hashlib
import json
import math
import os
import struct
from pathlib import Path

import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build/joker-street/photoreal/cyclist"
BICYCLE = ROOT / "build/joker-street/photoreal/vehicles/city_bicycle.glb"
OUT.mkdir(parents=True, exist_ok=True)

FPS = 24
FRAME_START = 0
FRAME_END = 48
DURATION = (FRAME_END - FRAME_START) / FPS
BB = Vector((-0.15, 0.0, 0.34))
PEDAL_RADIUS = math.hypot(0.12, 0.10)
PEDAL_PHASE = math.atan2(0.10, 0.12)
PEDAL_Y = 0.155
GRIPS = {"L": Vector((0.4275, 0.2775, 1.08)), "R": Vector((0.4275, -0.2775, 1.08))}
SIDE_SIGN = {"L": 1.0, "R": -1.0}


def clean_scene():
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for datablocks in (bpy.data.meshes, bpy.data.armatures, bpy.data.materials, bpy.data.actions, bpy.data.images):
        for block in list(datablocks):
            if block.users == 0:
                datablocks.remove(block)


def material(name, color, roughness=0.6, metallic=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Specular IOR Level"].default_value = 0.32
    return mat


def plaid_material():
    mat = material("Navy woven wool-cotton plaid", (0.012, 0.03, 0.055), 0.82)
    size = 512
    pixels = np.ones((size, size, 4), dtype=np.float32)
    base = np.array((0.012, 0.03, 0.055), dtype=np.float32)
    pixels[:, :, :3] = base
    for y in range(size):
        for x in range(size):
            broad = (x % 128 < 42) or (y % 128 < 42)
            mid = (x % 128 in range(47, 54)) or (y % 128 in range(47, 54))
            fine = (x % 64 in (0, 1, 62, 63)) or (y % 64 in (0, 1, 62, 63))
            cross = (x % 128 < 42) and (y % 128 < 42)
            color = base.copy()
            if broad:
                color = np.array((0.025, 0.065, 0.11), dtype=np.float32)
            if cross:
                color = np.array((0.04, 0.09, 0.14), dtype=np.float32)
            if mid:
                color = color * 0.55
            if fine:
                color = np.array((0.10, 0.16, 0.20), dtype=np.float32)
            weave = 0.94 + 0.06 * ((x + y) % 2)
            pixels[y, x, :3] = color * weave
    image = bpy.data.images.new("Packed_512px_Navy_Plaid", width=size, height=size, alpha=True)
    image.pixels.foreach_set(pixels.ravel())
    image.pack()
    nodes = mat.node_tree.nodes
    texture = nodes.new("ShaderNodeTexImage")
    texture.image = image
    texture.interpolation = "Linear"
    mat.node_tree.links.new(texture.outputs["Color"], nodes.get("Principled BSDF").inputs["Base Color"])
    nodes.get("Principled BSDF").inputs["Sheen Weight"].default_value = 0.18
    return mat


def mesh_object(name, vertices, faces, mat, weights=None, uvs=None):
    mesh = bpy.data.meshes.new(name + "_Mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    if mat:
        mesh.materials.append(mat)
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    if uvs:
        layer = mesh.uv_layers.new(name="UVMap")
        for loop in mesh.loops:
            layer.data[loop.index].uv = uvs[loop.vertex_index]
    if weights:
        groups = {}
        for i, vertex_weights in enumerate(weights):
            for bone, weight in vertex_weights.items():
                if weight <= 0:
                    continue
                if bone not in groups:
                    groups[bone] = obj.vertex_groups.new(name=bone)
                groups[bone].add([i], weight, "REPLACE")
    return obj


def bind(obj, rig):
    obj.parent = rig
    mod = obj.modifiers.new("Cyclist_Skin", "ARMATURE")
    mod.object = rig
    mod.use_deform_preserve_volume = True
    RIDER_OBJECTS.append(obj)
    return obj


def tube(name, points, radii, weights, mat, rig, sides=12, cap_start=False, cap_end=False):
    points = [Vector(p) for p in points]
    vertices, faces, uv = [], [], []
    lengths = [0.0]
    for i in range(1, len(points)):
        lengths.append(lengths[-1] + (points[i] - points[i - 1]).length)
    total = max(lengths[-1], 0.001)
    for i, (point, radius) in enumerate(zip(points, radii)):
        if i == 0:
            tangent = (points[1] - point).normalized()
        elif i == len(points) - 1:
            tangent = (point - points[i - 1]).normalized()
        else:
            tangent = (points[i + 1] - points[i - 1]).normalized()
        reference = Vector((0, 1, 0))
        if abs(tangent.dot(reference)) > 0.92:
            reference = Vector((1, 0, 0))
        u = (reference - tangent * reference.dot(tangent)).normalized()
        v = tangent.cross(u).normalized()
        ru, rv = radius if isinstance(radius, (tuple, list)) else (radius, radius)
        for j in range(sides + 1):
            angle = 2 * math.pi * j / sides
            vertices.append(point + u * (math.cos(angle) * ru) + v * (math.sin(angle) * rv))
            uv.append((j / sides, lengths[i] / total))
    for i in range(len(points) - 1):
        for j in range(sides):
            a = i * (sides + 1) + j
            b = a + sides + 1
            faces.append((a, a + 1, b + 1, b))
    if cap_start:
        faces.append(tuple(reversed(range(sides))))
    if cap_end:
        start = (len(points) - 1) * (sides + 1)
        faces.append(tuple(start + j for j in range(sides)))
    ring_weights = [weights[i] for i in range(len(points)) for _ in range(sides + 1)]
    return bind(mesh_object(name, vertices, faces, mat, ring_weights, uv), rig)


def ellipsoid(name, center, scale, mat, rig, bone, segments=16, rings=10, rotation=None):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings, radius=1.0, location=center)
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    if rotation is not None:
        obj.rotation_mode = "QUATERNION"
        obj.rotation_quaternion = rotation
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    obj.data.materials.append(mat)
    for polygon in obj.data.polygons:
        polygon.use_smooth = True
    group = obj.vertex_groups.new(name=bone)
    group.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")
    return bind(obj, rig)


def disk(name, center, radius, depth, mat, rig, bone, direction=(1, 0, 0), vertices=12):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth, location=center)
    obj = bpy.context.object
    obj.name = name
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = Vector(direction).to_track_quat("Z", "Y")
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    obj.data.materials.append(mat)
    for polygon in obj.data.polygons:
        polygon.use_smooth = True
    group = obj.vertex_groups.new(name=bone)
    group.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")
    return bind(obj, rig)


def pedal(side, theta):
    phase = theta + PEDAL_PHASE + (0.0 if side == "L" else math.pi)
    return Vector((BB.x + PEDAL_RADIUS * math.cos(phase), SIDE_SIGN[side] * PEDAL_Y, BB.z - PEDAL_RADIUS * math.sin(phase)))


def solve_ik(start, end, length_a, length_b, bend):
    delta = end - start
    distance = max(delta.length, 0.0001)
    direction = delta / distance
    along = (length_a * length_a - length_b * length_b + distance * distance) / (2 * distance)
    height = math.sqrt(max(length_a * length_a - along * along, 0.000001))
    bend = Vector(bend)
    bend = bend - direction * bend.dot(direction)
    bend.normalize()
    return start + direction * along + bend * height


REST = {}


def compute_pose(theta):
    pose = {"head": {}, "tail": {}}
    bob = 0.006 * math.cos(theta * 2)
    sway = 0.004 * math.sin(theta)
    rotation = Euler((0.007 * math.sin(theta), 0.010 * math.sin(theta + 0.4), 0.005 * math.sin(theta)), "XYZ").to_quaternion()
    pivot = Vector((-0.39, 0, 1.075))
    offset = Vector((0, sway, bob))

    def body(point):
        return pivot + offset + rotation @ (Vector(point) - pivot)

    for name in ("pelvis", "spine", "chest", "neck", "head"):
        pose["head"][name] = body(REST[name]["head"])
        pose["tail"][name] = body(REST[name]["tail"])
    pose["head"]["root"] = Vector((0, 0, 0))
    pose["tail"]["root"] = Vector((0, 0, 0.2))

    for side in ("L", "R"):
        sign = SIDE_SIGN[side]
        shoulder = body(REST["upper_arm." + side]["head"])
        wrist = GRIPS[side] + Vector((-0.0725, -sign * 0.0025, 0.065))
        upper = REST["upper_arm." + side]
        fore = REST["forearm." + side]
        elbow = solve_ik(shoulder, wrist, upper["length"], fore["length"], (-0.25, sign * 0.12, -1.0))
        hand_end = GRIPS[side] + Vector((0.0075, 0, 0.025))
        for name, a, b in (
            ("clavicle." + side, body(REST["clavicle." + side]["head"]), shoulder),
            ("upper_arm." + side, shoulder, elbow),
            ("forearm." + side, elbow, wrist),
            ("hand." + side, wrist, hand_end),
        ):
            pose["head"][name] = a
            pose["tail"][name] = b

        hip = body(REST["thigh." + side]["head"])
        contact = pedal(side, theta)
        ankle = contact + Vector((-0.035, 0, 0.105))
        toe = contact + Vector((0.125, 0, 0.035))
        thigh = REST["thigh." + side]
        shin = REST["shin." + side]
        knee = solve_ik(hip, ankle, thigh["length"], shin["length"], (1.0, sign * 0.22, 0.12))
        for name, a, b in (
            ("thigh." + side, hip, knee),
            ("shin." + side, knee, ankle),
            ("foot." + side, ankle, toe),
            ("toe." + side, toe, toe + Vector((0.055, 0, -0.006))),
        ):
            pose["head"][name] = a
            pose["tail"][name] = b
    return pose


def define_rest_skeleton():
    definitions = {
        "root": ((0, 0, 0), (0, 0, 0.2), None),
        "pelvis": ((-0.39, 0, 1.075), (-0.35, 0, 1.18), "root"),
        "spine": ((-0.35, 0, 1.18), (-0.10, 0, 1.43), "pelvis"),
        "chest": ((-0.10, 0, 1.43), (0.01, 0, 1.535), "spine"),
        "neck": ((0.01, 0, 1.535), (0.045, 0, 1.59), "chest"),
        "head": ((0.045, 0, 1.59), (0.10, 0, 1.80), "neck"),
    }
    for side in ("L", "R"):
        sign = SIDE_SIGN[side]
        shoulder = Vector((-0.015, sign * 0.205, 1.48))
        wrist = GRIPS[side] + Vector((-0.0725, -sign * 0.0025, 0.065))
        elbow = Vector((0.105, sign * 0.242, 1.235))
        definitions["clavicle." + side] = ((-0.10, 0, 1.43), shoulder, "chest")
        definitions["upper_arm." + side] = (shoulder, elbow, "clavicle." + side)
        definitions["forearm." + side] = (elbow, wrist, "upper_arm." + side)
        definitions["hand." + side] = (wrist, GRIPS[side] + Vector((0.0075, 0, 0.025)), "forearm." + side)

        hip = Vector((-0.36, sign * 0.112, 1.09))
        contact = pedal(side, 0)
        ankle = contact + Vector((-0.035, 0, 0.105))
        toe = contact + Vector((0.125, 0, 0.035))
        knee = solve_ik(hip, ankle, 0.43, 0.425, (1.0, sign * 0.22, 0.12))
        definitions["thigh." + side] = (hip, knee, "pelvis")
        definitions["shin." + side] = (knee, ankle, "thigh." + side)
        definitions["foot." + side] = (ankle, toe, "shin." + side)
        definitions["toe." + side] = (toe, toe + Vector((0.055, 0, -0.006)), "foot." + side)

        finger_names = ("thumb", "index", "middle", "ring", "little")
        for finger in finger_names:
            if finger == "thumb":
                points = [
                    Vector((0.386, sign * 0.254, 1.116)),
                    Vector((0.411, sign * 0.239, 1.098)),
                    Vector((0.432, sign * 0.241, 1.078)),
                    Vector((0.437, sign * 0.253, 1.069)),
                ]
            else:
                index = finger_names.index(finger) - 1
                y = sign * 0.2775 + (index - 1.5) * 0.017
                length_scale = (0.90, 1.0, 0.96, 0.82)[index]
                points = [
                    Vector((0.414, y, 1.116)),
                    Vector((0.438, y, 1.102)),
                    Vector((0.441 - (1 - length_scale) * 0.025, y, 1.078 + (1 - length_scale) * 0.018)),
                    Vector((0.428, y, 1.063 + (1 - length_scale) * 0.025)),
                ]
            parent = "hand." + side
            for segment in range(3):
                name = f"{finger}_{segment + 1:02d}.{side}"
                definitions[name] = (points[segment], points[segment + 1], parent)
                parent = name
    for name, (head, tail, parent) in definitions.items():
        REST[name] = {"head": Vector(head), "tail": Vector(tail), "parent": parent, "length": (Vector(tail) - Vector(head)).length}


def create_rig():
    arm_data = bpy.data.armatures.new("Cyclist_Anatomy")
    rig = bpy.data.objects.new("Cyclist_Rig", arm_data)
    bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    for name, data in REST.items():
        bone = arm_data.edit_bones.new(name)
        bone.head = data["head"]
        bone.tail = data["tail"]
        if data["parent"]:
            bone.parent = arm_data.edit_bones[data["parent"]]
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.show_in_front = True
    rig.display_type = "WIRE"
    rig["asset_role"] = "Standalone skinned cyclist; bicycle is a separate asset"
    rig["forward_blender"] = "+X"
    rig["up_blender"] = "+Z"
    rig["origin"] = "Matches Rideable_Bicycle_Root at (0,0,0)"
    for pb in rig.pose.bones:
        pb.rotation_mode = "QUATERNION"
    return rig


def make_hat(mat, band_mat, rig):
    center = Vector((0.066, 0, 1.795))
    n = 48
    vertices, faces = [], []
    rings = [(0.088, 0.077, -0.007), (0.147, 0.124, -0.007), (0.147, 0.124, 0.002), (0.088, 0.077, 0.002)]
    for rx, ry, z in rings:
        for j in range(n):
            a = 2 * math.pi * j / n
            vertices.append(center + Vector((rx * math.cos(a), ry * math.sin(a), z + 0.006 * math.cos(a))))
    for k in range(3):
        for j in range(n):
            a = k * n + j
            b = k * n + (j + 1) % n
            c = (k + 1) * n + (j + 1) % n
            d = (k + 1) * n + j
            faces.append((a, b, c, d))
    bind(mesh_object("Fedora_Soft_Brim", vertices, faces, mat, [{"head": 1.0}] * len(vertices)), rig)
    tube("Fedora_Crown", [center + Vector((-0.008, 0, z)) for z in (0.0, 0.018, 0.085, 0.12)],
         [(0.087, 0.076), (0.088, 0.076), (0.074, 0.065), (0.055, 0.048)],
         [{"head": 1.0}] * 4, mat, rig, sides=32, cap_start=True, cap_end=True)
    tube("Fedora_Grosgrain_Band", [center + Vector((-0.008, 0, z)) for z in (0.012, 0.038)],
         [(0.089, 0.077), (0.086, 0.074)], [{"head": 1.0}] * 2, band_mat, rig, sides=32)


def make_shoe(side, mat, sole_mat, lace_mat, rig):
    p = pedal(side, 0)
    sign = SIDE_SIGN[side]
    sections = [
        (-0.125, 0.025, 0.070), (-0.110, 0.047, 0.115), (-0.055, 0.055, 0.130),
        (0.015, 0.058, 0.105), (0.085, 0.056, 0.071), (0.140, 0.041, 0.050), (0.153, 0.014, 0.033),
    ]
    vertices, faces, weights = [], [], []
    n = 12
    for x, width, top in sections:
        for j in range(n):
            a = 2 * math.pi * j / n
            y = math.cos(a) * width
            z = 0.026 + (top - 0.026) * max(0.0, math.sin(a))
            if math.sin(a) < 0:
                z = 0.023 + 0.003 * math.sin(a)
            vertices.append(p + Vector((x, y, z)))
            weights.append({"foot." + side: 1.0} if x < 0.06 else {"foot." + side: 0.25, "toe." + side: 0.75})
    for i in range(len(sections) - 1):
        for j in range(n):
            a = i * n + j
            b = i * n + (j + 1) % n
            faces.append((a, b, b + n, a + n))
    faces.append(tuple(reversed(range(n))))
    faces.append(tuple((len(sections) - 1) * n + j for j in range(n)))
    bind(mesh_object("Leather_Shoe_" + side, vertices, faces, mat, weights), rig)
    sole_sections = [(x, width * 1.04) for x, width, _ in sections]
    vertices, faces, weights = [], [], []
    for x, width in sole_sections:
        for y, z in ((-width, 0.011), (width, 0.011), (width, 0.027), (-width, 0.027)):
            vertices.append(p + Vector((x, y, z)))
            weights.append({"foot." + side: 1.0} if x < 0.06 else {"foot." + side: 0.25, "toe." + side: 0.75})
    for i in range(len(sole_sections) - 1):
        for j in range(4):
            a = i * 4 + j
            b = i * 4 + (j + 1) % 4
            faces.append((a, b, b + 4, a + 4))
    faces.append((3, 2, 1, 0))
    faces.append(tuple((len(sole_sections) - 1) * 4 + j for j in range(4)))
    bind(mesh_object("Rubber_Sole_" + side, vertices, faces, sole_mat, weights), rig)
    for i, x in enumerate((-0.025, 0.005, 0.035)):
        z = (0.116, 0.101, 0.084)[i]
        tube(f"Shoe_Lace_{side}_{i}", [p + Vector((x, -0.032, z)), p + Vector((x + 0.008, 0, z + 0.005)), p + Vector((x, 0.032, z))],
             [0.0022] * 3, [{"foot." + side: 1.0}] * 3, lace_mat, rig, sides=5)


def create_geometry(rig, mats):
    skin = mats["skin"]
    plaid = mats["plaid"]
    teal = mats["teal"]
    # Continuous tailored torso, not a rigid primitive.
    torso_points = [Vector(p) for p in ((-0.385, 0, 1.095), (-0.36, 0, 1.15), (-0.27, 0, 1.255), (-0.15, 0, 1.38), (-0.035, 0, 1.475), (0.015, 0, 1.525))]
    torso_radii = [(0.177, 0.102), (0.20, 0.115), (0.215, 0.126), (0.23, 0.13), (0.215, 0.115), (0.10, 0.075)]
    torso_weights = [
        {"pelvis": 0.85, "spine": 0.15}, {"pelvis": 0.55, "spine": 0.45},
        {"pelvis": 0.15, "spine": 0.85}, {"spine": 0.65, "chest": 0.35},
        {"spine": 0.15, "chest": 0.85}, {"chest": 0.8, "neck": 0.2},
    ]
    tube("Plaid_Shirt_Tailored_Torso", torso_points, torso_radii, torso_weights, plaid, rig, sides=32, cap_end=True)
    ellipsoid("Trouser_Seat", (-0.365, 0, 1.105), (0.145, 0.19, 0.09), teal, rig, "pelvis", 24, 12)

    for side in ("L", "R"):
        sign = SIDE_SIGN[side]
        shoulder = REST["upper_arm." + side]["head"]
        elbow = REST["upper_arm." + side]["tail"]
        wrist = REST["forearm." + side]["tail"]
        upper_name, fore_name, hand_name = "upper_arm." + side, "forearm." + side, "hand." + side
        sleeve_root = shoulder - (elbow - shoulder).normalized() * 0.055
        points = [sleeve_root, shoulder, shoulder.lerp(elbow, 0.22), shoulder.lerp(elbow, 0.72), elbow,
                  elbow.lerp(wrist, 0.28), elbow.lerp(wrist, 0.78), wrist]
        radii = [(0.038, 0.038), (0.074, 0.073), (0.078, 0.074), (0.063, 0.06), (0.060, 0.058), (0.062, 0.057), (0.044, 0.043), (0.037, 0.035)]
        weights = [
            {"clavicle." + side: 0.6, upper_name: 0.4}, {"clavicle." + side: 0.2, upper_name: 0.8}, {upper_name: 1.0}, {upper_name: 1.0},
            {upper_name: 0.5, fore_name: 0.5}, {fore_name: 1.0}, {fore_name: 1.0}, {fore_name: 0.7, hand_name: 0.3},
        ]
        tube("Plaid_Shirt_Sleeve_" + side, points, radii, weights, plaid, rig, sides=16, cap_start=True)
        tube("Shirt_Cuff_" + side, [elbow.lerp(wrist, 0.91), wrist], [(0.043, 0.041), (0.038, 0.036)],
             [{fore_name: 0.85, hand_name: 0.15}, {fore_name: 0.55, hand_name: 0.45}], mats["cuff"], rig, sides=16)

        hip = REST["thigh." + side]["head"]
        knee = REST["thigh." + side]["tail"]
        ankle = REST["shin." + side]["tail"]
        thigh_name, shin_name, foot_name = "thigh." + side, "shin." + side, "foot." + side
        points = [hip, hip.lerp(knee, 0.18), hip.lerp(knee, 0.62), knee,
                  knee.lerp(ankle, 0.24), knee.lerp(ankle, 0.68), knee.lerp(ankle, 0.94), ankle]
        radii = [(0.098, 0.098), (0.104, 0.10), (0.086, 0.086), (0.075, 0.077),
                 (0.079, 0.077), (0.061, 0.061), (0.049, 0.047), (0.047, 0.044)]
        weights = [
            {"pelvis": 0.25, thigh_name: 0.75}, {thigh_name: 1.0}, {thigh_name: 1.0},
            {thigh_name: 0.5, shin_name: 0.5}, {shin_name: 1.0}, {shin_name: 1.0},
            {shin_name: 0.9, foot_name: 0.1}, {shin_name: 0.7, foot_name: 0.3},
        ]
        tube("Teal_Trouser_Leg_" + side, points, radii, weights, teal, rig, sides=18)
        # Outer tailoring seam.
        seam_points = [p + Vector((0, sign * r[0] * 0.97, 0)) for p, r in zip(points[1:-1], radii[1:-1])]
        tube("Trouser_Outseam_" + side, seam_points, [0.0018] * len(seam_points), weights[1:-1], mats["seam"], rig, sides=5)
        make_shoe(side, mats["shoe"], mats["sole"], mats["lace"], rig)

        hand_quat = (REST["hand." + side]["tail"] - REST["hand." + side]["head"]).to_track_quat("Y", "Z")
        ellipsoid("Hand_Palm_" + side, (0.397, sign * 0.276, 1.119), (0.038, 0.034, 0.020), skin, rig, "hand." + side, 16, 10, hand_quat)
        for finger in ("thumb", "index", "middle", "ring", "little"):
            bones = [f"{finger}_{i:02d}.{side}" for i in (1, 2, 3)]
            points = [REST[b]["head"] for b in bones] + [REST[bones[-1]]["tail"]]
            radius = 0.009 if finger != "little" else 0.0075
            weights = [{bones[0]: 1.0}, {bones[0]: 0.45, bones[1]: 0.55}, {bones[1]: 0.45, bones[2]: 0.55}, {bones[2]: 1.0}]
            tube(f"Finger_{finger}_{side}", points, [radius, radius * 0.94, radius * 0.82, radius * 0.60], weights, skin, rig, sides=8, cap_start=True, cap_end=True)

    tube("Neck", [(0.015, 0, 1.515), (0.04, 0, 1.585), (0.057, 0, 1.625)], [(0.061, 0.055), (0.055, 0.052), (0.058, 0.052)],
         [{"chest": 0.6, "neck": 0.4}, {"neck": 0.75, "head": 0.25}, {"head": 1.0}], skin, rig, sides=16)
    ellipsoid("Head_Middle_Aged", (0.076, 0, 1.694), (0.091, 0.080, 0.116), skin, rig, "head", 32, 20)
    ellipsoid("Jaw_And_Chin", (0.103, 0, 1.635), (0.066, 0.065, 0.053), skin, rig, "head", 20, 12)
    for side in ("L", "R"):
        sign = SIDE_SIGN[side]
        ellipsoid("Ear_" + side, (0.058, sign * 0.080, 1.691), (0.020, 0.012, 0.032), skin, rig, "head", 12, 8)
        ellipsoid("Ear_Inner_" + side, (0.065, sign * 0.089, 1.691), (0.010, 0.003, 0.018), mats["ear"], rig, "head", 10, 6)
        ellipsoid("Eye_White_" + side, (0.154, sign * 0.033, 1.718), (0.013, 0.021, 0.010), mats["eye"], rig, "head", 16, 8)
        ellipsoid("Iris_" + side, (0.165, sign * 0.033, 1.718), (0.005, 0.009, 0.008), mats["iris"], rig, "head", 12, 8)
        tube("Eyebrow_" + side, [(0.153, sign * 0.015, 1.739), (0.158, sign * 0.034, 1.744), (0.148, sign * 0.054, 1.739)],
             [0.0035, 0.004, 0.0025], [{"head": 1.0}] * 3, mats["hair"], rig, sides=6)
        tube("Sideburn_" + side, [(0.034, sign * 0.078, 1.758), (0.039, sign * 0.083, 1.716), (0.044, sign * 0.079, 1.686)],
             [0.009, 0.008, 0.004], [{"head": 1.0}] * 3, mats["sideburn"], rig, sides=8)
        tube("Smile_Line_" + side, [(0.157, sign * 0.030, 1.680), (0.157, sign * 0.039, 1.659), (0.146, sign * 0.041, 1.648)],
             [0.0014] * 3, [{"head": 1.0}] * 3, mats["wrinkle"], rig, sides=5)
    # Projecting nose with a tapered bridge and rounded tip.
    tube("Nose_Bridge_And_Tip", [(0.153, 0, 1.723), (0.177, 0, 1.689), (0.181, 0, 1.676), (0.159, 0, 1.669)],
         [(0.014, 0.013), (0.013, 0.016), (0.015, 0.013), (0.019, 0.010)], [{"head": 1.0}] * 4, skin, rig, sides=10, cap_start=True, cap_end=True)
    for sign in (-1, 1):
        ellipsoid("Nostril_" + str(sign), (0.174, sign * 0.011, 1.670), (0.004, 0.005, 0.0028), mats["wrinkle"], rig, "head", 10, 6)
    tube("Mouth_Lips", [(0.150, -0.032, 1.645), (0.160, -0.015, 1.648), (0.163, 0, 1.646), (0.160, 0.015, 1.648), (0.150, 0.032, 1.645)],
         [0.0022, 0.0032, 0.0035, 0.0032, 0.0022], [{"head": 1.0}] * 5, mats["lip"], rig, sides=6)
    ellipsoid("Back_Hair", (0.015, 0, 1.735), (0.065, 0.077, 0.065), mats["hair"], rig, "head", 20, 12)
    make_hat(mats["hat"], mats["hat_band"], rig)

    # Button placket follows the leaning chest surface.
    placket_points = [Vector((-0.275, 0, 1.105)), Vector((-0.205, 0, 1.19)), Vector((-0.092, 0, 1.315)), Vector((0.015, 0, 1.43)), Vector((0.065, 0, 1.50))]
    placket_weights = [{"pelvis": 0.6, "spine": 0.4}, {"spine": 1.0}, {"spine": 0.8, "chest": 0.2}, {"chest": 1.0}, {"chest": 1.0}]
    tube("Shirt_Button_Placket", placket_points, [(0.010, 0.003)] * 5, placket_weights, mats["cuff"], rig, sides=8)
    for i, (p, w) in enumerate(zip(placket_points[:-1], placket_weights[:-1])):
        bone = max(w, key=w.get)
        disk(f"Shirt_Button_{i}", p + Vector((0.003, 0, 0)), 0.006, 0.003, mats["button"], rig, bone, (0.8, 0, -0.3), 12)
    for side, sign in (("L", 1), ("R", -1)):
        vertices = [(0.045, sign * 0.008, 1.555), (0.012, sign * 0.073, 1.544), (0.072, sign * 0.054, 1.485), (0.083, sign * 0.016, 1.512)]
        bind(mesh_object("Shirt_Collar_" + side, vertices, [(0, 1, 2, 3)], mats["cuff"], [{"chest": 0.65, "neck": 0.35}] * 4), rig)


def bone_matrix_at_ends(name, head, tail):
    rest = REST[name]
    rest_direction = (rest["tail"] - rest["head"]).normalized()
    target_direction = (tail - head).normalized()
    rotation = rest_direction.rotation_difference(target_direction)
    matrix = rotation.to_matrix().to_4x4() @ bpy.data.objects["Cyclist_Rig"].data.bones[name].matrix_local
    matrix.translation = head
    return matrix


def iter_action_fcurves(action):
    if hasattr(action, "fcurves"):
        yield from action.fcurves
        return
    for layer in action.layers:
        for strip in layer.strips:
            if hasattr(strip, "channelbags"):
                for bag in strip.channelbags:
                    yield from bag.fcurves


def animate_rig(rig):
    scene = bpy.context.scene
    scene.frame_start = FRAME_START
    scene.frame_end = FRAME_END
    scene.render.fps = FPS
    ordered = ["root", "pelvis", "spine", "chest", "neck", "head"]
    for side in ("L", "R"):
        ordered += ["clavicle." + side, "upper_arm." + side, "forearm." + side, "hand." + side,
                    "thigh." + side, "shin." + side, "foot." + side, "toe." + side]
    contact_errors = []
    for frame in range(FRAME_START, FRAME_END + 1):
        theta = 2 * math.pi * (frame - FRAME_START) / (FRAME_END - FRAME_START)
        pose = compute_pose(theta)
        scene.frame_set(frame)
        for name in ordered:
            pb = rig.pose.bones[name]
            pb.matrix = bone_matrix_at_ends(name, pose["head"][name], pose["tail"][name])
            bpy.context.view_layer.update()
            pb.keyframe_insert(data_path="location", frame=frame, group=name)
            pb.keyframe_insert(data_path="rotation_quaternion", frame=frame, group=name)
        bpy.context.view_layer.update()
        for side in ("L", "R"):
            expected = pedal(side, theta) + Vector((-0.035, 0, 0.105))
            actual = rig.pose.bones["foot." + side].head
            contact_errors.append((actual - expected).length)
            expected_hand = GRIPS[side] + Vector((-0.0725, -SIDE_SIGN[side] * 0.0025, 0.065))
            contact_errors.append((rig.pose.bones["hand." + side].head - expected_hand).length)
    action = rig.animation_data.action
    action.name = "PedalCycle"
    action.use_fake_user = True
    for fcurve in iter_action_fcurves(action):
        for key in fcurve.keyframe_points:
            key.interpolation = "LINEAR"
        fcurve.modifiers.new("CYCLES")
    scene.frame_set(FRAME_START)
    bpy.context.view_layer.update()
    return max(contact_errors)


def import_bicycle_context():
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(BICYCLE))
    imported = set(bpy.data.objects) - before
    collection = bpy.data.collections.new("Bicycle_Context_NOT_EXPORTED")
    bpy.context.scene.collection.children.link(collection)
    for obj in imported:
        for old_collection in list(obj.users_collection):
            old_collection.objects.unlink(obj)
        collection.objects.link(obj)
        obj["preview_context_only"] = True
    return collection


def animate_bicycle_context():
    specs = {
        "L": ("Crank_Arm.001", "Platform_Pedal.001", "Pedal_Reflector.001"),
        "R": ("Crank_Arm", "Platform_Pedal", "Pedal_Reflector"),
    }
    bases = {}
    for side, names in specs.items():
        for name in names:
            obj = bpy.data.objects[name]
            obj.rotation_mode = "QUATERNION"
            bases[name] = obj.matrix_world.copy()
    for frame in range(FRAME_START, FRAME_END + 1):
        theta = 2 * math.pi * (frame - FRAME_START) / (FRAME_END - FRAME_START)
        for side, names in specs.items():
            crank = bpy.data.objects[names[0]]
            transform = Matrix.Translation(BB) @ Quaternion((0, 1, 0), theta).to_matrix().to_4x4() @ Matrix.Translation(-BB)
            crank.matrix_world = transform @ bases[names[0]]
            crank.keyframe_insert(data_path="location", frame=frame)
            crank.keyframe_insert(data_path="rotation_quaternion", frame=frame)
            delta = pedal(side, theta) - pedal(side, 0)
            for name in names[1:]:
                obj = bpy.data.objects[name]
                matrix = bases[name].copy()
                matrix.translation += delta
                obj.matrix_world = matrix
                obj.keyframe_insert(data_path="location", frame=frame)
    for side, names in specs.items():
        for name in names:
            obj = bpy.data.objects[name]
            if obj.animation_data and obj.animation_data.action:
                obj.animation_data.action.name = "Preview_Only_" + name
                for fcurve in iter_action_fcurves(obj.animation_data.action):
                    for key in fcurve.keyframe_points:
                        key.interpolation = "LINEAR"
                    fcurve.modifiers.new("CYCLES")


def setup_preview():
    scene = bpy.context.scene
    ground_mat = material("Studio ground", (0.105, 0.12, 0.125), 0.88)
    bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, -0.006))
    ground = bpy.context.object
    ground.name = "Preview_Ground_NOT_EXPORTED"
    ground.data.materials.append(ground_mat)
    world = bpy.data.worlds.new("Neutral studio world")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.18, 0.21, 0.24, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.35
    scene.world = world

    def area(name, location, energy, size, color):
        data = bpy.data.lights.new(name, "AREA")
        data.energy = energy
        data.shape = "DISK"
        data.size = size
        data.color = color
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        obj.location = location
        obj.rotation_euler = (Vector((0, 0, 1.0)) - obj.location).to_track_quat("-Z", "Y").to_euler()

    area("Preview_Key", (2.4, -3.0, 4.5), 650, 4.0, (1.0, 0.88, 0.74))
    area("Preview_Fill", (0.0, 3.2, 3.0), 500, 3.0, (0.72, 0.84, 1.0))
    area("Preview_Rim", (-2.0, -0.8, 3.5), 700, 3.0, (0.85, 0.93, 1.0))
    camera_data = bpy.data.cameras.new("Preview_Camera")
    camera = bpy.data.objects.new("Preview_Camera", camera_data)
    scene.collection.objects.link(camera)
    camera.location = (3.15, -4.25, 2.55)
    target = Vector((0.02, 0, 1.00))
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera_data.lens = 58
    scene.camera = camera
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 32
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 1400
    scene.render.resolution_y = 1100
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(OUT / "preview.png")
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "AgX"


def evaluated_stats(rig):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    triangles = 0
    vertices = 0
    unweighted = 0
    for obj in RIDER_OBJECTS:
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        mesh.calc_loop_triangles()
        triangles += len(mesh.loop_triangles)
        vertices += len(mesh.vertices)
        for vertex in obj.data.vertices:
            if not vertex.groups:
                unweighted += 1
        evaluated.to_mesh_clear()
    return {"mesh_objects": len(RIDER_OBJECTS), "vertices_before_export": vertices, "triangles": triangles, "unweighted_vertices": unweighted}


def inspect_glb(path):
    data = path.read_bytes()
    magic, version, length = struct.unpack_from("<4sII", data, 0)
    json_length, json_type = struct.unpack_from("<II", data, 12)
    document = json.loads(data[20:20 + json_length])
    animations = []
    for animation in document.get("animations", []):
        max_time = 0.0
        for sampler in animation.get("samplers", []):
            accessor = document["accessors"][sampler["input"]]
            max_time = max(max_time, accessor.get("max", [0.0])[0])
        animations.append({"name": animation.get("name", ""), "duration_seconds": max_time, "channels": len(animation.get("channels", []))})
    return {
        "glb_header_valid": magic == b"glTF" and version == 2 and length == len(data),
        "bytes": len(data), "mib": len(data) / (1024 * 1024),
        "nodes": len(document.get("nodes", [])), "skins": len(document.get("skins", [])),
        "joints": len(document["skins"][0]["joints"]) if document.get("skins") else 0,
        "animations": animations,
    }


clean_scene()
RIDER_OBJECTS = []
define_rest_skeleton()
rig = create_rig()
M = {
    "skin": material("Middle-aged warm skin", (0.48, 0.285, 0.175), 0.62),
    "ear": material("Ear warm shadow", (0.34, 0.16, 0.105), 0.68),
    "wrinkle": material("Facial crease umber", (0.18, 0.072, 0.042), 0.75),
    "lip": material("Natural muted lips", (0.34, 0.115, 0.09), 0.65),
    "eye": material("Eye warm ivory", (0.72, 0.72, 0.65), 0.3),
    "iris": material("Dark brown iris", (0.035, 0.022, 0.012), 0.3),
    "hair": material("Dark hair and brows", (0.025, 0.021, 0.018), 0.82),
    "sideburn": material("Graying sideburns", (0.12, 0.115, 0.10), 0.85),
    "plaid": plaid_material(),
    "cuff": material("Navy collar and cuffs", (0.022, 0.05, 0.076), 0.84),
    "teal": material("Teal cotton trousers", (0.015, 0.12, 0.115), 0.86),
    "seam": material("Teal seam thread", (0.012, 0.075, 0.072), 0.9),
    "shoe": material("Dark brown shoe leather", (0.07, 0.043, 0.026), 0.46),
    "sole": material("Dark shoe rubber", (0.018, 0.02, 0.019), 0.88),
    "lace": material("Waxed brown laces", (0.16, 0.12, 0.08), 0.7),
    "hat": material("Charcoal felt fedora", (0.012, 0.014, 0.013), 0.94),
    "hat_band": material("Black grosgrain ribbon", (0.009, 0.011, 0.012), 0.66),
    "button": material("Dark shirt buttons", (0.018, 0.026, 0.032), 0.38),
}
M["teal"].node_tree.nodes.get("Principled BSDF").inputs["Sheen Weight"].default_value = 0.2
M["hat"].node_tree.nodes.get("Principled BSDF").inputs["Sheen Weight"].default_value = 0.12
create_geometry(rig, M)
max_contact_error = animate_rig(rig)
bicycle_collection = import_bicycle_context()
animate_bicycle_context()
setup_preview()
bpy.context.scene.frame_set(FRAME_START)
bpy.context.view_layer.update()

stats = evaluated_stats(rig)
bpy.ops.object.select_all(action="DESELECT")
rig.select_set(True)
for obj in RIDER_OBJECTS:
    obj.select_set(True)
bpy.context.view_layer.objects.active = rig
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "cyclist.blend"))
bpy.ops.export_scene.gltf(
    filepath=str(OUT / "cyclist.glb"), export_format="GLB", use_selection=True,
    export_animations=True, export_frame_range=True, export_force_sampling=True,
    export_skins=True, export_yup=True, export_apply=True, export_texcoords=True,
    export_normals=True, export_materials="EXPORT", export_cameras=False,
    export_lights=False, export_extras=True,
)
bpy.context.scene.render.filepath = str(OUT / "preview.png")
bpy.ops.render.render(write_still=True)
bpy.context.scene.frame_set(FRAME_START)
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "cyclist.blend"))

glb = inspect_glb(OUT / "cyclist.glb")
report = {
    "asset": "cyclist.glb",
    "method": "Original local Blender/Python procedural meshes, weighted Armature skinning and baked two-bone-IK pedaling. No external human model, web service, MCP, CDP or editor operation.",
    "blender_version": bpy.app.version_string,
    "reference_images": ["build/joker-street/reference/cyclist-subject.jpg", "build/joker-street/reference/reference-cyclist.jpg"],
    "units": "meters",
    "coordinate_convention": {
        "local_origin_blender_xyz": [0.0, 0.0, 0.0],
        "origin_alignment": "Same local origin as Rideable_Bicycle_Root; rider is seated on the existing bicycle without applying a world offset.",
        "blender_forward": "+X", "blender_left": "+Y", "blender_up": "+Z",
        "gltf_forward": "+X", "gltf_up": "+Y", "blender_to_gltf_basis": "(x,y,z) -> (x,z,-y)",
    },
    "bicycle_interface": {
        "source": "build/joker-street/photoreal/vehicles/city_bicycle.glb",
        "source_sha256": hashlib.sha256(BICYCLE.read_bytes()).hexdigest(),
        "source_dimensions_m": [1.8477, 0.6558, 1.115],
        "saddle_center_blender": [-0.33, 0.0, 0.975],
        "saddle_top_max_z": 1.013,
        "grip_centers_blender": {"L": [0.4275, 0.2775, 1.08], "R": [0.4275, -0.2775, 1.08]},
        "bottom_bracket_blender": [-0.15, 0.0, 0.34],
        "pedal_circle_radius_m": PEDAL_RADIUS,
        "phase_zero_angle_radians": PEDAL_PHASE,
        "pedal_centers_y": {"L": 0.155, "R": -0.155},
        "phase_zero_pedal_centers": {"L": [-0.03, 0.155, 0.24], "R": [-0.27, -0.155, 0.44]},
        "shoe_sole_bottom_above_pedal_center_m": 0.011,
        "max_sampled_bone_target_error_m": max_contact_error,
        "note": "The imported preview-only bicycle copy has synchronized crank/pedal animation for visual inspection and is not exported. Integration must drive the separate bicycle crank/pedal assembly with the same 2 s phase.",
    },
    "rig": {
        "armature": "Cyclist_Rig", "bones": len(rig.data.bones),
        "root": "root", "finger_bones": 30,
        "hierarchy": {bone.name: bone.parent.name if bone.parent else None for bone in rig.data.bones},
        "skinning": "Every rider mesh has an Armature modifier; limb rings have blended joint weights; preserve-volume deformation is enabled.",
    },
    "animation": {
        "name": "PedalCycle", "fps": FPS, "frame_start": FRAME_START, "frame_end": FRAME_END,
        "loop_keyframes_inclusive": FRAME_END - FRAME_START + 1,
        "duration_seconds": DURATION, "cadence_rpm": 30,
        "phase": "L foot starts forward/down; R is opposed by pi; first and last keys coincide.",
        "motion": f"Feet follow the measured {PEDAL_RADIUS:.6f} m crank circle; knees use anatomical two-bone IK; pelvis, spine, head and elbows have small secondary motion while wrists remain on grips.",
        "loop_action": True,
    },
    "geometry": stats,
    "export": glb,
    "budget": {"triangle_limit": 30000, "byte_limit": 10485760, "pass": stats["triangles"] < 30000 and glb["bytes"] < 10485760},
    "preview": "preview.png",
    "blend": "cyclist.blend",
    "visual_review": {"render_completed": True, "agent_image_inspection": "pending"},
    "visual_limitations": [
        "Code-built middle-aged likeness and basic facial features; not photorealistic, not an identity reconstruction and not pixel-matched to the references.",
        "Tailored ring-section cloth and rigid shoe/hat forms do not include cloth simulation, skin pores, individual hair strands or complex hand tendon deformation.",
        "Fingers are modeled and skinned in a fixed grip; the PedalCycle does not articulate individual fingers.",
        "The GLB contains only the cyclist. Bicycle crank rotation, wheel motion, steering, ground contact, collision and runtime attachment require subsequent official-CLI integration and validation by the main agent.",
        "The source bicycle GLB is unchanged. Synchronized crank animation exists only on the imported preview copy inside cyclist.blend; it is deliberately absent from cyclist.glb.",
    ],
}
(OUT / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print("CYCLIST_REPORT=" + json.dumps({"geometry": stats, "export": glb, "max_contact_error": max_contact_error}, indent=2))
