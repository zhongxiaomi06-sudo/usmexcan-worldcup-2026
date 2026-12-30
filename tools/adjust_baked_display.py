from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "build" / "joker-street" / "baked" / "map-baked.glb"
TARGET = ROOT / "build" / "joker-street" / "baked" / "map-baked-display.glb"


def main():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    bpy.ops.import_scene.gltf(filepath=str(SOURCE))
    for mat in bpy.data.materials:
        if not mat.use_nodes or mat.name == "map-collision-proxy-invisible":
            continue
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        shader = nodes.get("Principled BSDF")
        for link in list(shader.inputs["Base Color"].links):
            links.remove(link)
        shader.inputs["Base Color"].default_value = (0, 0, 0, 1)
        shader.inputs["Emission Strength"].default_value = 0.45 if mat.name == "ASPHALT" else 0.65
    bpy.ops.export_scene.gltf(filepath=str(TARGET), export_format="GLB",
                              export_animations=False, export_vertex_color="MATERIAL")
    print({"bytes": TARGET.stat().st_size})


if __name__ == "__main__":
    main()
