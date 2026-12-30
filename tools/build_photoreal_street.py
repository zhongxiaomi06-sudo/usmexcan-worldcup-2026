import bpy
import json
import math
import random
import struct
from pathlib import Path

import numpy as np
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "joker-street" / "photoreal" / "street"
TEX = OUT / "textures"
OUT.mkdir(parents=True, exist_ok=True)
TEX.mkdir(parents=True, exist_ok=True)
random.seed(20261117)
rng = np.random.default_rng(20261117)

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
for datablocks in (bpy.data.meshes, bpy.data.materials, bpy.data.cameras, bpy.data.lights):
    for block in list(datablocks):
        if block.users == 0:
            datablocks.remove(block)

scene = bpy.context.scene
scene.unit_settings.system = "METRIC"
scene.unit_settings.scale_length = 1.0
scene.render.engine = "CYCLES"
scene.cycles.samples = 48
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 7
scene.cycles.diffuse_bounces = 4
scene.cycles.glossy_bounces = 4
scene.render.resolution_x = 1100
scene.render.resolution_y = 620
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.film_transparent = False
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.view_settings.exposure = 0.45


def value_noise(size, cells):
    grid = rng.random((cells + 1, cells + 1), dtype=np.float32)
    coords = np.linspace(0, cells - 0.001, size, dtype=np.float32)
    lo = coords.astype(np.int32)
    t = coords - lo
    t = t * t * (3.0 - 2.0 * t)
    a = grid[lo[:, None], lo[None, :]]
    b = grid[lo[:, None], lo[None, :] + 1]
    c = grid[lo[:, None] + 1, lo[None, :]]
    d = grid[lo[:, None] + 1, lo[None, :] + 1]
    return ((a * (1 - t[None, :]) + b * t[None, :]) * (1 - t[:, None]) +
            (c * (1 - t[None, :]) + d * t[None, :]) * t[:, None])


def save_image(name, rgb, noncolor=False):
    height, width = rgb.shape[:2]
    rgba = np.ones((height, width, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(rgb, 0, 1)
    image = bpy.data.images.new(name, width=width, height=height, alpha=True)
    image.colorspace_settings.name = "Non-Color" if noncolor else "sRGB"
    image.pixels.foreach_set(rgba.ravel())
    image.filepath_raw = str(TEX / f"{name}.png")
    image.file_format = "PNG"
    image.save()
    image.pack()
    return {"name": name, "path": f"textures/{name}.png", "width": width, "height": height}


def normal_from_height(height, strength):
    dy, dx = np.gradient(height)
    normal = np.stack((-dx * strength, -dy * strength, np.ones_like(height)), axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    return normal * 0.5 + 0.5


texture_records = []
size = 1024
fine = value_noise(size, 180)
medium = value_noise(size, 32)
coarse = value_noise(size, 7)
aggregate = rng.random((size, size), dtype=np.float32)
height = 0.42 * fine + 0.30 * medium + 0.18 * coarse + 0.10 * aggregate
for _ in range(22):
    x = int(rng.integers(0, size))
    y = int(rng.integers(0, size))
    angle = rng.uniform(0, math.tau)
    for step in range(int(rng.integers(35, 150))):
        angle += rng.normal(0, 0.13)
        x = int(x + math.cos(angle) * 1.6)
        y = int(y + math.sin(angle) * 1.6)
        if not (1 <= x < size - 1 and 1 <= y < size - 1):
            break
        height[y, x] -= 0.20
        height[y, x - 1] -= 0.07
asphalt_value = 0.37 + 0.095 * (fine - 0.5) + 0.11 * (medium - 0.5) + 0.07 * (coarse - 0.5)
asphalt_value -= np.maximum(0, 0.30 - height) * 0.28
asphalt_rgb = np.stack((asphalt_value * 0.97, asphalt_value, asphalt_value * 1.015), axis=-1)
texture_records.append(save_image("asphalt_basecolor", asphalt_rgb))
texture_records.append(save_image("asphalt_roughness", np.repeat((0.77 + 0.18 * medium)[:, :, None], 3, axis=2), True))
texture_records.append(save_image("asphalt_normal", normal_from_height(height, 2.8), True))

size = 512
fine = value_noise(size, 90)
coarse = value_noise(size, 8)
stains = value_noise(size, 5)
concrete_height = fine * 0.65 + coarse * 0.35
concrete_value = 0.78 + 0.075 * (fine - 0.5) + 0.07 * (coarse - 0.5) - 0.06 * np.maximum(0, stains - 0.64)
concrete_rgb = np.stack((concrete_value * 0.985, concrete_value, concrete_value * 0.975), axis=-1)
texture_records.append(save_image("concrete_basecolor", concrete_rgb))
texture_records.append(save_image("concrete_roughness", np.repeat((0.72 + 0.19 * coarse)[:, :, None], 3, axis=2), True))
texture_records.append(save_image("concrete_normal", normal_from_height(concrete_height, 1.8), True))

materials = []
material_index = {}


def simple_material(name, color, roughness=0.6, metallic=0.0, emission=None):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.diffuse_color = (*color, 1)
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*color, 1)
        bsdf.inputs["Emission Strength"].default_value = emission
    material_index[name] = len(materials)
    materials.append(mat)
    return name


def pbr_material(name, prefix, roughness=0.8, metallic=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    base = nodes.new("ShaderNodeTexImage")
    base.image = bpy.data.images[f"{prefix}_basecolor"]
    base.label = "Locally generated base color"
    links.new(base.outputs["Color"], bsdf.inputs["Base Color"])
    rough = nodes.new("ShaderNodeTexImage")
    rough.image = bpy.data.images[f"{prefix}_roughness"]
    links.new(rough.outputs["Color"], bsdf.inputs["Roughness"])
    normal_tex = nodes.new("ShaderNodeTexImage")
    normal_tex.image = bpy.data.images[f"{prefix}_normal"]
    normal = nodes.new("ShaderNodeNormalMap")
    normal.inputs["Strength"].default_value = 0.65 if prefix == "asphalt" else 0.38
    links.new(normal_tex.outputs["Color"], normal.inputs["Color"])
    links.new(normal.outputs["Normal"], bsdf.inputs["Normal"])
    material_index[name] = len(materials)
    materials.append(mat)
    return name


ASPHALT = pbr_material("Asphalt | aggregate, cracks, roughness, normal", "asphalt")
CONCRETE = pbr_material("Concrete | weathered white cement", "concrete")
SIDEWALK = simple_material("Sidewalk | pale gray-green stone", (0.46, 0.49, 0.46), 0.88)
CURB = simple_material("Curb | worn light limestone", (0.65, 0.66, 0.60), 0.86)
WHITE = simple_material("Facade | off-white painted concrete", (0.79, 0.81, 0.78), 0.72)
FRAME = simple_material("Window frames | anodized aluminum", (0.58, 0.64, 0.63), 0.34, 0.65)
GLASS = simple_material("Glass | desaturated blue-green reflective", (0.16, 0.28, 0.30), 0.19, 0.52)
GLASS_LIGHT = simple_material("Glass | sky reflection variation", (0.29, 0.40, 0.40), 0.23, 0.42)
DARK = simple_material("Recess | charcoal shadow", (0.045, 0.065, 0.068), 0.74)
ROAD_WHITE = simple_material("Marking | worn warm white", (0.76, 0.77, 0.69), 0.91)
ROAD_YELLOW = simple_material("Marking | muted traffic yellow", (0.78, 0.57, 0.10), 0.88)
PATCH = simple_material("Asphalt | old repair patches", (0.13, 0.15, 0.15), 0.93)
STEEL = simple_material("Street steel | galvanized gray", (0.34, 0.39, 0.39), 0.4, 0.72)
BLACK = simple_material("Signal housing | near black", (0.025, 0.032, 0.029), 0.58)
RED = simple_material("Crane | faded safety red", (0.58, 0.055, 0.045), 0.55, 0.35)
YELLOW = simple_material("Crane | faded ochre yellow", (0.84, 0.55, 0.055), 0.56, 0.28)
BLUE = simple_material("Sign | deep traffic blue", (0.025, 0.20, 0.35), 0.48, 0.15)
SIGN_YELLOW = simple_material("Sign | construction yellow", (0.86, 0.63, 0.12), 0.67)
GREEN_OFF = simple_material("Signal | unlit green", (0.015, 0.10, 0.065), 0.3)
AMBER_OFF = simple_material("Signal | unlit amber", (0.30, 0.16, 0.015), 0.3)
RED_OFF = simple_material("Signal | unlit red", (0.26, 0.025, 0.02), 0.3)
GREEN_ON = simple_material("Signal | lit green", (0.08, 0.82, 0.43), 0.24, emission=3.0)
HOARDING = simple_material("Hoarding | weathered blue-gray", (0.19, 0.29, 0.31), 0.74, 0.15)
SOIL = simple_material("Planting soil", (0.12, 0.105, 0.07), 1.0)
GRASS = simple_material("Median | dusty grass", (0.20, 0.29, 0.12), 0.95)
TRUNK = simple_material("Palm | fibrous gray-brown trunk", (0.28, 0.25, 0.17), 0.96)
TRUNK_LIGHT = simple_material("Palm | trunk ring scars", (0.40, 0.37, 0.26), 0.94)
LEAF = simple_material("Palm | olive green leaf", (0.16, 0.28, 0.075), 0.78)
LEAF_LIGHT = simple_material("Palm | sunlit leaf", (0.28, 0.38, 0.10), 0.76)
DEAD_LEAF = simple_material("Palm | dry hanging fronds", (0.34, 0.25, 0.105), 0.94)
GROUND = simple_material("Surroundings | matte gray-green", (0.25, 0.29, 0.26), 0.95)


class MeshBuilder:
    def __init__(self):
        self.verts = []
        self.faces = []
        self.face_mats = []
        self.face_uvs = []
        self.smooth = []

    def add(self, verts, faces, mat, uvs=None, smooth=False):
        offset = len(self.verts)
        self.verts.extend([tuple(v) for v in verts])
        for face_id, face in enumerate(faces):
            self.faces.append(tuple(offset + i for i in face))
            self.face_mats.append(material_index[mat])
            if uvs is not None:
                self.face_uvs.append(uvs[face_id])
            else:
                coords = [verts[i] for i in face]
                normal = Vector(coords[1]) - Vector(coords[0])
                normal = normal.cross(Vector(coords[2]) - Vector(coords[0]))
                axis = max(range(3), key=lambda i: abs(normal[i]))
                axes = [i for i in range(3) if i != axis]
                self.face_uvs.append([(v[axes[0]] * 0.18, v[axes[1]] * 0.18) for v in coords])
            self.smooth.append(smooth)

    def box(self, center, dimensions, mat, rotation=None):
        c = Vector(center)
        dx, dy, dz = (d * 0.5 for d in dimensions)
        verts = [Vector(v) for v in [(-dx,-dy,-dz), (dx,-dy,-dz), (dx,dy,-dz), (-dx,dy,-dz),
                                    (-dx,-dy,dz), (dx,-dy,dz), (dx,dy,dz), (-dx,dy,dz)]]
        if rotation is not None:
            verts = [rotation @ v for v in verts]
        verts = [c + v for v in verts]
        faces = [(0,3,2,1), (4,5,6,7), (0,1,5,4), (1,2,6,5), (2,3,7,6), (3,0,4,7)]
        self.add(verts, faces, mat)

    def quad(self, verts, mat, uvs=None):
        self.add(verts, [(0,1,2,3)], mat, [uvs] if uvs else None)

    def cylinder(self, p1, p2, radius, mat, sides=10, radius2=None):
        p1, p2 = Vector(p1), Vector(p2)
        direction = p2 - p1
        if direction.length < 0.0001:
            return
        q = direction.to_track_quat("Z", "Y")
        radius2 = radius if radius2 is None else radius2
        verts = []
        for p, r in ((p1, radius), (p2, radius2)):
            for i in range(sides):
                a = math.tau * i / sides
                verts.append(p + q @ Vector((math.cos(a) * r, math.sin(a) * r, 0)))
        faces = []
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((i, j, sides+j, sides+i))
        faces.extend([tuple(reversed(range(sides))), tuple(range(sides, sides*2))])
        self.add(verts, faces, mat, smooth=True)

    def beam(self, p1, p2, width, mat, depth=None):
        p1, p2 = Vector(p1), Vector(p2)
        direction = p2 - p1
        if direction.length < 0.0001:
            return
        q = direction.to_track_quat("Z", "Y")
        self.box((p1+p2)*0.5, (width, depth or width, direction.length), mat, q)

    def prism(self, polygon, z0, z1, mat):
        n = len(polygon)
        verts = [(x,y,z0) for x,y in polygon] + [(x,y,z1) for x,y in polygon]
        faces = [tuple(reversed(range(n))), tuple(range(n, n*2))]
        faces += [(i, (i+1)%n, (i+1)%n+n, i+n) for i in range(n)]
        self.add(verts, faces, mat)

    def finish(self, name, collection, collision="static_trimesh"):
        mesh = bpy.data.meshes.new(name + "_mesh")
        mesh.from_pydata(self.verts, [], self.faces)
        mesh.update()
        for mat in materials:
            mesh.materials.append(mat)
        for i, poly in enumerate(mesh.polygons):
            poly.material_index = self.face_mats[i]
            poly.use_smooth = self.smooth[i]
        uv = mesh.uv_layers.new(name="UVMap")
        flat = []
        for face, face_uv in zip(self.faces, self.face_uvs):
            for local_index in range(len(face)):
                uv_pair = face_uv[local_index]
                flat.extend(uv_pair)
        uv.data.foreach_set("uv", flat)
        obj = bpy.data.objects.new(name, mesh)
        collection.objects.link(obj)
        obj["units"] = "meters"
        obj["up_axis_export"] = "Y-up"
        obj["collision_profile"] = collision
        obj["collision_mesh"] = "self"
        obj["static"] = True
        return obj


def collection(name):
    col = bpy.data.collections.new(name)
    scene.collection.children.link(col)
    return col


road_col = collection("01_road")
road = MeshBuilder()
road.box((0, 20, -0.16), (32, 110, 0.30), ASPHALT)
road.box((0, 35, -0.40), (190, 240, 0.20), GROUND)
for x in (-18.25, 18.25):
    road.box((x, 20, 0.015), (4.5, 110, 0.28), SIDEWALK)
    for y in range(-34, 76, 3):
        road.box((x, y, 0.165), (4.35, 0.025, 0.012), CURB)
for x in (-16.12, 16.12):
    road.box((x, 20, 0.12), (0.24, 110, 0.26), CURB)

island_poly = [(-1.55,-12), (1.55,-12), (1.85,-10.8), (1.85,12.8), (1.35,15), (-1.35,15), (-1.85,12.8), (-1.85,-10.8)]
road.prism(island_poly, 0.0, 0.20, CURB)
inner_island = [(-1.27,-11.4), (1.27,-11.4), (1.52,-10.5), (1.52,12.4), (1.12,14.3), (-1.12,14.3), (-1.52,12.4), (-1.52,-10.5)]
road.prism(inner_island, 0.20, 0.235, SOIL)
road.box((0, 5.0, 0.24), (2.65, 15.5, 0.04), GRASS)
for x in (-10.65, -5.35, 5.35, 10.65):
    for y in np.arange(-31, 73, 7.5):
        road.box((float(x), float(y), 0.006), (0.13, 3.7, 0.018), ROAD_WHITE)
for x in (-15.45, 15.45):
    road.box((x, 20, 0.008), (0.12, 108, 0.018), ROAD_YELLOW)
for x in (-13.4, -10.65, -7.95, -2.7, 2.7, 7.95, 10.65, 13.4):
    road.box((x, -16.0, 0.012), (1.65, 3.1, 0.02), ROAD_WHITE)
for x in (-8.0, 8.0):
    road.box((x, -25.5, 0.012), (0.24, 4.0, 0.02), ROAD_WHITE)
    road.quad([(x-0.95,-23.0,0.024), (x,-21.5,0.024), (x+0.95,-23.0,0.024), (x,-23.5,0.024)], ROAD_WHITE)
for x, y, sx, sy in [(-11,-5,3.5,8), (7,9,4,10), (-6,31,3,7), (12,-26,2,5), (-12,53,4,9)]:
    poly = [(x-sx*.5,y-sy*.45), (x+sx*.35,y-sy*.5), (x+sx*.5,y+sy*.28), (x+sx*.15,y+sy*.5), (x-sx*.45,y+sy*.35)]
    road.prism(poly, 0.001, 0.009, PATCH)
for x, y in [(-14,-5), (14,18), (-14,39), (14,58)]:
    road.cylinder((x,y,0.005), (x,y,0.025), 0.42, STEEL, 20)
    for a in np.arange(0, math.tau, math.tau/8):
        road.box((x+0.22*math.cos(a), y+0.22*math.sin(a), 0.03), (0.04,0.28,0.015), DARK, None)
for x in (-15.75, 15.75):
    for y in (-22, 2, 26, 50):
        road.box((x,y,0.025), (0.42,0.85,0.06), DARK)
        for dy in np.arange(-0.32, 0.4, 0.13):
            road.box((x,y+float(dy),0.06), (0.36,0.035,0.035), STEEL)
road_obj = road.finish("road", road_col, "static_trimesh_walkable")
road_obj["dimensions_m"] = "32 wide x 110 long"
road_obj["collision_notes"] = "Road and sidewalk meshes are walkable; curb and island remain in static trimesh."

highrise_col = collection("02_highrise")
b = MeshBuilder()
cx, cy, width, depth = -28.0, 112.0, 24.0, 16.0
front, back = cy-depth/2, cy+depth/2
left, right = cx-width/2, cx+width/2
floors, fh = 25, 3.0
height = floors * fh
b.box((cx,cy,height/2), (width,depth,height), WHITE)
for floor in range(floors+1):
    z = floor*fh + 0.14
    b.box((cx,front-0.11,z), (width+0.3,0.34,0.28), CONCRETE)
    b.box((cx,back+0.11,z), (width+0.3,0.34,0.28), CONCRETE)
    b.box((left-0.11,cy,z), (0.34,depth,0.28), CONCRETE)
    b.box((right+0.11,cy,z), (0.34,depth,0.28), CONCRETE)
for i in range(8):
    x = left + width*i/7
    b.box((x,front-0.13,height/2), (0.20,0.34,height), CONCRETE)
    b.box((x,back+0.13,height/2), (0.20,0.34,height), CONCRETE)
for i in range(6):
    y = front + depth*i/5
    b.box((left-0.13,y,height/2), (0.34,0.20,height), CONCRETE)
    b.box((right+0.13,y,height/2), (0.34,0.20,height), CONCRETE)
for floor in range(floors):
    z0 = floor*fh + 0.42
    z1 = (floor+1)*fh - 0.32
    for i in range(7):
        x0 = left + width*i/7 + 0.25
        x1 = left + width*(i+1)/7 - 0.25
        for y, reverse in ((front-0.035, False), (back+0.035, True)):
            b.quad([(x0,y,z0),(x1,y,z0),(x1,y,z1),(x0,y,z1)], DARK)
            inset = 0.13
            gm = GLASS_LIGHT if (floor+i)%5 == 0 else GLASS
            b.quad([(x0+inset,y-0.012 if not reverse else y+0.012,z0+0.10),
                    (x1-inset,y-0.012 if not reverse else y+0.012,z0+0.10),
                    (x1-inset,y-0.012 if not reverse else y+0.012,z1-0.10),
                    (x0+inset,y-0.012 if not reverse else y+0.012,z1-0.10)], gm)
            if not reverse:
                xm = (x0+x1)*0.5
                b.box((xm,y-0.06,(z0+z1)*0.5), (0.075,0.12,z1-z0), FRAME)
                b.box(((x0+x1)*0.5,y-0.06,z0+0.80), (x1-x0,0.12,0.075), FRAME)
                b.box(((x0+x1)*0.5,y-0.07,z0-0.03), (x1-x0+0.1,0.26,0.10), CONCRETE)
    for i in range(5):
        y0 = front + depth*i/5 + 0.25
        y1 = front + depth*(i+1)/5 - 0.25
        for x, street in ((right+0.035, True), (left-0.035, False)):
            b.quad([(x,y0,z0),(x,y1,z0),(x,y1,z1),(x,y0,z1)], DARK)
            gm = GLASS_LIGHT if (floor+i)%6 == 0 else GLASS
            xx = x+0.012 if street else x-0.012
            b.quad([(xx,y0+0.13,z0+0.1),(xx,y1-0.13,z0+0.1),(xx,y1-0.13,z1-0.1),(xx,y0+0.13,z1-0.1)], gm)
            if street:
                ym = (y0+y1)*0.5
                b.box((x+0.06,ym,(z0+z1)*0.5), (0.12,0.075,z1-z0), FRAME)
                b.box((x+0.06,ym,z0+0.80), (0.12,y1-y0,0.075), FRAME)
                b.box((x+0.07,ym,z0-0.03), (0.26,y1-y0+0.1,0.10), CONCRETE)
b.box((cx,cy,height+0.35), (width+0.5,depth+0.5,0.7), CONCRETE)
for x in (left+2, right-2):
    b.box((x,cy,height+1.2), (2.4,4.5,1.5), WHITE)
highrise_obj = b.finish("highrise", highrise_col)
highrise_obj["collision_notes"] = "Static trimesh. For engine optimization use a 24 x 16 x 75 m box around the main tower."

balconies_col = collection("03_balconies")
b = MeshBuilder()
bcx, bcy = 24.0, 31.0
bw, bd, bf, bfh = 17.0, 15.0, 10, 3.25
bfront = bcy-bd/2
bheight = bf*bfh
b.box((bcx,bcy+1.8,bheight/2), (bw-1.0,bd-3.0,bheight), WHITE)
segments = 18

def curve_y(x):
    u = (x-bcx)/(bw/2)
    return bfront - 2.6 * math.sqrt(max(0, 1-u*u))

for floor in range(bf):
    z = floor*bfh + 0.22
    for i in range(segments):
        x0 = bcx-bw/2 + bw*i/segments
        x1 = bcx-bw/2 + bw*(i+1)/segments
        y0, y1 = curve_y(x0), curve_y(x1)
        b.prism([(x0,y0),(x1,y1),(x1,bfront+1.6),(x0,bfront+1.6)], z, z+0.20, CONCRETE)
        rail_mat = WHITE if floor%3 else GLASS_LIGHT
        verts = [(x0,y0,z+0.22),(x1,y1,z+0.22),(x1,y1,z+1.12),(x0,y0,z+1.12),
                 (x0,y0+0.11,z+0.22),(x1,y1+0.11,z+0.22),(x1,y1+0.11,z+1.12),(x0,y0+0.11,z+1.12)]
        b.add(verts, [(0,1,2,3),(4,7,6,5),(0,4,5,1),(3,2,6,7),(0,3,7,4),(1,5,6,2)], rail_mat)
        b.cylinder((x0,y0-0.025,z+1.15),(x1,y1-0.025,z+1.15),0.035,FRAME,6)
        wy0, wy1 = bfront+1.45, bfront+1.45
        b.quad([(x0+0.08,wy0-0.025,z+0.28),(x1-0.08,wy1-0.025,z+0.28),
                (x1-0.08,wy1-0.025,z+2.82),(x0+0.08,wy0-0.025,z+2.82)], GLASS if (i+floor)%4 else GLASS_LIGHT)
        b.box((x0,wy0-0.07,z+1.53),(0.075,0.12,2.62),FRAME)
        b.box(((x0+x1)/2,wy0-0.07,z+1.35),(x1-x0,0.12,0.07),FRAME)
for side in (-1,1):
    x = bcx + side*(bw/2-0.48)
    for floor in range(bf):
        z = floor*bfh+0.50
        for j in range(3):
            y = bfront+3+j*3.6
            b.box((x+side*0.05,y,z+1.0),(0.12,2.5,2.1),DARK)
            b.box((x+side*0.12,y,z+1.0),(0.08,2.22,1.85),GLASS)
            b.box((x+side*0.17,y,z+1.0),(0.09,0.07,1.9),FRAME)
for floor in range(bf+1):
    z = floor*bfh+0.15
    b.box((bcx,bcy+1.8,z),(bw-0.7,bd-2.8,0.22),CONCRETE)
b.box((bcx,bcy+1.8,bheight+0.35),(bw-0.5,bd-2.6,0.7),CONCRETE)
balconies_obj = b.finish("balconies", balconies_col)
balconies_obj["collision_notes"] = "Static trimesh with geometric curved balcony slabs and parapets."

furniture_col = collection("04_street_furniture")
b = MeshBuilder()

def traffic_signal(x, y, zbase=0.22, main=True):
    top = 7.0 if main else 5.3
    b.cylinder((x,y,zbase),(x,y,top),0.105,STEEL,12)
    b.cylinder((x,y,zbase),(x,y,zbase+0.35),0.23,STEEL,12)
    b.box((x,y-0.10,top-1.30),(0.60,0.44,1.92),BLACK)
    for i, mat in enumerate((RED_OFF,AMBER_OFF,GREEN_ON)):
        z = top-0.75-i*0.55
        b.cylinder((x,y-0.34,z),(x,y-0.48,z),0.205,mat,16)
        b.box((x,y-0.54,z+0.19),(0.49,0.38,0.055),BLACK)
    b.box((x+0.58,y,top-2.35),(0.46,0.38,1.28),BLACK)
    for i, mat in enumerate((RED_OFF,GREEN_ON)):
        b.cylinder((x+0.58,y-0.22,top-2.05-i*0.48),(x+0.58,y-0.34,top-2.05-i*0.48),0.15,mat,12)
    b.cylinder((x,y-0.10,top+0.28),(x,y-0.16,top+0.28),0.48,BLUE,24)
    b.box((x,y-0.19,top+0.26),(0.10,0.035,0.55),ROAD_WHITE)
    b.box((x-0.12,y-0.19,top+0.02),(0.28,0.035,0.10),ROAD_WHITE)
    b.box((x+0.12,y-0.19,top+0.02),(0.28,0.035,0.10),ROAD_WHITE)

traffic_signal(0.15,-8.8,main=True)
traffic_signal(0.35,13.0,main=False)
traffic_signal(-14.8,20.0,main=False)
traffic_signal(14.8,43.0,main=False)
for x,y in [(-14.9,-17),(14.9,-5),(-14.9,10),(14.9,22),(-14.9,38),(14.9,52),(-14.9,65)]:
    b.cylinder((x,y,0.2),(x,y,8.3),0.085,STEEL,10,radius2=0.055)
    side = 1 if x<0 else -1
    b.beam((x,y,8.0),(x+side*1.75,y,8.55),0.085,STEEL)
    b.box((x+side*1.8,y,8.51),(0.72,0.32,0.18),FRAME)
    b.box((x+side*1.8,y,8.40),(0.58,0.26,0.04),ROAD_WHITE)

for side in (-1,1):
    x = side*17.15
    for y in range(-22,29,2):
        b.box((x,y,1.25),(0.12,1.90,2.2),HOARDING)
        b.box((x-side*0.10,y-0.96,1.3),(0.14,0.09,2.6),STEEL)
        b.box((x-side*0.075,y,1.30),(0.035,0.06,2.12),FRAME)
    for y in (-17,-3,13,25):
        b.box((x-side*0.09,y,1.45),(0.06,1.25,0.82),SIGN_YELLOW)
        b.box((x-side*0.13,y,1.45),(0.025,0.72,0.10),BLACK)
        b.box((x-side*0.13,y,1.20),(0.025,0.90,0.07),BLACK)


def crane(x,y,h,color,boom=24.0):
    half = 0.64
    levels = int(h/2.6)
    for k in range(levels):
        z0, z1 = k*2.6, min(h,(k+1)*2.6)
        for dx,dy in [(-half,-half),(half,-half),(half,half),(-half,half)]:
            b.beam((x+dx,y+dy,z0),(x+dx,y+dy,z1),0.13,color)
        corners = [(-half,-half),(half,-half),(half,half),(-half,half)]
        for i in range(4):
            a, c = corners[i], corners[(i+1)%4]
            b.beam((x+a[0],y+a[1],z0),(x+c[0],y+c[1],z0),0.11,color)
            b.beam((x+a[0],y+a[1],z0),(x+c[0],y+c[1],z1),0.085,color)
    b.box((x,y,h+0.30),(2.4,2.2,0.55),color)
    b.box((x+1.25,y-0.35,h-0.5),(1.6,1.6,1.7),FRAME)
    b.box((x+1.25,y-1.18,h-0.4),(1.3,0.06,1.0),GLASS)
    z = h+0.75
    start, end = x-6.0, x+boom
    n = 13
    for i in range(n):
        xa = start+(end-start)*i/n
        xb = start+(end-start)*(i+1)/n
        for yy,zz in [(-0.55,z),(0.55,z),(0,z+1.15)]:
            b.beam((xa,y+yy,zz),(xb,y+yy,zz),0.11,color)
        b.beam((xa,y-0.55,z),(xb,y,z+1.15),0.075,color)
        b.beam((xa,y+0.55,z),(xb,y,z+1.15),0.075,color)
        b.beam((xa,y-0.55,z),(xa,y+0.55,z),0.075,color)
    b.beam((x,y,z+1.1),(x,y,h+5.0),0.16,color)
    b.beam((x,y,h+5.0),(end-1,y,z),0.055,STEEL)
    b.beam((x,y,h+5.0),(start+1,y,z),0.055,STEEL)
    hookx = x+boom*0.65
    b.cylinder((hookx,y,z),(hookx,y,h-10),0.027,STEEL,6)
    b.box((hookx,y,h-10.2),(0.36,0.30,0.45),YELLOW)

crane(-23,86,32,RED,12)
crane(-12,102,36,YELLOW,10)
site_x, site_y, site_width, site_depth = 2.0, 54.0, 10.5, 8.5
site_floors = 5
site_front = site_y-site_depth/2
for floor in range(site_floors):
    z = floor*3.1+0.3
    b.box((site_x,site_y,z),(site_width,site_depth,0.30),CONCRETE)
    for x in (site_x-site_width/2+0.5,site_x,site_x+site_width/2-0.5):
        for y in (site_front+0.25,site_y+site_depth/2-0.25):
            b.box((x,y,z+1.45),(0.36,0.36,3.0),CONCRETE)
    if floor>1:
        b.box((site_x,site_front-0.3,z+1.0),(site_width-0.4,0.12,0.12),RED)
        for x in np.arange(site_x-site_width/2+0.3,site_x+site_width/2,1.2):
            b.box((float(x),site_front-0.3,z+0.55),(0.07,0.07,1.0),RED)
for x in (-1.1,1.1):
    b.cylinder((x,8,0.2),(x,8,3.2),0.065,STEEL,10)
    b.box((x,8,3.2),(0.45,0.38,0.18),BLACK)
furniture_obj = b.finish("street_furniture", furniture_col, "static_trimesh_nonwalkable")
furniture_obj["collision_notes"] = "Static trimesh. Thin rails and crane lattice can be changed to simple bounding volumes by the importer."

vegetation_col = collection("05_vegetation")
b = MeshBuilder()

def palm(x,y,height,seed):
    rand = random.Random(seed)
    sides, rings = 8, 14
    leanx, leany = rand.uniform(-0.65,0.65), rand.uniform(-0.50,0.50)
    for j in range(rings):
        z0, z1 = height*j/rings, height*(j+1)/rings
        p0 = (x+leanx*(j/rings)**2,y+leany*(j/rings)**2,z0+0.2)
        p1 = (x+leanx*((j+1)/rings)**2,y+leany*((j+1)/rings)**2,z1+0.2)
        r0 = 0.28-0.12*j/rings
        b.cylinder(p0,p1,r0,TRUNK,sides,radius2=r0*0.93)
    crown = Vector((x+leanx,y+leany,height+0.2))
    b.cylinder(crown-Vector((0,0,0.4)),crown+Vector((0,0,0.45)),0.32,TRUNK,10,radius2=0.20)
    frond_count = 14
    for f in range(frond_count):
        angle = math.tau*f/frond_count + rand.uniform(-0.28,0.28)
        direction = Vector((math.cos(angle),math.sin(angle),0))
        side = Vector((-math.sin(angle),math.cos(angle),0))
        if f%5 == 0:
            length, rise, droop = rand.uniform(2.2,3.4),rand.uniform(1.3,2.0),rand.uniform(0.5,1.1)
        elif f%3 == 0:
            length, rise, droop = rand.uniform(3.4,4.6),rand.uniform(0.3,0.9),rand.uniform(1.8,2.6)
        else:
            length, rise, droop = rand.uniform(2.8,4.3),rand.uniform(0.7,1.5),rand.uniform(1.0,1.9)
        frond_crown = crown + Vector((rand.uniform(-0.12,0.12),rand.uniform(-0.12,0.12),rand.uniform(-0.28,0.30)))
        centers = []
        for k in range(6):
            t = k/5
            centers.append(frond_crown + direction*(length*t) + Vector((0,0,rise*math.sin(math.pi*t)-droop*t*t)))
        for k in range(5):
            b.cylinder(centers[k],centers[k+1],0.035*(1-k/6),LEAF_LIGHT,5,radius2=0.025*(1-k/5))
        for k in range(1,12):
            t = k/12
            center = frond_crown + direction*(length*t) + Vector((0,0,rise*math.sin(math.pi*t)-droop*t*t))
            leaf_len = (0.82+0.52*math.sin(math.pi*t)) * rand.uniform(0.72,1.24)
            for sign in (-1,1):
                tip = center + side*(sign*leaf_len) + direction*rand.uniform(0.15,0.50) + Vector((0,0,-rand.uniform(0.20,0.50)-0.25*t))
                middle = center.lerp(tip,0.48) + Vector((0,0,rand.uniform(0.02,0.12)))
                width = 0.18*(1-0.35*t)*rand.uniform(0.80,1.22)
                verts = [center-direction*width, center+direction*width, middle+direction*width*0.55, tip,
                         middle-direction*width*0.55]
                b.add(verts,[(0,1,2,4),(4,2,3)],LEAF_LIGHT if rand.random()<0.22 else LEAF)
    for f in range(7):
        angle = math.tau*f/7+rand.uniform(-0.25,0.25)
        d = Vector((math.cos(angle),math.sin(angle),0))
        reach = rand.uniform(0.65,1.1)
        drop = rand.uniform(1.6,2.5)
        p0 = crown-Vector((0,0,0.2))
        p1 = crown+d*reach-Vector((0,0,drop*0.62))
        p2 = crown+d*(reach+0.2)-Vector((0,0,drop))
        b.add([p0-d*0.10,p0+d*0.10,p1+d*0.12,p2,p1-d*0.12],[(0,1,2,4),(4,2,3)],DEAD_LEAF)

positions = [(0,1,8.8),(0,10,9.6),(0,22,9.2),(-18.4,-8,8.0),(18.3,3,9.8),
             (18.4,17,10.6),(-18.5,22,9.4),(18.5,35,9.2),(-18.3,46,10.0),
             (18.4,57,9.4),(-18.4,65,8.8),(2.2,34,9.0)]
for i,(x,y,h) in enumerate(positions):
    palm(x,y,h,100+i)
vegetation_obj = b.finish("vegetation", vegetation_col, "static_trimesh_trunks_only")
vegetation_obj["collision_notes"] = "Use trunk cylinders for collision; leaf meshes should be non-colliding foliage in the runtime."

world = bpy.data.worlds.new("Bright overcast | gray-green")
scene.world = world
world.use_nodes = True
background = world.node_tree.nodes.get("Background")
background.inputs["Color"].default_value = (0.64,0.70,0.67,1)
background.inputs["Strength"].default_value = 0.75

light_data = bpy.data.lights.new("Large overcast softbox", "AREA")
light_data.energy = 42000
light_data.shape = "DISK"
light_data.size = 70
light_obj = bpy.data.objects.new("Large overcast softbox", light_data)
scene.collection.objects.link(light_obj)
light_obj.location = (-25,-5,75)
light_obj.rotation_euler = (Vector((0,20,0))-light_obj.location).to_track_quat("-Z","Y").to_euler()

camera_data = bpy.data.cameras.new("Estimated long-lens reference camera")
camera_obj = bpy.data.objects.new("Camera_reference_estimated", camera_data)
scene.collection.objects.link(camera_obj)
camera_obj.location = (5.0,-46.0,2.15)
target = Vector((-1.0,25.0,7.0))
camera_obj.rotation_euler = (target-camera_obj.location).to_track_quat("-Z","Y").to_euler()
camera_data.type = "PERSP"
camera_data.lens = 52.0
camera_data.sensor_width = 36.0
camera_data.sensor_fit = "HORIZONTAL"
camera_data.clip_start = 0.1
camera_data.clip_end = 500.0
camera_data.dof.use_dof = False
scene.camera = camera_obj
camera_obj["reference_status"] = "Estimated from two visual references; not a calibrated or exact camera solve."

scene["asset_notes"] = "Real 3D geometry and local PBR textures only. No people, vehicles, full-frame reference backgrounds, downloads, or editor operations."
scene["reference_camera_accuracy"] = "Estimated visual match; focal length and position are not calibrated."

assets = [road_obj, highrise_obj, balconies_obj, furniture_obj, vegetation_obj]
asset_materials = {}
for obj in assets:
    used = sorted({materials[p.material_index].name for p in obj.data.polygons})
    asset_materials[obj.name] = used
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    filepath = OUT / f"{obj.name}.glb"
    bpy.ops.export_scene.gltf(filepath=str(filepath), export_format="GLB", use_selection=True,
                              export_yup=True, export_apply=True, export_extras=True,
                              export_materials="EXPORT", export_image_format="AUTO",
                              export_cameras=False, export_lights=False)


def glb_triangles(path):
    data = path.read_bytes()
    if data[:4] != b"glTF":
        raise ValueError(f"Invalid GLB: {path}")
    json_length = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20:20+json_length].decode("utf-8"))
    triangles = 0
    for mesh in doc.get("meshes",[]):
        for primitive in mesh.get("primitives",[]):
            if primitive.get("mode",4) != 4:
                raise ValueError(f"Non-triangle primitive in {path}")
            if "indices" in primitive:
                triangles += doc["accessors"][primitive["indices"]]["count"]//3
            else:
                triangles += doc["accessors"][primitive["attributes"]["POSITION"]]["count"]//3
    return triangles, doc


camera_record = {
    "name": camera_obj.name,
    "reference_status": "estimated_not_calibrated",
    "reference_images": ["reference-cyclist.jpg", "cyclist-4-5.jpg"],
    "blender_coordinate_system": "Z-up meters",
    "glb_coordinate_system": "Y-up meters",
    "location_m_blender": list(camera_obj.location),
    "look_at_m_blender": list(target),
    "rotation_euler_radians_blender": list(camera_obj.rotation_euler),
    "lens_mm_estimated": camera_data.lens,
    "sensor_width_mm": camera_data.sensor_width,
    "sensor_fit": camera_data.sensor_fit,
    "near_clip_m": camera_data.clip_start,
    "far_clip_m": camera_data.clip_end,
    "depth_of_field": False,
    "resolution_px": [scene.render.resolution_x, scene.render.resolution_y],
    "parameters_changed_in_composition_revision": False,
    "composition_revision": "Camera transform and lens retained; only asset placement, scale and foliage geometry were revised.",
    "limitations": "Visually estimated from two 852 x 480 reference frames; no camera calibration, survey, or claim of exact reconstruction."
}
(OUT / "camera.json").write_text(json.dumps(camera_record,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

report = {
    "asset_pack": "Reference-driven photoreal street",
    "units": "meters",
    "blend_source_up_axis": "Z-up",
    "glb_up_axis": "Y-up",
    "road_dimensions_m": {"width":32,"length":110},
    "reference_usage": "Visual modeling and material reference only; no full-frame photo or video background is used.",
    "excluded": ["people","vehicles"],
    "composition_revision": {
        "highrise_center_m_blender": [cx,cy,0],
        "highrise_dimensions_m": [width,depth,height],
        "construction_center_m_blender": [site_x,site_y,0],
        "construction_dimensions_m": [site_width,site_depth,site_floors*3.1],
        "construction_floors": site_floors,
        "cranes": [
            {"color":"red","base_xy_m_blender":[-23,86],"mast_height_m":32,"forward_boom_m":12},
            {"color":"yellow","base_xy_m_blender":[-12,102],"mast_height_m":36,"forward_boom_m":10}
        ],
        "palms": "Fourteen irregularly layered fronds per tree, with varied length, rise, droop, leaflet width and dry-skirt reach.",
        "camera_parameters_changed": False
    },
    "collision_interface": "Each root mesh exports static, collision_profile and collision_mesh=self extras; asset-specific optimization notes are included.",
    "textures": texture_records,
    "assets": [],
    "camera": camera_record,
    "lighting": {"type":"bright overcast gray-green world plus large area softbox","world_strength":0.75,"exposure":0.45},
    "render": {"engine":"Cycles","samples":48,"denoising":True,"resolution_px":[1100,620]},
    "validation": {"max_triangles_per_glb":30000,"max_bytes_per_glb":10*1024*1024,"passed":True,"errors":[]},
    "limitations": [
        "Camera and focal length are visual estimates, not calibrated reconstruction.",
        "Procedural PBR surfaces approximate asphalt aggregate, cracks and concrete weathering.",
        "Thin foliage and crane lattice need runtime-appropriate simplified collision.",
        "Import, runtime lighting, collision cooking, navigation and final editor composition remain external to this Blender-only deliverable."
    ]
}
for obj in assets:
    path = OUT / f"{obj.name}.glb"
    triangles, gltf = glb_triangles(path)
    bytes_count = path.stat().st_size
    record = {
        "file":path.name,
        "triangles":triangles,
        "bytes":bytes_count,
        "materials":asset_materials[obj.name],
        "textures":sorted(image.get("name",Path(image.get("uri","")).name) for image in gltf.get("images",[])),
        "collision_profile":obj["collision_profile"],
        "collision_notes":obj["collision_notes"]
    }
    if triangles >= 30000:
        report["validation"]["passed"] = False
        report["validation"]["errors"].append(f"{path.name}: {triangles} triangles is not below 30000")
    if bytes_count >= 10*1024*1024:
        report["validation"]["passed"] = False
        report["validation"]["errors"].append(f"{path.name}: {bytes_count} bytes is not below 10 MiB")
    report["assets"].append(record)

(OUT / "report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
if not report["validation"]["passed"]:
    raise RuntimeError("Asset validation failed: "+"; ".join(report["validation"]["errors"]))

bpy.ops.object.select_all(action="DESELECT")
for obj in assets:
    obj.select_set(True)
bpy.context.view_layer.objects.active = road_obj
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type == "VIEW_3D":
            area.spaces.active.region_3d.view_perspective = "CAMERA"
scene.render.filepath = str(OUT / "preview.png")
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "photoreal_street.blend"))
bpy.ops.render.render(write_still=True)
print("PHOTOREAL_STREET_BUILD_OK")
print(json.dumps({a["file"]:{"triangles":a["triangles"],"bytes":a["bytes"]} for a in report["assets"]},indent=2))
