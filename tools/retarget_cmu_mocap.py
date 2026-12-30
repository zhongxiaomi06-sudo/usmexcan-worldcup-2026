from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "build" / "fresh-world" / "assets" / "kimi-player-home-animated.blend"
OUTPUT = ROOT / "build" / "fresh-world" / "assets" / "kimi-player-home-animated.glb"
BLEND = ROOT / "build" / "fresh-world" / "assets" / "kimi-player-home-animated.blend"
MAPPING = {
    "Hips": "Hips",
    "LowerBack": "Spine",
    "Spine": "Chest",
    "Neck1": "Neck",
    "Head": "Head",
    "LeftArm": "UpperArm.L",
    "LeftForeArm": "LowerArm.L",
    "LeftHand": "Hand.L",
    "LeftUpLeg": "UpperLeg.L",
    "LeftLeg": "LowerLeg.L",
    "LeftFoot": "Foot.L",
    "RightArm": "UpperArm.R",
    "RightForeArm": "LowerArm.R",
    "RightHand": "Hand.R",
    "RightUpLeg": "UpperLeg.R",
    "RightLeg": "LowerLeg.R",
    "RightFoot": "Foot.R",
}


def remove_tracks(rig, name):
    for track in list(rig.animation_data.nla_tracks):
        if track.name == name:
            rig.animation_data.nla_tracks.remove(track)


def bake(rig, source, name, frames):
    action = bpy.data.actions.new(name)
    rig.animation_data.action = action
    for target_frame, source_frame in enumerate(frames, 1):
        bpy.context.scene.frame_set(source_frame)
        bpy.context.view_layer.update()
        for source_name, target_name in MAPPING.items():
            source_bone = source.pose.bones[source_name]
            delta = source_bone.matrix @ source_bone.bone.matrix_local.inverted()
            target_bone = rig.pose.bones[target_name]
            target_bone.rotation_mode = "QUATERNION"
            target_bone.matrix = delta @ target_bone.bone.matrix_local
            target_bone.keyframe_insert(data_path="rotation_quaternion", frame=target_frame, group=target_name)
    rig.animation_data.action = None
    remove_tracks(rig, name)
    track = rig.animation_data.nla_tracks.new()
    track.name = name
    strip = track.strips.new(name, 1, action)
    strip.influence = 1.0
    track.mute = True
    for bone in rig.pose.bones:
        bone.matrix_basis.identity()


bpy.ops.wm.open_mainfile(filepath=str(SOURCE))
rig = bpy.data.objects["KimiPlayerRig"]
rig.animation_data.action = None
bpy.ops.object.select_all(action="DESELECT")

bpy.ops.import_anim.bvh(filepath=str(ROOT / "assets" / "mocap" / "16_35.bvh"), use_fps_scale=True)
run_source = next(obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE" and obj != rig)
bake(rig, run_source, "Run", range(2, 164, 4))
bpy.data.objects.remove(run_source, do_unlink=True)

bpy.ops.import_anim.bvh(filepath=str(ROOT / "assets" / "mocap" / "10_01.bvh"), use_fps_scale=True)
kick_source = next(obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE" and obj != rig)
positions = {"LeftFoot": [], "RightFoot": []}
for frame in range(2, 802, 2):
    bpy.context.scene.frame_set(frame)
    bpy.context.view_layer.update()
    for name in positions:
        positions[name].append((frame, kick_source.pose.bones[name].head.copy()))
speeds = []
for name, samples in positions.items():
    for index in range(1, len(samples)):
        frame, position = samples[index]
        speed = (position - samples[index - 1][1]).length
        speeds.append((speed, frame, name))
speeds.sort(reverse=True)
_, peak_frame, kicking_foot = speeds[0]
start = max(2, peak_frame - 40)
end = min(802, peak_frame + 40)
print({"kickingFoot": kicking_foot, "peakFrame": peak_frame, "clipStart": start, "clipEnd": end})
bake(rig, kick_source, "Kick", range(start, end + 1, 4))
bpy.data.objects.remove(kick_source, do_unlink=True)

bpy.context.scene.render.fps = 30
bpy.ops.object.select_all(action="SELECT")
bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
bpy.ops.export_scene.gltf(
    filepath=str(OUTPUT),
    export_format="GLB",
    use_selection=True,
    export_skins=True,
    export_animations=True,
    export_animation_mode="NLA_TRACKS",
)

bpy.ops.object.camera_add(location=(0, -3.5, 0.9))
camera = bpy.context.object
camera.rotation_euler = (Vector((0, 0, 0.9)) - camera.location).to_track_quat("-Z", "Y").to_euler()
camera.data.type = "ORTHO"
camera.data.ortho_scale = 2.25
scene = bpy.context.scene
scene.camera = camera
scene.world = bpy.data.worlds.new("CmuMocapWorld")
scene.world.color = (0.35, 0.35, 0.35)
bpy.ops.object.light_add(type="AREA", location=(1, -2, 3))
bpy.context.object.data.energy = 1200
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "MATERIAL"
scene.render.resolution_x = 800
scene.render.resolution_y = 900
scene.render.resolution_percentage = 100
for name, frame in (("Run", 12), ("Kick", 10)):
    for track in rig.animation_data.nla_tracks:
        track.mute = track.name != name
        for strip in track.strips:
            strip.influence = 1.0
    scene.frame_set(frame)
    scene.render.filepath = str(ROOT / "build" / "fresh-world" / "assets" / f"kimi-player-{name.lower()}-mocap.png")
    bpy.ops.render.render(write_still=True)
print({"output": str(OUTPUT), "bytes": OUTPUT.stat().st_size})
