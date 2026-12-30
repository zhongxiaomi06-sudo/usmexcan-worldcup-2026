import bpy
import json
import math
import random
import struct
from pathlib import Path

import numpy as np
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "joker-street" / "wailing-wall"
OUT.mkdir(parents=True, exist_ok=True)
random.seed(602148)
rng = np.random.default_rng(602148)

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
for datablocks in (bpy.data.meshes, bpy.data.materials, bpy.data.images):
    for block in list(datablocks):
        if block.users == 0:
            datablocks.remove(block)

scene = bpy.context.scene
scene.unit_settings.system = "METRIC"
scene.unit_settings.scale_length = 1.0


def collection(name):
    coll = bpy.data.collections.new(name)
    scene.collection.children.link(coll)
    return coll


wall_coll = collection("01 • Western Wall — solid masonry")
plaza_coll = collection("02 • Limestone plaza")
chair_coll = collection("03 • White plastic chairs")
people_coll = collection("04 • Praying figures")
umbrella_coll = collection("05 • White parasols")
detail_coll = collection("06 • Paper notes and plants")
studio_coll = collection("Studio — not exported")


def move_to(obj, coll):
    for old in list(obj.users_collection):
        old.objects.unlink(obj)
    coll.objects.link(obj)
    return obj


def value_noise(size, cells):
    grid = rng.random((cells, cells), dtype=np.float32)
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


def packed_image(name, rgb, noncolor=False):
    size = rgb.shape[0]
    if rgb.ndim == 2:
        rgb = np.repeat(rgb[:, :, None], 3, axis=2)
    rgba = np.ones((size, size, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(rgb, 0, 1)
    image = bpy.data.images.new(name, width=size, height=size, alpha=False)
    image.colorspace_settings.name = "Non-Color" if noncolor else "sRGB"
    image.pixels.foreach_set(rgba.ravel())
    image.update()
    image.pack()
    return image


def make_stone_textures(size=1024):
    broad = value_noise(size, 5)
    medium = value_noise(size, 17)
    fine = value_noise(size, 61)
    grain = value_noise(size, 193)
    pores = value_noise(size, 113)
    height = 0.40 * broad + 0.29 * medium + 0.18 * fine + 0.13 * grain
    pits = np.clip((0.34 - pores) * 4.8, 0, 0.55)
    mineral = np.clip((grain - 0.72) * 1.7, 0, 0.22)
    tone = 0.80 + 0.25 * broad + 0.13 * medium + 0.09 * fine - pits * 0.32
    base = np.empty((size, size, 3), dtype=np.float32)
    base[:, :, 0] = 0.79 * tone + 0.035 * medium
    base[:, :, 1] = 0.725 * tone + 0.018 * fine
    base[:, :, 2] = 0.615 * tone + 0.012 * broad
    base -= mineral[:, :, None] * np.array([0.22, 0.20, 0.15], dtype=np.float32)
    base += (grain[:, :, None] - 0.5) * 0.045
    height = height - pits * 0.32
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 7.5
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 7.5
    normal = np.stack((-dx, -dy, np.ones_like(dx)), axis=2)
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)
    normal = normal * 0.5 + 0.5
    roughness = np.clip(0.73 + grain * 0.17 + fine * 0.07 + pits * 0.12, 0, 1)
    return (
        packed_image("Limestone_BaseColor_1K", base),
        packed_image("Limestone_Normal_1K", normal, True),
        packed_image("Limestone_Roughness_1K", roughness, True),
    )


stone_images = make_stone_textures()


def principled_material(name, color, roughness=0.7, metallic=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    return mat


def stone_material(name, tint):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    base = nodes.new("ShaderNodeTexImage")
    base.image = stone_images[0]
    base.label = "Packed limestone base color"
    base.location = (-620, 260)
    mix = nodes.new("ShaderNodeMixRGB")
    mix.blend_type = "MULTIPLY"
    mix.inputs[0].default_value = 1.0
    mix.inputs[2].default_value = (*tint, 1)
    mix.location = (-330, 260)
    links.new(base.outputs["Color"], mix.inputs[1])
    links.new(mix.outputs[0], bsdf.inputs["Base Color"])
    normal_tex = nodes.new("ShaderNodeTexImage")
    normal_tex.image = stone_images[1]
    normal_tex.location = (-620, -40)
    normal = nodes.new("ShaderNodeNormalMap")
    normal.inputs["Strength"].default_value = 0.65
    normal.location = (-310, -30)
    links.new(normal_tex.outputs["Color"], normal.inputs["Color"])
    links.new(normal.outputs["Normal"], bsdf.inputs["Normal"])
    rough = nodes.new("ShaderNodeTexImage")
    rough.image = stone_images[2]
    rough.location = (-610, -310)
    links.new(rough.outputs["Color"], bsdf.inputs["Roughness"])
    return mat


stone_mats = [
    stone_material("Limestone • warm ivory", (1.00, 1.00, 1.00)),
    stone_material("Limestone • pale honey", (1.035, 1.005, 0.955)),
    stone_material("Limestone • chalk", (1.075, 1.065, 1.035)),
    stone_material("Limestone • aged", (0.91, 0.925, 0.93)),
    stone_material("Limestone • cream", (0.975, 1.025, 1.045)),
]
mortar_mat = stone_material("Recessed sandy lime mortar", (0.48, 0.47, 0.43))
paver_mats = [
    stone_material("Plaza • light limestone", (1.13, 1.14, 1.13)),
    stone_material("Plaza • pale limestone", (1.20, 1.19, 1.15)),
    stone_material("Plaza • worn limestone", (1.055, 1.075, 1.09)),
]
plastic_mat = principled_material("White molded plastic", (0.88, 0.89, 0.86), 0.34)
umbrella_mats = [
    principled_material("Parasol • white canvas", (0.92, 0.91, 0.855), 0.86),
    principled_material("Parasol • alternate canvas panel", (0.82, 0.825, 0.79), 0.88),
]
metal_mat = principled_material("Warm white powder-coated metal", (0.74, 0.76, 0.73), 0.38, 0.18)
black_mat = principled_material("Black wool and hats", (0.012, 0.015, 0.019), 0.88)
trouser_mat = principled_material("Charcoal trousers", (0.025, 0.029, 0.035), 0.92)
shirt_mat = principled_material("White cotton shirt", (0.83, 0.835, 0.80), 0.91)
skin_mat = principled_material("Skin", (0.48, 0.30, 0.19), 0.72)
skin_light_mat = principled_material("Light skin", (0.65, 0.43, 0.29), 0.72)
paper_mats = [
    principled_material("Folded notes • ivory", (0.94, 0.925, 0.85), 0.95),
    principled_material("Folded notes • white", (0.98, 0.98, 0.94), 0.95),
]
leaf_mats = [
    principled_material("Wall plants • olive", (0.085, 0.13, 0.035), 0.91),
    principled_material("Wall plants • sage", (0.15, 0.205, 0.07), 0.91),
    principled_material("Wall plants • dry stems", (0.19, 0.16, 0.07), 0.95),
]
book_mat = principled_material("Prayer book covers", (0.07, 0.025, 0.018), 0.8)


def mesh_object(name, verts, faces, materials, coll, mat_ids=None, smooth=None):
    mesh = bpy.data.meshes.new(name + " mesh")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    coll.objects.link(obj)
    for mat in materials:
        mesh.materials.append(mat)
    for i, poly in enumerate(mesh.polygons):
        if mat_ids is not None:
            poly.material_index = mat_ids[i]
        poly.use_smooth = bool(smooth[i]) if smooth is not None else False
    return obj


def project_uv(obj, scale=0.65, offset=None):
    mesh = obj.data
    uv = mesh.uv_layers.new(name="UVMap")
    offset = offset or (random.random() * 4, random.random() * 4)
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


def box(name, location, dimensions, mat, coll, uv_scale=None):
    x, y, z = (d * 0.5 for d in dimensions)
    verts = [(-x,-y,-z),(x,-y,-z),(x,y,-z),(-x,y,-z),
             (-x,-y,z),(x,-y,z),(x,y,z),(-x,y,z)]
    faces = [(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
    obj = mesh_object(name, verts, faces, [mat], coll)
    obj.location = location
    if uv_scale is not None:
        project_uv(obj, uv_scale)
    return obj


def stone_block(name, location, dimensions, mat):
    w, d, h = dimensions
    bevel = min(random.uniform(0.022, 0.052), h * 0.10, w * 0.06)
    front = []
    outer = []
    for sx, sz in [(-1,-1),(1,-1),(1,1),(-1,1)]:
        front.append((sx * (w/2-bevel), -d/2 + random.uniform(-0.006, 0.006),
                      sz * (h/2-bevel)))
        outer.append((sx * w/2 + random.uniform(-0.009, 0.009), -d/2 + bevel,
                      sz * h/2 + random.uniform(-0.008, 0.008)))
    back = [(sx*w/2, d/2, sz*h/2) for sx, sz in [(-1,-1),(1,-1),(1,1),(-1,1)]]
    verts = front + outer + back
    faces = [(0,1,2,3)]
    for i in range(4):
        j = (i + 1) % 4
        faces.append((i, 4+i, 4+j, j))
        faces.append((4+i, 8+i, 8+j, 4+j))
    faces.append((8,11,10,9))
    obj = mesh_object(name, verts, faces, [mat], wall_coll)
    obj.location = location
    project_uv(obj, random.uniform(0.54, 0.72))
    return obj


core = box("Solid recessed mortar core — 1.02 m thick", (0, 0.57, 3.53),
           (23.97, 1.02, 7.0), mortar_mat, wall_coll, 0.7)

course_records = []
z = 0.06
lower_courses = [0.83, 0.80, 0.78, 0.75, 0.72, 0.70]
upper_courses = [0.36, 0.35, 0.33, 0.31, 0.30, 0.28, 0.26, 0.23]
for row, height in enumerate(lower_courses + upper_courses):
    gap = 0.028 if row < 6 else 0.020
    x = -12.0
    boundaries = [-12.0]
    index = 0
    while x < 11.999:
        if row < 6:
            width = random.uniform(1.55, 2.65) if row < 2 else random.uniform(1.25, 2.25)
        else:
            width = random.uniform(0.48, 1.02)
        width = min(width, 12.0 - x)
        if width < 0.08:
            break
        depth = random.uniform(1.02, 1.15)
        front_y = random.uniform(-0.020, 0.018)
        obj = stone_block(
            f"Course {row+1:02d} • ashlar {index+1:02d}",
            (x + width/2, front_y + depth/2, z + height/2),
            (max(0.05, width-gap), depth, height-gap),
            random.choices(stone_mats, [38, 21, 15, 12, 14])[0],
        )
        x += width
        boundaries.append(x)
        index += 1
    course_records.append((z, z + height, boundaries))
    z += height


box("Plaza foundation", (0, -6.65, -0.12), (26.4, 13.7, 0.25), mortar_mat, plaza_coll, 0.65)
cols, rows = 20, 14
tile_w, tile_d = 26.0 / cols, 13.3 / rows
for row in range(rows):
    for col in range(cols):
        x = -13 + (col + 0.5) * tile_w
        y = -13.3 + (row + 0.5) * tile_d
        top = random.uniform(0.035, 0.055)
        obj = box(f"Plaza paver {row+1:02d}-{col+1:02d}", (x, y, top-0.065),
                  (tile_w-0.018, tile_d-0.018, 0.13),
                  random.choices(paver_mats, [56, 24, 20])[0], plaza_coll)
        project_uv(obj, 0.43)


class MeshBuilder:
    def __init__(self):
        self.verts = []
        self.faces = []
        self.mat_ids = []
        self.smooth = []

    def add(self, verts, faces, mat=0, smooth=False):
        start = len(self.verts)
        self.verts.extend([tuple(v) for v in verts])
        self.faces.extend([tuple(start + i for i in face) for face in faces])
        self.mat_ids.extend([mat] * len(faces))
        self.smooth.extend([smooth] * len(faces))

    def box(self, center, dimensions, mat=0, rotation=None):
        x, y, z = (d * 0.5 for d in dimensions)
        verts = [Vector(v) for v in [(-x,-y,-z),(x,-y,-z),(x,y,-z),(-x,y,-z),
                                    (-x,-y,z),(x,-y,z),(x,y,z),(-x,y,z)]]
        if rotation is not None:
            verts = [rotation @ v for v in verts]
        verts = [v + Vector(center) for v in verts]
        self.add(verts, [(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)], mat)

    def cylinder(self, p1, p2, r1, r2=None, sides=8, mat=0, smooth=True):
        p1, p2 = Vector(p1), Vector(p2)
        axis = (p2 - p1).normalized()
        ref = Vector((0, 0, 1)) if abs(axis.z) < 0.9 else Vector((0, 1, 0))
        u = axis.cross(ref).normalized()
        v = axis.cross(u).normalized()
        r2 = r1 if r2 is None else r2
        verts = []
        for p, r in [(p1, r1), (p2, r2)]:
            for i in range(sides):
                a = 2 * math.pi * i / sides
                verts.append(p + r * (math.cos(a) * u + math.sin(a) * v))
        faces = [tuple(reversed(range(sides))), tuple(range(sides, sides*2))]
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((i, j, sides+j, sides+i))
        self.add(verts, faces, mat, smooth)

    def sphere(self, center, scale, segments=12, rings=8, mat=0):
        center = Vector(center)
        verts = [center + Vector((0, 0, scale[2]))]
        for j in range(1, rings):
            phi = math.pi * j / rings
            for i in range(segments):
                theta = 2 * math.pi * i / segments
                verts.append(center + Vector((scale[0]*math.sin(phi)*math.cos(theta),
                                               scale[1]*math.sin(phi)*math.sin(theta),
                                               scale[2]*math.cos(phi))))
        bottom = len(verts)
        verts.append(center - Vector((0, 0, scale[2])))
        faces = []
        for i in range(segments):
            faces.append((0, 1+i, 1+(i+1)%segments))
        for j in range(rings-2):
            a = 1 + j * segments
            b = a + segments
            for i in range(segments):
                k = (i + 1) % segments
                faces.append((a+i, b+i, b+k, a+k))
        last = 1 + (rings-2) * segments
        for i in range(segments):
            faces.append((last+i, bottom, last+(i+1)%segments))
        self.add(verts, faces, mat, True)

    def torso(self, z0, z1, rx0, rx1, ry0, ry1, y0, y1, mat=0, sides=10):
        verts = []
        for z, rx, ry, y in [(z0,rx0,ry0,y0),(z1,rx1,ry1,y1)]:
            for i in range(sides):
                a = 2 * math.pi * i / sides
                verts.append((rx*math.cos(a), y+ry*math.sin(a), z))
        faces = [tuple(reversed(range(sides))), tuple(range(sides,2*sides))]
        for i in range(sides):
            j = (i+1)%sides
            faces.append((i,j,sides+j,sides+i))
        self.add(verts, faces, mat, True)

    def object(self, name, materials, coll):
        return mesh_object(name, self.verts, self.faces, materials, coll, self.mat_ids, self.smooth)


def build_chair_mesh():
    b = MeshBuilder()
    b.box((0, 0, 0.47), (0.50, 0.47, 0.055))
    for side in [-1, 1]:
        b.cylinder((side*0.205, -0.17, 0.46), (side*0.26, -0.23, 0.045), 0.026, 0.021, 8)
        b.cylinder((side*0.205, 0.17, 0.46), (side*0.255, 0.25, 0.045), 0.026, 0.021, 8)
        b.cylinder((side*0.27, -0.17, 0.69), (side*0.25, 0.23, 0.72), 0.026, 0.026, 8)
        b.cylinder((side*0.24, -0.10, 0.48), (side*0.27, -0.10, 0.69), 0.020, 0.020, 6)
    segments = 20
    outer, inner = [], []
    for i in range(segments):
        a = 2*math.pi*i/segments
        c, s = math.cos(a), math.sin(a)
        x = 0.265*math.copysign(abs(c)**0.58, c)
        z = 0.78 + 0.30*math.copysign(abs(s)**0.58, s)
        outer.append((x, 0.22+(z-0.47)*0.20, z))
        x = 0.192*math.copysign(abs(c)**0.58, c)
        z = 0.78 + 0.218*math.copysign(abs(s)**0.58, s)
        inner.append((x, 0.22+(z-0.47)*0.20, z))
    verts = []
    for dy, contour in [(-0.023,outer),(-0.023,inner),(0.023,outer),(0.023,inner)]:
        verts.extend([(x,y+dy,z) for x,y,z in contour])
    faces = []
    for i in range(segments):
        j = (i+1)%segments
        faces.extend([(i,j,segments+j,segments+i),
                      (2*segments+i,3*segments+i,3*segments+j,2*segments+j),
                      (i,2*segments+i,2*segments+j,j),
                      (segments+i,segments+j,3*segments+j,3*segments+i)])
    b.add(verts, faces)
    tilt = Matrix.Rotation(-math.atan(0.20), 3, "X")
    for x in [-0.12, -0.04, 0.04, 0.12]:
        b.box((x, 0.275, 0.775), (0.031, 0.035, 0.37), rotation=tilt)
    obj = b.object("White plastic chair 01", [plastic_mat], chair_coll)
    return obj


chair_positions = [
    (-8.5,-4.4,0.10),(-6.4,-5.3,-0.25),(-4.7,-3.8,0.18),
    (-2.8,-5.8,2.95),(-0.7,-4.4,3.25),(1.3,-6.1,3.05),
    (4.3,-4.6,-0.12),(6.1,-5.4,0.20),(8.2,-3.9,-0.28),
    (-9.2,-1.75,0.05),(-3.1,-1.85,-0.12),(3.5,-1.75,0.14),
    (8.7,-1.65,-0.12),(0.3,-8.5,3.12),
]
chair_template = build_chair_mesh()
for i, (x,y,angle) in enumerate(chair_positions):
    obj = chair_template if i == 0 else bpy.data.objects.new(f"White plastic chair {i+1:02d}", chair_template.data)
    if i > 0:
        chair_coll.objects.link(obj)
    obj.location = (x,y,0.055)
    obj.rotation_euler.z = angle


def build_person(index, x, y, angle, jacket, hat, scale):
    b = MeshBuilder()
    mats = [black_mat, trouser_mat, shirt_mat, skin_light_mat if index%2 else skin_mat, book_mat, paper_mats[0]]
    for side in [-1,1]:
        b.cylinder((side*0.105,0,0.90),(side*0.12,-0.015,0.14),0.085,0.058,8,1)
        b.box((side*0.12,0.045,0.085),(0.15,0.29,0.105),0)
    bow = 0.11 if index%3 else 0.20
    b.torso(0.83,1.34,0.18,0.235,0.125,0.145,0,bow,0 if jacket else 2)
    if jacket:
        b.box((0,bow+0.137,1.25),(0.095,0.018,0.17),2)
    b.cylinder((0,bow,1.31),(0,bow+0.02,1.43),0.064,0.064,10,3)
    b.sphere((0,bow+0.025,1.535),(0.115,0.107,0.145),12,8,3)
    b.sphere((0,bow+0.125,1.535),(0.032,0.048,0.036),8,6,3)
    if hat:
        b.cylinder((0,bow+0.025,1.665),(0,bow+0.025,1.69),0.205,0.205,20,0)
        b.cylinder((0,bow+0.025,1.69),(0,bow+0.025,1.82),0.116,0.108,16,0)
    else:
        b.sphere((0,bow+0.018,1.664),(0.105,0.098,0.028),12,6,0)
    for side in [-1,1]:
        shoulder = (side*0.215,bow,1.27)
        elbow = (side*0.255,bow+0.16,1.075)
        hand = (side*0.13,bow+0.31,1.20 if index%2 else 1.29)
        sleeve_mat = 0 if jacket else 2
        b.cylinder(shoulder,elbow,0.073,0.061,8,sleeve_mat)
        b.cylinder(elbow,hand,0.057,0.039,8,sleeve_mat)
        b.sphere(hand,(0.044,0.048,0.060),8,6,3)
    if index%2:
        b.box((0,bow+0.34,1.17),(0.26,0.075,0.19),4,Matrix.Rotation(math.radians(12),3,"X"))
        b.box((0,bow+0.382,1.18),(0.225,0.012,0.16),5,Matrix.Rotation(math.radians(12),3,"X"))
    obj = b.object(f"Praying figure {index:02d}" + (" • black hat" if hat else " • kippah"), mats, people_coll)
    obj.location = (x,y,0.055)
    obj.rotation_euler.z = angle
    obj.scale = (scale,scale,scale)
    return obj


for args in [
    (1,-7.0,-0.72,-0.03,True,True,1.03),
    (2,-4.6,-0.83,0.08,False,False,0.96),
    (3,-1.6,-0.70,-0.05,True,False,1.05),
    (4,1.2,-0.90,0.04,False,False,0.93),
    (5,4.4,-0.74,-0.06,True,True,1.00),
    (6,7.2,-0.85,0.07,True,False,0.98),
]:
    build_person(*args)


def build_umbrella(index, x, y, radius=2.05):
    b = MeshBuilder()
    mats = [umbrella_mats[0], umbrella_mats[1], metal_mat]
    b.cylinder((0,0,0.06),(0,0,3.22),0.027,0.022,12,2)
    b.cylinder((0,0,0.055),(0,0,0.15),0.28,0.25,20,2)
    segments = 24
    verts = [(0,0,3.29)]
    for r,z in [(0.38,3.22),(1.15,3.04),(radius,2.76)]:
        for i in range(segments):
            a = 2*math.pi*i/segments
            zz = z - (0.055 if r == radius and i%2 else 0)
            verts.append((r*math.cos(a),r*math.sin(a),zz))
    faces, ids = [], []
    for i in range(segments):
        faces.append((0,1+i,1+(i+1)%segments))
        ids.append((i//3)%2)
    for ring in range(2):
        a = 1 + ring*segments
        c = a + segments
        for i in range(segments):
            j = (i+1)%segments
            faces.append((a+i,c+i,c+j,a+j))
            ids.append((i//3)%2)
    b.add(verts,faces)
    b.mat_ids[-len(ids):] = ids
    for i in range(8):
        a = 2*math.pi*i/8
        b.cylinder((0,0,3.22),(radius*math.cos(a),radius*math.sin(a),2.73),0.010,0.008,6,2)
    obj = b.object(f"White canvas parasol {index:02d}",mats,umbrella_coll)
    obj.location = (x,y,0.055)
    return obj


build_umbrella(1,-6.5,-4.5,2.05)
build_umbrella(2,6.2,-4.6,2.10)


notes = MeshBuilder()
for i in range(155):
    row = random.choices(course_records[:10], [12,12,11,10,9,8,6,4,3,2])[0]
    z0,z1,bounds = row
    if random.random() < 0.72:
        x = random.uniform(-11.7,11.7)
        z = z0 + random.uniform(-0.010,0.014)
    else:
        x = random.choice(bounds[1:-1]) + random.uniform(-0.012,0.012)
        z = random.uniform(z0+0.05,z1-0.05)
    w = random.uniform(0.022,0.060)
    h = random.uniform(0.035,0.090)
    y = random.uniform(-0.067,-0.032)
    angle = random.uniform(-0.45,0.45)
    rot = Matrix.Rotation(angle,3,"Y")
    verts = [(-w/2,0,-h/2),(w/2,0,-h/2),(w/2,-0.012,h/2),(-w/2,0.005,h/2),(0,-0.018,0)]
    verts = [rot @ Vector(v) + Vector((x,y,z)) for v in verts]
    notes.add(verts,[(0,1,4),(1,2,4),(2,3,4),(3,0,4)],i%2)
notes.object("155 folded paper prayers in mortar joints",paper_mats,detail_coll)


plants = MeshBuilder()
plant_sites = [(-10.3,1.65),(-8.7,3.95),(-6.2,2.62),(-4.0,4.61),(-2.8,1.56),
               (-0.5,3.72),(1.5,5.23),(3.0,2.61),(5.4,4.58),(7.6,1.57),
               (9.8,3.73),(10.9,5.25),(-11.2,5.24),(6.9,6.02)]
for site_index,(x,z) in enumerate(plant_sites):
    origin = Vector((x,-0.045,z))
    for stem in range(random.randint(5,9)):
        angle = random.uniform(0,2*math.pi)
        length = random.uniform(0.13,0.35)
        tip = origin + Vector((math.cos(angle)*length,random.uniform(-0.14,-0.045),math.sin(angle)*length))
        plants.cylinder(origin,tip,0.006,0.003,5,2)
        axis = (tip-origin).normalized()
        side = axis.cross(Vector((0,-1,0))).normalized()
        width = random.uniform(0.025,0.055)
        mid = origin.lerp(tip,0.62)
        leaf_tip = tip + Vector((random.uniform(-0.04,0.04),-0.035,random.uniform(-0.02,0.05)))
        verts = [origin.lerp(tip,0.30),mid+side*width,leaf_tip,mid-side*width,mid+Vector((0,-0.025,0))]
        plants.add(verts,[(0,1,4),(1,2,4),(2,3,4),(3,0,4)],site_index%2)
plants.object("Capillary plants rooted in wall joints",leaf_mats,detail_coll)


world = bpy.data.worlds.new("Soft daylight") if not bpy.data.worlds else bpy.data.worlds[0]
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.56,0.68,0.83,1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.38


def light(name, kind, location, energy, color, size=None):
    data = bpy.data.lights.new(name,kind)
    data.energy = energy
    data.color = color
    if size is not None:
        data.shape = "DISK"
        data.size = size
    obj = bpy.data.objects.new(name,data)
    studio_coll.objects.link(obj)
    obj.location = location
    return obj


sun = light("Late morning sun","SUN",(-8,-10,15),2.1,(1.0,0.90,0.73))
sun.rotation_euler = (math.radians(24),math.radians(-28),math.radians(-32))
sun.data.angle = math.radians(7)
fill = light("Large sky fill","AREA",(1,-8,13),1450,(0.74,0.84,1.0),12)
fill.rotation_euler = (Vector((0,0,2.5))-fill.location).to_track_quat("-Z","Y").to_euler()

camera_data = bpy.data.cameras.new("Western Wall preview camera")
camera = bpy.data.objects.new("Western Wall preview camera",camera_data)
studio_coll.objects.link(camera)
camera.location = (21.5,-30.5,15.0)
target = Vector((0,-2.7,2.65))
camera.rotation_euler = (target-camera.location).to_track_quat("-Z","Y").to_euler()
camera_data.lens = 43
camera_data.sensor_width = 36
scene.camera = camera

scene.render.engine = "CYCLES"
scene.cycles.samples = 64
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 8
scene.cycles.diffuse_bounces = 4
scene.cycles.glossy_bounces = 4
scene.render.resolution_x = 960
scene.render.resolution_y = 540
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"
scene.render.film_transparent = False
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.render.filepath = str(OUT / "wailing_wall_preview.png")

bpy.ops.object.select_all(action="DESELECT")
asset_objects = []
for coll in [wall_coll,plaza_coll,chair_coll,people_coll,umbrella_coll,detail_coll]:
    for obj in coll.objects:
        if obj.type == "MESH":
            obj.select_set(True)
            asset_objects.append(obj)

triangle_count = 0
vertex_instances = 0
for obj in asset_objects:
    obj.data.calc_loop_triangles()
    triangle_count += len(obj.data.loop_triangles)
    vertex_instances += len(obj.data.vertices)

scene["asset_title"] = "Western Wall / Kotel — limestone prayer plaza"
scene["reference_images"] = "frame-60.jpg; frame-56.jpg; frame-48.jpg"
scene["wall_dimensions_m"] = "24 wide × 7 high × approximately 1.1 thick"
scene["triangle_count_with_instances"] = triangle_count
scene["textures"] = "Procedural limestone BaseColor, tangent Normal and Roughness; packed in blend and embedded in GLB"

for image in bpy.data.images:
    if image.source != "VIEWER" and image.has_data and not image.packed_file:
        image.pack()

blend_path = OUT / "wailing_wall.blend"
glb_path = OUT / "wailing_wall.glb"
bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
bpy.ops.export_scene.gltf(
    filepath=str(glb_path),
    export_format="GLB",
    use_selection=True,
    export_apply=True,
    export_yup=True,
    export_materials="EXPORT",
    export_image_format="AUTO",
    export_cameras=False,
    export_lights=False,
    export_animations=False,
    export_extras=True,
)

bpy.context.view_layer.objects.active = camera
camera.select_set(True)
bpy.ops.render.render(write_still=True)

report = {
    "blend": str(blend_path),
    "glb": str(glb_path),
    "preview": str(OUT / "wailing_wall_preview.png"),
    "triangles_with_object_instances": triangle_count,
    "vertex_instances": vertex_instances,
    "mesh_objects": len(asset_objects),
    "unique_meshes": len({obj.data.as_pointer() for obj in asset_objects}),
    "wall_meters": {"width":24.0,"height":7.0,"approximate_thickness":1.1},
    "plaza_meters": {"width":26.4,"depth":13.7},
    "chairs": len(chair_positions),
    "praying_figures": 6,
    "parasols": 2,
    "paper_notes": 155,
    "plant_clusters": len(plant_sites),
    "packed_source_images": [image.name for image in bpy.data.images if image.packed_file],
}
(OUT / "validation.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
print("WAILING_WALL_REPORT " + json.dumps(report,ensure_ascii=False))
