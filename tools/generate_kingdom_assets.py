import bpy
import json
import math
from pathlib import Path
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "fresh-world" / "kingdom-assets"
OUT.mkdir(parents=True, exist_ok=True)

MATERIALS = {}


def material(name, color, metallic=0.0, roughness=0.55):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.diffuse_color = (*color, 1.0)
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    MATERIALS[name] = mat
    return mat


def palette():
    material("ivory", (0.83, 0.72, 0.52), roughness=0.82)
    material("plaster", (0.96, 0.86, 0.65), roughness=0.9)
    material("wood", (0.26, 0.105, 0.045), roughness=0.72)
    material("wood_light", (0.52, 0.27, 0.105), roughness=0.7)
    material("stone", (0.23, 0.29, 0.31), roughness=0.88)
    material("stone_light", (0.43, 0.49, 0.47), roughness=0.86)
    material("red", (0.68, 0.055, 0.045), roughness=0.48)
    material("red_light", (0.95, 0.19, 0.095), roughness=0.5)
    material("teal", (0.025, 0.34, 0.37), roughness=0.42)
    material("aqua", (0.08, 0.68, 0.7), roughness=0.4)
    material("purple", (0.25, 0.075, 0.34), roughness=0.48)
    material("violet", (0.48, 0.19, 0.58), roughness=0.48)
    material("gold", (0.95, 0.57, 0.075), metallic=0.72, roughness=0.27)
    material("gold_light", (1.0, 0.77, 0.2), metallic=0.62, roughness=0.3)
    material("cream", (1.0, 0.91, 0.66), roughness=0.62)
    material("white", (0.94, 0.96, 0.91), roughness=0.5)
    material("bread", (0.91, 0.49, 0.12), roughness=0.7)
    material("bread_light", (1.0, 0.69, 0.27), roughness=0.68)
    material("lettuce", (0.19, 0.55, 0.075), roughness=0.7)
    material("tomato", (0.8, 0.045, 0.025), roughness=0.48)
    material("meat", (0.24, 0.065, 0.025), roughness=0.64)
    material("roast", (0.62, 0.19, 0.035), roughness=0.5)
    material("bottle_green", (0.025, 0.29, 0.14), metallic=0.05, roughness=0.25)
    material("bottle_blue", (0.025, 0.25, 0.52), metallic=0.05, roughness=0.25)
    material("glass", (0.33, 0.72, 0.78), metallic=0.08, roughness=0.2)
    material("jewel_red", (0.65, 0.015, 0.045), metallic=0.28, roughness=0.2)
    material("jewel_blue", (0.015, 0.29, 0.72), metallic=0.25, roughness=0.2)


def finish(obj, name, mat):
    obj.name = name
    if mat:
        obj.data.materials.append(MATERIALS[mat] if isinstance(mat, str) else mat)
    return obj


def cube(name, loc, size, mat, bevel=0.0, rotation=None):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = finish(bpy.context.object, name, mat)
    obj.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if rotation:
        obj.rotation_euler = rotation
    if bevel:
        mod = obj.modifiers.new("Crafted edges", "BEVEL")
        mod.width = bevel
        mod.segments = 1
    return obj


def cylinder(name, loc, radius, depth, mat, vertices=16, radius2=None, rotation=None, bevel=0.0):
    if radius2 is None:
        bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth, location=loc)
    else:
        bpy.ops.mesh.primitive_cone_add(vertices=vertices, radius1=radius, radius2=radius2, depth=depth, location=loc)
    obj = finish(bpy.context.object, name, mat)
    if rotation:
        obj.rotation_euler = rotation
    if bevel:
        mod = obj.modifiers.new("Edge glint", "BEVEL")
        mod.width = bevel
        mod.segments = 1
    return obj


def sphere(name, loc, scale, mat, segments=12, rings=6):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings, radius=1, location=loc)
    obj = finish(bpy.context.object, name, mat)
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return obj


def torus(name, loc, major, minor, mat, rotation=None, major_segments=20, minor_segments=6):
    bpy.ops.mesh.primitive_torus_add(major_segments=major_segments, minor_segments=minor_segments, location=loc, major_radius=major, minor_radius=minor)
    obj = finish(bpy.context.object, name, mat)
    if rotation:
        obj.rotation_euler = rotation
    return obj


def mesh_object(name, verts, faces, mat):
    mesh = bpy.data.meshes.new(name + "Mesh")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    if mat:
        mesh.materials.append(MATERIALS[mat])
    return obj


def text(name, body, loc, size, mat="cream", rotation=(math.pi / 2, 0, 0), extrude=0.012):
    curve = bpy.data.curves.new(name + "Curve", "FONT")
    curve.body = body
    curve.align_x = "CENTER"
    curve.align_y = "CENTER"
    curve.size = size
    curve.extrude = extrude
    curve.bevel_depth = 0.003
    curve.bevel_resolution = 0
    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    obj.location = loc
    obj.rotation_euler = rotation
    curve.materials.append(MATERIALS[mat])
    return obj


def awning(accent, light):
    stripe_width = 0.5
    for index in range(8):
        x0 = -2.0 + index * stripe_width
        x1 = x0 + stripe_width
        verts = [
            (x0, -1.43, 2.27), (x1, -1.43, 2.27), (x1, 0.36, 2.61), (x0, 0.36, 2.61),
            (x0, -1.43, 2.23), (x1, -1.43, 2.23), (x1, 0.36, 2.57), (x0, 0.36, 2.57),
        ]
        faces = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
        mesh_object("Canopy stripe %02d" % index, verts, faces, accent if index % 2 == 0 else light)
        profile = [(x0, 2.27), (x1, 2.27)]
        for step in range(7):
            angle = math.pi * step / 6
            profile.append(((x0 + x1) / 2 + stripe_width / 2 * math.cos(angle), 2.27 - 0.15 * math.sin(angle)))
        n = len(profile)
        verts = [(x, -1.455, z) for x, z in profile] + [(x, -1.42, z) for x, z in profile]
        faces = [tuple(range(n)), tuple(range(n, 2 * n))]
        faces += [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)]
        mesh_object("Scalloped valance %02d" % index, verts, faces, accent if index % 2 == 0 else light)
    for x in (-1.88, 1.88):
        cylinder("Front turned post", (x, -1.25, 1.22), 0.047, 2.35, "wood", vertices=10)
        cylinder("Post collar", (x, -1.25, 0.29), 0.075, 0.12, "gold", vertices=10)
        sphere("Post finial", (x, -1.25, 2.43), (0.09, 0.09, 0.09), "gold", segments=10, rings=5)


def stall_shell(label, accent, light):
    cube("Foundation", (0, 0, 0.09), (4, 3, 0.18), "stone", 0.055)
    cube("Foundation inset", (0, -0.02, 0.2), (3.76, 2.76, 0.08), "stone_light", 0.025)
    cube("Back plaster wall", (0, 1.32, 1.44), (3.84, 0.32, 2.48), "plaster", 0.035)
    for x in (-1.87, 1.87):
        cube("Side half wall", (x, 0.55, 0.75), (0.22, 1.75, 1.08), "ivory", 0.025)
        cube("Corner timber", (x, 1.11, 1.46), (0.14, 0.16, 2.56), "wood", 0.015)
    for z in (0.38, 2.52):
        cube("Back timber rail", (0, 1.1, z), (3.78, 0.13, 0.13), "wood", 0.012)
    for x in (-1.25, 0, 1.25):
        cube("Wall inset", (x, 1.135, 1.48), (0.96, 0.06, 0.86), accent, 0.025)
        cube("Wall inset cap", (x, 1.085, 1.92), (1.05, 0.08, 0.07), "gold", 0.01)
    cube("Serving counter body", (0, -0.65, 0.79), (3.48, 0.76, 1.03), "wood_light", 0.04)
    for x in (-1.43, -0.72, 0, 0.72, 1.43):
        cube("Counter vertical plank", (x, -1.045, 0.79), (0.055, 0.035, 0.91), "wood", 0.007)
    cube("Counter colored panel", (0, -1.07, 0.86), (1.24, 0.045, 0.56), accent, 0.035)
    text("Counter monogram", label[0], (0, -1.102, 0.85), 0.38, "cream")
    cube("Counter stone top", (0, -0.66, 1.34), (3.68, 0.94, 0.16), "ivory", 0.045)
    cube("Rear display shelf", (0, 0.94, 1.08), (3.25, 0.5, 0.12), "wood", 0.025)
    cube("Rear display shelf lip", (0, 0.67, 1.13), (3.28, 0.06, 0.13), "gold", 0.01)
    awning(accent, light)
    cube("Sign bracket left", (-1.3, -1.37, 2.61), (0.09, 0.12, 0.53), "wood", 0.012)
    cube("Sign bracket right", (1.3, -1.37, 2.61), (0.09, 0.12, 0.53), "wood", 0.012)
    cube("Sign gold frame", (0, -1.4, 2.76), (2.82, 0.16, 0.48), "gold", 0.055)
    cube("Sign enamel", (0, -1.494, 2.76), (2.64, 0.035, 0.34), accent, 0.025)
    text("Shop name", label, (0, -1.52, 2.755), 0.29, "cream", extrude=0.009)
    for x in (-1.62, 1.62):
        cylinder("Lantern hanger", (x, 1.0, 2.24), 0.018, 0.3, "wood", vertices=8)
        cylinder("Lantern", (x, 1.0, 2.02), 0.13, 0.28, "gold_light", vertices=8, radius2=0.1)
        cylinder("Lantern cap", (x, 1.0, 2.19), 0.16, 0.06, "wood", vertices=8)


def burger(loc, scale=1.0):
    x, y, z = loc
    cylinder("Burger bottom bun", (x, y, z + 0.05 * scale), 0.28 * scale, 0.1 * scale, "bread", vertices=16, bevel=0.015 * scale)
    cylinder("Burger patty", (x, y, z + 0.135 * scale), 0.29 * scale, 0.085 * scale, "meat", vertices=16)
    cylinder("Burger cheese", (x, y, z + 0.19 * scale), 0.3 * scale, 0.035 * scale, "gold_light", vertices=8)
    cylinder("Burger lettuce", (x, y, z + 0.225 * scale), 0.305 * scale, 0.035 * scale, "lettuce", vertices=12)
    sphere("Burger top bun", (x, y, z + 0.29 * scale), (0.29 * scale, 0.29 * scale, 0.15 * scale), "bread_light")
    for dx, dy in ((-0.1, -0.08), (0.08, -0.11), (0, 0.04), (0.13, 0.05), (-0.13, 0.06)):
        sphere("Sesame seed", (x + dx * scale, y + dy * scale, z + 0.416 * scale), (0.018 * scale, 0.035 * scale, 0.009 * scale), "cream", segments=8, rings=4)


def hotdog(loc):
    x, y, z = loc
    cube("Hot dog tray", (x, y, z), (0.75, 0.38, 0.045), "cream", 0.025)
    sphere("Hot dog bun", (x, y, z + 0.11), (0.36, 0.16, 0.11), "bread_light")
    cylinder("Hot dog sausage", (x, y, z + 0.19), 0.065, 0.62, "tomato", vertices=12, rotation=(0, math.pi / 2, 0))
    for dx in (-0.2, -0.1, 0, 0.1, 0.2):
        torus("Mustard curl", (x + dx, y, z + 0.25), 0.045, 0.011, "gold_light", rotation=(math.pi / 2, 0, 0), major_segments=8, minor_segments=4)


def cup(loc, accent="red", scale=1.0):
    x, y, z = loc
    cylinder("Cup", (x, y, z + 0.16 * scale), 0.12 * scale, 0.32 * scale, accent, vertices=12, radius2=0.16 * scale)
    cylinder("Cup rim", (x, y, z + 0.325 * scale), 0.17 * scale, 0.045 * scale, "white", vertices=12)
    cylinder("Cup lid", (x, y, z + 0.355 * scale), 0.165 * scale, 0.035 * scale, "cream", vertices=12)
    cylinder("Straw", (x + 0.055 * scale, y, z + 0.51 * scale), 0.022 * scale, 0.32 * scale, "red_light", vertices=8, rotation=(0, 0.14, 0))
    cube("Cup badge", (x, y - 0.137 * scale, z + 0.18 * scale), (0.12 * scale, 0.018 * scale, 0.1 * scale), "cream", 0.01)


def bottle(loc, mat="bottle_green", scale=1.0):
    x, y, z = loc
    cylinder("Bottle body", (x, y, z + 0.2 * scale), 0.12 * scale, 0.4 * scale, mat, vertices=12, bevel=0.015 * scale)
    cylinder("Bottle shoulder", (x, y, z + 0.43 * scale), 0.12 * scale, 0.1 * scale, mat, vertices=12, radius2=0.055 * scale)
    cylinder("Bottle neck", (x, y, z + 0.54 * scale), 0.055 * scale, 0.16 * scale, mat, vertices=12)
    cylinder("Bottle cap", (x, y, z + 0.635 * scale), 0.061 * scale, 0.045 * scale, "gold", vertices=12)
    cylinder("Bottle label", (x, y, z + 0.22 * scale), 0.123 * scale, 0.16 * scale, "cream", vertices=12)
    cube("Bottle label mark", (x, y - 0.124 * scale, z + 0.22 * scale), (0.09 * scale, 0.012 * scale, 0.055 * scale), "teal", 0.005)


def food_stall():
    stall_shell("FOOD", "red", "cream")
    burger((-0.93, -0.7, 1.43), 1.2)
    hotdog((0.25, -0.74, 1.45))
    cup((1.22, -0.68, 1.43), "red", 0.9)
    for x in (-1.1, -0.55, 0, 0.55, 1.1):
        cylinder("Bread display", (x, 0.9, 1.25), 0.18, 0.18, "bread_light", vertices=12)
    cube("Menu board", (-1.22, 1.045, 1.46), (0.75, 0.08, 0.62), "wood", 0.02)
    text("Menu heading", "HOT", (-1.22, 0.994, 1.57), 0.17, "cream")
    text("Menu subline", "BITES", (-1.22, 0.992, 1.38), 0.12, "gold_light")


def drink_stall():
    stall_shell("DRINK", "teal", "white")
    for index, x in enumerate((-1.18, -0.58, 0.02)):
        bottle((x, -0.68, 1.43), "bottle_green" if index != 1 else "bottle_blue", 1.05)
    cup((0.72, -0.72, 1.43), "aqua", 1.05)
    cup((1.26, -0.66, 1.43), "teal", 0.88)
    for index, x in enumerate((-1.15, -0.72, -0.29, 0.14, 0.57, 1.0)):
        bottle((x, 0.89, 1.15), "bottle_blue" if index % 2 else "bottle_green", 0.68)
    cylinder("Drink barrel", (1.27, 0.63, 0.62), 0.36, 0.78, "wood_light", vertices=14)
    for z in (0.34, 0.86):
        torus("Barrel hoop", (1.27, 0.63, z), 0.36, 0.035, "stone", major_segments=14)
    cylinder("Barrel tap", (1.27, 0.235, 0.65), 0.045, 0.18, "gold", vertices=10, rotation=(math.pi / 2, 0, 0))
    text("Barrel letters", "POP", (1.27, 0.256, 0.65), 0.16, "cream")


def feast_stall():
    stall_shell("FEAST", "purple", "gold_light")
    cylinder("Feast platter", (-0.62, -0.69, 1.46), 0.55, 0.07, "gold", vertices=20)
    sphere("Roast chicken", (-0.62, -0.66, 1.72), (0.4, 0.28, 0.26), "roast", segments=16, rings=8)
    for side in (-1, 1):
        cylinder("Chicken drumstick", (-0.62 + side * 0.33, -0.69, 1.66), 0.085, 0.34, "roast", vertices=10, radius2=0.13, rotation=(0, side * 0.85, 0))
        sphere("Drumstick bone", (-0.62 + side * 0.46, -0.69, 1.78), (0.07, 0.065, 0.065), "cream", segments=10, rings=5)
    cylinder("Combo box", (0.55, -0.68, 1.68), 0.3, 0.48, "red", vertices=4, rotation=(0, 0, math.pi / 4))
    text("Combo box mark", "F", (0.55, -0.982, 1.72), 0.2, "cream")
    for x, angle in ((0.43, -0.22), (0.54, 0.03), (0.65, 0.2), (0.75, -0.08)):
        cylinder("Combo fries", (x, -0.68, 2.02), 0.035, 0.42, "gold_light", vertices=6, rotation=(0, angle, 0))
    cup((1.3, -0.65, 1.43), "purple", 0.9)
    for x in (-1.1, 0, 1.1):
        cylinder("Feast shelf plate", (x, 0.88, 1.18), 0.3, 0.05, "gold", vertices=16)
        sphere("Feast shelf bread", (x, 0.88, 1.29), (0.24, 0.17, 0.12), "bread_light")
    text("Feast wall motto", "ROYAL", (0, 1.083, 1.52), 0.22, "gold_light")
    text("Feast wall subline", "COMBO", (0, 1.08, 1.28), 0.15, "cream")


def crown():
    cylinder("Crown inner band", (0, 0, 0.145), 0.335, 0.19, "gold", vertices=20)
    torus("Crown lower rim", (0, 0, 0.065), 0.355, 0.04, "gold_light", major_segments=20)
    torus("Crown upper rim", (0, 0, 0.225), 0.355, 0.035, "gold_light", major_segments=20)
    for index in range(5):
        angle = math.radians(90 + index * 72)
        half = 0.235
        radial = Vector((math.cos(angle), math.sin(angle), 0))
        tangent = Vector((-math.sin(angle), math.cos(angle), 0))
        center = radial * 0.345
        left = center - tangent * 0.18
        right = center + tangent * 0.18
        tip = radial * 0.36 + Vector((0, 0, 0.5))
        verts = []
        for offset in (-0.035, 0.035):
            shift = radial * offset
            verts.extend([tuple(left + shift + Vector((0, 0, 0.19))), tuple(right + shift + Vector((0, 0, 0.19))), tuple(tip + shift)])
        obj = mesh_object("Crown point %d" % (index + 1), verts, [(0, 2, 1), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5)], "gold")
        bevel = obj.modifiers.new("Point edge glint", "BEVEL")
        bevel.width = 0.008
        bevel.segments = 1
        sphere("Crown point jewel %d" % (index + 1), tuple(radial * 0.39 + Vector((0, 0, 0.245))), (0.055, 0.055, 0.065), "jewel_red" if index % 2 == 0 else "jewel_blue", segments=10, rings=5)
        sphere("Crown tip %d" % (index + 1), tuple(tip), (0.038, 0.038, 0.038), "gold_light", segments=10, rings=5)


def convert_and_measure():
    bpy.ops.object.select_all(action="DESELECT")
    for obj in list(bpy.context.scene.objects):
        if obj.type in {"MESH", "FONT", "CURVE"}:
            obj.select_set(True)
    bpy.context.view_layer.objects.active = next(obj for obj in bpy.context.scene.objects if obj.type in {"MESH", "FONT", "CURVE"})
    bpy.ops.object.convert(target="MESH")
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    triangles = 0
    points = []
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH":
            continue
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        mesh.calc_loop_triangles()
        triangles += len(mesh.loop_triangles)
        points.extend(obj.matrix_world @ Vector(corner) for corner in obj.bound_box)
        evaluated.to_mesh_clear()
    minimum = [min(p[i] for p in points) for i in range(3)]
    maximum = [max(p[i] for p in points) for i in range(3)]
    dimensions = [maximum[i] - minimum[i] for i in range(3)]
    return triangles, dimensions, minimum, maximum


def normalize_size(target_width=None, target_height=None):
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    points = [obj.matrix_world @ Vector(corner) for obj in meshes for corner in obj.bound_box]
    width = max(p.x for p in points) - min(p.x for p in points)
    height = max(p.z for p in points) - min(p.z for p in points)
    factor = min(target_width / width if target_width else 100, target_height / height if target_height else 100)
    for obj in meshes:
        obj.location *= factor
        obj.scale *= factor
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)


def export_asset(key, builder, crown_asset=False):
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for data in list(bpy.data.meshes):
        if data.users == 0:
            bpy.data.meshes.remove(data)
    builder()
    if crown_asset:
        normalize_size(target_width=0.8, target_height=0.5)
    triangles, dimensions, minimum, maximum = convert_and_measure()
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene["asset_name"] = key
    scene["triangle_count"] = triangles
    scene["dimensions_m"] = dimensions
    scene["front_direction"] = "-Y"
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / (key + ".blend")))
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(filepath=str(OUT / (key + ".glb")), export_format="GLB", use_selection=True, export_apply=True, export_yup=True, export_materials="EXPORT", export_cameras=False, export_lights=False)
    return {"file": key + ".glb", "blend": key + ".blend", "triangles": triangles, "dimensions_m": [round(v, 4) for v in dimensions], "min_m": [round(v, 4) for v in minimum], "max_m": [round(v, 4) for v in maximum]}


def look_at(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def add_area(name, loc, energy, size, color, target=(0, 0, 0)):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.shape = "DISK"
    data.size = size
    data.color = color
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    obj.location = loc
    look_at(obj, target)


def preview():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    placements = [("kingdom-food", (-5, 0, 0)), ("kingdom-drink", (0, 0, 0)), ("kingdom-feast", (5, 0, 0))]
    for key, loc in placements:
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(OUT / (key + ".glb")))
        imported = set(bpy.data.objects) - before
        root = bpy.data.objects.new(key + " placement", None)
        bpy.context.collection.objects.link(root)
        root.location = loc
        for obj in imported:
            if obj.parent is None:
                obj.parent = root
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(OUT / "kingdom-crown.glb"))
    imported = set(bpy.data.objects) - before
    root = bpy.data.objects.new("Floating crown placement", None)
    bpy.context.collection.objects.link(root)
    root.location = (0, -3.4, 0.65)
    root.rotation_euler.z = math.radians(-12)
    for obj in imported:
        if obj.parent is None:
            obj.parent = root
    cube("Preview ground", (0, 0.4, -0.12), (22, 14, 0.2), "stone", 0.12)
    for x in (-5, 0, 5):
        cube("Display paving", (x, -0.1, -0.005), (4.5, 3.6, 0.08), "stone_light", 0.06)
    cylinder("Crown display shadow plinth", (0, -3.4, 0.04), 0.72, 0.08, "wood", vertices=32)
    text("Preview title", "KINGDOM MARKET", (0, 2.4, 0.025), 0.55, "gold_light", rotation=(0, 0, 0), extrude=0.005)
    world = bpy.data.worlds.new("Kingdom sky")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.11, 0.17, 0.22, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.55
    bpy.context.scene.world = world
    add_area("Warm key", (2, -8, 12), 2300, 8, (1.0, 0.82, 0.62), (0, 0, 1))
    add_area("Cool fill", (-9, -3, 7), 1700, 7, (0.58, 0.76, 1.0), (-2, 0, 1))
    add_area("Golden rim", (8, 5, 10), 2600, 6, (1.0, 0.68, 0.32), (2, 0, 1))
    camera_data = bpy.data.cameras.new("Preview camera")
    camera = bpy.data.objects.new("Preview camera", camera_data)
    bpy.context.collection.objects.link(camera)
    camera.location = (9.5, -19.5, 12.5)
    look_at(camera, (0, -0.1, 1.1))
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = 18.6
    scene = bpy.context.scene
    scene.camera = camera
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 48
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 1000
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(OUT / "kingdom-preview.png")
    scene.view_settings.view_transform = "AgX"
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "kingdom-preview.blend"))
    bpy.ops.render.render(write_still=True)


def main():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    palette()
    report = {}
    report["kingdom-food"] = export_asset("kingdom-food", food_stall)
    report["kingdom-drink"] = export_asset("kingdom-drink", drink_stall)
    report["kingdom-feast"] = export_asset("kingdom-feast", feast_stall)
    report["kingdom-crown"] = export_asset("kingdom-crown", crown, crown_asset=True)
    for key, data in report.items():
        if data["triangles"] >= 20000:
            raise RuntimeError(f"{key} exceeds triangle budget: {data['triangles']}")
    preview()
    (OUT / "asset-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("KINGDOM_ASSET_REPORT=" + json.dumps(report))


if __name__ == "__main__":
    main()
