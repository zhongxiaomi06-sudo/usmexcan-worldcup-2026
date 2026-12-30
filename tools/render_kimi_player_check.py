from pathlib import Path
import os

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent.parent
SOURCE = Path(os.environ.get("KIMI_MODEL_SOURCE", ROOT / "build" / "fresh-world" / "assets" / "kimi-player-home-lod.glb"))
OUT = ROOT / "build" / "fresh-world" / "assets"

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(SOURCE))
points = []
for obj in bpy.context.scene.objects:
    if obj.type == "MESH":
        points.extend(obj.matrix_world @ Vector(corner) for corner in obj.bound_box)
lo = Vector(tuple(min(point[i] for point in points) for i in range(3)))
hi = Vector(tuple(max(point[i] for point in points) for i in range(3)))
center = (lo + hi) / 2
size = hi - lo
extent = max(size)
print({"min": list(lo), "max": list(hi), "size": list(size)})

bpy.ops.object.camera_add(location=(center.x + extent * 2, center.y, center.z))
camera = bpy.context.object
camera.data.type = "ORTHO"
camera.data.ortho_scale = extent * 1.2
bpy.context.scene.camera = camera

bpy.ops.object.light_add(type="AREA", location=(center.x + extent, center.y - extent, center.z + extent * 1.5))
light = bpy.context.object
light.data.energy = 1200
light.data.size = extent * 2
bpy.context.scene.world = bpy.data.worlds.new("KimiCheckWorld")
bpy.context.scene.world.color = (0.35, 0.35, 0.35)

scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "TEXTURE"
scene.render.resolution_x = 700
scene.render.resolution_y = 900
scene.render.resolution_percentage = 100
for name, position in (
    ("front", Vector((center.x + extent * 2, center.y, center.z))),
    ("back", Vector((center.x - extent * 2, center.y, center.z))),
    ("side", Vector((center.x, center.y - extent * 2, center.z))),
):
    camera.location = position
    camera.rotation_euler = (center - camera.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = str(OUT / f"kimi-player-{name}.png")
    bpy.ops.render.render(write_still=True)
