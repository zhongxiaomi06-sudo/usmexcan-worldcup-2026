import bpy
import hashlib
import json
import os
from pathlib import Path
import time

import numpy as np
from mathutils import Vector
from mathutils.geometry import barycentric_transform

REPO = Path(__file__).resolve().parents[1]
OUTPUT_DIR = REPO / "build/fresh-world/baked-stadium"
STARTED = time.perf_counter()
BAKE_TIMES = {"base": 178.478, "buffer": 105.245, "diffuse": 182.753, "alternate": 307.336, "lines": 65.45}


def relative(path):
    return os.path.relpath(str(path), str(REPO))


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_record(path):
    return {"path": relative(path), "bytes": path.stat().st_size, "sha256": sha256(path)}


def image_stats(path):
    image = bpy.data.images.load(str(path), check_existing=False)
    values = np.empty(2048 * 2048 * 4, dtype=np.float32)
    image.pixels.foreach_get(values)
    rgb = values.reshape((-1, 4))[:, :3]
    result = {"minimum_channel": float(rgb.min()), "maximum_channel": float(rgb.max()), "mean_channel": float(rgb.mean()), "standard_deviation": float(rgb.std())}
    result["nonblack_verified"] = bool(result["maximum_channel"] > 0.02 and result["mean_channel"] > 0.005 and result["standard_deviation"] > 0.001)
    bpy.data.images.remove(image)
    if not result["nonblack_verified"]:
        raise RuntimeError(f"Invalid image {path}: {result}")
    return result


settings = json.loads((OUTPUT_DIR / "settings.json").read_text(encoding="utf-8"))
settings["status"] = "finalizing_existing_bake_without_rebaking"
settings["operation"] = "Finalize previews and records from existing five per-mesh Cycles GI bakes; no rebake, no editor or CLI operations"
map_record = settings["receivers"][0]
bpy.ops.wm.open_mainfile(filepath=str(OUTPUT_DIR / "stadium-baked.blend"))
scene = bpy.context.scene
map_objects = [obj for obj in bpy.data.collections["RECEIVER_map"].objects if obj.type == "MESH"]
if len(map_objects) != 5:
    raise RuntimeError(f"Expected five map meshes, got {len(map_objects)}")
image_assignments = {}
for obj in map_objects:
    if not obj.data.uv_layers.get("UV0"):
        raise RuntimeError(f"Missing UV0 on {obj.name}")
    for material in obj.data.materials:
        target = material.node_tree.nodes.get("BakedDiffuseTarget")
        principled = next(node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
        if target is None or target.image is None:
            raise RuntimeError(f"Missing baked target on {obj.name}/{material.name}")
        for socket in ("Base Color", "Emission Color"):
            if not principled.inputs[socket].links or principled.inputs[socket].links[0].from_node != target:
                raise RuntimeError(f"Incorrect {socket} connection on {obj.name}/{material.name}")
        if principled.inputs["Emission Strength"].default_value != 1.0:
            raise RuntimeError(f"Incorrect emission strength on {obj.name}/{material.name}")
        image_assignments[obj.name] = target.image.name
if len(set(image_assignments.values())) != 5:
    raise RuntimeError(f"Map images are not independent: {image_assignments}")

bake_records = []
for assignment in map_record["texture_assignments"]:
    label = Path(assignment["texture"]).stem.removeprefix("map-")
    path = OUTPUT_DIR / f"map-{label}.png"
    bake_records.append({
        "mesh": assignment["mesh"],
        "texture": assignment["texture"],
        "seconds": BAKE_TIMES[label],
        "resumed_from_completed_bake": label in {"base", "buffer", "diffuse"},
        "image_statistics": image_stats(path),
    })
map_record["per_mesh_bakes"] = bake_records
map_record["bake_seconds"] = round(sum(BAKE_TIMES.values()), 3)
map_record["image_statistics"] = next(record["image_statistics"] for record in bake_records if record["texture"].endswith("map-diffuse.png"))
map_record["line_image_statistics"] = next(record["image_statistics"] for record in bake_records if record["texture"].endswith("map-lines.png"))

deps = bpy.context.evaluated_depsgraph_get()
spot_checks = []
for y in (10.0, 20.0):
    for x in (-0.3, -0.1, 0.0, 0.1, 0.3, 52.4, 52.5, 52.6):
        hit, location, normal, face, obj, matrix = scene.ray_cast(deps, Vector((x, y, 5.0)), Vector((0.0, 0.0, -1.0)), distance=10.0)
        if not hit or obj not in map_objects:
            raise RuntimeError(f"Unexpected spot-check hit at {x},{y}: {obj.name if obj else None}")
        polygon = obj.data.polygons[face]
        vertices = [obj.matrix_world @ obj.data.vertices[index].co for index in polygon.vertices[:3]]
        uv_data = obj.data.uv_layers["UV0"].data
        uvs = [Vector((*uv_data[index].uv, 0.0)) for index in polygon.loop_indices[:3]]
        uv = barycentric_transform(location, *vertices, *uvs)
        image = obj.data.materials[0].node_tree.nodes["BakedDiffuseTarget"].image
        width, height = image.size
        px = min(width - 1, max(0, int(uv.x * width)))
        py = min(height - 1, max(0, int(uv.y * height)))
        offset = (py * width + px) * 4
        rgb = list(image.pixels[offset:offset + 3])
        is_line = obj.name.startswith("Mesh_4")
        passed = min(rgb) > 0.3 if is_line else sum(rgb) / 3.0 > 0.02
        record = {"position_blender": [x, y], "mesh": obj.name, "image": image.name, "rgb": rgb, "passed": passed}
        spot_checks.append(record)
        if not passed:
            raise RuntimeError(f"Black-band spot check failed: {record}")
settings["black_band_spot_checks"] = spot_checks
print("SPOT CHECKS PASSED", len(spot_checks), flush=True)


def create_camera(name, location, target, lens):
    data = bpy.data.cameras.new(name)
    camera = bpy.data.objects.new(name, data)
    scene.collection.objects.link(camera)
    camera.location = location
    camera.rotation_euler = (Vector(target) - camera.location).to_track_quat("-Z", "Y").to_euler()
    data.lens = lens
    data.clip_end = 1000.0
    return camera


def render(camera, filename, resolution):
    scene.camera = camera
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 48
    scene.render.resolution_x = resolution[0]
    scene.render.resolution_y = resolution[1]
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(OUTPUT_DIR / filename)
    started = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    print("RENDERED", filename, round(time.perf_counter() - started, 3), flush=True)
    return {"path": relative(OUTPUT_DIR / filename), "resolution": resolution, "samples": 48, "seconds": round(time.perf_counter() - started, 3), "camera_location": list(camera.location), "camera_lens": camera.data.lens}


overview = create_camera("FinalOverviewCamera", (150.0, -180.0, 150.0), (0.0, 0.0, 2.0), 43.0)
broadcast = create_camera("FinalBroadcastCamera", (65.0, -80.0, 52.0), (0.0, 4.0, 0.0), 40.0)
settings["preview"] = render(overview, "preview.png", [1500, 1000])
settings["broadcast_preview"] = render(broadcast, "preview-broadcast.png", [1500, 900])
map_record["status"] = "complete_black_band_per_mesh_repair_verified"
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
settings["finalization_seconds"] = round(time.perf_counter() - STARTED, 3)
settings["total_seconds"] = round(map_record["bake_seconds"] + settings["preview"]["seconds"] + settings["broadcast_preview"]["seconds"], 3)
settings["timing_note"] = "total_seconds is the sum of five actual GI bakes and the two final preview renders; UV/export time and interrupted wall time are excluded. No GI bake was repeated during finalization."
bpy.ops.wm.save_as_mainfile(filepath=str(OUTPUT_DIR / "stadium-baked.blend"))
settings["outputs"] = [file_record(path) for path in sorted(OUTPUT_DIR.iterdir()) if path.is_file() and path.name != "settings.json"]
(OUTPUT_DIR / "settings.json").write_text(json.dumps(settings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("FINALIZATION COMPLETE", settings["total_seconds"], flush=True)
