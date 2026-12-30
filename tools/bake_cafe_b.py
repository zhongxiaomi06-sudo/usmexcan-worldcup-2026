#!/usr/bin/env python3

import argparse
import hashlib
import json
import math
import shutil
import struct
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / "build" / "joker-street" / "photoreal" / "shops" / "cafe-b"
SOURCE_BLEND = SOURCE_DIR / "cafe-b.blend"
OUT = SOURCE_DIR / "baked"
TEX = OUT / "textures"
ASSET_COLLECTIONS = {
    "architecture": "01_ARCHITECTURE",
    "furniture": "02_FURNITURE",
    "service": "03_SERVICE",
    "props": "04_PROPS_AND_LIGHT_FIXTURES",
}
TRIANGLE_BUDGET = 30000
BYTE_BUDGET = 10 * 1024 * 1024


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Offline Cycles diffuse COLOR+DIRECT+INDIRECT bake for Cafe B")
    parser.add_argument("--samples", type=int, default=48)
    parser.add_argument("--texture-size", type=int, default=2048)
    parser.add_argument("--indirect-size", type=int, default=512)
    parser.add_argument("--export-only", action="store_true", help="Reuse existing real bake textures without rebaking")
    parser.add_argument("--rebake-assets", default="", help="Comma-separated partitions to rebake while reusing all others")
    parser.add_argument("--reuse-samples", type=int, default=32)
    args = parser.parse_args(argv)
    if args.samples < 32:
        parser.error("--samples must be at least 32")
    if args.texture_size < 256 or args.indirect_size < 256:
        parser.error("bake resolutions must be at least 256")
    return args


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def select_only(objects):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.hide_set(False)
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]


def configure_scene(args):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = args.samples
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = True
    scene.cycles.seed = 26017
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 4
    scene.cycles.transparent_max_bounces = 8
    scene.render.bake.target = "IMAGE_TEXTURES"
    scene.render.bake.use_selected_to_active = False
    scene.render.bake.use_cage = False
    scene.render.bake.use_clear = True
    scene.render.bake.margin = 0
    scene.render.bake.margin_type = "EXTEND"
    scene.render.bake.use_pass_emit = False
    scene.render.bake.use_pass_glossy = False
    scene.render.bake.use_pass_transmission = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.film_transparent = False
    scene.view_settings.exposure = 0.0

    world = scene.world
    world.use_nodes = True
    background = world.node_tree.nodes.get("Background")
    background.inputs["Color"].default_value = (0.78, 0.74, 0.68, 1.0)
    background.inputs["Strength"].default_value = 0.85

    key = bpy.data.objects.get("Entrance-soft-daylight")
    if key is not None:
        key.location = (0.0, -2.5, 4.0)
        key.rotation_euler = (Vector((0.0, 3.5, 1.1)) - key.location).to_track_quat("-Z", "Y").to_euler()
        key.data.energy = 700.0
        key.data.color = (1.0, 0.87, 0.70)
        key.data.shape = "DISK"
        key.data.size = 4.5
    for name in ["Front-ceiling-warm-bounce", "Rear-ceiling-warm-bounce", "Bar-task-light"]:
        obj = bpy.data.objects.get(name)
        if obj:
            obj.hide_render = True
            obj["bake_disabled_reason"] = "Supplementary fill disabled; indirect light must come from Cycles bounces"
    return scene


def preserve_generated_coordinates(obj):
    mesh = obj.data
    coords = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
    mesh.vertices.foreach_get("co", coords)
    coords = coords.reshape((-1, 3))
    minimum = coords.min(axis=0)
    extent = np.maximum(coords.max(axis=0) - minimum, 1e-8)
    generated = (coords - minimum) / extent
    attribute = mesh.attributes.new(name="SourceGenerated", type="FLOAT_VECTOR", domain="POINT")
    attribute.data.foreach_set("vector", generated.astype(np.float32).ravel())
    for mat in mesh.materials:
        if not mat or not mat.use_nodes:
            continue
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        attribute_node = nodes.get("SOURCE_GENERATED")
        for texcoord in [node for node in nodes if node.type == "TEX_COORD"]:
            outgoing = list(texcoord.outputs["Generated"].links)
            if outgoing and not attribute_node:
                attribute_node = nodes.new("ShaderNodeAttribute")
                attribute_node.name = "SOURCE_GENERATED"
                attribute_node.attribute_name = "SourceGenerated"
            for link in outgoing:
                target = link.to_socket
                links.remove(link)
                links.new(attribute_node.outputs["Vector"], target)


def clone_receivers():
    depsgraph = bpy.context.evaluated_depsgraph_get()
    receivers = {}
    for asset, collection_name in ASSET_COLLECTIONS.items():
        collection = bpy.data.collections.new(f"BAKE_{asset.upper()}")
        bpy.context.scene.collection.children.link(collection)
        originals = [obj for obj in bpy.data.collections[collection_name].objects if obj.type == "MESH"]
        clones = []
        for original in originals:
            evaluated = original.evaluated_get(depsgraph)
            mesh = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True, depsgraph=depsgraph)
            clone = bpy.data.objects.new(f"BAKE_SRC_{asset}_{original.name}", mesh)
            collection.objects.link(clone)
            clone.matrix_world = original.matrix_world.copy()
            clone["source_object"] = original.name
            if original.name in {"Front-closed-stone-gable", "Rear-closed-stone-gable"}:
                for polygon in mesh.polygons:
                    polygon.flip()
                mesh.update()
                clone["normal_correction"] = "Flipped inward solid-face normals for single-sided bake; unbaked master unchanged"
            preserve_generated_coordinates(clone)
            clones.append(clone)
        for original in originals:
            original.hide_render = True
            original.hide_set(True)
        select_only(clones)
        bpy.ops.object.join()
        joined = bpy.context.object
        joined.name = f"BAKE_{asset}_RECEIVER"
        joined["source_mesh_count"] = len(clones)
        receivers[asset] = [joined]
        print(f"RECEIVERS {asset} {len(clones)} evaluated meshes joined with preserved Generated coordinates", flush=True)
    return receivers


def make_atlas(asset, objects, texture_size):
    source_uv_count = sum(bool(obj.data.uv_layers) for obj in objects)
    for obj in objects:
        while obj.data.uv_layers:
            obj.data.uv_layers.remove(obj.data.uv_layers[0])
        uv = obj.data.uv_layers.new(name="BakeUV")
        uv.active_render = True
    select_only(objects)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(
        angle_limit=math.radians(66),
        margin_method="FRACTION",
        island_margin=0.0,
        area_weight=0.0,
        correct_aspect=True,
        scale_to_bounds=True,
    )
    bpy.ops.uv.pack_islands(
        udim_source="CLOSEST_UDIM",
        rotate=True,
        scale=True,
        merge_overlap=False,
        margin_method="FRACTION",
        margin=max(0.0005, 4.0 / texture_size),
    )
    bpy.ops.object.mode_set(mode="OBJECT")

    minimum = np.array([math.inf, math.inf], dtype=np.float32)
    maximum = np.array([-math.inf, -math.inf], dtype=np.float32)
    total_uv_area = 0.0
    for obj in objects:
        uv = obj.data.uv_layers.active
        coords = np.empty(len(uv.data) * 2, dtype=np.float32)
        uv.data.foreach_get("uv", coords)
        coords = coords.reshape((-1, 2))
        minimum = np.minimum(minimum, coords.min(axis=0))
        maximum = np.maximum(maximum, coords.max(axis=0))
        for poly in obj.data.polygons:
            points = [uv.data[index].uv.copy() for index in poly.loop_indices]
            for index in range(1, len(points) - 1):
                a, b, c = points[0], points[index], points[index + 1]
                total_uv_area += abs((b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x))*0.5
    if minimum.min() < -0.001 or maximum.max() > 1.001:
        raise RuntimeError(f"{asset}: BakeUV escaped UV0: {minimum.tolist()} {maximum.tolist()}")
    if total_uv_area > 1.001:
        raise RuntimeError(f"{asset}: UV area exceeds one atlas: {total_uv_area}")
    return {
        "channel": "UV0",
        "layer": "BakeUV",
        "method": "Joined-partition Smart Project followed by UV Pack Islands; original per-object Generated XYZ is preserved in the SourceGenerated point attribute",
        "angle_limit_degrees": 66,
        "pack_margin_pixels_at_main_resolution": max(2.0, round(texture_size * max(0.0005, 4.0 / texture_size), 3)),
        "bounds": [minimum.tolist(), maximum.tolist()],
        "occupied_uv_area": total_uv_area,
        "source_meshes_with_uv": source_uv_count,
        "source_uv_reused": False,
        "source_uv_reason": "Only three source meshes had UV data and the source PBR shaders use Generated/box projection; all receiver UVs were therefore rebuilt and packed into non-overlapping partition atlases.",
        "mapping": "One shared atlas per partition. SourceGenerated FLOAT_VECTOR preserves each original object's normalized local bounding-box coordinates through joining, so Generated/box texture mapping is unchanged.",
    }


def new_image(name, size):
    image = bpy.data.images.new(name, width=size, height=size, alpha=True)
    image.colorspace_settings.name = "sRGB"
    image.file_format = "PNG"
    image.filepath_raw = str(TEX / f"{name}.png")
    return image


def set_target(objects, image):
    materials = {mat for obj in objects for mat in obj.data.materials if mat}
    for mat in materials:
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        node = nodes.get("BAKE_TARGET") or nodes.new("ShaderNodeTexImage")
        node.name = "BAKE_TARGET"
        node.image = image
        for other in nodes:
            other.select = False
        node.select = True
        nodes.active = node


def extend_atlas(image, pixels=8):
    values = np.empty(image.size[0] * image.size[1] * 4, dtype=np.float32)
    image.pixels.foreach_get(values)
    height, width = int(image.size[1]), int(image.size[0])
    rgba = values.reshape((height, width, 4))
    valid = rgba[:, :, 3] > 0.001
    for _ in range(pixels):
        padded_valid = np.pad(valid, 1)
        padded_rgb = np.pad(rgba[:, :, :3], ((1, 1), (1, 1), (0, 0)))
        neighbor_count = np.zeros((height, width), dtype=np.uint8)
        neighbor_rgb = np.zeros((height, width, 3), dtype=np.float32)
        for dy, dx in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            ys = slice(1 + dy, 1 + dy + height)
            xs = slice(1 + dx, 1 + dx + width)
            neighbor = padded_valid[ys, xs]
            neighbor_count += neighbor
            neighbor_rgb[neighbor] += padded_rgb[ys, xs][neighbor]
        fill = ~valid & (neighbor_count > 0)
        if not fill.any():
            break
        rgba[fill, :3] = neighbor_rgb[fill] / neighbor_count[fill, None]
        rgba[fill, 3] = 1.0
        valid |= fill
    image.pixels.foreach_set(rgba.ravel())
    image.update()


def bake_diffuse(objects, image, color, direct, indirect):
    select_only(objects)
    set_target(objects, image)
    bake = bpy.context.scene.render.bake
    bake.use_pass_color = color
    bake.use_pass_direct = direct
    bake.use_pass_indirect = indirect
    bake.use_pass_emit = False
    bake.use_pass_glossy = False
    bake.use_pass_transmission = False
    flags = [name for name, enabled in [("COLOR", color), ("DIRECT", direct), ("INDIRECT", indirect)] if enabled]
    print(f"BAKE_BEGIN {image.name} DIFFUSE {'+'.join(flags)} samples={bpy.context.scene.cycles.samples}", flush=True)
    result = bpy.ops.object.bake(type="DIFFUSE")
    if "FINISHED" not in result:
        raise RuntimeError(f"Bake did not finish for {image.name}: {result}")
    print(f"BAKE_FILTER {image.name} {bake.pass_filter}", flush=True)
    extend_atlas(image, pixels=8)
    image.save()
    image.pack()
    return flags


def image_statistics(image):
    values = np.empty(image.size[0] * image.size[1] * 4, dtype=np.float32)
    image.pixels.foreach_get(values)
    rgba = values.reshape((-1, 4))
    valid = rgba[:, :3][rgba[:, 3] > 0.001]
    if not len(valid):
        raise RuntimeError(f"{image.name}: no baked pixels")
    luminance = valid[:, 0] * 0.2126 + valid[:, 1] * 0.7152 + valid[:, 2] * 0.0722
    return {
        "valid_pixels": int(len(valid)),
        "valid_fraction": float(len(valid) / len(rgba)),
        "mean_rgb_linear": valid.mean(axis=0).tolist(),
        "mean_luminance_linear": float(luminance.mean()),
        "std_luminance_linear": float(luminance.std()),
        "min_luminance_linear": float(luminance.min()),
        "max_luminance_linear": float(luminance.max()),
        "nonzero_fraction_luminance_above_0_00001": float(np.mean(luminance > 0.00001)),
        "near_black_fraction_luminance_below_0_005": float(np.mean(luminance < 0.005)),
    }


def validate_full_image(image, stats):
    if stats["mean_luminance_linear"] < 0.002 or stats["std_luminance_linear"] < 0.0005:
        raise RuntimeError(f"{image.name}: black or flat bake: {stats}")
    if stats["near_black_fraction_luminance_below_0_005"] > 0.98:
        raise RuntimeError(f"{image.name}: mostly black bake: {stats}")


def validate_indirect_image(image, stats):
    if stats["mean_luminance_linear"] <= 0.00001 or stats["nonzero_fraction_luminance_above_0_00001"] < 0.01:
        raise RuntimeError(f"{image.name}: no measurable indirect contribution: {stats}")


def make_unlit_material(asset, image):
    mat = bpy.data.materials.new(f"BAKED_UNLIT_{asset}")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    background = nodes.new("ShaderNodeBackground")
    background.inputs["Strength"].default_value = 1.0
    texture = nodes.new("ShaderNodeTexImage")
    texture.image = image
    texture.label = "Cycles DIFFUSE COLOR DIRECT INDIRECT; base color included once"
    mat.node_tree.links.new(texture.outputs["Color"], background.inputs["Color"])
    mat.node_tree.links.new(background.outputs["Background"], output.inputs["Surface"])
    return mat


def glb_statistics(path):
    data = path.read_bytes()
    if data[:4] != b"glTF":
        raise RuntimeError(f"Invalid GLB: {path}")
    json_length = struct.unpack_from("<I", data, 12)[0]
    document = json.loads(data[20:20+json_length].decode("utf-8"))
    triangles = 0
    for mesh in document.get("meshes", []):
        for primitive in mesh.get("primitives", []):
            if primitive.get("mode", 4) != 4:
                raise RuntimeError(f"Non-triangle primitive in {path}")
            triangles += document["accessors"][primitive["indices"]]["count"] // 3
    return triangles, len(data), document


def export_asset(asset, objects, image):
    select_only(objects)
    if len(objects) > 1:
        bpy.ops.object.join()
    obj = bpy.context.object
    obj.name = f"{asset}_baked"
    obj.data.name = f"{asset}_baked_mesh"
    obj.data.materials.clear()
    obj.data.materials.append(make_unlit_material(asset, image))
    for polygon in obj.data.polygons:
        polygon.material_index = 0
    obj["bake_pass"] = "DIFFUSE COLOR DIRECT INDIRECT"
    obj["bake_uv"] = "UV0 BakeUV"
    obj["display"] = "KHR_materials_unlit; do not apply baked direct illumination a second time"
    path = OUT / f"{asset}.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_extras=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_normals=True,
        export_tangents=False,
        export_cameras=False,
        export_lights=False,
    )
    triangles, byte_count, document = glb_statistics(path)
    if triangles > TRIANGLE_BUDGET or byte_count > BYTE_BUDGET:
        raise RuntimeError(f"Budget failure: {asset}: {triangles} triangles, {byte_count} bytes")
    extensions = set(document.get("extensionsUsed", []))
    if "KHR_materials_unlit" not in extensions:
        raise RuntimeError(f"{asset}: exported material is not unlit: {extensions}")
    if len(document.get("images", [])) != 1:
        raise RuntimeError(f"{asset}: expected one embedded color atlas, got {len(document.get('images', []))}")
    return obj, {
        "path": path.name,
        "triangles": triangles,
        "bytes": byte_count,
        "MiB": round(byte_count / 1048576, 4),
        "budget_passed": True,
        "embedded_images": [item.get("name", "") for item in document.get("images", [])],
        "material_extensions": sorted(extensions),
        "output_mapping": "UV0 BakeUV -> embedded sRGB color atlas -> KHR_materials_unlit base color; no second albedo multiplication",
    }


def lighting_record(scene):
    background = scene.world.node_tree.nodes.get("Background")
    lights = []
    for obj in scene.objects:
        if obj.type != "LIGHT" or obj.hide_render:
            continue
        lights.append({
            "name": obj.name,
            "type": obj.data.type,
            "energy_watts": float(obj.data.energy),
            "color": list(obj.data.color),
            "location_blender": list(obj.location),
            "size_m": float(obj.data.size) if obj.data.type == "AREA" else float(obj.data.shadow_soft_size),
        })
    return {
        "environment": "Warm-gray overcast world; no generated sky, HDRI service or exposure brightening",
        "world_color": list(background.inputs["Color"].default_value),
        "world_strength": float(background.inputs["Strength"].default_value),
        "main_light_strength_approximation": 0.85,
        "disabled_supplementary_fill_lights": ["Front-ceiling-warm-bounce", "Rear-ceiling-warm-bounce", "Bar-task-light"],
        "active_lights": lights,
        "exposure": float(scene.view_settings.exposure),
    }


def render_previews(scene, joined):
    select_only([joined[asset] for asset in ASSET_COLLECTIONS])
    baked_max_bounces = scene.cycles.max_bounces
    scene.cycles.samples = 16
    scene.cycles.max_bounces = 0
    scene.render.resolution_percentage = 100
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 960
    scene.camera = bpy.data.objects["Camera-main-interior"]
    scene.render.filepath = str(OUT / "preview.png")
    bpy.ops.render.render(write_still=True)

    scene.camera = bpy.data.objects["Camera-coffee-bar-detail"]
    scene.render.resolution_x = 1200
    scene.render.resolution_y = 900
    scene.render.filepath = str(OUT / "preview-detail.png")
    bpy.ops.render.render(write_still=True)

    camera_data = bpy.data.cameras.new("Camera-baked-exterior")
    camera = bpy.data.objects.new("Camera-baked-exterior", camera_data)
    scene.collection.objects.link(camera)
    camera.location = (8.5, -11.5, 6.5)
    camera.rotation_euler = (Vector((0.0, 2.1, 1.5)) - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera_data.lens = 45
    camera_data.clip_end = 100
    scene.camera = camera
    scene.render.filepath = str(OUT / "preview-exterior.png")
    bpy.ops.render.render(write_still=True)
    scene.cycles.max_bounces = baked_max_bounces


def main():
    args = parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    TEX.mkdir(parents=True, exist_ok=True)
    source_paths = [SOURCE_BLEND] + [SOURCE_DIR / "glb" / f"{name}.glb" for name in [*ASSET_COLLECTIONS, "collision"]]
    source_hashes = {str(path.relative_to(ROOT)): sha256(path) for path in source_paths}

    bpy.ops.wm.open_mainfile(filepath=str(SOURCE_BLEND))
    scene = configure_scene(args)
    receivers = clone_receivers()
    records = []
    images = {}
    rebake_assets = {name.strip() for name in args.rebake_assets.split(",") if name.strip()}
    unknown_assets = rebake_assets - set(ASSET_COLLECTIONS)
    if unknown_assets:
        raise ValueError(f"Unknown rebake partitions: {sorted(unknown_assets)}")
    bake_all = not args.export_only and not rebake_assets
    for asset, objects in receivers.items():
        do_bake = bake_all or asset in rebake_assets
        uv_record = make_atlas(asset, objects, args.texture_size)
        if not do_bake:
            full_image = bpy.data.images.load(str(TEX / f"{asset}-diffuse-color.png"), check_existing=False)
            full_image.name = f"{asset}-diffuse-color"
            full_image.pack()
            full_flags = ["COLOR", "DIRECT", "INDIRECT"]
            indirect_image = bpy.data.images.load(str(TEX / f"{asset}-indirect-only.png"), check_existing=False)
            indirect_image.name = f"{asset}-indirect-only"
            indirect_image.pack()
            indirect_flags = ["INDIRECT"]
            print(f"REUSE_REAL_BAKE {asset} no light transport recomputed", flush=True)
        else:
            full_image = new_image(f"{asset}-diffuse-color", args.texture_size)
            full_flags = bake_diffuse(objects, full_image, color=True, direct=True, indirect=True)
            indirect_image = new_image(f"{asset}-indirect-only", args.indirect_size)
            indirect_flags = bake_diffuse(objects, indirect_image, color=False, direct=False, indirect=True)
        full_stats = image_statistics(full_image)
        validate_full_image(full_image, full_stats)
        indirect_stats = image_statistics(indirect_image)
        validate_indirect_image(indirect_image, indirect_stats)
        images[asset] = full_image
        records.append({
            "receiver": asset,
            "source_mesh_count": objects[0].get("source_mesh_count", len(objects)),
            "resolution": [args.texture_size, args.texture_size],
            "samples": args.samples if do_bake else args.reuse_samples,
            "actual_pass": "DIFFUSE",
            "actual_pass_filter": full_flags,
            "uv": uv_record,
            "color_texture": {
                "path": f"textures/{full_image.name}.png",
                "bytes": (TEX / f"{full_image.name}.png").stat().st_size,
                "statistics": full_stats,
            },
            "indirect_evidence": {
                "method": "Independent Cycles DIFFUSE bake with COLOR=false, DIRECT=false, INDIRECT=true; not an AO or exposure approximation",
                "actual_pass_filter": indirect_flags,
                "resolution": [args.indirect_size, args.indirect_size],
                "samples": args.samples if do_bake else args.reuse_samples,
                "path": f"textures/{indirect_image.name}.png",
                "bytes": (TEX / f"{indirect_image.name}.png").stat().st_size,
                "statistics": indirect_stats,
                "indirect_to_full_mean_luminance_ratio": indirect_stats["mean_luminance_linear"] / full_stats["mean_luminance_linear"],
            },
        })
        print(f"BAKE_VALIDATED {asset} full={full_stats} indirect={indirect_stats}", flush=True)

    joined = {}
    for asset, objects in receivers.items():
        joined[asset], glb_record = export_asset(asset, objects, images[asset])
        records[next(index for index, record in enumerate(records) if record["receiver"] == asset)]["glb"] = glb_record
        print(f"EXPORT_OK {asset} {glb_record}", flush=True)

    collision_source = SOURCE_DIR / "glb" / "collision.glb"
    collision_output = OUT / "collision.glb"
    shutil.copyfile(collision_source, collision_output)
    if sha256(collision_source) != sha256(collision_output):
        raise RuntimeError("Collision interface copy differs from the source")

    final_hashes = {str(path.relative_to(ROOT)): sha256(path) for path in source_paths}
    if final_hashes != source_hashes:
        raise RuntimeError("An unbaked master or source GLB changed")
    lighting = lighting_record(scene)
    render_previews(scene, joined)

    report = {
        "title": "Cafe B real Cycles diffuse color bake",
        "source_master": str(SOURCE_BLEND.relative_to(ROOT)),
        "source_preservation": {
            "unbaked_master_retained": True,
            "unchanged_after_bake": True,
            "sha256": source_hashes,
        },
        "bake": {
            "blender_version": bpy.app.version_string,
            "engine": "Cycles CPU",
            "type": "DIFFUSE",
            "existing_real_bake_textures_reused_for_this_export": not bake_all,
            "partitions_rebaked_in_this_run": sorted(rebake_assets) if not bake_all else list(ASSET_COLLECTIONS),
            "main_pass_filter": ["COLOR", "DIRECT", "INDIRECT"],
            "samples_per_partition": {record["receiver"]: record["samples"] for record in records},
            "gable_normal_correction": "Front and rear closed stone gable polygons flipped in the bake copy only to correct inward solid-face normals",
            "adaptive_sampling": False,
            "denoising": True,
            "max_bounces": scene.cycles.max_bounces,
            "diffuse_bounces": scene.cycles.diffuse_bounces,
            "glossy_bounces": scene.cycles.glossy_bounces,
            "transmission_bounces": scene.cycles.transmission_bounces,
            "transparent_max_bounces": scene.cycles.transparent_max_bounces,
            "main_texture_resolution": [args.texture_size, args.texture_size],
            "indirect_evidence_resolution": [args.indirect_size, args.indirect_size],
            "blender_bake_margin_pixels": scene.render.bake.margin,
            "post_bake_atlas_extension_pixels": 8,
            "margin_method": "Native per-object margin disabled to avoid repeated whole-atlas filtering; identical 4-neighbor edge extension applied once to the completed atlas",
            "ao_pass_used": False,
            "vertex_color_substitute_used": False,
            "artificial_brightening_used": False,
            "emit_pass_enabled": False,
        },
        "lighting": lighting,
        "receivers": records,
        "budgets": {
            "triangles_per_baked_glb_max": TRIANGLE_BUDGET,
            "bytes_per_baked_glb_max": BYTE_BUDGET,
            "all_passed": all(record["glb"]["budget_passed"] for record in records),
        },
        "collision_interface": {
            "path": "collision.glb",
            "rebased": False,
            "rebaked": False,
            "byte_identical_to_unbaked_source": True,
            "sha256": sha256(collision_output),
        },
        "previews": ["preview.png", "preview-detail.png", "preview-exterior.png"],
        "preview_method": "Unlit display of actual exported atlases at 16 primary-only samples; bake bounce settings restored before reporting and no second direct lighting applied",
        "automatic_image_validation": {
            "all_color_atlases_nonblack_and_nonflat": True,
            "all_indirect_atlases_have_measurable_nonzero_contribution": True,
        },
        "visual_inspection": "Pending ReadMediaFile review",
        "official_runtime_acceptance": False,
        "uncovered_and_limits": [
            "Collision was copied byte-for-byte and was not baked; the original COL_ roles and hierarchy are unchanged.",
            "DIFFUSE COLOR+DIRECT+INDIRECT does not capture glossy reflections, glass transmission or view-dependent effects.",
            "The four baked GLBs use KHR_materials_unlit to prevent double direct lighting; a runtime PBR relighting path would require separate lightmap integration.",
            "Illumination is fixed to this warm overcast world, exterior key and practical interior lamps; moving geometry or changing lighting requires rebaking.",
            "Only three source meshes had UV data and source shaders used Generated/box projection, so new packed BakeUV atlases were required.",
            "Small objects share their partition atlas; local texel density is lower than on broad surfaces, and denoising can soften fine detail.",
            "No editor, MCP, CDP, internal interface, generation service or starlight consumption was used.",
            "Official runtime acceptance has not been performed and remains false.",
        ],
    }
    (OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("CAFE_B_BAKE_PIPELINE_OK", flush=True)
    print(json.dumps({record["receiver"]: record["glb"] for record in records}, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
