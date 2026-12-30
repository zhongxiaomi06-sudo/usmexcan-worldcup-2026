from pathlib import Path
import json
import math

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "build" / "joker-street" / "war-zone" / "war-zone.glb"
OUT = ROOT / "build" / "joker-street" / "war-zone" / "baked"
OUT.mkdir(parents=True, exist_ok=True)


def main():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    bpy.ops.import_scene.gltf(filepath=str(SOURCE))
    dynamic = [obj for obj in bpy.context.scene.objects if obj.type == "MESH" and
               any(word in obj.name.lower() for word in ("fire", "flame", "smoke", "ember", "beacon", "portal"))]
    static = [obj for obj in bpy.context.scene.objects if obj.type == "MESH" and obj not in dynamic]
    receiver_count = len(static)
    material_copies = {}
    for obj in static:
        for slot in obj.material_slots:
            source = slot.material
            if source is not None:
                if source not in material_copies:
                    material_copies[source] = source.copy()
                slot.material = material_copies[source]
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 24
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 2
    scene.cycles.use_denoising = False
    world = bpy.data.worlds.new("War district overcast daylight")
    world.use_nodes = True
    environment = world.node_tree.nodes.new("ShaderNodeTexEnvironment")
    environment.image = bpy.data.images.load(str(ROOT / "build" / "joker-street" / "assets" / "daylight.hdr"))
    world.node_tree.links.new(environment.outputs["Color"], world.node_tree.nodes["Background"].inputs["Color"])
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.35
    scene.world = world
    sun_data = bpy.data.lights.new("Muted daylight", "SUN")
    sun_data.energy = 1.2
    sun_data.angle = math.radians(5)
    sun_data.color = (0.82, 0.88, 1.0)
    sun = bpy.data.objects.new("Muted daylight", sun_data)
    scene.collection.objects.link(sun)
    sun.rotation_euler = Vector((0.35, 0.25, -0.90)).to_track_quat("-Z", "Y").to_euler()
    area_data = bpy.data.lights.new("Cool sky fill", "AREA")
    area_data.energy = 220
    area_data.shape = "DISK"
    area_data.size = 10
    area_data.color = (0.65, 0.76, 1.0)
    area = bpy.data.objects.new("Cool sky fill", area_data)
    scene.collection.objects.link(area)
    area.location = (0, -8, 10)
    area.rotation_euler = (Vector((0, 0, 0)) - area.location).to_track_quat("-Z", "Y").to_euler()
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "war-zone-unbaked.blend"))
    if any(len(obj.data.materials) != 1 for obj in static):
        raise RuntimeError("Static receivers must be split into single-material meshes")
    material_groups = {}
    for obj in static:
        material_groups.setdefault(obj.data.materials[0], []).append(obj)
    static = []
    for index, (mat, objects) in enumerate(material_groups.items()):
        bpy.ops.object.select_all(action="DESELECT")
        for obj in objects:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = objects[0]
        bpy.ops.object.join()
        obj = bpy.context.object
        obj.name = f"Baked static | {mat.name}"
        static.append(obj)
        layer = obj.data.color_attributes.new(name="BakedLight", type="BYTE_COLOR", domain="POINT")
        obj.data.color_attributes.active_color = layer
        bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR", "DIRECT", "INDIRECT"},
                            target="VERTEX_COLORS", use_clear=True)
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        shader = nodes.get("Principled BSDF")
        color = nodes.new("ShaderNodeVertexColor")
        color.layer_name = "BakedLight"
        links.new(color.outputs["Color"], shader.inputs["Base Color"])
        shader.inputs["Emission Strength"].default_value = 0.0
        shader.inputs["Roughness"].default_value = 0.85
        print(f"Baked {index + 1}/{len(material_groups)} material batches", flush=True)
    for mat in bpy.data.materials:
        if any(word in mat.name.lower() for word in ("fire", "flame", "ember")):
            shader = mat.node_tree.nodes.get("Principled BSDF")
            if shader:
                shader.inputs["Emission Color"].default_value = (1.0, 0.24, 0.025, 1)
                shader.inputs["Emission Strength"].default_value = 1.5
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "war-zone-baked.blend"))
    bpy.ops.object.select_all(action="DESELECT")
    for obj in bpy.context.scene.objects:
        if obj.type == "MESH":
            obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(OUT / "war-zone-baked.glb"), export_format="GLB",
                              use_selection=True, export_animations=False, export_vertex_color="MATERIAL")
    report = {
        "staticReceivers": receiver_count,
        "staticMaterialsCopied": len(material_copies),
        "singleMaterialBakeBatches": len(material_groups),
        "display": "BaseColor with source normal and roughness maps",
        "dynamicObjectsPreserved": len(dynamic),
        "vertices": sum(len(obj.data.vertices) for obj in static),
        "triangles": sum(sum(len(poly.vertices) - 2 for poly in obj.data.polygons) for obj in static),
        "bakeType": "DIFFUSE",
        "passes": ["COLOR", "DIRECT", "INDIRECT"],
        "target": "VERTEX_COLORS",
        "samples": 24,
        "maxBounces": 4,
        "diffuseBounces": 4,
        "worldStrength": 0.35,
        "sunEnergy": 1.2,
        "outputBytes": (OUT / "war-zone-baked.glb").stat().st_size,
        "excluded": dynamic and [obj.name for obj in dynamic] or []
    }
    (OUT / "settings.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(report, flush=True)


if __name__ == "__main__":
    main()
