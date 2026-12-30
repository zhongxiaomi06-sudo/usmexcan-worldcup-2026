from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "build" / "fresh-world" / "assets" / "kimi-player-home-tpose.glb"
OUTPUT = ROOT / "build" / "fresh-world" / "assets" / "kimi-player-home-lod.glb"

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(SOURCE))
meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
if not meshes:
    raise RuntimeError("No mesh found in Kimi GLB")

source_triangles = 0
for obj in meshes:
    obj.data.calc_loop_triangles()
    source_triangles += len(obj.data.loop_triangles)
    modifier = obj.modifiers.new("RealtimeLOD", "DECIMATE")
    modifier.ratio = min(1.0, 18000 / source_triangles)
    modifier.use_collapse_triangulate = True
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    obj.location *= 1.8
    obj.scale *= 1.8
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

for image in bpy.data.images:
    if image.source == "FILE" and max(image.size) > 2048:
        image.scale(2048, 2048)

bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.gltf(
    filepath=str(OUTPUT),
    export_format="GLB",
    use_selection=True,
    export_apply=True,
    export_animations=False,
)

triangles = 0
for obj in meshes:
    obj.data.calc_loop_triangles()
    triangles += len(obj.data.loop_triangles)
print({"sourceTriangles": source_triangles, "lodTriangles": triangles, "bytes": OUTPUT.stat().st_size})
if triangles > 20000 or OUTPUT.stat().st_size > 32 * 1024 * 1024:
    raise RuntimeError("LOD exceeds realtime budget")
