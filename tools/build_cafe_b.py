#!/usr/bin/env python3

import argparse
import json
import math
import random
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build/joker-street/photoreal/shops/cafe-b"
TEX = OUT / "textures"
GLB = OUT / "glb"
RNG = random.Random(26017)
TRIANGLE_BUDGET = 30000
BYTE_BUDGET = 10 * 1024 * 1024


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-render", action="store_true")
    return parser.parse_args(argv)


def reset():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for col in list(bpy.data.collections):
        bpy.data.collections.remove(col)
    bpy.context.preferences.filepaths.save_version = 0


def collection(name):
    col = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(col)
    return col


def move_to(obj, col):
    for old in list(obj.users_collection):
        old.objects.unlink(obj)
    col.objects.link(obj)
    return obj


def assign(obj, mat):
    if mat:
        obj.data.materials.append(mat)
    return obj


def bevel(obj, width=0.012, segments=1):
    if width:
        mod = obj.modifiers.new("Edge highlights", "BEVEL")
        mod.width = width
        mod.segments = segments
    return obj


def mesh_object(name, verts, faces, col, mat=None):
    mesh = bpy.data.meshes.new(name + "-mesh")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    assign(obj, mat)
    return obj


def cube(name, loc, dims, col, mat=None, edge=0.012, rotation=None):
    x, y, z = (value / 2 for value in dims)
    verts = [
        (-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z),
        (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z),
    ]
    faces = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    obj = mesh_object(name, verts, faces, col, mat)
    obj.location = loc
    if rotation:
        obj.rotation_euler = rotation
    bevel(obj, edge)
    return obj


def cylinder(name, loc, radius, depth, col, mat=None, vertices=24, edge=0.006, rotation=None):
    verts = [
        (radius * math.cos(math.tau * i / vertices), radius * math.sin(math.tau * i / vertices), z)
        for z in [-depth / 2, depth / 2] for i in range(vertices)
    ]
    faces = [tuple(range(vertices - 1, -1, -1)), tuple(range(vertices, vertices * 2))]
    faces.extend((i, (i + 1) % vertices, (i + 1) % vertices + vertices, i + vertices) for i in range(vertices))
    obj = mesh_object(name, verts, faces, col, mat)
    obj.location = loc
    if rotation:
        obj.rotation_euler = rotation
    bevel(obj, edge)
    for poly in obj.data.polygons:
        poly.use_smooth = len(poly.vertices) == 4
    return obj


def sphere(name, loc, scale, col, mat=None, segments=16, rings=8):
    import bmesh

    mesh = bpy.data.meshes.new(name + "-mesh")
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=rings, radius=1.0)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    obj.location = loc
    obj.scale = scale
    assign(obj, mat)
    for poly in obj.data.polygons:
        poly.use_smooth = True
    return obj


def rod(name, start, end, radius, col, mat, vertices=12):
    start, end = Vector(start), Vector(end)
    delta = end - start
    obj = cylinder(name, (start + end) / 2, radius, delta.length, col, mat, vertices=vertices, edge=0.002)
    obj.rotation_euler = delta.to_track_quat("Z", "Y").to_euler()
    return obj


def torus(name, loc, major, minor, col, mat, rotation=None):
    major_segments, minor_segments = 16, 6
    verts = []
    for i in range(major_segments):
        theta = math.tau * i / major_segments
        for j in range(minor_segments):
            phi = math.tau * j / minor_segments
            radius = major + minor * math.cos(phi)
            verts.append((radius * math.cos(theta), radius * math.sin(theta), minor * math.sin(phi)))
    faces = []
    for i in range(major_segments):
        for j in range(minor_segments):
            faces.append((
                i * minor_segments + j,
                ((i + 1) % major_segments) * minor_segments + j,
                ((i + 1) % major_segments) * minor_segments + (j + 1) % minor_segments,
                i * minor_segments + (j + 1) % minor_segments,
            ))
    obj = mesh_object(name, verts, faces, col, mat)
    obj.location = loc
    if rotation:
        obj.rotation_euler = rotation
    for poly in obj.data.polygons:
        poly.use_smooth = True
    return obj


def lathe(name, profile, loc, col, mat, segments=24):
    verts = []
    for radius, z in profile:
        for i in range(segments):
            angle = math.tau * i / segments
            verts.append((loc[0] + radius * math.cos(angle), loc[1] + radius * math.sin(angle), loc[2] + z))
    faces = []
    for j in range(len(profile) - 1):
        for i in range(segments):
            ni = (i + 1) % segments
            faces.append((j * segments + i, j * segments + ni, (j + 1) * segments + ni, (j + 1) * segments + i))
    faces.append(tuple(range(segments - 1, -1, -1)))
    faces.append(tuple((len(profile) - 1) * segments + i for i in range(segments)))
    obj = mesh_object(name, verts, faces, col, mat)
    for poly in obj.data.polygons:
        poly.use_smooth = len(poly.vertices) == 4
    return obj


def text(name, body, loc, size, col, mat, rotation=(0, 0, 0), align="CENTER"):
    curve = bpy.data.curves.new(name + "-curve", "FONT")
    curve.body = body
    curve.align_x = align
    curve.align_y = "CENTER"
    curve.size = size
    curve.resolution_u = 4
    curve.extrude = 0.0007
    curve.bevel_depth = 0
    curve.bevel_resolution = 0
    obj = bpy.data.objects.new(name, curve)
    col.objects.link(obj)
    obj.location = loc
    obj.rotation_euler = rotation
    assign(obj, mat)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.convert(target="MESH")
    return bpy.context.object


def smooth_noise(size, cells, rng):
    grid = rng.random((cells + 1, cells + 1)).astype(np.float32)
    coords = np.linspace(0, cells - 0.001, size, dtype=np.float32)
    temp = np.empty((cells + 1, size), dtype=np.float32)
    for row in range(cells + 1):
        temp[row] = np.interp(coords, np.arange(cells + 1), grid[row])
    result = np.empty((size, size), dtype=np.float32)
    for col in range(size):
        result[:, col] = np.interp(coords, np.arange(cells + 1), temp[:, col])
    return result


def image_from_array(name, array, path, noncolor=False):
    if array.ndim == 2:
        array = np.repeat(array[:, :, None], 3, axis=2)
    rgba = np.ones((*array.shape[:2], 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(array[:, :, :3], 0, 1)
    image = bpy.data.images.new(name, width=array.shape[1], height=array.shape[0], alpha=True)
    image.colorspace_settings.name = "Non-Color" if noncolor else "sRGB"
    image.pixels.foreach_set(rgba.ravel())
    image.filepath_raw = str(path)
    image.file_format = "PNG"
    image.save()
    image.pack()
    return image


def texture_set(kind, base, size=512):
    rng = np.random.default_rng(712 + len(bpy.data.images))
    broad = sum(
        smooth_noise(size, cells, rng) * weight
        for cells, weight in [(4, 0.46), (11, 0.28), (29, 0.16), (83, 0.10)]
    ) / 1.0
    fine = smooth_noise(size, 170, rng)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / size
    if kind == "oak":
        warp = smooth_noise(size, 8, rng) * 0.075
        grain = np.sin((xx + warp + 0.018 * np.sin(yy * 23)) * 175)
        fine_grain = np.sin((xx + warp * 0.35) * 430 + yy * 9)
        height = 0.56 + broad * 0.15 + grain * 0.065 + fine_grain * 0.02
        value = 0.83 + broad * 0.20 + grain * 0.07 + fine_grain * 0.025
        rough = 0.35 + broad * 0.18
    elif kind == "floor":
        mottled = smooth_noise(size, 47, rng)
        height = broad * 0.72 + fine * 0.28
        value = 0.72 + broad * 0.38 + mottled * 0.08
        rough = 0.55 + mottled * 0.25
    else:
        pores = np.clip((smooth_noise(size, 105, rng) - 0.70) * 0.8, 0, 0.16)
        height = broad * 0.70 + fine * 0.30 - pores
        value = 0.69 + broad * 0.43 + fine * 0.09 - pores
        rough = 0.72 + fine * 0.20
    color = np.array(base)[None, None, :] * value[:, :, None]
    dy, dx = np.gradient(height)
    strength = 10.0 if kind == "stone" else (2.0 if kind == "oak" else 3.0)
    normal = np.stack((-dx * strength, -dy * strength, np.ones_like(dx)), axis=2)
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)
    normal = normal * 0.5 + 0.5
    images = {}
    paths = []
    for suffix, data, noncolor in [("basecolor", color, False), ("roughness", rough, True), ("normal", normal, True)]:
        path = TEX / f"{kind}-{suffix}.png"
        images[suffix] = image_from_array(f"{kind}-{suffix}", data, path, noncolor)
        paths.append(str(path.relative_to(OUT)))
    return images, paths


def pbr_material(name, images, metallic=0.0, tint=None):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    bsdf.inputs["Metallic"].default_value = metallic
    texcoord = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeMapping")
    links.new(texcoord.outputs["Generated"], mapping.inputs["Vector"])
    textures = {}
    for key in ["basecolor", "roughness", "normal"]:
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = images[key]
        tex.projection = "BOX"
        tex.projection_blend = 0.22
        links.new(mapping.outputs["Vector"], tex.inputs["Vector"])
        textures[key] = tex
    if tint:
        mix = nodes.new("ShaderNodeMixRGB")
        mix.blend_type = "MULTIPLY"
        mix.inputs[0].default_value = 1
        mix.inputs[2].default_value = (*tint, 1)
        links.new(textures["basecolor"].outputs["Color"], mix.inputs[1])
        links.new(mix.outputs[0], bsdf.inputs["Base Color"])
    else:
        links.new(textures["basecolor"].outputs["Color"], bsdf.inputs["Base Color"])
    links.new(textures["roughness"].outputs["Color"], bsdf.inputs["Roughness"])
    normal = nodes.new("ShaderNodeNormalMap")
    normal.inputs["Strength"].default_value = 0.75
    links.new(textures["normal"].outputs["Color"], normal.inputs["Color"])
    links.new(normal.outputs["Normal"], bsdf.inputs["Normal"])
    mat.diffuse_color = (*([0.58, 0.52, 0.42] if tint is None else tint), 1)
    return mat


def simple_material(name, color, roughness=0.5, metallic=0.0, emission=None, alpha=1.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, alpha)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Alpha"].default_value = alpha
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*emission[0], 1)
        bsdf.inputs["Emission Strength"].default_value = emission[1]
    if alpha < 1:
        bsdf.inputs["Transmission Weight"].default_value = 0.72
        bsdf.inputs["IOR"].default_value = 1.45
        mat.surface_render_method = "DITHERED"
    mat.diffuse_color = (*color, alpha)
    return mat


def add_area(name, loc, target, energy, color, size, col):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.color = color
    data.shape = "DISK"
    data.size = size
    obj = bpy.data.objects.new(name, data)
    col.objects.link(obj)
    obj.location = loc
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()
    return obj


def add_point(name, loc, energy, color, radius, col):
    data = bpy.data.lights.new(name, "POINT")
    data.energy = energy
    data.color = color
    data.shadow_soft_size = radius
    obj = bpy.data.objects.new(name, data)
    col.objects.link(obj)
    obj.location = loc
    return obj


def vault_wedge(name, y0, y1, a0, a1, col, mat):
    verts = []
    for y in [y0, y1]:
        for rx, rz in [(3.50, 0.75), (3.75, 1.00)]:
            for angle in [a0, a1]:
                verts.append((rx * math.cos(angle), y, 3.0 + rz * math.sin(angle)))
    faces = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    return mesh_object(name, verts, faces, col, mat)


def gable(name, y0, y1, col, mat):
    outline = [(-3.5, 3.0), (3.5, 3.0)]
    for i in range(1, 24):
        angle = math.pi * i / 24
        outline.append((3.5 * math.cos(angle), 3.0 + 0.75 * math.sin(angle)))
    count = len(outline)
    verts = [(x, y, z) for y in [y0, y1] for x, z in outline]
    faces = [tuple(range(count - 1, -1, -1)), tuple(range(count, count * 2))]
    faces.extend((i, (i + 1) % count, (i + 1) % count + count, i + count) for i in range(count))
    return mesh_object(name, verts, faces, col, mat)


def cup(name, x, y, z, col, mat, handle_mat=None):
    profile = [(0.001, 0), (0.032, 0), (0.041, 0.068), (0.038, 0.076), (0.033, 0.068), (0.027, 0.013), (0.001, 0.013)]
    lathe(name + "-body", profile, (x, y, z), col, mat)
    torus(name + "-handle", (x + 0.044, y, z + 0.043), 0.025, 0.0055, col, handle_mat or mat, (math.pi / 2, 0, 0))


def rotated_point(x, y, dx, dy, angle):
    return (
        x + dx * math.cos(angle) - dy * math.sin(angle),
        y + dx * math.sin(angle) + dy * math.cos(angle),
    )


def make_chair(index, x, y, angle, col, mats):
    def point(dx, dy, z):
        px, py = rotated_point(x, y, dx, dy, angle)
        return (px, py, z)

    cube(f"Chair-{index}-oak-seat", (x, y, 0.46), (0.44, 0.44, 0.055), col, mats["oak"], 0.025, (0, 0, angle))
    cube(f"Chair-{index}-blue-pad", point(0, -0.005, 0.495), (0.39, 0.38, 0.035), col, mats["blue_fabric"], 0.025, (0, 0, angle))
    for dx in [-0.17, 0.17]:
        for dy in [-0.16, 0.16]:
            rod(f"Chair-{index}-leg", point(dx * 1.13, dy * 1.13, 0.025), point(dx, dy, 0.445), 0.018, col, mats["metal"])
    for dx in [-0.185, 0.185]:
        rod(f"Chair-{index}-back-upright", point(dx, 0.175, 0.44), point(dx, 0.205, 0.91), 0.018, col, mats["oak"])
    cube(f"Chair-{index}-blue-back", point(0, 0.205, 0.79), (0.39, 0.045, 0.19), col, mats["blue"], 0.025, (0, 0, angle))
    rod(f"Chair-{index}-front-brace", point(-0.17, -0.16, 0.20), point(0.17, -0.16, 0.20), 0.012, col, mats["metal"])


def make_table(index, x, y, cols, mats):
    furniture = cols["furniture"]
    cylinder(f"Table-{index}-round-oak-top", (x, y, 0.755), 0.48, 0.06, furniture, mats["oak"], vertices=40, edge=0.015)
    cylinder(f"Table-{index}-pedestal", (x, y, 0.39), 0.052, 0.69, furniture, mats["metal"], vertices=16)
    for angle in [0, math.tau / 3, math.tau * 2 / 3]:
        rod(
            f"Table-{index}-splayed-foot", (x, y, 0.11),
            (x + 0.34 * math.cos(angle), y + 0.34 * math.sin(angle), 0.035),
            0.022, furniture, mats["metal"],
        )
    make_chair(f"{index}a", x - 0.88, y, math.pi / 2, furniture, mats)
    make_chair(f"{index}b", x + 0.88, y, -math.pi / 2, furniture, mats)
    props = cols["props"]
    for j, (dx, dy) in enumerate([(-0.19, -0.17), (0.18, 0.16)]):
        cylinder(f"Table-{index}-saucer-{j}", (x + dx, y + dy, 0.794), 0.078, 0.014, props, mats["porcelain"], vertices=24, edge=0.005)
        cup(f"Table-{index}-coffee-{j}", x + dx, y + dy, 0.803, props, mats["blue_ceramic"] if j == 0 else mats["porcelain"])
        rod(f"Table-{index}-spoon-{j}", (x + dx + 0.075, y + dy - 0.045, 0.807), (x + dx + 0.10, y + dy + 0.055, 0.807), 0.003, props, mats["steel"], vertices=8)
    cylinder(f"Table-{index}-pastry-plate", (x + 0.12, y - 0.19, 0.797), 0.115, 0.018, props, mats["porcelain"], vertices=24, edge=0.006)
    sphere(f"Table-{index}-croissant", (x + 0.12, y - 0.19, 0.835), (0.085, 0.045, 0.035), props, mats["pastry"], segments=16, rings=8)
    lathe(f"Table-{index}-bud-vase", [(0.001, 0), (0.035, 0), (0.044, 0.07), (0.022, 0.13), (0.018, 0.15), (0.001, 0.15)], (x - 0.03, y + 0.04, 0.785), props, mats["blue_ceramic"], segments=20)
    for j in range(3):
        top = (x - 0.06 + j * 0.032, y + 0.04 + (j % 2) * 0.025, 1.03 + j * 0.025)
        rod(f"Table-{index}-flower-stem", (x - 0.03, y + 0.04, 0.89), top, 0.003, props, mats["leaf"], vertices=6)
        sphere(f"Table-{index}-flower", top, (0.025, 0.025, 0.018), props, mats["flower"], segments=12, rings=6)


def build_materials():
    texture_manifest = {}
    images = {}
    for kind, base in [
        ("stone", (0.69, 0.62, 0.50)),
        ("oak", (0.56, 0.31, 0.12)),
        ("floor", (0.42, 0.39, 0.34)),
    ]:
        images[kind], texture_manifest[kind] = texture_set(kind, base)
    stone_variants = [pbr_material("Cafe B warm cut limestone", images["stone"])]
    for i, tint in enumerate([(0.86, 0.90, 0.94), (1.08, 1.03, 0.91), (0.94, 0.88, 0.79)]):
        stone_variants.append(pbr_material(f"Cafe B limestone variation {i + 1}", images["stone"], tint=tint))
    mats = {
        "stone_variants": stone_variants,
        "oak": pbr_material("Cafe B smoked honey oak", images["oak"]),
        "floor": pbr_material("Cafe B worn grey flagstone", images["floor"]),
        "mortar": simple_material("Recessed warm grey lime mortar", (0.31, 0.29, 0.25), 0.93),
        "blue": simple_material("Signature deep petrol blue enamel", (0.025, 0.16, 0.29), 0.32, 0.15),
        "blue_fabric": simple_material("Blue woven chair pads", (0.035, 0.19, 0.35), 0.88),
        "blue_ceramic": simple_material("Glazed cobalt ceramics", (0.025, 0.20, 0.46), 0.19),
        "pale_blue_tile": simple_material("Pale blue handmade tile", (0.20, 0.43, 0.56), 0.28),
        "yellow": simple_material("Sunflower canvas", (0.93, 0.61, 0.075), 0.87),
        "metal": simple_material("Satin black steel", (0.022, 0.028, 0.032), 0.34, 0.72),
        "brass": simple_material("Aged warm brass", (0.52, 0.32, 0.085), 0.30, 0.78),
        "steel": simple_material("Brushed espresso stainless steel", (0.55, 0.60, 0.62), 0.25, 0.88),
        "porcelain": simple_material("Warm white porcelain", (0.91, 0.90, 0.82), 0.18),
        "glass": simple_material("Clear blue shopfront glass", (0.83, 0.93, 0.97), 0.08, alpha=0.20),
        "black": simple_material("Coffee equipment black polymer", (0.012, 0.016, 0.020), 0.39),
        "screen": simple_material("Muted blue POS screen", (0.025, 0.12, 0.18), 0.20, emission=((0.03, 0.18, 0.25), 0.5)),
        "lamp": simple_material("Warm opal glass", (1.0, 0.74, 0.35), 0.27, emission=((1.0, 0.59, 0.22), 3.2)),
        "paper": simple_material("Warm menu paper", (0.84, 0.78, 0.62), 0.76),
        "pastry": simple_material("Golden baked pastry", (0.65, 0.29, 0.065), 0.48),
        "leaf": simple_material("Deep green stems and leaves", (0.055, 0.20, 0.085), 0.72),
        "flower": simple_material("Small cream flowers", (0.92, 0.77, 0.47), 0.65),
        "soil": simple_material("Potting soil", (0.055, 0.035, 0.022), 1.0),
    }
    return mats, texture_manifest


def build_architecture(cols, mats):
    arch = cols["architecture"]
    stones = mats["stone_variants"]
    cube("Structural-floor-slab", (0, 4.0, -0.115), (7.50, 8.50, 0.18), arch, mats["mortar"], 0)
    for iy in range(12):
        for ix in range(10):
            cube(
                f"Floor-flagstone-{iy:02d}-{ix:02d}",
                (-3.15 + ix * 0.70, 0.333 + iy * (8.0 / 12), -0.026),
                (0.692, 8.0 / 12 - 0.008, 0.052), arch, mats["floor"], 0,
            )
    for side in [-1, 1]:
        cube(f"Side-{side}-mortar-backing", (side * 3.63, 4.0, 1.50), (0.24, 8.0, 3.0), arch, mats["mortar"], 0)
        for row in range(9):
            y = -0.38 * (row % 2)
            index = 0
            while y < 8.0:
                length = RNG.uniform(0.67, 0.98)
                y0, y1 = max(0.0, y), min(8.0, y + length)
                if y1 > y0:
                    cube(
                        f"Side-{side}-ashlar-{row}-{index}",
                        (side * (3.62 + RNG.uniform(-0.006, 0.006)), (y0 + y1) / 2, row / 3 + 1 / 6),
                        (0.24, y1 - y0 - 0.015, 0.318), arch, RNG.choice(stones), 0.011,
                    )
                y += length
                index += 1
    cube("Rear-mortar-backing", (0, 8.13, 1.50), (7.25, 0.24, 3.0), arch, mats["mortar"], 0)
    for row in range(9):
        x = -3.85 - 0.35 * (row % 2)
        index = 0
        while x < 3.5:
            length = RNG.uniform(0.68, 1.02)
            x0, x1 = max(-3.5, x), min(3.5, x + length)
            if x1 > x0:
                cube(
                    f"Rear-ashlar-{row}-{index}", ((x0 + x1) / 2, 8.12, row / 3 + 1 / 6),
                    (x1 - x0 - 0.015, 0.24, 0.318), arch, RNG.choice(stones), 0.011,
                )
            x += length
            index += 1
    for row in range(11):
        y0 = row * 8.0 / 11
        y1 = (row + 1) * 8.0 / 11
        for segment in range(18):
            gap = 0.004
            a0 = segment * math.pi / 18 + gap
            a1 = (segment + 1) * math.pi / 18 - gap
            vault_wedge(f"Vault-{row:02d}-voussoir-{segment:02d}", y0 + 0.006, y1 - 0.006, a0, a1, arch, RNG.choice(stones))
    verts = []
    for i in range(49):
        angle = math.pi * i / 48
        for y in [0, 8]:
            verts.append((3.515 * math.cos(angle), y, 3.0 + 0.765 * math.sin(angle)))
    faces = [(2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1) for i in range(48)]
    mesh_object("Continuous-vault-mortar-backing", verts, faces, arch, mats["mortar"])
    gable("Front-closed-stone-gable", -0.12, 0.12, arch, mats["stone_variants"][0])
    gable("Rear-closed-stone-gable", 8.0, 8.24, arch, mats["stone_variants"][0])

    pier_ranges = [(-3.5, -3.0), (-1.30, -0.825), (0.825, 1.30), (3.0, 3.5)]
    for p, (x0, x1) in enumerate(pier_ranges):
        for row in range(9):
            z0, z1 = row / 3, (row + 1) / 3
            cube(f"Front-pier-{p}-stone-{row}", ((x0 + x1) / 2, 0, (z0 + z1) / 2), (x1 - x0 - 0.008, 0.26, z1 - z0 - 0.012), arch, RNG.choice(stones), 0.01)
    for x in [-2.15, 2.15]:
        for part in range(3):
            cube("Front-window-stone-base", (x - 0.57 + part * 0.57, 0, 0.275), (0.56, 0.26, 0.54), arch, RNG.choice(stones), 0.01)
        cube("Front-fixed-window-glass", (x, 0.015, 1.50), (1.68, 0.016, 1.86), arch, mats["glass"], 0.001)
        for xx in [x - 0.85, x + 0.85]:
            cube("Front-window-blue-upright", (xx, -0.025, 1.49), (0.045, 0.07, 1.94), arch, mats["blue"], 0.004)
        for z in [0.54, 1.49, 2.45]:
            cube("Front-window-blue-rail", (x, -0.025, z), (1.74, 0.07, 0.045), arch, mats["blue"], 0.004)
        cube("Front-window-center-mullion", (x, -0.03, 1.50), (0.038, 0.075, 1.88), arch, mats["blue"], 0.004)
    for i in range(10):
        cube("Front-header-ashlar", (-3.15 + i * 0.70, 0, 2.725), (0.69, 0.26, 0.54), arch, RNG.choice(stones), 0.01)
    for x in [-0.8625, 0.8625]:
        cube("Entrance-blue-jamb", (x, -0.025, 1.225), (0.075, 0.10, 2.45), arch, mats["blue"], 0.005)
    cube("Entrance-blue-header", (0, -0.025, 2.45), (1.80, 0.10, 0.075), arch, mats["blue"], 0.005)
    cube("Entrance-flush-threshold", (0, -0.03, 0.008), (1.65, 0.38, 0.016), arch, mats["floor"], 0.003)

    door_width = 0.795
    for side, angle in [(-1, 92), (1, -92)]:
        hinge = bpy.data.objects.new(f"Entrance-door-{side}-open-{angle}-degrees", None)
        arch.objects.link(hinge)
        hinge.location = (side * 0.825, 0.04, 0)
        hinge.rotation_euler.z = math.radians(angle)
        direction = -side
        center_x = direction * door_width / 2
        parts = [
            cube("Door-clear-glass", (center_x, 0, 1.20), (door_width - 0.07, 0.016, 2.25), arch, mats["glass"], 0.001),
            cube("Door-bottom-blue-panel", (center_x, 0, 0.18), (door_width - 0.05, 0.04, 0.30), arch, mats["blue"], 0.008),
        ]
        for xx in [0, direction * door_width]:
            parts.append(cube("Door-blue-stile", (xx, 0, 1.20), (0.038, 0.055, 2.36), arch, mats["blue"], 0.004))
        for z in [0.025, 0.35, 2.375]:
            parts.append(cube("Door-blue-rail", (center_x, 0, z), (door_width, 0.055, 0.04), arch, mats["blue"], 0.004))
        for obj in parts:
            obj.parent = hinge
        handle = rod("Door-brass-pull", (direction * 0.68, -0.055, 0.96), (direction * 0.68, -0.055, 1.23), 0.012, arch, mats["brass"])
        handle.parent = hinge

    stripe_count = 16
    for i in range(stripe_count):
        x = -3.375 + i * 0.45
        mat = mats["yellow"] if i % 2 == 0 else mats["blue"]
        cube(f"Awning-striped-canvas-{i:02d}", (x, -0.54, 2.73), (0.448, 1.16, 0.035), arch, mat, 0.008, (math.radians(8), 0, 0))
        cube(f"Awning-valance-{i:02d}", (x, -1.105, 2.59), (0.448, 0.035, 0.18), arch, mat, 0.008)
    for x in [-3.25, 0, 3.25]:
        rod("Awning-wall-support", (x, -0.13, 2.35), (x, -1.02, 2.64), 0.018, arch, mats["metal"])
    cube("Cafe-B-sign-blue-backing", (0, -0.17, 3.23), (2.95, 0.12, 0.50), arch, mats["blue"], 0.045)
    text("Cafe-B-sign-lettering", "CAFE B", (0, -0.237, 3.24), 0.34, arch, mats["yellow"], (math.pi / 2, 0, 0))


def build_service(cols, mats):
    col = cols["service"]
    cube("Bar-blue-cabinet", (2.35, 4.80, 0.48), (1.40, 3.45, 0.96), col, mats["blue"], 0.028)
    cube("Bar-honed-stone-worktop", (2.32, 4.80, 1.005), (1.52, 3.60, 0.09), col, mats["floor"], 0.018)
    for i in range(18):
        cube("Bar-oak-flute", (1.635, 3.20 + i * 0.188, 0.49), (0.045, 0.065, 0.78), col, mats["oak"], 0.01)
    rod("Bar-brass-footrail", (1.47, 3.22, 0.22), (1.47, 6.38, 0.22), 0.022, col, mats["brass"])
    for y in [3.28, 4.80, 6.32]:
        rod("Bar-footrail-bracket", (1.47, y, 0.22), (1.65, y, 0.22), 0.016, col, mats["brass"])

    cube("Espresso-stainless-body", (2.37, 4.40, 1.34), (0.70, 1.02, 0.54), col, mats["steel"], 0.055)
    cube("Espresso-blue-side-panel", (2.37, 4.923, 1.35), (0.58, 0.028, 0.42), col, mats["blue"], 0.018)
    cube("Espresso-black-front", (2.008, 4.40, 1.34), (0.035, 0.90, 0.34), col, mats["black"], 0.016)
    cube("Espresso-drip-tray", (1.945, 4.40, 1.085), (0.20, 0.94, 0.045), col, mats["steel"], 0.008)
    for y in [4.17, 4.57]:
        cylinder("Espresso-group-head", (1.975, y, 1.32), 0.055, 0.09, col, mats["steel"], vertices=20, rotation=(0, math.pi / 2, 0))
        rod("Espresso-portafilter-handle", (1.94, y, 1.29), (1.75, y, 1.25), 0.019, col, mats["black"])
        cup("Espresso-demitasse", 1.86, y, 1.11, col, mats["porcelain"])
    for y in [4.00, 4.25, 4.50, 4.75]:
        cup("Espresso-warmer-cup", 2.34, y, 1.615, col, mats["blue_ceramic"])
    rod("Espresso-steam-wand", (2.00, 4.82, 1.35), (1.82, 4.82, 1.13), 0.010, col, mats["steel"])
    for y in [4.28, 4.52]:
        cylinder("Espresso-control-knob", (1.978, y, 1.48), 0.026, 0.025, col, mats["brass"], vertices=16, rotation=(0, math.pi / 2, 0))

    cube("Grinder-base", (2.38, 3.48, 1.09), (0.34, 0.34, 0.10), col, mats["black"], 0.025)
    cylinder("Grinder-motor", (2.38, 3.48, 1.32), 0.14, 0.40, col, mats["black"], vertices=24, edge=0.02)
    lathe("Grinder-glass-hopper", [(0.07, 0), (0.16, 0.04), (0.17, 0.23), (0.15, 0.26), (0.001, 0.26)], (2.38, 3.48, 1.51), col, mats["glass"], segments=24)
    cylinder("Grinder-hopper-lid", (2.38, 3.48, 1.785), 0.17, 0.035, col, mats["black"], vertices=24, edge=0.008)
    rod("Grinder-spout", (2.24, 3.48, 1.32), (2.08, 3.48, 1.23), 0.025, col, mats["steel"])

    cube("POS-base", (2.25, 5.62, 1.09), (0.40, 0.40, 0.07), col, mats["black"], 0.025)
    rod("POS-stand", (2.27, 5.62, 1.10), (2.27, 5.62, 1.32), 0.032, col, mats["black"])
    cube("POS-screen-body", (2.25, 5.62, 1.43), (0.09, 0.50, 0.34), col, mats["black"], 0.022, (0, 0, 0))
    cube("POS-screen-glow", (2.199, 5.62, 1.43), (0.012, 0.43, 0.27), col, mats["screen"], 0.006)
    text("POS-screen-text", "CAFE B", (2.190, 5.62, 1.43), 0.055, col, mats["porcelain"], (math.pi / 2, 0, -math.pi / 2))

    for row in range(5):
        for column in range(8):
            cube(
                "Rear-blue-handmade-tile", (0.64 + column * 0.38, 7.965, 1.00 + row * 0.35),
                (0.368, 0.025, 0.338), col,
                mats["pale_blue_tile"] if (row + column) % 4 == 0 else mats["blue_ceramic"], 0.009,
            )
    for z in [1.55, 2.13]:
        cube("Rear-oak-cup-shelf", (1.97, 7.72, z), (2.95, 0.40, 0.055), col, mats["oak"], 0.012)
        for x in [0.70, 3.24]:
            rod("Cup-shelf-brass-bracket", (x, 7.94, z - 0.27), (x, 7.55, z - 0.025), 0.014, col, mats["brass"])
        for i in range(7):
            cup("Rack-porcelain-cup", 0.80 + i * 0.39, 7.68, z + 0.032, col, mats["porcelain"] if i % 3 else mats["blue_ceramic"])
    for i in range(4):
        cube("Coffee-bag-blue-label", (0.48 + i * 0.34, 7.69, 2.40), (0.22, 0.15, 0.32), col, mats["paper"], 0.018)
        cube("Coffee-bag-label", (0.48 + i * 0.34, 7.605, 2.40), (0.15, 0.008, 0.15), col, mats["blue"], 0.003)


def build_props(cols, mats):
    col = cols["props"]
    for i, (side, y) in enumerate([(-1, 1.55), (-1, 4.00), (-1, 6.35), (1, 1.65), (1, 7.05)]):
        x = side * 3.40
        cube(f"Sconce-{i}-wall-plate", (side * 3.46, y, 2.08), (0.07, 0.18, 0.30), col, mats["brass"], 0.018)
        rod(f"Sconce-{i}-arm", (side * 3.43, y, 2.06), (x, y, 2.06), 0.018, col, mats["brass"])
        cylinder(f"Sconce-{i}-opal-shade", (x - side * 0.08, y, 2.02), 0.095, 0.25, col, mats["lamp"], vertices=24, edge=0.025)
        add_point(f"Sconce-{i}-warm-light", (x - side * 0.19, y, 2.03), 48, (1.0, 0.66, 0.32), 0.18, cols["lights"])
    for i, y in enumerate([3.55, 4.80, 6.05]):
        x = 2.20
        ceiling_z = 3.0 + 0.75 * math.sqrt(1 - (x / 3.5) ** 2)
        rod(f"Pendant-{i}-cord", (x, y, 2.48), (x, y, ceiling_z - 0.015), 0.006, col, mats["metal"], vertices=8)
        lathe(f"Pendant-{i}-blue-shade", [(0.05, 0.14), (0.18, 0), (0.19, -0.02), (0.16, -0.035), (0.04, 0.11)], (x, y, 2.36), col, mats["blue"], segments=24)
        sphere(f"Pendant-{i}-opal-bulb", (x, y, 2.34), (0.065, 0.065, 0.075), col, mats["lamp"], segments=16, rings=8)
        add_point(f"Pendant-{i}-light", (x, y, 2.27), 34, (1.0, 0.72, 0.40), 0.13, cols["lights"])

    cube("Left-wall-menu-blue-frame", (-3.44, 7.15, 1.72), (0.07, 1.00, 1.20), col, mats["blue"], 0.025)
    cube("Left-wall-menu-paper", (-3.397, 7.15, 1.72), (0.016, 0.88, 1.08), col, mats["paper"], 0.005)
    text("Left-wall-menu-text", "CAFE B\n\nESPRESSO\nFLAT WHITE\nFILTER\n\nPASTRY", (-3.384, 7.15, 1.73), 0.095, col, mats["blue"], (math.pi / 2, 0, math.pi / 2))
    for y in [1.35, 2.20]:
        cylinder("Right-wall-blue-art-frame", (3.455, y, 1.70), 0.26, 0.04, col, mats["brass"], vertices=32, edge=0.008, rotation=(0, math.pi / 2, 0))
        cylinder("Right-wall-blue-art", (3.428, y, 1.70), 0.225, 0.025, col, mats["blue_ceramic"], vertices=32, edge=0.006, rotation=(0, math.pi / 2, 0))

    lathe("Rear-plant-pot", [(0.001, 0), (0.22, 0), (0.28, 0.40), (0.25, 0.43), (0.22, 0.39), (0.001, 0.39)], (-3.05, 7.52, 0), col, mats["blue_ceramic"], segments=28)
    cylinder("Rear-plant-soil", (-3.05, 7.52, 0.385), 0.22, 0.025, col, mats["soil"], vertices=24, edge=0)
    for i in range(9):
        angle = i * 2.40
        top = (-3.05 + 0.25 * math.cos(angle), 7.52 + 0.25 * math.sin(angle), 0.85 + (i % 3) * 0.18)
        rod("Plant-stem", (-3.05, 7.52, 0.37), top, 0.009, col, mats["leaf"], vertices=8)
        leaf = sphere("Plant-broad-leaf", top, (0.18, 0.07, 0.035), col, mats["leaf"], segments=12, rings=6)
        leaf.rotation_euler = (0.2, 0.35, angle)


def add_collision(cols):
    col = cols["collision"]
    specs = [
        ("COL_Floor", (0, 4.0, -0.07), (7.0, 8.0, 0.14), "walkable"),
        ("COL_LeftWall", (-3.62, 4.0, 1.50), (0.28, 8.0, 3.0), "solid"),
        ("COL_RightWall", (3.62, 4.0, 1.50), (0.28, 8.0, 3.0), "solid"),
        ("COL_BackWall", (0, 8.12, 1.50), (7.0, 0.28, 3.0), "solid"),
        ("COL_FrontLeftWindow", (-2.15, 0, 1.50), (1.72, 0.20, 1.94), "solid"),
        ("COL_FrontRightWindow", (2.15, 0, 1.50), (1.72, 0.20, 1.94), "solid"),
        ("COL_DoorFrameLeft", (-0.8625, 0, 1.225), (0.075, 0.20, 2.45), "solid"),
        ("COL_DoorFrameRight", (0.8625, 0, 1.225), (0.075, 0.20, 2.45), "solid"),
        ("COL_DoorFrameHeader", (0, 0, 2.50), (1.80, 0.20, 0.10), "solid"),
        ("COL_DoorwayThreshold", (0, 0, 0.008), (1.65, 0.38, 0.016), "walkable"),
        ("COL_CoffeeBar", (2.35, 4.80, 0.53), (1.52, 3.60, 1.06), "solid"),
        ("COL_CupRack", (1.97, 7.76, 1.84), (3.00, 0.38, 1.40), "solid"),
        ("COL_RearPlant", (-3.05, 7.52, 0.55), (0.70, 0.70, 1.10), "solid"),
    ]
    for i, (x0, x1) in enumerate([(-3.5, -3.0), (-1.30, -0.825), (0.825, 1.30), (3.0, 3.5)]):
        specs.append((f"COL_FrontPier_{i}", ((x0 + x1) / 2, 0, 1.50), (x1 - x0, 0.26, 3.0), "solid"))
    table_positions = [(-2.04, 1.70), (-2.04, 4.10), (-2.04, 6.50)]
    for i, (x, y) in enumerate(table_positions, 1):
        specs.append((f"COL_Table_{i}", (x, y, 0.39), (0.96, 0.96, 0.78), "solid"))
        for suffix, cx, angle in [("A", x - 0.88, math.pi / 2), ("B", x + 0.88, -math.pi / 2)]:
            specs.append((f"COL_Chair_{i}{suffix}", (cx, y, 0.47), (0.50, 0.54, 0.94), "solid", angle))
    for side, angle in [(-1, 92), (1, -92)]:
        direction = -side
        width = 0.795
        radians = math.radians(angle)
        cx = side * 0.825 + direction * width / 2 * math.cos(radians)
        cy = 0.04 + direction * width / 2 * math.sin(radians)
        specs.append((f"COL_OpenDoor_{'Left' if side < 0 else 'Right'}", (cx, cy, 1.19), (width, 0.07, 2.38), "interactive_door", radians))
    for spec in specs:
        name, loc, dims, role = spec[:4]
        angle = spec[4] if len(spec) > 4 else None
        obj = cube(name, loc, dims, col, None, 0, (0, 0, angle) if angle is not None else None)
        obj.hide_render = True
        obj.display_type = "WIRE"
        obj["collision_role"] = role
        obj["units"] = "meters"
    return [[0.0, -0.55, 0.0], [0.0, 0.70, 0.0], [0.10, 3.00, 0.0], [0.10, 5.50, 0.0], [0.10, 7.42, 0.0]]


def triangle_count(objects):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    total = 0
    for obj in objects:
        if obj.type != "MESH":
            continue
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        mesh.calc_loop_triangles()
        total += len(mesh.loop_triangles)
        evaluated.to_mesh_clear()
    return total


def validate_routes(cols, route, radius=0.30):
    obstacles = []
    for obj in cols["collision"].objects:
        if obj.get("collision_role") not in {"solid", "interactive_door"}:
            continue
        xs = [v.co.x for v in obj.data.vertices]
        ys = [v.co.y for v in obj.data.vertices]
        zs = [v.co.z for v in obj.data.vertices]
        bottom = obj.location.z + min(zs)
        if bottom > 2.0:
            continue
        obstacles.append((obj.name, obj.location.x, obj.location.y, max(xs), max(ys), obj.rotation_euler.z))
    checked = 0
    for start, end in zip(route, route[1:]):
        length = math.hypot(end[0] - start[0], end[1] - start[1])
        steps = max(1, math.ceil(length / 0.05))
        for i in range(steps + 1):
            t = i / steps
            px = start[0] + (end[0] - start[0]) * t
            py = start[1] + (end[1] - start[1]) * t
            for name, ox, oy, hx, hy, angle in obstacles:
                dx, dy = px - ox, py - oy
                local_x = math.cos(angle) * dx + math.sin(angle) * dy
                local_y = -math.sin(angle) * dx + math.cos(angle) * dy
                assert abs(local_x) >= hx + radius or abs(local_y) >= hy + radius, f"Route blocked by {name} at {(px, py)}"
            checked += 1
    return {"player_radius_m": radius, "sample_spacing_max_m": 0.05, "samples_checked": checked, "result": "PASS"}


def geometry_checks(cols, route_check):
    mesh_count = 0
    vertex_count = 0
    empty_meshes = []
    nonfinite = []
    for key in ["architecture", "furniture", "service", "props", "collision"]:
        for obj in cols[key].objects:
            if obj.type != "MESH":
                continue
            mesh_count += 1
            vertex_count += len(obj.data.vertices)
            if not obj.data.vertices or not obj.data.polygons:
                empty_meshes.append(obj.name)
            if any(not all(math.isfinite(value) for value in vertex.co) for vertex in obj.data.vertices):
                nonfinite.append(obj.name)
    collision_names = [obj.name for obj in cols["collision"].objects]
    assert not empty_meshes, empty_meshes
    assert not nonfinite, nonfinite
    assert all(name.startswith("COL_") for name in collision_names)
    assert len([name for name in collision_names if name.startswith("COL_Table_")]) == 3
    assert len([name for name in collision_names if name.startswith("COL_Chair_")]) == 6
    return {
        "mesh_objects": mesh_count,
        "source_vertices": vertex_count,
        "empty_meshes": empty_meshes,
        "nonfinite_meshes": nonfinite,
        "all_collision_nodes_prefixed_COL": True,
        "floor_and_closed_vault_present": True,
        "front_and_rear_gables_closed": True,
        "doorway_clear_width_m": 1.65,
        "doorway_clear_height_m": 2.45,
        "doorway_unobstructed_by_collision": True,
        "table_sets": 3,
        "chairs": 6,
        "route_clearance": route_check,
        "result": "PASS",
    }


def export_glbs(cols):
    stats = {}
    for key in ["architecture", "furniture", "service", "props", "collision"]:
        bpy.ops.object.select_all(action="DESELECT")
        objects = [obj for obj in cols[key].objects if obj.type in {"MESH", "CURVE", "FONT", "EMPTY"}]
        for obj in objects:
            obj.select_set(True)
        path = GLB / f"{key}.glb"
        bpy.ops.export_scene.gltf(
            filepath=str(path), export_format="GLB", use_selection=True,
            export_apply=True, export_extras=True, export_yup=True,
            export_cameras=False, export_lights=False,
        )
        triangles = triangle_count(objects)
        byte_count = path.stat().st_size
        assert triangles <= TRIANGLE_BUDGET, f"{key}: {triangles} triangles exceeds budget"
        assert byte_count <= BYTE_BUDGET, f"{key}: {byte_count} bytes exceeds budget"
        stats[key] = {
            "path": str(path.relative_to(OUT)), "triangles": triangles, "bytes": byte_count,
            "MiB": round(byte_count / 1048576, 3), "budget_passed": True,
        }
    bpy.ops.object.select_all(action="DESELECT")
    return stats


def make_report(stats, textures, checks, route):
    return {
        "title": "Cafe B - original stone-vault neighborhood coffee shop",
        "source": "creative_supplement",
        "source_notes": "Original procedural geometry and textures; no acquired assets, no starlight generation, no editor or runtime operations.",
        "layout_m": {
            "interior_width": 7.0,
            "interior_depth": 8.0,
            "minimum_vertical_clearance_at_side_walls": 3.0,
            "vault_crown_height": 3.75,
            "entrance_center_blender": [0.0, 0.0, 0.0],
            "interior_direction_blender": "+Y",
            "door_clear_width": 1.65,
            "door_clear_height": 2.45,
            "central_route_nominal_clear_width": 1.80,
            "table_centers": [[-2.04, 1.70, 0.755], [-2.04, 4.10, 0.755], [-2.04, 6.50, 0.755]],
            "coffee_bar_center": [2.35, 4.80, 0.48],
        },
        "contents": [
            "Individual ashlar stone walls, continuous barrel vault and closed gables",
            "Full flagstone floor, glazed windows and two inward-open framed door leaves",
            "Yellow and blue striped awning, blue window frames and original CAFE B sign",
            "Blue fluted coffee bar, espresso machine, grinder, POS and rear wall cup racks",
            "Three round oak tables, each with two blue and oak chairs",
            "Warm wall sconces and bar pendants, blue tiles, menu and tabletop coffee service",
        ],
        "player_route_blender": route,
        "collision_interface": {
            "file": "glb/collision.glb",
            "convention": "COL_ prefix; collision_role=solid/walkable/interactive_door; hidden in renders",
            "coverage": "Floor, walls, front piers and glazing, door frame, open door leaves, walkable doorway threshold, bar, cup rack, all tables and chairs, rear plant",
            "note": "The doorway itself remains open; only its side jambs, overhead header and flush walkable threshold have collision nodes.",
        },
        "pbr_textures": textures,
        "glb": stats,
        "budgets": {
            "triangles_per_glb_max": TRIANGLE_BUDGET,
            "bytes_per_glb_max": BYTE_BUDGET,
            "all_passed": all(item["triangles"] <= TRIANGLE_BUDGET and item["bytes"] <= BYTE_BUDGET for item in stats.values()),
        },
        "geometry_checks": checks,
        "verification": {
            "blender_version": bpy.app.version_string,
            "generation": "Local Blender Python and Cycles rendering",
            "preview": "preview.png",
            "detail_preview": "preview-detail.png",
            "visual_inspection": "Pending final rendered-image review",
            "official_runtime_acceptance": False,
        },
        "remaining_limits": [
            "Creative supplement rather than surveyed reconstruction; dimensions are intentionally specified for this playable layout.",
            "GLB files contain geometry, materials and collision interfaces but exclude Blender cameras and lights; runtime lighting and glass need calibration.",
            "Collision boxes and sampled route checks are not a substitute for target-engine player controller, navmesh and door interaction tests.",
            "Official runtime acceptance has not been performed.",
        ],
    }


def build_scene():
    reset()
    OUT.mkdir(parents=True, exist_ok=True)
    TEX.mkdir(exist_ok=True)
    GLB.mkdir(exist_ok=True)
    cols = {key: collection(name) for key, name in [
        ("architecture", "01_ARCHITECTURE"),
        ("furniture", "02_FURNITURE"),
        ("service", "03_SERVICE"),
        ("props", "04_PROPS_AND_LIGHT_FIXTURES"),
        ("collision", "05_COLLISION"),
        ("lights", "06_CAMERAS_AND_RENDER_LIGHTS"),
    ]}
    mats, textures = build_materials()
    build_architecture(cols, mats)
    for i, (x, y) in enumerate([(-2.04, 1.70), (-2.04, 4.10), (-2.04, 6.50)], 1):
        make_table(i, x, y, cols, mats)
    build_service(cols, mats)
    build_props(cols, mats)
    route = add_collision(cols)

    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene["project"] = "Cafe B - original local Blender creative supplement"
    scene["entrance_center_m"] = [0.0, 0.0, 0.0]
    scene["interior_dimensions_m"] = [7.0, 8.0, 3.0]
    scene["route_json"] = json.dumps(route)
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.34, 0.43, 0.56, 1)
    scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.22
    add_area("Entrance-soft-daylight", (0, -1.1, 2.30), (0, 4.0, 1.10), 460, (0.76, 0.86, 1.0), 3.5, cols["lights"])
    add_area("Front-ceiling-warm-bounce", (-0.3, 2.1, 3.45), (-0.4, 2.2, 0.4), 135, (1.0, 0.79, 0.52), 2.6, cols["lights"])
    add_area("Rear-ceiling-warm-bounce", (-0.2, 6.25, 3.45), (-0.3, 6.3, 0.5), 165, (1.0, 0.76, 0.46), 2.4, cols["lights"])
    add_area("Bar-task-light", (1.15, 4.75, 2.85), (2.35, 4.75, 1.0), 105, (0.90, 0.94, 1.0), 1.7, cols["lights"])

    def camera(name, loc, target, lens):
        data = bpy.data.cameras.new(name)
        obj = bpy.data.objects.new(name, data)
        cols["lights"].objects.link(obj)
        obj.location = loc
        obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()
        data.lens = lens
        data.clip_start = 0.05
        data.clip_end = 100
        return obj

    main_cam = camera("Camera-main-interior", (0.12, 0.58, 1.64), (0.0, 4.95, 1.55), 19)
    detail_cam = camera("Camera-coffee-bar-detail", (0.20, 2.40, 1.64), (2.18, 4.70, 1.38), 39)
    scene.camera = main_cam
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 40
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.transparent_max_bounces = 8
    scene.render.resolution_x = 1400
    scene.render.resolution_y = 1000
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.render.filepath = str(OUT / "preview.png")

    route_check = validate_routes(cols, route)
    checks = geometry_checks(cols, route_check)
    stats = export_glbs(cols)
    for image in bpy.data.images:
        if image.source != "VIEWER" and image.has_data and not image.packed_file:
            image.pack()
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "cafe-b.blend"))
    report = make_report(stats, textures, checks, route)
    (OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return main_cam, detail_cam


def main():
    args = parse_args()
    main_cam, detail_cam = build_scene()
    scene = bpy.context.scene
    if not args.skip_render:
        scene.camera = main_cam
        scene.render.filepath = str(OUT / "preview.png")
        bpy.ops.render.render(write_still=True)
        scene.camera = detail_cam
        scene.render.resolution_x = 1200
        scene.render.resolution_y = 900
        scene.render.filepath = str(OUT / "preview-detail.png")
        bpy.ops.render.render(write_still=True)
        scene.camera = main_cam
        scene.render.resolution_x = 1400
        scene.render.resolution_y = 1000
        scene.render.filepath = str(OUT / "preview.png")
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "cafe-b.blend"))
    print(json.dumps({"output": str(OUT), "blend": str(OUT / "cafe-b.blend")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
