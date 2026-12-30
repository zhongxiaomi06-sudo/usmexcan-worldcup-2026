import argparse
import hashlib
import json
import math
import struct
from pathlib import Path

import bpy
from mathutils import Euler, Matrix, Quaternion, Vector

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "build/joker-street/photoreal/cyclist/cyclist.blend"
OUT = ROOT / "build/joker-street/photoreal/npcs"
FPS = 24
SIDE_SIGN = {"L": 1.0, "R": -1.0}
ACTION_DURATIONS = {"Idle": 96, "Talk": 96, "Walk": 48}
PRIMARY_BONES = ["root", "pelvis", "spine", "chest", "neck", "head"]
for _side in ("L", "R"):
    PRIMARY_BONES += [
        "clavicle." + _side,
        "upper_arm." + _side,
        "forearm." + _side,
        "hand." + _side,
        "thigh." + _side,
        "shin." + _side,
        "foot." + _side,
        "toe." + _side,
    ]

VARIANTS = {
    "npc-restaurant-owner": {
        "role": "Generic restaurant owner with a full ivory apron",
        "shirt": (0.34, 0.045, 0.028),
        "cuff": (0.20, 0.025, 0.018),
        "trousers": (0.040, 0.048, 0.060),
        "seam": (0.018, 0.022, 0.028),
        "accessory": "full_apron",
        "apron": (0.78, 0.70, 0.53),
        "hat": False,
    },
    "npc-cafe-owner": {
        "role": "Generic cafe owner with a short forest-green waist apron",
        "shirt": (0.035, 0.22, 0.19),
        "cuff": (0.020, 0.12, 0.105),
        "trousers": (0.32, 0.23, 0.13),
        "seam": (0.18, 0.12, 0.065),
        "accessory": "waist_apron",
        "apron": (0.025, 0.095, 0.065),
        "hat": False,
    },
    "npc-market-vendor": {
        "role": "Generic market vendor with a red headscarf",
        "shirt": (0.62, 0.34, 0.035),
        "cuff": (0.36, 0.16, 0.018),
        "trousers": (0.035, 0.10, 0.22),
        "seam": (0.020, 0.055, 0.12),
        "accessory": "headscarf",
        "scarf": (0.58, 0.035, 0.025),
        "hat": False,
    },
    "npc-route-guide": {
        "role": "Generic route guide with a tan fedora and red neckerchief",
        "shirt": (0.055, 0.26, 0.48),
        "cuff": (0.025, 0.13, 0.25),
        "trousers": (0.38, 0.29, 0.16),
        "seam": (0.22, 0.16, 0.08),
        "accessory": "guide",
        "scarf": (0.65, 0.04, 0.025),
        "hat": True,
        "hat_color": (0.32, 0.20, 0.08),
    },
}


def iter_action_fcurves(action):
    if hasattr(action, "fcurves"):
        yield from action.fcurves
        return
    for layer in action.layers:
        for strip in layer.strips:
            if hasattr(strip, "channelbags"):
                for bag in strip.channelbags:
                    yield from bag.fcurves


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


def material(name, color, roughness=0.78):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.diffuse_color = (*color, 1.0)
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1.0)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Specular IOR Level"].default_value = 0.28
    return mat


def recolor_material(original, name, color):
    mat = original.copy()
    mat.name = name
    mat.diffuse_color = (*color, 1.0)
    if mat.use_nodes:
        shader = mat.node_tree.nodes.get("Principled BSDF")
        if shader:
            for link in list(shader.inputs["Base Color"].links):
                mat.node_tree.links.remove(link)
            shader.inputs["Base Color"].default_value = (*color, 1.0)
            shader.inputs["Roughness"].default_value = 0.8
    return mat


def prepare_master(npc_id, spec):
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE))
    bpy.context.preferences.filepaths.save_version = 0
    rig = bpy.data.objects["Cyclist_Rig"]
    keep = {rig, *rig.children}
    for obj in list(bpy.data.objects):
        if obj not in keep:
            bpy.data.objects.remove(obj, do_unlink=True)
    if not spec["hat"]:
        for obj in list(rig.children):
            if obj.name.startswith("Fedora_"):
                bpy.data.objects.remove(obj, do_unlink=True)
    rig.animation_data_clear()
    for action in list(bpy.data.actions):
        bpy.data.actions.remove(action)
    rig.name = npc_id + "_Rig"
    rig["asset_role"] = spec["role"]
    rig["source"] = "creative_supplement"
    rig["identity"] = "Generic fictional NPC; not a real-person identity reconstruction"
    for pb in rig.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.location = (0, 0, 0)
        pb.rotation_quaternion = Quaternion()
        pb.scale = (1, 1, 1)
    replacements = {}
    color_map = {
        "Navy woven wool-cotton plaid": spec["shirt"],
        "Navy collar and cuffs": spec["cuff"],
        "Teal cotton trousers": spec["trousers"],
        "Teal seam thread": spec["seam"],
    }
    if spec["hat"]:
        color_map["Charcoal felt fedora"] = spec["hat_color"]
        color_map["Black grosgrain ribbon"] = tuple(v * 0.45 for v in spec["hat_color"])
    for obj in rig.children:
        if obj.type != "MESH":
            continue
        for slot in obj.material_slots:
            original = slot.material
            if not original or original.name not in color_map:
                continue
            key = original.name
            if key not in replacements:
                replacements[key] = recolor_material(original, npc_id + "_" + key, color_map[key])
            slot.material = replacements[key]
    return rig


def rest_data(rig):
    return {
        bone.name: {
            "head": bone.head_local.copy(),
            "tail": bone.tail_local.copy(),
            "length": (bone.tail_local - bone.head_local).length,
        }
        for bone in rig.data.bones
    }


def compute_pose(rest, action_name, phase):
    pose = {"head": {}, "tail": {}}
    bob = 0.0
    sway = 0.0
    rotation = Quaternion()
    if action_name == "Idle":
        bob = 0.005 * math.sin(phase)
        sway = 0.004 * math.sin(phase)
        rotation = Euler((0.005 * math.sin(phase), 0.010 * math.sin(phase), 0.006 * math.sin(phase)), "XYZ").to_quaternion()
    elif action_name == "Talk":
        bob = 0.004 * math.sin(phase * 2)
        sway = 0.004 * math.sin(phase)
        rotation = Euler((0.006 * math.sin(phase), 0.012 * math.sin(phase), 0.010 * math.sin(phase)), "XYZ").to_quaternion()
    else:
        bob = 0.012 * math.cos(phase * 2)
        sway = 0.006 * math.sin(phase)
        rotation = Euler((0.008 * math.sin(phase), 0.012 * math.sin(phase * 2), 0.008 * math.sin(phase)), "XYZ").to_quaternion()
    pivot = Vector((0, 0, 0.94))

    def body(point):
        return pivot + Vector((0, sway, bob)) + rotation @ (Vector(point) - pivot)

    definitions = {
        "root": ((0, 0, 0), (0, 0, 0.2)),
        "pelvis": ((0, 0, 0.94), (0, 0, 1.052)),
        "spine": ((0, 0, 1.052), (0, 0, 1.374)),
        "chest": ((0, 0, 1.374), (0, 0, 1.502)),
        "neck": ((0, 0, 1.502), (0, 0, 1.570)),
        "head": ((0, 0, 1.570), (0.015, 0, 1.784)),
    }
    for name, (head, tail) in definitions.items():
        pose["head"][name] = body(head)
        pose["tail"][name] = body(tail)
    if action_name == "Talk":
        pose["tail"]["head"].x += 0.014 * math.sin(phase * 3)
    elif action_name == "Idle":
        pose["tail"]["head"].x += 0.005 * math.sin(phase)

    for side in ("L", "R"):
        sign = SIDE_SIGN[side]
        side_phase = phase + (0 if side == "L" else math.pi)
        shoulder = body((0, sign * 0.205, 1.48))
        pose["head"]["clavicle." + side] = body((0, 0, 1.374))
        pose["tail"]["clavicle." + side] = shoulder
        if action_name == "Talk":
            gesture = math.sin(phase * 2 + (0 if side == "R" else 1.7))
            wrist = body((0.16 + 0.035 * gesture, sign * (0.24 + 0.012 * math.cos(phase)), 1.12 + 0.035 * gesture))
            hand_direction = Vector((0.065, -sign * 0.010, -0.025))
            bend = (0.35, sign * 0.75, -1.0)
        elif action_name == "Walk":
            swing = math.cos(side_phase)
            wrist = body((-0.14 * swing, sign * 0.245, 0.96 + 0.012 * abs(math.sin(side_phase))))
            hand_direction = Vector((0.025, 0, -0.075))
            bend = (1.0, sign * 0.20, -0.25)
        else:
            wrist = body((0.025 + 0.008 * math.sin(phase + (0 if side == "L" else 1.0)), sign * 0.245, 0.96))
            hand_direction = Vector((0.025, 0, -0.075))
            bend = (1.0, sign * 0.25, -0.20)
        upper = rest["upper_arm." + side]
        fore = rest["forearm." + side]
        elbow = solve_ik(shoulder, wrist, upper["length"], fore["length"], bend)
        hand_end = wrist + hand_direction.normalized() * rest["hand." + side]["length"]
        for name, head, tail in (
            ("upper_arm." + side, shoulder, elbow),
            ("forearm." + side, elbow, wrist),
            ("hand." + side, wrist, hand_end),
        ):
            pose["head"][name] = head
            pose["tail"][name] = tail

        hip = body((0, sign * 0.112, 0.955))
        if action_name == "Walk":
            lift = max(0.0, -math.sin(side_phase))
            ankle = Vector((0.19 * math.cos(side_phase), sign * 0.125, 0.115 + 0.105 * lift))
            toe_direction = Vector((1, 0, -0.12 * lift))
        else:
            ankle = body((0.015, sign * 0.125, 0.115))
            toe_direction = Vector((1, 0, -0.04))
        knee = solve_ik(
            hip,
            ankle,
            rest["thigh." + side]["length"],
            rest["shin." + side]["length"],
            (1.0, sign * 0.15, 0.05),
        )
        toe = ankle + toe_direction.normalized() * rest["foot." + side]["length"]
        for name, head, tail in (
            ("thigh." + side, hip, knee),
            ("shin." + side, knee, ankle),
            ("foot." + side, ankle, toe),
            ("toe." + side, toe, toe + Vector((0.055, 0, -0.006))),
        ):
            pose["head"][name] = head
            pose["tail"][name] = tail
    return pose


def bone_matrix_at_ends(rig, rest, name, head, tail):
    rest_direction = (rest[name]["tail"] - rest[name]["head"]).normalized()
    target_direction = (tail - head).normalized()
    rotation = rest_direction.rotation_difference(target_direction)
    matrix = rotation.to_matrix().to_4x4() @ rig.data.bones[name].matrix_local
    matrix.translation = head
    return matrix


def apply_pose(rig, rest, pose):
    for name in PRIMARY_BONES:
        pb = rig.pose.bones[name]
        pb.matrix = bone_matrix_at_ends(rig, rest, name, pose["head"][name], pose["tail"][name])
        bpy.context.view_layer.update()


def make_action(rig, rest, name):
    scene = bpy.context.scene
    duration = ACTION_DURATIONS[name]
    step = 3 if name != "Walk" else 2
    frames = sorted(set(range(0, duration + 1, step)) | {duration})
    rig.animation_data_create()
    rig.animation_data.action = None
    previous_rotations = {}
    for frame in frames:
        phase = math.tau * frame / duration
        scene.frame_set(frame)
        pose = compute_pose(rest, name, phase)
        apply_pose(rig, rest, pose)
        for bone_name in PRIMARY_BONES:
            pb = rig.pose.bones[bone_name]
            if bone_name in previous_rotations and previous_rotations[bone_name].dot(pb.rotation_quaternion) < 0:
                pb.rotation_quaternion.negate()
            previous_rotations[bone_name] = pb.rotation_quaternion.copy()
            pb.keyframe_insert(data_path="location", frame=frame, group=bone_name)
            pb.keyframe_insert(data_path="rotation_quaternion", frame=frame, group=bone_name)
    action = rig.animation_data.action
    action.name = name
    action.use_fake_user = True
    for fcurve in iter_action_fcurves(action):
        for key in fcurve.keyframe_points:
            key.interpolation = "LINEAR"
        fcurve.modifiers.new("CYCLES")
    track = rig.animation_data.nla_tracks.new()
    track.name = name
    strip = track.strips.new(name, 0, action)
    strip.influence = 1.0
    track.mute = True
    rig.animation_data.action = None
    return {"name": name, "fps": FPS, "frames": [0, duration], "duration_seconds": duration / FPS, "loop": True, "keyframed_bones": len(PRIMARY_BONES)}


def inverse_bind_matrix(rig, weights):
    matrix = Matrix.Identity(4)
    matrix.zero()
    total = sum(weights.values())
    for bone_name, weight in weights.items():
        pb = rig.pose.bones[bone_name]
        deform = pb.matrix @ pb.bone.matrix_local.inverted()
        matrix += deform.inverted() * (weight / total)
    return matrix


def mesh_object(name, vertices, faces, weights, mat, rig):
    rest_vertices = [inverse_bind_matrix(rig, weight) @ Vector(vertex) for vertex, weight in zip(vertices, weights)]
    mesh = bpy.data.meshes.new(name + "_Mesh")
    mesh.from_pydata(rest_vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.parent = rig
    obj.data.materials.append(mat)
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    groups = {}
    for index, weight in enumerate(weights):
        for bone_name, value in weight.items():
            if value <= 0:
                continue
            if bone_name not in groups:
                groups[bone_name] = obj.vertex_groups.new(name=bone_name)
            groups[bone_name].add([index], value / sum(weight.values()), "REPLACE")
    modifier = obj.modifiers.new("NPC_Skin", "ARMATURE")
    modifier.object = rig
    modifier.use_deform_preserve_volume = True
    obj["source"] = "creative_supplement"
    return obj


def apron_panel(rig, mat, full):
    if full:
        rows = [
            (1.41, 0.145, 0.09, {"chest": 1.0}),
            (1.33, 0.170, 0.17, {"spine": 0.8, "chest": 0.2}),
            (1.18, 0.175, 0.18, {"spine": 1.0}),
            (1.02, 0.175, 0.19, {"pelvis": 1.0}),
            (0.86, 0.155, 0.20, None),
            (0.70, 0.135, 0.21, None),
        ]
    else:
        rows = [
            (1.04, 0.180, 0.19, {"pelvis": 1.0}),
            (0.91, 0.160, 0.20, None),
            (0.68, 0.135, 0.21, None),
        ]
    columns = 8
    vertices, faces, weights = [], [], []
    for z, x, half_width, row_weight in rows:
        for column in range(columns + 1):
            fraction = column / columns
            y = (fraction * 2 - 1) * half_width
            bulge = 0.012 * (1 - (y / half_width) ** 2)
            vertices.append((x + bulge, y, z))
            if row_weight is not None:
                weight = row_weight.copy()
            else:
                side = "L" if y >= 0 else "R"
                side_weight = 0.45 if z > 0.8 else 0.70
                weight = {"pelvis": 1.0 - side_weight, "thigh." + side: side_weight}
            weights.append(weight)
    for row in range(len(rows) - 1):
        for column in range(columns):
            a = row * (columns + 1) + column
            faces.append((a, a + 1, a + columns + 2, a + columns + 1))
    obj = mesh_object("Full_Apron" if full else "Waist_Apron", vertices, faces, weights, mat, rig)
    if full:
        for side in ("L", "R"):
            sign = SIDE_SIGN[side]
            strap_vertices = [
                (0.155, sign * 0.075, 1.40),
                (0.115, sign * 0.065, 1.48),
                (0.020, sign * 0.055, 1.535),
                (-0.060, sign * 0.055, 1.49),
            ]
            tube_mesh("Apron_Strap_" + side, strap_vertices, [0.012] * 4, [{"chest": 1.0}] * 4, mat, rig)
    return obj


def tube_mesh(name, points, radii, weights, mat, rig, sides=10):
    points = [Vector(point) for point in points]
    vertices, faces, vertex_weights = [], [], []
    for index, (point, radius) in enumerate(zip(points, radii)):
        if index == 0:
            tangent = (points[1] - point).normalized()
        elif index == len(points) - 1:
            tangent = (point - points[index - 1]).normalized()
        else:
            tangent = (points[index + 1] - points[index - 1]).normalized()
        reference = Vector((0, 1, 0))
        if abs(tangent.dot(reference)) > 0.92:
            reference = Vector((1, 0, 0))
        u = (reference - tangent * reference.dot(tangent)).normalized()
        v = tangent.cross(u).normalized()
        for ring in range(sides):
            angle = math.tau * ring / sides
            vertices.append(point + radius * (u * math.cos(angle) + v * math.sin(angle)))
            vertex_weights.append(weights[index])
    for index in range(len(points) - 1):
        for ring in range(sides):
            a = index * sides + ring
            b = index * sides + (ring + 1) % sides
            faces.append((a, b, b + sides, a + sides))
    faces.append(tuple(reversed(range(sides))))
    faces.append(tuple((len(points) - 1) * sides + ring for ring in range(sides)))
    return mesh_object(name, vertices, faces, vertex_weights, mat, rig)


def headscarf(rig, mat):
    rings = [
        (1.715, 0.107, 0.091),
        (1.755, 0.103, 0.089),
        (1.800, 0.075, 0.066),
        (1.825, 0.025, 0.023),
        (1.830, 0.003, 0.003),
    ]
    sides = 32
    vertices, faces, weights = [], [], []
    for z, rx, ry in rings:
        for index in range(sides):
            angle = math.tau * index / sides
            vertices.append((0.005 + rx * math.cos(angle), ry * math.sin(angle), z))
            weights.append({"head": 1.0})
    for ring in range(len(rings) - 1):
        for index in range(sides):
            a = ring * sides + index
            b = ring * sides + (index + 1) % sides
            faces.append((a, b, b + sides, a + sides))
    mesh_object("Vendor_Headscarf_Cap", vertices, faces, weights, mat, rig)
    tail_vertices = [(-0.090, -0.040, 1.725), (-0.090, 0.040, 1.725), (-0.125, 0.030, 1.57), (-0.145, -0.025, 1.55)]
    mesh_object("Vendor_Headscarf_Tail", tail_vertices, [(0, 1, 2, 3)], [{"head": 1.0}] * 4, mat, rig)


def neckerchief(rig, mat):
    points = [(0.005 + 0.072 * math.cos(math.tau * i / 24), 0.065 * math.sin(math.tau * i / 24), 1.525) for i in range(25)]
    tube_mesh("Guide_Neckerchief_Ring", points, [0.012] * len(points), [{"neck": 1.0}] * len(points), mat, rig, sides=8)
    vertices = [(0.185, -0.060, 1.50), (0.185, 0.060, 1.50), (0.215, 0.0, 1.36)]
    mesh_object("Guide_Neckerchief_Triangle", vertices, [(0, 1, 2)], [{"chest": 1.0}] * 3, mat, rig)


def add_accessories(rig, rest, npc_id, spec):
    apply_pose(rig, rest, compute_pose(rest, "Idle", 0.0))
    bpy.context.view_layer.update()
    if spec["accessory"] in {"full_apron", "waist_apron"}:
        mat = material(npc_id + "_Apron", spec["apron"], 0.86)
        apron_panel(rig, mat, spec["accessory"] == "full_apron")
    elif spec["accessory"] == "headscarf":
        headscarf(rig, material(npc_id + "_Headscarf", spec["scarf"], 0.82))
    else:
        neckerchief(rig, material(npc_id + "_Neckerchief", spec["scarf"], 0.78))


def evaluated_stats(rig):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    triangles = 0
    vertices = 0
    unweighted = 0
    mesh_objects = [obj for obj in rig.children if obj.type == "MESH"]
    for obj in mesh_objects:
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        mesh.calc_loop_triangles()
        triangles += len(mesh.loop_triangles)
        vertices += len(mesh.vertices)
        unweighted += sum(1 for vertex in obj.data.vertices if not vertex.groups)
        evaluated.to_mesh_clear()
    return {"mesh_objects": len(mesh_objects), "vertices": vertices, "triangles": triangles, "unweighted_vertices": unweighted}


def inspect_glb(path):
    data = path.read_bytes()
    magic, version, length = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF" or version != 2 or length != len(data):
        raise RuntimeError("Invalid GLB header: " + str(path))
    json_length, json_type = struct.unpack_from("<II", data, 12)
    if json_type != 0x4E4F534A:
        raise RuntimeError("Missing GLB JSON chunk: " + str(path))
    document = json.loads(data[20:20 + json_length])
    nodes = document.get("nodes", [])
    animations = []
    for animation in document.get("animations", []):
        duration = 0.0
        targeted_joints = set()
        paths = set()
        for sampler in animation.get("samplers", []):
            accessor = document["accessors"][sampler["input"]]
            duration = max(duration, accessor.get("max", [0.0])[0])
        for channel in animation.get("channels", []):
            target = channel["target"]
            targeted_joints.add(target["node"])
            paths.add(target["path"])
        animations.append({
            "name": animation.get("name", ""),
            "duration_seconds": duration,
            "channels": len(animation.get("channels", [])),
            "targeted_joints": len(targeted_joints),
            "paths": sorted(paths),
        })
    skins = document.get("skins", [])
    joint_names = [nodes[index].get("name", "") for index in skins[0]["joints"]] if skins else []
    node_names = [node.get("name", "") for node in nodes]
    forbidden = [name for name in node_names if any(token in name.lower() for token in ("bicycle", "preview", "basket", "wheel", "pedal"))]
    expected = {"Idle", "Talk", "Walk"}
    actual = {animation["name"] for animation in animations}
    if actual != expected:
        raise RuntimeError(f"Animation mismatch in {path}: {sorted(actual)}")
    if len(joint_names) != 52 or len(set(joint_names)) != 52:
        raise RuntimeError(f"Skin joint mismatch in {path}: {len(joint_names)}")
    if forbidden:
        raise RuntimeError(f"Forbidden bicycle/Preview nodes in {path}: {forbidden}")
    if any(animation["targeted_joints"] < 20 or "rotation" not in animation["paths"] for animation in animations):
        raise RuntimeError(f"Insufficient skeletal animation channels in {path}")
    if any(uri.get("uri", "").startswith(("http:", "https:")) for uri in document.get("images", []) + document.get("buffers", [])):
        raise RuntimeError("External resource URI in " + str(path))
    return {
        "glb_header_valid": True,
        "nodes": len(nodes),
        "skins": len(skins),
        "joints": len(joint_names),
        "joint_names": joint_names,
        "animations": animations,
        "forbidden_node_names": forbidden,
        "validated": True,
    }


def setup_preview(npc_id):
    scene = bpy.context.scene
    ground_mat = material(npc_id + "_Preview_Ground", (0.105, 0.12, 0.125), 0.88)
    bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, -0.006))
    ground = bpy.context.object
    ground.name = "Preview_Ground_NOT_EXPORTED"
    ground.data.materials.append(ground_mat)
    world = bpy.data.worlds.new(npc_id + "_Preview_World")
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
    camera.location = (3.0, -4.2, 2.35)
    camera.rotation_euler = (Vector((0.03, 0, 0.96)) - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = 2.15
    scene.camera = camera
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 900
    scene.render.resolution_y = 1000
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "AgX"


def build_variant(npc_id, spec, export_only=False):
    target = OUT / npc_id
    target.mkdir(parents=True, exist_ok=True)
    rig = prepare_master(npc_id, spec)
    rest = rest_data(rig)
    add_accessories(rig, rest, npc_id, spec)
    actions = [make_action(rig, rest, name) for name in ("Idle", "Talk", "Walk")]
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.frame_start = 0
    scene.frame_end = ACTION_DURATIONS["Idle"]
    rig.animation_data.action = bpy.data.actions["Idle"]
    scene.frame_set(0)
    bpy.context.view_layer.update()
    stats = evaluated_stats(rig)
    if stats["unweighted_vertices"]:
        raise RuntimeError(f"Unweighted vertices in {npc_id}: {stats['unweighted_vertices']}")
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True)
    for obj in rig.children:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = rig
    blend_path = target / (npc_id + ".blend")
    glb_path = target / (npc_id + ".glb")
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    bpy.ops.export_scene.gltf(
        filepath=str(glb_path),
        export_format="GLB",
        use_selection=True,
        export_animations=True,
        export_animation_mode="ACTIONS",
        export_frame_range=False,
        export_force_sampling=True,
        export_skins=True,
        export_yup=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_cameras=False,
        export_lights=False,
        export_extras=True,
    )
    validation = inspect_glb(glb_path)
    preview_path = target / "preview.png"
    if not export_only:
        rig.animation_data.action = bpy.data.actions["Talk"]
        scene.frame_set(18)
        setup_preview(npc_id)
        scene.render.filepath = str(preview_path)
        bpy.ops.render.render(write_still=True)
    elif not preview_path.exists():
        raise RuntimeError("--export-only requires an existing preview: " + str(preview_path))
    return {
        "id": npc_id,
        "role": spec["role"],
        "source": "creative_supplement",
        "master": "build/joker-street/photoreal/cyclist/cyclist.blend",
        "master_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        "files": {
            "glb": str(glb_path.relative_to(ROOT)),
            "blend": str(blend_path.relative_to(ROOT)),
            "preview": str(preview_path.relative_to(ROOT)),
        },
        "bone_count": len(rig.data.bones),
        "skinned_mesh_count": stats["mesh_objects"],
        "triangles": stats["triangles"],
        "vertices": stats["vertices"],
        "unweighted_vertices": stats["unweighted_vertices"],
        "actions": actions,
        "bytes": {"glb": glb_path.stat().st_size, "blend": blend_path.stat().st_size, "preview": preview_path.stat().st_size},
        "glb_validation": validation,
        "preview_action": {"name": "Talk", "frame": 18},
        "identity": "Generic fictional NPC variant; no real-person identity claimed",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=sorted(VARIANTS))
    parser.add_argument("--export-only", action="store_true")
    args = parser.parse_args(sys_argv())
    OUT.mkdir(parents=True, exist_ok=True)
    selected = [args.only] if args.only else list(VARIANTS)
    reports = []
    for npc_id in selected:
        print("BUILDING_NPC=" + npc_id, flush=True)
        report = build_variant(npc_id, VARIANTS[npc_id], args.export_only)
        reports.append(report)
        print("NPC_VALIDATED=" + json.dumps({"id": npc_id, "bones": report["bone_count"], "triangles": report["triangles"], "animations": report["glb_validation"]["animations"]}), flush=True)
    report_path = OUT / "report.json"
    if args.only and report_path.exists():
        previous = json.loads(report_path.read_text(encoding="utf-8"))
        by_id = {item["id"]: item for item in previous.get("variants", [])}
        by_id.update({item["id"]: item for item in reports})
        reports = [by_id[npc_id] for npc_id in VARIANTS if npc_id in by_id]
    document = {
        "source": "creative_supplement",
        "method": "Local Blender reuse of the supplied skinned cyclist master; bicycle and Preview objects removed; procedural bone keyframes and simple bound accessories. No editor, MCP, CDP, internal interface, generation service or starlight consumption.",
        "blender_version": bpy.app.version_string,
        "variant_count": len(reports),
        "variants": reports,
        "limitations": [
            "Walk is an in-place cyclic gait; runtime locomotion and ground synchronization are not included.",
            "Accessories use rigid or blended bone skinning, not cloth simulation.",
            "The inherited stylized face and fixed finger poses are retained; these are generic fictional variants, not real-person likenesses.",
            "Assets are built and inspected locally only; no editor placement or runtime integration has been performed.",
        ],
    }
    report_path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("NPC_REPORT=" + str(report_path), flush=True)


def sys_argv():
    import sys
    return sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


if __name__ == "__main__":
    main()
