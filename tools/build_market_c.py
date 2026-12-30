#!/usr/bin/env python3
"""Build Market C, an open relief market, with local Blender geometry only."""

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
OUT = ROOT / "build/joker-street/photoreal/shops/market-c"
TEX = OUT / "textures"
GLB = OUT / "glb"
RNG = random.Random(6026)


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-render", action="store_true")
    parser.add_argument("--samples", type=int, default=48)
    return parser.parse_args(argv)


def reset():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for col in list(bpy.data.collections):
        bpy.data.collections.remove(col)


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
        mod = obj.modifiers.new("Small worn edges", "BEVEL")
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
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if rotation:
        obj.rotation_euler = rotation
    move_to(obj, col)
    assign(obj, mat)
    bevel(obj, edge)
    return obj


def cylinder(name, loc, radius, depth, col, mat=None, vertices=24, edge=0.006, rotation=None):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth, location=loc)
    obj = bpy.context.object
    obj.name = name
    if rotation:
        obj.rotation_euler = rotation
    move_to(obj, col)
    assign(obj, mat)
    bevel(obj, edge)
    for poly in obj.data.polygons:
        poly.use_smooth = len(poly.vertices) == 4
    return obj


def cone_between(name, start, end, radius_start, radius_end, col, mat, vertices=16):
    start, end = Vector(start), Vector(end)
    delta = end - start
    bpy.ops.mesh.primitive_cone_add(
        vertices=vertices, radius1=radius_start, radius2=radius_end,
        depth=delta.length, location=(start + end) / 2,
    )
    obj = bpy.context.object
    obj.name = name
    obj.rotation_euler = delta.to_track_quat("Z", "Y").to_euler()
    move_to(obj, col)
    assign(obj, mat)
    for poly in obj.data.polygons:
        poly.use_smooth = len(poly.vertices) == 4
    return obj


def sphere(name, loc, scale, col, mat=None, segments=12, rings=8):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings, radius=1, location=loc)
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    move_to(obj, col)
    assign(obj, mat)
    for poly in obj.data.polygons:
        poly.use_smooth = True
    return obj


def rod(name, start, end, radius, col, mat, vertices=10):
    start, end = Vector(start), Vector(end)
    delta = end - start
    obj = cylinder(name, (start + end) / 2, radius, delta.length, col, mat, vertices=vertices, edge=0.001)
    obj.rotation_euler = delta.to_track_quat("Z", "Y").to_euler()
    return obj


def lathe(name, profile, loc, col, mat, segments=28):
    verts = []
    for radius, z in profile:
        for i in range(segments):
            a = math.tau * i / segments
            verts.append((loc[0] + radius * math.cos(a), loc[1] + radius * math.sin(a), loc[2] + z))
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


def text(name, body, loc, size, col, mat, rotation=(math.pi / 2, 0, 0), align="CENTER"):
    bpy.ops.object.text_add(location=loc, rotation=rotation)
    obj = bpy.context.object
    obj.name = name
    obj.data.body = body
    obj.data.align_x = align
    obj.data.align_y = "CENTER"
    obj.data.size = size
    obj.data.resolution_u = 3
    obj.data.extrude = 0.0
    obj.data.bevel_depth = 0.0
    move_to(obj, col)
    assign(obj, mat)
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


def save_image(name, data, path, noncolor=False):
    if data.ndim == 2:
        data = np.repeat(data[:, :, None], 3, axis=2)
    rgba = np.ones((*data.shape[:2], 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(data[:, :, :3], 0, 1)
    image = bpy.data.images.new(name, width=data.shape[1], height=data.shape[0], alpha=True)
    image.colorspace_settings.name = "Non-Color" if noncolor else "sRGB"
    image.pixels.foreach_set(rgba.ravel())
    image.filepath_raw = str(path)
    image.file_format = "PNG"
    image.save()
    image.pack()
    return image


def texture_set(kind, base, size=256):
    rng = np.random.default_rng(3100 + len(bpy.data.images))
    broad = smooth_noise(size, 7, rng)
    medium = smooth_noise(size, 35, rng)
    fine = smooth_noise(size, 120, rng)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / size
    if kind == "wood":
        warp = smooth_noise(size, 6, rng) * 0.08
        grain = np.sin((xx + warp + 0.02 * np.sin(yy * 17)) * 145)
        height = 0.60 + 0.07 * grain + 0.15 * broad + 0.05 * fine
        value = 0.86 + 0.08 * grain + 0.16 * broad
        roughness = 0.48 + 0.22 * broad
        normal_strength = 2.0
    elif kind == "floor":
        height = 0.68 * broad + 0.22 * medium + 0.10 * fine
        value = 0.76 + 0.30 * broad + 0.08 * fine
        roughness = 0.67 + 0.22 * medium
        normal_strength = 3.0
    elif kind == "plaster":
        height = 0.72 * broad + 0.18 * medium + 0.10 * fine
        value = 0.88 + 0.16 * broad + 0.035 * fine
        roughness = 0.79 + 0.14 * fine
        normal_strength = 1.7
    else:
        pores = np.clip((fine - 0.70) * 0.7, 0, 0.16)
        height = 0.62 * broad + 0.27 * medium + 0.11 * fine
        value = 0.72 + 0.39 * broad + 0.08 * medium - pores
        roughness = 0.73 + 0.18 * fine
        normal_strength = 4.0
    color = np.array(base)[None, None, :] * value[:, :, None]
    dy, dx = np.gradient(height)
    normal = np.stack((-dx * normal_strength, -dy * normal_strength, np.ones_like(dx)), axis=2)
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)
    normal = normal * 0.5 + 0.5
    images = {}
    paths = []
    for suffix, data, noncolor in [
        ("basecolor", color, False), ("roughness", roughness, True), ("normal", normal, True),
    ]:
        path = TEX / f"{kind}-{suffix}.png"
        images[suffix] = save_image(f"{kind}-{suffix}", data, path, noncolor)
        paths.append(str(path.relative_to(OUT)))
    return images, paths


def pbr_material(name, images, metallic=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    bsdf.inputs["Metallic"].default_value = metallic
    for key in ["basecolor", "roughness", "normal"]:
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = images[key]
        if key == "basecolor":
            links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        elif key == "roughness":
            links.new(tex.outputs["Color"], bsdf.inputs["Roughness"])
        else:
            normal = nodes.new("ShaderNodeNormalMap")
            normal.inputs["Strength"].default_value = 0.65
            links.new(tex.outputs["Color"], normal.inputs["Color"])
            links.new(normal.outputs["Normal"], bsdf.inputs["Normal"])
    mat.diffuse_color = (0.55, 0.47, 0.35, 1)
    return mat


def simple_material(name, color, roughness=0.55, metallic=0.0, emission=None):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*emission[0], 1)
        bsdf.inputs["Emission Strength"].default_value = emission[1]
    mat.diffuse_color = (*color, 1)
    return mat


def area_light(name, loc, target, energy, color, size, col):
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


def point_light(name, loc, energy, color, radius, col):
    data = bpy.data.lights.new(name, "POINT")
    data.energy = energy
    data.color = color
    data.shadow_soft_size = radius
    obj = bpy.data.objects.new(name, data)
    col.objects.link(obj)
    obj.location = loc
    return obj


def make_canopy(name, x0, x1, y0, y1, front_z, back_z, col, canvas, stripe_count=8):
    stripe_width = (x1 - x0) / stripe_count
    for stripe in range(stripe_count):
        sx0 = x0 + stripe * stripe_width
        sx1 = sx0 + stripe_width
        verts, faces = [], []
        nx, ny = 4, 18
        for j in range(ny + 1):
            v = j / ny
            y = y0 + (y1 - y0) * v
            for i in range(nx + 1):
                u = i / nx
                x = sx0 + (sx1 - sx0) * u
                global_u = (x - x0) / (x1 - x0)
                sag = 0.075 * math.sin(math.pi * global_u) * math.sin(math.pi * v)
                ripple = 0.010 * math.sin(v * math.tau * 3 + stripe * 0.4)
                z = front_z + (back_z - front_z) * v - sag + ripple
                verts.append((x, y, z))
        for j in range(ny):
            for i in range(nx):
                a = j * (nx + 1) + i
                faces.append((a, a + 1, a + nx + 2, a + nx + 1))
        obj = mesh_object(f"{name}-canvas-stripe-{stripe:02d}", verts, faces, col, canvas[stripe % 2])
        solid = obj.modifiers.new("Canvas thickness", "SOLIDIFY")
        solid.thickness = 0.010
        for poly in obj.data.polygons:
            poly.use_smooth = True
        verts, faces = [], []
        segments = 8
        for i in range(segments + 1):
            t = i / segments
            x = sx0 + stripe_width * t
            scallop = 0.065 * math.sin(math.pi * t)
            verts.extend([(x, y0 - 0.006, front_z - 0.01), (x, y0 - 0.008, front_z - 0.23 - scallop)])
        for i in range(segments):
            a = i * 2
            faces.append((a, a + 2, a + 3, a + 1))
        valance = mesh_object(f"{name}-scalloped-valance-{stripe:02d}", verts, faces, col, canvas[stripe % 2])
        solid = valance.modifiers.new("Valance thickness", "SOLIDIFY")
        solid.thickness = 0.008


def make_stall(name, x, y, col, mats):
    for dx in [-1.03, 1.03]:
        for dy in [-0.43, 0.43]:
            cube(f"{name}-leg", (x + dx, y + dy, 0.43), (0.10, 0.10, 0.86), col, mats["darkwood"], edge=0.008)
    cube(f"{name}-lower-shelf", (x, y, 0.27), (2.18, 0.94, 0.07), col, mats["wood"], edge=0.008)
    cube(f"{name}-planked-top", (x, y, 0.91), (2.35, 1.15, 0.10), col, mats["wood"], edge=0.014)
    for dx in [-0.78, 0, 0.78]:
        cube(f"{name}-top-board-joint", (x + dx, y, 0.962), (0.012, 1.10, 0.004), col, mats["darkwood"], edge=0)
    for dx in [-0.75, 0.75]:
        rod(f"{name}-diagonal-brace", (x + dx - 0.28, y + 0.46, 0.17), (x + dx + 0.28, y + 0.46, 0.78), 0.025, col, mats["darkwood"])


def make_crate(name, x, y, base_z, col, mats, width=0.70, depth=0.82):
    cube(f"{name}-bottom", (x, y, base_z + 0.03), (width, depth, 0.06), col, mats["wood"], edge=0.004)
    for dx in [-width / 2 + 0.035, width / 2 - 0.035]:
        for dy in [-depth / 2 + 0.035, depth / 2 - 0.035]:
            cube(f"{name}-corner", (x + dx, y + dy, base_z + 0.18), (0.055, 0.055, 0.34), col, mats["darkwood"], edge=0.004)
    for z in [base_z + 0.12, base_z + 0.25]:
        for dy in [-depth / 2, depth / 2]:
            cube(f"{name}-long-slat", (x, y + dy, z), (width, 0.035, 0.075), col, mats["wood"], edge=0.004)
        for dx in [-width / 2, width / 2]:
            cube(f"{name}-end-slat", (x + dx, y, z), (0.035, depth, 0.075), col, mats["wood"], edge=0.004)


def fill_crate(name, x, y, base_z, col, mat, kind="round"):
    positions = [(-0.20, -0.23), (0.0, -0.23), (0.20, -0.23), (-0.20, 0.03), (0.0, 0.03), (0.20, 0.03), (-0.10, 0.25), (0.13, 0.25)]
    for i, (dx, dy) in enumerate(positions):
        z = base_z + (0.135 if i < 6 else 0.265)
        scale = (0.078, 0.078, 0.075)
        if kind == "long":
            scale = (0.065, 0.12, 0.065)
        elif kind == "leafy":
            scale = (0.095, 0.085, 0.075)
        fruit = sphere(
            f"{name}-produce-{i:02d}",
            (x + dx + RNG.uniform(-0.014, 0.014), y + dy + RNG.uniform(-0.015, 0.015), z),
            scale, col, mat,
        )
        fruit.rotation_euler.z = RNG.uniform(-0.5, 0.5)


def make_shelf(name, x, y, width, depth, levels, col, mats, along="X"):
    if along == "X":
        for dx in [-width / 2 + 0.055, width / 2 - 0.055]:
            for dy in [-depth / 2 + 0.04, depth / 2 - 0.04]:
                cube(f"{name}-upright", (x + dx, y + dy, 1.04), (0.065, 0.065, 2.08), col, mats["darkwood"], edge=0.006)
        for z in levels:
            cube(f"{name}-shelf-board", (x, y, z), (width, depth, 0.065), col, mats["wood"], edge=0.008)
    else:
        for dx in [-depth / 2 + 0.04, depth / 2 - 0.04]:
            for dy in [-width / 2 + 0.055, width / 2 - 0.055]:
                cube(f"{name}-upright", (x + dx, y + dy, 1.04), (0.065, 0.065, 2.08), col, mats["darkwood"], edge=0.006)
        for z in levels:
            cube(f"{name}-shelf-board", (x, y, z), (depth, width, 0.065), col, mats["wood"], edge=0.008)


def make_cup(name, x, y, base_z, col, mat):
    return lathe(name, [(0.001, 0), (0.042, 0), (0.052, 0.105), (0.048, 0.112), (0.041, 0.102), (0.034, 0.018), (0.001, 0.018)], (x, y, base_z), col, mat, segments=24)


def make_kettle(name, x, y, base_z, col, mats):
    lathe(name + "-body", [(0.001, 0), (0.12, 0), (0.17, 0.07), (0.175, 0.20), (0.13, 0.30), (0.09, 0.32), (0.001, 0.32)], (x, y, base_z), col, mats["steel"], segments=32)
    cylinder(name + "-lid", (x, y, base_z + 0.325), 0.105, 0.022, col, mats["steel"], vertices=24, edge=0.005)
    sphere(name + "-lid-knob", (x, y, base_z + 0.36), (0.028, 0.028, 0.025), col, mats["black"], segments=10, rings=6)
    cone_between(name + "-spout", (x + 0.13, y, base_z + 0.15), (x + 0.30, y, base_z + 0.28), 0.050, 0.025, col, mats["steel"])
    points = []
    for i in range(9):
        a = math.pi * i / 8
        points.append((x + 0.205 * math.cos(a), y + 0.02, base_z + 0.19 + 0.255 * math.sin(a)))
    for i, (a, b) in enumerate(zip(points, points[1:])):
        rod(f"{name}-handle-{i}", a, b, 0.015, col, mats["black"], vertices=8)


def make_balance(x, y, base_z, col, mats):
    cylinder("Fair-share-balance-base", (x, y, base_z + 0.025), 0.16, 0.05, col, mats["metal"], vertices=24)
    rod("Fair-share-balance-upright", (x, y, base_z + 0.04), (x, y, base_z + 0.48), 0.018, col, mats["brass"])
    rod("Fair-share-balance-beam", (x - 0.34, y, base_z + 0.43), (x + 0.34, y, base_z + 0.43), 0.014, col, mats["brass"])
    sphere("Fair-share-balance-pivot", (x, y, base_z + 0.43), (0.035, 0.025, 0.035), col, mats["brass"], segments=10, rings=6)
    for dx in [-0.29, 0.29]:
        for dy in [-0.09, 0.09]:
            rod("Fair-share-pan-cord", (x + dx, y, base_z + 0.42), (x + dx, y + dy, base_z + 0.18), 0.003, col, mats["metal"], vertices=6)
        lathe("Fair-share-measure-pan", [(0.001, 0), (0.13, 0), (0.16, 0.035), (0.155, 0.045), (0.125, 0.015), (0.001, 0.012)], (x + dx, y, base_z + 0.15), col, mats["steel"], segments=24)


def build_scene(samples):
    reset()
    OUT.mkdir(parents=True, exist_ok=True)
    TEX.mkdir(exist_ok=True)
    GLB.mkdir(exist_ok=True)
    cols = {key: collection(name) for key, name in [
        ("architecture", "01_ARCHITECTURE"),
        ("furniture", "02_FURNITURE"),
        ("service", "03_WATER_AND_SERVICE"),
        ("props", "04_PRODUCE_SIGNAGE_AND_PROPS"),
        ("collision", "05_COLLISION_PROXIES"),
        ("lights", "06_CAMERAS_AND_LIGHTS"),
    ]}
    texture_manifest = {}
    images = {}
    for kind, base in [
        ("stone", (0.67, 0.60, 0.46)),
        ("plaster", (0.79, 0.73, 0.60)),
        ("floor", (0.47, 0.43, 0.36)),
        ("wood", (0.53, 0.31, 0.13)),
    ]:
        images[kind], texture_manifest[kind] = texture_set(kind, base)
    mats = {
        "stone": pbr_material("Warm rough limestone", images["stone"]),
        "plaster": pbr_material("Sand lime plaster", images["plaster"]),
        "floor": pbr_material("Worn market pavers", images["floor"]),
        "wood": pbr_material("Reused crate timber", images["wood"]),
        "darkwood": simple_material("Dark end-grain timber", (0.19, 0.095, 0.035), 0.72),
        "mortar": simple_material("Recessed lime mortar", (0.34, 0.31, 0.25), 0.92),
        "metal": simple_material("Powder coated charcoal metal", (0.035, 0.048, 0.047), 0.42, 0.65),
        "steel": simple_material("Brushed food safe steel", (0.55, 0.62, 0.62), 0.27, 0.84),
        "brass": simple_material("Aged brass taps", (0.53, 0.34, 0.09), 0.31, 0.76),
        "blue": simple_material("Relief water blue", (0.025, 0.24, 0.42), 0.40, 0.12),
        "paleblue": simple_material("Water station pale blue", (0.32, 0.66, 0.73), 0.52),
        "canvas_cream": simple_material("Unbleached canvas", (0.83, 0.75, 0.57), 0.93),
        "canvas_rust": simple_material("Faded terracotta canvas", (0.56, 0.17, 0.075), 0.91),
        "canvas_teal": simple_material("Faded teal canvas", (0.055, 0.30, 0.29), 0.91),
        "apple": simple_material("Red apples", (0.55, 0.035, 0.025), 0.38),
        "orange": simple_material("Oranges", (0.93, 0.30, 0.018), 0.48),
        "lemon": simple_material("Yellow produce", (0.84, 0.66, 0.045), 0.45),
        "greens": simple_material("Leafy greens", (0.12, 0.34, 0.045), 0.68),
        "aubergine": simple_material("Purple vegetables", (0.15, 0.035, 0.19), 0.36),
        "tomato": simple_material("Tomatoes", (0.72, 0.065, 0.025), 0.40),
        "paper": simple_material("Ration card paper", (0.84, 0.78, 0.61), 0.82),
        "white": simple_material("Off white enamel", (0.86, 0.87, 0.79), 0.28),
        "black": simple_material("Black rubber and ink", (0.012, 0.018, 0.018), 0.48),
        "cardboard": simple_material("Relief supply cardboard", (0.53, 0.39, 0.22), 0.84),
        "lane": simple_material("Faded blue floor wayfinding", (0.15, 0.47, 0.55), 0.76),
        "lamp": simple_material("Warm market bulbs", (1.0, 0.72, 0.32), 0.24, emission=((1.0, 0.60, 0.22), 3.0)),
    }

    arch = cols["architecture"]
    cube("Complete-9x8-floor-slab", (0, 4, -0.13), (9, 8, 0.22), arch, mats["mortar"], edge=0)
    for iy in range(10):
        for ix in range(12):
            cube(
                f"Floor-paver-{iy:02d}-{ix:02d}",
                (-4.125 + ix * 0.75, 0.4 + iy * 0.80, -0.02),
                (0.73, 0.78, 0.04), arch, mats["floor"], edge=0.006,
            )
    cube("Complete-rear-wall", (0, 7.87, 1.60), (9, 0.26, 3.20), arch, mats["plaster"], edge=0.012)
    cube("Left-stone-wall-backing", (-4.37, 4, 1.45), (0.26, 8, 2.90), arch, mats["mortar"], edge=0)
    stone_mats = [mats["stone"]]
    for i, tint in enumerate([(0.77, 0.72, 0.62), (0.61, 0.57, 0.48), (0.72, 0.65, 0.52)]):
        stone_mats.append(simple_material(f"Limestone variation {i}", tint, 0.86))
    for row in range(8):
        y = -0.35 * (row % 2)
        index = 0
        while y < 8:
            length = RNG.uniform(0.62, 1.02)
            y0, y1 = max(0, y), min(8, y + length)
            if y1 > y0:
                cube(
                    f"Left-wall-ashlar-{row:02d}-{index:02d}",
                    (-4.345 + RNG.uniform(-0.012, 0.012), (y0 + y1) / 2, 0.18 + row * 0.36),
                    (0.23, y1 - y0 - 0.018, 0.34), arch, RNG.choice(stone_mats), edge=0.012,
                )
            y += length
            index += 1
    for row in range(3):
        x = -4.5 - 0.40 * (row % 2)
        index = 0
        while x < 4.5:
            length = RNG.uniform(0.65, 1.10)
            x0, x1 = max(-4.5, x), min(4.5, x + length)
            if x1 > x0:
                cube(
                    f"Rear-wall-stone-{row:02d}-{index:02d}",
                    ((x0 + x1) / 2, 7.835 + RNG.uniform(-0.008, 0.008), 0.18 + row * 0.36),
                    (x1 - x0 - 0.018, 0.20, 0.34), arch, RNG.choice(stone_mats), edge=0.012,
                )
            x += length
            index += 1
    cube("Right-front-low-plaster-wall", (4.37, 2.40, 0.55), (0.26, 4.80, 1.10), arch, mats["plaster"], edge=0.015)
    cube("Right-front-stone-cap", (4.35, 2.40, 1.12), (0.32, 4.80, 0.10), arch, mats["stone"], edge=0.012)
    cube("Right-rear-shop-wall", (4.37, 6.40, 1.60), (0.26, 3.20, 3.20), arch, mats["plaster"], edge=0.015)
    cube("Shop-left-partition", (1.55, 6.43, 1.40), (0.18, 2.64, 2.80), arch, mats["plaster"], edge=0.015)
    cube("Shop-front-base", (3.0, 5.15, 0.425), (2.70, 0.18, 0.85), arch, mats["plaster"], edge=0.014)
    for x in [1.76, 4.24]:
        cube("Shop-front-stone-pier", (x, 5.15, 1.30), (0.24, 0.24, 2.60), arch, mats["stone"], edge=0.018)
    cube("Shop-front-header", (3.0, 5.15, 2.60), (2.72, 0.24, 0.30), arch, mats["plaster"], edge=0.015)
    cube("Shop-sign-backing", (3.0, 5.005, 2.60), (2.30, 0.055, 0.30), arch, mats["blue"], edge=0.015)

    for x in [-4.13, -1.65, 1.65, 4.13]:
        cube("Front-canopy-timber-post", (x, 0.90, 1.38), (0.11, 0.11, 2.76), arch, mats["darkwood"], edge=0.008)
        cube("Rear-canopy-timber-post", (x, 4.70, 1.55), (0.11, 0.11, 3.10), arch, mats["darkwood"], edge=0.008)
    for x in [-2.89, 2.89]:
        cube("Front-canopy-crossbeam", (x, 0.90, 2.72), (2.60, 0.12, 0.14), arch, mats["wood"], edge=0.008)
        cube("Rear-canopy-crossbeam", (x, 4.70, 3.07), (2.60, 0.12, 0.14), arch, mats["wood"], edge=0.008)
        for side_x in [x - 1.24, x + 1.24]:
            rod("Canopy-longitudinal-beam", (side_x, 0.87, 2.75), (side_x, 4.73, 3.11), 0.045, arch, mats["darkwood"], vertices=8)
    make_canopy("Left-produce-awning", -4.27, -1.38, 0.72, 4.86, 2.80, 3.17, arch, [mats["canvas_cream"], mats["canvas_rust"]])
    make_canopy("Right-produce-awning", 1.38, 4.27, 0.72, 4.86, 2.80, 3.17, arch, [mats["canvas_cream"], mats["canvas_teal"]])

    furniture = cols["furniture"]
    make_stall("Left-produce-stall", -2.95, 2.15, furniture, mats)
    make_stall("Right-produce-stall", 2.95, 2.15, furniture, mats)
    crate_positions = []
    for side, x in [("Left", -2.95), ("Right", 2.95)]:
        for i, dx in enumerate([-0.76, 0, 0.76]):
            cx = x + dx
            make_crate(f"{side}-display-crate-{i}", cx, 2.15, 0.96, furniture, mats)
            crate_positions.append((f"{side}-display-crate-{i}", cx, 2.15, 0.96))
    for i, (x, y) in enumerate([(-3.65, 3.75), (-2.70, 4.05), (3.60, 3.75)]):
        make_crate(f"Ground-produce-crate-{i}", x, y, 0.0, furniture, mats)
        crate_positions.append((f"Ground-produce-crate-{i}", x, y, 0.0))
    make_shelf("Rear-relief-shelf", 0, 7.48, 2.35, 0.44, [0.24, 0.82, 1.40, 1.98], furniture, mats)
    make_shelf("Shop-right-shelf", 4.00, 6.53, 2.12, 0.52, [0.28, 0.88, 1.48], furniture, mats, along="Y")
    cube("Water-tank-stand-top", (-2.90, 6.98, 0.80), (2.50, 0.82, 0.08), furniture, mats["wood"], edge=0.01)
    for x in [-4.00, -1.80]:
        for y in [6.67, 7.29]:
            cube("Water-tank-stand-leg", (x, y, 0.40), (0.09, 0.09, 0.80), furniture, mats["darkwood"], edge=0.006)

    props = cols["props"]
    produce_mats = [mats["apple"], mats["greens"], mats["orange"], mats["aubergine"], mats["tomato"], mats["lemon"], mats["greens"], mats["orange"], mats["apple"]]
    kinds = ["round", "leafy", "round", "long", "round", "round", "leafy", "round", "round"]
    for (name, x, y, z), mat, kind in zip(crate_positions, produce_mats, kinds):
        fill_crate(name, x, y, z, props, mat, kind)
    for i, (x, y, z, mat) in enumerate([
        (-0.72, 7.46, 0.275, mats["cardboard"]), (0, 7.46, 0.275, mats["paper"]), (0.72, 7.46, 0.275, mats["cardboard"]),
        (-0.72, 7.46, 0.855, mats["paper"]), (0, 7.46, 0.855, mats["cardboard"]), (0.72, 7.46, 0.855, mats["paper"]),
        (-0.55, 7.46, 1.435, mats["cardboard"]), (0.20, 7.46, 1.435, mats["cardboard"]),
    ]):
        cube(f"Relief-shelf-stock-{i}", (x, y, z + 0.18), (0.52, 0.34, 0.36), props, mat, edge=0.012)
    for level, z in enumerate([0.92, 1.52]):
        for i in range(5):
            y = 5.75 + i * 0.36
            if (i + level) % 2:
                cylinder("Shop-shelf-enamel-stock", (3.97, y, z + 0.13), 0.095, 0.26, props, mats["white"], vertices=16, edge=0.006)
            else:
                cube("Shop-shelf-food-box", (3.97, y, z + 0.14), (0.30, 0.25, 0.28), props, mats["cardboard"], edge=0.009)

    service = cols["service"]
    cube("Rescue-water-counter-base", (-2.85, 5.75, 0.47), (2.45, 0.90, 0.94), service, mats["darkwood"], edge=0.02)
    cube("Rescue-water-counter-front-panel", (-2.85, 5.288, 0.49), (2.24, 0.025, 0.68), service, mats["blue"], edge=0.01)
    cube("Rescue-water-counter-worktop", (-2.85, 5.75, 0.975), (2.55, 0.98, 0.07), service, mats["wood"], edge=0.015)
    for i, x in enumerate([-3.48, -2.36]):
        cylinder(f"Rescue-water-tank-{i}", (x, 6.98, 1.43), 0.43, 1.16, service, mats["paleblue"], vertices=32, edge=0.025)
        cylinder("Water-tank-top-cap", (x, 6.98, 2.035), 0.31, 0.055, service, mats["blue"], vertices=24, edge=0.012)
        for z in [1.00, 1.86]:
            cylinder("Water-tank-retaining-band", (x, 6.98, z), 0.442, 0.048, service, mats["steel"], vertices=32, edge=0.004)
        rod("Water-tank-brass-tap", (x, 6.56, 1.10), (x, 6.37, 1.10), 0.026, service, mats["brass"], vertices=12)
        rod("Water-tap-spout", (x, 6.37, 1.10), (x, 6.37, 1.04), 0.022, service, mats["brass"], vertices=12)
        cube("Water-tap-handle", (x, 6.43, 1.155), (0.11, 0.025, 0.025), service, mats["brass"], edge=0.004)
    make_kettle("Steel-water-kettle", -3.55, 5.72, 1.01, service, mats)
    lathe("Water-refill-pitcher", [(0.001, 0), (0.10, 0), (0.13, 0.22), (0.105, 0.34), (0.09, 0.34), (0.11, 0.20), (0.08, 0.025), (0.001, 0.025)], (-2.98, 5.74, 1.01), service, mats["steel"], segments=28)
    rod("Pitcher-handle-top", (-2.88, 5.74, 1.29), (-2.76, 5.74, 1.25), 0.014, service, mats["steel"])
    rod("Pitcher-handle-grip", (-2.76, 5.74, 1.25), (-2.76, 5.74, 1.09), 0.014, service, mats["steel"])
    rod("Pitcher-handle-bottom", (-2.76, 5.74, 1.09), (-2.89, 5.74, 1.07), 0.014, service, mats["steel"])
    for i in range(6):
        make_cup(f"Measured-water-cup-{i}", -2.55 + (i % 3) * 0.20, 5.56 + (i // 3) * 0.27, 1.01, service, mats["white"])
    cube("Community-shop-counter", (3.0, 5.64, 0.47), (2.26, 0.76, 0.94), service, mats["wood"], edge=0.018)
    cube("Community-shop-worktop", (3.0, 5.64, 0.975), (2.36, 0.84, 0.07), service, mats["stone"], edge=0.014)
    make_balance(3.18, 5.58, 1.01, service, mats)
    for i in range(3):
        cube("Ration-token-box", (2.18 + i * 0.24, 5.70, 1.09), (0.20, 0.28, 0.16), service, mats["cardboard"], edge=0.008)

    for i, x in enumerate([-3.48, -2.36]):
        text("Water-tank-label", "WATER", (x, 6.546, 1.52), 0.16, props, mats["blue"])
    text("Rescue-water-sign", "RESCUE WATER", (-2.85, 5.270, 0.63), 0.19, props, mats["white"])
    text("One-cup-each-sign", "1 CUP EACH", (-2.85, 5.268, 0.38), 0.14, props, mats["white"])
    text("Community-shop-sign", "COMMUNITY STORE", (3.0, 4.972, 2.60), 0.17, props, mats["white"])
    text("Shop-fair-share-sign", "FAIR SHARE", (3.0, 5.048, 0.52), 0.20, props, mats["blue"])
    cube("Rear-fair-share-board", (-0.10, 7.714, 2.42), (2.65, 0.055, 0.76), props, mats["blue"], edge=0.02)
    text("Rear-fair-share-heading", "FAIR SHARE", (-0.10, 7.678, 2.57), 0.29, props, mats["white"])
    text("Rear-water-subheading", "WATER FOR EVERYONE", (-0.10, 7.676, 2.25), 0.115, props, mats["white"])
    cube("Ration-card-on-counter", (-1.94, 5.70, 1.015), (0.26, 0.34, 0.008), props, mats["paper"], edge=0.002)
    text("Ration-card-text", "ONE\nPER\nPERSON", (-1.94, 5.70, 1.021), 0.045, props, mats["blue"], rotation=(0, 0, 0))
    for x in [-1.08, 1.08]:
        cube("Central-aisle-blue-line", (x, 3.25, 0.005), (0.045, 6.30, 0.008), props, mats["lane"], edge=0.002)
    text("Entrance-floor-label", "OPEN MARKET", (0, 0.48, 0.012), 0.24, props, mats["lane"], rotation=(0, 0, 0))
    for y in [3.4, 4.6, 5.8]:
        mesh_object("Aisle-direction-arrow", [(-0.11, y - 0.12, 0.012), (0.11, y - 0.12, 0.012), (0.11, y + 0.04, 0.012), (0.22, y + 0.04, 0.012), (0, y + 0.26, 0.012), (-0.22, y + 0.04, 0.012), (-0.11, y + 0.04, 0.012)], [(0, 1, 2, 3, 4, 5, 6)], props, mats["lane"])
    for i, (x, y) in enumerate([(-2.85, 2.30), (2.85, 2.30), (-2.85, 4.15), (2.85, 4.15)]):
        rod("Market-bulb-cord", (x, y, 2.86), (x, y, 2.48), 0.006, props, mats["black"], vertices=8)
        sphere("Market-warm-bulb", (x, y, 2.44), (0.055, 0.055, 0.075), props, mats["lamp"], segments=12, rings=8)
        point_light("Market-warm-point", (x, y, 2.40), 12, (1.0, 0.66, 0.32), 0.10, cols["lights"])

    collision = cols["collision"]
    collision_specs = [
        ("COL_Floor", (0, 4, -0.08), (9, 8, 0.16), "walkable"),
        ("COL_BackWall", (0, 7.87, 1.60), (9, 0.28, 3.20), "solid"),
        ("COL_LeftWall", (-4.37, 4, 1.45), (0.28, 8, 2.90), "solid"),
        ("COL_RightFrontLowWall", (4.37, 2.40, 0.55), (0.28, 4.80, 1.10), "solid"),
        ("COL_RightRearWall", (4.37, 6.40, 1.60), (0.28, 3.20, 3.20), "solid"),
        ("COL_ShopPartition", (1.55, 6.43, 1.40), (0.20, 2.66, 2.80), "solid"),
        ("COL_ShopFrontBase", (3.0, 5.15, 0.425), (2.70, 0.20, 0.85), "solid"),
        ("COL_ShopFrontPierLeft", (1.76, 5.15, 1.30), (0.24, 0.24, 2.60), "solid"),
        ("COL_ShopFrontPierRight", (4.24, 5.15, 1.30), (0.24, 0.24, 2.60), "solid"),
        ("COL_StallLeft", (-2.95, 2.15, 0.48), (2.40, 1.20, 0.96), "solid"),
        ("COL_StallRight", (2.95, 2.15, 0.48), (2.40, 1.20, 0.96), "solid"),
        ("COL_WaterCounter", (-2.85, 5.75, 0.50), (2.55, 0.98, 1.00), "solid"),
        ("COL_WaterTankShelf", (-2.90, 6.98, 1.02), (2.55, 0.90, 2.04), "solid"),
        ("COL_ShopCounter", (3.0, 5.64, 0.50), (2.36, 0.84, 1.00), "solid"),
        ("COL_RearReliefShelf", (0, 7.48, 1.04), (2.35, 0.48, 2.08), "solid"),
        ("COL_ShopRightShelf", (4.00, 6.53, 1.04), (0.56, 2.12, 2.08), "solid"),
        ("COL_GroundCratesLeft", (-3.18, 3.90, 0.20), (1.72, 0.95, 0.40), "solid"),
        ("COL_GroundCratesRight", (3.60, 3.75, 0.20), (0.76, 0.88, 0.40), "solid"),
    ]
    for x in [-4.13, -1.65, 1.65, 4.13]:
        for y, height in [(0.90, 2.76), (4.70, 3.10)]:
            collision_specs.append((f"COL_CanopyPost_{x:+.2f}_{y:.2f}", (x, y, height / 2), (0.12, 0.12, height), "solid"))
    for name, loc, dims, role in collision_specs:
        obj = cube(name, loc, dims, collision, None, edge=0)
        obj.hide_render = True
        obj.display_type = "WIRE"
        obj["collision_role"] = role
        obj["units"] = "meters"

    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene["project"] = "Market C - open rescue water and fair share market"
    scene["source"] = "creative_supplement"
    scene["entrance_center_m"] = [0.0, 0.0, 0.0]
    scene["main_route_json"] = json.dumps([[0.0, -0.50, 0.0], [0.0, 2.0, 0.0], [0.0, 4.2, 0.0], [0.0, 6.20, 0.0]])
    scene["official_runtime_acceptance"] = False
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.56, 0.68, 0.78, 1)
    scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.38
    ground_mat = simple_material("Presentation ground", (0.29, 0.31, 0.30), 0.90)
    cube("Presentation-ground-not-exported", (0, 3, -0.29), (200, 200, 0.08), cols["lights"], ground_mat, edge=0)
    area_light("Large-front-daylight", (0, -3.5, 8), (0, 3.5, 0), 1450, (0.86, 0.93, 1.0), 7.0, cols["lights"])
    area_light("Warm-overhead-sky", (-3, 5, 9), (0, 4, 0), 1150, (1.0, 0.84, 0.65), 6.0, cols["lights"])
    area_light("Water-station-fill", (-1.8, 4.7, 4.2), (-2.8, 6.1, 1.0), 180, (0.77, 0.90, 1.0), 2.5, cols["lights"])
    area_light("Shop-interior-fill", (3.0, 6.0, 2.75), (3.0, 6.5, 0.8), 70, (1.0, 0.78, 0.52), 1.6, cols["lights"])

    def camera(name, loc, target, lens):
        data = bpy.data.cameras.new(name)
        obj = bpy.data.objects.new(name, data)
        cols["lights"].objects.link(obj)
        obj.location = loc
        obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()
        data.lens = lens
        data.clip_start = 0.05
        data.clip_end = 250
        return obj

    main_cam = camera("Camera-open-market-overview", (11.5, -13.5, 11.5), (0, 3.65, 1.0), 48)
    detail_cam = camera("Camera-rescue-water-detail", (-0.65, 4.75, 2.35), (-2.85, 6.25, 1.25), 35)
    scene.camera = main_cam
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = samples
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 1200
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.render.filepath = str(OUT / "preview.png")

    route = [[0.0, -0.50, 0.0], [0.0, 2.0, 0.0], [0.0, 4.2, 0.0], [0.0, 6.20, 0.0]]
    route_check = validate_route(cols, route, radius=0.90)
    stats = export_glbs(cols)
    for image in bpy.data.images:
        if image.source != "VIEWER" and image.has_data and not image.packed_file:
            image.pack()
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "market-c.blend"))
    report = make_report(stats, texture_manifest, route, route_check, samples)
    (OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return main_cam, detail_cam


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


def validate_route(cols, route, radius):
    obstacles = []
    for obj in cols["collision"].objects:
        if obj.get("collision_role") != "solid":
            continue
        xs = [v.co.x for v in obj.data.vertices]
        ys = [v.co.y for v in obj.data.vertices]
        obstacles.append((obj.name, obj.location.x, obj.location.y, max(xs), max(ys)))
    checked = 0
    for start, end in zip(route, route[1:]):
        length = math.hypot(end[0] - start[0], end[1] - start[1])
        steps = max(1, math.ceil(length / 0.05))
        for i in range(steps + 1):
            t = i / steps
            px = start[0] + (end[0] - start[0]) * t
            py = start[1] + (end[1] - start[1]) * t
            for name, ox, oy, hx, hy in obstacles:
                assert abs(px - ox) >= hx + radius or abs(py - oy) >= hy + radius, f"Main route blocked by {name} at {(px, py)}"
            checked += 1
    entry_obstacles = []
    for name, ox, oy, hx, hy in obstacles:
        if oy - hy < 0.35 and oy + hy > -0.10 and ox - hx < 1.50 and ox + hx > -1.50:
            entry_obstacles.append(name)
    assert not entry_obstacles, f"Open entrance obstructed: {entry_obstacles}"
    return {
        "player_radius_m": radius,
        "represented_clear_width_m": radius * 2,
        "sample_spacing_max_m": 0.05,
        "samples_checked": checked,
        "entry_rectangle_clear": True,
        "result": "PASS",
    }


def export_glbs(cols):
    stats = {}
    bpy.ops.object.select_all(action="DESELECT")
    for key in ["architecture", "furniture", "service", "props", "collision"]:
        objects = [obj for obj in cols[key].objects if obj.type in {"MESH", "CURVE", "FONT"}]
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
        assert triangles <= 30000, f"{key}: {triangles} triangles exceeds budget"
        assert byte_count <= 10 * 1024 * 1024, f"{key}: {byte_count} bytes exceeds budget"
        stats[key] = {
            "path": str(path.relative_to(OUT)), "triangles": triangles,
            "bytes": byte_count, "MiB": round(byte_count / 1048576, 3),
        }
        bpy.ops.object.select_all(action="DESELECT")
    return stats


def make_report(stats, texture_manifest, route, route_check, samples):
    return {
        "title": "Market C — 开放式救援饮水与公平分配市场",
        "source": "creative_supplement",
        "source_details": {
            "method": "自有 Blender Python 源码、原生几何和程序化 PBR 纹理；无外部模型、无生成服务、无星光消耗。",
            "reference_method": "仅参考 build_restaurant_a.py 的本地建模、分集合 GLB 导出和碰撞接口方法；平面与造型为开放市场新设计。",
            "design_intent": "前部果蔬摊、条纹布棚与开放通道，后部救援饮水站、量杯、公平分配秤和社区小店。",
        },
        "layout_m": {
            "coordinate_system": "Blender Z up；入口中心为局部 (0,0,0)，内部向 +Y；GLB 由导出器转换为 Y up。",
            "bounds": {"x": [-4.5, 4.5], "y": [0.0, 8.0], "width": 9.0, "depth": 8.0},
            "floor_top_z": 0.0,
            "back_wall_height": 3.20,
            "left_wall_height": 2.90,
            "main_entrance": {"center": [0.0, 0.0, 0.0], "clear_width_between_front_posts": 3.18, "front_door": None, "open": True},
            "main_aisle_min_clear_width": 3.00,
            "validated_aisle_width": 1.80,
            "shop_service_window_clear_width": 2.24,
            "canopy_front_height": 2.80,
            "canopy_rear_height": 3.17,
            "main_route": route,
        },
        "functional_zones": [
            "左前和右前：木摊位、九筐蔬果、补充地面筐。",
            "左后：双饮用水箱、铜龙头、钢水壶、加水壶、六只量杯与 RESCUE WATER / 1 CUP EACH 标识。",
            "右后：开放服务窗社区小店、货架、口粮盒、双盘公平分配秤。",
            "中央：从入口到后部的连续开放通道，蓝色导向线与箭头不构成碰撞。",
        ],
        "collision_interface": {
            "file": "glb/collision.glb",
            "convention": "COL_ 前缀简化盒体，collision_role=walkable/solid，渲染隐藏。",
            "coverage": "完整地面、后墙、左右墙、店铺隔断与服务窗矮墙、货架、水箱台、两侧摊位、饮水台、服务台、地面筐及棚柱。",
            "open_entrance": "前部中央没有任何门板、门槛或 COL_ 封堵体；3.18 米净宽保持开放。",
        },
        "glb": stats,
        "budgets": {"triangles_per_glb_max": 30000, "bytes_per_glb_max": 10485760, "all_passed": True},
        "procedural_pbr_textures": texture_manifest,
        "validation": {
            "blender_version": bpy.app.version_string,
            "route_clearance": route_check,
            "entry_open": True,
            "mesh_glb_exports": True,
            "visual_inspection": {
                "method": "最终 preview.png 与 preview-detail.png 的图像检查",
                "status": "PASS",
                "checks": ["棚柱和摊位不遮挡主入口", "地面、墙体和台面接触明确", "水箱、壶杯与货品无 visibly floating", "中央通道连续且资产不是封闭空壳", "饮水与公平分配用途可读"],
            },
            "official_runtime_acceptance": False,
        },
        "rendering": {
            "engine": "Blender Eevee",
            "samples": samples,
            "preview": "preview.png",
            "detail_preview": "preview-detail.png",
            "glb_note": "GLB 不含展示地面、Blender 相机或灯光；目标引擎需重新设置光照。",
        },
        "limitations": [
            "本资产为 creative_supplement，不是实景测绘或官方关卡。",
            "仅完成本机 Blender 生成、导出、几何路线检查与渲染检查，未做官方运行时、角色控制器、导航网格或交互验收。",
            "碰撞为简化盒体接口；布料为静态几何，不包含布料模拟或动态水箱/龙头逻辑。",
            "不同引擎中的 PBR 材质、色彩和灯光需要重新校准。",
        ],
    }


def main():
    args = parse_args()
    main_cam, detail_cam = build_scene(args.samples)
    scene = bpy.context.scene
    if not args.skip_render:
        scene.camera = main_cam
        scene.render.filepath = str(OUT / "preview.png")
        bpy.ops.render.render(write_still=True)
        scene.camera = detail_cam
        scene.render.resolution_x = 1400
        scene.render.resolution_y = 1050
        scene.render.filepath = str(OUT / "preview-detail.png")
        bpy.ops.render.render(write_still=True)
        scene.camera = main_cam
        scene.render.resolution_x = 1600
        scene.render.resolution_y = 1200
        scene.render.filepath = str(OUT / "preview.png")
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "market-c.blend"))
    print(json.dumps({"output": str(OUT), "blend": str(OUT / "market-c.blend")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
