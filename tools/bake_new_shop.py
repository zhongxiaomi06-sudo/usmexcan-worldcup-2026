#!/usr/bin/env python3
import argparse
import hashlib
import importlib.util
import json
import shutil
import sys
from pathlib import Path

import bpy
from mathutils import Matrix

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("cafe_bake", ROOT / "tools/bake_cafe_b.py")
helpers = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(helpers)
CONFIG = {
    "bookstore-e": {
        "collections": {"architecture": "01_ARCHITECTURE", "furniture": "02_FURNITURE_AND_READING", "service": "03_SERVICE_AND_CHECKOUT", "props": "04_BOOKS_AND_COMMUNITY_PROPS"},
        "glass": "Clear storefront and cabinet glass",
        "detail": "Camera-reading-corner-detail",
    },
    "pharmacy-f": {
        "collections": {"architecture": "01_ARCHITECTURE", "furniture": "02_FURNITURE", "service": "03_SERVICE", "props": "04_PROPS_AND_LIGHT_FIXTURES"},
        "glass": "Clear pharmacy glazing",
        "detail": "Camera-waiting-and-water-detail",
        "collision": "05_COLLISION",
    },
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--shop", choices=sorted(CONFIG), required=True)
    args = parser.parse_args(argv)
    config = CONFIG[args.shop]
    source = ROOT / "build/joker-street/photoreal/shops" / args.shop
    output = source / "baked"
    output.mkdir(parents=True, exist_ok=True)
    helpers.OUT = output
    helpers.TEX = output / "textures"
    helpers.TEX.mkdir(exist_ok=True)
    master = source / f"{args.shop}.blend"
    source_hash = digest(master)
    bpy.ops.wm.open_mainfile(filepath=str(master))
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    preferences = bpy.context.preferences.addons["cycles"].preferences
    preferences.compute_device_type = "METAL"
    preferences.get_devices()
    for device in preferences.devices:
        device.use = device.type == "METAL"
    scene.cycles.device = "GPU"
    scene.cycles.samples = 32
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = True
    scene.cycles.denoising_use_gpu = False
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 4
    scene.cycles.transparent_max_bounces = 8
    scene.cycles.seed = 20261118
    scene.cycles.use_animated_seed = False
    scene.render.use_persistent_data = True
    scene.render.bake.target = "IMAGE_TEXTURES"
    scene.render.bake.use_selected_to_active = False
    scene.render.bake.use_cage = False
    scene.render.bake.use_clear = True
    scene.render.bake.margin = 0
    scene.render.bake.margin_type = "EXTEND"
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.85
    for obj in bpy.data.collections[config.get("collision", "05_COLLISION_PROXIES")].objects:
        obj.hide_render = True
    records = []
    for part, collection_name in config["collections"].items():
        objects = [obj for obj in bpy.data.collections[collection_name].objects if obj.type == "MESH"]
        source_triangles = helpers.glb_statistics(source / "glb" / f"{part}.glb")[0]
        glass = [obj for obj in objects if any(slot and slot.name == config["glass"] for slot in obj.data.materials)]
        opaque = [obj for obj in objects if obj not in glass]
        depsgraph = bpy.context.evaluated_depsgraph_get()
        for obj in opaque:
            evaluated = obj.evaluated_get(depsgraph)
            mesh = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True, depsgraph=depsgraph)
            obj.modifiers.clear()
            obj.data = mesh
            helpers.preserve_generated_coordinates(obj)
        helpers.select_only(opaque)
        bpy.context.view_layer.objects.active = opaque[0]
        bpy.ops.object.join()
        receiver = bpy.context.object
        receiver.name = f"BAKE_{args.shop}_{part}"
        resolution = 2048 if part == "props" else 1024
        uv = helpers.make_atlas(part, [receiver], resolution)
        full = helpers.new_image(f"{part}-diffuse-color", resolution)
        full_flags = helpers.bake_diffuse([receiver], full, color=True, direct=True, indirect=True)
        full_stats = helpers.image_statistics(full)
        helpers.validate_full_image(full, full_stats)
        indirect = helpers.new_image(f"{part}-indirect-only", 512)
        indirect_flags = helpers.bake_diffuse([receiver], indirect, color=False, direct=False, indirect=True)
        indirect_stats = helpers.image_statistics(indirect)
        helpers.validate_indirect_image(indirect, indirect_stats)
        receiver.data.materials.clear()
        receiver.data.materials.append(helpers.make_unlit_material(part, full))
        for polygon in receiver.data.polygons:
            polygon.material_index = 0
        bpy.context.view_layer.update()
        for obj in [receiver] + glass:
            obj.data.transform(obj.matrix_world)
            obj.matrix_world = Matrix.Identity(4)
        bpy.context.view_layer.update()
        helpers.select_only([receiver] + glass)
        path = output / f"{part}.glb"
        bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True, export_yup=True, export_apply=True, export_materials="EXPORT", export_texcoords=True, export_normals=True, export_cameras=False, export_lights=False)
        triangles, byte_count, document = helpers.glb_statistics(path)
        if triangles != source_triangles:
            raise RuntimeError(f"Geometry changed for {part}: {source_triangles} -> {triangles}")
        if byte_count > 10 * 1024 * 1024:
            raise RuntimeError(f"Byte budget exceeded for {part}: {byte_count}")
        records.append({"part": part, "triangles": triangles, "sourceTriangles": source_triangles, "bytes": byte_count, "meshNodes": sum("mesh" in node for node in document.get("nodes", [])), "glassObjectsPreserved": [obj.name for obj in glass], "uv": uv, "full": {"flags": full_flags, "statistics": full_stats}, "indirect": {"flags": indirect_flags, "statistics": indirect_stats}})
        print(f"BAKED_SHOP_PART {args.shop} {part} {triangles} triangles", flush=True)
    shutil.copyfile(source / "glb/collision.glb", output / "collision.glb")
    scene.cycles.samples = 16
    scene.render.resolution_x = 1200
    scene.render.resolution_y = 900
    scene.render.resolution_percentage = 100
    for camera_name, filename in [("Camera-main-interior", "preview.png"), (config["detail"], "preview-detail.png")]:
        scene.camera = bpy.data.objects[camera_name]
        scene.render.filepath = str(output / filename)
        bpy.ops.render.render(write_still=True)
    if digest(master) != source_hash:
        raise RuntimeError("Unbaked source changed")
    report = {"shop": args.shop, "source": "creative_supplement", "engine": "Cycles Metal GPU", "samples": 32, "unbakedSourceUnchanged": True, "collisionByteIdentical": digest(source / "glb/collision.glb") == digest(output / "collision.glb"), "receivers": records, "visualInspection": "PENDING"}
    (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
