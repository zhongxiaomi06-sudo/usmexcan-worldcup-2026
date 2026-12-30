"""Generate a self-contained Tel Aviv street walk and optional draft stills.

Run: blender -b -P tools/generate_joker_street.py -- --draft-stills
All generated files are written below build/joker-street/.
"""
from pathlib import Path
import argparse
import math
import random
import sys

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "joker-street"
DRAFT = OUT / "draft"
OUT.mkdir(parents=True, exist_ok=True)
DRAFT.mkdir(parents=True, exist_ok=True)
RNG = random.Random(543568)
FPS = 24
END = 288
WALK_SPEED = 0.8
COLLECTIONS = {}


def collection(name):
    coll = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(coll)
    COLLECTIONS[name] = coll
    return coll


def move_to(obj, group):
    for coll in list(obj.users_collection):
        coll.objects.unlink(obj)
    COLLECTIONS[group].objects.link(obj)
    return obj


def material(name, color, roughness=0.65, metallic=0.0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    return mat


def textured_material(name, color, scale, strength, distance, roughness=0.8):
    mat = material(name, color, roughness)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 3
    geometry = nodes.new("ShaderNodeNewGeometry")
    links.new(geometry.outputs["Position"], noise.inputs["Vector"])
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.18
    ramp.color_ramp.elements[0].color = (*(channel * 0.62 for channel in color), 1)
    ramp.color_ramp.elements[1].position = 0.82
    ramp.color_ramp.elements[1].color = (*(min(channel * 1.24, 1.0) for channel in color), 1)
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], nodes.get("Principled BSDF").inputs["Base Color"])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = strength
    bump.inputs["Distance"].default_value = distance
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], nodes.get("Principled BSDF").inputs["Normal"])
    return mat


def mesh_object(name, vertices, faces, mat, group="STREET"):
    mesh = bpy.data.meshes.new(name + "Mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    COLLECTIONS[group].objects.link(obj)
    if mat:
        mesh.materials.append(mat)
    return obj


def cube(name, loc, dims, mat, group="STREET", bevel=0.0, parent=None):
    x, y, z = (v / 2 for v in dims)
    vertices = [(-x,-y,-z), (-x,-y,z), (-x,y,-z), (-x,y,z),
                (x,-y,-z), (x,-y,z), (x,y,-z), (x,y,z)]
    faces = [(0,4,6,2), (1,3,7,5), (0,1,5,4),
             (2,6,7,3), (0,2,3,1), (4,5,7,6)]
    obj = mesh_object(name, vertices, faces, mat, group)
    obj.location = loc
    if bevel:
        mod = obj.modifiers.new("Soft manufactured edges", "BEVEL")
        mod.width = bevel
        mod.segments = 2
    if parent:
        obj.parent = parent
    return obj


def sphere(name, loc, scale, mat, group="STREET", parent=None, segments=20, rings=12):
    vertices = [(0, 0, 1)]
    for ring in range(1, rings):
        theta = math.pi * ring / rings
        for segment in range(segments):
            phi = math.tau * segment / segments
            vertices.append((math.sin(theta) * math.cos(phi), math.sin(theta) * math.sin(phi), math.cos(theta)))
    bottom = len(vertices)
    vertices.append((0, 0, -1))
    faces = []
    for segment in range(segments):
        nxt = (segment + 1) % segments
        faces.append((0, 1 + segment, 1 + nxt))
    for ring in range(rings - 2):
        start = 1 + ring * segments
        following = start + segments
        for segment in range(segments):
            nxt = (segment + 1) % segments
            faces.append((start + segment, following + segment, following + nxt, start + nxt))
    last = 1 + (rings - 2) * segments
    for segment in range(segments):
        nxt = (segment + 1) % segments
        faces.append((bottom, last + nxt, last + segment))
    obj = mesh_object(name, vertices, faces, mat, group)
    obj.location = loc
    obj.scale = scale
    for poly in obj.data.polygons:
        poly.use_smooth = True
    if parent:
        obj.parent = parent
    return obj


def cylinder(name, loc, radius, depth, mat, group="STREET", parent=None, vertices=16):
    points = []
    for z in (-depth / 2, depth / 2):
        for segment in range(vertices):
            angle = math.tau * segment / vertices
            points.append((radius * math.cos(angle), radius * math.sin(angle), z))
    faces = [tuple(reversed(range(vertices))), tuple(range(vertices, vertices * 2))]
    for segment in range(vertices):
        nxt = (segment + 1) % vertices
        faces.append((segment, nxt, nxt + vertices, segment + vertices))
    obj = mesh_object(name, points, faces, mat, group)
    obj.location = loc
    for poly in obj.data.polygons:
        poly.use_smooth = len(poly.vertices) == 4
    if parent:
        obj.parent = parent
    return obj


def rod(name, a, b, radius, mat, group="STREET", parent=None, vertices=12):
    a, b = Vector(a), Vector(b)
    obj = cylinder(name, (a + b) / 2, radius, (b - a).length, mat, group, parent, vertices)
    obj.rotation_euler = (b - a).to_track_quat("Z", "Y").to_euler()
    return obj


def curve(name, points, radius, mat, group="STREET", parent=None):
    data = bpy.data.curves.new(name, "CURVE")
    data.dimensions = "3D"
    data.resolution_u = 12
    data.bevel_depth = radius
    data.bevel_resolution = 2
    spline = data.splines.new("BEZIER")
    spline.bezier_points.add(len(points) - 1)
    for point, co in zip(spline.bezier_points, points):
        point.co = co
        point.handle_left_type = "AUTO"
        point.handle_right_type = "AUTO"
    obj = bpy.data.objects.new(name, data)
    COLLECTIONS[group].objects.link(obj)
    data.materials.append(mat)
    if parent:
        obj.parent = parent
    return obj


def text(name, body, loc, size, mat, rotation, group="STREET", parent=None):
    data = bpy.data.curves.new(name, "FONT")
    data.body = body
    data.align_x = "CENTER"
    data.size = size
    data.extrude = 0.001
    obj = bpy.data.objects.new(name, data)
    COLLECTIONS[group].objects.link(obj)
    obj.location = loc
    obj.rotation_euler = rotation
    data.materials.append(mat)
    if parent:
        obj.parent = parent
    return obj


def empty(name, group, loc=(0, 0, 0), parent=None):
    obj = bpy.data.objects.new(name, None)
    COLLECTIONS[group].objects.link(obj)
    obj.location = loc
    if parent:
        obj.parent = parent
    return obj


def linear_keys(obj):
    if not obj.animation_data or not obj.animation_data.action:
        return
    action = obj.animation_data.action
    try:
        curves = action.fcurves
    except AttributeError:
        curves = []
        for layer in action.layers:
            for strip in layer.strips:
                for slot in action.slots:
                    bag = strip.channelbag(slot)
                    if bag:
                        curves.extend(bag.fcurves)
    for fcurve in curves:
        for key in fcurve.keyframe_points:
            key.interpolation = "LINEAR"


def loop_imported_action(obj):
    if not obj.animation_data or not obj.animation_data.action:
        return
    action = obj.animation_data.action
    curves = []
    for layer in action.layers:
        for strip in layer.strips:
            for slot in action.slots:
                bag = strip.channelbag(slot)
                if bag:
                    curves.extend(bag.fcurves)
    for fcurve in curves:
        for key in fcurve.keyframe_points:
            key.co.x = 1 + (key.co.x - 1) * 0.8
            key.handle_left.x = 1 + (key.handle_left.x - 1) * 0.8
            key.handle_right.x = 1 + (key.handle_right.x - 1) * 0.8
            key.interpolation = "LINEAR"
        fcurve.modifiers.new("CYCLES")


def make_materials():
    global M
    M = {}
    M["asphalt"] = textured_material("Asphalt | fine aggregate", (0.14, 0.155, 0.16), 95, 0.34, 0.025)
    M["paving"] = textured_material("Sidewalk | limestone pavers", (0.51, 0.51, 0.46), 28, 0.18, 0.015)
    M["white"] = material("Warm road marking white", (0.73, 0.74, 0.68), 0.8)
    M["red"] = material(" curb red", (0.48, 0.055, 0.045), 0.75)
    M["stone"] = textured_material("Ivory Jerusalem limestone", (0.67, 0.64, 0.53), 7, 0.18, 0.025)
    M["plaster"] = textured_material("Modern warm white plaster", (0.79, 0.80, 0.75), 12, 0.12, 0.018)
    M["sand"] = textured_material("Aged pale sand facade", (0.57, 0.55, 0.47), 8, 0.2, 0.03)
    M["frame"] = material("Painted off-white aluminium", (0.67, 0.70, 0.68), 0.36, 0.25)
    M["darkframe"] = material("Dark bronze window frames", (0.07, 0.09, 0.09), 0.34, 0.55)
    M["glass"] = material("Blue green reflective glazing", (0.075, 0.20, 0.235), 0.16, 0.48)
    M["glass2"] = material("Pale sky reflected glazing", (0.19, 0.32, 0.34), 0.19, 0.38)
    M["recess"] = material("Unlit window and shop recess", (0.018, 0.027, 0.030), 0.82)
    M["metal"] = material("Street metal", (0.12, 0.15, 0.15), 0.37, 0.7)
    M["black"] = material("Rubber and black trim", (0.018, 0.021, 0.022), 0.72)
    M["lamp"] = material("Warm lamp lens", (0.92, 0.82, 0.55), 0.25)
    M["wood"] = material("Tree bark", (0.17, 0.105, 0.055), 0.95)
    M["leaf"] = material("Dusty olive foliage", (0.15, 0.23, 0.095), 0.9)
    M["awning"] = material("Muted green canvas", (0.065, 0.17, 0.145), 0.9)
    M["sign"] = material("Shop sign blue", (0.035, 0.12, 0.18), 0.55)
    M["bus"] = material("Bus pearl silver", (0.64, 0.69, 0.68), 0.3, 0.45)
    M["carwhite"] = material("Car warm white", (0.77, 0.77, 0.70), 0.25, 0.4)
    M["carsilver"] = material("Car silver", (0.34, 0.39, 0.41), 0.25, 0.65)
    M["tail"] = material("Red tail lamp", (0.55, 0.018, 0.012), 0.24)
    M["purple"] = material("Joker | deep purple wool", (0.19, 0.035, 0.26), 0.74)
    M["lapel"] = material("Joker | purple satin lapels", (0.29, 0.055, 0.36), 0.42)
    M["vest"] = material("Joker | green woven waistcoat", (0.20, 0.32, 0.075), 0.78)
    M["shirt"] = material("Joker | ivory shirt", (0.77, 0.75, 0.66), 0.85)
    M["pants"] = material("Joker | charcoal trousers", (0.035, 0.042, 0.052), 0.82)
    M["shoe"] = material("Joker | polished leather", (0.025, 0.018, 0.022), 0.24)
    M["face"] = material("Joker | white greasepaint", (0.83, 0.82, 0.75), 0.68)
    M["hair"] = material("Joker | green hair", (0.075, 0.28, 0.075), 0.76)
    M["nose"] = material("Joker | red nose and smile", (0.58, 0.018, 0.025), 0.48)
    M["eye"] = material("Joker | eyes and brows", (0.018, 0.028, 0.022), 0.45)


def road_arrow(x, y, direction):
    stem = cube("Lane direction arrow stem", (x, y, 0.013), (0.11, 1.05, 0.014), M["white"])
    tip_y = y + direction * 0.82
    vertices = [(x - 0.34, tip_y - direction * 0.28, 0.022),
                (x + 0.34, tip_y - direction * 0.28, 0.022),
                (x, tip_y + direction * 0.35, 0.022)]
    mesh_object("Lane direction arrow head", vertices, [(0, 1, 2)], M["white"])
    return stem


def build_street():
    cube("Continuous asphalt carriageway", (0, 55, -0.10), (7.2, 200, 0.20), M["asphalt"])
    for side in (-1, 1):
        cube("Raised limestone sidewalk", (side * 4.65, 55, 0.075), (2.1, 200, 0.15), M["paving"])
        for index in range(100):
            y = -44 + index * 2
            mat = M["white"] if index % 2 == 0 else M["red"]
            cube("Alternating red white curb", (side * 3.66, y, 0.11), (0.18, 1.96, 0.22), mat)
        for y in range(-38, 151, 3):
            cube("Paving expansion joint", (side * 4.65, y, 0.153), (2.05, 0.018, 0.008), M["sand"])
        cube("Sidewalk outer seam", (side * 5.52, 55, 0.153), (0.025, 200, 0.008), M["sand"])
    for x in (-0.105, 0.105):
        cube("Double white centre line", (x, 55, 0.012), (0.075, 196, 0.018), M["white"])
    for x, direction in ((-1.8, -1), (1.8, 1)):
        for y in (-5, 23, 55, 88):
            road_arrow(x, y, direction)
    for y in (43.0 + i * 0.75 for i in range(7)):
        cube("Distant pedestrian crossing", (0, y, 0.014), (6.85, 0.38, 0.02), M["white"])
    for y in (-8, 12, 33, 61, 92):
        for side in (-1, 1):
            cube("Storm drain", (side * 3.42, y, 0.018), (0.34, 0.65, 0.025), M["metal"])
            for offset in (-0.20, -0.1, 0, 0.1, 0.2):
                cube("Drain slot", (side * 3.42, y + offset, 0.034), (0.26, 0.027, 0.008), M["black"])
    for y in (7, 35):
        cylinder("Cast iron manhole", (1.25, y, 0.018), 0.35, 0.025, M["metal"], vertices=32)


def window(side, x, y, z, width, height, balcony=False, modern=False):
    frame = M["frame"] if modern else M["darkframe"]
    cube("Deep window reveal", (x, y, z), (0.10, width + 0.20, height + 0.20), M["recess"])
    cube("Blue green window pane", (x - side * 0.065, y, z), (0.045, width, height),
         M["glass2"] if RNG.random() < 0.28 else M["glass"])
    face_x = x - side * 0.10
    for yy in (y - width / 2, y, y + width / 2):
        cube("Window vertical mullion", (face_x, yy, z), (0.07, 0.045, height + 0.08), frame)
    for zz in (z - height / 2, z + height / 2):
        cube("Window horizontal frame", (face_x, y, zz), (0.07, width + 0.08, 0.055), frame)
    cube("Stone window sill", (x - side * 0.17, y, z - height / 2 - 0.10),
         (0.32, width + 0.30, 0.12), M["plaster"])
    if balcony:
        slab_x = x - side * 0.48
        cube("Balcony concrete slab", (slab_x, y, z - height / 2 - 0.16),
             (0.95, width + 0.65, 0.14), M["plaster"], bevel=0.025)
        rail_x = x - side * 0.94
        for yy in (y - width / 2 - 0.23, y - width / 4, y, y + width / 4, y + width / 2 + 0.23):
            rod("Balcony upright", (rail_x, yy, z - height / 2 - 0.06),
                (rail_x, yy, z - height / 2 + 0.86), 0.018, M["metal"])
        rod("Balcony handrail", (rail_x, y - width / 2 - 0.28, z - height / 2 + 0.86),
            (rail_x, y + width / 2 + 0.28, z - height / 2 + 0.86), 0.026, M["metal"])
    elif RNG.random() < 0.32:
        ac_y = y + width * 0.64
        ac_z = z - height * 0.30
        cube("External air conditioner", (x - side * 0.24, ac_y, ac_z), (0.43, 0.62, 0.40),
             M["frame"], bevel=0.025)
        cube("AC dark grille", (x - side * 0.47, ac_y, ac_z), (0.025, 0.48, 0.28), M["recess"])
        for dz in (-0.09, -0.045, 0, 0.045, 0.09):
            cube("AC grille slat", (x - side * 0.49, ac_y, ac_z + dz), (0.02, 0.46, 0.012), M["frame"])


def storefront(side, x, y, width, index):
    cube("Shop recessed shadow", (x, y, 1.35), (0.12, width - 0.45, 2.35), M["recess"])
    if index % 4 == 1:
        cube("Weathered rolled steel shutter", (x - side * 0.09, y, 1.31),
             (0.055, width - 0.70, 2.15), M["sand"])
        for z in [0.30 + step * 0.10 for step in range(20)]:
            cube("Shutter horizontal slat", (x - side * 0.13, y, z),
                 (0.025, width - 0.74, 0.018), M["frame"])
        cube("Utility meter cabinet", (x - side * 0.25, y + width * 0.30, 1.30),
             (0.24, 0.48, 0.65), M["plaster"], bevel=0.025)
        cube("Sun faded shop fascia", (x - side * 0.15, y, 2.72),
             (0.20, width - 0.30, 0.42), M["stone"])
        return
    for yy in (y - width * 0.26, y + width * 0.26):
        cube("Shopfront glazing", (x - side * 0.08, yy, 1.35), (0.045, width * 0.43, 2.12), M["glass"])
        for edge in (yy - width * 0.215, yy + width * 0.215):
            cube("Shopfront aluminium stile", (x - side * 0.13, edge, 1.35), (0.07, 0.06, 2.22), M["frame"])
    cube("Shopfront centre door stile", (x - side * 0.14, y, 1.30), (0.08, 0.07, 2.20), M["frame"])
    cube("Shop sign fascia", (x - side * 0.15, y, 2.72), (0.20, width - 0.30, 0.42),
         M["sign"] if index % 3 else M["sand"])
    if index % 3 != 1:
        awning = cube("Canvas shop awning", (x - side * 0.55, y, 2.48), (1.05, width - 0.42, 0.09),
                      M["awning"] if index % 2 else M["red"])
        awning.rotation_euler.y = side * math.radians(8)


def build_buildings():
    for side in (-1, 1):
        y_cursor = -29.0
        index = 0
        while y_cursor < 102:
            width = RNG.uniform(7.2, 11.2)
            y = y_cursor + width / 2
            floors = RNG.choice((3, 3, 4, 5))
            height = 3.0 + floors * 2.85
            depth = RNG.uniform(4.5, 7.0)
            facade_x = side * 5.72
            body_mat = M[RNG.choice(("stone", "plaster", "plaster", "sand"))]
            cube("Limestone urban block", (side * (5.72 + depth / 2), y, height / 2),
                 (depth, width - 0.10, height), body_mat, bevel=0.035)
            cube("Building ground plinth", (facade_x - side * 0.05, y, 0.34),
                 (0.18, width, 0.50), M["stone"])
            storefront(side, facade_x - side * 0.03, y, width - 0.4, index)
            modern = body_mat == M["plaster"]
            columns = max(3, int(width / 2.05))
            spacing = (width - 1.35) / columns
            for floor in range(floors):
                z = 3.55 + floor * 2.85
                cube("Facade floor string course", (facade_x - side * 0.09, y, z - 1.12),
                     (0.20, width, 0.12), M["plaster"] if modern else M["stone"])
                for col in range(columns):
                    wy = y - (width - 1.35) / 2 + spacing * (col + 0.5)
                    has_balcony = (index + floor) % 4 == 1 and col % 2 == 0
                    window(side, facade_x - side * 0.03, wy, z, min(1.25, spacing * 0.67), 1.52,
                           balcony=has_balcony, modern=modern)
            cube("Flat roof parapet", (facade_x, y, height + 0.28), (0.28, width, 0.56), body_mat)
            cube("Roof coping", (facade_x - side * 0.05, y, height + 0.58),
                 (0.40, width + 0.10, 0.10), M["plaster"])
            if index % 3 == 0:
                cube("Rooftop utility room", (side * 7.0, y + 0.7, height + 0.85),
                     (2.4, 2.8, 1.5), M["plaster"])
            y_cursor += width
            index += 1
    for i, (x, y, w, d, h) in enumerate(((-13, 139, 10, 10, 38), (10, 153, 11, 10, 45),
                                        (20, 144, 12, 11, 34), (-10, 145, 9, 8, 23))):
        cube("Distant white high rise", (x, y, h / 2), (w, d, h), M["plaster"], bevel=0.05)
        for floor in range(3, int(h / 2.8)):
            z = floor * 2.8
            cube("High rise horizontal band", (x, y - d / 2 - 0.03, z), (w + 0.12, 0.10, 0.13), M["frame"])
            for col in range(5):
                wx = x - w * 0.40 + col * w * 0.20
                cube("High rise blue green window", (wx, y - d / 2 - 0.065, z + 0.80),
                     (w * 0.13, 0.055, 1.35), M["glass2"] if (col + floor) % 4 == 0 else M["glass"])
        cube("High rise roof crown", (x, y, h + 0.55), (w * 0.72, d * 0.70, 1.1), M["frame"])


def palm_tree(x, y, height):
    cylinder("Palm planting pit", (x, y, 0.17), 0.58, 0.07, M["sand"], vertices=24)
    trunk_top = Vector((x + 0.12, y, height))
    curve("Curved palm trunk", [(x, y, 0.18), (x - 0.05, y, height * 0.52), trunk_top],
          0.105, M["wood"])
    for ring in range(int(height / 0.22)):
        z = 0.35 + ring * 0.22
        cylinder("Palm trunk growth ring", (x, y, z), 0.112, 0.035, M["sand"], vertices=12)
    for index in range(13):
        angle = index * math.tau / 13 + RNG.uniform(-0.12, 0.12)
        direction = Vector((math.cos(angle), math.sin(angle), 0))
        side = Vector((-math.sin(angle), math.cos(angle), 0))
        length = RNG.uniform(1.45, 2.15)
        middle = trunk_top + direction * (length * 0.54) + Vector((0, 0, 0.28))
        end = trunk_top + direction * length + Vector((0, 0, -0.48))
        curve("Drooping palm frond", [trunk_top, middle, end], 0.018, M["leaf"])
        for step in range(1, 11):
            t = step / 11
            centre = trunk_top + direction * (length * t) + Vector((0, 0, 0.28 * math.sin(math.pi * t) - 0.48 * t * t))
            leaflet_length = 0.42 * math.sin(math.pi * t) + 0.10
            for sign in (-1, 1):
                tip = centre + side * sign * leaflet_length + direction * 0.18 + Vector((0, 0, -0.13))
                half_width = 0.035
                vertices = [centre - direction * half_width, centre + direction * half_width, tip]
                mesh_object("Palm leaflet", vertices, [(0, 1, 2)], M["leaf"])


def street_furniture():
    for side in (-1, 1):
        for y in (-2, 23, 49, 76):
            x = side * 4.85
            cylinder("Streetlight pole", (x, y, 2.75), 0.055, 5.35, M["metal"])
            curve("Streetlight curved arm", [(x, y, 5.25), (x - side * 0.25, y, 5.60),
                                             (x - side * 0.95, y, 5.65)], 0.045, M["metal"])
            cube("Streetlight head", (x - side * 1.0, y, 5.61), (0.52, 0.24, 0.13), M["metal"], bevel=0.05)
        for y in (34, 72):
            palm_tree(side * 4.52, y, RNG.uniform(4.4, 5.3))
    for y in (17, 54):
        curve("Sagging overhead utility cable", [(-5.65, y, 6.6), (0, y + 0.15, 5.95),
                                                (5.65, y, 7.0)], 0.012, M["black"])
    x = 4.15
    y = 6.5
    cube("Bus stop sign post", (x, y, 1.45), (0.065, 0.065, 2.75), M["metal"])
    cube("Bus stop blue sign", (x, y, 2.55), (0.48, 0.08, 0.64), M["sign"], bevel=0.025)
    text("Bus stop symbol", "BUS", (x, y - 0.046, 2.49), 0.16, M["white"], (math.pi / 2, 0, 0))
    for yy in (9, 10.4, 11.8):
        cylinder("Sidewalk bollard", (4.05, yy, 0.52), 0.07, 0.75, M["metal"])


def wheel(name, x, y, z, radius, width):
    obj = cylinder(name, (x, y, z), radius, width, M["black"], vertices=24)
    obj.rotation_euler.y = math.pi / 2
    hub = cylinder(name + " alloy hub", (x + (width / 2 + 0.01) * (1 if x > 0 else -1), y, z),
                   radius * 0.52, 0.025, M["frame"], vertices=20)
    hub.rotation_euler.y = math.pi / 2


def bus(x=1.95, y=32.0):
    before = set(bpy.data.objects)
    cube("City bus lower body", (x, y, 1.23), (2.45, 10.8, 1.52), M["bus"], bevel=0.16)
    cube("City bus upper body", (x, y + 0.15, 2.25), (2.37, 10.45, 1.25), M["bus"], bevel=0.14)
    cube("Bus roof equipment", (x, y + 1.0, 3.02), (1.65, 3.7, 0.25), M["frame"], bevel=0.10)
    front = y - 5.43
    cube("Bus panoramic windshield", (x, front - 0.025, 2.12), (2.14, 0.045, 1.30), M["glass"], bevel=0.07)
    cube("Bus destination display", (x, front - 0.055, 2.79), (1.85, 0.05, 0.30), M["recess"])
    text("Bus route display", "18  TEL AVIV", (x, front - 0.088, 2.72), 0.17, M["lamp"], (math.pi / 2, 0, 0))
    cube("Bus front bumper", (x, front - 0.07, 0.63), (2.18, 0.13, 0.20), M["black"], bevel=0.04)
    for dx in (-0.83, 0.83):
        cube("Bus LED headlight", (x + dx, front - 0.10, 0.93), (0.40, 0.06, 0.13), M["lamp"], bevel=0.025)
        rod("Bus mirror stalk", (x + dx * 1.27, front + 0.30, 2.48),
            (x + dx * 1.50, front - 0.12, 2.42), 0.025, M["black"])
        cube("Bus mirror", (x + dx * 1.52, front - 0.13, 2.35), (0.17, 0.16, 0.36), M["black"], bevel=0.04)
    for side in (-1, 1):
        side_x = x + side * 1.20
        for wy in (y - 3.9, y - 2.45, y - 1.0, y + 0.45, y + 1.9, y + 3.35):
            cube("Bus side glazing", (side_x, wy, 2.20), (0.045, 1.28, 1.10), M["glass2"], bevel=0.025)
        for wy in (y - 3.35, y + 3.35):
            wheel("Bus wheel", x + side * 1.18, wy, 0.57, 0.53, 0.20)
    for yy in (front + 1.05, front + 2.18):
        cube("Bus folding door", (x - 1.225, yy, 1.48), (0.055, 0.94, 2.18), M["glass"], bevel=0.025)
        cube("Bus door centre bar", (x - 1.26, yy, 1.48), (0.04, 0.05, 2.15), M["frame"])
    text("Bus fleet number", "204", (x, front - 0.11, 1.18), 0.14, M["black"], (math.pi / 2, 0, 0))
    root = empty("Moving city bus", "STREET")
    for obj in set(bpy.data.objects) - before - {root}:
        obj.parent = root
    for frame in range(1, END + 1, 3):
        root.location.y = -0.55 * (frame - 1) / FPS
        root.keyframe_insert(data_path="location", frame=frame)
    linear_keys(root)


def car(x, y, color, direction=-1):
    root = empty("Parked car", "STREET", (x, y, 0))
    if direction == 1:
        root.rotation_euler.z = math.pi
    cube("Car sculpted lower body", (0, 0, 0.58), (1.78, 4.15, 0.70), color, bevel=0.20, parent=root)
    cube("Car cabin", (0, 0.12, 1.08), (1.52, 2.20, 0.78), color, bevel=0.22, parent=root)
    cube("Car windshield", (0, -1.005, 1.15), (1.34, 0.045, 0.56), M["glass2"], bevel=0.07, parent=root)
    cube("Car rear glass", (0, 1.23, 1.13), (1.30, 0.045, 0.49), M["glass"], bevel=0.06, parent=root)
    for side in (-1, 1):
        for yy in (-0.42, 0.60):
            cube("Car side window", (side * 0.765, yy, 1.18), (0.035, 0.88, 0.48), M["glass"], bevel=0.04, parent=root)
        for yy in (-1.28, 1.28):
            wheel("Car wheel", x + side * 0.84, y + yy * (1 if direction == -1 else -1), 0.38, 0.34, 0.16)
        cube("Car headlamp", (side * 0.58, -2.08, 0.68), (0.43, 0.045, 0.18), M["lamp"], bevel=0.035, parent=root)
        cube("Car tail lamp", (side * 0.65, 2.08, 0.73), (0.30, 0.045, 0.21), M["tail"], bevel=0.03, parent=root)
    cube("Car front grille", (0, -2.095, 0.48), (0.80, 0.04, 0.17), M["black"], parent=root)
    cube("Car number plate", (0, -2.12, 0.66), (0.43, 0.025, 0.11), M["white"], parent=root)


def build_vehicles():
    bus()
    car(-2.12, 17, M["carsilver"], 1)
    car(2.05, 26, M["carwhite"], -1)
    car(2.12, 53, M["carsilver"], 1)
    car(-2.1, 61, M["carwhite"], -1)
    car(2.05, 78, M["carwhite"], 1)
    car(-2.0, 91, M["carsilver"], 1)


def coat_tail(name, x, root, body):
    pivot = empty(name + " swing pivot", "JOKER", (x, 0.105, 1.00), body)
    vertices = [(-0.12,-0.045,0), (0.12,-0.045,0), (0.15,-0.055,-0.57), (-0.15,-0.055,-0.57),
                (-0.12,0.045,0), (0.12,0.045,0), (0.15,0.055,-0.57), (-0.15,0.055,-0.57)]
    faces = [(0,1,2,3), (4,7,6,5), (0,4,5,1), (3,2,6,7), (0,3,7,4), (1,5,6,2)]
    obj = mesh_object(name, vertices, faces, M["purple"], "JOKER")
    obj.parent = pivot
    bevel = obj.modifiers.new("Soft cloth edges", "BEVEL")
    bevel.width = 0.025
    bevel.segments = 2
    for frame in range(1, END + 1, 3):
        phase = (frame - 1) * math.tau / 36
        pivot.rotation_euler = (math.radians(4 + 5 * math.sin(phase)), 0,
                                math.radians(2 * math.sin(phase + x * 8)))
        pivot.keyframe_insert(data_path="rotation_euler", frame=frame)
    linear_keys(pivot)
    return pivot


def build_placeholder(root):
    body = empty("Joker procedural body bob", "JOKER", parent=root)
    cube("Trouser pelvis", (0, 0.025, 0.94), (0.34, 0.25, 0.22), M["pants"], "JOKER", 0.07, body)
    cube("Ivory shirt torso", (0, 0, 1.26), (0.43, 0.27, 0.51), M["shirt"], "JOKER", 0.09, body)
    cube("Green waistcoat", (0, -0.075, 1.25), (0.39, 0.16, 0.46), M["vest"], "JOKER", 0.055, body)
    for x in (-0.03, 0.03):
        for z in (1.15, 1.26, 1.37):
            sphere("Waistcoat brass button", (x, -0.164, z), (0.012, 0.008, 0.012), M["lamp"], "JOKER", body, 12, 8)
    cube("Purple coat back", (0, 0.125, 1.25), (0.49, 0.10, 0.57), M["purple"], "JOKER", 0.04, body)
    for side in (-1, 1):
        cube("Purple coat side", (side * 0.225, 0.015, 1.24), (0.13, 0.28, 0.58), M["purple"], "JOKER", 0.035, body)
        lapel = cube("Satin coat lapel", (side * 0.145, -0.154, 1.38), (0.105, 0.035, 0.34),
                     M["lapel"], "JOKER", 0.018, body)
        lapel.rotation_euler.y = side * math.radians(13)
        coat_tail("Long coat tail", side * 0.15, root, body)
    cylinder("White neck", (0, 0, 1.565), 0.065, 0.16, M["face"], "JOKER", body)
    sphere("White painted face", (0, -0.006, 1.735), (0.132, 0.116, 0.172), M["face"], "JOKER", body, 32, 20)
    sphere("Red clown nose", (0, -0.127, 1.729), (0.037, 0.032, 0.034), M["nose"], "JOKER", body)
    for side in (-1, 1):
        sphere("Eye", (side * 0.047, -0.110, 1.778), (0.014, 0.009, 0.012), M["eye"], "JOKER", body, 16, 10)
        curve("Arched eyebrow", [(side * 0.025, -0.112, 1.805), (side * 0.048, -0.117, 1.817),
                                 (side * 0.072, -0.106, 1.806)], 0.007, M["eye"], "JOKER", body)
        sphere("Green side hair", (side * 0.122, 0.005, 1.755), (0.065, 0.105, 0.13), M["hair"], "JOKER", body)
        sphere("Green hair tuft", (side * 0.075, 0.015, 1.885), (0.075, 0.085, 0.07), M["hair"], "JOKER", body)
    sphere("Green back hair", (0, 0.075, 1.78), (0.12, 0.07, 0.13), M["hair"], "JOKER", body)
    sphere("Green crown", (0, 0.015, 1.895), (0.085, 0.085, 0.065), M["hair"], "JOKER", body)
    curve("Red painted smile", [(-0.070,-0.103,1.692), (-0.038,-0.121,1.676),
                                (0,-0.126,1.671), (0.038,-0.121,1.676), (0.070,-0.103,1.692)],
          0.008, M["nose"], "JOKER", body)
    for side in (-1, 1):
        shoulder = empty("Arm swing", "JOKER", (side * 0.285, 0, 1.43), body)
        sphere("Coat shoulder", (0, 0, -0.02), (0.10, 0.115, 0.12), M["purple"], "JOKER", shoulder)
        rod("Upper purple sleeve", (0,0,0), (0,0,-0.31), 0.078, M["purple"], "JOKER", shoulder)
        elbow = empty("Elbow bend", "JOKER", (0, 0, -0.31), shoulder)
        sphere("Elbow", (0,0,0), (0.078,0.078,0.08), M["purple"], "JOKER", elbow)
        rod("Lower purple sleeve", (0,0,0), (0,0,-0.28), 0.065, M["purple"], "JOKER", elbow)
        cylinder("White shirt cuff", (0,0,-0.285), 0.067, 0.07, M["shirt"], "JOKER", elbow)
        sphere("White gloved hand", (0,-0.005,-0.35), (0.061,0.050,0.085), M["face"], "JOKER", elbow)
        elbow.rotation_euler.x = math.radians(8)
        for frame in range(1, END + 1, 2):
            phase = (frame - 1) * math.tau / 36 + (0 if side == 1 else math.pi)
            shoulder.rotation_euler.x = math.radians(19 * math.sin(phase))
            shoulder.rotation_euler.z = side * math.radians(4)
            shoulder.keyframe_insert(data_path="rotation_euler", frame=frame)
        linear_keys(shoulder)
    legs = []
    for side in (-1, 1):
        upper = cylinder("Animated trouser thigh", (0,0,0), 0.086, 1, M["pants"], "JOKER", root)
        lower = cylinder("Animated trouser shin", (0,0,0), 0.070, 1, M["pants"], "JOKER", root)
        knee = sphere("Trouser knee", (0,0,0), (0.075,0.075,0.08), M["pants"], "JOKER", root)
        shoe = cube("Grounded leather shoe", (0,0,0), (0.17,0.32,0.12), M["shoe"], "JOKER", 0.045, root)
        legs.append((side, upper, lower, knee, shoe))
    for frame in range(1, END + 1):
        phase = (frame - 1) * math.tau / 36
        bob = 0.012 * math.cos(phase * 2)
        body.location.z = bob
        body.keyframe_insert(data_path="location", frame=frame)
        for side, upper, lower, knee_obj, shoe in legs:
            p = ((frame - 1) / 36 + (0 if side == -1 else 0.5)) % 1
            if p < 0.6:
                foot_y = -0.36 + 0.72 * p / 0.6
                ankle_z = 0.11
                pitch = 0
            else:
                t = (p - 0.6) / 0.4
                foot_y = 0.36 - 0.72 * (0.5 - 0.5 * math.cos(math.pi * t))
                ankle_z = 0.11 + 0.13 * math.sin(math.pi * t)
                pitch = math.radians(-7 * math.sin(math.pi * t))
            hip = Vector((side * 0.115, 0.025, 0.94 + bob))
            ankle = Vector((side * 0.115, foot_y, ankle_z))
            delta = ankle - hip
            distance = min(delta.length, 0.899)
            direction = delta.normalized()
            a = distance / 2
            h = math.sqrt(max(0, 0.45 * 0.45 - a * a))
            knee = hip + direction * a + Vector((0, direction.z, -direction.y)) * h
            for obj, start, end in ((upper, hip, knee), (lower, knee, ankle)):
                vec = end - start
                obj.location = (start + end) / 2
                obj.rotation_euler = vec.to_track_quat("Z", "Y").to_euler()
                obj.scale.z = vec.length
                obj.keyframe_insert(data_path="location", frame=frame)
                obj.keyframe_insert(data_path="rotation_euler", frame=frame)
                obj.keyframe_insert(data_path="scale", frame=frame)
            knee_obj.location = knee
            knee_obj.keyframe_insert(data_path="location", frame=frame)
            shoe.location = (ankle.x, ankle.y - 0.045, ankle.z - 0.05)
            shoe.rotation_euler.x = pitch
            shoe.keyframe_insert(data_path="location", frame=frame)
            shoe.keyframe_insert(data_path="rotation_euler", frame=frame)
    for obj in COLLECTIONS["JOKER"].objects:
        linear_keys(obj)
    root["asset_mode"] = "procedural-placeholder"
    root["replacement_path"] = "assets/joker.glb"


def import_replacement(root):
    path = OUT / "assets" / "joker.glb"
    if not path.exists():
        build_placeholder(root)
        return
    for obj in list(COLLECTIONS["JOKER"].objects):
        if obj != root:
            bpy.data.objects.remove(obj, do_unlink=True)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    imported = [obj for obj in bpy.data.objects if obj not in before]
    for obj in list(imported):
        if obj.type == "MESH" and not obj.name.startswith("node_"):
            imported.remove(obj)
            bpy.data.objects.remove(obj, do_unlink=True)
    for obj in imported:
        move_to(obj, "JOKER")
        loop_imported_action(obj)
    bpy.context.view_layer.update()
    points = []
    for obj in imported:
        if obj.type == "MESH":
            points.extend(obj.matrix_world @ Vector(corner) for corner in obj.bound_box)
    if points:
        low = Vector(tuple(min(p[i] for p in points) for i in range(3)))
        high = Vector(tuple(max(p[i] for p in points) for i in range(3)))
        factor = 1.88 / max(high.z - low.z, 0.001)
        centre = (low + high) / 2
        asset_root = empty("Imported Joker transform", "JOKER")
        for obj in imported:
            if obj.parent not in imported:
                obj.parent = asset_root
        asset_root.scale = (factor, factor, factor)
        asset_root.location = (-centre.x * factor, -centre.y * factor, -low.z * factor)
        asset_root.parent = root
    root["asset_mode"] = "imported-glb"
    root["replacement_path"] = str(path.relative_to(ROOT))


def build_character():
    root = empty("JOKER_ROOT_walk_toward_camera", "JOKER")
    import_replacement(root)
    for frame in range(1, END + 1):
        seconds = (frame - 1) / FPS
        root.location = (0.012 * math.sin(seconds * 1.7), -WALK_SPEED * seconds, 0)
        root.keyframe_insert(data_path="location", frame=frame)
    linear_keys(root)
    return root


def setup_camera_and_light(character):
    scene = bpy.context.scene
    target = empty("Camera look target", "RIG", (0, -0.02, 1.12), character)
    data = bpy.data.cameras.new("45mm eye-level tracking camera")
    camera = bpy.data.objects.new("CAMERA_backward_tracking", data)
    COLLECTIONS["RIG"].objects.link(camera)
    data.lens = 45
    data.sensor_width = 36
    data.clip_start = 0.08
    data.clip_end = 350
    data.dof.use_dof = True
    data.dof.focus_object = target
    data.dof.aperture_fstop = 9
    constraint = camera.constraints.new("TRACK_TO")
    constraint.target = target
    constraint.track_axis = "TRACK_NEGATIVE_Z"
    constraint.up_axis = "UP_Y"
    for frame in range(1, END + 1, 3):
        seconds = (frame - 1) / FPS
        camera.location = (0.035 * math.sin(seconds * 1.31) + 0.012 * math.sin(seconds * 3.7),
                           -WALK_SPEED * seconds - 6.65 + 0.025 * math.sin(seconds * 1.9),
                           1.55 + 0.012 * math.sin(seconds * 2.2))
        camera.keyframe_insert(data_path="location", frame=frame)
    linear_keys(camera)
    scene.camera = camera
    world = bpy.data.worlds.new("Soft grey blue daylight")
    world.use_nodes = True
    nodes = world.node_tree.nodes
    links = world.node_tree.links
    environment = nodes.new("ShaderNodeTexEnvironment")
    environment.image = bpy.data.images.load(str(OUT / "assets" / "daylight.hdr"))
    links.new(environment.outputs["Color"], nodes["Background"].inputs["Color"])
    nodes["Background"].inputs["Strength"].default_value = 0.7
    scene.world = world
    sun_data = bpy.data.lights.new("Warm hazy afternoon sun", "SUN")
    sun_data.energy = 2.2
    sun_data.angle = math.radians(4)
    sun_data.color = (1.0, 0.91, 0.78)
    sun = bpy.data.objects.new("Warm hazy afternoon sun", sun_data)
    COLLECTIONS["RIG"].objects.link(sun)
    sun.rotation_euler = Vector((0.55, 0.35, -0.76)).to_track_quat("-Z", "Y").to_euler()
    area_data = bpy.data.lights.new("Soft sky fill", "AREA")
    area_data.energy = 300
    area_data.shape = "DISK"
    area_data.size = 9
    area_data.color = (0.69, 0.80, 1.0)
    area = bpy.data.objects.new("Soft sky fill", area_data)
    COLLECTIONS["RIG"].objects.link(area)
    area.location = (0, -3, 8)
    area.rotation_euler = (Vector((0, 2, 1)) - area.location).to_track_quat("-Z", "Y").to_euler()


def configure_render(draft):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 24 if draft else 64
    scene.cycles.use_denoising = True
    scene.cycles.adaptive_threshold = 0.08 if draft else 0.035
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 3
    scene.render.resolution_x = 960 if draft else 1920
    scene.render.resolution_y = 540 if draft else 1080
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.fps = FPS
    scene.frame_start = 1
    scene.frame_end = END
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 1.15
    scene.render.filepath = str(OUT / "frames" / "joker-")
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.length_unit = "METERS"
    scene["description"] = "12 second eye-level backward tracking shot on a Tel Aviv inspired street"
    scene["duration_seconds"] = 12
    scene["character_forward"] = "negative Y, toward the retreating camera"
    scene["street_export_excludes"] = "JOKER and RIG collections"


def join_meshes(objects, name, parent=None):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.convert(target="MESH")
    bpy.ops.object.join()
    joined = bpy.context.object
    joined.name = name
    joined.parent = parent
    return joined


def export_street():
    static = [obj for obj in COLLECTIONS["STREET"].objects
              if obj.parent is None and obj.type in {"MESH", "CURVE", "FONT"}]
    if static:
        join_meshes(static, "Street architecture and road")
    roots = [obj for obj in COLLECTIONS["STREET"].objects if obj.type == "EMPTY"]
    for root in roots:
        parts = [obj for obj in root.children_recursive if obj.type in {"MESH", "CURVE", "FONT"}]
        if parts:
            join_meshes(parts, root.name + " mesh", root)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in COLLECTIONS["STREET"].objects:
        obj.select_set(True)
    if COLLECTIONS["STREET"].objects:
        bpy.context.view_layer.objects.active = next(iter(COLLECTIONS["STREET"].objects))
    bpy.ops.export_scene.gltf(filepath=str(OUT / "street.glb"), export_format="GLB",
                              use_selection=True, export_apply=True, export_animations=True)
    bpy.ops.object.select_all(action="DESELECT")


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--draft-stills", action="store_true")
    args = parser.parse_args(argv)
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for coll in list(bpy.data.collections):
        if coll.users == 0:
            bpy.data.collections.remove(coll)
    collection("STREET")
    collection("JOKER")
    collection("RIG")
    make_materials()
    build_street()
    build_buildings()
    street_furniture()
    build_vehicles()
    character = build_character()
    setup_camera_and_light(character)
    configure_render(args.draft_stills)
    scene = bpy.context.scene
    scene.frame_set(1)
    export_street()
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "scene.blend"))
    print("JOKER_STRET_GENERATED", len(COLLECTIONS["STREET"].objects), "street objects")
    if args.draft_stills:
        for frame in (1, 144, 288):
            scene.frame_set(frame)
            scene.render.filepath = str(DRAFT / f"frame-{frame:03d}.png")
            bpy.ops.render.render(write_still=True)
            print("JOKER_STREET_DRAFT", frame, scene.render.filepath, flush=True)
    print("JOKER_STREET_DONE", str(OUT), flush=True)


if __name__ == "__main__":
    main()
