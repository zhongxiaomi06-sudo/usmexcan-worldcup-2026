"""Build a compact ruined street and two portals using only local Blender.

Run: blender -b --factory-startup -P tools/generate_war_zone.py
Outputs: build/joker-street/war-zone/
"""
from pathlib import Path
import json
import math
import random
import struct

import bpy
import numpy as np
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "joker-street" / "war-zone"
OUT.mkdir(parents=True, exist_ok=True)
RNG = random.Random(20261116)
NRNG = np.random.default_rng(20261116)
MAX_STREET_TRIANGLES = 28000
MAX_PORTAL_TRIANGLES = 2000
MAX_GLB_BYTES = 10 * 1024 * 1024

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
for datablocks in (bpy.data.meshes, bpy.data.curves, bpy.data.materials, bpy.data.images):
    for block in list(datablocks):
        if block.users == 0:
            datablocks.remove(block)

scene = bpy.context.scene
scene.name = "WAR ZONE | 30m x 55m"
scene.unit_settings.system = "METRIC"
scene.unit_settings.scale_length = 1.0
bpy.context.preferences.filepaths.save_version = 0


def collection(name):
    coll = bpy.data.collections.new(name)
    scene.collection.children.link(coll)
    return coll


GROUND = collection("01 | Road and accessible ground")
WEST = collection("02 | West shattered concrete buildings")
EAST = collection("03 | East shattered concrete buildings")
VEHICLES = collection("04 | Burned vehicles")
COVER = collection("05 | Rubble and cover")
EFFECTS = collection("06 | Local fire smoke and warning lights")
DETAILS = collection("07 | Street details and signage")
STUDIO = collection("STUDIO | Preview only - not exported")
ASSET_COLLECTIONS = [GROUND, WEST, EAST, VEHICLES, COVER, EFFECTS, DETAILS]


def move_to(obj, coll):
    for old in list(obj.users_collection):
        old.objects.unlink(obj)
    coll.objects.link(obj)
    return obj


def value_noise(size, cells):
    grid = NRNG.random((cells, cells), dtype=np.float32)
    coords = np.linspace(0, cells, size, endpoint=False, dtype=np.float32)
    i0 = np.floor(coords).astype(np.int32)
    f = coords - i0
    f = f * f * (3.0 - 2.0 * f)
    i1 = (i0 + 1) % cells
    a = grid[i0[:, None], i0[None, :]]
    b = grid[i0[:, None], i1[None, :]]
    c = grid[i1[:, None], i0[None, :]]
    d = grid[i1[:, None], i1[None, :]]
    return ((a * (1 - f[None, :]) + b * f[None, :]) * (1 - f[:, None]) +
            (c * (1 - f[None, :]) + d * f[None, :]) * f[:, None]).astype(np.float32)


def packed_image(name, data, noncolor=False):
    if data.ndim == 2:
        data = np.repeat(data[:, :, None], 3, axis=2)
    if data.shape[2] == 3:
        alpha = np.ones((*data.shape[:2], 1), dtype=np.float32)
        data = np.concatenate((data, alpha), axis=2)
    image = bpy.data.images.new(name, width=data.shape[1], height=data.shape[0], alpha=True)
    image.colorspace_settings.name = "Non-Color" if noncolor else "sRGB"
    image.pixels.foreach_set(np.clip(data, 0, 1).astype(np.float32).ravel())
    image.update()
    image.pack()
    return image


def surface_images(label, base, size=512, metallic=False):
    broad = value_noise(size, 7)
    medium = value_noise(size, 29)
    fine = value_noise(size, 109)
    grain = value_noise(size, 233)
    pits = np.clip((0.28 - grain) * 4.0, 0, 0.48)
    height = broad * 0.35 + medium * 0.31 + fine * 0.22 + grain * 0.12 - pits * 0.35
    tone = 0.73 + broad * 0.30 + medium * 0.18 + fine * 0.10 - pits * 0.30
    rgb = np.asarray(base, dtype=np.float32)[None, None, :] * tone[:, :, None]
    rgb += (grain[:, :, None] - 0.5) * (0.045 if not metallic else 0.025)
    if metallic:
        rust = np.clip((medium - 0.57) * 2.8, 0, 0.52)
        rgb = rgb * (1 - rust[:, :, None]) + np.array([0.29, 0.105, 0.035]) * rust[:, :, None]
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 6.0
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 6.0
    normal = np.stack((-dx, -dy, np.ones_like(dx)), axis=2)
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)
    normal = normal * 0.5 + 0.5
    roughness = np.clip(0.72 + fine * 0.20 + pits * 0.18, 0, 1)
    return {
        "base": packed_image(label + " | BaseColor", rgb),
        "normal": packed_image(label + " | Normal", normal, True),
        "roughness": packed_image(label + " | Roughness", roughness, True),
    }


def principled(name, color, roughness=0.75, metallic=0.0, emission=None, strength=0.0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission is not None:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1)
        bsdf.inputs["Emission Strength"].default_value = strength
    return mat


def pbr_material(name, images, color, metallic=0.0):
    mat = principled(name, color, 0.85, metallic)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    base = nodes.new("ShaderNodeTexImage")
    base.image = images["base"]
    base.location = (-600, 250)
    links.new(base.outputs["Color"], bsdf.inputs["Base Color"])
    normal_tex = nodes.new("ShaderNodeTexImage")
    normal_tex.image = images["normal"]
    normal_tex.location = (-600, -40)
    normal = nodes.new("ShaderNodeNormalMap")
    normal.inputs["Strength"].default_value = 0.72
    normal.location = (-300, -20)
    links.new(normal_tex.outputs["Color"], normal.inputs["Color"])
    links.new(normal.outputs["Normal"], bsdf.inputs["Normal"])
    rough = nodes.new("ShaderNodeTexImage")
    rough.image = images["roughness"]
    rough.location = (-600, -320)
    links.new(rough.outputs["Color"], bsdf.inputs["Roughness"])
    return mat


CONCRETE_IMAGES = surface_images("Concrete | fractured aggregate", (0.38, 0.405, 0.42))
ASPHALT_IMAGES = surface_images("Asphalt | dust and aggregate", (0.155, 0.17, 0.185))
METAL_IMAGES = surface_images("Burned steel | oxidation", (0.13, 0.15, 0.16), 256, True)
M = {
    "concrete": pbr_material("PBR | cold broken concrete", CONCRETE_IMAGES, (0.38, 0.405, 0.42)),
    "asphalt": pbr_material("PBR | scarred asphalt", ASPHALT_IMAGES, (0.155, 0.17, 0.185)),
    "metal": pbr_material("PBR | burned vehicle steel", METAL_IMAGES, (0.13, 0.15, 0.16), 0.55),
    "interior": principled("Unlit charcoal interiors", (0.032, 0.039, 0.047), 0.96),
    "soot": principled("Matte soot and road cracks", (0.012, 0.016, 0.021), 0.98),
    "glass": principled("Remaining smoky glass shards", (0.055, 0.115, 0.14), 0.26, 0.50),
    "rebar": principled("Exposed dark rusted reinforcement", (0.12, 0.058, 0.028), 0.86, 0.58),
    "rubber": principled("Charred tire rubber", (0.014, 0.017, 0.02), 0.96),
    "road_paint": principled("Faded warm road paint", (0.58, 0.53, 0.38), 0.90),
    "orange": principled("Warning orange paint", (0.94, 0.19, 0.025), 0.62),
    "sandbag": principled("Dusty olive sandbags", (0.23, 0.245, 0.18), 0.96),
    "wood": principled("Charred timber", (0.052, 0.043, 0.035), 0.98),
    "lamp": principled("Orange warning light", (1.0, 0.20, 0.015), 0.30, emission=(1.0, 0.12, 0.008), strength=7.0),
    "fire_red": principled("Flame outer red", (0.8, 0.018, 0.001), 0.5, emission=(1.0, 0.012, 0.001), strength=2.2),
    "fire_orange": principled("Flame orange", (1.0, 0.10, 0.002), 0.5, emission=(1.0, 0.065, 0.001), strength=3.8),
    "fire_yellow": principled("Flame hot core", (1.0, 0.42, 0.015), 0.5, emission=(1.0, 0.30, 0.008), strength=5.5),
}


def smoke_material():
    size = 256
    coords = np.linspace(-1, 1, size, dtype=np.float32)
    x, y = np.meshgrid(coords, coords)
    radius = np.sqrt(x * x + y * y)
    turbulence = value_noise(size, 9) * 0.65 + value_noise(size, 31) * 0.35
    alpha = np.clip(1.0 - radius, 0, 1) ** 1.10
    alpha *= np.clip(0.50 + turbulence * 0.80, 0, 1) * 0.94
    tone = 0.24 + turbulence * 0.30
    rgba = np.stack((tone * 0.86, tone * 0.91, tone, alpha), axis=2)
    image = packed_image("Smoke | soft turbulent alpha", rgba)
    mat = principled("Smoke | alpha cards, no volume", (0.12, 0.14, 0.17), 1.0)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = image
    tex.location = (-450, 100)
    bsdf = nodes.get("Principled BSDF")
    links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    mat.surface_render_method = "DITHERED"
    return mat


M["smoke"] = smoke_material()


def project_uv(obj, scale=0.55):
    mesh = obj.data
    uv = mesh.uv_layers.new(name="UVMap")
    offset = (RNG.random() * 3, RNG.random() * 3)
    for poly in mesh.polygons:
        axis = max(range(3), key=lambda i: abs(poly.normal[i]))
        for loop_index in poly.loop_indices:
            co = mesh.vertices[mesh.loops[loop_index].vertex_index].co
            if axis == 1:
                u, v = co.x, co.z
            elif axis == 0:
                u, v = co.y, co.z
            else:
                u, v = co.x, co.y
            uv.data[loop_index].uv = (u * scale + offset[0], v * scale + offset[1])


def mesh_object(name, verts, faces, mat, coll, uv=False, parent=None):
    mesh = bpy.data.meshes.new(name + " | mesh")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    coll.objects.link(obj)
    materials = mat if isinstance(mat, (list, tuple)) else [mat]
    for material in materials:
        if material:
            mesh.materials.append(material)
    if parent:
        obj.parent = parent
    if uv:
        project_uv(obj)
    return obj


def box(name, loc, dims, mat, coll, parent=None, uv=False, rotation=None):
    x, y, z = (d * 0.5 for d in dims)
    verts = [(-x,-y,-z),(x,-y,-z),(x,y,-z),(-x,y,-z),
             (-x,-y,z),(x,-y,z),(x,y,z),(-x,y,z)]
    faces = [(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
    obj = mesh_object(name, verts, faces, mat, coll, uv, parent)
    obj.location = loc
    if rotation:
        obj.rotation_euler = rotation
    return obj


def cylinder(name, loc, radius, depth, mat, coll, parent=None, vertices=12, rotation=None):
    verts = []
    for z in (-depth / 2, depth / 2):
        for i in range(vertices):
            a = math.tau * i / vertices
            verts.append((radius * math.cos(a), radius * math.sin(a), z))
    faces = [tuple(reversed(range(vertices))), tuple(range(vertices, vertices * 2))]
    for i in range(vertices):
        j = (i + 1) % vertices
        faces.append((i, j, j + vertices, i + vertices))
    obj = mesh_object(name, verts, faces, mat, coll, False, parent)
    obj.location = loc
    if rotation:
        obj.rotation_euler = rotation
    for poly in obj.data.polygons:
        poly.use_smooth = len(poly.vertices) == 4
    return obj


def rod(name, a, b, radius, mat, coll, parent=None, vertices=8):
    a, b = Vector(a), Vector(b)
    obj = cylinder(name, (a + b) / 2, radius, (b - a).length, mat, coll, parent, vertices)
    obj.rotation_euler = (b - a).to_track_quat("Z", "Y").to_euler()
    return obj


def ellipsoid(name, loc, scale, mat, coll, parent=None, segments=12, rings=6):
    verts = [(0, 0, 1)]
    for ring in range(1, rings):
        theta = math.pi * ring / rings
        for segment in range(segments):
            phi = math.tau * segment / segments
            verts.append((math.sin(theta) * math.cos(phi), math.sin(theta) * math.sin(phi), math.cos(theta)))
    bottom = len(verts)
    verts.append((0, 0, -1))
    faces = []
    for i in range(segments):
        j = (i + 1) % segments
        faces.append((0, 1 + i, 1 + j))
    for ring in range(rings - 2):
        start = 1 + ring * segments
        following = start + segments
        for i in range(segments):
            j = (i + 1) % segments
            faces.append((start + i, following + i, following + j, start + j))
    last = 1 + (rings - 2) * segments
    for i in range(segments):
        j = (i + 1) % segments
        faces.append((bottom, last + j, last + i))
    obj = mesh_object(name, verts, faces, mat, coll, False, parent)
    obj.location = loc
    obj.scale = scale
    for poly in obj.data.polygons:
        poly.use_smooth = True
    return obj


def text_mesh(name, body, loc, size, mat, coll, parent=None, rotation=(math.pi / 2, 0, 0)):
    data = bpy.data.curves.new(name, "FONT")
    data.body = body
    data.align_x = "CENTER"
    data.align_y = "CENTER"
    data.size = size
    data.extrude = 0.001
    data.resolution_u = 2
    obj = bpy.data.objects.new(name, data)
    coll.objects.link(obj)
    obj.location = loc
    obj.rotation_euler = rotation
    data.materials.append(mat)
    if parent:
        obj.parent = parent
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.convert(target="MESH")
    return bpy.context.object


def empty(name, coll, loc=(0, 0, 0), rotation=None):
    obj = bpy.data.objects.new(name, None)
    coll.objects.link(obj)
    obj.location = loc
    if rotation:
        obj.rotation_euler = rotation
    return obj


box("Exact 30m x 55m district foundation", (0, 0, -0.20), (30, 55, 0.40), M["concrete"], GROUND, uv=True)
box("Clear north-south asphalt route | 9.2m", (0, 0, 0.015), (9.2, 55, 0.07), M["asphalt"], GROUND, uv=True)
for side in (-1, 1):
    box("Raised damaged sidewalk", (side * 6.05, 0, 0.10), (2.7, 55, 0.20), M["concrete"], GROUND, uv=True)
    for y in range(-26, 28, 3):
        if RNG.random() < 0.18:
            continue
        box("Broken curb segment", (side * 4.67, y, 0.17), (0.18, 2.65, 0.25), M["concrete"], GROUND, uv=True,
            rotation=(0, RNG.uniform(-0.035, 0.035), RNG.uniform(-0.025, 0.025)))
for y in range(-24, 27, 6):
    if y in (-12, 6, 18):
        continue
    box("Worn center dash", (0.08, y, 0.058), (0.12, 2.35, 0.012), M["road_paint"], GROUND)
for i in range(25):
    x = RNG.uniform(-4.25, 4.25)
    y = RNG.uniform(-26, 26)
    length = RNG.uniform(0.5, 1.8)
    angle = RNG.uniform(0, math.tau)
    points = [(x, y, 0.061)]
    for j in range(RNG.randint(2, 4)):
        x += math.cos(angle + RNG.uniform(-0.7, 0.7)) * length / 3
        y += math.sin(angle + RNG.uniform(-0.7, 0.7)) * length / 3
        points.append((x, y, 0.061))
    for a, b in zip(points, points[1:]):
        rod("Asphalt fracture", a, b, RNG.uniform(0.012, 0.026), M["soot"], GROUND, vertices=4)
for x, y, radius in [(-1.6, -4.5, 1.1), (2.1, 17.2, 0.85)]:
    verts = [(x, y, 0.064)]
    for i in range(13):
        a = math.tau * i / 13
        r = radius * RNG.uniform(0.72, 1.15)
        verts.append((x + math.cos(a) * r, y + math.sin(a) * r * 0.65, 0.064))
    faces = [(0, 1 + i, 1 + (i + 1) % 13) for i in range(13)]
    mesh_object("Shallow dark blast scar", verts, faces, M["soot"], GROUND)


def shard(name, x, y, z, side, coll, width=0.65, height=0.75):
    xx = x - side * 0.235
    verts = [(xx, y - width / 2, z - height / 2),
             (xx, y + width / 2, z - height / 2),
             (xx, y - width * 0.15, z + height * RNG.uniform(0.05, 0.5))]
    return mesh_object(name, verts, [(0, 1, 2)], M["glass"], coll)


def ruined_building(side, yc, stories, label):
    coll = WEST if side < 0 else EAST
    facade_x = side * 7.85
    outer_x = side * 14.35
    center_x = side * 11.1
    depth = 13.4
    floor_h = 3.05
    height = stories * floor_h
    root = empty(label, coll)
    bays = 4
    step = depth / bays
    columns = [yc - depth / 2 + i * step for i in range(bays + 1)]
    lower_height = height - floor_h
    for edge in (-1, 1):
        box(label + " | lower side return", (center_x, yc + edge * depth / 2, lower_height / 2),
            (6.65, 0.38, lower_height), M["concrete"], coll, root, True)
        for segment in range(3):
            segment_width = 6.65 / 3
            segment_height = RNG.uniform(0.85, floor_h)
            if segment == 1 and edge == -1:
                segment_height *= 0.42
            x = center_x + (segment - 1) * segment_width
            box(label + " | shattered upper side return", (x, yc + edge * depth / 2, lower_height + segment_height / 2),
                (segment_width - 0.05, 0.38, segment_height), M["concrete"], coll, root, True)
    damage_bay = 1 if side < 0 else 2
    for floor in range(stories):
        z0 = floor * floor_h
        box(label + " | exposed floor slab", (center_x, yc, z0 + 0.10),
            (6.45, depth - 0.30, 0.20), M["interior"] if floor else M["concrete"], coll, root, True)
        for index, y in enumerate(columns):
            pier_h = floor_h
            rear_pier_h = floor_h
            if floor == stories - 1:
                pier_h = RNG.uniform(1.2, 3.05)
                rear_pier_h = RNG.uniform(1.0, 3.05)
                if index in (damage_bay, damage_bay + 1):
                    rear_pier_h = RNG.uniform(0.35, 0.85)
            box(label + " | fractured facade pier", (facade_x, y, z0 + pier_h / 2),
                (0.50, 0.62, pier_h), M["concrete"], coll, root, True,
                rotation=(RNG.uniform(-0.012, 0.012), 0, 0))
            box(label + " | fractured rear pier", (outer_x, y, z0 + rear_pier_h / 2),
                (0.46, 0.62, rear_pier_h), M["concrete"], coll, root, True)
        for bay in range(bays):
            mid = (columns[bay] + columns[bay + 1]) / 2
            width = step - 0.58
            doorway = floor == 0 and bay == (1 if side < 0 else 2)
            if not doorway:
                box(label + " | window breast", (facade_x, mid, z0 + 0.40),
                    (0.44, width, 0.80), M["concrete"], coll, root, True)
            if not (floor == stories - 1 and RNG.random() < 0.28):
                box(label + " | broken lintel", (facade_x, mid, z0 + 2.77),
                    (0.46, width, 0.56), M["concrete"], coll, root, True,
                    rotation=(RNG.uniform(-0.025, 0.025), 0, 0))
            if not doorway and RNG.random() < 0.72:
                shard(label + " | remaining window shard", facade_x, mid + RNG.uniform(-0.65, 0.65),
                      z0 + RNG.uniform(1.05, 1.65), side, coll,
                      RNG.uniform(0.35, 0.85), RNG.uniform(0.40, 1.05))
            if RNG.random() < 0.38:
                rod(label + " | exposed diagonal reinforcement",
                    (facade_x - side * 0.12, mid - width * 0.35, z0 + 0.82),
                    (facade_x - side * 0.12, mid + width * 0.25, z0 + 1.42),
                    0.024, M["rebar"], coll, root, 6)
            rear_breached = floor == stories - 1 and bay == damage_bay
            if not rear_breached:
                box(label + " | rear window breast", (outer_x, mid, z0 + 0.40),
                    (0.42, width, 0.80), M["concrete"], coll, root, True)
                box(label + " | rear broken lintel", (outer_x, mid, z0 + 2.77),
                    (0.44, width, 0.56), M["concrete"], coll, root, True,
                    rotation=(RNG.uniform(-0.035, 0.035), 0, 0))
            if not rear_breached and RNG.random() < 0.42:
                shard(label + " | rear glass shard", outer_x, mid, z0 + 1.35, -side, coll, 0.65, 0.75)
            if RNG.random() < 0.60:
                rod(label + " | rear empty window reinforcement",
                    (outer_x + side * 0.24, mid - 0.62, z0 + 0.88),
                    (outer_x + side * 0.24, mid + 0.48, z0 + 2.10),
                    0.025, M["rebar"], coll, root, 6)
    for bay in range(bays):
        y0, y1 = columns[bay], columns[bay + 1]
        z0 = height - 0.18
        z1 = height + RNG.uniform(-0.60, 0.80)
        z2 = height + RNG.uniform(-0.50, 0.65)
        xa, xb = facade_x - 0.24, facade_x + 0.24
        verts = [(xa,y0,z0),(xa,y1,z0),(xa,y1,z2),(xa,y0,z1),
                 (xb,y0,z0),(xb,y1,z0),(xb,y1,z2),(xb,y0,z1)]
        faces = [(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
        mesh_object(label + " | jagged roof silhouette", verts, faces, M["concrete"], coll, True, root)
    for i in range(9):
        y = RNG.uniform(yc - depth / 2, yc + depth / 2)
        z = height + RNG.uniform(-0.2, 0.35)
        rod(label + " | roof rebar", (facade_x, y, z - 0.4),
            (facade_x + RNG.uniform(-0.16, 0.16), y + RNG.uniform(-0.12, 0.12), z + RNG.uniform(0.35, 0.95)),
            0.022, M["rebar"], coll, root, 6)
    for i in range(4):
        z = RNG.uniform(1.0, max(1.2, height - 1.0))
        y = RNG.choice(columns) + RNG.uniform(-0.18, 0.18)
        rod(label + " | fractured conduit", (facade_x - side * 0.29, y, z),
            (facade_x - side * 0.29, y + RNG.uniform(-0.25, 0.25), z + RNG.uniform(0.4, 1.0)),
            0.035, M["rebar"], coll, root, 6)
    return root


for side in (-1, 1):
    for yc, stories, label in [(-18.1, 3, "South"), (0.0, 4, "Central"), (18.1, 3, "North")]:
        ruined_building(side, yc, stories + (1 if side > 0 and yc == 0 else 0), f"{label} {'west' if side < 0 else 'east'} ruin")


def burned_car(name, loc, angle):
    root = empty(name, VEHICLES, loc, (0, 0, angle))
    box(name + " | burned chassis", (0, 0, 0.58), (1.85, 4.25, 0.60), M["metal"], VEHICLES, root, True)
    box(name + " | collapsed hood", (0, -1.48, 0.91), (1.78, 1.15, 0.15), M["metal"], VEHICLES, root, True,
        rotation=(0.08, 0.03, 0))
    box(name + " | trunk", (0, 1.56, 0.91), (1.75, 0.92, 0.18), M["metal"], VEHICLES, root, True)
    for x in (-0.82, 0.82):
        for y in (-0.86, 0.80):
            rod(name + " | exposed cabin pillar", (x, y, 0.86),
                (x * 0.80, y * 0.76, 1.74 + RNG.uniform(-0.12, 0.08)), 0.055, M["rebar"], VEHICLES, root, 6)
    box(name + " | crushed roof", (0.07, 0.03, 1.73), (1.42, 1.64, 0.12), M["metal"], VEHICLES, root, True,
        rotation=(0.10, -0.12, 0.03))
    rod(name + " | roof cross member", (-0.72, -0.70, 1.68), (0.72, 0.67, 1.58), 0.038, M["rebar"], VEHICLES, root, 6)
    for x in (-0.99, 0.99):
        for y in (-1.36, 1.36):
            cylinder(name + " | charred wheel", (x, y, 0.45), 0.40, 0.24, M["rubber"], VEHICLES, root, 12,
                     (0, math.pi / 2, 0))
            cylinder(name + " | bare wheel hub", (x * 1.13, y, 0.45), 0.18, 0.04, M["rebar"], VEHICLES, root, 10,
                     (0, math.pi / 2, 0))
    for x in (-0.55, 0.55):
        box(name + " | burnt seat", (x, 0.22, 1.01), (0.50, 0.55, 0.50), M["soot"], VEHICLES, root)
    box(name + " | warning reflector", (0, -2.15, 0.65), (0.65, 0.025, 0.09), M["orange"], VEHICLES, root)
    return root


burned_car("Burned hatchback", (-2.75, -14.2, 0), -0.18)
burned_car("Burned sedan", (2.85, 7.2, 0), 0.24)
burned_car("Burned wreck at north", (-2.95, 20.3, 0), -0.34)


def jersey_barrier(name, loc, angle):
    root = empty(name, COVER, loc, (0, 0, angle))
    profile = [(-0.43,0), (0.43,0), (0.31,0.38), (0.20,1.02), (-0.20,1.02), (-0.31,0.38)]
    verts = []
    for y in (-1.35, 1.35):
        verts.extend((x, y, z) for x, z in profile)
    faces = [tuple(reversed(range(6))), tuple(range(6, 12))]
    for i in range(6):
        j = (i + 1) % 6
        faces.append((i, j, j + 6, i + 6))
    mesh_object(name + " | sloped concrete", verts, faces, M["concrete"], COVER, True, root)
    for y in (-0.82, 0, 0.82):
        box(name + " | orange warning patch", (0, y, 0.79), (0.425, 0.38, 0.15), M["orange"], COVER, root)
    return root


jersey_barrier("South cover barrier", (2.5, -5.0, 0.08), 0.30)
jersey_barrier("Central cover barrier", (-2.2, 1.5, 0.08), -0.26)
jersey_barrier("North cover barrier", (2.3, 14.0, 0.08), 0.40)
jersey_barrier("Sidewalk broken barrier", (-5.8, -21.0, 0.22), math.pi / 2)


def sandbag_nest(name, loc, angle):
    root = empty(name, COVER, loc, (0, 0, angle))
    for row, count in [(0, 4), (1, 3)]:
        for i in range(count):
            x = (i - (count - 1) / 2) * 0.72
            ellipsoid(name + " | dusty bag", (x, 0, 0.25 + row * 0.33), (0.43, 0.28, 0.20),
                      M["sandbag"], COVER, root, 12, 6)
    for x in (-1.25, 1.25):
        ellipsoid(name + " | side bag", (x, 0.40, 0.25), (0.30, 0.48, 0.20), M["sandbag"], COVER, root, 12, 6)


sandbag_nest("South sandbag cover", (-5.4, -7.8, 0.20), 0.30)
sandbag_nest("North sandbag cover", (5.2, 21.5, 0.20), -0.22)


def rubble_chunk(name, loc, scale, mat= None):
    mat = mat or M["concrete"]
    verts = []
    for z in (-0.5, 0.5):
        for x, y in [(-0.5,-0.5),(0.5,-0.5),(0.5,0.5),(-0.5,0.5)]:
            verts.append((x + RNG.uniform(-0.17, 0.17), y + RNG.uniform(-0.17, 0.17), z + RNG.uniform(-0.18, 0.18)))
    faces = [(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
    obj = mesh_object(name, verts, faces, mat, COVER, True)
    obj.location = loc
    obj.scale = scale
    obj.rotation_euler = (RNG.uniform(-0.5,0.5), RNG.uniform(-0.5,0.5), RNG.uniform(0,math.tau))
    return obj


for i in range(175):
    side = RNG.choice((-1, 1))
    x = side * RNG.uniform(4.85, 7.45)
    y = RNG.uniform(-26.5, 26.5)
    size = RNG.uniform(0.16, 0.62)
    if i % 17 == 0:
        size = RNG.uniform(0.75, 1.15)
    rubble_chunk("Concrete rubble %03d" % i, (x, y, 0.22 + size * 0.28),
                 (size, size * RNG.uniform(0.55, 1.45), size * RNG.uniform(0.45, 0.95)),
                 M["metal"] if i % 13 == 0 else M["concrete"])
for cx, cy in [(-2.75,-14.2),(2.85,7.2),(-2.95,20.3),(0,-4.5)]:
    for i in range(7):
        x, y = cx + RNG.uniform(-1.5,1.5), cy + RNG.uniform(-2.0,2.0)
        size = RNG.uniform(0.12,0.38)
        rubble_chunk("Road-edge scattered debris", (x,y,0.10 + size * 0.25), (size,size*0.8,size*0.6),
                     M["rebar"] if i % 4 == 0 else M["concrete"])
for i in range(12):
    side = RNG.choice((-1,1))
    box("Fallen masonry slab", (side * RNG.uniform(5.0,7.0), RNG.uniform(-25,25), RNG.uniform(0.20,0.50)),
        (RNG.uniform(0.6,1.5), RNG.uniform(0.5,1.4), RNG.uniform(0.10,0.22)), M["concrete"], COVER,
        uv=True, rotation=(RNG.uniform(-0.35,0.35),RNG.uniform(-0.35,0.35),RNG.uniform(0,math.tau)))


def flame(name, loc, height, radius, mat):
    segments = 7
    verts = []
    ring_data = [(0.0,1.0),(0.28,0.83),(0.60,0.48),(0.84,0.27)]
    for ring, (z, r) in enumerate(ring_data):
        for i in range(segments):
            a = math.tau * i / segments + ring * 0.29
            verts.append((math.cos(a) * radius * r + math.sin(ring * 1.7) * radius * 0.15,
                          math.sin(a) * radius * r, z * height))
    verts.append((radius * 0.28, 0, height))
    faces = [tuple(reversed(range(segments)))]
    for ring in range(3):
        for i in range(segments):
            j = (i + 1) % segments
            a = ring * segments + i
            b = ring * segments + j
            faces.append((a,b,b+segments,a+segments))
    for i in range(segments):
        faces.append((3 * segments + i, 3 * segments + (i + 1) % segments, len(verts) - 1))
    obj = mesh_object(name, verts, faces, mat, EFFECTS)
    obj.location = loc
    return obj


def point_light(name, loc, color, energy, radius):
    data = bpy.data.lights.new(name, "POINT")
    data.color = color
    data.energy = energy
    data.shadow_soft_size = radius
    obj = bpy.data.objects.new(name, data)
    STUDIO.objects.link(obj)
    obj.location = loc
    return obj


def fire_site(name, loc, scale=1.0):
    x,y,z = loc
    flame(name + " | red envelope", loc, 1.25 * scale, 0.43 * scale, M["fire_red"])
    flame(name + " | orange body", (x + 0.04,y - 0.22 * scale,z + 0.03), 0.96 * scale, 0.31 * scale, M["fire_orange"])
    flame(name + " | hot core", (x - 0.05,y - 0.37 * scale,z + 0.02), 0.62 * scale, 0.20 * scale, M["fire_yellow"])
    point_light(name + " | local orange bounce", (x,y,z + 0.85 * scale), (1.0,0.16,0.025), 85 * scale, 1.1 * scale)
    smoke_factor = 1.65 if name == "Upper window fire" else 1.0
    for i in range(7):
        z_card = z + (1.30 + i * 0.94) * scale * smoke_factor
        drift_x = i * 0.26 * scale * smoke_factor
        drift_y = i * 0.12 * scale
        size = (1.40 + i * 0.48) * scale * smoke_factor
        for cross in (0, math.pi / 2):
            verts = [(-size/2,0,-size*0.58),(size/2,0,-size*0.58),(size/2,0,size*0.58),(-size/2,0,size*0.58)]
            obj = mesh_object(name + " | smoke card", verts, [(0,1,2,3)], M["smoke"], EFFECTS)
            obj.location = (x + drift_x + RNG.uniform(-0.12,0.12), y + drift_y, z_card)
            obj.rotation_euler[2] = cross + RNG.uniform(-0.18,0.18)
            uv = obj.data.uv_layers.new(name="UVMap")
            for loop, co in zip(uv.data, [(0,0),(1,0),(1,1),(0,1)]):
                loop.uv = co


fire_site("Hatchback engine fire", (-2.95,-15.6,0.94), 0.95)
fire_site("Burning rubble at east sidewalk", (5.65,-2.0,0.35), 1.15)
fire_site("North wreck fire", (-3.05,20.0,1.00), 0.72)
fire_site("Upper window fire", (-7.55,15.8,3.85), 0.85)

for side, y, lean in [(-1,-10.0,0.12),(1,11.0,-0.16),(-1,24.0,0.0)]:
    x = side * 5.65
    top = (x + lean * 4, y, 3.6)
    rod("Leaning warning pole", (x,y,0.18), top, 0.065, M["rebar"], DETAILS, vertices=8)
    box("Orange warning beacon", (top[0],y,3.62), (0.30,0.30,0.22), M["lamp"], DETAILS)
    box("Beacon armored cap", (top[0],y,3.78), (0.42,0.40,0.09), M["metal"], DETAILS, uv=True)
    point_light("Warning beacon orange pool", (top[0],y,3.55), (1.0,0.18,0.025), 65, 0.65)

for x in (-3.8,3.8):
    rod("Far gateway frame", (x,24.8,0), (x,24.8,4.9), 0.10, M["metal"], DETAILS, vertices=8)
box("Far district warning sign", (0,24.8,4.45), (7.5,0.18,0.92), M["soot"], DETAILS)
box("Orange stripe on district sign", (0,24.69,4.80), (7.15,0.025,0.08), M["orange"], DETAILS)
text_mesh("District designation", "SECTOR 06  //  WAR ZONE", (0,24.68,4.39), 0.40, M["road_paint"], DETAILS)
for x in (-3.15,3.15):
    box("Sign warning lamp", (x,24.62,4.44), (0.17,0.10,0.17), M["lamp"], DETAILS)


def select_objects(objects):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    if objects:
        bpy.context.view_layer.objects.active = objects[0]


def mesh_objects(coll):
    return [obj for obj in coll.objects if obj.type == "MESH"]


def export_glb(path, objects):
    select_objects(objects)
    bpy.ops.export_scene.gltf(
        filepath=str(path), export_format="GLB", use_selection=True,
        export_apply=True, export_yup=True, export_materials="EXPORT",
        export_image_format="AUTO", export_cameras=False, export_lights=False,
        export_animations=False, export_extras=True,
    )


def evaluated_triangles(objects):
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


def inspect_glb(path):
    with path.open("rb") as handle:
        magic, version, length = struct.unpack("<4sII", handle.read(12))
        if magic != b"glTF" or version != 2:
            raise RuntimeError("Invalid GLB: " + str(path))
        chunk_length, chunk_type = struct.unpack("<II", handle.read(8))
        if chunk_type != 0x4E4F534A:
            raise RuntimeError("Missing GLB JSON chunk")
        data = json.loads(handle.read(chunk_length))
    triangles = 0
    for mesh in data.get("meshes", []):
        for primitive in mesh.get("primitives", []):
            if primitive.get("mode", 4) != 4:
                raise RuntimeError("Non-triangle primitive in " + str(path))
            if "indices" in primitive:
                triangles += data["accessors"][primitive["indices"]]["count"] // 3
            else:
                triangles += data["accessors"][primitive["attributes"]["POSITION"]]["count"] // 3
    images = data.get("images", [])
    if any("bufferView" not in image or "uri" in image for image in images):
        raise RuntimeError("External texture reference in " + str(path))
    return {
        "path": str(path), "bytes": path.stat().st_size,
        "mib": round(path.stat().st_size / (1024 * 1024), 3),
        "triangles": triangles, "mesh_count": len(data.get("meshes", [])),
        "material_count": len(data.get("materials", [])),
        "embedded_images": len(images), "all_images_embedded": True,
    }


def portal_material(name, color, strength):
    return principled(name, color, 0.26, 0.30, color, strength)


def portal_disk(name, mat, coll):
    verts = [(0,0.035,1.68)]
    segments = 48
    for i in range(segments):
        a = math.tau * i / segments
        verts.append((1.19 * math.cos(a),0.035,1.68 + 1.19 * math.sin(a)))
    faces = [(0,1+i,1+(i+1)%segments) for i in range(segments)]
    obj = mesh_object(name, verts, faces, mat, coll)
    return obj


def portal_ring(name, frame_mat, glow_mat, coll):
    major, minor = 48, 8
    verts = []
    for i in range(major):
        a = math.tau * i / major
        for j in range(minor):
            b = math.tau * j / minor
            radius = 1.34 + 0.14 * math.cos(b)
            verts.append((radius * math.cos(a), 0.14 * math.sin(b), 1.68 + radius * math.sin(a)))
    faces = []
    for i in range(major):
        for j in range(minor):
            faces.append((i*minor+j, ((i+1)%major)*minor+j,
                          ((i+1)%major)*minor+(j+1)%minor, i*minor+(j+1)%minor))
    obj = mesh_object(name, verts, faces, [frame_mat,glow_mat], coll)
    for poly in obj.data.polygons:
        poly.material_index = 1 if poly.index % minor in (0,1,4,5) else 0
        poly.use_smooth = True
    return obj


def create_portal(label, color, filename):
    coll = collection("TEMP | " + label)
    frame = principled(label + " | gunmetal frame", (0.045,0.060,0.075), 0.30, 0.78)
    glow = portal_material(label + " | luminous ring", color, 5.5)
    energy = portal_material(label + " | energy membrane", color, 1.7)
    bsdf = energy.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Alpha"].default_value = 0.24
    energy.surface_render_method = "DITHERED"
    white = portal_material(label + " | lettering", (0.82,0.93,1.0), 1.6)
    box(label + " | lower plinth", (0,0,0.11), (3.35,1.15,0.22), frame, coll)
    box(label + " | upper plinth", (0,0,0.27), (2.95,0.88,0.16), frame, coll)
    box(label + " | front luminous reveal", (0,-0.585,0.13), (2.88,0.025,0.055), glow, coll)
    for x in (-1.26,1.26):
        box(label + " | stabilizer", (x,0,0.44), (0.30,0.64,0.40), frame, coll)
        box(label + " | stabilizer light", (x,-0.335,0.46), (0.15,0.025,0.18), glow, coll)
    portal_ring(label + " | octagonal luminous torus", frame, glow, coll)
    portal_disk(label + " | translucent energy field", energy, coll)
    for i in range(8):
        a = math.tau * i / 8
        box(label + " | ring clamp", (1.34*math.cos(a),-0.01,1.68+1.34*math.sin(a)),
            (0.17,0.27,0.17), frame, coll, rotation=(0,-a,0))
    text_mesh(label + " | destination label", label, (0,-0.605,0.28), 0.18, white, coll)
    objects = list(coll.objects)
    triangles = evaluated_triangles(objects)
    if triangles > MAX_PORTAL_TRIANGLES:
        raise RuntimeError(f"{label} exceeds portal triangle budget: {triangles}")
    path = OUT / filename
    export_glb(path, objects)
    report = inspect_glb(path)
    if report["triangles"] > MAX_PORTAL_TRIANGLES or report["bytes"] > MAX_GLB_BYTES:
        raise RuntimeError("Portal export validation failed: " + str(report))
    for obj in objects:
        bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.collections.remove(coll)
    return report


portal_reports = [
    create_portal("PEACE", (0.025,0.32,1.0), "portal-blue.glb"),
    create_portal("WAR ZONE", (1.0,0.17,0.012), "portal-orange.glb"),
]

street_objects = [obj for coll in ASSET_COLLECTIONS for obj in coll.objects if obj.type == "MESH"]
source_triangles = evaluated_triangles(street_objects)
if source_triangles > MAX_STREET_TRIANGLES:
    raise RuntimeError(f"Street exceeds triangle budget before export: {source_triangles}")

scene["asset_title"] = "War contrast street | non-graphic ruined urban district"
scene["district_dimensions_m"] = "30 wide x 55 long; central asphalt route 9.2 wide"
scene["visual_design"] = "Cold shattered concrete, empty broken windows, burned vehicles, rubble, local flame and alpha-card smoke, orange warning lights"
scene["content_limits"] = "No blood, bodies, gore, living characters, weapons or animated destruction"
scene["render_design"] = "Standard Eevee preview; no GI bake, no Cycles, no volumetric simulation"
scene["gameplay_note"] = "Readable enterable street with broad central route and low side cover; GLB contains visual meshes, not engine navmesh or gameplay collision setup"
scene["source_triangle_count"] = source_triangles

world = bpy.data.worlds.new("Cool overcast war-zone sky")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.15,0.205,0.29,1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.42
scene.world = world


def area_light(name, loc, target, energy, color, size):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.color = color
    data.shape = "DISK"
    data.size = size
    obj = bpy.data.objects.new(name, data)
    STUDIO.objects.link(obj)
    obj.location = loc
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z","Y").to_euler()
    return obj


sun_data = bpy.data.lights.new("Cold late-afternoon sun", "SUN")
sun_data.energy = 1.75
sun_data.color = (0.66,0.77,1.0)
sun_data.angle = math.radians(12)
sun = bpy.data.objects.new("Cold late-afternoon sun", sun_data)
STUDIO.objects.link(sun)
sun.rotation_euler = (math.radians(28),math.radians(-24),math.radians(-32))
area_light("Large readable sky fill", (0,-8,20), (0,4,0), 2200, (0.53,0.68,1.0), 18)
area_light("Soft warm edge from fires", (-8,-4,10), (0,4,2), 1100, (1.0,0.34,0.12), 11)

camera_data = bpy.data.cameras.new("War district overview")
camera = bpy.data.objects.new("War district overview", camera_data)
STUDIO.objects.link(camera)
camera.location = (17.5,-42.0,34.0)
target = Vector((0,-1.5,1.0))
camera.rotation_euler = (target-camera.location).to_track_quat("-Z","Y").to_euler()
camera_data.lens = 30
camera_data.sensor_width = 36
camera_data.clip_end = 250
scene.camera = camera

scene.render.engine = "BLENDER_EEVEE"
scene.eevee.taa_render_samples = 48
scene.render.resolution_x = 960
scene.render.resolution_y = 540
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"
scene.render.film_transparent = False
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"
scene.view_settings.exposure = -0.5

compositor = bpy.data.node_groups.new("Standard preview | subtle emission glow", "CompositorNodeTree")
scene.compositing_node_group = compositor
compositor.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
render_layers = compositor.nodes.new("CompositorNodeRLayers")
glare = compositor.nodes.new("CompositorNodeGlare")
glare.inputs["Type"].default_value = "Fog Glow"
glare.inputs["Quality"].default_value = "Medium"
glare.inputs["Threshold"].default_value = 1.3
glare.inputs["Strength"].default_value = 0.32
glare.inputs["Size"].default_value = 0.35
output = compositor.nodes.new("NodeGroupOutput")
compositor.links.new(render_layers.outputs["Image"], glare.inputs["Image"])
compositor.links.new(glare.outputs["Image"], output.inputs["Image"])
render_layers.location = (-300,0)
glare.location = (-60,0)
output.location = (180,0)

for image in bpy.data.images:
    if image.source != "VIEWER" and image.has_data and not image.packed_file:
        image.pack()

war_glb = OUT / "war-zone.glb"
export_glb(war_glb, street_objects)
war_report = inspect_glb(war_glb)
if war_report["triangles"] > MAX_STREET_TRIANGLES:
    raise RuntimeError("Street GLB exceeds triangle budget: " + str(war_report))
if war_report["bytes"] > MAX_GLB_BYTES:
    raise RuntimeError("Street GLB exceeds size budget: " + str(war_report))
if war_report["embedded_images"] == 0:
    raise RuntimeError("Street GLB has no embedded PBR textures")

preview = OUT / "war-zone-preview.png"
scene.render.filepath = str(preview)
select_objects([])
bpy.ops.render.render(write_still=True)

street_preview = OUT / "war-zone-street-view.png"
overview_location = camera.location.copy()
overview_rotation = camera.rotation_euler.copy()
overview_lens = camera_data.lens
camera.location = (0.3,-24.5,2.05)
camera.rotation_euler = (Vector((0,6.0,3.0))-camera.location).to_track_quat("-Z","Y").to_euler()
camera_data.lens = 23
scene.render.filepath = str(street_preview)
bpy.ops.render.render(write_still=True)
camera.location = overview_location
camera.rotation_euler = overview_rotation
camera_data.lens = overview_lens
scene.render.filepath = str(preview)

portal_preview = OUT / "portals-preview.png"
portal_studio = collection("TEMP | Reimported portal validation")
for coll in ASSET_COLLECTIONS:
    coll.hide_render = True
for filename, x in [("portal-blue.glb",-2.05),("portal-orange.glb",2.05)]:
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(OUT / filename))
    imported = [obj for obj in bpy.data.objects if obj not in before]
    imported_set = set(imported)
    root = empty("Preview root | " + filename, portal_studio)
    for obj in imported:
        move_to(obj, portal_studio)
        if obj.parent not in imported_set:
            obj.parent = root
    root.location.x = x
box("Portal preview ground", (0,0,-0.13), (11,7,0.20), M["asphalt"], portal_studio, uv=True)
portal_fill = area_light("Portal preview softbox", (0,-5,7), (0,0,1.2), 1500, (0.78,0.86,1.0), 8)
move_to(portal_fill, portal_studio)
camera.location = (4.5,-10,4.8)
camera.rotation_euler = (Vector((0,0,1.45))-camera.location).to_track_quat("-Z","Y").to_euler()
camera_data.lens = 50
scene.render.filepath = str(portal_preview)
bpy.ops.render.render(write_still=True)
for obj in list(portal_studio.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
bpy.data.collections.remove(portal_studio)
for coll in ASSET_COLLECTIONS:
    coll.hide_render = False
camera.location = overview_location
camera.rotation_euler = overview_rotation
camera_data.lens = overview_lens
scene.render.filepath = str(preview)

blend_path = OUT / "war-zone.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
report = {
    "status": "PASS",
    "generator": str(Path(__file__).resolve()),
    "blender_version": bpy.app.version_string,
    "district_m": {"width":30.0,"length":55.0,"central_route_width":9.2},
    "street": war_report,
    "source_triangles_with_instances": source_triangles,
    "portals": portal_reports,
    "blend": {"path":str(blend_path),"bytes":blend_path.stat().st_size,"mib":round(blend_path.stat().st_size/(1024*1024),3)},
    "preview": {"path":str(preview),"width":960,"height":540,"bytes":preview.stat().st_size},
    "street_view_preview": {"path":str(street_preview),"width":960,"height":540,"bytes":street_preview.stat().st_size},
    "portal_preview": {"path":str(portal_preview),"width":960,"height":540,"bytes":portal_preview.stat().st_size},
    "budgets": {"street_triangles_max":MAX_STREET_TRIANGLES,"portal_triangles_max_each":MAX_PORTAL_TRIANGLES,"glb_bytes_max_each":MAX_GLB_BYTES},
    "packed_blend_images": [image.name for image in bpy.data.images if image.packed_file],
    "visual_features": {
        "ruined_buildings":6,"burned_vehicles":3,"jersey_barriers":4,
        "sandbag_nests":2,"fire_sites":4,"blood_or_bodies":False,
        "smoke":"Crossed alpha-textured mesh cards; no expensive volumetric simulation",
        "lighting":"Eevee preview lights are not exported to GLB; emissive fire, beacons and portal materials are exported",
    },
}
(OUT / "validation.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
print("WAR_ZONE_REPORT " + json.dumps(report,ensure_ascii=False))
