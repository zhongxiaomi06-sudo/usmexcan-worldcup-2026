from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent.parent
bpy.ops.wm.open_mainfile(filepath=str(ROOT / "build" / "fresh-world" / "assets" / "kimi-player-home-rig.blend"))
rig = bpy.data.objects["KimiPlayerRig"]
bone = rig.pose.bones["UpperLeg.R"]
bone.rotation_mode = "XYZ"
bone.rotation_euler = (0.5, 0, 0)
bpy.context.view_layer.update()

bpy.ops.object.camera_add(location=(0, -3.5, 0.9))
camera = bpy.context.object
camera.rotation_euler = (Vector((0, 0, 0.9)) - camera.location).to_track_quat("-Z", "Y").to_euler()
camera.data.type = "ORTHO"
camera.data.ortho_scale = 2.25
scene = bpy.context.scene
scene.camera = camera
scene.world = bpy.data.worlds.new("KimiPoseWorld")
scene.world.color = (0.35, 0.35, 0.35)
bpy.ops.object.light_add(type="AREA", location=(1, -2, 3))
bpy.context.object.data.energy = 1200
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "MATERIAL"
scene.render.resolution_x = 800
scene.render.resolution_y = 900
scene.render.resolution_percentage = 100
scene.render.filepath = str(ROOT / "build" / "fresh-world" / "assets" / "kimi-player-test-pose.png")
bpy.ops.render.render(write_still=True)
print(tuple(bone.matrix.to_quaternion()))
