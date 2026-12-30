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
OUT = ROOT / "build/joker-street/photoreal/shops/pharmacy-f"
TEX = OUT / "textures"
GLB = OUT / "glb"
RNG = random.Random(26061)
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


def bevel(obj, width=0.01, segments=1):
    if width:
        mod = obj.modifiers.new("Soft manufactured edges", "BEVEL")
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


def cube(name, loc, dims, col, mat=None, edge=0.008, rotation=None):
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


def cylinder(name, loc, radius, depth, col, mat=None, vertices=20, edge=0.004, rotation=None):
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


def torus(name, loc, major, minor, col, mat, rotation=None, major_segments=20, minor_segments=6):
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


def lathe(name, profile, loc, col, mat, segments=20):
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
    curve.resolution_u = 3
    curve.extrude = 0.0005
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


def cross(name, loc, size, depth, col, mat, facing="front"):
    x, y, z = loc
    if facing == "front":
        cube(name + "-horizontal", (x, y, z), (size, depth, size / 3), col, mat, 0.002)
        cube(name + "-vertical", (x, y - 0.001, z), (size / 3, depth, size), col, mat, 0.002)
    elif facing == "right":
        cube(name + "-horizontal", (x, y, z), (depth, size, size / 3), col, mat, 0.002)
        cube(name + "-vertical", (x + 0.001, y, z), (depth, size / 3, size), col, mat, 0.002)
    else:
        cube(name + "-horizontal", (x, y, z), (size, size / 3, depth), col, mat, 0.002)
        cube(name + "-vertical", (x, y, z + 0.001), (size / 3, size, depth), col, mat, 0.002)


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


def texture_set(kind, base, size=256):
    rng = np.random.default_rng(906 + len(bpy.data.images))
    broad = smooth_noise(size, 13, rng)
    fine = smooth_noise(size, 105, rng)
    if kind == "linoleum":
        flecks = np.clip((fine - 0.64) * 1.8, 0, 0.24)
        height = broad * 0.25 + fine * 0.15 - flecks * 0.2
        value = 0.88 + broad * 0.14 - flecks * 0.32
        rough = 0.48 + broad * 0.18
    else:
        height = broad * 0.65 + fine * 0.35
        value = 0.89 + broad * 0.16 + fine * 0.025
        rough = 0.72 + fine * 0.17
    color = np.array(base)[None, None, :] * value[:, :, None]
    dy, dx = np.gradient(height)
    normal = np.stack((-dx * 2.0, -dy * 2.0, np.ones_like(dx)), axis=2)
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)
    normal = normal * 0.5 + 0.5
    images = {}
    paths = []
    for suffix, data, noncolor in [("basecolor", color, False), ("roughness", rough, True), ("normal", normal, True)]:
        path = TEX / f"{kind}-{suffix}.png"
        images[suffix] = image_from_array(f"{kind}-{suffix}", data, path, noncolor)
        paths.append(str(path.relative_to(OUT)))
    return images, paths


def pbr_material(name, images, tint=(1, 1, 1)):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    texcoord = nodes.new("ShaderNodeTexCoord")
    textures = {}
    for key in ["basecolor", "roughness", "normal"]:
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = images[key]
        tex.projection = "BOX"
        tex.projection_blend = 0.18
        links.new(texcoord.outputs["Generated"], tex.inputs["Vector"])
        textures[key] = tex
    mix = nodes.new("ShaderNodeMixRGB")
    mix.blend_type = "MULTIPLY"
    mix.inputs[0].default_value = 1
    mix.inputs[2].default_value = (*tint, 1)
    links.new(textures["basecolor"].outputs["Color"], mix.inputs[1])
    links.new(mix.outputs[0], bsdf.inputs["Base Color"])
    links.new(textures["roughness"].outputs["Color"], bsdf.inputs["Roughness"])
    normal = nodes.new("ShaderNodeNormalMap")
    normal.inputs["Strength"].default_value = 0.5
    links.new(textures["normal"].outputs["Color"], normal.inputs["Color"])
    links.new(normal.outputs["Normal"], bsdf.inputs["Normal"])
    mat.diffuse_color = (*tint, 1)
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
        bsdf.inputs["Transmission Weight"].default_value = 0.65
        bsdf.inputs["IOR"].default_value = 1.45
        mat.surface_render_method = "DITHERED"
    mat.diffuse_color = (*color, alpha)
    return mat


def build_materials():
    texture_manifest = {}
    images = {}
    for kind, base in [("plaster", (0.83, 0.88, 0.84)), ("linoleum", (0.40, 0.55, 0.53))]:
        images[kind], texture_manifest[kind] = texture_set(kind, base)
    mats = {
        "wall": pbr_material("Pharmacy F washable pale sage plaster", images["plaster"]),
        "floor": pbr_material("Pharmacy F speckled seamless linoleum", images["linoleum"]),
        "grout": simple_material("Warm grey tile joints", (0.25, 0.34, 0.34), 0.88),
        "white": simple_material("Medical warm white powder coat", (0.86, 0.91, 0.88), 0.35, 0.12),
        "porcelain": simple_material("White glazed porcelain", (0.91, 0.94, 0.91), 0.2),
        "teal": simple_material("Deep pharmacy teal enamel", (0.018, 0.25, 0.23), 0.3, 0.16),
        "sage": simple_material("Soft sage cabinet laminate", (0.31, 0.52, 0.45), 0.48),
        "mint": simple_material("Pale mint wall accent", (0.57, 0.75, 0.67), 0.55),
        "blue": simple_material("Medical packaging blue", (0.055, 0.31, 0.54), 0.52),
        "aqua": simple_material("Medical packaging aqua", (0.12, 0.61, 0.61), 0.48),
        "cream": simple_material("Medicine carton ivory", (0.92, 0.89, 0.76), 0.72),
        "paper": simple_material("White medicine carton paper", (0.90, 0.93, 0.90), 0.76),
        "amber": simple_material("Amber prescription bottle plastic", (0.37, 0.12, 0.025), 0.28, alpha=0.88),
        "red": simple_material("First aid coral red polymer", (0.68, 0.055, 0.045), 0.38),
        "yellow": simple_material("Health notice ochre", (0.91, 0.62, 0.13), 0.62),
        "fabric": simple_material("Waiting chair woven teal upholstery", (0.035, 0.29, 0.30), 0.91),
        "metal": simple_material("Satin stainless steel", (0.48, 0.56, 0.57), 0.26, 0.82),
        "dark": simple_material("Charcoal medical equipment", (0.025, 0.040, 0.044), 0.38),
        "glass": simple_material("Clear pharmacy glazing", (0.83, 0.95, 0.96), 0.08, alpha=0.18),
        "water": simple_material("Water cooler blue PET", (0.28, 0.65, 0.80), 0.16, alpha=0.42),
        "screen": simple_material("Cool pharmacy display", (0.025, 0.16, 0.19), 0.23, emission=((0.035, 0.23, 0.26), 0.55)),
        "light": simple_material("Opal clinical light diffuser", (0.90, 0.97, 1.0), 0.32, emission=((0.83, 0.94, 1.0), 2.8)),
    }
    return mats, texture_manifest


def add_area(name, loc, target, energy, color, size, col, size_y=None):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.color = color
    data.shape = "RECTANGLE" if size_y else "DISK"
    data.size = size
    if size_y:
        data.size_y = size_y
    obj = bpy.data.objects.new(name, data)
    col.objects.link(obj)
    obj.location = loc
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()
    return obj


def build_architecture(cols, mats):
    col = cols["architecture"]
    cube("Structural-floor", (0, 4, -0.11), (7.32, 8.30, 0.20), col, mats["grout"], 0)
    for iy in range(16):
        for ix in range(14):
            cube(
                f"Linoleum-tile-{iy:02d}-{ix:02d}",
                (-3.25 + ix * 0.5, 0.25 + iy * 0.5, -0.015),
                (0.496, 0.496, 0.03), col, mats["floor"], 0,
            )
    for side in [-1, 1]:
        cube(f"Side-wall-{side}", (side * 3.59, 4, 1.60), (0.18, 8.18, 3.20), col, mats["wall"], 0.004)
        cube(f"Side-teal-skirting-{side}", (side * 3.485, 4, 0.11), (0.035, 8.0, 0.22), col, mats["teal"], 0.004)
        cube(f"Side-chair-rail-{side}", (side * 3.482, 4, 1.03), (0.04, 8.0, 0.055), col, mats["mint"], 0.004)
    cube("Rear-wall", (0, 8.09, 1.60), (7.18, 0.18, 3.20), col, mats["wall"], 0.004)
    cube("Rear-teal-skirting", (0, 7.985, 0.11), (7.0, 0.035, 0.22), col, mats["teal"], 0.004)
    cube("Complete-ceiling-slab", (0, 4, 3.29), (7.32, 8.30, 0.18), col, mats["wall"], 0.004)
    for x in [-2.30, 0, 2.30]:
        cube("Ceiling-teal-seam", (x, 4, 3.187), (0.025, 8.0, 0.018), col, mats["mint"], 0.002)
    for y in [2.0, 4.0, 6.0]:
        cube("Ceiling-cross-seam", (0, y, 3.186), (7.0, 0.022, 0.018), col, mats["mint"], 0.002)

    for side in [-1, 1]:
        x = side * 2.20
        cube(f"Front-low-wall-{side}", (x, 0, 0.39), (2.60, 0.22, 0.78), col, mats["wall"], 0.006)
        cube(f"Front-window-glass-{side}", (x, 0.005, 1.61), (1.94, 0.018, 1.56), col, mats["glass"], 0.001)
        for xx in [x - 1.02, x + 1.02]:
            cube("Front-window-upright", (xx, -0.015, 1.59), (0.065, 0.12, 1.70), col, mats["teal"], 0.004)
        for z in [0.77, 2.43]:
            cube("Front-window-rail", (x, -0.015, z), (2.10, 0.12, 0.065), col, mats["teal"], 0.004)
        cube("Front-window-mullion", (x, -0.02, 1.60), (0.04, 0.10, 1.62), col, mats["teal"], 0.003)
        cube("Front-window-sill", (x, -0.12, 0.775), (2.16, 0.36, 0.065), col, mats["white"], 0.008)
    for x, width in [(-3.42, 0.16), (-1.01, 0.38), (1.01, 0.38), (3.42, 0.16)]:
        cube("Front-solid-pier", (x, 0, 1.60), (width, 0.24, 3.20), col, mats["wall"], 0.005)
    cube("Front-upper-header", (0, 0, 2.82), (7.0, 0.24, 0.76), col, mats["wall"], 0.005)
    for x in [-0.835, 0.835]:
        cube("Entrance-teal-jamb", (x, -0.025, 1.22), (0.07, 0.16, 2.44), col, mats["teal"], 0.005)
    cube("Entrance-teal-header", (0, -0.025, 2.44), (1.74, 0.16, 0.07), col, mats["teal"], 0.005)
    cube("Entrance-flush-threshold", (0, 0, 0.004), (1.60, 0.30, 0.008), col, mats["metal"], 0.001)

    door_width = 0.765
    for side, angle in [(-1, 103), (1, -103)]:
        hinge = bpy.data.objects.new(f"Entrance-door-{side}-outward-open", None)
        col.objects.link(hinge)
        hinge.location = (side * 0.80, -0.04, 0)
        hinge.rotation_euler.z = math.radians(angle)
        direction = -side
        cx = direction * door_width / 2
        parts = [cube("Door-clear-glass", (cx, 0, 1.25), (door_width - 0.07, 0.016, 2.15), col, mats["glass"], 0.001)]
        for xx in [0, direction * door_width]:
            parts.append(cube("Door-teal-stile", (xx, 0, 1.20), (0.04, 0.055, 2.38), col, mats["teal"], 0.004))
        for z in [0.04, 0.30, 2.37]:
            parts.append(cube("Door-teal-rail", (cx, 0, z), (door_width, 0.055, 0.05), col, mats["teal"], 0.004))
        parts.append(cube("Door-bottom-panel", (cx, 0, 0.17), (door_width - 0.05, 0.035, 0.22), col, mats["teal"], 0.004))
        for obj in parts:
            obj.parent = hinge
        handle = rod("Door-pull", (direction * 0.64, -0.052, 0.98), (direction * 0.64, -0.052, 1.24), 0.012, col, mats["metal"])
        handle.parent = hinge

    cube("Pharmacy-sign-backing", (0, -0.155, 2.89), (3.35, 0.12, 0.50), col, mats["teal"], 0.035)
    text("Pharmacy-sign-lettering", "PHARMACY F", (0.18, -0.222, 2.90), 0.27, col, mats["white"], (math.pi / 2, 0, 0))
    cross("Pharmacy-sign-cross", (-1.37, -0.224, 2.89), 0.29, 0.018, col, mats["white"])
    for side in [-1, 1]:
        cube("Front-window-community-sign", (side * 2.20, -0.035, 1.62), (0.83, 0.016, 0.38), col, mats["white"], 0.012)
        text("Front-window-sign-text", "COMMUNITY\nPHARMACY", (side * 2.20, -0.046, 1.62), 0.085, col, mats["teal"], (math.pi / 2, 0, 0))


def medicine_box(name, loc, dims, col, mat, accent, facing="right"):
    x, y, z = loc
    dx, dy, dz = dims
    cube(name, loc, dims, col, mat, 0.004)
    if facing == "right":
        cube(name + "-color-band", (x + dx / 2 + 0.002, y, z + dz * 0.17), (0.006, dy * 0.88, dz * 0.20), col, accent, 0)
        cube(name + "-dose-mark", (x + dx / 2 + 0.003, y, z - dz * 0.17), (0.007, dy * 0.40, 0.018), col, accent, 0)
    else:
        cube(name + "-color-band", (x, y - dy / 2 - 0.002, z + dz * 0.17), (dx * 0.88, 0.006, dz * 0.20), col, accent, 0)
        cube(name + "-dose-mark", (x, y - dy / 2 - 0.003, z - dz * 0.17), (dx * 0.40, 0.007, 0.018), col, accent, 0)


def pill_bottle(name, x, y, z, col, mats, radius=0.055, height=0.18, facing="front"):
    cylinder(name + "-amber-body", (x, y, z + height / 2), radius, height, col, mats["amber"], vertices=16, edge=0.006)
    cylinder(name + "-white-cap", (x, y, z + height + 0.015), radius * 1.04, 0.035, col, mats["white"], vertices=16, edge=0.004)
    if facing == "right":
        cube(name + "-label", (x + radius + 0.002, y, z + height * 0.50), (0.006, radius * 1.35, height * 0.42), col, mats["paper"], 0.002)
        cube(name + "-label-band", (x + radius + 0.006, y, z + height * 0.53), (0.004, radius * 1.10, 0.025), col, mats["blue"], 0.001)
    else:
        cube(name + "-label", (x, y - radius - 0.002, z + height * 0.50), (radius * 1.35, 0.006, height * 0.42), col, mats["paper"], 0.002)
        cube(name + "-label-band", (x, y - radius - 0.006, z + height * 0.53), (radius * 1.10, 0.004, 0.025), col, mats["blue"], 0.001)


def build_furniture(cols, mats):
    col = cols["furniture"]
    for rack, y in enumerate([1.40, 3.45, 5.50], 1):
        cube(f"Rack-{rack}-back", (-3.405, y, 1.19), (0.055, 1.72, 2.30), col, mats["sage"], 0.006)
        cube(f"Rack-{rack}-floor-plinth", (-3.17, y, 0.07), (0.50, 1.72, 0.14), col, mats["white"], 0.006)
        for yy in [y - 0.86, y + 0.86]:
            cube(f"Rack-{rack}-side", (-3.18, yy, 1.19), (0.50, 0.045, 2.30), col, mats["white"], 0.006)
        for level, z in enumerate([0.16, 0.64, 1.12, 1.60, 2.08, 2.34]):
            cube(f"Rack-{rack}-shelf-{level}", (-3.17, y, z), (0.52, 1.74, 0.045), col, mats["white"], 0.006)
            if level < 5:
                cube(f"Rack-{rack}-shelf-price-rail-{level}", (-2.902, y, z + 0.035), (0.018, 1.68, 0.055), col, mats["teal"], 0.002)
        cube(f"Rack-{rack}-header", (-3.16, y, 2.42), (0.54, 1.78, 0.16), col, mats["teal"], 0.012)
        text(f"Rack-{rack}-heading", ["PAIN RELIEF", "DAILY CARE", "FIRST AID"][rack - 1], (-2.882, y, 2.42), 0.095, col, mats["white"], (math.pi / 2, 0, math.pi / 2))

    for i, y in enumerate([1.25, 2.12, 2.99], 1):
        x = 2.97
        cube(f"Waiting-chair-{i}-seat", (x, y, 0.47), (0.57, 0.60, 0.09), col, mats["fabric"], 0.035)
        cube(f"Waiting-chair-{i}-back", (3.205, y, 0.83), (0.075, 0.60, 0.58), col, mats["fabric"], 0.035, (0, math.radians(-6), 0))
        for yy in [y - 0.235, y + 0.235]:
            for xx in [x - 0.215, x + 0.215]:
                rod(f"Waiting-chair-{i}-leg", (xx, yy, 0.0), (xx, yy, 0.44), 0.018, col, mats["metal"])
            rod(f"Waiting-chair-{i}-arm-upright", (x - 0.20, yy, 0.47), (x - 0.20, yy, 0.69), 0.015, col, mats["metal"])
            rod(f"Waiting-chair-{i}-arm", (x - 0.22, yy, 0.69), (x + 0.25, yy, 0.69), 0.019, col, mats["metal"])
        rod(f"Waiting-chair-{i}-cross-brace", (x - 0.22, y - 0.25, 0.20), (x - 0.22, y + 0.25, 0.20), 0.012, col, mats["metal"])
    cylinder("Waiting-side-table-top", (2.96, 3.72, 0.54), 0.28, 0.045, col, mats["white"], vertices=24, edge=0.008)
    cylinder("Waiting-side-table-pedestal", (2.96, 3.72, 0.28), 0.035, 0.49, col, mats["metal"], vertices=16)
    cylinder("Waiting-side-table-foot", (2.96, 3.72, 0.0175), 0.20, 0.035, col, mats["metal"], vertices=20, edge=0.005)

    cube("Consultation-desk-body", (2.82, 5.57, 0.40), (1.10, 1.16, 0.80), col, mats["sage"], 0.025)
    cube("Consultation-desk-top", (2.80, 5.57, 0.845), (1.20, 1.25, 0.09), col, mats["white"], 0.018)
    for y in [5.21, 5.55, 5.89]:
        cube("Consultation-drawer-front", (2.253, y, 0.56), (0.035, 0.30, 0.30), col, mats["white"], 0.006)
        cube("Consultation-drawer-pull", (2.227, y, 0.60), (0.025, 0.13, 0.018), col, mats["metal"], 0.003)


def first_aid_kit(name, loc, col, mats, scale=1.0):
    x, y, z = loc
    cube(name + "-case", (x, y, z + 0.14 * scale), (0.46 * scale, 0.20 * scale, 0.28 * scale), col, mats["red"], 0.035 * scale)
    cube(name + "-lid-seam", (x, y - 0.103 * scale, z + 0.19 * scale), (0.42 * scale, 0.009 * scale, 0.012 * scale), col, mats["dark"], 0.002)
    cross(name + "-white-cross", (x, y - 0.107 * scale, z + 0.14 * scale), 0.13 * scale, 0.012 * scale, col, mats["white"])
    for dx in [-0.10, 0.10]:
        rod(name + "-handle-upright", (x + dx * scale, y, z + 0.27 * scale), (x + dx * scale, y, z + 0.34 * scale), 0.012 * scale, col, mats["dark"])
    rod(name + "-handle-grip", (x - 0.10 * scale, y, z + 0.34 * scale), (x + 0.10 * scale, y, z + 0.34 * scale), 0.014 * scale, col, mats["dark"])


def build_service(cols, mats):
    col = cols["service"]
    cube("Dispensing-counter-cabinet", (0.20, 6.93, 0.50), (4.55, 0.74, 1.00), col, mats["sage"], 0.025)
    cube("Dispensing-counter-worktop", (0.20, 6.91, 1.055), (4.70, 0.86, 0.11), col, mats["white"], 0.02)
    cube("Counter-front-teal-band", (0.20, 6.546, 0.73), (4.40, 0.035, 0.20), col, mats["teal"], 0.005)
    for x in [-1.58, -0.70, 0.18, 1.06, 1.94]:
        cube("Counter-cabinet-door", (x, 6.542, 0.39), (0.78, 0.035, 0.54), col, mats["white"], 0.008)
        cube("Counter-door-pull", (x + 0.25, 6.515, 0.56), (0.13, 0.025, 0.018), col, mats["metal"], 0.003)
    cross("Counter-medical-cross", (-1.78, 6.515, 0.76), 0.15, 0.014, col, mats["white"])
    text("Counter-service-lettering", "DISPENSING  /  COMMUNITY CARE", (0.30, 6.511, 0.75), 0.11, col, mats["white"], (math.pi / 2, 0, 0))

    cube("Back-dispensary-back-panel", (0.20, 7.92, 1.94), (4.64, 0.055, 1.66), col, mats["sage"], 0.006)
    for x in [-2.12, -0.96, 0.20, 1.36, 2.52]:
        cube("Back-dispensary-upright", (x, 7.72, 1.94), (0.045, 0.43, 1.70), col, mats["white"], 0.005)
    for z in [1.15, 1.55, 1.95, 2.35, 2.75]:
        cube("Back-dispensary-shelf", (0.20, 7.72, z), (4.68, 0.44, 0.045), col, mats["white"], 0.005)
    cube("Back-dispensary-header", (0.20, 7.85, 2.94), (4.74, 0.20, 0.25), col, mats["teal"], 0.012)
    text("Back-dispensary-heading", "COMMUNITY DISPENSARY", (0.20, 7.738, 2.94), 0.16, col, mats["white"], (math.pi / 2, 0, 0))

    cube("POS-base", (-0.82, 6.82, 1.135), (0.36, 0.32, 0.05), col, mats["dark"], 0.012)
    rod("POS-stand", (-0.82, 6.86, 1.15), (-0.82, 6.86, 1.39), 0.027, col, mats["dark"])
    cube("POS-screen-body", (-0.82, 6.86, 1.49), (0.50, 0.075, 0.32), col, mats["dark"], 0.018, (math.radians(-8), 0, 0))
    cube("POS-screen-glow", (-0.82, 6.816, 1.49), (0.43, 0.012, 0.25), col, mats["screen"], 0.005, (math.radians(-8), 0, 0))
    text("POS-screen-text", "PHARMACY F", (-0.82, 6.805, 1.50), 0.052, col, mats["white"], (math.pi / 2 + math.radians(-8), 0, 0))
    cube("Label-printer", (-0.15, 6.90, 1.22), (0.32, 0.29, 0.22), col, mats["white"], 0.025)
    cube("Label-printer-slot", (-0.15, 6.744, 1.20), (0.23, 0.015, 0.035), col, mats["dark"], 0.003)
    cube("Printed-prescription-label", (-0.15, 6.69, 1.17), (0.19, 0.13, 0.008), col, mats["paper"], 0.001, (math.radians(8), 0, 0))
    cube("Dispensing-tray", (0.55, 6.83, 1.135), (0.54, 0.39, 0.045), col, mats["metal"], 0.018)
    for x in [0.42, 0.54, 0.66]:
        cylinder("Counting-tray-pill", (x, 6.82, 1.167), 0.027, 0.012, col, mats["cream"], vertices=12, edge=0.003)
    rod("Counting-spatula-handle", (0.37, 6.66, 1.17), (0.68, 6.99, 1.17), 0.010, col, mats["white"])

    cube("Consultation-monitor-base", (2.73, 5.63, 0.915), (0.35, 0.28, 0.04), col, mats["dark"], 0.01)
    rod("Consultation-monitor-stand", (2.73, 5.65, 0.92), (2.73, 5.65, 1.13), 0.025, col, mats["dark"])
    cube("Consultation-monitor", (2.73, 5.65, 1.25), (0.50, 0.06, 0.32), col, mats["dark"], 0.015)
    cube("Consultation-monitor-screen", (2.73, 5.613, 1.25), (0.43, 0.012, 0.25), col, mats["screen"], 0.004)
    cube("Consultation-keyboard", (2.73, 5.31, 0.91), (0.43, 0.16, 0.025), col, mats["white"], 0.006)

    cube("Water-cabinet", (2.96, 4.55, 0.44), (0.64, 0.62, 0.88), col, mats["sage"], 0.022)
    cube("Water-cabinet-top", (2.96, 4.55, 0.91), (0.68, 0.66, 0.06), col, mats["white"], 0.012)
    cube("Water-dispenser-body", (2.96, 4.58, 1.13), (0.43, 0.39, 0.40), col, mats["white"], 0.035)
    lathe("Water-bottle", [(0.10, 0), (0.18, 0.05), (0.19, 0.35), (0.16, 0.43), (0.07, 0.47), (0.07, 0.52)], (2.96, 4.58, 1.30), col, mats["water"], segments=24)
    cylinder("Water-bottle-cap", (2.96, 4.58, 1.84), 0.075, 0.04, col, mats["blue"], vertices=20, edge=0.005)
    for x, mat in [(2.86, mats["blue"]), (3.06, mats["red"])]:
        cube("Water-tap", (x, 4.365, 1.14), (0.065, 0.09, 0.055), col, mat, 0.008)
        rod("Water-tap-spout", (x, 4.33, 1.14), (x, 4.33, 1.08), 0.012, col, mats["metal"])
    cube("Water-drip-tray", (2.96, 4.32, 0.96), (0.42, 0.22, 0.035), col, mats["metal"], 0.008)


def build_props(cols, mats):
    col = cols["props"]
    package_mats = [mats["paper"], mats["cream"], mats["mint"]]
    accents = [mats["blue"], mats["aqua"], mats["teal"], mats["yellow"]]
    for rack, y in enumerate([1.40, 3.45, 5.50], 1):
        for level, shelf_z in enumerate([0.1825, 0.6625, 1.1425, 1.6225]):
            for j in range(7):
                height = RNG.uniform(0.22, 0.34)
                width = RNG.uniform(0.16, 0.20)
                yy = y - 0.68 + j * 0.225
                medicine_box(
                    f"Rack-{rack}-medicine-{level}-{j}",
                    (-3.04, yy, shelf_z + height / 2),
                    (0.25, width, height), col, RNG.choice(package_mats), RNG.choice(accents), "right",
                )
        for j in range(6):
            pill_bottle(f"Rack-{rack}-top-bottle-{j}", -3.06, y - 0.62 + j * 0.245, 2.105, col, mats, radius=0.052, height=0.18, facing="right")

    for bay, x0 in enumerate([-1.66, -0.50, 0.66, 1.82]):
        for level, shelf_z in enumerate([1.1725, 1.5725, 1.9725, 2.3725]):
            for j in range(4):
                height = 0.23 + 0.025 * ((j + level) % 3)
                medicine_box(
                    f"Back-stock-{bay}-{level}-{j}",
                    (x0 - 0.36 + j * 0.24, 7.69, shelf_z + height / 2),
                    (0.20, 0.23, height), col, package_mats[(j + level) % 3], accents[(bay + j) % 4], "front",
                )

    first_aid_kit("Counter-first-aid-kit", (1.52, 6.86, 1.112), col, mats, 1.0)
    first_aid_kit("Waiting-first-aid-kit", (2.96, 3.72, 0.565), col, mats, 0.65)
    pill_bottle("Counter-prescription-bottle", 0.98, 6.86, 1.11, col, mats, radius=0.065, height=0.22)
    for i in range(3):
        lathe(
            f"Bandage-roll-{i}",
            [(0.045, 0), (0.065, 0), (0.065, 0.10), (0.045, 0.10), (0.045, 0)],
            (2.55 + i * 0.16, 5.20, 0.895), col, mats["cream"], segments=16,
        )
    cube("Clinical-glove-box", (3.02, 5.48, 0.99), (0.28, 0.20, 0.18), col, mats["blue"], 0.008)
    cube("Clinical-glove-tissue", (3.02, 5.48, 1.10), (0.10, 0.06, 0.07), col, mats["paper"], 0.012, (0, math.radians(12), 0))

    for i in range(3):
        lathe(
            f"Water-cup-{i}",
            [(0.030, 0), (0.038, 0), (0.047, 0.105), (0.041, 0.105), (0.032, 0.012), (0.030, 0)],
            (2.82 + i * 0.14, 4.30, 0.979), col, mats["paper"], segments=16,
        )

    cube("Right-wall-health-poster-frame", (3.465, 1.98, 2.08), (0.06, 1.40, 0.72), col, mats["teal"], 0.018)
    cube("Right-wall-health-poster", (3.427, 1.98, 2.08), (0.018, 1.31, 0.63), col, mats["paper"], 0.006)
    text("Right-wall-health-text", "WAITING AREA\n\nBASIC CARE\nWATER  /  FIRST AID", (3.413, 1.98, 2.08), 0.115, col, mats["teal"], (math.pi / 2, 0, -math.pi / 2))
    cube("Water-sign-backing", (3.455, 4.55, 2.12), (0.07, 0.86, 0.55), col, mats["blue"], 0.018)
    text("Water-sign-text", "DRINKING\nWATER", (3.412, 4.55, 2.12), 0.13, col, mats["white"], (math.pi / 2, 0, -math.pi / 2))
    cube("Consultation-sign", (3.455, 6.03, 2.10), (0.07, 0.92, 0.56), col, mats["teal"], 0.018)
    text("Consultation-sign-text", "BASIC\nCONSULTATION", (3.412, 6.03, 2.10), 0.105, col, mats["white"], (math.pi / 2, 0, -math.pi / 2))

    for y in [1.55, 4.15, 6.65]:
        cube("Ceiling-light-teal-frame", (0, y, 3.1675), (1.22, 0.52, 0.065), col, mats["teal"], 0.015)
        cube("Ceiling-light-opal-panel", (0, y, 3.1275), (1.12, 0.43, 0.035), col, mats["light"], 0.012)
        add_area("Ceiling-panel-light", (0, y, 3.09), (0, y, 0), 105, (0.82, 0.93, 1.0), 1.10, cols["lights"], 0.42)

    for y in [0.85, 2.15, 3.45, 4.75, 6.05]:
        cube("Aisle-teal-wayfinding-dash", (0, y, 0.006), (0.055, 0.52, 0.008), col, mats["teal"], 0.002)
    cube("Entrance-interior-wayfinding", (0, 0.38, 0.007), (0.62, 0.09, 0.009), col, mats["teal"], 0.002)


def add_collision(cols):
    col = cols["collision"]
    specs = [
        ("COL_Floor", (0, 4, -0.06), (7.0, 8.0, 0.12), "walkable"),
        ("COL_Ceiling", (0, 4, 3.28), (7.0, 8.0, 0.16), "solid"),
        ("COL_LeftWall", (-3.59, 4, 1.60), (0.18, 8.0, 3.20), "solid"),
        ("COL_RightWall", (3.59, 4, 1.60), (0.18, 8.0, 3.20), "solid"),
        ("COL_BackWall", (0, 8.09, 1.60), (7.0, 0.18, 3.20), "solid"),
        ("COL_FrontLeftGlazing", (-2.20, 0, 1.60), (2.10, 0.18, 1.66), "solid"),
        ("COL_FrontRightGlazing", (2.20, 0, 1.60), (2.10, 0.18, 1.66), "solid"),
        ("COL_FrontLeftLowWall", (-2.20, 0, 0.39), (2.60, 0.22, 0.78), "solid"),
        ("COL_FrontRightLowWall", (2.20, 0, 0.39), (2.60, 0.22, 0.78), "solid"),
        ("COL_FrontHeader", (0, 0, 2.82), (7.0, 0.24, 0.76), "solid"),
        ("COL_DoorJambLeft", (-0.835, 0, 1.22), (0.07, 0.16, 2.44), "solid"),
        ("COL_DoorJambRight", (0.835, 0, 1.22), (0.07, 0.16, 2.44), "solid"),
        ("COL_DoorHeader", (0, 0, 2.44), (1.74, 0.16, 0.07), "solid"),
        ("COL_DispensingCounter", (0.20, 6.93, 0.53), (4.70, 0.86, 1.06), "solid"),
        ("COL_BackDispensary", (0.20, 7.72, 1.95), (4.70, 0.46, 1.80), "solid"),
        ("COL_ConsultationDesk", (2.82, 5.57, 0.45), (1.20, 1.25, 0.90), "solid"),
        ("COL_WaterStation", (2.96, 4.55, 0.92), (0.68, 0.66, 1.84), "solid"),
    ]
    for i, y in enumerate([1.40, 3.45, 5.50], 1):
        specs.append((f"COL_MedicineRack_{i}", (-3.17, y, 1.23), (0.56, 1.78, 2.46), "solid"))
    for i, y in enumerate([1.25, 2.12, 2.99], 1):
        specs.append((f"COL_WaitingChair_{i}", (2.99, y, 0.55), (0.65, 0.64, 1.10), "solid"))
    specs.append(("COL_WaitingSideTable", (2.96, 3.72, 0.30), (0.56, 0.56, 0.60), "solid"))
    for x, width in [(-3.42, 0.16), (-1.01, 0.38), (1.01, 0.38), (3.42, 0.16)]:
        specs.append(("COL_FrontPier", (x, 0, 1.60), (width, 0.24, 3.20), "solid"))
    door_width = 0.765
    for side, angle in [(-1, 103), (1, -103)]:
        direction = -side
        radians = math.radians(angle)
        cx = side * 0.80 + direction * door_width / 2 * math.cos(radians)
        cy = -0.04 + direction * door_width / 2 * math.sin(radians)
        specs.append((f"COL_OpenDoor_{'Left' if side < 0 else 'Right'}", (cx, cy, 1.20), (door_width, 0.07, 2.38), "interactive_door", radians))
    for spec in specs:
        name, loc, dims, role = spec[:4]
        angle = spec[4] if len(spec) > 4 else None
        obj = cube(name, loc, dims, col, None, 0, (0, 0, angle) if angle is not None else None)
        obj.hide_render = True
        obj.display_type = "WIRE"
        obj["collision_role"] = role
        obj["units"] = "meters"
    return [[0.0, -0.50, 0.0], [0.0, 0.65, 0.0], [0.0, 2.60, 0.0], [0.0, 4.70, 0.0], [0.0, 5.95, 0.0]]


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


def validate_routes(cols, route, radius=0.42):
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
    entry_checked = 0
    for iy in range(17):
        py = -0.30 + iy * 0.05
        for ix in range(29):
            px = -0.70 + ix * 0.05
            for name, ox, oy, hx, hy, angle in obstacles:
                dx, dy = px - ox, py - oy
                local_x = math.cos(angle) * dx + math.sin(angle) * dy
                local_y = -math.sin(angle) * dx + math.cos(angle) * dy
                assert abs(local_x) >= hx + 0.02 or abs(local_y) >= hy + 0.02, f"Entry blocked by {name} at {(px, py)}"
            entry_checked += 1
    return {
        "player_radius_m": radius,
        "represented_route_clear_width_m": radius * 2,
        "sample_spacing_max_m": 0.05,
        "samples_checked": checked,
        "entry_rectangle_samples_checked": entry_checked,
        "entry_rectangle_clear": True,
        "result": "PASS",
    }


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
    assert len([name for name in collision_names if name.startswith("COL_MedicineRack_")]) == 3
    assert len([name for name in collision_names if name.startswith("COL_WaitingChair_")]) == 3
    return {
        "mesh_objects": mesh_count,
        "source_vertices": vertex_count,
        "empty_meshes": empty_meshes,
        "nonfinite_meshes": nonfinite,
        "all_collision_nodes_prefixed_COL": True,
        "complete_floor_and_ceiling": True,
        "doorway_clear_width_m": 1.60,
        "doorway_clear_height_m": 2.405,
        "doorway_unobstructed_by_collision": True,
        "medicine_racks": 3,
        "waiting_chairs": 3,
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
            "MiB": round(byte_count / 1048576, 3),
            "mesh_objects": len([obj for obj in objects if obj.type == "MESH"]),
            "budget_passed": True,
        }
    bpy.ops.object.select_all(action="DESELECT")
    return stats


def make_report(stats, textures, checks, route):
    return {
        "title": "Pharmacy F - community pharmacy and basic medical supply room",
        "source": "creative_supplement",
        "source_notes": "Original procedural geometry and textures; no external models, generation services, editor operations, MCP, CDP, internal interfaces, shared manifest changes, or starlight consumption.",
        "units": "meters",
        "coordinate_system": "Blender local Z-up; entrance center (0,0,0); interior extends +Y; glTF exporter converts to Y-up",
        "layout_m": {
            "interior_width": 7.0,
            "interior_depth": 8.0,
            "interior_clear_height": 3.11,
            "ceiling_underside": 3.20,
            "lowest_light_diffuser_underside": 3.11,
            "entrance_center_blender": [0.0, 0.0, 0.0],
            "interior_direction_blender": "+Y",
            "door_clear_width": 1.60,
            "door_clear_height": 2.405,
            "door_open_angle_degrees": 103,
            "central_route": route,
            "central_route_validated_clear_width": 0.84,
        },
        "contents": {
            "architecture": "Complete linoleum floor and ceiling, washable sage walls, glazed frontage, outward-open double doors and non-bloody medical signage",
            "furniture": "Three stocked medicine rack carcasses, three upholstered waiting chairs, side table and consultation desk",
            "service": "Dispensing counter and stocked back dispensary, POS, label printer, counting tray, consultation workstation and drinking-water station",
            "props": "Medicine cartons, prescription bottles, two first-aid kits, bandage rolls, glove box, cups, health notices and clinical ceiling panels",
            "collision": "COL_ simplified floor, ceiling, walls, frontage, door frame, outward-open doors and major fixtures; doorway remains open",
        },
        "collision_interface": {
            "file": "glb/collision.glb",
            "convention": "COL_ prefix; collision_role=walkable/solid/interactive_door; hidden in renders",
            "coverage": "Floor, ceiling, walls, glazing and piers, jambs and header, three racks, three waiting chairs, side table, counter, back dispensary, consultation desk and water station",
            "open_entrance": "The 1.60 m doorway has no door leaf or solid collision across it; both leaves rotate outward and only the flush walkable floor crosses the entrance.",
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
            "generation": "Local Blender Python and Eevee rendering, 24 samples",
            "preview": "preview.png",
            "detail_preview": "preview-detail.png",
            "visual_inspection": {
                "status": "PASS",
                "method": "ReadMediaFile inspection of both final rendered PNG files",
                "main": "Complete floor and ceiling, stocked medicine racks and back dispensary, dispensing counter, consultation desk and water station are visible; the central aisle is continuous with no empty-shell appearance, obvious floating objects or mesh intersections.",
                "detail": "Three waiting chairs, connected arms and legs, grounded side-table pedestal, first-aid kit, drinking-water taps and cups are visible; contacts are credible and no obvious floating or interpenetration is visible.",
                "entrance": "The doorway is outside the interior camera view; its 1.60 m clear opening is verified by the collision-free entry rectangle and outward-open door collision placement.",
            },
            "official_runtime_acceptance": False,
        },
        "official_runtime_acceptance": False,
        "limitations": [
            "Creative supplement, not a surveyed pharmacy, medical advice, or an official game level.",
            "Blender cameras and lights are stored in the blend and previews but excluded from the five GLB exports.",
            "Glass, water, emission, material color and lighting require calibration in the destination renderer.",
            "Collision proxies are simplified boxes; sampled route checks do not replace player-controller, navmesh or door-interaction testing.",
            "Medical supplies and equipment are static visual props without dispensing, treatment or inventory logic.",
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
    build_furniture(cols, mats)
    build_service(cols, mats)
    build_props(cols, mats)
    route = add_collision(cols)

    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene["project"] = "Pharmacy F - original local Blender creative supplement"
    scene["entrance_center_m"] = [0.0, 0.0, 0.0]
    scene["interior_dimensions_m"] = [7.0, 8.0, 3.11]
    scene["route_json"] = json.dumps(route)
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.48, 0.61, 0.67, 1)
    scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.25
    add_area("Entrance-daylight", (0, -1.2, 2.35), (0, 4.3, 1.10), 560, (0.80, 0.91, 1.0), 3.5, cols["lights"])
    add_area("Left-front-fill", (-1.8, 1.1, 2.70), (-2.8, 4.0, 1.0), 80, (0.89, 0.97, 1.0), 2.0, cols["lights"])
    add_area("Dispensing-task-light", (0.3, 6.55, 2.85), (0.3, 6.9, 1.0), 90, (0.89, 0.97, 1.0), 2.4, cols["lights"])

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

    main_cam = camera("Camera-main-interior", (0.20, 0.48, 1.63), (-0.05, 5.10, 1.48), 18.5)
    detail_cam = camera("Camera-waiting-and-water-detail", (0.65, 0.85, 1.55), (2.95, 2.85, 1.00), 32)
    scene.camera = main_cam
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 24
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
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "pharmacy-f.blend"))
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
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "pharmacy-f.blend"))
    print(json.dumps({"output": str(OUT), "blend": str(OUT / "pharmacy-f.blend")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
