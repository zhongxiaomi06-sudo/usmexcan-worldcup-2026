from pathlib import Path
import json
import math

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "joker-street" / "baked"
OUT.mkdir(parents=True, exist_ok=True)
SOURCE = ROOT / "build" / "joker-street" / "map-source.glb"


def main():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    bpy.ops.import_scene.gltf(filepath=str(SOURCE))
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 24
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 2
    scene.cycles.use_denoising = False
    world = bpy.data.worlds.new("Tel Aviv daylight")
    world.use_nodes = True
    environment = world.node_tree.nodes.new("ShaderNodeTexEnvironment")
    environment.image = bpy.data.images.load(str(ROOT / "build" / "joker-street" / "assets" / "daylight.hdr"))
    world.node_tree.links.new(environment.outputs["Color"], world.node_tree.nodes["Background"].inputs["Color"])
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.7
    scene.world = world
    sun_data = bpy.data.lights.new("Daylight sun", "SUN")
    sun_data.energy = 2.0
    sun_data.angle = math.radians(4)
    sun_data.color = (1.0, 0.91, 0.78)
    sun = bpy.data.objects.new("Daylight sun", sun_data)
    scene.collection.objects.link(sun)
    sun.rotation_euler = Vector((0.55, 0.35, -0.76)).to_track_quat("-Z", "Y").to_euler()
    area_data = bpy.data.lights.new("Soft sky fill", "AREA")
    area_data.energy = 350
    area_data.shape = "DISK"
    area_data.size = 12
    area_data.color = (0.72, 0.83, 1.0)
    area = bpy.data.objects.new("Soft sky fill", area_data)
    scene.collection.objects.link(area)
    area.location = (0, -8, 12)
    area.rotation_euler = (Vector((0, 0, 0)) - area.location).to_track_quat("-Z", "Y").to_euler()
    bpy.ops.object.select_all(action="DESELECT")
    for obj in meshes:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.join()
    meshes = [bpy.context.object]
    layer = meshes[0].data.color_attributes.new(name="BakedLight", type="BYTE_COLOR", domain="POINT")
    meshes[0].data.color_attributes.active_color = layer
    bpy.ops.object.select_all(action="DESELECT")
    for obj in meshes:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "map-unbaked.blend"))
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR", "DIRECT", "INDIRECT"},
                        target="VERTEX_COLORS", use_clear=True)
    for obj in meshes:
        for mat in obj.data.materials:
            if not mat:
                continue
            mat.use_nodes = True
            nodes = mat.node_tree.nodes
            links = mat.node_tree.links
            shader = nodes.get("Principled BSDF")
            color = nodes.new("ShaderNodeVertexColor")
            color.layer_name = "BakedLight"
            links.new(color.outputs["Color"], shader.inputs["Base Color"])
            links.new(color.outputs["Color"], shader.inputs["Emission Color"])
            shader.inputs["Emission Strength"].default_value = 1.0
            shader.inputs["Roughness"].default_value = 0.85
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "map-baked.blend"))
    bpy.ops.export_scene.gltf(filepath=str(OUT / "map-baked.glb"), export_format="GLB",
                              use_selection=True, export_animations=False, export_vertex_color="MATERIAL")
    report = {
        "objects": len(meshes),
        "vertices": sum(len(obj.data.vertices) for obj in meshes),
        "triangles": sum(sum(len(poly.vertices) - 2 for poly in obj.data.polygons) for obj in meshes),
        "bakeType": "DIFFUSE",
        "passes": ["COLOR", "DIRECT", "INDIRECT"],
        "target": "VERTEX_COLORS",
        "samples": scene.cycles.samples,
        "maxBounces": scene.cycles.max_bounces,
        "diffuseBounces": scene.cycles.diffuse_bounces,
        "worldStrength": 0.7,
        "sunEnergy": 2.0,
        "outputBytes": (OUT / "map-baked.glb").stat().st_size,
        "excluded": ["TrafficCar_1 through TrafficCar_12", "JokerRig and player"]
    }
    (OUT / "settings.json").write_text(json.dumps(report, indent=2) + "\n")
    print(report, flush=True)


if __name__ == "__main__":
    main()
