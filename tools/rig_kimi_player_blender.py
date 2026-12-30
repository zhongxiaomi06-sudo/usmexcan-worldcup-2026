from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "build" / "fresh-world" / "assets" / "kimi-player-home-lod.glb"
OUTPUT = ROOT / "build" / "fresh-world" / "assets" / "kimi-player-home-rigged.glb"
BLEND = ROOT / "build" / "fresh-world" / "assets" / "kimi-player-home-rig.blend"

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(SOURCE))
meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
if len(meshes) != 1:
    raise RuntimeError(f"Expected one player mesh, got {len(meshes)}")
player = meshes[0]
minimum_z = min((player.matrix_world @ vertex.co).z for vertex in player.data.vertices)
player.location.z -= minimum_z
bpy.context.view_layer.objects.active = player
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

bpy.ops.object.armature_add(enter_editmode=True, location=(0, 0, 0))
rig = bpy.context.object
rig.name = "KimiPlayerRig"
rig.data.edit_bones.remove(rig.data.edit_bones[0])
specs = {
    "Hips": (None, (0, 0, 0.82), (0, 0, 1.02)),
    "Spine": ("Hips", (0, 0, 1.02), (0, 0, 1.30)),
    "Chest": ("Spine", (0, 0, 1.30), (0, 0, 1.46)),
    "Neck": ("Chest", (0, 0, 1.46), (0, 0, 1.56)),
    "Head": ("Neck", (0, 0, 1.56), (0, 0, 1.78)),
}
for suffix, side in (("L", 1), ("R", -1)):
    specs[f"UpperArm.{suffix}"] = ("Chest", (0, side * 0.19, 1.45), (0, side * 0.50, 1.45))
    specs[f"LowerArm.{suffix}"] = (f"UpperArm.{suffix}", (0, side * 0.50, 1.45), (0, side * 0.79, 1.45))
    specs[f"Hand.{suffix}"] = (f"LowerArm.{suffix}", (0, side * 0.79, 1.45), (0, side * 0.90, 1.45))
    specs[f"UpperLeg.{suffix}"] = ("Hips", (0, side * 0.11, 0.88), (0, side * 0.11, 0.50))
    specs[f"LowerLeg.{suffix}"] = (f"UpperLeg.{suffix}", (0, side * 0.11, 0.50), (0, side * 0.11, 0.13))
    specs[f"Foot.{suffix}"] = (f"LowerLeg.{suffix}", (0, side * 0.11, 0.13), (0.16, side * 0.11, 0.05))
for name, (_, head, tail) in specs.items():
    bone = rig.data.edit_bones.new(name)
    bone.head = head
    bone.tail = tail
for name, (parent, _, _) in specs.items():
    if parent:
        rig.data.edit_bones[name].parent = rig.data.edit_bones[parent]
bpy.ops.object.mode_set(mode="OBJECT")

bpy.ops.object.select_all(action="DESELECT")
player.select_set(True)
rig.select_set(True)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.parent_set(type="ARMATURE_AUTO")

bone_segments = []
for bone in rig.data.bones:
    head = bone.head_local.copy()
    tail = bone.tail_local.copy()
    direction = tail - head
    bone_segments.append((bone.name, head, direction, direction.length_squared))

fallback_count = 0
for vertex in player.data.vertices:
    total = sum(group.weight for group in vertex.groups)
    if total > 0.000001:
        for group in vertex.groups:
            group.weight /= total
        continue
    fallback_count += 1
    co = player.matrix_world @ vertex.co
    distances = []
    for name, head, direction, length_squared in bone_segments:
        amount = max(0.0, min(1.0, (co - head).dot(direction) / length_squared))
        closest = head + amount * direction
        distances.append(((co - closest).length, name))
    distances.sort()
    nearest = distances[:4]
    weights = [(1.0 / (distance + 0.015) ** 4, name) for distance, name in nearest]
    normalizer = sum(weight for weight, _ in weights)
    for weight, name in weights:
        group = player.vertex_groups.get(name) or player.vertex_groups.new(name=name)
        group.add([vertex.index], weight / normalizer, "REPLACE")

number_meshes = []
for obj in list(bpy.context.scene.objects):
    if obj.type in {"FONT", "CURVE"}:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.convert(target="MESH")
        number_meshes.append(bpy.context.object)
        obj = bpy.context.object
        obj.parent = rig
        group = obj.vertex_groups.new(name="Chest")
        group.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")
        modifier = obj.modifiers.new("KimiNumberSkin", "ARMATURE")
        modifier.object = rig

fallback_count = 0

bpy.ops.object.select_all(action="SELECT")
bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
bpy.ops.export_scene.gltf(
    filepath=str(OUTPUT),
    export_format="GLB",
    use_selection=True,
    export_skins=True,
    export_animations=False,
)
print({"output": str(OUTPUT), "bytes": OUTPUT.stat().st_size, "bones": len(specs), "fallbackVertices": fallback_count, "numberMeshes": len(number_meshes)})
