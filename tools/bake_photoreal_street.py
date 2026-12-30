import argparse
import hashlib
import json
import math
import struct
import sys
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / "build" / "joker-street" / "photoreal" / "street"
OUT = SOURCE_DIR / "baked"
TEX = OUT / "textures"
OUT.mkdir(parents=True, exist_ok=True)
TEX.mkdir(parents=True, exist_ok=True)

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
parser = argparse.ArgumentParser()
parser.add_argument("--representative-only", action="store_true")
args = parser.parse_args(argv)

SOURCE_BLEND = SOURCE_DIR / "photoreal_street.blend"
SOURCE_GLBS = [SOURCE_DIR / f"{name}.glb" for name in ["road","highrise","balconies","street_furniture","vegetation"]]


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


source_hashes = {str(path.relative_to(ROOT)): sha256(path) for path in [SOURCE_BLEND] + SOURCE_GLBS}
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 48
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 8
scene.cycles.diffuse_bounces = 4
scene.cycles.glossy_bounces = 4
scene.cycles.transmission_bounces = 4
scene.render.bake.target = "IMAGE_TEXTURES"
scene.render.bake.use_selected_to_active = False
scene.render.bake.use_cage = False
scene.render.bake.use_clear = True
scene.render.bake.margin = 4
scene.render.bake.use_pass_direct = True
scene.render.bake.use_pass_indirect = True
scene.render.bake.use_pass_color = True
scene.render.bake.use_pass_diffuse = True
scene.render.bake.use_pass_glossy = False
scene.render.bake.use_pass_transmission = False
scene.render.bake.use_pass_emit = False
scene.render.bake.normal_space = "TANGENT"
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"
scene.render.image_settings.color_depth = "8"
scene.render.resolution_x = 1100
scene.render.resolution_y = 620
scene.render.resolution_percentage = 100


def select_only(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def replace_material_slots(mesh, materials):
    indices = [poly.material_index for poly in mesh.polygons]
    mesh.materials.clear()
    for mat in materials:
        mesh.materials.append(mat)
    for poly, index in zip(mesh.polygons, indices):
        poly.material_index = index


def prune_materials(obj):
    mesh = obj.data
    used = sorted({poly.material_index for poly in mesh.polygons})
    originals = [mesh.materials[index] for index in used]
    remap = {old: new for new, old in enumerate(used)}
    for poly in mesh.polygons:
        poly.material_index = remap[poly.material_index]
    replace_material_slots(mesh, originals)
    return originals


def importance_scale(obj, originals):
    factors = {}
    if obj.name == "road":
        factors = {"Surroundings": 0.12, "Marking": 1.8}
    if not factors:
        return []
    mesh = obj.data
    groups = {}
    for poly in mesh.polygons:
        mat_name = originals[poly.material_index].name
        factor = next((value for prefix, value in factors.items() if mat_name.startswith(prefix)), 1.0)
        if factor != 1.0:
            groups.setdefault(factor, set()).update(poly.vertices)
    originals_coords = [(index, mesh.vertices[index].co.copy()) for indices in groups.values() for index in indices]
    for factor, indices in groups.items():
        center = sum((mesh.vertices[index].co for index in indices), start=mesh.vertices[next(iter(indices))].co.copy() * 0.0) / len(indices)
        for index in indices:
            mesh.vertices[index].co = center + (mesh.vertices[index].co - center) * factor
    mesh.update()
    return originals_coords


def make_uv(obj, originals):
    mesh = obj.data
    flipped_markings = 0
    if obj.name == "road":
        for poly in mesh.polygons:
            if poly.normal.z < -0.5 and originals[poly.material_index].name.startswith("Marking"):
                poly.flip()
                flipped_markings += 1
        mesh.update()
    while mesh.uv_layers:
        mesh.uv_layers.remove(mesh.uv_layers[0])
    mesh.uv_layers.new(name="UVMap")
    mesh.uv_layers.active.name = "UVMap"
    mesh.uv_layers.active.active_render = True
    select_only(obj)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=0.00001)
    bpy.ops.object.mode_set(mode="OBJECT")
    changed = importance_scale(obj, originals)
    select_only(obj)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.001,
                             area_weight=0.0, correct_aspect=True, scale_to_bounds=True)
    bpy.ops.object.mode_set(mode="OBJECT")
    for index, co in changed:
        mesh.vertices[index].co = co
    mesh.update()
    uv = mesh.uv_layers.active
    coords = np.empty(len(uv.data) * 2, dtype=np.float32)
    uv.data.foreach_get("uv", coords)
    coords = coords.reshape((-1, 2))
    bounds = [coords.min(axis=0).tolist(), coords.max(axis=0).tolist()]
    if bounds[0][0] < -0.001 or bounds[0][1] < -0.001 or bounds[1][0] > 1.001 or bounds[1][1] > 1.001:
        raise RuntimeError(f"{obj.name}: UV0 is outside the 0-1 atlas")
    uv_area = 0.0
    mesh_area = 0.0
    for poly in mesh.polygons:
        mesh_area += poly.area
        points = [uv.data[index].uv.copy() for index in poly.loop_indices]
        for i in range(1, len(points)-1):
            a, b, c = points[0], points[i], points[i+1]
            uv_area += abs((b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x))*0.5
    density = math.sqrt(uv_area / mesh_area) * 2048 if mesh_area else 0.0
    return {
        "name": "UVMap",
        "channel": "UV0",
        "method": "Coincident vertices welded, then Blender Smart Project; non-overlapping packed islands, 66 degree split, 0.001 normalized island margin",
        "bounds": bounds,
        "mean_texels_per_meter_at_gi_resolution": density,
        "upward_marking_normal_corrections": flipped_markings,
        "road_allocation": "Surroundings reduced and road markings enlarged only during UV packing; original geometry restored before baking." if obj.name == "road" else "Uniform Smart Project allocation."
    }


def new_image(name, resolution, noncolor=False):
    image = bpy.data.images.new(name, width=resolution, height=resolution, alpha=True)
    image.colorspace_settings.name = "Non-Color" if noncolor else "sRGB"
    image.file_format = "PNG"
    image.filepath_raw = str(TEX / f"{name}.png")
    return image


def set_target(materials, image, pass_name):
    target_name = f"BAKE_TARGET_{pass_name}"
    for mat in materials:
        nodes = mat.node_tree.nodes
        node = nodes.get(target_name) or nodes.new("ShaderNodeTexImage")
        node.name = target_name
        node.label = f"{pass_name} image target for {mat.name}"
        node.image = image
        nodes.active = node
        for other in nodes:
            other.select = False
        node.select = True


def save_image(image):
    image.save()
    image.pack()


def image_stats(image):
    values = np.empty(image.size[0] * image.size[1] * 4, dtype=np.float32)
    image.pixels.foreach_get(values)
    rgba = values.reshape((-1, 4))
    valid = rgba[:, 0:3][rgba[:, 3] > 0.001]
    if not len(valid):
        raise RuntimeError(f"{image.name}: no baked pixels")
    luminance = valid[:, 0] * 0.2126 + valid[:, 1] * 0.7152 + valid[:, 2] * 0.0722
    stats = {
        "valid_pixels": int(len(valid)),
        "mean_rgb_linear": valid.mean(axis=0).tolist(),
        "std_luminance_linear": float(luminance.std()),
        "min_luminance_linear": float(luminance.min()),
        "max_luminance_linear": float(luminance.max()),
        "near_white_fraction": float(np.mean(np.all(valid > 0.97, axis=1))),
        "dark_fraction_luminance_below_0_08": float(np.mean(luminance < 0.08))
    }
    if "gi" in image.name:
        if stats["near_white_fraction"] > 0.98 or stats["std_luminance_linear"] < 0.004:
            raise RuntimeError(f"{image.name}: possible all-white or empty vertex-bake regression: {stats}")
    return stats


def principled_values(mat):
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    return {
        "metallic": float(bsdf.inputs["Metallic"].default_value),
        "emission_color": list(bsdf.inputs["Emission Color"].default_value),
        "emission_strength": float(bsdf.inputs["Emission Strength"].default_value),
        "ior": float(bsdf.inputs["IOR"].default_value),
        "specular_ior_level": float(bsdf.inputs["Specular IOR Level"].default_value)
    }


def make_baked_material(asset, source, images, values):
    mat = bpy.data.materials.new(f"BAKED_{asset}_{source.name}")
    mat.use_nodes = True
    mat.diffuse_color = source.diffuse_color
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    bsdf.inputs["Metallic"].default_value = values["metallic"]
    bsdf.inputs["IOR"].default_value = values["ior"]
    bsdf.inputs["Specular IOR Level"].default_value = values["specular_ior_level"]
    bsdf.inputs["Emission Color"].default_value = values["emission_color"]
    bsdf.inputs["Emission Strength"].default_value = values["emission_strength"]
    gi = nodes.new("ShaderNodeTexImage")
    gi.image = images["gi"]
    gi.label = "Cycles DIFFUSE COLOR DIRECT INDIRECT; source base color appears once"
    links.new(gi.outputs["Color"], bsdf.inputs["Base Color"])
    rough = nodes.new("ShaderNodeTexImage")
    rough.image = images["roughness"]
    links.new(rough.outputs["Color"], bsdf.inputs["Roughness"])
    normal_tex = nodes.new("ShaderNodeTexImage")
    normal_tex.image = images["normal"]
    normal = nodes.new("ShaderNodeNormalMap")
    normal.inputs["Strength"].default_value = 1.0
    links.new(normal_tex.outputs["Color"], normal.inputs["Color"])
    links.new(normal.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def make_preview_material(asset, source, image):
    mat = bpy.data.materials.new(f"PREVIEW_{asset}_{source.name}")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    emission = nodes.new("ShaderNodeEmission")
    emission.inputs["Strength"].default_value = 1.0
    texture = nodes.new("ShaderNodeTexImage")
    texture.image = image
    mat.node_tree.links.new(texture.outputs["Color"], emission.inputs["Color"])
    mat.node_tree.links.new(emission.outputs["Emission"], output.inputs["Surface"])
    return mat


def glb_stats(path):
    data = path.read_bytes()
    if data[:4] != b"glTF":
        raise RuntimeError(f"Invalid GLB: {path}")
    length = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20:20+length].decode("utf-8"))
    triangles = 0
    for mesh in doc.get("meshes", []):
        for primitive in mesh.get("primitives", []):
            if primitive.get("mode", 4) != 4:
                raise RuntimeError(f"Non-triangle primitive: {path}")
            triangles += doc["accessors"][primitive["indices"]]["count"] // 3
    return triangles, len(data), doc


asset_order = ["highrise"] if args.representative_only else ["highrise", "road", "balconies", "street_furniture"]
report_assets = []
export_images = {}
source_materials = {}
for asset in asset_order:
    obj = bpy.data.objects[asset]
    originals = prune_materials(obj)
    source_materials[asset] = originals
    uv_record = make_uv(obj, originals)
    select_only(obj)
    images = {
        "gi": new_image(f"{asset}_gi", 2048),
        "normal": new_image(f"{asset}_normal", 1024, True),
        "roughness": new_image(f"{asset}_roughness", 1024, True)
    }
    bake_samples = 128 if asset == "road" else 48
    scene.cycles.samples = bake_samples
    print(f"BAKE_BEGIN {asset} DIFFUSE COLOR DIRECT INDIRECT 2048 SAMPLES {bake_samples}", flush=True)
    set_target(originals, images["gi"], "GI")
    scene.render.bake.use_pass_direct = True
    scene.render.bake.use_pass_indirect = True
    scene.render.bake.use_pass_color = True
    scene.render.bake.use_pass_diffuse = True
    scene.render.bake.use_pass_glossy = False
    scene.render.bake.use_pass_transmission = False
    scene.render.bake.use_pass_emit = False
    print(f"BAKE_FILTER {scene.render.bake.pass_filter}", flush=True)
    bpy.ops.object.bake(type="DIFFUSE")
    save_image(images["gi"])
    gi_stats = image_stats(images["gi"])
    print(f"BAKE_GI_VALIDATED {asset} {gi_stats}", flush=True)

    print(f"BAKE_BEGIN {asset} TANGENT NORMAL 1024", flush=True)
    set_target(originals, images["normal"], "NORMAL")
    bpy.ops.object.bake(type="NORMAL")
    save_image(images["normal"])
    normal_stats = image_stats(images["normal"])

    print(f"BAKE_BEGIN {asset} ROUGHNESS 1024", flush=True)
    set_target(originals, images["roughness"], "ROUGHNESS")
    bpy.ops.object.bake(type="ROUGHNESS")
    save_image(images["roughness"])
    roughness_stats = image_stats(images["roughness"])

    select_only(obj)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.quads_convert_to_tris(quad_method="BEAUTY", ngon_method="BEAUTY")
    bpy.ops.object.mode_set(mode="OBJECT")
    values = [principled_values(mat) for mat in originals]
    replace_material_slots(obj.data, [make_baked_material(asset, source, images, value) for source, value in zip(originals, values)])
    obj["bake_pass"] = "DIFFUSE COLOR DIRECT INDIRECT"
    obj["bake_target"] = "IMAGE_TEXTURES"
    obj["bake_uv"] = "UV0 UVMap non-overlapping Smart Project atlas"
    obj["base_color_multiplication"] = "Original base color is included once in GI; no additional original base-color link."
    obj["display_note"] = "GLB is metallic-roughness PBR. Baked preview uses emission to avoid applying direct and indirect illumination twice."
    export_images[asset] = images
    path = OUT / f"{asset}.glb"
    select_only(obj)
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True,
                              export_yup=True, export_apply=True, export_extras=True,
                              export_materials="EXPORT", export_image_format="AUTO",
                              export_normals=True, export_tangents=True,
                              export_cameras=False, export_lights=False)
    triangles, bytes_count, gltf = glb_stats(path)
    if triangles >= 30000 or bytes_count >= 10 * 1024 * 1024:
        raise RuntimeError(f"Budget failure: {path.name}: {triangles} triangles, {bytes_count} bytes")
    report_assets.append({
        "receiver": asset,
        "file": path.name,
        "triangles": triangles,
        "bytes": bytes_count,
        "uv": uv_record,
        "material_targets": [mat.name for mat in originals],
        "material_target_count": len(originals),
        "bake_samples": bake_samples,
        "triangulated_before_export": True,
        "resolutions": {"gi_diffuse_color": [2048,2048], "tangent_normal": [1024,1024], "roughness": [1024,1024]},
        "textures": {
            "gi": {"path": f"textures/{asset}_gi.png", "bytes": (TEX / f"{asset}_gi.png").stat().st_size, "statistics": gi_stats},
            "normal": {"path": f"textures/{asset}_normal.png", "bytes": (TEX / f"{asset}_normal.png").stat().st_size, "statistics": normal_stats},
            "roughness": {"path": f"textures/{asset}_roughness.png", "bytes": (TEX / f"{asset}_roughness.png").stat().st_size, "statistics": roughness_stats}
        },
        "display": "Independent metallic-roughness PBR GLB; baked GI color plus reprojected tangent normal and roughness. Original metallic, IOR, specular level and signal emission constants retained. No second original BaseColor multiplication.",
        "embedded_images": [image.get("name", "") for image in gltf.get("images", [])]
    })
    print(f"BAKE_ASSET_OK {asset} {triangles} tris {bytes_count} bytes", flush=True)

preview_path = OUT / ("representative_preview.png" if args.representative_only else "preview.png")
blend_path = OUT / "photoreal_street_baked.blend"
select_only(bpy.data.objects["road"])
bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
restored_slots = {}
for asset in asset_order:
    obj = bpy.data.objects[asset]
    restored_slots[asset] = list(obj.data.materials)
    preview_materials = [make_preview_material(asset, source, export_images[asset]["gi"]) for source in source_materials[asset]]
    replace_material_slots(obj.data, preview_materials)
scene.render.filepath = str(preview_path)
bpy.ops.render.render(write_still=True)
for asset in asset_order:
    replace_material_slots(bpy.data.objects[asset].data, restored_slots[asset])

final_hashes = {str(path.relative_to(ROOT)): sha256(path) for path in [SOURCE_BLEND] + SOURCE_GLBS}
if final_hashes != source_hashes:
    raise RuntimeError("An original master or original GLB changed")
world = scene.world.node_tree.nodes.get("Background")
light = bpy.data.objects.get("Large overcast softbox")
report = {
    "stage": "representative_highrise_validated" if args.representative_only else "all_four_static_assets_baked",
    "source_master": str(SOURCE_BLEND.relative_to(ROOT)),
    "source_preservation": {"unchanged": True, "sha256": source_hashes},
    "baked_master": str(blend_path.relative_to(ROOT)),
    "bake": {
        "engine": "Cycles CPU",
        "samples": 48,
        "type": "DIFFUSE",
        "pass_filter": ["COLOR", "DIRECT", "INDIRECT"],
        "target": "IMAGE_TEXTURES",
        "use_clear": True,
        "margin_pixels": 4,
        "direct_enabled": True,
        "indirect_enabled": True,
        "max_bounces": scene.cycles.max_bounces,
        "diffuse_bounces": scene.cycles.diffuse_bounces,
        "glossy_bounces": scene.cycles.glossy_bounces,
        "transmission_bounces": scene.cycles.transmission_bounces,
        "normal_reprojection": "Cycles NORMAL, tangent space, 1024 square",
        "roughness_reprojection": "Cycles ROUGHNESS, 1024 square",
        "ao_pass_used": False,
        "vertex_colors_used": False,
        "base_color_multiplication": "Once only inside DIFFUSE COLOR bake; no original BaseColor texture is multiplied into the baked result again."
    },
    "lighting": {
        "description": "Existing bright overcast gray-green environment and large area softbox from the unbaked master",
        "world_color": list(world.inputs["Color"].default_value),
        "world_strength": float(world.inputs["Strength"].default_value),
        "area_light_energy_watts": float(light.data.energy) if light else None,
        "area_light_size_m": float(light.data.size) if light else None
    },
    "receivers": report_assets,
    "exclusions": {
        "vegetation": "Not a bake receiver and not exported as a baked GLB; retained as real-time PBR in the baked master and preview, and visible to GI rays as a shadow caster.",
        "vehicles_bicycles_people": "Not present in the source master and not added; remain independent dynamic assets.",
        "official_scene": "Not accessed or modified."
    },
    "display": {
        "glb": "Four separate metallic-roughness PBR GLBs with embedded GI, normal and roughness images; no single-world merged model.",
        "preview": "Emission display of the baked GI on static receivers to avoid applying direct/indirect illumination twice; vegetation remains real-time PBR.",
        "integration_warning": "If the PBR GLBs are lit again normally, baked direct light can be doubled. Runtime integration should use a lightmapped/unlit path or compensate lighting, while retaining normal and roughness detail as appropriate."
    },
    "validation": {
        "representative": "highrise includes concrete, glass, aluminum and recess materials and must pass non-white/non-flat GI checks before the full run.",
        "max_triangles_per_glb": 30000,
        "max_bytes_per_glb": 10 * 1024 * 1024,
        "passed": True
    },
    "known_limits": [
        "Baked diffuse illumination is fixed to the current overcast environment; changed lighting or moved occluders require rebaking.",
        "Glossy reflections and glass transmission are not baked as diffuse GI; original metallic, IOR and emission constants remain but runtime reflection quality depends on the importer.",
        "UV0 atlases prioritize a single independent file per asset; small frames, railings and crane members have lower texel density than broad concrete surfaces.",
        "Road albedo and low-frequency baked shading remain visibly uneven despite 128 samples; markings are legible but the asphalt is smoother in the unbaked real-time preview.",
        "Preview emission display evaluates baked color, contact shading, color shift and atlas clarity, not official runtime PBR relighting.",
        "No photoreal, pixel-exact, calibrated-camera or official-runtime acceptance claim is made."
    ]
}
(OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
print("BAKE_PIPELINE_OK", "representative" if args.representative_only else "all", flush=True)
print(json.dumps({item["receiver"]: {"triangles": item["triangles"], "bytes": item["bytes"]} for item in report_assets}, indent=2), flush=True)
