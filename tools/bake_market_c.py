#!/usr/bin/env python3
"""Bake Market C with local Cycles only; run Blender with --disable-autoexec / -Y."""

import argparse
import hashlib
import json
import math
import re
import struct
import sys
import time
from collections import defaultdict
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / "build/joker-street/photoreal/shops/market-c"
SOURCE_BLEND = SOURCE_DIR / "market-c.blend"
OUT = SOURCE_DIR / "baked"
TEXTURES = OUT / "textures"
EVIDENCE = OUT / "evidence"
PARTS = {
    "architecture": "01_ARCHITECTURE",
    "furniture": "02_FURNITURE",
    "service": "03_WATER_AND_SERVICE",
    "props": "04_PRODUCE_SIGNAGE_AND_PROPS",
}


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", type=int, default=32)
    parser.add_argument("--texture-size", type=int, default=512)
    parser.add_argument("--large-texture-size", type=int, default=1024)
    parser.add_argument("--reuse-light-evidence", action="store_true")
    args = parser.parse_args(argv)
    if args.samples < 32:
        parser.error("--samples must be at least 32")
    if min(args.texture_size, args.large_texture_size) < 256:
        parser.error("texture sizes must be at least 256")
    return args


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def slug(value):
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")


def zone_for(part, name):
    lower = name.lower()
    if part == "architecture":
        if "floor" in lower or "paver" in lower or "mortar" in lower:
            return "floor"
        if "canopy" in lower or "awning" in lower:
            return "canopy"
        return "shell"
    if part == "furniture":
        if "crate" in lower:
            return "crates"
        if "shelf" in lower or "upright" in lower:
            return "shelves"
        if "water-tank-stand" in lower:
            return "water_stand"
        return "stalls"
    if part == "service":
        if any(word in lower for word in ["balance", "fair-share", "ration", "community-shop"]):
            return "fair_share"
        return "water_service"
    if any(word in lower for word in ["sign", "label", "heading", "card", "board"]):
        return "signage"
    if any(word in lower for word in ["aisle", "entrance-floor"]):
        return "wayfinding"
    if "bulb" in lower:
        return "lighting"
    return "produce_and_stock"


def glb_stats(path):
    raw = path.read_bytes()
    magic, version, total_length = struct.unpack_from("<4sII", raw, 0)
    if magic != b"glTF" or version != 2 or total_length != len(raw):
        raise RuntimeError(f"Invalid GLB: {path}")
    json_length, chunk_type = struct.unpack_from("<II", raw, 12)
    if chunk_type != 0x4E4F534A:
        raise RuntimeError(f"Missing GLB JSON chunk: {path}")
    document = json.loads(raw[20:20 + json_length].decode("utf-8"))
    triangles = 0
    for node in document.get("nodes", []):
        if "mesh" not in node:
            continue
        mesh = document["meshes"][node["mesh"]]
        for primitive in mesh.get("primitives", []):
            if primitive.get("mode", 4) != 4:
                raise RuntimeError(f"Non-triangle primitive in {path}")
            if "indices" in primitive:
                triangles += document["accessors"][primitive["indices"]]["count"] // 3
            else:
                triangles += document["accessors"][primitive["attributes"]["POSITION"]]["count"] // 3
    materials = document.get("materials", [])
    emissive_only = bool(materials) and all(
        "emissiveTexture" in material
        and material.get("emissiveFactor", [1.0, 1.0, 1.0]) == [1.0, 1.0, 1.0]
        and material.get("pbrMetallicRoughness", {}).get("baseColorFactor", [1.0, 1.0, 1.0, 1.0])[:3] == [0.0, 0.0, 0.0]
        for material in materials
    )
    return {
        "triangles": triangles,
        "bytes": len(raw),
        "MiB": round(len(raw) / (1024 * 1024), 4),
        "mesh_nodes": sum("mesh" in node for node in document.get("nodes", [])),
        "materials": len(materials),
        "embedded_images": len(document.get("images", [])),
        "external_image_uris": [image["uri"] for image in document.get("images", []) if "uri" in image],
        "extensions_used": document.get("extensionsUsed", []),
        "all_materials_emissive_only": emissive_only,
    }


def configure_cycles(scene, samples):
    scene.render.engine = "CYCLES"
    preferences = bpy.context.preferences.addons["cycles"].preferences
    preferences.get_devices()
    for device in preferences.devices:
        device.use = device.type == "CPU"
    scene.cycles.device = "CPU"
    device_record = {
        "requested": "CPU",
        "used": "CPU",
        "reason": "deterministic offline fallback after Metal render initialization stalled on this host",
        "available": [{"name": device.name, "type": device.type, "use": device.use} for device in preferences.devices],
    }
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 4
    scene.cycles.transparent_max_bounces = 4
    scene.cycles.volume_bounces = 0
    scene.cycles.seed = 23
    scene.cycles.use_animated_seed = False
    scene.render.use_persistent_data = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 25
    scene.render.image_settings.quality = 92
    scene.render.bake.target = "IMAGE_TEXTURES"
    scene.render.bake.use_selected_to_active = False
    scene.render.bake.use_clear = True
    scene.render.bake.margin = 12
    scene.render.bake.use_pass_color = True
    scene.render.bake.use_pass_direct = True
    scene.render.bake.use_pass_indirect = True
    scene.render.bake.use_pass_emit = False
    scene.render.bake.use_pass_glossy = False
    scene.render.bake.use_pass_transmission = False
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 0.0
    return device_record


def configure_lighting(scene):
    world = scene.world or bpy.data.worlds.new("Market C overcast bake world")
    scene.world = world
    world.use_nodes = True
    nodes = world.node_tree.nodes
    nodes.clear()
    background = nodes.new("ShaderNodeBackground")
    background.name = "Warm overcast environment"
    background.inputs["Color"].default_value = (1.0, 0.90, 0.78, 1.0)
    background.inputs["Strength"].default_value = 0.85
    output = nodes.new("ShaderNodeOutputWorld")
    world.node_tree.links.new(background.outputs["Background"], output.inputs["Surface"])
    adjustments = {
        "Large-front-daylight": (1050.0, (1.0, 0.94, 0.86), 8.0),
        "Warm-overhead-sky": (900.0, (1.0, 0.90, 0.78), 8.0),
        "Water-station-fill": (100.0, (1.0, 0.95, 0.88), 3.0),
        "Shop-interior-fill": (70.0, (1.0, 0.84, 0.66), 2.0),
    }
    lights = []
    for obj in scene.objects:
        if obj.type != "LIGHT":
            continue
        obj.hide_render = False
        if obj.name in adjustments:
            energy, color, size = adjustments[obj.name]
            obj.data.energy = energy
            obj.data.color = color
            obj.data.size = size
        record = {
            "name": obj.name,
            "type": obj.data.type,
            "energy_watts": obj.data.energy,
            "color_linear_rgb": list(obj.data.color),
            "location_m": list(obj.location),
        }
        if obj.data.type == "AREA":
            record["size_m"] = obj.data.size
            record["shape"] = obj.data.shape
        if obj.data.type == "POINT":
            record["shadow_soft_size_m"] = obj.data.shadow_soft_size
        lights.append(record)
    return {
        "model": "uniform warm overcast environment plus large soft fill lights; no sun",
        "world_background_color_linear_rgb": [1.0, 0.90, 0.78],
        "world_strength": 0.85,
        "lights": lights,
    }


def render_light_evidence(scene, samples):
    camera = bpy.data.objects.get("Camera-open-market-overview")
    if not camera:
        raise RuntimeError("Overview camera is missing")
    scene.camera = camera
    scene.render.resolution_x = 720
    scene.render.resolution_y = 540
    scene.render.resolution_percentage = 100
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    original = (scene.cycles.max_bounces, scene.cycles.diffuse_bounces, scene.cycles.glossy_bounces,
                scene.cycles.transmission_bounces, scene.cycles.transparent_max_bounces)
    scene.cycles.max_bounces = 1
    scene.cycles.diffuse_bounces = 0
    scene.cycles.glossy_bounces = 0
    scene.cycles.transmission_bounces = 0
    scene.cycles.transparent_max_bounces = 0
    scene.render.filepath = str(EVIDENCE / "direct-only.png")
    bpy.ops.render.render(write_still=True)
    (scene.cycles.max_bounces, scene.cycles.diffuse_bounces, scene.cycles.glossy_bounces,
     scene.cycles.transmission_bounces, scene.cycles.transparent_max_bounces) = original
    scene.render.filepath = str(EVIDENCE / "with-indirect.png")
    bpy.ops.render.render(write_still=True)
    scene.cycles.use_denoising = False
    stats = compare_render_images(EVIDENCE / "direct-only.png", EVIDENCE / "with-indirect.png")
    combine_images(
        [EVIDENCE / "direct-only.png", EVIDENCE / "with-indirect.png"],
        OUT / "indirect-evidence.png",
    )
    return {
        "method": "same original shader scene, camera, lights, sample count and seed; only bounce limits differ",
        "left": "evidence/direct-only.png: max_bounces=1, diffuse_bounces=0, glossy/transmission=0",
        "right": "evidence/with-indirect.png: max_bounces=6, diffuse_bounces=3, glossy_bounces=2, transmission_bounces=4",
        "samples": samples,
        "resolution": [720, 540],
        "comparison": stats,
    }


def reuse_light_evidence(samples):
    direct = EVIDENCE / "direct-only.png"
    indirect = EVIDENCE / "with-indirect.png"
    if not direct.exists() or not indirect.exists():
        raise FileNotFoundError("Cannot reuse missing light evidence")
    combine_images([direct, indirect], OUT / "indirect-evidence.png")
    return {
        "method": "reused verified renders from the same original shader scene, camera, lights, sample count and seed; only bounce limits differ",
        "left": "evidence/direct-only.png: max_bounces=1, diffuse_bounces=0, glossy/transmission=0",
        "right": "evidence/with-indirect.png: max_bounces=6, diffuse_bounces=3, glossy_bounces=2, transmission_bounces=4",
        "samples": samples,
        "resolution": [720, 540],
        "comparison": compare_render_images(direct, indirect),
    }


def read_image_array(path):
    image = bpy.data.images.load(str(path), check_existing=False)
    width, height = image.size
    pixels = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    array = pixels.reshape((height, width, 4)).copy()
    bpy.data.images.remove(image)
    return array


def compare_render_images(direct_path, indirect_path):
    direct = read_image_array(direct_path)[:, :, :3]
    indirect = read_image_array(indirect_path)[:, :, :3]
    difference = np.abs(indirect - direct)
    luminance_weights = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    direct_luma = np.sum(direct * luminance_weights, axis=2)
    indirect_luma = np.sum(indirect * luminance_weights, axis=2)
    changed = np.max(difference, axis=2) > (2.0 / 255.0)
    return {
        "mean_absolute_rgb_difference": float(np.mean(difference)),
        "mean_luminance_direct_only": float(np.mean(direct_luma)),
        "mean_luminance_with_indirect": float(np.mean(indirect_luma)),
        "mean_luminance_increase": float(np.mean(indirect_luma - direct_luma)),
        "pixels_changed_over_2_of_255_fraction": float(np.mean(changed)),
        "nonzero_indirect_verified": bool(np.mean(indirect_luma - direct_luma) > 0.0 and np.any(changed)),
    }


def combine_images(paths, destination):
    arrays = [read_image_array(path) for path in paths]
    if len({array.shape for array in arrays}) != 1:
        raise RuntimeError("Evidence images have different dimensions")
    combined = np.concatenate(arrays, axis=1)
    height, width = combined.shape[:2]
    image = bpy.data.images.new(destination.stem, width=width, height=height, alpha=True)
    image.colorspace_settings.name = "sRGB"
    image.pixels.foreach_set(combined.ravel())
    image.filepath_raw = str(destination)
    image.file_format = "PNG"
    image.save()
    bpy.data.images.remove(image)


def evaluated_copy(obj, collection, depsgraph):
    evaluated = obj.evaluated_get(depsgraph)
    mesh = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True, depsgraph=depsgraph)
    duplicate = bpy.data.objects.new(obj.name + "__bake_source", mesh)
    duplicate.matrix_world = obj.matrix_world.copy()
    collection.objects.link(duplicate)
    return duplicate


def make_partitions(scene, args):
    bake_collection = bpy.data.collections.new("MARKET_C_BAKED_PARTITIONS")
    scene.collection.children.link(bake_collection)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    groups = defaultdict(list)
    source_objects = []
    for part, collection_name in PARTS.items():
        collection = bpy.data.collections.get(collection_name)
        if not collection:
            raise RuntimeError(f"Missing collection {collection_name}")
        for obj in collection.objects:
            if obj.type != "MESH" or obj.hide_render:
                continue
            if len(obj.data.materials) != 1 or not obj.data.materials[0]:
                raise RuntimeError(f"Expected one source material on {obj.name}")
            source_material = obj.data.materials[0]
            zone = zone_for(part, obj.name)
            key = (part, zone, source_material.name)
            duplicate = evaluated_copy(obj, bake_collection, depsgraph)
            groups[key].append((obj, duplicate))
            source_objects.append(obj)
    for obj in source_objects:
        obj.hide_render = True
    presentation = bpy.data.objects.get("Presentation-ground-not-exported")
    if presentation:
        presentation.hide_render = True
    partitions = []
    for (part, zone, material_name), entries in sorted(groups.items()):
        bpy.ops.object.select_all(action="DESELECT")
        for _, duplicate in entries:
            duplicate.select_set(True)
        active = entries[0][1]
        bpy.context.view_layer.objects.active = active
        bpy.ops.object.join()
        joined = bpy.context.object
        partition_name = f"{part}__{zone}__{slug(material_name)}"
        joined.name = partition_name
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        while joined.data.uv_layers:
            joined.data.uv_layers.remove(joined.data.uv_layers[0])
        uv = joined.data.uv_layers.new(name="BakedUV")
        uv.active_render = True
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(
            angle_limit=math.radians(66.0),
            island_margin=0.012,
            area_weight=0.0,
            correct_aspect=True,
            scale_to_bounds=True,
        )
        bpy.ops.object.mode_set(mode="OBJECT")
        joined.data.uv_layers.active_index = 0
        joined.data.uv_layers[0].active = True
        joined.data.uv_layers[0].active_render = True
        if joined.data.uv_layers.active_index != 0 or not joined.data.uv_layers[0].active_render:
            raise RuntimeError(f"Active BakedUV was not retained on {partition_name}")
        joined.data.update()
        joined.data.calc_loop_triangles()
        large = len(entries) >= 40 or len(joined.data.loop_triangles) >= 3000
        texture_size = args.large_texture_size if large else args.texture_size
        partition = {
            "name": partition_name,
            "part": part,
            "zone": zone,
            "source_material": material_name,
            "source_objects": [source.name for source, _ in entries],
            "object": joined,
            "texture_size": texture_size,
            "triangles": len(joined.data.loop_triangles),
        }
        partitions.append(partition)
        print(f"UV_PREPARED {partition_name}: {len(entries)} objects, {partition['triangles']} triangles, {texture_size}", flush=True)
    return partitions


def new_bake_image(partition, path):
    size = partition["texture_size"]
    image = bpy.data.images.new(partition["name"] + "__DIFFUSE_COLOR_DIRECT_INDIRECT", width=size, height=size, alpha=False)
    image.colorspace_settings.name = "sRGB"
    image.filepath_raw = str(path)
    image.file_format = "JPEG"
    return image


def active_target_node(material, image):
    node = material.node_tree.nodes.get("MARKET_C_BAKE_TARGET")
    if not node:
        node = material.node_tree.nodes.new("ShaderNodeTexImage")
        node.name = "MARKET_C_BAKE_TARGET"
    node.image = image
    material.node_tree.nodes.active = node
    node.select = True
    return node


def bake_partition(scene, partition, image):
    obj = partition["object"]
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    material = obj.data.materials[0]
    target = active_target_node(material, image)
    obj.data.uv_layers.active_index = 0
    obj.data.uv_layers[0].active = True
    obj.data.uv_layers[0].active_render = True
    if obj.data.uv_layers.active_index != 0 or not obj.data.uv_layers[0].active_render:
        raise RuntimeError(f"Active BakedUV missing immediately before bake: {partition['name']}")
    result = bpy.ops.object.bake(type="DIFFUSE")
    if "FINISHED" not in result:
        raise RuntimeError(f"Bake failed for {partition['name']}: {result}")
    image.save()
    return target


def image_statistics(image):
    width, height = image.size
    pixels = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    rgb = pixels.reshape((height, width, 4))[:, :, :3]
    return {
        "minimum_rgb": [float(value) for value in np.min(rgb, axis=(0, 1))],
        "maximum_rgb": [float(value) for value in np.max(rgb, axis=(0, 1))],
        "mean_rgb": [float(value) for value in np.mean(rgb, axis=(0, 1))],
        "nonfinite_values": int(np.count_nonzero(~np.isfinite(rgb))),
        "all_black": bool(np.max(rgb) <= 0.0),
        "near_black_pixel_fraction": float(np.mean(np.max(rgb, axis=2) < 0.005)),
    }


def bake_all(scene, partitions):
    texture_evidence = None
    evidence_partition = next(
        (partition for partition in partitions if partition["part"] == "furniture" and partition["zone"] == "crates"),
        partitions[0],
    )
    for index, partition in enumerate(partitions, 1):
        relative = Path("textures") / f"{partition['name']}.jpg"
        image = new_bake_image(partition, OUT / relative)
        print(f"BAKE_START {index}/{len(partitions)} {partition['name']}", flush=True)
        started = time.monotonic()
        target = bake_partition(scene, partition, image)
        partition["bake_seconds"] = round(time.monotonic() - started, 3)
        partition["texture"] = str(relative)
        partition["image"] = image
        partition["image_stats"] = image_statistics(image)
        if partition["image_stats"]["all_black"] or partition["image_stats"]["nonfinite_values"]:
            raise RuntimeError(f"Invalid baked texture: {partition['name']}")
        print(f"BAKE_DONE {partition['name']} {partition['bake_seconds']}s", flush=True)
        if partition is evidence_partition:
            full_pixels = np.empty(partition["texture_size"] * partition["texture_size"] * 4, dtype=np.float32)
            image.pixels.foreach_get(full_pixels)
            direct_path = EVIDENCE / f"{partition['name']}-direct-only.jpg"
            direct_image = new_bake_image(partition, direct_path)
            target.image = direct_image
            scene.render.bake.use_pass_indirect = False
            bake_partition(scene, partition, direct_image)
            direct_pixels = np.empty_like(full_pixels)
            direct_image.pixels.foreach_get(direct_pixels)
            scene.render.bake.use_pass_indirect = True
            target.image = image
            full_rgb = full_pixels.reshape((-1, 4))[:, :3]
            direct_rgb = direct_pixels.reshape((-1, 4))[:, :3]
            active = np.maximum(np.max(full_rgb, axis=1), np.max(direct_rgb, axis=1)) > 0.01
            delta = np.abs(full_rgb[active] - direct_rgb[active])
            signed = full_rgb[active] - direct_rgb[active]
            texture_evidence = {
                "partition": partition["name"],
                "full_texture": partition["texture"],
                "direct_only_texture": str(direct_path.relative_to(OUT)),
                "passes_compared": "DIFFUSE COLOR+DIRECT+INDIRECT versus DIFFUSE COLOR+DIRECT",
                "active_texels_compared": int(np.count_nonzero(active)),
                "mean_absolute_linear_rgb_difference": float(np.mean(delta)),
                "mean_signed_linear_rgb_indirect_contribution": [float(value) for value in np.mean(signed, axis=0)],
                "texels_changed_over_0_005_fraction": float(np.mean(np.max(delta, axis=1) > 0.005)),
                "nonzero_indirect_verified": bool(np.mean(signed) > 0.0 and np.max(delta) > 0.005),
            }
            bpy.data.images.remove(direct_image)
        target.image = image
    return texture_evidence


def baked_material(partition):
    source = partition["object"].data.materials[0]
    material = bpy.data.materials.new(partition["name"] + "__BAKED_UNLIT")
    material.use_nodes = True
    material.diffuse_color = source.diffuse_color
    nodes = material.node_tree.nodes
    nodes.clear()
    texture = nodes.new("ShaderNodeTexImage")
    texture.image = partition["image"]
    texture.interpolation = "Linear"
    texture.extension = "EXTEND"
    emission = nodes.new("ShaderNodeEmission")
    emission.inputs["Strength"].default_value = 1.0
    output = nodes.new("ShaderNodeOutputMaterial")
    material.node_tree.links.new(texture.outputs["Color"], emission.inputs["Color"])
    material.node_tree.links.new(emission.outputs["Emission"], output.inputs["Surface"])
    partition["object"].data.materials.clear()
    partition["object"].data.materials.append(material)
    for polygon in partition["object"].data.polygons:
        polygon.material_index = 0
    partition["object"]["bake_pass"] = "DIFFUSE: COLOR+DIRECT+INDIRECT"
    partition["object"]["bake_samples"] = bpy.context.scene.cycles.samples
    partition["object"]["source_objects_json"] = json.dumps(partition["source_objects"], ensure_ascii=False)
    partition["object"]["uv_map"] = "BakedUV"


def export_parts(partitions, source_glb):
    results = {}
    for part in PARTS:
        objects = [partition["object"] for partition in partitions if partition["part"] == part]
        bpy.ops.object.select_all(action="DESELECT")
        for obj in objects:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = objects[0]
        path = OUT / f"{part}.glb"
        bpy.ops.export_scene.gltf(
            filepath=str(path),
            export_format="GLB",
            use_selection=True,
            export_apply=True,
            export_extras=True,
            export_yup=True,
            export_cameras=False,
            export_lights=False,
            export_materials="EXPORT",
            export_image_format="AUTO",
            export_jpeg_quality=92,
        )
        stats = glb_stats(path)
        stats.update({
            "path": path.name,
            "sha256": sha256(path),
            "source_glb_triangles": source_glb[part]["triangles"],
            "triangle_delta_from_source": stats["triangles"] - source_glb[part]["triangles"],
            "triangle_budget_30000_pass": stats["triangles"] <= 30000,
            "byte_budget_10MiB_pass": stats["bytes"] <= 10 * 1024 * 1024,
            "emissive_only_baked_materials": stats["all_materials_emissive_only"],
        })
        results[part] = stats
        print(f"EXPORTED {part}: {stats['triangles']} triangles, {stats['MiB']} MiB", flush=True)
    return results


def render_baked_previews(scene, samples):
    for obj in scene.objects:
        if obj.type == "LIGHT":
            obj.hide_render = True
    background = scene.world.node_tree.nodes.get("Warm overcast environment")
    background.inputs["Color"].default_value = (0.12, 0.14, 0.16, 1.0)
    background.inputs["Strength"].default_value = 0.35
    scene.cycles.max_bounces = 1
    scene.cycles.diffuse_bounces = 0
    scene.cycles.glossy_bounces = 0
    scene.cycles.transmission_bounces = 0
    scene.cycles.samples = max(32, samples)
    scene.cycles.use_denoising = True
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.camera = bpy.data.objects["Camera-open-market-overview"]
    scene.render.resolution_x = 1400
    scene.render.resolution_y = 1050
    scene.render.filepath = str(OUT / "preview.png")
    bpy.ops.render.render(write_still=True)
    scene.camera = bpy.data.objects["Camera-rescue-water-detail"]
    scene.render.resolution_x = 1200
    scene.render.resolution_y = 1000
    scene.render.filepath = str(OUT / "preview-detail.png")
    bpy.ops.render.render(write_still=True)


def main():
    args = parse_args()
    started = time.monotonic()
    if not SOURCE_BLEND.exists():
        raise FileNotFoundError(SOURCE_BLEND)
    OUT.mkdir(parents=True, exist_ok=True)
    TEXTURES.mkdir(parents=True, exist_ok=True)
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    protected = [SOURCE_BLEND, SOURCE_DIR / "glb/collision.glb"]
    protected_hashes_before = {str(path.relative_to(SOURCE_DIR)): sha256(path) for path in protected}
    source_glb = {part: glb_stats(SOURCE_DIR / f"glb/{part}.glb") for part in PARTS}
    if Path(bpy.data.filepath).resolve() != SOURCE_BLEND.resolve():
        raise RuntimeError(f"Open the source blend before running: {SOURCE_BLEND}")
    bpy.context.preferences.filepaths.save_version = 0
    scene = bpy.context.scene
    device = configure_cycles(scene, args.samples)
    lighting = configure_lighting(scene)
    for obj in scene.objects:
        if any(collection.name == "05_COLLISION_PROXIES" for collection in obj.users_collection):
            obj.hide_render = True
    presentation = bpy.data.objects.get("Presentation-ground-not-exported")
    if presentation:
        presentation.hide_render = True
    render_evidence = reuse_light_evidence(args.samples) if args.reuse_light_evidence else render_light_evidence(scene, args.samples)
    partitions = make_partitions(scene, args)
    texture_evidence = bake_all(scene, partitions)
    for partition in partitions:
        baked_material(partition)
    exports = export_parts(partitions, source_glb)
    render_baked_previews(scene, args.samples)
    protected_hashes_after = {str(path.relative_to(SOURCE_DIR)): sha256(path) for path in protected}
    if protected_hashes_before != protected_hashes_after:
        raise RuntimeError("A protected source file changed")
    mapping = []
    for partition in partitions:
        uv_coordinates = np.empty(len(partition["object"].data.loops) * 2, dtype=np.float32)
        partition["object"].data.uv_layers["BakedUV"].data.foreach_get("uv", uv_coordinates)
        uv_coordinates = uv_coordinates.reshape((-1, 2))
        mapping.append({
            "partition": partition["name"],
            "part": partition["part"],
            "semantic_zone": partition["zone"],
            "source_material": partition["source_material"],
            "source_object_count": len(partition["source_objects"]),
            "source_objects": partition["source_objects"],
            "triangles": partition["triangles"],
            "uv": {
                "name": "BakedUV",
                "method": "Blender Smart UV Project on joined evaluated geometry",
                "angle_limit_degrees": 66.0,
                "island_margin_fraction": 0.012,
                "scale_to_bounds": True,
                "bounds": [float(np.min(uv_coordinates, axis=0)[0]), float(np.min(uv_coordinates, axis=0)[1]),
                           float(np.max(uv_coordinates, axis=0)[0]), float(np.max(uv_coordinates, axis=0)[1])],
                "all_finite": bool(np.all(np.isfinite(uv_coordinates))),
            },
            "texture": partition["texture"],
            "texture_resolution": [partition["texture_size"], partition["texture_size"]],
            "texture_format": "JPEG quality 92, sRGB",
            "bake_seconds": partition["bake_seconds"],
            "image_statistics": partition["image_stats"],
        })
    all_exports_pass = all(
        item["triangle_budget_30000_pass"] and item["byte_budget_10MiB_pass"]
        and item["triangle_delta_from_source"] == 0 and not item["external_image_uris"]
        and item["emissive_only_baked_materials"]
        for item in exports.values()
    )
    report = {
        "asset": "market-c",
        "method": "offline local Blender Cycles baking; no editor, MCP, CDP, internal service, generation service, or Starlight usage",
        "source": {
            "blend": "../market-c.blend",
            "blend_sha256": protected_hashes_before["market-c.blend"],
            "glb": {part: {"path": f"../glb/{part}.glb", **stats} for part, stats in source_glb.items()},
            "unbaked_master_preserved": True,
        },
        "blender_version": bpy.app.version_string,
        "device": device,
        "bake": {
            "engine": scene.render.engine,
            "operator": "bpy.ops.object.bake(type='DIFFUSE')",
            "actual_pass": "DIFFUSE COLOR+DIRECT+INDIRECT",
            "use_pass_color": True,
            "use_pass_direct": True,
            "use_pass_indirect": True,
            "use_pass_emit": False,
            "use_pass_glossy": False,
            "use_pass_transmission": False,
            "samples_per_texel_max": args.samples,
            "adaptive_sampling": False,
            "bake_denoising": False,
            "max_bounces": 6,
            "diffuse_bounces": 3,
            "glossy_bounces": 2,
            "transmission_bounces": 4,
            "transparent_max_bounces": 4,
            "margin_pixels": scene.render.bake.margin,
            "selected_to_active": False,
            "target": scene.render.bake.target,
            "uv_map": "BakedUV; non-overlapping repack per collection/material/semantic-zone partition",
            "minimum_texture_resolution": [min(p["texture_size"] for p in partitions)] * 2,
            "partition_count": len(partitions),
            "source_visible_mesh_objects": sum(len(p["source_objects"]) for p in partitions),
        },
        "lighting": lighting,
        "exports": exports,
        "collision_interface": {
            "status": "unchanged and not re-exported",
            "path": "../glb/collision.glb",
            "sha256_before": protected_hashes_before["glb/collision.glb"],
            "sha256_after": protected_hashes_after["glb/collision.glb"],
            "convention": "COL_ prefix; collision_role=walkable/solid; separate from four render GLBs",
        },
        "indirect_light_evidence": {
            "scene_render_comparison": render_evidence,
            "texture_bake_comparison": texture_evidence,
            "contact_sheet": "indirect-evidence.png",
        },
        "previews": {
            "overview": "preview.png",
            "water_station_detail": "preview-detail.png",
            "method": "Cycles renders of exported baked emissive-only materials, no scene lights; overview 1400x1050, detail 1200x1000",
            "visual_inspection": "PENDING external ReadMediaFile inspection",
        },
        "output_mapping": mapping,
        "budgets": {
            "triangles_per_glb_max": 30000,
            "bytes_per_glb_max": 10 * 1024 * 1024,
            "all_passed": all_exports_pass,
        },
        "limitations": [
            "Only diffuse color, direct and indirect illumination are baked; glossy/specular, transmission, emission and normal/roughness maps are not baked.",
            "GLBs use standard glTF emissiveTexture with black baseColorFactor so baked illumination is not lit a second time; relit PBR variants would need separate albedo and light maps.",
            "32 samples per texel and JPEG quality 92 can retain subtle noise or compression; 512/1024 atlases are not suitable for extreme close-up texel-density requirements.",
            "UVs are repacked per joined partition and do not preserve the original per-object UV layouts or object granularity.",
            "The canvas remains static geometry; no cloth, water, interaction, navigation, controller or official runtime validation is performed.",
            "Collision remains the original separate ../glb/collision.glb interface and is not embedded in the render GLBs.",
        ],
        "elapsed_seconds_before_external_visual_review": round(time.monotonic() - started, 3),
    }
    (OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"MARKET_C_BAKE_COMPLETE {OUT} elapsed={report['elapsed_seconds_before_external_visual_review']}s", flush=True)


if __name__ == "__main__":
    main()
