import bpy
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import time
import traceback

import numpy as np
from mathutils import Euler, Vector

REPO = Path(__file__).resolve().parents[1]
OUTPUT_DIR = REPO / "build/fresh-world/baked-stadium"
MAP_PATH = OUTPUT_DIR / "map-final-source.glb"
RESOLUTION = 2048
START_TIME = time.perf_counter()
STAND_KEYS = ["stand-grand-north", "stand-grand-south", "stand-grand-west", "stand-grand-east"]


def relative(path):
    return os.path.relpath(str(path), str(REPO))


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_record(path):
    path = Path(path)
    return {"path": relative(path), "bytes": path.stat().st_size, "sha256": sha256(path)}


def bounds(objects):
    points = [obj.matrix_world @ Vector(corner) for obj in objects if obj.type == "MESH" for corner in obj.bound_box]
    minimum = [min(point[i] for point in points) for i in range(3)]
    maximum = [max(point[i] for point in points) for i in range(3)]
    return {"min_blender": minimum, "max_blender": maximum, "dimensions_blender": [maximum[i] - minimum[i] for i in range(3)]}


def output_files():
    return [file_record(path) for path in sorted(OUTPUT_DIR.iterdir()) if path.is_file() and path.name != "settings.json"]


previous = json.loads((OUTPUT_DIR / "settings-black-band.json").read_text(encoding="utf-8"))
settings = copy.deepcopy(previous)
settings["operation"] = "Blender Cycles map black-band repair with separate line and surface UV atlases; stands unchanged; no editor or CLI operations"
settings["status"] = "running"
settings["started_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
settings["previous_settings"] = relative(OUTPUT_DIR / "settings-black-band.json")
settings["previous_map_output"] = relative(OUTPUT_DIR / "map-black-band-baked.glb")
settings.pop("completed_at", None)
settings.pop("total_seconds", None)
settings.pop("preview", None)
settings.pop("broadcast_preview", None)
settings["operation"] = "Blender Cycles per-mesh map UV and bake targets for black-band repair; stands unchanged; no editor or CLI operations"
settings["black_band_diagnosis"] = {
    "root_cause": "The shared multi-object atlas underresolved thin geometry and produced black baked texels on field tops. Midfield/touchline top islands were only 0.55 pixels wide at 2048px; central field strips were 33.68 pixels wide and still contained black samples in the shared target. A single-mesh control atlas produced continuous field color.",
    "affected_meshes": ["Mesh_2 field strips", "Mesh_3 alternating strips", "Mesh_4 line geometry"],
    "affected_source_polygon_indices": [27, 39, 51],
    "old_line_top_uv_width_pixels": 0.55,
    "old_shared_field_top_uv_width_pixels": 33.68,
    "old_midfield_line_baked_rgb": [0.0, 0.0, 0.0],
    "uv_overlap_tests": "SAT triangle tests found zero positive-area UV overlaps between the four surface objects and zero internal overlaps in Mesh_2, Mesh_3 and Mesh_4; overlap is not claimed as the cause.",
    "denoise_control": "Single-mesh raw and denoised control bakes were identical and continuous; disabling denoise is not the fix.",
    "normals": "Affected top normals point +Z; no normal reversal was found.",
    "geometry": "The 15 adjacent field strips have their top at Z=0. The green buffer top is Z=-0.01 and base top is Z=-0.06. Geometry and source colors are retained.",
    "fix": "Each of the five map mesh objects receives its own 2048px UV atlas and Cycles bake target. All targets retain DIFFUSE COLOR/DIRECT/INDIRECT, 32 samples and 6 diffuse bounces.",
}
stand_paths = [OUTPUT_DIR / f"{key}-baked.glb" for key in STAND_KEYS] + [OUTPUT_DIR / f"{key}-diffuse.png" for key in STAND_KEYS]
settings["preserved_stand_outputs"] = [{"path": relative(path), "sha256_before": sha256(path)} for path in stand_paths]
previous_receivers = {record["key"]: record for record in previous["receivers"]}
map_record = copy.deepcopy(previous_receivers["map"])
for key in ("bake_seconds", "surface_bake_seconds", "line_bake_seconds", "image_statistics", "line_image_statistics", "export_seconds", "material_output", "glb", "line_texture", "critical_line_uv_width_pixels_after", "per_mesh_bakes", "texture_assignments"):
    map_record.pop(key, None)
map_record["status"] = "imported"
map_record["uv0_generated"] = False
settings["receivers"] = [map_record] + [copy.deepcopy(previous_receivers[key]) for key in STAND_KEYS]
for record in settings["receivers"][1:]:
    record["status"] = "reused_pending_verification"


def write_settings():
    settings["outputs"] = output_files()
    settings["elapsed_seconds_so_far"] = round(time.perf_counter() - START_TIME, 3)
    temporary = OUTPUT_DIR / "settings.json.tmp"
    temporary.write_text(json.dumps(settings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(OUTPUT_DIR / "settings.json")


def replace_map():
    collection = bpy.data.collections["RECEIVER_map"]
    for obj in list(collection.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.collections.remove(collection)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(MAP_PATH))
    imported = set(bpy.data.objects) - before
    collection = bpy.data.collections.new("RECEIVER_map")
    bpy.context.scene.collection.children.link(collection)
    for obj in imported:
        for old in list(obj.users_collection):
            old.objects.unlink(obj)
        collection.objects.link(obj)
    bpy.context.view_layer.update()
    meshes = [obj for obj in collection.objects if obj.type == "MESH"]
    dimensions = bounds(meshes)["dimensions_blender"]
    if len(meshes) != 5 or abs(dimensions[0] - 156.0) > 0.05 or abs(dimensions[1] - 116.0) > 0.05:
        raise RuntimeError(f"Unexpected map geometry: {len(meshes)} meshes, {dimensions}")
    lines = [obj for obj in meshes if obj.name.startswith("Mesh_4")]
    surfaces = [obj for obj in meshes if obj not in lines]
    if len(lines) != 1 or len(surfaces) != 4:
        raise RuntimeError(f"Cannot separate line and surface receivers: {[obj.name for obj in meshes]}")
    map_record["local_bounds"] = bounds(meshes)
    map_record["placed_bounds"] = copy.deepcopy(map_record["local_bounds"])
    map_record["components"] = [{"name": obj.name, "dimensions_blender": list(obj.dimensions)} for obj in meshes]
    map_record["mesh_count"] = len(meshes)
    map_record["vertex_count"] = sum(len(obj.data.vertices) for obj in meshes)
    map_record["polygon_count"] = sum(len(obj.data.polygons) for obj in meshes)
    map_record["material_count"] = len({material.name for obj in meshes for material in obj.data.materials if material})
    return collection, surfaces, lines


def smart_uv(objects):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        if not obj.data.uv_layers:
            obj.data.uv_layers.new(name="UV0")
        else:
            obj.data.uv_layers[0].name = "UV0"
        obj.data.uv_layers.active_index = 0
        obj.data.uv_layers[0].active_render = True
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.003, area_weight=0.0, correct_aspect=True, scale_to_bounds=True)
    bpy.ops.object.mode_set(mode="OBJECT")


def generate_uv0(objects):
    started = time.perf_counter()
    for obj in objects:
        smart_uv([obj])
    line = next(obj for obj in objects if obj.name.startswith("Mesh_4"))
    uv = line.data.uv_layers["UV0"].data
    widths = []
    for polygon in line.data.polygons:
        if polygon.normal.z < 0.9:
            continue
        xs = [line.data.vertices[index].co.x for index in polygon.vertices]
        ys = [line.data.vertices[index].co.y for index in polygon.vertices]
        if max(xs) - min(xs) < 0.2 and max(ys) - min(ys) > 60.0:
            uvs = [uv[index].uv for index in polygon.loop_indices]
            widths.append((max(item.x for item in uvs) - min(item.x for item in uvs)) * RESOLUTION)
    if not widths or min(widths) < 3.0:
        raise RuntimeError(f"Critical line UV islands remain underresolved: {widths}")
    map_record["critical_line_uv_width_pixels_after"] = widths
    map_record["uv0_generated"] = all(obj.data.uv_layers.get("UV0") for obj in objects)
    map_record["uv_seconds"] = round(time.perf_counter() - started, 3)
    map_record["status"] = "per_mesh_uv_atlases_ready"
    print("PER-MESH UV VERIFIED", widths, flush=True)


def make_image(name, filename):
    image = bpy.data.images.new(name, width=RESOLUTION, height=RESOLUTION, alpha=False, float_buffer=False)
    image.colorspace_settings.name = "sRGB"
    image.file_format = "PNG"
    image.filepath_raw = str(OUTPUT_DIR / filename)
    return image


def attach_target(objects, image):
    materials = {material for obj in objects for material in obj.data.materials if material}
    for material in materials:
        material.use_nodes = True
        node = material.node_tree.nodes.new("ShaderNodeTexImage")
        node.name = "BakedDiffuseTarget"
        node.image = image
        node.location = (-600, 200)
        material.node_tree.nodes.active = node
    return materials


def image_statistics(path):
    validation = bpy.data.images.load(str(path), check_existing=False)
    values = np.empty(RESOLUTION * RESOLUTION * 4, dtype=np.float32)
    validation.pixels.foreach_get(values)
    rgb = values.reshape((-1, 4))[:, :3]
    stats = {"minimum_channel": float(rgb.min()), "maximum_channel": float(rgb.max()), "mean_channel": float(rgb.mean()), "standard_deviation": float(rgb.std())}
    stats["nonblack_verified"] = bool(stats["maximum_channel"] > 0.02 and stats["mean_channel"] > 0.005 and stats["standard_deviation"] > 0.001)
    bpy.data.images.remove(validation)
    if not stats["nonblack_verified"]:
        raise RuntimeError(f"Black bake rejected for {path}: {stats}")
    return stats


def bake_group(label, objects, image, materials):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    for material in materials:
        material.node_tree.nodes.active = material.node_tree.nodes["BakedDiffuseTarget"]
    map_record["status"] = f"baking_{label}"
    write_settings()
    print(f"BAKE START {label}", flush=True)
    started = time.perf_counter()
    result = bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR", "DIRECT", "INDIRECT"}, use_clear=True, margin=16, margin_type="EXTEND", use_selected_to_active=False)
    if "FINISHED" not in result:
        raise RuntimeError(f"{label} bake failed: {result}")
    image.save()
    image.pack()
    seconds = round(time.perf_counter() - started, 3)
    stats = image_statistics(OUTPUT_DIR / f"map-{label}.png")
    print(f"BAKE DONE {label} {seconds}s {stats}", flush=True)
    return seconds, stats


def connect_baked(material, image):
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    principled = next(node for node in nodes if node.type == "BSDF_PRINCIPLED")
    texture = nodes["BakedDiffuseTarget"]
    texture.image = image
    for socket_name in ("Base Color", "Emission Color"):
        for link in list(principled.inputs[socket_name].links):
            links.remove(link)
        links.new(texture.outputs["Color"], principled.inputs[socket_name])
    principled.inputs["Emission Strength"].default_value = 1.0


def restore_baked_stands():
    for key in STAND_KEYS:
        collection = bpy.data.collections[f"RECEIVER_{key}"]
        for obj in list(collection.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(OUTPUT_DIR / f"{key}-baked.glb"))
        imported = set(bpy.data.objects) - before
        for obj in imported:
            for old in list(obj.users_collection):
                old.objects.unlink(obj)
            collection.objects.link(obj)
        roots = [obj for obj in imported if obj.parent not in imported]
        record = next(record for record in settings["receivers"] if record["key"] == key)
        roots[0].matrix_world = Euler((0.0, 0.0, math.radians(record["unity_y_rotation_degrees"])), "XYZ").to_matrix().to_4x4()
        roots[0].location = record["blender_position"]
        record["preview_geometry"] = "existing baked GLB reimported unchanged after map GI bake; original source stand participated in GI"
    bpy.context.view_layer.update()


def export_map(collection):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in collection.objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = next(obj for obj in collection.objects if obj.type == "MESH")
    started = time.perf_counter()
    result = bpy.ops.export_scene.gltf(filepath=str(OUTPUT_DIR / "map-baked.glb"), export_format="GLB", use_selection=True, export_apply=True, export_texcoords=True, export_normals=True, export_materials="EXPORT", export_image_format="AUTO", export_yup=True, export_extras=True, export_cameras=False, export_lights=False)
    if "FINISHED" not in result:
        raise RuntimeError(f"Map export failed: {result}")
    map_record["glb"] = relative(OUTPUT_DIR / "map-baked.glb")
    map_record["export_seconds"] = round(time.perf_counter() - started, 3)


def create_camera(name, location, target, lens):
    data = bpy.data.cameras.new(name)
    camera = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(camera)
    camera.location = location
    camera.rotation_euler = (Vector(target) - camera.location).to_track_quat("-Z", "Y").to_euler()
    data.lens = lens
    data.clip_end = 1000.0
    return camera


def render_camera(camera, filename, resolution):
    scene = bpy.context.scene
    scene.camera = camera
    scene.render.resolution_x = resolution[0]
    scene.render.resolution_y = resolution[1]
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(OUTPUT_DIR / filename)
    scene.cycles.samples = 48
    started = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    return {"path": relative(OUTPUT_DIR / filename), "resolution": resolution, "samples": 48, "seconds": round(time.perf_counter() - started, 3), "camera_location": list(camera.location), "camera_lens": camera.data.lens}


def main():
    bpy.ops.wm.open_mainfile(filepath=str(OUTPUT_DIR / "stadium-source.blend"))
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 32
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 6
    scene.render.use_persistent_data = True
    collection, surfaces, lines = replace_map()
    objects = surfaces + lines
    bpy.ops.wm.save_as_mainfile(filepath=str(OUTPUT_DIR / "stadium-source.blend"))
    generate_uv0(objects)
    labels = {"Mesh_0": "base", "Mesh_1": "buffer", "Mesh_2": "diffuse", "Mesh_3": "alternate", "Mesh_4": "lines"}
    completed = {"base": 178.478, "buffer": 105.245, "diffuse": 182.753}
    settings["resume"] = {"completed_images_reused": completed, "reason": "The first per-mesh run reached its 600-second process limit after completing these three real GI bakes; UV generation is deterministic and repeated before loading their images."}
    targets = []
    for obj in objects:
        label = next(value for prefix, value in labels.items() if obj.name.startswith(prefix))
        if label in completed:
            image = bpy.data.images.load(str(OUTPUT_DIR / f"map-{label}.png"), check_existing=False)
            image.pack()
        else:
            image = make_image(f"map-{label}-baked", f"map-{label}.png")
        materials = attach_target([obj], image)
        targets.append((obj, label, image, materials))
    map_record["texture"] = relative(OUTPUT_DIR / "map-diffuse.png")
    map_record["line_texture"] = relative(OUTPUT_DIR / "map-lines.png")
    map_record["texture_resolution"] = [RESOLUTION, RESOLUTION]
    map_record["line_texture_resolution"] = [RESOLUTION, RESOLUTION]
    map_record["texture_assignments"] = [{"mesh": obj.name, "texture": relative(OUTPUT_DIR / f"map-{label}.png")} for obj, label, image, materials in targets]
    bake_records = []
    for obj, label, image, materials in targets:
        if label in completed:
            seconds = completed[label]
            stats = image_statistics(OUTPUT_DIR / f"map-{label}.png")
        else:
            seconds, stats = bake_group(label, [obj], image, materials)
        bake_records.append({"mesh": obj.name, "texture": relative(OUTPUT_DIR / f"map-{label}.png"), "seconds": seconds, "resumed_from_completed_bake": label in completed, "image_statistics": stats})
        if label == "diffuse":
            map_record["image_statistics"] = stats
        if label == "lines":
            map_record["line_image_statistics"] = stats
    map_record["per_mesh_bakes"] = bake_records
    map_record["bake_seconds"] = round(sum(record["seconds"] for record in bake_records), 3)
    for obj, label, image, materials in targets:
        for material in materials:
            connect_baked(material, image)
    map_record["material_output"] = {"base_color": "one dedicated baked PNG texture per map mesh", "emission_color": "same baked textures", "emission_strength": 1.0, "roughness": "preserved from each source material"}
    restore_baked_stands()
    export_map(collection)
    bpy.ops.object.select_all(action="DESELECT")
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(OUTPUT_DIR / "stadium-baked.blend"))
    overview = create_camera("StadiumPreviewCamera", (150.0, -180.0, 150.0), (0.0, 0.0, 2.0), 43.0)
    broadcast = create_camera("BroadcastPreviewCamera", (65.0, -80.0, 52.0), (0.0, 4.0, 0.0), 40.0)
    settings["preview"] = render_camera(overview, "preview.png", [1500, 1000])
    settings["broadcast_preview"] = render_camera(broadcast, "preview-broadcast.png", [1500, 900])
    map_record["status"] = "complete_black_band_uv_repair_verified"
    for record in settings["receivers"][1:]:
        record["status"] = "complete_reused_unchanged"
    for record in settings["preserved_stand_outputs"]:
        record["sha256_after"] = sha256(REPO / record["path"])
        record["unchanged_verified"] = record["sha256_after"] == record["sha256_before"]
        if not record["unchanged_verified"]:
            raise RuntimeError(f"Stand output changed: {record['path']}")
    for source in settings["source_files"]:
        source["unchanged_verified"] = sha256(REPO / source["path"]) == source["sha256"]
    settings["status"] = "complete"
    settings["completed_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    settings["total_seconds"] = round(time.perf_counter() - START_TIME, 3)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUTPUT_DIR / "stadium-baked.blend"))
    write_settings()
    print(f"BLACK BAND REPAIR COMPLETE {settings['total_seconds']}s", flush=True)


try:
    main()
except Exception as error:
    settings["status"] = "failed"
    settings["error"] = str(error)
    settings["traceback"] = traceback.format_exc()
    write_settings()
    print(traceback.format_exc(), flush=True)
    raise
