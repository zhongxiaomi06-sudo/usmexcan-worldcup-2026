#!/usr/bin/env python3
"""Build Bakery D as an original, self-contained Blender neighborhood bakery."""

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
OUT = ROOT / "build/joker-street/photoreal/shops/bakery-d"
GLB = OUT / "glb"
TEX = OUT / "textures"
RNG = random.Random(2604)
MAX_TRIANGLES = 30000
MAX_BYTES = 10 * 1024 * 1024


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


def bevel(obj, width=0.015, segments=1):
    if width:
        mod = obj.modifiers.new("Baked edge softness", "BEVEL")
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


def cylinder(name, loc, radius, depth, col, mat=None, vertices=24, edge=0.005, rotation=None):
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


def sphere(name, loc, scale, col, mat=None, segments=16, rings=8):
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


def lathe(name, profile, loc, col, mat, segments=24):
    verts, faces = [], []
    for radius, z in profile:
        for i in range(segments):
            a = math.tau * i / segments
            verts.append((loc[0] + radius * math.cos(a), loc[1] + radius * math.sin(a), loc[2] + z))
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
    obj.data.resolution_u = 3
    obj.data.extrude = 0.0004
    obj.data.bevel_depth = 0
    move_to(obj, col)
    assign(obj, mat)
    bpy.ops.object.convert(target="MESH")
    return bpy.context.object


def arch_band(name, cx, y, spring, inner, outer, depth, col, mat, segments=16):
    verts, faces = [], []
    n = segments + 1
    for yy in [y - depth / 2, y + depth / 2]:
        for radius in [inner, outer]:
            for i in range(n):
                a = math.pi * i / segments
                verts.append((cx + radius * math.cos(a), yy, spring + radius * math.sin(a)))
    for i in range(segments):
        faces.extend([
            (i, i + 1, n + i + 1, n + i),
            (2 * n + i, 3 * n + i, 3 * n + i + 1, 2 * n + i + 1),
            (i, 2 * n + i, 2 * n + i + 1, i + 1),
            (n + i, n + i + 1, 3 * n + i + 1, 3 * n + i),
        ])
    faces.extend([(0, n, 3 * n, 2 * n), (n - 1, 2 * n - 1, 4 * n - 1, 3 * n - 1)])
    obj = mesh_object(name, verts, faces, col, mat)
    bevel(obj, 0.006, 1)
    return obj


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


def image_from_array(name, data, path, noncolor=False):
    if data.ndim == 2:
        data = np.repeat(data[:, :, None], 3, axis=2)
    h, w = data.shape[:2]
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(data[:, :, :3], 0, 1)
    image = bpy.data.images.new(name, width=w, height=h, alpha=True)
    image.colorspace_settings.name = "Non-Color" if noncolor else "sRGB"
    image.pixels.foreach_set(rgba.ravel())
    image.filepath_raw = str(path)
    image.file_format = "PNG"
    image.save()
    image.pack()
    return image


def texture_set(kind, base, size=384):
    rng = np.random.default_rng({"plaster": 41, "stone": 42, "wood": 43, "floor": 44}[kind])
    broad = smooth_noise(size, 8, rng)
    medium = smooth_noise(size, 35, rng)
    fine = smooth_noise(size, 150, rng)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / size
    if kind == "wood":
        warp = smooth_noise(size, 6, rng) * 0.07
        grain = np.sin((xx + warp + 0.018 * np.sin(yy * 15)) * 170)
        height = 0.58 + 0.10 * grain + 0.12 * broad + 0.03 * fine
        value = 0.86 + 0.08 * grain + 0.15 * broad
        rough = 0.40 + 0.18 * broad + 0.03 * grain
    elif kind == "stone":
        pores = np.clip((medium - 0.70) * 0.7, 0, 0.16)
        height = 0.58 * broad + 0.28 * medium + 0.14 * fine - pores
        value = 0.72 + 0.40 * broad + 0.09 * fine - pores
        rough = 0.74 + 0.18 * fine
    elif kind == "floor":
        height = 0.68 * broad + 0.22 * medium + 0.10 * fine
        value = 0.78 + 0.29 * broad + 0.07 * fine
        rough = 0.58 + 0.25 * broad
    else:
        height = 0.72 * broad + 0.20 * medium + 0.08 * fine
        value = 0.89 + 0.15 * broad + 0.035 * fine
        rough = 0.79 + 0.13 * fine
    color = np.array(base)[None, None, :] * value[:, :, None]
    dy, dx = np.gradient(height)
    strength = 9.0 if kind == "stone" else 2.0
    normal = np.stack((-dx * strength, -dy * strength, np.ones_like(dx)), axis=2)
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)
    normal = normal * 0.5 + 0.5
    images, paths = {}, []
    for suffix, data, noncolor in [("basecolor", color, False), ("roughness", rough, True), ("normal", normal, True)]:
        path = TEX / f"{kind}-{suffix}.png"
        images[suffix] = image_from_array(f"{kind}-{suffix}", data, path, noncolor)
        paths.append(str(path.relative_to(OUT)))
    return images, paths


def pbr_material(name, images, metallic=0.0, tint=None):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    bsdf.inputs["Metallic"].default_value = metallic
    coord = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeMapping")
    links.new(coord.outputs["Generated"], mapping.inputs["Vector"])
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
    normal.inputs["Strength"].default_value = 0.7
    links.new(textures["normal"].outputs["Color"], normal.inputs["Color"])
    links.new(normal.outputs["Normal"], bsdf.inputs["Normal"])
    mat.diffuse_color = (*([0.55, 0.43, 0.30] if tint is None else tint), 1)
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


def boule(name, x, y, z, col, mats, scale=1.0):
    sphere(name + "-round-crumb", (x, y, z + 0.105 * scale), (0.18 * scale, 0.16 * scale, 0.105 * scale), col, mats["crust"])
    for i, offset in enumerate([-0.075, 0.0, 0.075]):
        rod(name + f"-score-{i}", (x - 0.09 * scale, y + (offset - 0.025) * scale, z + 0.196 * scale),
            (x + 0.09 * scale, y + (offset + 0.025) * scale, z + 0.196 * scale), 0.008 * scale, col, mats["score"], vertices=8)


def baguette(name, x, y, z, col, mats, angle=0.0, scale=1.0):
    def point(px, py, pz):
        return (x + scale * (px * math.cos(angle) - py * math.sin(angle)),
                y + scale * (px * math.sin(angle) + py * math.cos(angle)), z + scale * pz)
    obj = sphere(name + "-long-loaf", point(0, 0, 0.085), (0.105 * scale, 0.37 * scale, 0.085 * scale), col, mats["crust"])
    obj.rotation_euler.z = angle
    for i, py in enumerate([-0.23, -0.08, 0.07, 0.22]):
        rod(name + f"-diagonal-score-{i}", point(-0.06, py - 0.035, 0.158), point(0.06, py + 0.035, 0.158),
            0.007 * scale, col, mats["score"], vertices=8)


def croissant(name, x, y, z, col, mats, angle=0.0, scale=1.0):
    verts, faces = [], []
    rings, sides = 13, 8
    for j in range(rings):
        t = j / (rings - 1)
        a = math.radians(35 + 250 * t)
        radius = 0.026 + 0.047 * math.sin(math.pi * t) ** 0.7
        for k in range(sides):
            b = math.tau * k / sides
            px = 0.18 * math.cos(a) + radius * math.cos(b) * math.cos(a)
            py = 0.14 * math.sin(a) + radius * math.cos(b) * math.sin(a)
            pz = 0.075 + radius * math.sin(b)
            verts.append((x + scale * px * math.cos(angle) - scale * py * math.sin(angle),
                          y + scale * px * math.sin(angle) + scale * py * math.cos(angle), z + scale * pz))
    for j in range(rings - 1):
        for k in range(sides):
            nk = (k + 1) % sides
            faces.append((j * sides + k, j * sides + nk, (j + 1) * sides + nk, (j + 1) * sides + k))
    faces.extend([tuple(range(sides - 1, -1, -1)), tuple((rings - 1) * sides + k for k in range(sides))])
    obj = mesh_object(name + "-crescent", verts, faces, col, mats["croissant"])
    for poly in obj.data.polygons:
        poly.use_smooth = True


def tin_loaf(name, x, y, z, col, mats):
    obj = cube(name + "-sandwich-loaf", (x, y, z + 0.105), (0.34, 0.24, 0.21), col, mats["crust"], edge=0.055)
    obj.modifiers["Baked edge softness"].segments = 3
    for i in range(3):
        rod(name + f"-top-score-{i}", (x - 0.11 + i * 0.11, y - 0.075, z + 0.208),
            (x - 0.11 + i * 0.11, y + 0.075, z + 0.208), 0.006, col, mats["score"], vertices=8)


def mug(name, x, y, z, col, mats):
    lathe(name + "-cup", [(0.001, 0), (0.047, 0), (0.052, 0.09), (0.047, 0.095), (0.041, 0.085), (0.039, 0.015), (0.001, 0.015)],
          (x, y, z), col, mats["ceramic"], segments=24)
    cylinder(name + "-coffee", (x, y, z + 0.078), 0.041, 0.005, col, mats["coffee"], vertices=24, edge=0)
    bpy.ops.mesh.primitive_torus_add(major_segments=16, minor_segments=6, location=(x + 0.055, y, z + 0.052),
                                    major_radius=0.031, minor_radius=0.007, rotation=(math.pi / 2, 0, 0))
    obj = bpy.context.object
    obj.name = name + "-handle"
    move_to(obj, col)
    assign(obj, mats["ceramic"])


def basket(name, x, y, z, col, mats, radius=0.29):
    lathe(name + "-woven-base", [(0.001, 0), (radius * 0.72, 0), (radius * 0.90, 0.07), (radius, 0.16),
                                  (radius * 0.94, 0.17), (radius * 0.83, 0.075), (0.001, 0.025)],
          (x, y, z), col, mats["wicker"], segments=32)
    for i in range(16):
        a = math.tau * i / 16
        rod(name + "-weave-upright", (x + radius * 0.73 * math.cos(a), y + radius * 0.73 * math.sin(a), z + 0.01),
            (x + radius * 0.97 * math.cos(a), y + radius * 0.97 * math.sin(a), z + 0.155), 0.006, col, mats["wicker-light"], vertices=6)
    for h, rr in [(0.055, 0.85), (0.11, 0.94), (0.16, 1.0)]:
        bpy.ops.mesh.primitive_torus_add(major_segments=32, minor_segments=6, location=(x, y, z + h),
                                        major_radius=radius * rr, minor_radius=0.007)
        obj = bpy.context.object
        obj.name = name + "-woven-ring"
        move_to(obj, col)
        assign(obj, mats["wicker-light"])


def build_materials():
    images, manifest = {}, {}
    for kind, base in [
        ("plaster", (0.83, 0.76, 0.62)),
        ("stone", (0.66, 0.58, 0.45)),
        ("wood", (0.60, 0.36, 0.16)),
        ("floor", (0.53, 0.30, 0.18)),
    ]:
        images[kind], manifest[kind] = texture_set(kind, base)
    mats = {
        "plaster": pbr_material("Warm limewash plaster", images["plaster"]),
        "stone": pbr_material("Local honey limestone", images["stone"]),
        "wood": pbr_material("Oiled bakery oak", images["wood"]),
        "floor": pbr_material("Worn terracotta floor", images["floor"]),
        "darkwood": pbr_material("Dark end-grain oak", images["wood"], tint=(0.42, 0.36, 0.30)),
        "mortar": simple_material("Recessed lime mortar", (0.34, 0.30, 0.24), 0.94),
        "metal": simple_material("Blackened iron", (0.035, 0.043, 0.041), 0.36, 0.72),
        "brass": simple_material("Aged warm brass", (0.48, 0.29, 0.085), 0.32, 0.78),
        "steel": simple_material("Brushed worktop steel", (0.50, 0.54, 0.54), 0.28, 0.85),
        "glass": simple_material("Clear cabinet and window glass", (0.88, 0.95, 0.94), 0.05, alpha=0.12),
        "ceramic": simple_material("Cream glazed ceramic", (0.88, 0.84, 0.70), 0.24),
        "green": simple_material("Sage painted joinery", (0.18, 0.29, 0.22), 0.52),
        "paper": simple_material("Recycled paper", (0.80, 0.72, 0.55), 0.84),
        "chalkboard": simple_material("Chalkboard black", (0.025, 0.045, 0.040), 0.88),
        "chalk": simple_material("Warm white chalk", (0.90, 0.88, 0.75), 0.82),
        "crust": simple_material("Golden baked crust", (0.38, 0.135, 0.025), 0.68),
        "croissant": simple_material("Buttery laminated crust", (0.55, 0.22, 0.045), 0.57),
        "score": simple_material("Opened pale bread scores", (0.82, 0.57, 0.25), 0.82),
        "flour": simple_material("Dusting flour", (0.87, 0.82, 0.68), 0.94),
        "dough": simple_material("Proofing dough", (0.76, 0.61, 0.39), 0.79),
        "wicker": simple_material("Basket willow", (0.40, 0.22, 0.075), 0.78),
        "wicker-light": simple_material("Willow highlights", (0.62, 0.39, 0.14), 0.72),
        "coffee": simple_material("Fresh coffee", (0.035, 0.016, 0.007), 0.22),
        "linen": simple_material("Natural linen", (0.68, 0.62, 0.48), 0.95),
        "red": simple_material("Muted terracotta accent", (0.47, 0.12, 0.065), 0.60),
        "leaf": simple_material("Rosemary green", (0.12, 0.25, 0.09), 0.82),
        "lamp": simple_material("Warm opal lamp glass", (1.0, 0.77, 0.40), 0.25, emission=((1.0, 0.62, 0.24), 3.0)),
        "ember": simple_material("Oven embers", (0.80, 0.12, 0.015), 0.65, emission=((1.0, 0.16, 0.015), 4.0)),
    }
    mats["stone-light"] = pbr_material("Pale limestone variation", images["stone"], tint=(1.12, 1.08, 0.98))
    mats["stone-dark"] = pbr_material("Aged limestone variation", images["stone"], tint=(0.80, 0.84, 0.83))
    return mats, manifest


def build_architecture(cols, mats):
    col = cols["architecture"]
    stones = [mats["stone"], mats["stone-light"], mats["stone-dark"]]
    cube("Structural floor slab", (0, 4, -0.11), (7.44, 8.44, 0.22), col, mats["mortar"], edge=0)
    for iy in range(12):
        for ix in range(10):
            x = -3.15 + ix * 0.70
            y = 0.333 + iy * 0.666
            cube(f"Terracotta floor tile {iy:02d}-{ix:02d}", (x, y, -0.017), (0.686, 0.652, 0.04), col, mats["floor"], edge=0.006)
    cube("Left limewashed wall", (-3.61, 4, 1.62), (0.22, 8.22, 3.24), col, mats["plaster"], edge=0.01)
    cube("Right limewashed wall", (3.61, 4, 1.62), (0.22, 8.22, 3.24), col, mats["plaster"], edge=0.01)
    cube("Rear limewashed wall", (0, 8.11, 1.62), (7.44, 0.22, 3.24), col, mats["plaster"], edge=0.01)
    cube("Complete plaster ceiling", (0, 4, 3.31), (7.44, 8.44, 0.20), col, mats["plaster"], edge=0.008)
    for side in [-1, 1]:
        cube(f"{side} stone wall mortar bed", (side * 3.485, 4, 0.48), (0.08, 8.0, 0.96), col, mats["mortar"], edge=0)
        for row in range(3):
            y = -0.34 * (row % 2)
            index = 0
            while y < 8:
                length = RNG.uniform(0.62, 1.02)
                y0, y1 = max(0.02, y), min(7.98, y + length)
                if y1 > y0:
                    cube(f"Side {side} ashlar {row}-{index}", (side * 3.46, (y0 + y1) / 2, 0.16 + row * 0.315),
                         (0.15, y1 - y0 - 0.018, 0.296), col, RNG.choice(stones), edge=0.014)
                y += length
                index += 1
    for row in range(3):
        x = -3.5 - 0.35 * (row % 2)
        index = 0
        while x < 3.5:
            length = RNG.uniform(0.64, 1.04)
            x0, x1 = max(-3.48, x), min(3.48, x + length)
            if x1 > x0:
                cube(f"Rear ashlar {row}-{index}", ((x0 + x1) / 2, 7.975, 0.16 + row * 0.315),
                     (x1 - x0 - 0.018, 0.15, 0.296), col, RNG.choice(stones), edge=0.014)
            x += length
            index += 1
    for y in [0.85, 2.95, 5.05, 7.15]:
        cube("Exposed ceiling oak beam", (0, y, 3.13), (7.04, 0.18, 0.20), col, mats["darkwood"], edge=0.016)
    for x in [-3.34, 3.34]:
        cube("Front full-height stone pier", (x, 0, 1.60), (0.32, 0.30, 3.20), col, mats["stone"], edge=0.022)
    for x in [-0.90, 0.90]:
        cube("Door-side stone jamb", (x, 0, 1.18), (0.16, 0.30, 2.36), col, mats["stone-light"], edge=0.014)
        cube("Entrance inner timber jamb", (math.copysign(0.8225, x), 0.045, 1.18), (0.045, 0.12, 2.36), col, mats["darkwood"], edge=0.005)
    cube("Front stone header", (0, 0, 2.79), (7.0, 0.30, 0.82), col, mats["plaster"], edge=0.012)
    cube("Entrance timber header", (0, 0.045, 2.36), (1.66, 0.12, 0.07), col, mats["darkwood"], edge=0.005)
    cube("Door threshold flush stone", (0, -0.015, 0.012), (1.62, 0.38, 0.024), col, mats["stone-light"], edge=0.004)
    for x in [-2.10, 2.10]:
        cube("Shopfront stone stall riser", (x, 0, 0.30), (2.22, 0.30, 0.60), col, mats["stone"], edge=0.018)
        cube("Shopfront fixed glass", (x, 0.012, 1.48), (2.16, 0.016, 1.72), col, mats["glass"], edge=0.001)
        for xx in [x - 1.10, x, x + 1.10]:
            cube("Window oak vertical mullion", (xx, -0.018, 1.49), (0.048, 0.08, 1.82), col, mats["darkwood"], edge=0.005)
        for z in [0.61, 1.48, 2.37]:
            cube("Window oak horizontal rail", (x, -0.018, z), (2.26, 0.08, 0.048), col, mats["darkwood"], edge=0.005)
    cube("Community bakery sign backing", (0, -0.175, 2.82), (3.65, 0.10, 0.43), col, mats["green"], edge=0.025)
    text("Community bakery sign lettering", "COMMON CRUMB", (0, -0.232, 2.82), 0.27, col, mats["chalk"], rotation=(math.pi / 2, 0, 0))
    hinge = bpy.data.objects.new("Entrance open door hinge 102 degrees", None)
    col.objects.link(hinge)
    hinge.location = (-0.775, 0.065, 1.17)
    hinge.rotation_euler.z = math.radians(102)
    hinge["clear_opening_width_m"] = 1.60
    hinge["clear_opening_height_m"] = 2.32
    parts = [cube("Open door glass", (0.38, 0, 0), (0.68, 0.018, 2.16), col, mats["glass"], edge=0.001)]
    for x in [0.025, 0.735]:
        parts.append(cube("Open door oak stile", (x, 0, 0), (0.045, 0.065, 2.28), col, mats["darkwood"], edge=0.005))
    for z in [-1.12, 0, 1.12]:
        parts.append(cube("Open door oak rail", (0.38, 0, z), (0.76, 0.065, 0.045), col, mats["darkwood"], edge=0.005))
    parts.append(rod("Open door brass pull", (0.64, -0.065, -0.12), (0.64, -0.065, 0.15), 0.013, col, mats["brass"]))
    for obj in parts:
        obj.parent = hinge


def build_furniture(cols, mats):
    col = cols["furniture"]
    for x in [-3.38, -2.70]:
        for y in [0.72, 3.98]:
            cube("Bread rack upright", (x, y, 1.20), (0.055, 0.055, 2.36), col, mats["darkwood"], edge=0.006)
    for z in [0.43, 0.91, 1.39, 1.87, 2.35]:
        cube("Bread rack oak shelf", (-3.04, 2.35, z), (0.76, 3.34, 0.055), col, mats["wood"], edge=0.010)
    for y in [0.76, 3.94]:
        rod("Bread rack diagonal brace", (-3.39, y, 0.46), (-3.39, y, 2.30), 0.013, col, mats["brass"])
    cube("Community sharing table top", (-2.00, 5.20, 0.79), (1.90, 1.12, 0.085), col, mats["wood"], edge=0.035)
    for x in [-2.76, -1.24]:
        for y in [4.82, 5.58]:
            cube("Sharing table leg", (x, y, 0.385), (0.085, 0.085, 0.75), col, mats["darkwood"], edge=0.009)
    for y in [4.38, 6.02]:
        cube("Community bench seat", (-2.00, y, 0.47), (1.86, 0.34, 0.07), col, mats["wood"], edge=0.022)
        for x in [-2.70, -1.30]:
            cube("Community bench leg", (x, y, 0.235), (0.10, 0.24, 0.44), col, mats["darkwood"], edge=0.008)
    cube("Sharing table linen runner", (-2.00, 5.20, 0.838), (0.56, 1.08, 0.012), col, mats["linen"], edge=0.003)
    cube("Window sharing shelf", (-2.08, 0.42, 0.83), (1.65, 0.52, 0.07), col, mats["wood"], edge=0.018)
    for x in [-2.72, -1.44]:
        rod("Window shelf bracket", (x, 0.12, 0.47), (x, 0.53, 0.80), 0.018, col, mats["metal"])
    cube("Window herb stand top", (2.76, 0.42, 0.60), (0.48, 0.48, 0.06), col, mats["wood"], edge=0.012)
    for x in [2.60, 2.92]:
        for y in [0.26, 0.58]:
            cube("Window herb stand leg", (x, y, 0.29), (0.04, 0.04, 0.57), col, mats["darkwood"], edge=0.005)


def build_service(cols, mats):
    col = cols["service"]
    cube("Display counter sage cabinet", (2.05, 2.30, 0.47), (1.36, 3.28, 0.92), col, mats["green"], edge=0.025)
    cube("Display counter oak worktop", (2.05, 2.30, 0.96), (1.43, 3.35, 0.075), col, mats["wood"], edge=0.018)
    for y in [0.69, 3.91]:
        cube("Display case glass end", (2.03, y, 1.27), (1.28, 0.016, 0.55), col, mats["glass"], edge=0.001)
    cube("Display case customer glass", (1.375, 2.30, 1.27), (0.016, 3.22, 0.55), col, mats["glass"], edge=0.001)
    cube("Display case rear glass", (2.685, 2.30, 1.27), (0.016, 3.22, 0.55), col, mats["glass"], edge=0.001)
    cube("Display case glass top", (2.03, 2.30, 1.555), (1.33, 3.25, 0.018), col, mats["glass"], edge=0.001)
    for y in [0.68, 1.75, 2.83, 3.92]:
        cube("Display case brass front mullion", (1.36, y, 1.27), (0.032, 0.032, 0.59), col, mats["brass"], edge=0.003)
    for z in [0.995, 1.55]:
        cube("Display case brass front rail", (1.36, 2.30, z), (0.035, 3.28, 0.035), col, mats["brass"], edge=0.003)
    for y in [1.05, 1.85, 2.65, 3.45]:
        cube("Display removable bread tray", (2.01, y, 1.015), (1.13, 0.65, 0.028), col, mats["steel"], edge=0.014)
    cube("POS base", (2.15, 0.53, 1.02), (0.36, 0.28, 0.055), col, mats["metal"], edge=0.015)
    rod("POS stand", (2.15, 0.53, 1.01), (2.15, 0.53, 1.22), 0.027, col, mats["metal"])
    cube("POS screen body", (2.15, 0.54, 1.32), (0.42, 0.065, 0.29), col, mats["metal"], edge=0.018, rotation=(math.radians(12), 0, 0))
    cube("POS screen", (2.15, 0.502, 1.32), (0.36, 0.009, 0.23), col, mats["chalkboard"], edge=0.008, rotation=(math.radians(12), 0, 0))
    ox, oy = -2.30, 7.35
    cube("Oven masonry base", (ox, oy, 0.26), (1.94, 1.18, 0.52), col, mats["stone"], edge=0.025)
    cube("Oven rear masonry", (ox, 7.87, 1.15), (1.94, 0.16, 1.40), col, mats["stone"], edge=0.018)
    for x in [ox - 0.875, ox + 0.875]:
        cube("Oven masonry side", (x, oy, 1.15), (0.19, 1.18, 1.40), col, mats["stone"], edge=0.018)
    cube("Oven top masonry", (ox, oy, 1.88), (1.94, 1.18, 0.20), col, mats["stone"], edge=0.022)
    cube("Oven dark inner floor", (ox, 7.26, 0.54), (1.54, 0.96, 0.07), col, mats["metal"], edge=0.008)
    cube("Oven dark inner back", (ox, 7.76, 1.02), (1.50, 0.035, 0.94), col, mats["chalkboard"], edge=0.003)
    for x in [ox - 0.655, ox + 0.655]:
        cube("Oven arched mouth jamb", (x, 6.735, 0.82), (0.17, 0.18, 0.58), col, mats["stone-light"], edge=0.012)
    arch_band("Oven stone arch", ox, 6.735, 1.08, 0.57, 0.74, 0.18, col, mats["stone-light"], segments=16)
    cube("Oven front upper masonry", (ox, 6.79, 1.75), (1.72, 0.20, 0.22), col, mats["stone"], edge=0.015)
    cube("Oven projecting hearth", (ox, 6.64, 0.50), (1.72, 0.66, 0.12), col, mats["stone-dark"], edge=0.022)
    cube("Oven chimney", (ox, 7.61, 2.58), (0.68, 0.62, 1.20), col, mats["stone"], edge=0.018)
    for i in range(5):
        sphere("Oven glowing ember", (ox - 0.33 + i * 0.16, 7.57, 0.60), (0.095, 0.05, 0.025), col, mats["ember"], segments=12, rings=6)
    cube("Baker worktable top", (1.67, 7.15, 0.91), (2.48, 0.90, 0.075), col, mats["steel"], edge=0.018)
    for x in [0.56, 2.78]:
        for y in [6.80, 7.50]:
            rod("Baker worktable leg", (x, y, 0.04), (x, y, 0.875), 0.028, col, mats["steel"])
    cube("Worktable lower shelf", (1.67, 7.15, 0.28), (2.28, 0.72, 0.045), col, mats["steel"], edge=0.010)
    cube("Worktable dough board", (1.04, 7.12, 0.966), (0.95, 0.66, 0.035), col, mats["wood"], edge=0.018)
    cube("Worktable sink rim", (2.32, 7.16, 0.956), (0.65, 0.58, 0.035), col, mats["steel"], edge=0.040)
    cube("Worktable sink dark basin", (2.32, 7.16, 0.977), (0.52, 0.45, 0.018), col, mats["metal"], edge=0.055)
    rod("Sink faucet upright", (2.57, 7.42, 0.96), (2.57, 7.42, 1.25), 0.018, col, mats["steel"])
    rod("Sink faucet spout", (2.57, 7.42, 1.25), (2.32, 7.42, 1.25), 0.018, col, mats["steel"])
    for z in [1.73, 2.25]:
        cube("Rear ingredient shelf", (1.68, 7.83, z), (2.50, 0.32, 0.055), col, mats["wood"], edge=0.010)
        for x in [0.62, 2.74]:
            rod("Rear shelf brass bracket", (x, 7.97, z - 0.25), (x, 7.67, z - 0.02), 0.013, col, mats["brass"])
    for i in range(7):
        x = 0.73 + i * 0.31
        cylinder("Ingredient storage jar", (x, 7.82, 1.88), 0.10, 0.26, col, mats["ceramic"], vertices=20, edge=0.012)
        cylinder("Ingredient jar wood lid", (x, 7.82, 2.025), 0.105, 0.035, col, mats["wood"], vertices=20, edge=0.006)


def build_props(cols, mats):
    col = cols["props"]
    for level, z in enumerate([0.459, 0.939, 1.419, 1.899]):
        for row, y in enumerate([1.16, 2.18, 3.20]):
            if level == 0:
                tin_loaf(f"Rack tin loaf {level}-{row}", -3.00, y, z, col, mats)
            elif level == 1:
                boule(f"Rack boule {level}-{row}", -3.00, y, z, col, mats)
            elif level == 2:
                baguette(f"Rack baguette {level}-{row}", -3.00, y, z, col, mats, angle=math.radians(6 * (row - 1)))
            else:
                croissant(f"Rack croissant {level}-{row}", -3.00, y, z, col, mats, angle=math.pi / 2)
    for row, y in enumerate([1.05, 1.85, 2.65, 3.45]):
        if row % 2 == 0:
            boule(f"Display boule {row}", 1.70, y, 1.031, col, mats, scale=0.90)
            croissant(f"Display croissant {row}", 2.30, y, 1.031, col, mats, angle=math.pi / 2, scale=0.90)
        else:
            baguette(f"Display baguette {row}", 1.72, y, 1.031, col, mats, angle=math.pi / 2, scale=0.85)
            tin_loaf(f"Display tin loaf {row}", 2.30, y, 1.031, col, mats)
    basket("Sharing table bread basket", -2.02, 5.18, 0.845, col, mats, radius=0.30)
    boule("Sharing basket boule", -2.10, 5.16, 0.871, col, mats, scale=0.82)
    baguette("Sharing basket baguette", -1.90, 5.18, 0.871, col, mats, angle=0.30, scale=0.72)
    mug("Community mug one", -2.65, 5.52, 0.834, col, mats)
    mug("Community mug two", -1.35, 4.88, 0.834, col, mats)
    basket("Free bread sharing basket", -2.08, 0.43, 0.866, col, mats, radius=0.31)
    for i in range(3):
        boule("Front sharing loaf", -2.23 + i * 0.16, 0.43 + (i % 2) * 0.08, 0.892, col, mats, scale=0.72)
    for i in range(3):
        boule("Hearth baked boule", -2.66 + i * 0.35, 7.08, 0.576, cols["service"], mats, scale=0.75)
    for i in range(3):
        sphere("Worktable proofing dough", (0.79 + i * 0.25, 7.10, 1.045), (0.105, 0.095, 0.06), col, mats["dough"])
    rod("Rolling pin barrel", (0.67, 6.93, 1.02), (1.28, 6.93, 1.02), 0.035, col, mats["wood"], vertices=20)
    for x in [0.61, 1.34]:
        rod("Rolling pin handle", (x - 0.06, 6.93, 1.02), (x + 0.06, 6.93, 1.02), 0.018, col, mats["darkwood"], vertices=12)
    for i in range(4):
        cube("Paper flour bag", (0.86 + i * 0.43, 7.18, 0.47), (0.34, 0.40, 0.34), col, mats["paper"], edge=0.035)
    cube("Community noticeboard frame", (3.475, 4.85, 1.80), (0.075, 1.45, 1.18), col, mats["wood"], edge=0.020)
    cube("Community noticeboard face", (3.429, 4.85, 1.80), (0.020, 1.34, 1.07), col, mats["chalkboard"], edge=0.008)
    text("Noticeboard community text", "TODAY AT THE BAKERY\n\nBAKED HERE\nTAKE SOME\nSHARE SOME", (3.413, 4.85, 1.83), 0.115, col, mats["chalk"],
         rotation=(math.pi / 2, 0, -math.pi / 2))
    cube("Sharing shelf small sign", (-2.08, 0.22, 1.33), (0.88, 0.045, 0.30), col, mats["green"], edge=0.015)
    text("Sharing shelf small lettering", "BREAD TO SHARE", (-2.08, 0.192, 1.33), 0.09, col, mats["chalk"], rotation=(math.pi / 2, 0, 0))
    for i, (x, y) in enumerate([(-1.55, 2.15), (1.90, 2.20), (-0.25, 5.50), (1.70, 6.65)]):
        rod(f"Pendant {i} cord", (x, y, 2.56), (x, y, 3.19), 0.007, col, mats["metal"], vertices=8)
        lathe(f"Pendant {i} enamel shade", [(0.055, 0.16), (0.09, 0.12), (0.22, 0.0), (0.225, -0.018), (0.19, -0.022)],
              (x, y, 2.43), col, mats["green"], segments=32)
        sphere(f"Pendant {i} opal bulb", (x, y, 2.42), (0.065, 0.065, 0.075), col, mats["lamp"], segments=16, rings=8)
        add_point(f"Pendant {i} warm light", (x, y, 2.36), 70, (1.0, 0.70, 0.38), 0.18, cols["lights"])
    add_point("Oven fire glow", (-2.30, 7.10, 0.83), 45, (1.0, 0.22, 0.035), 0.20, cols["lights"])
    cylinder("Window herb pot", (2.76, 0.42, 0.77), 0.16, 0.30, col, mats["red"], vertices=24, edge=0.015)
    for i in range(13):
        a = math.tau * i / 13
        end = (2.76 + 0.17 * math.cos(a), 0.42 + 0.17 * math.sin(a), 1.20 + 0.09 * math.sin(i * 2.3))
        rod("Rosemary stem", (2.76, 0.42, 0.90), end, 0.008, col, mats["leaf"], vertices=6)
        sphere("Rosemary leaves", end, (0.055, 0.025, 0.08), col, mats["leaf"], segments=10, rings=6)


def build_collision(cols):
    col = cols["collision"]
    specs = [
        ("COL_Floor", (0, 4, -0.08), (7.0, 8.0, 0.16), "walkable"),
        ("COL_LeftWall", (-3.59, 4, 1.62), (0.26, 8.24, 3.24), "solid"),
        ("COL_RightWall", (3.59, 4, 1.62), (0.26, 8.24, 3.24), "solid"),
        ("COL_BackWall", (0, 8.09, 1.62), (7.18, 0.26, 3.24), "solid"),
        ("COL_Ceiling", (0, 4, 3.30), (7.20, 8.20, 0.18), "solid"),
        ("COL_FrontLeftWindow", (-2.10, 0, 1.48), (2.24, 0.20, 1.80), "solid"),
        ("COL_FrontRightWindow", (2.10, 0, 1.48), (2.24, 0.20, 1.80), "solid"),
        ("COL_FrontLeftPier", (-3.34, 0, 1.60), (0.34, 0.32, 3.20), "solid"),
        ("COL_FrontRightPier", (3.34, 0, 1.60), (0.34, 0.32, 3.20), "solid"),
        ("COL_DoorFrame_Left", (-0.905, 0, 1.18), (0.21, 0.30, 2.36), "solid"),
        ("COL_DoorFrame_Right", (0.905, 0, 1.18), (0.21, 0.30, 2.36), "solid"),
        ("COL_DoorFrame_Header", (0, 0, 2.69), (1.62, 0.30, 0.66), "solid"),
        ("COL_DoorOpening", (0, 0, 1.16), (1.60, 0.18, 2.32), "door_opening_trigger"),
        ("COL_DisplayCounter", (2.04, 2.30, 0.78), (1.45, 3.36, 1.56), "solid"),
        ("COL_BreadRack", (-3.04, 2.35, 1.19), (0.80, 3.38, 2.38), "solid"),
        ("COL_Oven", (-2.30, 7.32, 0.99), (1.98, 1.36, 1.98), "solid"),
        ("COL_OvenChimney", (-2.30, 7.61, 2.58), (0.70, 0.64, 1.20), "solid"),
        ("COL_Worktable", (1.67, 7.15, 0.48), (2.50, 0.92, 0.96), "solid"),
        ("COL_CommunityTable", (-2.00, 5.20, 0.42), (1.92, 1.14, 0.84), "solid"),
        ("COL_CommunityBenchFront", (-2.00, 4.38, 0.25), (1.88, 0.36, 0.50), "solid"),
        ("COL_CommunityBenchRear", (-2.00, 6.02, 0.25), (1.88, 0.36, 0.50), "solid"),
        ("COL_WindowSharingShelf", (-2.08, 0.42, 0.44), (1.68, 0.54, 0.88), "solid"),
    ]
    for name, loc, dims, role in specs:
        obj = cube(name, loc, dims, col, None, edge=0)
        obj.hide_render = True
        obj.display_type = "WIRE"
        obj["collision_role"] = role
        obj["units"] = "meters"
        if role == "door_opening_trigger":
            obj["non_solid"] = True
            obj["clear_width_m"] = 1.60
            obj["clear_height_m"] = 2.32
    angle = math.radians(102)
    door = cube("COL_OpenDoor", (-0.775 + 0.38 * math.cos(angle), 0.065 + 0.38 * math.sin(angle), 1.17),
                (0.76, 0.075, 2.28), col, None, edge=0, rotation=(0, 0, angle))
    door.hide_render = True
    door.display_type = "WIRE"
    door["collision_role"] = "interactive_door"
    door["hinge_object"] = "Entrance open door hinge 102 degrees"


def validate_routes(cols, routes, radius=0.28):
    obstacles = []
    for obj in cols["collision"].objects:
        if obj.get("collision_role") not in {"solid", "interactive_door"}:
            continue
        zs = [v.co.z for v in obj.data.vertices]
        if obj.location.z + min(zs) > 1.80 or obj.location.z + max(zs) < 0.10:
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
                    lx = math.cos(angle) * dx + math.sin(angle) * dy
                    ly = -math.sin(angle) * dx + math.cos(angle) * dy
                    assert abs(lx) >= hx + radius or abs(ly) >= hy + radius, f"Route blocked by {name} at {(px, py)}"
                    checked += 1
    return {"player_radius_m": radius, "sample_spacing_max_m": 0.05, "samples_checked": checked, "result": "PASS"}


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


def export_glbs(cols):
    stats = {}
    bpy.ops.object.select_all(action="DESELECT")
    for key in ["architecture", "furniture", "service", "props", "collision"]:
        objects = [obj for obj in cols[key].objects if obj.type in {"MESH", "CURVE", "FONT"}]
        for obj in objects:
            obj.select_set(True)
        path = GLB / f"{key}.glb"
        bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True,
                                  export_apply=True, export_extras=True, export_yup=True,
                                  export_cameras=False, export_lights=False)
        triangles = triangle_count(objects)
        byte_count = path.stat().st_size
        assert triangles <= MAX_TRIANGLES, f"{key}: {triangles} triangles exceeds budget"
        assert byte_count <= MAX_BYTES, f"{key}: {byte_count} bytes exceeds budget"
        stats[key] = {"path": str(path.relative_to(OUT)), "triangles": triangles, "bytes": byte_count,
                      "MiB": round(byte_count / 1048576, 3), "mesh_objects": sum(obj.type == "MESH" for obj in objects),
                      "budget_passed": True}
        bpy.ops.object.select_all(action="DESELECT")
    return stats


def make_camera(name, loc, target, lens, col):
    data = bpy.data.cameras.new(name)
    obj = bpy.data.objects.new(name, data)
    col.objects.link(obj)
    obj.location = loc
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()
    data.lens = lens
    data.clip_start = 0.05
    data.clip_end = 100
    return obj


def make_report(stats, texture_manifest, routes, route_check):
    return {
        "title": "Bakery D - Common Crumb neighborhood bakery",
        "source": "creative_supplement",
        "source_notes": "Original procedural modeling and materials; no external asset, editor API, MCP, CDP, or paid generation service used.",
        "units": "meters",
        "coordinate_system": "Blender local Z-up; entrance center (0,0,0); interior extends +Y; glTF export converts to Y-up",
        "layout_m": {
            "interior_width": 7.0,
            "interior_depth": 8.0,
            "interior_clear_height": 3.03,
            "ceiling_underside": 3.21,
            "lowest_beam_underside": 3.03,
            "entrance_center": [0.0, 0.0, 0.0],
            "door_clear_width": 1.60,
            "door_clear_height": 2.32,
            "door_open_angle_degrees": 102,
            "central_route": routes[0],
            "rear_route": routes[1],
        },
        "contents": {
            "architecture": "Complete floor and ceiling, plaster walls with stone skirting, exposed beams, glazed windows, open door and timber door frame",
            "furniture": "Five-tier bread rack, community table and benches, window bread-sharing shelf",
            "service": "Glass bread display and counter, POS, masonry oven with open arched cavity, steel preparation table, sink and ingredient shelves",
            "props": "Boules, baguettes, croissants and tin loaves; baskets, mugs, dough, rolling pin, flour bags, herb pot, community noticeboard and warm pendants",
            "collision": "COL_ floor, walls, ceiling, frontage, door frame, non-solid door-opening trigger, open door, oven, counter and large furniture",
        },
        "glb": stats,
        "budgets": {"triangles_per_glb_max": MAX_TRIANGLES, "bytes_per_glb_max": MAX_BYTES, "all_passed": True},
        "pbr_textures": texture_manifest,
        "route_validation": route_check,
        "official_runtime_acceptance": False,
        "verification": {
            "blender_version": bpy.app.version_string,
            "preview": "preview.png",
            "detail_preview": "preview-detail.png",
            "visual_inspection": "pending final ReadMediaFile review",
            "official_runtime_acceptance": False,
        },
        "limitations": [
            "Creative supplement, not a measured reconstruction or photogrammetry asset.",
            "Blender lights and cameras are stored in the blend and previews, not embedded in the five GLB files.",
            "Glass, emission and lighting may need calibration in the destination renderer.",
            "Collision proxies are simplified; the door-opening object is explicitly non-solid and must not be converted to a blocking collider.",
            "No official runtime import, player-controller, navigation or interaction acceptance has been performed.",
        ],
    }


def build_scene():
    reset()
    OUT.mkdir(parents=True, exist_ok=True)
    GLB.mkdir(exist_ok=True)
    TEX.mkdir(exist_ok=True)
    cols = {key: collection(name) for key, name in [
        ("architecture", "01_ARCHITECTURE"),
        ("furniture", "02_FURNITURE"),
        ("service", "03_SERVICE_AND_PREP"),
        ("props", "04_BREAD_AND_COMMUNITY_PROPS"),
        ("collision", "05_COLLISION_PROXIES"),
        ("lights", "06_LIGHTS_AND_CAMERAS"),
    ]}
    mats, texture_manifest = build_materials()
    build_architecture(cols, mats)
    build_furniture(cols, mats)
    build_service(cols, mats)
    build_props(cols, mats)
    build_collision(cols)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene["project"] = "Bakery D - Common Crumb"
    scene["source"] = "creative_supplement"
    scene["entrance_center_m"] = [0.0, 0.0, 0.0]
    scene["interior_extends"] = "+Y"
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.48, 0.57, 0.67, 1)
    scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.20
    add_area("Entrance cool daylight", (0, -1.4, 2.25), (0, 3.5, 1.0), 500, (0.80, 0.89, 1.0), 3.2, cols["lights"])
    add_area("Front ceiling warm bounce", (-0.4, 2.4, 3.02), (-0.2, 2.4, 0), 100, (1.0, 0.80, 0.55), 2.0, cols["lights"])
    add_area("Rear ceiling warm bounce", (0.4, 6.3, 3.00), (0.2, 6.3, 0), 120, (1.0, 0.78, 0.50), 1.8, cols["lights"])
    add_area("Workbench task light", (1.6, 7.0, 2.85), (1.6, 7.1, 0.9), 80, (0.90, 0.94, 1.0), 1.0, cols["lights"])
    main_cam = make_camera("Camera-main-interior", (-0.12, 0.48, 1.66), (0.02, 5.15, 1.38), 16.5, cols["lights"])
    detail_cam = make_camera("Camera-bread-display-detail", (0.10, 0.88, 1.58), (2.00, 2.45, 1.18), 43, cols["lights"])
    scene.camera = main_cam
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.transparent_max_bounces = 8
    scene.render.resolution_x = 1200
    scene.render.resolution_y = 860
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.render.filepath = str(OUT / "preview.png")
    routes = [
        [[0.0, -0.50, 0.0], [0.0, 1.0, 0.0], [0.0, 3.9, 0.0], [-0.15, 5.6, 0.0], [-0.35, 6.35, 0.0]],
        [[-0.35, 6.35, 0.0], [-0.38, 7.45, 0.0]],
    ]
    scene["main_route_json"] = json.dumps(routes[0])
    route_check = validate_routes(cols, routes)
    stats = export_glbs(cols)
    for image in bpy.data.images:
        if image.source != "VIEWER" and image.has_data and not image.packed_file:
            image.pack()
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "bakery-d.blend"))
    report = make_report(stats, texture_manifest, routes, route_check)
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
        scene.render.resolution_x = 1100
        scene.render.resolution_y = 825
        scene.render.filepath = str(OUT / "preview-detail.png")
        bpy.ops.render.render(write_still=True)
        scene.camera = main_cam
        scene.render.resolution_x = 1200
        scene.render.resolution_y = 860
        scene.render.filepath = str(OUT / "preview.png")
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "bakery-d.blend"))
    print(json.dumps({"output": str(OUT), "blend": str(OUT / "bakery-d.blend")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
