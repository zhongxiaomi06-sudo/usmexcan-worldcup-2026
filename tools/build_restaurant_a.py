#!/usr/bin/env python3
"""Build the video-informed Restaurant A demonstration using Blender only."""

import argparse
import json
import math
import os
import random
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build/joker-street/photoreal/shops/restaurant-a"
TEX = OUT / "textures"
GLB = OUT / "glb"
RNG = random.Random(1407)


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-render", action="store_true")
    return parser.parse_args(argv)


def reset():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for data in list(bpy.data.collections):
        if data.name != "Collection":
            bpy.data.collections.remove(data)
    base = bpy.data.collections.get("Collection")
    if base:
        bpy.data.collections.remove(base)


def collection(name):
    col = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(col)
    return col


def move_to(obj, col):
    for old in list(obj.users_collection):
        old.objects.unlink(obj)
    col.objects.link(obj)
    return obj


def image_from_array(name, array, path, noncolor=False):
    h, w = array.shape[:2]
    if array.ndim == 2:
        array = np.repeat(array[:, :, None], 3, axis=2)
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(array[:, :, :3], 0, 1)
    image = bpy.data.images.new(name, width=w, height=h, alpha=True)
    image.colorspace_settings.name = "Non-Color" if noncolor else "sRGB"
    image.pixels.foreach_set(rgba.ravel())
    image.filepath_raw = str(path)
    image.file_format = "PNG"
    image.save()
    image.pack()
    return image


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


def fbm(size, rng):
    result = np.zeros((size, size), dtype=np.float32)
    weight = 0.0
    for cells, amp in [(4, 0.42), (9, 0.27), (19, 0.17), (43, 0.09), (97, 0.05)]:
        result += smooth_noise(size, cells, rng) * amp
        weight += amp
    return result / weight


def texture_set(kind, base, size=512):
    rng = np.random.default_rng(2026 + len(bpy.data.images))
    broad = fbm(size, rng)
    fine = smooth_noise(size, 180, rng)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / size
    if kind == "stone":
        height = 0.64 * broad + 0.25 * fine + 0.11 * smooth_noise(size, 65, rng)
        pores = np.clip((smooth_noise(size, 90, rng) - 0.72) * 1.1, 0, 0.20)
        value = 0.70 + broad * 0.44 + fine * 0.08 - pores
        color = np.array(base)[None, None, :] * value[:, :, None]
        rough = 0.73 + fine * 0.19
    elif kind == "floor":
        height = 0.7 * broad + 0.3 * fine
        value = 0.78 + broad * 0.29 + fine * 0.07
        color = np.array(base)[None, None, :] * value[:, :, None]
        rough = 0.58 + broad * 0.23
    elif kind == "wood":
        warp = smooth_noise(size, 7, rng) * 0.10
        grain = np.sin((xx + warp + 0.025 * np.sin(yy * 19)) * 150)
        grain2 = np.sin((xx + warp * 0.4) * 410 + yy * 7)
        height = 0.58 + 0.08 * grain + 0.025 * grain2 + 0.12 * broad
        value = 0.88 + 0.07 * grain + 0.025 * grain2 + broad * 0.16
        color = np.array(base)[None, None, :] * value[:, :, None]
        rough = 0.36 + 0.15 * broad + 0.04 * grain
    elif kind == "plaster":
        height = 0.78 * broad + 0.22 * fine
        value = 0.88 + broad * 0.17 + fine * 0.035
        color = np.array(base)[None, None, :] * value[:, :, None]
        rough = 0.78 + fine * 0.13
    elif kind == "copper":
        hammer = smooth_noise(size, 55, rng)
        height = 0.55 * hammer + 0.25 * broad + 0.20 * fine
        value = 0.77 + hammer * 0.33 + broad * 0.12
        color = np.array(base)[None, None, :] * value[:, :, None]
        rough = 0.25 + hammer * 0.22
    else:
        raise ValueError(kind)
    dy, dx = np.gradient(height)
    strength = 12.0 if kind == "stone" else (5.0 if kind == "copper" else 2.2)
    normal = np.stack((-dx * strength, -dy * strength, np.ones_like(dx)), axis=2)
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)
    normal = normal * 0.5 + 0.5
    paths = []
    images = {}
    for suffix, data, noncolor in [
        ("basecolor", color, False),
        ("roughness", rough, True),
        ("normal", normal, True),
    ]:
        path = TEX / f"{kind}-{suffix}.png"
        paths.append(str(path.relative_to(OUT)))
        images[suffix] = image_from_array(f"{kind}-{suffix}", data, path, noncolor)
    return images, paths


def patterned_tile():
    size = 512
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / size
    u = (xx * 4) % 1
    v = (yy * 4) % 1
    dx = np.abs(u - 0.5)
    dy = np.abs(v - 0.5)
    radius = np.sqrt((u - 0.5) ** 2 + (v - 0.5) ** 2)
    ring = np.exp(-((radius - 0.28) / 0.025) ** 2)
    petals = np.exp(-((np.sin(np.arctan2(v - 0.5, u - 0.5) * 4) * 0.12 + radius - 0.19) / 0.035) ** 2)
    border = ((dx > 0.465) | (dy > 0.465)).astype(np.float32)
    motif = np.clip(ring + petals * 0.8 + border * 0.35, 0, 1)
    rng = np.random.default_rng(99)
    noise = smooth_noise(size, 90, rng)
    c0 = np.array([0.69, 0.66, 0.56])
    c1 = np.array([0.27, 0.31, 0.30])
    color = c0[None, None, :] * (1 - motif[:, :, None]) + c1[None, None, :] * motif[:, :, None]
    color *= (0.91 + noise[:, :, None] * 0.13)
    rough = 0.32 + noise * 0.18
    dy, dx = np.gradient(motif * 0.08 + noise * 0.04)
    normal = np.stack((-dx * 2, -dy * 2, np.ones_like(dx)), axis=2)
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)
    normal = normal * 0.5 + 0.5
    images = {}
    paths = []
    for suffix, data, noncolor in [("basecolor", color, False), ("roughness", rough, True), ("normal", normal, True)]:
        path = TEX / f"tile-{suffix}.png"
        paths.append(str(path.relative_to(OUT)))
        images[suffix] = image_from_array(f"tile-{suffix}", data, path, noncolor)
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
        tex.projection_blend = 0.25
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
    normal.inputs["Strength"].default_value = 0.85 if "limestone" in name.lower() else 0.65
    links.new(textures["normal"].outputs["Color"], normal.inputs["Color"])
    links.new(normal.outputs["Normal"], bsdf.inputs["Normal"])
    mat.diffuse_color = (*([0.5, 0.4, 0.28] if tint is None else tint), 1)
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
        bsdf.inputs["Transmission Weight"].default_value = 0.75
        bsdf.inputs["IOR"].default_value = 1.45
        mat.surface_render_method = "DITHERED"
    mat.diffuse_color = (*color, alpha)
    return mat


def assign(obj, mat):
    if mat:
        obj.data.materials.append(mat)
    return obj


def bevel(obj, width=0.02, segments=1):
    if width:
        mod = obj.modifiers.new("Soft real-world edges", "BEVEL")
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


def cube(name, loc, dims, col, mat=None, edge=0.015, rotation=None):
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


def cylinder(name, loc, radius, depth, col, mat=None, vertices=32, edge=0.008, rotation=None):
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


def sphere(name, loc, scale, col, mat=None, segments=20, rings=12):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings, radius=1, location=loc)
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    move_to(obj, col)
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


def lathe(name, profile, loc, col, mat, segments=48, flutes=0):
    verts = []
    for j, (radius, z) in enumerate(profile):
        for i in range(segments):
            a = 2 * math.pi * i / segments
            r = radius + (flutes * math.sin(a * segments / 2) if 0 < j < len(profile) - 1 else 0)
            verts.append((loc[0] + r * math.cos(a), loc[1] + r * math.sin(a), loc[2] + z))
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
    bpy.ops.object.text_add(location=loc, rotation=rotation)
    obj = bpy.context.object
    obj.name = name
    obj.data.body = body
    obj.data.align_x = align
    obj.data.align_y = "CENTER"
    obj.data.size = size
    obj.data.extrude = 0.0008
    obj.data.bevel_depth = 0.0004
    move_to(obj, col)
    assign(obj, mat)
    bpy.ops.object.convert(target="MESH")
    return bpy.context.object


def wedge(name, y0, y1, a0, a1, rx0, rz0, rx1, rz1, spring, col, mat):
    verts = []
    for y in [y0, y1]:
        for rx, rz in [(rx0, rz0), (rx1, rz1)]:
            for a in [a0, a1]:
                verts.append((rx * math.cos(a), y, spring + rz * math.sin(a)))
    faces = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    obj = mesh_object(name, verts, faces, col, mat)
    bevel(obj, 0.012, 1)
    return obj


def vertical_arch(name, cx, y, zc, inner, outer, depth, col, mat, segments=18):
    verts = []
    for yy in [y - depth / 2, y + depth / 2]:
        for radius in [inner, outer]:
            for i in range(segments + 1):
                a = math.pi * i / segments
                verts.append((cx + radius * math.cos(a), yy, zc + radius * math.sin(a)))
    n = segments + 1
    faces = []
    for i in range(segments):
        faces.extend([
            (i, i + 1, n + i + 1, n + i),
            (2 * n + i, 3 * n + i, 3 * n + i + 1, 2 * n + i + 1),
            (i, 2 * n + i, 2 * n + i + 1, i + 1),
            (n + i, n + i + 1, 3 * n + i + 1, 3 * n + i),
        ])
    faces.extend([(0, n, 3 * n, 2 * n), (n - 1, 2 * n - 1, 4 * n - 1, 3 * n - 1)])
    obj = mesh_object(name, verts, faces, col, mat)
    bevel(obj, 0.009, 2)
    return obj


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


def make_table(x, y, cols, mats, index):
    furniture, props = cols["furniture"], cols["props"]
    cylinder(f"Table-{index}-solid-wood-top", (x, y, 0.755), 0.43, 0.055, furniture, mats["wood"], vertices=48, edge=0.018)
    cylinder(f"Table-{index}-pedestal", (x, y, 0.39), 0.052, 0.69, furniture, mats["metal"], vertices=20)
    for a in [0, 2 * math.pi / 3, 4 * math.pi / 3]:
        rod(f"Table-{index}-foot", (x, y, 0.09), (x + 0.30 * math.cos(a), y + 0.30 * math.sin(a), 0.045), 0.022, furniture, mats["metal"])
    tray = cylinder(f"Table-{index}-tray", (x, y, 0.792), 0.335, 0.018, props, mats["tray"], vertices=48, edge=0.006)
    tray["reference"] = "315s round wooden table with metal dessert pan and coffee service"
    lathe(f"Table-{index}-aluminum-knafeh-pan", [(0.001, 0), (0.23, 0), (0.245, 0.018), (0.25, 0.075), (0.242, 0.080), (0.232, 0.024), (0.001, 0.020)], (x - 0.055, y, 0.805), props, mats["aluminum"], segments=64, flutes=0.0014)
    cylinder(f"Table-{index}-knafeh-base", (x - 0.055, y, 0.832), 0.229, 0.025, props, mats["syrup"], vertices=48, edge=0.004)
    for j, (dx, dy, sx, sy) in enumerate([(-0.09, 0.07, 0.075, 0.045), (0.06, 0.085, 0.07, 0.05), (-0.02, -0.07, 0.09, 0.055)]):
        obj = sphere(f"Table-{index}-cheese-{j}", (x - 0.055 + dx, y + dy, 0.851), (sx, sy, 0.012), props, mats["cheese"], segments=12, rings=6)
        for v in obj.data.vertices:
            irregular = 1 + 0.10 * math.sin(v.co.x * 11 + v.co.y * 7 + j)
            v.co.x *= irregular
            v.co.y *= irregular
    verts, faces = [], []
    for j in range(450):
        if j < 330:
            cx, cy = [(-0.09, -0.015), (0.075, -0.045), (0.02, 0.12)][j % 3]
            dx, dy = cx + RNG.gauss(0, 0.042), cy + RNG.gauss(0, 0.042)
            r = math.hypot(dx, dy)
            if r > 0.215:
                dx, dy = dx * 0.215 / r, dy * 0.215 / r
        else:
            a = RNG.random() * math.tau
            r = math.sqrt(RNG.random()) * 0.215
            dx, dy = math.cos(a) * r, math.sin(a) * r
        px, py = x - 0.055 + dx, y + dy
        pz = 0.851 + RNG.random() * 0.006
        s = RNG.uniform(0.004, 0.011)
        k = len(verts)
        verts.extend([(px - s, py - s * 0.5, pz), (px + s, py - s * 0.4, pz), (px + s * 0.3, py + s, pz + s * 0.4)])
        faces.append((k, k + 1, k + 2))
    mesh_object(f"Table-{index}-pistachio-crumb-geometry", verts, faces, props, mats["pistachio"])
    cezve(x + 0.18, y - 0.09, 0.815, props, mats, f"Table-{index}")
    cup(x + 0.16, y + 0.14, 0.815, props, mats, f"Table-{index}-cup-a", inverted=True)
    cup(x + 0.27, y + 0.08, 0.815, props, mats, f"Table-{index}-cup-b", inverted=True)
    rod(f"Table-{index}-fork-handle", (x - 0.30, y - 0.13, 0.82), (x - 0.18, y - 0.25, 0.82), 0.006, props, mats["steel"])
    for tine in range(4):
        rod(f"Table-{index}-fork-tine", (x - 0.305 + tine * 0.005, y - 0.125, 0.82), (x - 0.335 + tine * 0.005, y - 0.09, 0.82), 0.0018, props, mats["steel"], vertices=6)


def stool(x, y, col, mat, index, rotation=0):
    seat = cube(f"Stool-{index}-seat", (x, y, 0.46), (0.36, 0.34, 0.045), col, mat, edge=0.018, rotation=(0, 0, rotation))
    for dx in [-0.135, 0.135]:
        for dy in [-0.125, 0.125]:
            rod(f"Stool-{index}-leg", (x + dx * 1.15, y + dy * 1.15, 0.025), (x + dx, y + dy, 0.445), 0.018, col, mat)
    for dy in [-0.13, 0.13]:
        rod(f"Stool-{index}-brace", (x - 0.14, y + dy, 0.19), (x + 0.14, y + dy, 0.19), 0.012, col, mat)
    seat["seat_height_m"] = 0.46


def cezve(x, y, z, col, mats, prefix):
    lathe(prefix + "-hammered-copper-cezve", [(0.001, 0), (0.055, 0), (0.065, 0.02), (0.072, 0.11), (0.06, 0.17), (0.054, 0.175), (0.050, 0.16), (0.001, 0.155)], (x, y, z), col, mats["copper"], segments=40)
    rod(prefix + "-brass-long-handle", (x + 0.05, y, z + 0.13), (x + 0.17, y + 0.015, z + 0.34), 0.009, col, mats["brass"])
    for t in range(7):
        sphere(prefix + "-handle-bead", (x + 0.07 + t * 0.014, y + 0.002, z + 0.16 + t * 0.025), (0.012, 0.012, 0.009), col, mats["brass"], segments=6, rings=4)


def cup(x, y, z, col, mats, prefix, inverted=False):
    profile = [(0.001, 0), (0.032, 0), (0.040, 0.065), (0.037, 0.070), (0.032, 0.062), (0.027, 0.012), (0.001, 0.012)]
    obj = lathe(prefix + "-white-porcelain", profile, (x, y, z), col, mats["porcelain"], segments=32)
    if inverted:
        for v in obj.data.vertices:
            v.co.z = 2 * z + 0.07 - v.co.z


def shelf_service(cols, mats):
    col = cols["service"]
    for z in [1.55, 2.05]:
        cube("Service-oak-wall-shelf", (2.46, 2.35, z), (0.42, 2.65, 0.055), col, mats["wood"], edge=0.012)
        for y in [1.25, 3.45]:
            rod("Service-shelf-bracket", (2.64, y, z - 0.28), (2.28, y, z - 0.02), 0.015, col, mats["brass"])
    for i in range(8):
        y = 1.30 + i * 0.27
        cezve(2.43, y, 2.09, col, mats, f"Shelf-cezve-{i}")
    for i in range(6):
        cube("Blue-white-stock-box", (2.43, 1.35 + (i % 2) * 0.28, 1.63 + (i // 2) * 0.11), (0.28, 0.24, 0.095), col, mats["stock-blue"] if i % 2 else mats["porcelain"], edge=0.006)
    for i in range(5):
        cup(2.42, 2.25 + i * 0.22, 1.59, col, mats, f"Shelf-cup-{i}")


def build_scene():
    reset()
    OUT.mkdir(parents=True, exist_ok=True)
    TEX.mkdir(exist_ok=True)
    GLB.mkdir(exist_ok=True)
    cols = {key: collection(name) for key, name in [
        ("architecture", "01_ARCHITECTURE"),
        ("furniture", "02_FURNITURE"),
        ("service", "03_SERVICE_AND_PREP"),
        ("props", "04_TABLEWARE_AND_DECOR"),
        ("collision", "05_COLLISION_PROXIES"),
        ("lights", "06_LIGHTS_AND_CAMERAS"),
    ]}
    texture_manifest = {}
    images = {}
    for kind, base in [
        ("stone", (0.72, 0.64, 0.49)),
        ("floor", (0.52, 0.45, 0.35)),
        ("wood", (0.58, 0.38, 0.18)),
        ("plaster", (0.77, 0.66, 0.47)),
        ("copper", (0.64, 0.27, 0.10)),
    ]:
        images[kind], texture_manifest[kind] = texture_set(kind, base)
    images["tile"], texture_manifest["tile"] = patterned_tile()
    mats = {
        "stone": pbr_material("Jerusalem limestone - close PBR", images["stone"]),
        "floor": pbr_material("Worn limestone floor - close PBR", images["floor"]),
        "wood": pbr_material("Honey oak grain - close PBR", images["wood"]),
        "plaster": pbr_material("Warm lime plaster - close PBR", images["plaster"]),
        "copper": pbr_material("Hammered copper - close PBR", images["copper"], metallic=0.82),
        "tile": pbr_material("Grey beige patterned backsplash tile", images["tile"]),
        "metal": simple_material("Blackened steel", (0.025, 0.031, 0.029), 0.34, 0.72),
        "brass": simple_material("Aged brass", (0.46, 0.28, 0.075), 0.31, 0.78),
        "steel": simple_material("Brushed stainless steel", (0.48, 0.53, 0.54), 0.27, 0.88),
        "aluminum": simple_material("Fluted aluminum pan", (0.69, 0.72, 0.70), 0.27, 0.86),
        "porcelain": simple_material("White porcelain", (0.89, 0.89, 0.82), 0.19),
        "glass": simple_material("Clear shopfront and display glass", (0.86, 0.94, 0.93), 0.08, alpha=0.18),
        "mortar": simple_material("Recessed warm lime mortar", (0.36, 0.31, 0.24), 0.92),
        "syrup": simple_material("Amber knafeh syrup and baked base", (0.42, 0.16, 0.025), 0.31),
        "cheese": simple_material("White cheese and cream", (0.91, 0.85, 0.62), 0.42),
        "pistachio-base": simple_material("Pistachio crushed base", (0.16, 0.22, 0.025), 0.76),
        "pistachio": simple_material("Crushed pistachio", (0.38, 0.46, 0.08), 0.69),
        "tray": simple_material("Dark round serving tray", (0.20, 0.105, 0.035), 0.34, 0.25),
        "stock-blue": simple_material("Blue stock packaging", (0.035, 0.12, 0.29), 0.53),
        "paper": simple_material("Warm menu paper", (0.82, 0.76, 0.58), 0.76),
        "redwood": simple_material("Dark reddish counter joinery", (0.17, 0.048, 0.025), 0.37),
        "black": simple_material("POS black polymer", (0.012, 0.014, 0.015), 0.42),
        "screen": simple_material("POS dim screen", (0.045, 0.095, 0.10), 0.18, emission=((0.07, 0.15, 0.16), 0.35)),
        "lamp": simple_material("Warm opal lamp", (1.0, 0.72, 0.30), 0.28, emission=((1.0, 0.58, 0.18), 3.0)),
    }
    stone_variants = [mats["stone"]]
    for i, tint in enumerate([(0.91, 0.93, 0.88), (1.05, 1.01, 0.91), (0.83, 0.86, 0.82)]):
        stone_variants.append(pbr_material(f"Limestone natural variation {i+1}", images["stone"], tint=tint))

    arch = cols["architecture"]
    cube("Structural-floor-slab", (0, 4.2, -0.10), (5.8, 8.75, 0.20), arch, mats["mortar"], edge=0)
    for iy in range(14):
        for ix in range(9):
            x = -2.52 + ix * 0.63 + (0.315 if iy % 2 else 0)
            if x > 2.65:
                continue
            cube(f"Floor-limestone-{iy:02d}-{ix:02d}", (x, 0.30 + iy * 0.60, -0.026), (0.617, 0.587, 0.065), arch, mats["floor"], edge=0.006)
    cube("Left-wall-mortar-backing", (-2.72, 4.2, 1.16), (0.24, 8.65, 2.34), arch, mats["mortar"], edge=0)
    for row in range(7):
        y = -0.28 * (row % 2)
        idx = 0
        while y < 8.4:
            length = RNG.uniform(0.58, 0.96)
            y0, y1 = max(0, y), min(8.4, y + length)
            if y1 > y0:
                cube(f"Left-ashlar-r{row}-{idx}", (-2.70 + RNG.uniform(-0.018, 0.018), (y0 + y1) / 2, 0.165 + row * 0.33), (0.28, y1 - y0 - 0.018, 0.313 + RNG.uniform(-0.012, 0.01)), arch, RNG.choice(stone_variants), edge=0.014)
            y += length
            idx += 1
    cube("Rear-wall-mortar-backing", (0, 8.36, 1.65), (5.85, 0.24, 3.35), arch, mats["mortar"], edge=0)
    for row in range(10):
        x = -2.85 - 0.30 * (row % 2)
        idx = 0
        while x < 2.8:
            length = RNG.uniform(0.55, 0.90)
            x0, x1 = max(-2.8, x), min(2.8, x + length)
            if x1 > x0:
                cube(f"Rear-ashlar-r{row}-{idx}", ((x0 + x1) / 2, 8.34 + RNG.uniform(-0.015, 0.015), 0.16 + row * 0.33), (x1 - x0 - 0.015, 0.28, 0.31), arch, RNG.choice(stone_variants), edge=0.014)
            x += length
            idx += 1
    cube("Right-lime-plaster-wall", (2.82, 4.2, 1.19), (0.22, 8.65, 2.40), arch, mats["plaster"], edge=0.018)
    cube("Right-stone-skirting", (2.68, 4.2, 0.13), (0.12, 8.4, 0.26), arch, mats["stone"], edge=0.014)
    for row in range(13):
        y0 = row * 0.65
        for seg in range(20):
            gap = 0.005
            a0 = seg * math.pi / 20 + gap
            a1 = (seg + 1) * math.pi / 20 - gap
            wedge(f"Vault-course-{row:02d}-stone-{seg:02d}", y0 + 0.006, min(8.4, y0 + 0.645), a0, a1, 2.64, 1.04, 2.85, 1.24, 2.30, arch, RNG.choice(stone_variants))
    vault_verts = []
    for i in range(49):
        a = math.pi * i / 48
        for y in [0, 8.4]:
            vault_verts.append((2.67 * math.cos(a), y, 2.30 + 1.07 * math.sin(a)))
    vault_faces = [(2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1) for i in range(48)]
    mesh_object("Continuous-lime-mortar-vault-backing", vault_verts, vault_faces, arch, mats["mortar"])
    # Glazed shopfront: actual open door plus glazed sidelights, not a facade photograph.
    for x, width in [(-2.575, 0.45), (-0.775, 0.15), (0.775, 0.15), (2.575, 0.45)]:
        cube("Front-stone-pier", (x, 0, 1.20), (width, 0.34, 2.40), arch, mats["stone"], edge=0.025)
    for x in [-1.60, 1.60]:
        cube("Front-window-stone-base", (x, 0, 0.13), (1.50, 0.34, 0.26), arch, mats["stone"], edge=0.018)
        cube("Front-fixed-glass", (x, 0.015, 1.25), (1.42, 0.018, 1.94), arch, mats["glass"], edge=0.002)
        for xx in [x - 0.73, x + 0.73]:
            cube("Front-window-vertical-frame", (xx, -0.025, 1.25), (0.035, 0.055, 2.02), arch, mats["metal"], edge=0.004)
        for z in [0.25, 2.25]:
            cube("Front-window-horizontal-frame", (x, -0.025, z), (1.48, 0.055, 0.035), arch, mats["metal"], edge=0.004)
    cube("Front-stone-header", (0, 0, 2.54), (5.60, 0.36, 0.34), arch, mats["stone"], edge=0.025)
    for x in [-0.70, 0.70]:
        cube("Entrance-jamb", (x, -0.04, 1.18), (0.045, 0.09, 2.36), arch, mats["metal"], edge=0.004)
    cube("Entrance-top-frame", (0, -0.04, 2.35), (1.44, 0.09, 0.05), arch, mats["metal"], edge=0.004)
    # One open glass leaf, hinged at the left jamb and swung inward.
    door_parts = []
    door_parts.append(cube("Open-door-glass", (0, 0, 0), (0.64, 0.018, 2.20), arch, mats["glass"], edge=0.002))
    for x in [-0.32, 0.32]:
        door_parts.append(cube("Open-door-stile", (x, 0, 0), (0.032, 0.052, 2.26), arch, mats["metal"], edge=0.004))
    for z in [-1.11, 1.11]:
        door_parts.append(cube("Open-door-rail", (0, 0, z), (0.67, 0.052, 0.035), arch, mats["metal"], edge=0.004))
    parent = bpy.data.objects.new("Entrance-open-door-hinge-85deg", None)
    arch.objects.link(parent)
    parent.location = (-0.66, 0.06, 1.15)
    parent.rotation_euler.z = math.radians(85)
    parent["opening_width_m"] = 1.40
    parent["clear_height_m"] = 2.30
    for obj in door_parts:
        obj.location.x += 0.32
        obj.parent = parent
    handle = rod("Door-pull-handle", (0.50, -0.06, -0.15), (0.50, -0.06, 0.18), 0.014, arch, mats["brass"])
    handle.parent = parent
    cube("Yellow-canvas-awning-seen-at-210s", (0, -0.48, 2.55), (5.3, 0.95, 0.055), arch, simple_material("Yellow canvas", (0.72, 0.55, 0.09), 0.88), edge=0.01, rotation=(math.radians(7), 0, 0))
    cube("Observed-sign-backing", (0, -0.225, 2.78), (3.30, 0.10, 0.40), arch, mats["brass"], edge=0.04)
    text("Observed-JAFFA-KNAFEH-sign", "JAFFA KNAFEH", (0, -0.284, 2.78), 0.29, arch, mats["porcelain"], rotation=(math.pi / 2, 0, 0))
    cube("Entrance-stone-threshold", (0, -0.20, 0.015), (1.48, 0.48, 0.05), arch, mats["floor"], edge=0.009)

    # Right-rear walk-through arch into the supplemented preparation room.
    cube("Prep-partition-left-pier", (0.96, 5.48, 1.16), (0.42, 0.18, 2.32), arch, mats["plaster"], edge=0.018)
    cube("Prep-partition-right-pier", (2.59, 5.48, 1.16), (0.40, 0.18, 2.32), arch, mats["plaster"], edge=0.018)
    vertical_arch("Prep-walk-through-arch", 1.78, 5.48, 1.62, 0.61, 0.76, 0.20, arch, mats["stone"])
    cube("Prep-partition-top", (1.78, 5.48, 2.54), (1.52, 0.18, 0.35), arch, mats["plaster"], edge=0.015)
    for x in [1.16, 2.40]:
        cube("Prep-opening-vertical-jamb", (x, 5.48, 0.81), (0.11, 0.20, 1.62), arch, mats["stone"], edge=0.018)

    # Dining furniture: real round timber tables and black metal stools.
    for i, (x, y) in enumerate([(-1.62, 1.85), (-1.65, 4.05), (-1.52, 6.55)], 1):
        make_table(x, y, cols, mats, i)
        stool(x - 0.62, y + 0.05, cols["furniture"], mats["metal"], f"{i}a")
        stool(x + 0.57, y - 0.22, cols["furniture"], mats["metal"], f"{i}b")
    # Fourth small rear table echoes the densely furnished back dining nook.
    cylinder("Rear-nook-round-table", (-0.35, 7.65, 0.75), 0.36, 0.055, cols["furniture"], mats["wood"], vertices=40, edge=0.015)
    cylinder("Rear-nook-table-pedestal", (-0.35, 7.65, 0.38), 0.05, 0.70, cols["furniture"], mats["metal"], vertices=16)
    stool(-0.78, 7.55, cols["furniture"], mats["metal"], "4a")

    service = cols["service"]
    cube("Counter-dark-wood-base", (1.78, 2.35, 0.48), (1.18, 2.65, 0.94), service, mats["redwood"], edge=0.025)
    cube("Counter-stone-worktop", (1.75, 2.35, 0.98), (1.30, 2.76, 0.075), service, mats["floor"], edge=0.02)
    # Display case has separate real glass panes and metal frame.
    for y in [1.02, 3.68]:
        cube("Display-case-glass-end", (1.63, y, 1.23), (0.96, 0.015, 0.43), service, mats["glass"], edge=0.002)
    cube("Display-case-glass-front", (1.10, 2.35, 1.23), (0.015, 2.66, 0.43), service, mats["glass"], edge=0.002)
    cube("Display-case-glass-top", (1.59, 2.35, 1.455), (1.00, 2.68, 0.018), service, mats["glass"], edge=0.002)
    for y in [1.02, 1.90, 2.78, 3.68]:
        cube("Display-case-front-mullion", (1.09, y, 1.23), (0.035, 0.035, 0.47), service, mats["brass"], edge=0.004)
    for z in [1.02, 1.45]:
        cube("Display-case-front-rail", (1.09, 2.35, z), (0.04, 2.72, 0.035), service, mats["brass"], edge=0.004)
    for y in [1.20, 1.83, 2.46, 3.09, 3.53]:
        cylinder("Display-dessert-round-pan", (1.55, y, 1.07), 0.23, 0.055, service, mats["aluminum"], vertices=32, edge=0.008)
        cylinder("Display-knafeh-in-pan", (1.55, y, 1.105), 0.215, 0.025, service, mats["syrup"], vertices=32, edge=0.004)
        sphere("Display-pistachio-topping", (1.55, y, 1.125), (0.17, 0.17, 0.013), service, mats["pistachio"], segments=16, rings=8)
    # Ornate brass lattice on customer-facing counter base.
    for y in [1.18 + i * 0.26 for i in range(10)]:
        rod("Counter-brass-lattice-upright", (1.177, y, 0.16), (1.177, y, 0.83), 0.008, service, mats["brass"])
    for y in [1.15 + i * 0.50 for i in range(6)]:
        rod("Counter-lattice-diagonal", (1.165, y, 0.20), (1.165, y + 0.44, 0.79), 0.006, service, mats["brass"])
        rod("Counter-lattice-diagonal", (1.165, y + 0.44, 0.20), (1.165, y, 0.79), 0.006, service, mats["brass"])
    cube("Patterned-service-backsplash", (2.691, 2.35, 1.27), (0.035, 3.10, 1.30), service, mats["tile"], edge=0.004)
    shelf_service(cols, mats)
    # Espresso machine, grinder, POS and under-counter storage.
    cube("Espresso-machine-body", (2.30, 3.24, 1.28), (0.55, 0.68, 0.48), service, mats["steel"], edge=0.055)
    cube("Espresso-machine-black-face", (1.998, 3.24, 1.27), (0.045, 0.56, 0.29), service, mats["black"], edge=0.018)
    for y in [3.08, 3.37]:
        rod("Espresso-portafilter", (1.97, y, 1.22), (1.80, y, 1.20), 0.022, service, mats["black"])
        cup(1.93, y, 1.03, service, mats, "Espresso-demitasse")
    cylinder("Coffee-grinder", (2.34, 2.64, 1.25), 0.14, 0.43, service, mats["black"], vertices=24, edge=0.025)
    cylinder("Coffee-grinder-hopper", (2.34, 2.64, 1.55), 0.16, 0.22, service, mats["glass"], vertices=24, edge=0.015)
    cube("POS-pedestal", (1.65, 0.78, 0.44), (0.65, 0.55, 0.88), service, mats["redwood"], edge=0.022)
    cube("POS-pedestal-worktop", (1.65, 0.78, 0.90), (0.69, 0.59, 0.055), service, mats["floor"], edge=0.015)
    cube("POS-base", (1.65, 0.78, 0.94), (0.40, 0.32, 0.06), service, mats["black"], edge=0.025)
    rod("POS-stand", (1.65, 0.78, 0.91), (1.65, 0.78, 1.19), 0.035, service, mats["black"])
    cube("POS-screen-body", (1.65, 0.79, 1.33), (0.48, 0.075, 0.34), service, mats["black"], edge=0.025, rotation=(math.radians(12), 0, 0))
    cube("POS-screen", (1.65, 0.744, 1.33), (0.42, 0.012, 0.27), service, mats["screen"], edge=0.008, rotation=(math.radians(12), 0, 0))
    # Supplemented but fully modeled preparation facilities behind the arch.
    cube("Prep-stainless-worktable", (1.82, 7.34, 0.89), (1.58, 0.72, 0.075), service, mats["steel"], edge=0.018)
    for x in [1.15, 2.49]:
        for y in [7.07, 7.61]:
            rod("Prep-worktable-leg", (x, y, 0.04), (x, y, 0.86), 0.026, service, mats["steel"])
    cube("Prep-undercounter-fridge", (2.18, 7.35, 0.43), (0.70, 0.62, 0.79), service, mats["black"], edge=0.035)
    cube("Prep-fridge-handle", (1.80, 7.35, 0.56), (0.035, 0.35, 0.035), service, mats["steel"], edge=0.01)
    cube("Prep-hob", (1.45, 7.33, 0.945), (0.61, 0.54, 0.04), service, mats["black"], edge=0.012)
    for x in [1.29, 1.60]:
        cylinder("Prep-gas-burner", (x, 7.33, 0.974), 0.105, 0.025, service, mats["metal"], vertices=24, edge=0.005)
    lathe("Prep-shallow-copper-pan", [(0.001, 0), (0.21, 0), (0.235, 0.06), (0.225, 0.068), (0.20, 0.02), (0.001, 0.018)], (1.29, 7.33, 0.99), service, mats["copper"], segments=40)
    rod("Prep-pan-handle", (1.48, 7.33, 1.02), (1.83, 7.33, 1.02), 0.018, service, mats["brass"])
    cube("Prep-sink-rim", (2.16, 7.34, 0.94), (0.50, 0.48, 0.035), service, mats["steel"], edge=0.035)
    cube("Prep-sink-basin-dark", (2.16, 7.34, 0.958), (0.40, 0.37, 0.022), service, mats["metal"], edge=0.06)
    rod("Prep-faucet-upright", (2.44, 7.51, 0.94), (2.44, 7.51, 1.25), 0.018, service, mats["steel"])
    rod("Prep-faucet-spout", (2.44, 7.51, 1.25), (2.25, 7.51, 1.25), 0.018, service, mats["steel"])
    cube("Prep-extract-hood", (1.42, 8.08, 2.18), (1.10, 0.48, 0.24), service, mats["steel"], edge=0.035)
    cube("Prep-wall-shelf", (1.82, 8.12, 1.63), (1.63, 0.38, 0.055), service, mats["wood"], edge=0.012)
    for i in range(5):
        cylinder("Prep-storage-canister", (1.25 + i * 0.28, 8.08, 1.78), 0.09, 0.27, service, mats["steel"] if i % 2 else mats["porcelain"], vertices=20, edge=0.012)

    props = cols["props"]
    # Observed sconces and rear colored pendant cluster.
    for i, y in enumerate([1.45, 3.85, 6.30]):
        cube(f"Sconce-{i}-wall-plate", (-2.515, y, 1.96), (0.075, 0.16, 0.29), props, mats["metal"], edge=0.018)
        rod(f"Sconce-{i}-arm", (-2.48, y, 1.93), (-2.28, y, 1.93), 0.018, props, mats["brass"])
        cylinder(f"Sconce-{i}-opal-shade", (-2.25, y, 1.91), 0.085, 0.22, props, mats["lamp"], vertices=24, edge=0.025)
        add_point(f"Sconce-{i}-warm-light", (-2.16, y, 1.93), 55, (1.0, 0.69, 0.34), 0.17, cols["lights"])
    pendant_colors = [(0.18, 0.38, 0.24), (0.50, 0.19, 0.045), (0.12, 0.29, 0.44), (0.65, 0.48, 0.16)]
    for i in range(9):
        x = -1.15 + (i % 5) * 0.30
        y = 7.91 - (i // 5) * 0.28
        z = 1.88 + (i % 3) * 0.13
        rod(f"Pendant-{i}-cord", (x, y, z + 0.10), (x, y, 3.02), 0.006, props, mats["metal"], vertices=8)
        mat = simple_material(f"Pendant-glass-{i}", pendant_colors[i % 4], 0.20, emission=(pendant_colors[i % 4], 1.4))
        sphere(f"Pendant-{i}-colored-globe", (x, y, z), (0.065, 0.065, 0.085), props, mat, segments=16, rings=10)
        add_point(f"Pendant-{i}-light", (x, y, z - 0.04), 6, pendant_colors[i % 4], 0.07, cols["lights"])
    # Oval wall decorations visible on the smooth right-hand wall.
    for y in [4.52, 6.50]:
        cylinder("Right-wall-oval-plaque-frame", (2.686, y, 1.69), 0.25, 0.035, props, mats["brass"], vertices=40, edge=0.008, rotation=(0, math.pi / 2, 0))
        obj = cylinder("Right-wall-oval-plaque-inset", (2.663, y, 1.69), 0.215, 0.025, props, mats["paper"], vertices=40, edge=0.006, rotation=(0, math.pi / 2, 0))
        obj.scale.z = 1.22
    # Menus are explicitly creative supplements; no invented prices or branding.
    cube("Counter-menu-card", (1.06, 0.83, 1.16), (0.035, 0.44, 0.40), props, mats["paper"], edge=0.008)
    text("Counter-menu-heading", "MENU", (1.037, 0.83, 1.26), 0.075, props, mats["black"], rotation=(math.pi / 2, 0, -math.pi / 2))
    # Tabletop menu laid flat on the middle table, clear of the pan.
    cube("Table-menu-card", (-1.93, 4.18, 0.793), (0.19, 0.26, 0.008), props, mats["paper"], edge=0.004)
    text("Table-menu-text", "KNAFEH\nCOFFEE", (-1.93, 4.18, 0.799), 0.032, props, mats["black"])
    # Small storage stack near the rear, not an NPC or character placeholder.
    for i in range(3):
        cube("Rear-storage-box", (0.48, 8.00, 0.14 + i * 0.24), (0.52, 0.46, 0.22), props, mats["paper"], edge=0.012)

    # Engine-neutral simplified collision interfaces. Hidden from renders, exported separately.
    collision = cols["collision"]
    collision_specs = [
        ("COL_Floor", (0, 4.2, -0.08), (5.6, 8.4, 0.16), "walkable"),
        ("COL_LeftWall", (-2.76, 4.2, 1.65), (0.30, 8.4, 3.30), "solid"),
        ("COL_RightWall", (2.76, 4.2, 1.65), (0.30, 8.4, 3.30), "solid"),
        ("COL_BackWall", (0, 8.38, 1.65), (5.6, 0.28, 3.30), "solid"),
        ("COL_FrontLeftPier", (-2.58, 0, 1.2), (0.44, 0.35, 2.4), "solid"),
        ("COL_FrontRightPier", (2.58, 0, 1.2), (0.44, 0.35, 2.4), "solid"),
        ("COL_FrontLeftJamb", (-0.775, 0, 1.2), (0.15, 0.35, 2.4), "solid"),
        ("COL_FrontRightJamb", (0.775, 0, 1.2), (0.15, 0.35, 2.4), "solid"),
        ("COL_FixedGlassLeft", (-1.60, 0, 1.2), (1.48, 0.18, 2.4), "solid"),
        ("COL_FixedGlassRight", (1.60, 0, 1.2), (1.48, 0.18, 2.4), "solid"),
        ("COL_Counter", (1.75, 2.35, 0.73), (1.34, 2.78, 1.46), "solid"),
        ("COL_POSPedestal", (1.65, 0.78, 0.68), (0.69, 0.59, 1.36), "solid"),
        ("COL_PrepPartitionL", (0.96, 5.48, 1.17), (0.42, 0.22, 2.34), "solid"),
        ("COL_PrepPartitionR", (2.59, 5.48, 1.17), (0.40, 0.22, 2.34), "solid"),
        ("COL_PrepTable", (1.82, 7.34, 0.47), (1.60, 0.74, 0.94), "solid"),
    ]
    for i, (x, y) in enumerate([(-1.62, 1.85), (-1.65, 4.05), (-1.52, 6.55), (-0.35, 7.65)], 1):
        collision_specs.append((f"COL_Table_{i}", (x, y, 0.40), (0.82, 0.82, 0.80), "solid"))
    for i, (x, y) in enumerate([(-2.24, 1.90), (-1.05, 1.63), (-2.27, 4.10), (-1.08, 3.83), (-2.14, 6.60), (-0.95, 6.33), (-0.78, 7.55)], 1):
        collision_specs.append((f"COL_Stool_{i}", (x, y, 0.24), (0.42, 0.40, 0.48), "solid"))
    for name, loc, dims, kind in collision_specs:
        obj = cube(name, loc, dims, collision, None, edge=0)
        obj.hide_render = True
        obj.display_type = "WIRE"
        obj["collision_role"] = kind
        obj["units"] = "meters"
    door_collision = cube("COL_OpenDoor", (-0.66 + 0.32 * math.cos(math.radians(85)), 0.06 + 0.32 * math.sin(math.radians(85)), 1.15), (0.64, 0.08, 2.26), collision, None, edge=0, rotation=(0, 0, math.radians(85)))
    door_collision.hide_render = True
    door_collision.display_type = "WIRE"
    door_collision["collision_role"] = "interactive_door"
    door_collision["hinge_object"] = "Entrance-open-door-hinge-85deg"
    route = [
        [0.0, -0.60, 0.0], [0.0, 0.75, 0.0], [0.10, 3.90, 0.0],
        [0.05, 5.00, 0.0], [-0.25, 6.10, 0.0], [-0.10, 6.85, 0.0],
    ]
    prep_route = [[0.05, 5.00, 0.0], [0.68, 5.00, 0.0], [1.78, 5.05, 0.0], [1.78, 5.90, 0.0], [1.78, 6.55, 0.0]]

    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene["project"] = "Restaurant A - local video-informed demonstration"
    scene["source_video"] = "build/joker-street/reference/source.mp4"
    scene["entrance_center_m"] = [0.0, 0.0, 0.0]
    scene["main_route_json"] = json.dumps(route)
    scene["prep_route_json"] = json.dumps(prep_route)
    scene["no_NPC_or_dialogue"] = True
    scene["exterior_scope"] = "Only observed sign, canopy and glazed frontage; all dimensions are inferred."
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.32, 0.39, 0.48, 1)
    scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.16
    add_area("Entrance-daylight", (0, -1.3, 2.2), (0, 3.2, 1.1), 300, (0.78, 0.87, 1.0), 3.0, cols["lights"])
    add_area("Ceiling-warm-bounce-front", (0.1, 2.3, 3.08), (0, 2.4, 0), 70, (1.0, 0.77, 0.48), 2.2, cols["lights"])
    add_area("Ceiling-warm-bounce-rear", (-0.2, 6.3, 3.05), (-0.3, 6.4, 0), 60, (1.0, 0.72, 0.40), 1.8, cols["lights"])
    add_area("Prep-task-light", (1.75, 7.15, 2.55), (1.75, 7.3, 0.8), 90, (0.86, 0.92, 1.0), 1.0, cols["lights"])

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

    main_cam = camera("Camera-main-interior", (-0.28, 0.62, 1.64), (0.02, 5.05, 1.48), 20)
    detail_cam = camera("Camera-table-detail", (-0.32, 2.95, 1.48), (-1.58, 1.86, 0.91), 40)
    scene.camera = main_cam
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 32
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 7
    scene.cycles.transparent_max_bounces = 6
    scene.render.resolution_x = 1400
    scene.render.resolution_y = 1000
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.render.filepath = str(OUT / "preview.png")

    route_check = validate_routes(cols, [route, prep_route])
    stats = export_glbs(cols)
    for image in bpy.data.images:
        if image.source != "VIEWER" and image.has_data and not image.packed_file:
            image.pack()
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "restaurant-a.blend"))
    report = make_report(stats, texture_manifest, route, prep_route)
    report["player_routes"]["clearance_check"] = route_check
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


def validate_routes(cols, routes, radius=0.28):
    obstacles = []
    for obj in cols["collision"].objects:
        role = obj.get("collision_role")
        if role not in {"solid", "interactive_door"}:
            continue
        xs = [v.co.x for v in obj.data.vertices]
        ys = [v.co.y for v in obj.data.vertices]
        obstacles.append((obj.name, obj.location.x, obj.location.y, max(xs), max(ys), obj.rotation_euler.z))
    checked = 0
    for route in routes:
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
                    assert abs(local_x) >= hx + radius or abs(local_y) >= hy + radius, f"Route blocked by {name} at {(px, py)} with radius {radius}"
                checked += 1
    return {"player_radius_m": radius, "sample_spacing_max_m": 0.05, "samples_checked": checked, "result": "PASS"}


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
        assert triangles < 30000, f"{key}: {triangles} triangles exceeds budget"
        assert byte_count < 10 * 1024 * 1024, f"{key}: {byte_count} bytes exceeds budget"
        stats[key] = {"path": str(path.relative_to(OUT)), "triangles": triangles, "bytes": byte_count, "MiB": round(byte_count / 1048576, 3)}
        bpy.ops.object.select_all(action="DESELECT")
    return stats


def make_report(stats, texture_manifest, route, prep_route):
    return {
        "title": "石墙餐馆室内示范（本地 Blender/Python）",
        "source": {
            "video": "build/joker-street/reference/source.mp4",
            "duration_seconds": 600.16,
            "extraction": "ffmpeg accurate seek; filenames contain actual requested seconds",
            "timecodes": [
                {"seconds": 210, "timecode": "00:03:30", "file": "reference-frames/source-210s.jpg", "evidence": "玻璃店面前部、黄色雨棚、石材边框和可见 JAFFA KNAFEH 招牌；不是完整外立面测绘。"},
                {"seconds": 285, "timecode": "00:04:45", "file": "reference-frames/source-285s.jpg", "evidence": "粗石墙、石砌拱顶、右侧浅色墙和门洞、咖啡设备与红色柜台。"},
                {"seconds": 315, "timecode": "00:05:15", "file": "reference-frames/source-315s.jpg", "evidence": "圆木桌、铝箔圆盘、橙色甜点、白色配料、铜制长柄壶、两只倒扣白杯、叉。"},
                {"seconds": 345, "timecode": "00:05:45", "file": "reference-frames/source-345s.jpg", "evidence": "同一餐桌近景，绿色碎果仁与餐具比例；后方黑色设备和高凳。"},
                {"seconds": 375, "timecode": "00:06:15", "file": "reference-frames/source-375s.jpg", "evidence": "服务区的灰米色花纹砖、木搁板、蓝白储物盒、铜壶列与设备。"},
                {"seconds": 405, "timecode": "00:06:45", "file": "reference-frames/source-405s.jpg", "evidence": "透明玻璃服务台与石墙背景。"},
                {"seconds": 435, "timecode": "00:07:15", "file": "reference-frames/source-435s.jpg", "evidence": "石块内墙、黑色向下壁灯、圆木桌、红色小碗。"},
                {"seconds": 450, "timecode": "00:07:30", "file": "reference-frames/source-450s.jpg", "evidence": "连续石砌拱顶、暖光、后方彩色小吊灯、黑色金属高凳、右侧浅色墙椭圆装饰和门洞。"},
                {"seconds": 465, "timecode": "00:07:45", "file": "reference-frames/source-465s.jpg", "evidence": "服务区屏幕、玻璃台、圆木桌、高凳及室内连通关系。"}
            ],
            "excluded_frames": "225s/260s 为地图；其他未采用帧仅用于排除误判，不作为实景证据。",
        },
        "evidence_based": [
            "石砌左墙、后墙和连续桶形石拱内表面；右侧局部浅色抹灰墙。",
            "圆木桌、黑色金属凳、玻璃服务台、红色木作与黄铜细节。",
            "花纹服务区 backsplash、木搁板、铜壶、白杯、蓝白储物盒、咖啡设备。",
            "铝箔盘中的橙色 knafeh、白色配料、绿色果仁、铜壶与餐具。",
            "暖色壁灯、后方彩色小吊灯、椭圆墙饰、玻璃店面前部、黄色雨棚和实际可见招牌。",
        ],
        "creative_supplements": [
            "所有米制尺寸、平面边界、桌椅精确数量和位置均为可玩性推定，不是摄影测量。",
            "右后 prep 拱门的具体位置，以及不锈钢工作台、炉灶、水槽、冰箱、排烟罩为功能补全；视频未展示完整后厨。",
            "菜单卡和 MENU/KNAFEH/COFFEE 文字为创作补充，无虚构价格；未复制任何人物、店员或对白。",
            "门头仅按 210 秒可见元素局部重建，未展示的外立面、街道和周边建筑均未制作。",
            "程序化 PBR 纹理为近似材质重建，不是从视频抠取的整张照片背景。",
        ],
        "layout_m": {
            "interior": {"width": 5.6, "depth": 8.4, "wall_spring_height": 2.30, "vault_crown_height": 3.34},
            "entrance": {"center": [0.0, 0.0, 0.0], "clear_width": 1.40, "clear_height": 2.30, "open_leaf_angle_degrees": 85, "threshold_top": 0.04},
            "dining_tables": [[-1.62, 1.85, 0.755], [-1.65, 4.05, 0.755], [-1.52, 6.55, 0.755], [-0.35, 7.65, 0.75]],
            "counter_center": [1.78, 2.35, 0.48],
            "prep_walk_through_center": [1.78, 5.48, 0.0],
            "central_aisle_approx_clear_width": 1.8,
        },
        "player_routes": {
            "coordinate_system_blend": "Z up, meters; GLB exports use Blender exporter Yup conversion",
            "entrance_to_rear_dining": route,
            "branch_to_preparation": prep_route,
            "note": "路线是供主 Agent 设置玩家/导航的几何参考，不代表已完成任何引擎内导航或角色验收。",
        },
        "collision_interface": {
            "file": "glb/collision.glb",
            "convention": "COL_ 前缀简化盒体；collision_role=solid/walkable/interactive_door；渲染隐藏。",
            "coverage": "地板、周边墙、固定玻璃窗与门垛、开启门扇、服务台与 POS、备餐隔墙和工作台、桌椅；入口及备餐门洞保持开放。",
            "door_hinge": "Entrance-open-door-hinge-85deg",
        },
        "lighting": {
            "color_temperature_design": "入口冷日光与室内暖色灯光对比",
            "wall_sconces": {"count": 3, "power_watts_each": 55, "rgb": [1.0, 0.69, 0.34]},
            "rear_pendants": {"count": 9, "power_watts_each": 6},
            "area_lights": ["Entrance-daylight 300W", "Ceiling-warm-bounce-front 70W", "Ceiling-warm-bounce-rear 60W", "Prep-task-light 90W"],
            "render": "Blender Cycles, 32 samples, AgX, denoising",
        },
        "pbr_textures": texture_manifest,
        "glb": stats,
        "budgets": {"triangles_per_glb_max": 30000, "bytes_per_glb_max": 10485760, "all_passed": True},
        "npc_dialogue": "未制作，由主 Agent 另行处理。",
        "verification": {
            "blender_version": bpy.app.version_string,
            "preview": "preview.png",
            "detail_preview": "preview-detail.png",
            "visual_inspection": "待渲染后人工检查",
            "official_runtime_acceptance": False,
            "photoreal_or_pixel_perfect_claim": False,
        },
        "remaining_limits": [
            "单目视频无法确定绝对尺度、遮挡区域和完整外立面；模型是证据约束下的示范重建。",
            "玻璃、灯光和材质在不同引擎中需要重新校准；GLB 不含 Blender 灯光与相机。",
            "碰撞为简化接口，主 Agent 仍需在目标运行时设置玩家控制器、导航网格、门交互及可达性测试。",
            "餐点与细碎果仁为近景近似，不保证逐像素一致；没有声称照片级或官方运行验收。",
        ],
    }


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
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "restaurant-a.blend"))
    print(json.dumps({"output": str(OUT), "blend": str(OUT / "restaurant-a.blend")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
