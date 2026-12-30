from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "build" / "fresh-world" / "assets" / "kimi-player-home-animated.blend"
OUTPUT = ROOT / "build" / "fresh-world" / "assets" / "kimi-player-steward-animated.glb"

bpy.ops.wm.open_mainfile(filepath=str(SOURCE))
images = set()
for material in bpy.data.materials:
    if not material.use_nodes:
        continue
    for node in material.node_tree.nodes:
        if node.type != "BSDF_PRINCIPLED":
            continue
        for link in node.inputs["Base Color"].links:
            if link.from_node.type == "TEX_IMAGE" and link.from_node.image:
                images.add(link.from_node.image)

for image in images:
    width, height = image.size
    pixels = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    rgba = pixels.reshape((-1, 4))
    rgb = rgba[:, :3]
    red, green, blue = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    mask = (green > red * 1.12) & (green > blue * 1.04) & (green > 0.035)
    luminance = red * 0.2126 + green * 0.7152 + blue * 0.0722
    rgb[mask, 0] = luminance[mask] * 1.0
    rgb[mask, 1] = luminance[mask] * 0.72
    rgb[mask, 2] = luminance[mask] * 0.06
    image.pixels.foreach_set(rgba.ravel())
    image.update()

bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.gltf(
    filepath=str(OUTPUT),
    export_format="GLB",
    use_selection=True,
    export_skins=True,
    export_animations=True,
    export_animation_mode="NLA_TRACKS",
)
print({"output": str(OUTPUT), "bytes": OUTPUT.stat().st_size, "baseColorImages": len(images)})
