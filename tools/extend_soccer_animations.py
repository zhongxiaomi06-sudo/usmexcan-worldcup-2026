from pathlib import Path
import math

import bpy
from mathutils import Vector


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "build/fresh-world/assets/kimi-player-home-animated.blend"
AWAY_SOURCE = ROOT / "build/fresh-world/assets/kimi-player-away-animated.glb"
OUT_DIR = ROOT / "build/fresh-world/mexico-assets"
USED_BONES = {
    "Hips", "Head", "UpperArm_L", "LowerArm_L", "UpperArm_R", "LowerArm_R",
    "UpperLeg_L", "LowerLeg_L", "UpperLeg_R", "LowerLeg_R", "Foot_L", "Foot_R",
}


def radians(values):
    return tuple(math.radians(value) for value in values)


def neutral_pose():
    return {name: ((0, 0, 0), (0, 0, 0)) for name in USED_BONES}


def pose(**bones):
    result = neutral_pose()
    for name, value in bones.items():
        rotation = radians(value[:3])
        location = value[3:6] if len(value) == 6 else (0, 0, 0)
        result[name] = (rotation, location)
    return result


def add_clip(rig, name, keys):
    action = bpy.data.actions.new(name)
    rig.animation_data.action = action
    for frame, current in keys:
        for bone_name, (rotation, location) in current.items():
            bone = rig.pose.bones[bone_name.replace("_", ".")]
            bone.rotation_mode = "XYZ"
            bone.rotation_euler = rotation
            bone.location = location
            bone.keyframe_insert(data_path="rotation_euler", frame=frame, group=bone_name)
            bone.keyframe_insert(data_path="location", frame=frame, group=bone_name)
    rig.animation_data.action = None
    for old_track in list(rig.animation_data.nla_tracks):
        if old_track.name == name:
            rig.animation_data.nla_tracks.remove(old_track)
    track = rig.animation_data.nla_tracks.new()
    track.name = name
    track.strips.new(name, 1, action)
    track.mute = True
    for bone in rig.pose.bones:
        bone.matrix_basis.identity()


def point_at(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def render_pose(rig, clip, frame, path):
    for track in rig.animation_data.nla_tracks:
        track.mute = track.name != clip
        for strip in track.strips:
            strip.influence = 1.0
    bpy.context.scene.frame_set(frame)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.render.resolution_x = 800
    scene.render.resolution_y = 800
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE))
    rig = bpy.data.objects["KimiPlayerRig"]
    neutral = neutral_pose()
    add_clip(rig, "SlideTackle", [
        (1, neutral),
        (8, pose(Hips=(55, 0, 12, 0, -0.25, -0.35), UpperArm_L=(15, -55, 15), UpperArm_R=(-15, 55, -15), UpperLeg_L=(-65, 0, 0), UpperLeg_R=(30, 0, 0), LowerLeg_R=(65, 0, 0))),
        (20, pose(Hips=(78, 0, 18, 0, -0.7, -0.55), UpperArm_L=(20, -70, 20), UpperArm_R=(-20, 70, -20), UpperLeg_L=(-80, 0, 0), UpperLeg_R=(35, 0, 0), LowerLeg_R=(75, 0, 0))),
        (30, pose(Hips=(78, 0, 18, 0, -0.7, -0.55), UpperArm_L=(20, -70, 20), UpperArm_R=(-20, 70, -20), UpperLeg_L=(-80, 0, 0), UpperLeg_R=(35, 0, 0), LowerLeg_R=(75, 0, 0))),
        (45, neutral),
    ])
    add_clip(rig, "GoalkeeperDive", [
        (1, neutral),
        (8, pose(Hips=(55, 0, 0, 0.35, 0, -0.1), UpperArm_L=(-135, -20, 15), LowerArm_L=(-35, 0, 0), UpperArm_R=(-135, 20, -15), LowerArm_R=(-35, 0, 0))),
        (18, pose(Hips=(82, 0, 0, 0.85, 0, -0.35), UpperArm_L=(-165, -10, 10), LowerArm_L=(-10, 0, 0), UpperArm_R=(-165, 10, -10), LowerArm_R=(-10, 0, 0))),
        (28, pose(Hips=(82, 0, 0, 0.85, 0, -0.35), UpperArm_L=(-165, -10, 10), LowerArm_L=(-10, 0, 0), UpperArm_R=(-165, 10, -10), LowerArm_R=(-10, 0, 0))),
        (42, neutral),
    ])
    add_clip(rig, "Header", [
        (1, neutral),
        (8, pose(Hips=(15, 0, 0, 0, 0, -0.2), Head=(20, 0, 0), UpperLeg_L=(35, 0, 0), UpperLeg_R=(35, 0, 0), LowerLeg_L=(55, 0, 0), LowerLeg_R=(55, 0, 0), UpperArm_L=(30, 0, 0), UpperArm_R=(30, 0, 0))),
        (14, pose(Hips=(-18, 0, 0, 0, 0, 0.35), Head=(-25, 0, 0), UpperArm_L=(-45, 0, 0), UpperArm_R=(-45, 0, 0))),
        (22, pose(Hips=(12, 0, 0, 0, 0, -0.12), Head=(15, 0, 0), UpperLeg_L=(25, 0, 0), UpperLeg_R=(25, 0, 0), LowerLeg_L=(45, 0, 0), LowerLeg_R=(45, 0, 0))),
        (30, neutral),
    ])
    add_clip(rig, "Celebrate", [
        (1, neutral),
        (8, pose(UpperArm_L=(-145, -25, 20), LowerArm_L=(-25, 0, 0), UpperArm_R=(-145, 25, -20), LowerArm_R=(-25, 0, 0), Head=(-12, 0, 0))),
        (16, pose(Hips=(0, 0, 0, 0, 0, 0.22), UpperArm_L=(-155, -25, 20), LowerArm_L=(-20, 0, 0), UpperArm_R=(-155, 25, -20), LowerArm_R=(-20, 0, 0), Head=(-15, 0, 0))),
        (24, pose(UpperArm_L=(-145, -25, 20), LowerArm_L=(-25, 0, 0), UpperArm_R=(-145, 25, -20), LowerArm_R=(-25, 0, 0), Head=(-12, 0, 0))),
        (36, neutral),
    ])
    bpy.ops.object.select_all(action="SELECT")
    home_blend = OUT_DIR / "mexico-player-home.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(home_blend))
    bpy.ops.export_scene.gltf(
        filepath=str(OUT_DIR / "mexico-player-home.glb"),
        export_format="GLB",
        use_selection=True,
        export_skins=True,
        export_animations=True,
        export_animation_mode="NLA_TRACKS",
    )
    bpy.ops.object.camera_add(location=(2.5, -4.5, 2.0))
    camera = bpy.context.object
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 3.2
    point_at(camera, (0.2, 0, 0.8))
    bpy.context.scene.camera = camera
    bpy.context.scene.world = bpy.data.worlds.new("ActionPreviewWorld")
    bpy.context.scene.world.color = (0.4, 0.45, 0.5)
    bpy.ops.object.light_add(type="AREA", location=(1, -3, 4))
    bpy.context.object.data.energy = 1000
    render_pose(rig, "SlideTackle", 20, OUT_DIR / "mexico-slide-tackle.png")
    render_pose(rig, "GoalkeeperDive", 18, OUT_DIR / "mexico-goalkeeper-dive.png")
    render_pose(rig, "Header", 14, OUT_DIR / "mexico-header.png")
    render_pose(rig, "Celebrate", 16, OUT_DIR / "mexico-celebrate.png")
    for track in rig.animation_data.nla_tracks:
        track.mute = True
    bpy.ops.import_scene.gltf(filepath=str(AWAY_SOURCE))
    away_rig = next(obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE" and obj != rig)
    away_rig.animation_data_create()
    for track in rig.animation_data.nla_tracks:
        new_track = away_rig.animation_data.nla_tracks.new()
        new_track.name = track.name
        for strip in track.strips:
            new_track.strips.new(strip.name, 1, strip.action)
        new_track.mute = True
    def remove_tree(obj):
        for child in list(obj.children):
            remove_tree(child)
        bpy.data.objects.remove(obj, do_unlink=True)
    remove_tree(rig)
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_DIR / "mexico-player-away.blend"))
    bpy.ops.export_scene.gltf(
        filepath=str(OUT_DIR / "mexico-player-away.glb"),
        export_format="GLB",
        use_selection=True,
        export_skins=True,
        export_animations=True,
        export_animation_mode="NLA_TRACKS",
    )
    print("Mexico player animations exported")


if __name__ == "__main__":
    main()
