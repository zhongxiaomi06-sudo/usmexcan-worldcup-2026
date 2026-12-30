import hashlib
import json
import math
import shutil
import struct
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / "build" / "joker-street" / "photoreal" / "shops" / "bakery-d"
SOURCE_BLEND = SOURCE_DIR / "bakery-d.blend"
OUT = SOURCE_DIR / "baked"
TEX = OUT / "textures"
RESUME = "--resume" in sys.argv
SAMPLES = 32
GROUPS = {
    "architecture": ("01_ARCHITECTURE", 4096),
    "furniture": ("02_FURNITURE", 2048),
    "service": ("03_SERVICE_AND_PREP", 4096),
    "props": ("04_BREAD_AND_COMMUNITY_PROPS", 4096),
}
GLASS = "Clear cabinet and window glass"
MAX_TRIANGLES = 30000
MAX_BYTES = 10 * 1024 * 1024


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_record(path):
    path = Path(path)
    return {
        "path": str(path.relative_to(ROOT)),
        "bytes": path.stat().st_size,
        "sha256": sha256(path),
    }


def glb_stats(path):
    data = Path(path).read_bytes()
    if data[:4] != b"glTF":
        raise RuntimeError(f"Invalid GLB: {path}")
    json_length = struct.unpack_from("<I", data, 12)[0]
    document = json.loads(data[20:20 + json_length].decode("utf-8"))
    triangles = 0
    for mesh in document.get("meshes", []):
        for primitive in mesh.get("primitives", []):
            if primitive.get("mode", 4) != 4:
                raise RuntimeError(f"Non-triangle primitive in {path}")
            triangles += document["accessors"][primitive["indices"]]["count"] // 3
    return triangles, len(data), document


def select_only(objects):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.hide_set(False)
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]


def project_uv(obj):
    mesh = obj.data
    while len(mesh.uv_layers) > 1:
        mesh.uv_layers.remove(mesh.uv_layers[-1])
    uv = mesh.uv_layers[0] if mesh.uv_layers else mesh.uv_layers.new(name="UVMap")
    uv.name = "UVMap"
    mesh.uv_layers.active = uv
    uv.active_render = True
    select_only([obj])
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(
        angle_limit=math.radians(66.0),
        island_margin=0.02,
        area_weight=0.0,
        correct_aspect=True,
        scale_to_bounds=True,
    )
    bpy.ops.object.mode_set(mode="OBJECT")
    return obj.data.uv_layers.active


def face_project_uv(obj):
    mesh = obj.data
    uv = mesh.uv_layers.new(name="UVMap")
    mesh.uv_layers.active = uv
    uv.active_render = True
    grid = math.ceil(math.sqrt(len(mesh.polygons)))
    for index, polygon in enumerate(mesh.polygons):
        normal_axis = max(range(3), key=lambda axis: abs(polygon.normal[axis]))
        axes = [axis for axis in range(3) if axis != normal_axis]
        coordinates = [(mesh.vertices[vertex].co[axes[0]], mesh.vertices[vertex].co[axes[1]]) for vertex in polygon.vertices]
        minimum = [min(point[axis] for point in coordinates) for axis in range(2)]
        maximum = [max(point[axis] for point in coordinates) for axis in range(2)]
        extent = [max(maximum[axis] - minimum[axis], 1e-8) for axis in range(2)]
        column = index % grid
        row = index // grid
        for loop_index, point in zip(polygon.loop_indices, coordinates):
            normalized = [(point[axis] - minimum[axis]) / extent[axis] for axis in range(2)]
            uv.data[loop_index].uv = (
                (column + 0.04 + 0.92 * normalized[0]) / grid,
                (row + 0.04 + 0.92 * normalized[1]) / grid,
            )
    return uv


def make_atlas(objects, resolution):
    grid = math.ceil(math.sqrt(len(objects)))
    tile_pixels = resolution / grid
    if tile_pixels < 256:
        raise RuntimeError(f"Atlas tile below 256px: {tile_pixels}")
    margin = 4.0 / resolution
    records = []
    for index, obj in enumerate(sorted(objects, key=lambda item: item.name)):
        uv_generated = not obj.data.uv_layers
        uv = face_project_uv(obj) if uv_generated else obj.data.uv_layers[0]
        uv.name = "UVMap"
        obj.data.uv_layers.active = uv
        uv.active_render = True
        values = np.empty(len(uv.data) * 2, dtype=np.float32)
        uv.data.foreach_get("uv", values)
        coords = values.reshape((-1, 2))
        minimum = coords.min(axis=0)
        maximum = coords.max(axis=0)
        extent = maximum - minimum
        normalized = np.empty_like(coords)
        for axis in range(2):
            if extent[axis] > 1e-8:
                normalized[:, axis] = (coords[:, axis] - minimum[axis]) / extent[axis]
            else:
                normalized[:, axis] = 0.5
        column = index % grid
        row = index // grid
        cell = np.array([column / grid, row / grid], dtype=np.float32)
        coords = cell + margin + normalized * (1.0 / grid - 2.0 * margin)
        uv.data.foreach_set("uv", coords.ravel())
        obj["bake_pass"] = "DIFFUSE COLOR DIRECT INDIRECT"
        obj["bake_uv"] = f"UVMap tile {column},{row} in {grid}x{grid} atlas"
        bounds = [coords.min(axis=0).tolist(), coords.max(axis=0).tolist()]
        records.append({
            "object": obj.name,
            "uv_layer": "UVMap",
            "gltf_channel": "TEXCOORD_0",
            "grid": [grid, grid],
            "tile_column": column,
            "tile_row": row,
            "tile_pixels": [tile_pixels, tile_pixels],
            "outer_margin_pixels": 4,
            "uv_generated_by_face_projection": uv_generated,
            "uv_bounds": bounds,
        })
    return {
        "method": "Existing per-object source UVMap normalized into a unique non-overlapping grid tile; missing UVs use non-overlapping per-face dominant-axis projection; 4px outer margin",
        "resolution": [resolution, resolution],
        "grid": [grid, grid],
        "minimum_tile_pixels": tile_pixels,
        "objects": records,
    }


def new_image(name, path, resolution):
    image = bpy.data.images.new(name, width=resolution, height=resolution, alpha=True, float_buffer=False)
    image.colorspace_settings.name = "sRGB"
    image.file_format = "PNG"
    image.filepath_raw = str(path)
    return image


def load_image(path):
    image = bpy.data.images.load(str(path), check_existing=False)
    image.colorspace_settings.name = "sRGB"
    image.file_format = "PNG"
    image.filepath_raw = str(path)
    return image


def set_target(objects, image):
    materials = {material for obj in objects for material in obj.data.materials if material}
    for material in materials:
        material.use_nodes = True
        nodes = material.node_tree.nodes
        target = nodes.get("BAKE_TARGET") or nodes.new("ShaderNodeTexImage")
        target.name = "BAKE_TARGET"
        target.image = image
        nodes.active = target
        for node in nodes:
            node.select = False
        target.select = True


def pixels(image):
    values = np.empty(image.size[0] * image.size[1] * 4, dtype=np.float32)
    image.pixels.foreach_get(values)
    return values.reshape((image.size[1], image.size[0], 4))


def statistics(rgba, uv_record=None):
    resolution = rgba.shape[0]
    valid = rgba[:, :, 3] > 0.01
    rgb = rgba[:, :, :3][valid]
    if not len(rgb):
        raise RuntimeError("Bake contains no valid pixels")
    luminance = rgb @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    result = {
        "valid_pixels": int(len(rgb)),
        "valid_fraction": float(valid.mean()),
        "mean_rgb_linear": rgb.mean(axis=0).tolist(),
        "mean_luminance_linear": float(luminance.mean()),
        "std_luminance_linear": float(luminance.std()),
        "min_luminance_linear": float(luminance.min()),
        "max_luminance_linear": float(luminance.max()),
        "dark_fraction_luminance_below_0_005": float(np.mean(luminance < 0.005)),
    }
    if result["mean_luminance_linear"] < 0.003 or result["std_luminance_linear"] < 0.0005:
        raise RuntimeError(f"Black or flat bake rejected: {result}")
    if uv_record:
        grid = uv_record["grid"][0]
        tile_results = []
        excluded = set(uv_record.get("bake_excluded_objects", []))
        for item in uv_record["objects"]:
            if item["object"] in excluded:
                continue
            x0 = math.floor(item["tile_column"] * resolution / grid)
            x1 = math.floor((item["tile_column"] + 1) * resolution / grid)
            y0 = math.floor(item["tile_row"] * resolution / grid)
            y1 = math.floor((item["tile_row"] + 1) * resolution / grid)
            tile = rgba[y0:y1, x0:x1]
            mask = tile[:, :, 3] > 0.01
            tile_rgb = tile[:, :, :3][mask]
            if not len(tile_rgb):
                raise RuntimeError(f"Empty object tile: {item['object']}")
            tile_luminance = tile_rgb @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
            tile_result = {
                "object": item["object"],
                "valid_fraction": float(mask.mean()),
                "mean_luminance_linear": float(tile_luminance.mean()),
            }
            if tile_result["valid_fraction"] < 0.005:
                raise RuntimeError(f"Empty object tile: {tile_result}")
            tile_results.append(tile_result)
        result["object_tiles"] = {
            "validated": len(tile_results),
            "minimum_valid_fraction": min(item["valid_fraction"] for item in tile_results),
            "minimum_mean_luminance_linear": min(item["mean_luminance_linear"] for item in tile_results),
            "maximum_mean_luminance_linear": max(item["mean_luminance_linear"] for item in tile_results),
            "dark_tiles_below_0_0005": [item for item in tile_results if item["mean_luminance_linear"] < 0.0005],
        }
    return result


def bake(objects, image, uv_record=None, indirect=True):
    scene = bpy.context.scene
    select_only(objects)
    set_target(objects, image)
    scene.render.bake.use_pass_direct = True
    scene.render.bake.use_pass_indirect = indirect
    scene.render.bake.use_pass_color = True
    scene.render.bake.use_pass_diffuse = True
    scene.render.bake.use_pass_glossy = False
    scene.render.bake.use_pass_transmission = False
    scene.render.bake.use_pass_emit = False
    started = time.perf_counter()
    print(f"BAKE_BEGIN {image.name} samples={SAMPLES} indirect={indirect}", flush=True)
    result = bpy.ops.object.bake(
        type="DIFFUSE",
        pass_filter={"COLOR", "DIRECT"} | ({"INDIRECT"} if indirect else set()),
        use_clear=True,
        margin=8,
        margin_type="EXTEND",
        use_selected_to_active=False,
    )
    if "FINISHED" not in result:
        raise RuntimeError(f"Bake failed for {image.name}: {result}")
    image.save()
    stats = statistics(pixels(image), uv_record)
    seconds = time.perf_counter() - started
    print(f"BAKE_DONE {image.name} {seconds:.2f}s {stats}", flush=True)
    return {
        "type": "DIFFUSE",
        "actual_pass_filter": sorted(scene.render.bake.pass_filter),
        "direct": True,
        "indirect": indirect,
        "color": True,
        "emit": False,
        "samples": SAMPLES,
        "seconds": round(seconds, 3),
        "statistics": stats,
    }


def save_array_image(name, path, rgba):
    image = bpy.data.images.new(name, width=rgba.shape[1], height=rgba.shape[0], alpha=True, float_buffer=False)
    image.colorspace_settings.name = "sRGB"
    image.file_format = "PNG"
    image.filepath_raw = str(path)
    image.pixels.foreach_set(np.ascontiguousarray(rgba, dtype=np.float32).ravel())
    image.save()
    return image


def indirect_evidence(scene):
    obj = bpy.data.objects["Complete plaster ceiling"]
    project_uv(obj)
    resolution = 512
    full_path = TEX / "evidence-ceiling-full.png"
    direct_path = TEX / "evidence-ceiling-direct.png"
    if RESUME and full_path.exists() and direct_path.exists():
        full = load_image(full_path)
        direct = load_image(direct_path)
        full_record = {
            "type": "DIFFUSE", "actual_pass_filter": ["COLOR", "DIRECT", "INDIRECT"],
            "direct": True, "indirect": True, "color": True, "emit": False,
            "samples": SAMPLES, "seconds": None, "reused_existing_bake": True,
            "statistics": statistics(pixels(full)),
        }
        direct_record = {
            "type": "DIFFUSE", "actual_pass_filter": ["COLOR", "DIRECT"],
            "direct": True, "indirect": False, "color": True, "emit": False,
            "samples": SAMPLES, "seconds": None, "reused_existing_bake": True,
            "statistics": statistics(pixels(direct)),
        }
        print("BAKE_REUSE indirect evidence", flush=True)
    else:
        full = new_image("EvidenceCeilingFull", full_path, resolution)
        direct = new_image("EvidenceCeilingDirect", direct_path, resolution)
        full_record = bake([obj], full, indirect=True)
        direct_record = bake([obj], direct, indirect=False)
    full_rgba = pixels(full)
    direct_rgba = pixels(direct)
    valid = (full_rgba[:, :, 3] > 0.01) & (direct_rgba[:, :, 3] > 0.01)
    delta = full_rgba[:, :, :3] - direct_rgba[:, :, :3]
    weights = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    full_luminance = full_rgba[:, :, :3] @ weights
    direct_luminance = direct_rgba[:, :, :3] @ weights
    delta_luminance = delta @ weights
    evidence_stats = {
        "compared_valid_pixels": int(valid.sum()),
        "mean_full_luminance_linear": float(full_luminance[valid].mean()),
        "mean_direct_only_luminance_linear": float(direct_luminance[valid].mean()),
        "mean_signed_indirect_luminance_linear": float(delta_luminance[valid].mean()),
        "mean_absolute_indirect_luminance_linear": float(np.abs(delta_luminance[valid]).mean()),
        "maximum_absolute_channel_difference_linear": float(np.abs(delta[valid]).max()),
        "fraction_pixels_absolute_luminance_difference_above_0_005": float(np.mean(np.abs(delta_luminance[valid]) > 0.005)),
    }
    if evidence_stats["mean_absolute_indirect_luminance_linear"] < 0.001:
        raise RuntimeError(f"No measurable indirect light: {evidence_stats}")
    amplified = np.zeros_like(full_rgba)
    amplified[:, :, :3] = np.clip(delta * 4.0, 0.0, 1.0)
    amplified[:, :, 3] = valid.astype(np.float32)
    save_array_image("EvidenceCeilingIndirectX4", TEX / "evidence-ceiling-indirect-x4.png", amplified)
    sheet = np.concatenate([full_rgba, direct_rgba, amplified], axis=1)
    save_array_image("IndirectEvidence", OUT / "indirect-evidence.png", sheet)
    return {
        "object": obj.name,
        "description": "Same ceiling, UVs, camera-independent lights, seed and 32-sample Cycles settings; only INDIRECT pass inclusion changes. Panels left to right: COLOR+DIRECT+INDIRECT, COLOR+DIRECT, positive full-minus-direct difference amplified 4x.",
        "panel_order": ["full", "direct_only", "positive_indirect_difference_x4"],
        "texture_resolution_per_panel": [resolution, resolution],
        "preview": "indirect-evidence.png",
        "full_texture": "textures/evidence-ceiling-full.png",
        "direct_only_texture": "textures/evidence-ceiling-direct.png",
        "indirect_difference_texture": "textures/evidence-ceiling-indirect-x4.png",
        "statistics": evidence_stats,
        "full_bake": full_record,
        "direct_only_bake": direct_record,
    }


def baked_material(group, image):
    material = bpy.data.materials.new(f"BAKED_{group}_DIFFUSE_UNLIT")
    material.use_nodes = True
    nodes = material.node_tree.nodes
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    principled = nodes.new("ShaderNodeBsdfPrincipled")
    principled.inputs["Base Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    principled.inputs["Metallic"].default_value = 0.0
    principled.inputs["Roughness"].default_value = 1.0
    principled.inputs["Emission Strength"].default_value = 1.0
    texture = nodes.new("ShaderNodeTexImage")
    texture.image = image
    texture.label = "Cycles DIFFUSE COLOR DIRECT INDIRECT"
    material.node_tree.links.new(texture.outputs["Color"], principled.inputs["Emission Color"])
    material.node_tree.links.new(principled.outputs["BSDF"], output.inputs["Surface"])
    material.cycles.emission_sampling = "NONE"
    return material


def join_opaque(objects, group):
    glass = [obj for obj in objects if any(slot and slot.name == GLASS for slot in obj.data.materials)]
    opaque = [obj for obj in objects if obj not in glass]
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for obj in opaque:
        if obj.modifiers:
            evaluated = obj.evaluated_get(depsgraph)
            mesh = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True, depsgraph=depsgraph)
            obj.modifiers.clear()
            obj.data = mesh
    select_only(opaque)
    bpy.context.view_layer.objects.active = opaque[0]
    bpy.ops.object.join()
    joined = bpy.context.view_layer.objects.active
    joined.name = f"BAKE_{group}_opaque"
    joined["source_object_count"] = len(opaque)
    joined["bake_uv"] = "Per-source-object atlas tiles recorded in report.json"
    return [joined] + glass


def assign_materials(objects, material):
    glass_objects = []
    for obj in objects:
        if any(slot and slot.name == GLASS for slot in obj.data.materials):
            glass_objects.append(obj.name)
            obj["bake_output_mapping"] = "Source alpha/transmission glass retained; excluded from opaque DIFFUSE output"
            continue
        obj.data.materials.clear()
        obj.data.materials.append(material)
        for polygon in obj.data.polygons:
            polygon.material_index = 0
        obj["bake_output_mapping"] = "UVMap/TEXCOORD_0 -> shared baked DIFFUSE emission texture; black PBR base prevents double direct light"
    return glass_objects


def export_group(group, objects):
    path = OUT / f"{group}.glb"
    reused_glb = RESUME and path.exists()
    if not reused_glb:
        bpy.context.view_layer.update()
        depsgraph = bpy.context.evaluated_depsgraph_get()
        for obj in objects:
            if obj.modifiers:
                evaluated = obj.evaluated_get(depsgraph)
                obj.data = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True, depsgraph=depsgraph)
                obj.modifiers.clear()
        bpy.context.view_layer.update()
        select_only(objects)
        result = bpy.ops.export_scene.gltf(
            filepath=str(path),
            export_format="GLB",
            use_selection=True,
            export_yup=True,
            export_apply=True,
            export_texcoords=True,
            export_normals=True,
            export_materials="EXPORT",
            export_image_format="JPEG",
            export_jpeg_quality=92,
            export_extras=True,
            export_cameras=False,
            export_lights=False,
        )
        if "FINISHED" not in result:
            raise RuntimeError(f"Export failed: {group}: {result}")
    else:
        print(f"GLB_REUSE {group}", flush=True)
    triangles, byte_count, document = glb_stats(path)
    if triangles > MAX_TRIANGLES or byte_count > MAX_BYTES:
        raise RuntimeError(f"Budget failure: {group}: {triangles} triangles, {byte_count} bytes")
    emissive_materials = [item for item in document.get("materials", []) if "emissiveTexture" in item]
    if not emissive_materials or not document.get("images"):
        raise RuntimeError(f"Baked texture missing from {path}")
    return {
        "file": f"{group}.glb",
        "triangles": triangles,
        "bytes": byte_count,
        "MiB": round(byte_count / (1024 * 1024), 3),
        "mesh_objects": len(document.get("meshes", [])),
        "embedded_images": [item.get("name", "") for item in document.get("images", [])],
        "embedded_image_mime_types": sorted({item.get("mimeType", "") for item in document.get("images", [])}),
        "emissive_baked_material_count": len(emissive_materials),
        "reused_existing_glb": reused_glb,
        "budget_passed": True,
    }


def lighting_record(scene):
    background = scene.world.node_tree.nodes.get("Background")
    return {
        "world": {
            "color_linear_rgba": list(background.inputs["Color"].default_value),
            "strength": float(background.inputs["Strength"].default_value),
            "description": "Warm overcast environment, requested approximately 0.85 main environment strength",
        },
        "lights": [
            {
                "name": obj.name,
                "type": obj.data.type,
                "energy_watts": float(obj.data.energy),
                "color": list(obj.data.color),
                "size_m": float(obj.data.size) if obj.data.type == "AREA" else None,
                "location_blender": list(obj.location),
            }
            for obj in bpy.data.objects if obj.type == "LIGHT"
        ],
    }


def configure_repair_scene():
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    preferences = bpy.context.preferences.addons["cycles"].preferences
    preferences.compute_device_type = "METAL"
    preferences.get_devices()
    for device in preferences.devices:
        device.use = device.type == "METAL"
    scene.cycles.device = "GPU"
    scene.cycles.samples = SAMPLES
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_use_gpu = False
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 8
    scene.cycles.seed = 0
    scene.cycles.use_animated_seed = False
    scene.render.use_persistent_data = True
    scene.render.bake.target = "IMAGE_TEXTURES"
    scene.render.bake.use_selected_to_active = False
    scene.render.bake.use_cage = False
    scene.render.bake.use_clear = True
    scene.render.bake.margin = 8
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 50
    background = scene.world.node_tree.nodes.get("Background")
    background.inputs["Color"].default_value = (0.78, 0.74, 0.68, 1.0)
    background.inputs["Strength"].default_value = 0.85
    for obj in bpy.data.collections["05_COLLISION_PROXIES"].objects:
        obj.hide_render = True
    return scene


def repair_props():
    started = time.perf_counter()
    report_path = OUT / "report.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    source_paths = [SOURCE_BLEND] + [SOURCE_DIR / "glb" / f"{name}.glb" for name in [*GROUPS, "collision"]]
    source_hashes = {str(path.relative_to(ROOT)): sha256(path) for path in source_paths}
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE_BLEND))
    scene = configure_repair_scene()
    props_objects = sorted(
        [obj for obj in bpy.data.collections["04_BREAD_AND_COMMUNITY_PROPS"].objects if obj.type == "MESH"],
        key=lambda item: item.name,
    )
    resolution = 4096
    uv_record = make_atlas(props_objects, resolution)
    by_name = {item["object"]: item for item in uv_record["objects"]}
    repair_names = [
        "Display baguette 1-long-loaf",
        "Display baguette 1-diagonal-score-2",
        "Display baguette 1-diagonal-score-3",
        "Display baguette 3-diagonal-score-0",
    ]
    depsgraph = bpy.context.evaluated_depsgraph_get()
    repair_records = []
    for name in repair_names:
        obj = bpy.data.objects[name]
        if obj.modifiers:
            evaluated = obj.evaluated_get(depsgraph)
            obj.data = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True, depsgraph=depsgraph)
            obj.modifiers.clear()
        uv = project_uv(obj)
        safe_name = name.lower().replace(" ", "-")
        image = new_image(f"Repair_{safe_name}", TEX / f"repair-{safe_name}.png", 512)
        bake_record = bake([obj], image, indirect=True)
        item = by_name[name]
        values = np.empty(len(uv.data) * 2, dtype=np.float32)
        uv.data.foreach_get("uv", values)
        coords = values.reshape((-1, 2))
        minimum = coords.min(axis=0)
        maximum = coords.max(axis=0)
        extent = maximum - minimum
        for axis in range(2):
            if extent[axis] > 1e-8:
                coords[:, axis] = (coords[:, axis] - minimum[axis]) / extent[axis]
            else:
                coords[:, axis] = 0.5
        grid = uv_record["grid"][0]
        margin = 4.0 / resolution
        cell = np.array([item["tile_column"] / grid, item["tile_row"] / grid], dtype=np.float32)
        coords = cell + margin + coords * (1.0 / grid - 2.0 * margin)
        uv.data.foreach_set("uv", coords.ravel())
        item["uv_bounds"] = [coords.min(axis=0).tolist(), coords.max(axis=0).tolist()]
        item["uv_repaired_by_smart_project"] = True
        item["repair_texture"] = f"textures/repair-{safe_name}.png"
        bake_record["object"] = name
        bake_record["repair_texture"] = item["repair_texture"]
        repair_records.append(bake_record)
    atlas = load_image(TEX / "props-diffuse.png")
    atlas_rgba = pixels(atlas)
    grid = uv_record["grid"][0]
    for bake_record in repair_records:
        name = bake_record["object"]
        item = by_name[name]
        image = bpy.data.images.load(str(ROOT / "build" / "joker-street" / "photoreal" / "shops" / "bakery-d" / "baked" / bake_record["repair_texture"].replace("textures/", "textures/")), check_existing=False)
        x0 = math.floor(item["tile_column"] * resolution / grid)
        x1 = math.floor((item["tile_column"] + 1) * resolution / grid)
        y0 = math.floor(item["tile_row"] * resolution / grid)
        y1 = math.floor((item["tile_row"] + 1) * resolution / grid)
        image.scale(x1 - x0, y1 - y0)
        repaired = pixels(image)
        atlas_rgba[y0:y1, x0:x1] = repaired
    atlas.pixels.foreach_set(np.ascontiguousarray(atlas_rgba, dtype=np.float32).ravel())
    atlas.update()
    atlas.save()
    atlas_stats = statistics(atlas_rgba, uv_record)
    props_material = baked_material("props", atlas)
    assign_materials(props_objects, props_material)
    export_record = export_group("props", props_objects)
    if export_record["triangles"] != 27796:
        raise RuntimeError(f"Repaired props geometry changed: {export_record['triangles']}")
    for group, (collection_name, group_resolution) in GROUPS.items():
        if group == "props":
            continue
        objects = [obj for obj in bpy.data.collections[collection_name].objects if obj.type == "MESH"]
        if group == "architecture":
            project_uv(bpy.data.objects["Complete plaster ceiling"])
        make_atlas(objects, group_resolution)
        material = baked_material(group, load_image(TEX / f"{group}-diffuse.png"))
        assign_materials(objects, material)
    preview_records = []
    scene.cycles.samples = 8
    for camera_name, filename, dimensions in [
        ("Camera-main-interior", "preview.png", [1200, 860]),
        ("Camera-bread-display-detail", "preview-detail.png", [1100, 825]),
    ]:
        scene.camera = bpy.data.objects[camera_name]
        scene.render.resolution_x = dimensions[0]
        scene.render.resolution_y = dimensions[1]
        scene.render.resolution_percentage = 100
        scene.render.filepath = str(OUT / filename)
        bpy.ops.render.render(write_still=True)
        preview_records.append({"path": filename, "camera": camera_name, "resolution": dimensions, "samples": 8})
    final_hashes = {str(path.relative_to(ROOT)): sha256(path) for path in source_paths}
    if final_hashes != source_hashes:
        raise RuntimeError("Repair changed an unbaked source")
    receiver = next(item for item in report["receivers"] if item["name"] == "props")
    receiver.update(export_record)
    receiver["uv"] = uv_record
    receiver["bake"]["statistics"] = atlas_stats
    receiver["texture"].update(file_record(TEX / "props-diffuse.png"))
    receiver["texture"]["resolution"] = [resolution, resolution]
    report["previews"] = preview_records
    report["status"] = "complete_pending_visual_inspection"
    report["visual_inspection"] = {"status": "PENDING", "method": "ReadMediaFile required after black-tile repair"}
    report["props_black_tile_repair"] = {
        "objects": repair_names,
        "reason": "Four display baguette objects showed black or incorrect UV-mapped color in the preview; fresh per-object Smart Project and real Cycles rebake restored valid mapped color",
        "bake_type": "DIFFUSE COLOR DIRECT INDIRECT",
        "samples": SAMPLES,
        "repair_texture_resolution": [512, 512],
        "preview_samples": 8,
        "bakes": repair_records,
        "elapsed_seconds": round(time.perf_counter() - started, 3),
    }
    report["source_preservation"]["sha256_after"] = final_hashes
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"PROPS_REPAIR_OK {report['props_black_tile_repair']['elapsed_seconds']}s", flush=True)


def repair_architecture_uv():
    started = time.perf_counter()
    report_path = OUT / "report.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    source_paths = [SOURCE_BLEND] + [SOURCE_DIR / "glb" / f"{name}.glb" for name in [*GROUPS, "collision"]]
    source_hashes = {str(path.relative_to(ROOT)): sha256(path) for path in source_paths}
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE_BLEND))
    configure_repair_scene()
    project_uv(bpy.data.objects["Complete plaster ceiling"])
    objects = sorted(
        [obj for obj in bpy.data.collections["01_ARCHITECTURE"].objects if obj.type == "MESH"],
        key=lambda item: item.name,
    )
    uv_record = make_atlas(objects, 4096)
    image = load_image(TEX / "architecture-diffuse.png")
    material = baked_material("architecture", image)
    assign_materials(objects, material)
    export_record = export_group("architecture", objects)
    if export_record["triangles"] != 12016:
        raise RuntimeError(f"Architecture UV repair changed geometry: {export_record['triangles']}")
    final_hashes = {str(path.relative_to(ROOT)): sha256(path) for path in source_paths}
    if final_hashes != source_hashes:
        raise RuntimeError("Architecture UV repair changed an unbaked source")
    receiver = next(item for item in report["receivers"] if item["name"] == "architecture")
    receiver.update(export_record)
    receiver["uv"] = uv_record
    report["source_preservation"]["sha256_after"] = final_hashes
    report["architecture_uv_repair"] = {
        "object": "Complete plaster ceiling",
        "reason": "Resume must preserve the Smart Project layout used by the actual architecture bake",
        "new_bake_performed": False,
        "texture_unchanged": True,
        "elapsed_seconds": round(time.perf_counter() - started, 3),
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"ARCHITECTURE_UV_REPAIR_OK {export_record}", flush=True)


def main():
    started = time.perf_counter()
    OUT.mkdir(parents=True, exist_ok=True)
    TEX.mkdir(parents=True, exist_ok=True)
    if OUT.parent != SOURCE_DIR:
        raise RuntimeError("Unsafe output path")
    source_paths = [SOURCE_BLEND] + [SOURCE_DIR / "glb" / f"{name}.glb" for name in [*GROUPS, "collision"]]
    source_hashes = {str(path.relative_to(ROOT)): sha256(path) for path in source_paths}
    original_glb = {name: glb_stats(SOURCE_DIR / "glb" / f"{name}.glb") for name in GROUPS}
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE_BLEND))
    scene = bpy.context.scene
    original_lighting = lighting_record(scene)
    scene.render.engine = "CYCLES"
    preferences = bpy.context.preferences.addons["cycles"].preferences
    preferences.compute_device_type = "METAL"
    preferences.get_devices()
    gpu_devices = [device for device in preferences.devices if device.type == "METAL"]
    if not gpu_devices:
        raise RuntimeError("Cycles Metal GPU is unavailable")
    for device in preferences.devices:
        device.use = device.type == "METAL"
    scene.cycles.device = "GPU"
    scene.cycles.samples = SAMPLES
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_use_gpu = False
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 8
    scene.cycles.seed = 0
    scene.cycles.use_animated_seed = False
    scene.render.use_persistent_data = True
    scene.render.bake.target = "IMAGE_TEXTURES"
    scene.render.bake.use_selected_to_active = False
    scene.render.bake.use_cage = False
    scene.render.bake.use_clear = True
    scene.render.bake.margin = 8
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 50
    background = scene.world.node_tree.nodes.get("Background")
    background.inputs["Color"].default_value = (0.78, 0.74, 0.68, 1.0)
    background.inputs["Strength"].default_value = 0.85
    collision_objects = list(bpy.data.collections["05_COLLISION_PROXIES"].objects)
    for obj in collision_objects:
        obj.hide_render = True
    evidence = indirect_evidence(scene)
    receivers = []
    images = {}
    for group, (collection_name, resolution) in GROUPS.items():
        objects = sorted(
            [obj for obj in bpy.data.collections[collection_name].objects if obj.type == "MESH"],
            key=lambda item: item.name,
        )
        source_objects = objects
        uv_record = make_atlas(source_objects, resolution)
        texture_path = TEX / f"{group}-diffuse.png"
        reuse_texture = RESUME and texture_path.exists()
        objects = source_objects if reuse_texture else join_opaque(source_objects, group)
        glass_names = [obj.name for obj in objects if any(slot and slot.name == GLASS for slot in obj.data.materials)]
        uv_record["bake_excluded_objects"] = [] if reuse_texture and group == "architecture" else glass_names
        if reuse_texture:
            image = load_image(texture_path)
            bake_record = {
                "type": "DIFFUSE", "actual_pass_filter": ["COLOR", "DIRECT", "INDIRECT"],
                "direct": True, "indirect": True, "color": True, "emit": False,
                "samples": SAMPLES, "seconds": None, "reused_existing_bake": True,
                "statistics": statistics(pixels(image), uv_record),
            }
            print(f"BAKE_REUSE {group}", flush=True)
        else:
            image = new_image(f"{group}_diffuse", texture_path, resolution)
            bake_objects = [obj for obj in objects if obj.name not in glass_names]
            bake_record = bake(bake_objects, image, uv_record=uv_record, indirect=True)
        images[group] = image
        material = baked_material(group, image)
        glass_objects = assign_materials(objects, material)
        export_record = export_group(group, objects)
        source_triangles = original_glb[group][0]
        if export_record["triangles"] != source_triangles:
            raise RuntimeError(f"Geometry changed for {group}: {source_triangles} -> {export_record['triangles']}")
        receivers.append({
            "name": group,
            "collection": collection_name,
            **export_record,
            "source_mesh_objects": len(source_objects),
            "opaque_objects_joined_for_bake": True,
            "source_triangle_count": source_triangles,
            "geometry_unchanged_from_source_glb": True,
            "texture": {
                "path": f"textures/{group}-diffuse.png",
                "resolution": [resolution, resolution],
                "format": "PNG RGBA8 sRGB; valid texels contain Cycles linear lighting saved through sRGB",
                **file_record(TEX / f"{group}-diffuse.png"),
            },
            "bake": bake_record,
            "uv": uv_record,
            "output_mapping": "All opaque source material slots map to one group material: UVMap/TEXCOORD_0 -> group DIFFUSE texture -> Principled Emission Color strength 1; Base Color black, metallic 0, roughness 1. GLB embeds JPEG quality 92 conversion of the same pixels; standalone PNG is lossless.",
            "preserved_glass_objects": glass_objects,
        })
        print(f"GROUP_OK {group} {export_record}", flush=True)
    collision_output = OUT / "collision.glb"
    shutil.copyfile(SOURCE_DIR / "glb" / "collision.glb", collision_output)
    collision_triangles, collision_bytes, _ = glb_stats(collision_output)
    if sha256(collision_output) != sha256(SOURCE_DIR / "glb" / "collision.glb"):
        raise RuntimeError("Collision interface changed")
    preview_records = []
    for camera_name, filename, dimensions in [
        ("Camera-main-interior", "preview.png", [1200, 860]),
        ("Camera-bread-display-detail", "preview-detail.png", [1100, 825]),
    ]:
        scene.camera = bpy.data.objects[camera_name]
        scene.render.resolution_x = dimensions[0]
        scene.render.resolution_y = dimensions[1]
        scene.render.resolution_percentage = 100
        scene.render.filepath = str(OUT / filename)
        bpy.ops.render.render(write_still=True)
        preview_records.append({"path": filename, "camera": camera_name, "resolution": dimensions, "samples": SAMPLES})
    final_hashes = {str(path.relative_to(ROOT)): sha256(path) for path in source_paths}
    if final_hashes != source_hashes:
        raise RuntimeError("An unbaked master or source GLB changed")
    report = {
        "title": "bakery-d real Cycles DIFFUSE COLOR DIRECT INDIRECT bake",
        "status": "complete_pending_visual_inspection",
        "source_master": str(SOURCE_BLEND.relative_to(ROOT)),
        "source_preservation": {
            "unbaked_master_and_source_glbs_unchanged": True,
            "sha256_before": source_hashes,
            "sha256_after": final_hashes,
        },
        "operation_constraints": "Local Blender background Cycles only; no editor, MCP, CDP, internal interface, generation service, or paid credits used. All generated files are under baked/.",
        "bake": {
            "engine": "Cycles Metal GPU",
            "compute_device_type": preferences.compute_device_type,
            "enabled_devices": [device.name for device in preferences.devices if device.use],
            "blender_version": bpy.app.version_string,
            "samples_per_bake": SAMPLES,
            "adaptive_sampling": False,
            "denoising": "OpenImageDenoise CPU",
            "type": "DIFFUSE",
            "pass_filter": ["COLOR", "DIRECT", "INDIRECT"],
            "target": "IMAGE_TEXTURES",
            "selected_to_active": False,
            "ao_pass_used": False,
            "vertex_color_substitute_used": False,
            "margin_pixels": 8,
            "margin_type": "EXTEND",
            "max_bounces": scene.cycles.max_bounces,
            "diffuse_bounces": scene.cycles.diffuse_bounces,
            "glossy_bounces": scene.cycles.glossy_bounces,
            "transmission_bounces": scene.cycles.transmission_bounces,
            "transparent_max_bounces": scene.cycles.transparent_max_bounces,
            "seed": scene.cycles.seed,
            "emission_pass": False,
            "glossy_and_transmission_passes": False,
        },
        "lighting": {"original": original_lighting, "baked": lighting_record(scene)},
        "indirect_light_evidence": evidence,
        "receivers": receivers,
        "collision": {
            "file": "collision.glb",
            "triangles": collision_triangles,
            "bytes": collision_bytes,
            "sha256": sha256(collision_output),
            "source_sha256": sha256(SOURCE_DIR / "glb" / "collision.glb"),
            "byte_identical_to_source": True,
            "interface_unchanged": True,
        },
        "previews": preview_records,
        "preview_display": "Baked opaque materials use emission-only color with black PBR base and emission sampling disabled for preview; this shows stored DIFFUSE lighting without applying direct light twice. Transparent source glass remains.",
        "budgets": {
            "maximum_triangles_per_baked_glb": MAX_TRIANGLES,
            "maximum_bytes_per_baked_glb": MAX_BYTES,
            "all_four_baked_glbs_passed": all(item["budget_passed"] for item in receivers),
        },
        "visual_inspection": {"status": "PENDING", "method": "ReadMediaFile required after script completion"},
        "limitations": [
            "Lighting is fixed to the recorded warm 0.85 environment and existing nine lights; moving geometry or changing lights requires rebaking.",
            "DIFFUSE excludes glossy reflections, transmission and emission. Clear cabinet/window/door glass retains source alpha/transmission so bread remains visible and is excluded as a new-bake receiver; it remains in the scene for transmission and occlusion.",
            "Opaque GLB materials intentionally use baked emission with black base color. Runtime integration must not add another diffuse direct-light term or lighting will be doubled.",
            "Each object has a dedicated UV tile of at least 256x256 pixels, but tiny bread scoring, thin frames and microtexture can still soften at 32 samples with denoising. No normal or roughness maps were baked.",
            "Opaque objects are joined after applying modifiers for new bakes; resumed textures are exported on original objects with modifiers applied. Source object-to-tile mapping and triangle counts are retained. Glass objects remain separate.",
            "Collision proxies were neither baked nor remodeled; collision.glb is byte-identical to the source. No destination runtime import, navigation or interaction acceptance was performed.",
            "The unbaked blend and all source GLBs remain unchanged; no baked blend is saved and no official editor/runtime acceptance is claimed.",
        ],
        "elapsed_seconds": round(time.perf_counter() - started, 3),
    }
    (OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"BAKE_PIPELINE_OK {report['elapsed_seconds']}s", flush=True)


if __name__ == "__main__":
    if "--repair-props" in sys.argv:
        repair_props()
    elif "--repair-architecture-uv" in sys.argv:
        repair_architecture_uv()
    else:
        main()
