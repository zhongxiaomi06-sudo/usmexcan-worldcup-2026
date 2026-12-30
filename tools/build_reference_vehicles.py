import bpy
import json
import math
import os
import struct
from mathutils import Vector

OUT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "build", "joker-street", "photoreal", "vehicles"))
os.makedirs(OUT, exist_ok=True)
bpy.context.preferences.filepaths.save_version = 0
PI = math.pi


def reset():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for datablocks in (bpy.data.meshes, bpy.data.curves, bpy.data.cameras, bpy.data.lights):
        for block in list(datablocks):
            if block.users == 0:
                datablocks.remove(block)
    for col in list(bpy.data.collections):
        if col.name != "Collection" and col.users == 0:
            bpy.data.collections.remove(col)
    base = bpy.data.collections.get("Collection")
    if base:
        base.name = "Asset"


def collection(name):
    col = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if col.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(col)
    return col


def move_to(obj, col):
    for old in list(obj.users_collection):
        old.objects.unlink(obj)
    col.objects.link(obj)


def finish(obj, name, mat=None, parent=None, col=None, smooth=False):
    obj.name = name
    if col:
        move_to(obj, col)
    if parent:
        obj.parent = parent
    if mat:
        obj.data.materials.append(mat)
    if smooth and obj.type == "MESH":
        for p in obj.data.polygons:
            p.use_smooth = True
    return obj


def material(name, color, metallic=0.0, roughness=0.4, coat=0.0, transmission=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Coat Weight"].default_value = coat
    bsdf.inputs["Coat Roughness"].default_value = 0.16
    bsdf.inputs["Transmission Weight"].default_value = transmission
    mat.diffuse_color = (*color, 1)
    return mat


def empty(name, loc=(0, 0, 0), parent=None, col=None):
    obj = bpy.data.objects.new(name, None)
    (col or bpy.context.scene.collection).objects.link(obj)
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = 0.18
    obj.location = loc
    if parent:
        obj.parent = parent
    return obj


def mesh(name, verts, faces, mat, parent=None, col=None, smooth=True):
    data = bpy.data.meshes.new(name + "_Mesh")
    data.from_pydata(verts, [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    (col or bpy.context.scene.collection).objects.link(obj)
    if parent:
        obj.parent = parent
    if mat:
        data.materials.append(mat)
    if smooth:
        for p in data.polygons:
            p.use_smooth = True
    return obj


def bevel(obj, width, segments=3):
    mod = obj.modifiers.new("Manufactured edge radii", "BEVEL")
    mod.width = width
    mod.segments = segments
    return mod


def cube(name, loc, dims, mat, parent=None, col=None, radius=0.0, smooth=True):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.object
    obj.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    finish(obj, name, mat, parent, col, smooth)
    if radius:
        bevel(obj, radius, 2)
    return obj


def sphere(name, loc, scale, mat, parent=None, col=None, segments=20, rings=10):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings, radius=1, location=loc)
    obj = bpy.context.object
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(obj, name, mat, parent, col, True)


def cylinder(name, a, b, radius, mat, parent=None, col=None, vertices=24):
    a, b = Vector(a), Vector(b)
    vec = b - a
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=vec.length, end_fill_type="NGON", location=(a + b) * 0.5)
    obj = bpy.context.object
    obj.rotation_euler = vec.to_track_quat("Z", "Y").to_euler()
    return finish(obj, name, mat, parent, col, True)


def torus(name, loc, major, minor, mat, parent=None, col=None, axis="Y", major_segments=64, minor_segments=12):
    bpy.ops.mesh.primitive_torus_add(major_segments=major_segments, minor_segments=minor_segments, location=loc, major_radius=major, minor_radius=minor)
    obj = bpy.context.object
    if axis == "Y":
        obj.rotation_euler[0] = PI / 2
    elif axis == "X":
        obj.rotation_euler[1] = PI / 2
    return finish(obj, name, mat, parent, col, True)


def tube(name, points, radius, mat, parent=None, col=None, cyclic=False, resolution=2):
    data = bpy.data.curves.new(name + "_Curve", "CURVE")
    data.dimensions = "3D"
    data.resolution_u = 12
    data.bevel_depth = radius
    data.bevel_resolution = resolution
    spline = data.splines.new("POLY")
    spline.points.add(len(points) - 1)
    for p, co in zip(spline.points, points):
        p.co = (*co, 1)
    spline.use_cyclic_u = cyclic
    obj = bpy.data.objects.new(name, data)
    (col or bpy.context.scene.collection).objects.link(obj)
    if parent:
        obj.parent = parent
    data.materials.append(mat)
    return obj


def rod(name, a, b, radius, mat, parent=None, col=None, vertices=20):
    return cylinder(name, a, b, radius, mat, parent, col, vertices)


def arc_band(name, center, radius, width, start, end, mat, parent, col, steps=48):
    verts, faces = [], []
    cx, cy, cz = center
    for i in range(steps + 1):
        t = start + (end - start) * i / steps
        for y in (-width / 2, width / 2):
            verts.append((cx + radius * math.cos(t), cy + y, cz + radius * math.sin(t)))
    for i in range(steps):
        faces.append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
    obj = mesh(name, verts, faces, mat, parent, col)
    solid = obj.modifiers.new("Pressed metal thickness", "SOLIDIFY")
    solid.thickness = 0.003
    return obj


def text_obj(name, body, loc, size, mat, parent, col, rear=False):
    data = bpy.data.curves.new(name + "_Font", "FONT")
    data.body = body
    data.align_x = "CENTER"
    data.align_y = "CENTER"
    data.size = size
    data.resolution_u = 3
    data.extrude = 0.0
    obj = bpy.data.objects.new(name, data)
    col.objects.link(obj)
    obj.location = loc
    obj.rotation_euler = (PI / 2, 0, -PI / 2 if rear else PI / 2)
    obj.parent = parent
    data.materials.append(mat)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.convert(target="MESH")
    return bpy.context.object


def make_materials():
    return {
        "paint": material("Pearl White Automotive Paint", (0.82, 0.86, 0.88), 0.32, 0.22, 0.65),
        "paint_teal": material("Deep Teal Bicycle Enamel", (0.025, 0.20, 0.19), 0.42, 0.25, 0.5),
        "rubber": material("Tire Rubber", (0.014, 0.018, 0.020), 0.0, 0.72),
        "tread": material("Tread Edge Rubber", (0.026, 0.030, 0.031), 0.0, 0.65),
        "glass": material("Smoked Blue Automotive Glass", (0.055, 0.12, 0.16), 0.28, 0.12, 0.55, 0.18),
        "chrome": material("Brushed Aluminum and Chrome", (0.58, 0.64, 0.68), 0.88, 0.22),
        "steel": material("Dark Structural Steel", (0.055, 0.065, 0.072), 0.78, 0.32),
        "black": material("Black Trim Polymer", (0.018, 0.023, 0.028), 0.05, 0.38),
        "fabric": material("Charcoal Saddle Fabric", (0.035, 0.042, 0.045), 0.0, 0.82),
        "lamp": material("Headlamp Prismatic Lens", (0.74, 0.88, 0.96), 0.25, 0.13, 0.65),
        "red": material("Red Tail Lamp Lens", (0.52, 0.012, 0.018), 0.22, 0.2, 0.6),
        "amber": material("Amber Reflector", (0.95, 0.26, 0.015), 0.15, 0.26),
        "plate": material("Warm White License Plate", (0.92, 0.86, 0.52), 0.12, 0.34),
        "plate_text": material("License Plate Lettering", (0.025, 0.035, 0.040), 0.0, 0.5),
        "basket": material("Basket Powder Coated Metal", (0.12, 0.16, 0.15), 0.65, 0.38),
    }


def body_loft(name, length, width, mats, root, col):
    half = length / 2
    stations = [
        (-1.0, 0.70, 0.48, 0.61), (-0.96, 0.90, 0.34, 0.77),
        (-0.82, 0.98, 0.30, 0.90), (-0.60, 1.00, 0.29, 0.94),
        (-0.25, 1.00, 0.29, 0.95), (0.15, 1.00, 0.29, 0.94),
        (0.55, 0.99, 0.30, 0.87), (0.82, 0.94, 0.33, 0.77),
        (0.96, 0.85, 0.40, 0.69), (1.0, 0.66, 0.47, 0.62),
    ]
    n = 32
    verts, faces = [], []
    for xn, wn, bottom, top in stations:
        mid, hh = (bottom + top) / 2, (top - bottom) / 2
        for j in range(n):
            t = 2 * PI * j / n
            c, s = math.cos(t), math.sin(t)
            y = width * 0.5 * wn * math.copysign(abs(c) ** 0.58, c)
            z = mid + hh * math.copysign(abs(s) ** 0.62, s)
            verts.append((xn * half, y, z))
    for i in range(len(stations) - 1):
        for j in range(n):
            faces.append((i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j))
    faces.extend([tuple(reversed(range(n))), tuple((len(stations) - 1) * n + j for j in range(n))])
    body = mesh(name, verts, faces, mats["paint"], root, col)
    for x in (-length * 0.294, length * 0.294):
        cutter = cylinder("Temporary wheel arch cutter", (x, -width, 0.335), (x, width, 0.335), 0.385, None, root, col, 64)
        bpy.context.view_layer.objects.active = body
        mod = body.modifiers.new("Sculpted wheel arch", "BOOLEAN")
        mod.operation = "DIFFERENCE"
        mod.solver = "EXACT"
        mod.object = cutter
        bpy.ops.object.modifier_apply(modifier=mod.name)
        bpy.data.objects.remove(cutter, do_unlink=True)
    bevel(body, 0.012, 2)
    return body


def surface_patch(name, grid, mat, parent, col, solid=0.0):
    verts = [v for row in grid for v in row]
    rows, cols = len(grid), len(grid[0])
    faces = []
    for i in range(rows - 1):
        for j in range(cols - 1):
            a = i * cols + j
            faces.append((a, a + 1, a + cols + 1, a + cols))
    obj = mesh(name, verts, faces, mat, parent, col)
    if solid:
        mod = obj.modifiers.new("Panel thickness", "SOLIDIFY")
        mod.thickness = solid
    return obj


def windshield(name, rear_top, rear_base, front_top, front_base, ztop, zbase, wtop, wbase, front, mat, root, col, inset=0.0):
    a, b = (front_top, front_base) if front else (rear_top, rear_base)
    sign = 1 if front else -1
    grid = []
    for i in range(7):
        v = 0.035 + inset + (0.93 - 2 * inset) * i / 6
        row = []
        for j in range(13):
            u = -0.97 + inset + (1.94 - 2 * inset) * j / 12
            width = wtop * (1 - v) + wbase * v
            x = a * (1 - v) + b * v + sign * (0.009 + 0.024 * (1 - u * u))
            z = ztop * (1 - v) + zbase * v + 0.018 * (1 - u * u)
            row.append((x, u * width, z))
        grid.append(row)
    return surface_patch(name, grid, mat, root, col, 0.004)


def cabin(config, mats, root, col):
    rb, rt, ft, fb = config["rb"], config["rt"], config["ft"], config["fb"]
    zb, zt = 0.91, config["roof"]
    wb, wt = config["width"] * 0.425, config["width"] * 0.355
    roof_grid = []
    for i in range(9):
        x = rt + (ft - rt) * i / 8
        row = []
        for j in range(13):
            u = -1 + 2 * j / 12
            row.append((x, u * wt, zt + 0.025 * (1 - u * u) + 0.012 * math.sin(PI * i / 8)))
        roof_grid.append(row)
    surface_patch("Roof_Curved_Painted_Panel", roof_grid, mats["paint"], root, col, 0.025)
    for side in (-1, 1):
        side_grid = []
        for i in range(5):
            v = i / 4
            row = []
            for j in range(17):
                x = rb + (fb - rb) * j / 16
                if x < rt:
                    top_x, top_z = rb, zb
                else:
                    top_x, top_z = x, zt
                low_z = zb
                high_z = zt if rt <= x <= ft else (zb + (zt - zb) * ((x - rb) / (rt - rb)) if x < rt else zb + (zt - zb) * ((fb - x) / (fb - ft)))
                high_z = max(zb, min(zt, high_z))
                z = low_z + (high_z - low_z) * v
                y = side * (wb * (1 - v) + wt * v)
                row.append((x, y, z))
            side_grid.append(row)
        surface_patch("Cabin_Side_%s" % side, side_grid, mats["paint"], root, col, 0.012)
        # Two contoured side windows, with an opaque B pillar between them.
        windows = [
            ("Front", -0.06, ft - 0.09, fb - 0.13),
            ("Rear", rt + 0.10, -0.15, rb + 0.16),
        ]
        for label, top_a, top_b, bottom_outer in windows:
            if label == "Front":
                bottom_a, bottom_b = -0.06, fb - 0.13
            else:
                bottom_a, bottom_b = rb + 0.15, -0.15
            grid = []
            for i in range(5):
                v = 0.12 + 0.74 * i / 4
                row = []
                for j in range(9):
                    u = j / 8
                    low_x = bottom_a * (1 - u) + bottom_b * u
                    high_x = top_a * (1 - u) + top_b * u
                    x = low_x * (1 - v) + high_x * v
                    y = side * (wb * (1 - v) + wt * v + 0.012)
                    z = zb * (1 - v) + zt * v
                    row.append((x, y, z))
                grid.append(row)
            surface_patch("%s_Side_Glass_%s" % (label, side), grid, mats["glass"], root, col, 0.004)
        tube("Window_Chrome_Surround_%s" % side, [(rb + 0.07, side * (wb + 0.014), zb + 0.07), (rt + 0.06, side * (wt + 0.014), zt - 0.055), (ft - 0.055, side * (wt + 0.014), zt - 0.055), (fb - 0.07, side * (wb + 0.014), zb + 0.07)], 0.012, mats["chrome"], root, col, True)
        rod("B_Pillar_%s" % side, (-0.105, side * (wb + 0.018), zb + 0.06), (-0.105, side * (wt + 0.018), zt - 0.03), 0.035, mats["black"], root, col)
    windshield("Front_Windshield", rt, rb, ft, fb, zt, zb, wt, wb, True, mats["glass"], root, col, 0.025)
    windshield("Rear_Windshield", rt, rb, ft, fb, zt, zb, wt, wb, False, mats["glass"], root, col, 0.025)
    # Cowl and rear parcel shelf visually connect glass to the lower body.
    for x, label in ((fb, "Cowl"), (rb, "Rear_Parcel_Shelf")):
        cube(label, (x, 0, zb - 0.005), (0.12, wb * 1.93, 0.055), mats["paint"], root, col, 0.025)


def car_wheel(label, x, y, mats, root, col):
    pivot = empty(label + "_Pivot", (x, y, 0.335), root, col)
    pivot["purpose"] = "Independent wheel spin and steering attachment; axle local Y in Blender, exported Y-up by glTF"
    torus(label + "_Tire", (0, 0, 0), 0.258, 0.075, mats["rubber"], pivot, col, major_segments=44, minor_segments=10)
    # Circumferential grooves and sidewall shoulder rings remain geometry.
    for yy in (-0.054, 0.054):
        torus(label + "_Sidewall_Ridge", (0, yy, 0), 0.274, 0.005, mats["tread"], pivot, col, major_segments=40, minor_segments=6)
    out = 0.078 if y > 0 else -0.078
    cylinder(label + "_Rim_Barrel", (0, -0.065, 0), (0, 0.065, 0), 0.218, mats["steel"], pivot, col, 32)
    torus(label + "_Rim_Lip", (0, out, 0), 0.205, 0.016, mats["chrome"], pivot, col, major_segments=40, minor_segments=8)
    cylinder(label + "_Brake_Disc", (0, out * 0.77, 0), (0, out * 0.90, 0), 0.155, mats["steel"], pivot, col, 32)
    for k in range(5):
        t = 2 * PI * k / 5
        a = (0.052 * math.cos(t), out, 0.052 * math.sin(t))
        b = (0.192 * math.cos(t + 0.14), out, 0.192 * math.sin(t + 0.14))
        rod(label + "_Alloy_Spoke_%02d" % k, a, b, 0.023, mats["chrome"], pivot, col, 12)
    cylinder(label + "_Hub", (0, out - 0.014, 0), (0, out + 0.018, 0), 0.058, mats["chrome"], pivot, col, 32)
    for k in range(5):
        t = 2 * PI * k / 5
        sphere(label + "_Lug_%02d" % k, (0.038 * math.cos(t), out + (0.020 if y > 0 else -0.020), 0.038 * math.sin(t)), (0.008, 0.006, 0.008), mats["steel"], pivot, col, 12, 8)
    return pivot


def add_car_details(config, mats, root, col):
    L, W = config["length"], config["width"]
    front, rear = L / 2, -L / 2
    # Dark lower intakes, chrome grille slats and a three-pointed generic emblem.
    cube("Front_Grille_Recess", (front + 0.006, 0, 0.56), (0.035, W * 0.48, 0.205), mats["black"], root, col, 0.065)
    for z in (0.51, 0.56, 0.61):
        rod("Front_Grille_Chrome_Slat", (front + 0.028, -W * 0.205, z), (front + 0.028, W * 0.205, z), 0.008, mats["chrome"], root, col, 12)
    torus("Front_Emblem_Ring", (front + 0.045, 0, 0.575), 0.048, 0.006, mats["chrome"], root, col, axis="X", major_segments=32, minor_segments=8)
    for k in range(3):
        t = 2 * PI * k / 3 + PI / 2
        rod("Front_Emblem_Spoke", (front + 0.048, 0, 0.575), (front + 0.048, 0.043 * math.cos(t), 0.575 + 0.043 * math.sin(t)), 0.004, mats["chrome"], root, col, 8)
    cube("Lower_Bumper_Intake", (front - 0.002, 0, 0.395), (0.045, W * 0.61, 0.09), mats["black"], root, col, 0.03)
    for side in (-1, 1):
        sphere("Headlamp_Dark_Housing", (front - 0.120, side * W * 0.32, 0.695), (0.030, 0.235, 0.085), mats["black"], root, col)
        sphere("Headlamp_Lens", (front - 0.090, side * W * 0.32, 0.700), (0.022, 0.213, 0.065), mats["lamp"], root, col)
        for yy in (-0.085, 0.065):
            sphere("Headlamp_Projector", (front - 0.067, side * W * 0.32 + yy, 0.703), (0.010, 0.046, 0.042), mats["chrome"], root, col, 16, 8)
        cube("Front_DRL", (front - 0.060, side * W * 0.32, 0.655), (0.014, 0.29, 0.014), mats["lamp"], root, col, 0.006)
        sphere("Tail_Lamp_Housing", (rear + 0.090, side * W * 0.32, 0.71), (0.035, 0.22, 0.10), mats["red"], root, col)
        sphere("Tail_Lamp_Reverse_Lens", (rear + 0.055, side * W * 0.31, 0.70), (0.015, 0.075, 0.040), mats["lamp"], root, col, 16, 8)
        cube("Side_Sill_Trim", (0, side * (W * 0.5 + 0.006), 0.335), (L * 0.51, 0.035, 0.055), mats["black"], root, col, 0.018)
        # Door shut lines follow the curved side rather than rectangular body panels.
        for x in (-0.13, config["rb"] + 0.05, config["fb"] - 0.07):
            tube("Door_Shut_Line", [(x, side * (W * 0.502), 0.88), (x - 0.025, side * (W * 0.507), 0.68), (x - 0.015, side * (W * 0.505), 0.42)], 0.004, mats["black"], root, col, resolution=2)
        tube("Beltline_Trim", [(config["rb"], side * (W * 0.504), 0.90), (0, side * (W * 0.507), 0.91), (config["fb"], side * (W * 0.50), 0.88)], 0.008, mats["chrome"], root, col)
        for x in (-0.50, 0.45):
            cube("Door_Handle_Recess", (x, side * (W * 0.511), 0.81), (0.20, 0.016, 0.047), mats["black"], root, col, 0.018)
            cube("Body_Color_Door_Handle", (x + 0.008, side * (W * 0.525), 0.817), (0.15, 0.025, 0.026), mats["paint"], root, col, 0.012)
        rod("Mirror_Stem", (config["fb"] - 0.25, side * (W * 0.44), 0.99), (config["fb"] - 0.22, side * (W * 0.57), 1.035), 0.022, mats["black"], root, col)
        sphere("Body_Color_Mirror", (config["fb"] - 0.20, side * (W * 0.60), 1.055), (0.13, 0.09, 0.065), mats["paint"], root, col)
        sphere("Mirror_Glass", (config["fb"] - 0.275, side * (W * 0.60), 1.055), (0.018, 0.073, 0.048), mats["glass"], root, col)
        cube("Side_Indicator", (config["fb"] + 0.10, side * (W * 0.50), 0.78), (0.09, 0.015, 0.028), mats["amber"], root, col, 0.01)
    # Hood and trunk/hatch panel seams.
    for side in (-1, 1):
        tube("Hood_Seam", [(config["fb"] + 0.03, side * W * 0.32, 0.92), (front - 0.35, side * W * 0.31, 0.78), (front - 0.08, side * W * 0.28, 0.70)], 0.004, mats["black"], root, col)
    cube("Rear_License_Plate_Recess", (rear - 0.035, 0, 0.54), (0.03, 0.53, 0.16), mats["black"], root, col, 0.025)
    for is_rear, x, z in ((False, front + 0.053, 0.43), (True, rear - 0.058, 0.55)):
        cube("Rear_Plate" if is_rear else "Front_Plate", (x, 0, z), (0.014, 0.43, 0.105), mats["plate"], root, col, 0.008)
        text_obj("Plate_Letters", "CITY 26", (x + (-0.009 if is_rear else 0.009), 0, z), 0.055, mats["plate_text"], root, col, is_rear)
    cube("Rear_Chrome_Garnish", (rear - 0.045, 0, 0.73), (0.02, W * 0.50, 0.025), mats["chrome"], root, col, 0.009)
    rod("Exhaust_Outlet", (rear + 0.10, -W * 0.31, 0.30), (rear - 0.07, -W * 0.31, 0.30), 0.035, mats["chrome"], root, col, 24)


def build_car(config, mats):
    reset()
    col = collection(config["name"])
    root = empty(config["name"] + "_Root", col=col)
    root["vehicle_type"] = config["kind"]
    root["units"] = "meters"
    root["forward_axis_blender"] = "+X"
    root["rideable"] = True
    body_loft("Continuous_Sculpted_Body_With_Wheel_Arches", config["length"], config["width"], mats, root, col)
    cabin(config, mats, root, col)
    wb = config["wheelbase"] / 2
    for axle, x in (("Front", wb), ("Rear", -wb)):
        for side, y in (("L", config["width"] * 0.49), ("R", -config["width"] * 0.49)):
            car_wheel(axle + "_" + side + "_Wheel", x, y, mats, root, col)
    add_car_details(config, mats, root, col)
    return root, col


def bicycle_wheel(label, x, mats, root, col):
    pivot = empty(label + "_Wheel_Pivot", (x, 0, 0.355), root, col)
    pivot["purpose"] = "Independent bicycle wheel rotation around local axle"
    torus(label + "_Tire", (0, 0, 0), 0.309, 0.032, mats["rubber"], pivot, col, major_segments=80, minor_segments=12)
    torus(label + "_Rim", (0, 0, 0), 0.288, 0.011, mats["chrome"], pivot, col, major_segments=80, minor_segments=8)
    for y in (-0.028, 0.028):
        torus(label + "_Sidewall_Line", (0, y, 0), 0.316, 0.003, mats["tread"], pivot, col, major_segments=80, minor_segments=6)
    cylinder(label + "_Hub", (0, -0.058, 0), (0, 0.058, 0), 0.026, mats["chrome"], pivot, col, 24)
    for k in range(28):
        t = 2 * PI * k / 28
        y = 0.023 if k % 2 else -0.023
        a = (0.023 * math.cos(t + 0.35), y, 0.023 * math.sin(t + 0.35))
        b = (0.280 * math.cos(t), 0, 0.280 * math.sin(t))
        rod(label + "_Spoke_%02d" % k, a, b, 0.0018, mats["chrome"], pivot, col, 6)
    for side in (-1, 1):
        cylinder(label + "_Axle_Nut", (0, side * 0.058, 0), (0, side * 0.073, 0), 0.013, mats["steel"], pivot, col, 12)
    return pivot


def build_bicycle(mats):
    reset()
    col = collection("City_Bicycle")
    root = empty("Rideable_Bicycle_Root", col=col)
    root["rideable"] = True
    root["units"] = "meters"
    root["forward_axis_blender"] = "+X"
    root["asset_notes"] = "No rider. Wheel pivots and steering pivot are separate; pedal cadence and steering animation are not authored."
    rear = bicycle_wheel("Rear", -0.56, mats, root, col)
    front = bicycle_wheel("Front", 0.56, mats, root, col)
    steering = empty("Steering_Pivot", (0.40, 0, 0.82), root, col)
    steering["purpose"] = "Fork, front wheel and handlebar steering attachment; no animation clip included"
    front.parent = steering
    front.location = (0.16, 0, -0.465)
    bb = (-0.15, 0, 0.34)
    seat = (-0.29, 0, 0.82)
    head_low = (0.38, 0, 0.72)
    head_high = (0.43, 0, 0.93)
    # Double rear triangle and a gently dropped city-bike top tube.
    for side in (-1, 1):
        y = side * 0.045
        rod("Chainstay", (-0.56, y, 0.355), (-0.15, y, 0.34), 0.013, mats["paint_teal"], root, col)
        rod("Seatstay", (-0.56, y, 0.355), (-0.29, y * 0.55, 0.80), 0.011, mats["paint_teal"], root, col)
    rod("Seat_Tube", bb, seat, 0.019, mats["paint_teal"], root, col)
    rod("Down_Tube", bb, head_low, 0.023, mats["paint_teal"], root, col)
    tube("Curved_Step_Through_Top_Tube", [(-0.27, 0, 0.76), (-0.13, 0, 0.65), (0.12, 0, 0.65), (0.31, 0, 0.77), (0.42, 0, 0.90)], 0.017, mats["paint_teal"], root, col)
    rod("Head_Tube", head_low, head_high, 0.026, mats["paint_teal"], root, col)
    for z in (0.75, 0.90):
        torus("Headset_Ring", (0.40, 0, z), 0.027, 0.006, mats["chrome"], root, col, axis="Z", major_segments=32, minor_segments=8)
    # Fork is parented to steering, with coordinates relative to its pivot.
    for side in (-1, 1):
        tube("Front_Fork", [(0.015, side * 0.043, 0.07), (0.045, side * 0.050, -0.18), (0.16, side * 0.052, -0.465)], 0.013, mats["paint_teal"], steering, col)
    rod("Handlebar_Stem", (0.015, 0, 0.075), (0.07, 0, 0.265), 0.018, mats["chrome"], steering, col)
    tube("Swept_City_Handlebar", [(0.02, -0.32, 0.25), (0.09, -0.24, 0.28), (0.10, 0, 0.29), (0.09, 0.24, 0.28), (0.02, 0.32, 0.25)], 0.012, mats["chrome"], steering, col)
    for side in (-1, 1):
        rod("Ergonomic_Grip", (0.02, side * 0.32, 0.25), (0.035, side * 0.235, 0.27), 0.019, mats["fabric"], steering, col)
        rod("Brake_Lever", (0.025, side * 0.22, 0.26), (-0.025, side * 0.18, 0.22), 0.007, mats["chrome"], steering, col)
    rod("Seatpost", (-0.29, 0, 0.78), (-0.31, 0, 0.94), 0.014, mats["chrome"], root, col)
    sphere("Saddle_Fabric_Cushion", (-0.33, 0, 0.975), (0.16, 0.105, 0.038), mats["fabric"], root, col)
    sphere("Saddle_Nose", (-0.19, 0, 0.965), (0.09, 0.046, 0.026), mats["fabric"], root, col, 24, 12)
    for side in (-1, 1):
        tube("Saddle_Rail", [(-0.43, side * 0.045, 0.94), (-0.28, side * 0.035, 0.91), (-0.19, side * 0.025, 0.94)], 0.004, mats["chrome"], root, col)
    # Drivetrain, chain, crank arms and platform pedals.
    torus("Chainring", (-0.15, -0.065, 0.34), 0.092, 0.008, mats["chrome"], root, col, major_segments=56, minor_segments=8)
    cylinder("Bottom_Bracket_Axle", (-0.15, -0.095, 0.34), (-0.15, 0.095, 0.34), 0.018, mats["steel"], root, col)
    torus("Rear_Sprocket", (-0.56, -0.064, 0.355), 0.044, 0.006, mats["steel"], root, col, major_segments=40, minor_segments=8)
    chain_points = []
    # Closed capsule chain path around the two sprockets in the XZ plane.
    for i in range(24):
        t = PI / 2 + PI * i / 23
        chain_points.append((-0.15 + 0.102 * math.cos(t), -0.073, 0.34 + 0.102 * math.sin(t)))
    for i in range(24):
        t = -PI / 2 + PI * i / 23
        chain_points.append((-0.56 + 0.052 * math.cos(t), -0.073, 0.355 + 0.052 * math.sin(t)))
    tube("Continuous_Drive_Chain", chain_points, 0.0055, mats["steel"], root, col, True, 2)
    for side in (-1, 1):
        a = (-0.15, side * 0.10, 0.34)
        b = (-0.15 + side * 0.12, side * 0.10, 0.34 - side * 0.10)
        rod("Crank_Arm", a, b, 0.012, mats["chrome"], root, col)
        pedal = cube("Platform_Pedal", (b[0], side * 0.155, b[2]), (0.095, 0.075, 0.022), mats["black"], root, col, 0.007)
        cube("Pedal_Reflector", (b[0] + 0.049, side * 0.155, b[2]), (0.008, 0.052, 0.012), mats["amber"], root, col, 0.003)
    # Full fenders and stays.
    for x, label in ((-0.56, "Rear"), (0.56, "Front")):
        arc_band(label + "_Fender", (x, 0, 0.355), 0.365, 0.060, 0.08, PI - 0.08, mats["paint_teal"], root, col)
        for side in (-1, 1):
            rod(label + "_Fender_Stay", (x, side * 0.05, 0.355), (x - 0.27, side * 0.036, 0.58), 0.003, mats["chrome"], root, col, 8)
    # Open wire basket: base, rim and individual vertical/horizontal wires.
    bx, bz = 0.69, 0.99
    for z, sx, sy in ((0.84, 0.26, 0.29), (1.08, 0.34, 0.38)):
        tube("Basket_Rim", [(bx - sx / 2, -sy / 2, z), (bx + sx / 2, -sy / 2, z), (bx + sx / 2, sy / 2, z), (bx - sx / 2, sy / 2, z)], 0.006, mats["basket"], root, col, True)
    for i in range(7):
        u = -1 + 2 * i / 6
        tube("Basket_Front_Back_Wire", [(bx + u * 0.13, -0.145, 0.84), (bx + u * 0.17, -0.19, 1.08)], 0.0026, mats["basket"], root, col, resolution=1)
        tube("Basket_Front_Back_Wire", [(bx + u * 0.13, 0.145, 0.84), (bx + u * 0.17, 0.19, 1.08)], 0.0026, mats["basket"], root, col, resolution=1)
    for i in range(7):
        u = -1 + 2 * i / 6
        tube("Basket_Side_Wire", [(bx - 0.13, u * 0.145, 0.84), (bx - 0.17, u * 0.19, 1.08)], 0.0026, mats["basket"], root, col, resolution=1)
        tube("Basket_Side_Wire", [(bx + 0.13, u * 0.145, 0.84), (bx + 0.17, u * 0.19, 1.08)], 0.0026, mats["basket"], root, col, resolution=1)
    for z in (0.90, 0.96, 1.02):
        sx = 0.26 + (z - 0.84) * 0.08 / 0.24
        sy = 0.29 + (z - 0.84) * 0.09 / 0.24
        tube("Basket_Horizontal_Weave", [(bx - sx / 2, -sy / 2, z), (bx + sx / 2, -sy / 2, z), (bx + sx / 2, sy / 2, z), (bx - sx / 2, sy / 2, z)], 0.0024, mats["basket"], root, col, True, 1)
    for y in (-0.12, 0, 0.12):
        rod("Basket_Base_Wire", (bx - 0.13, y, 0.84), (bx + 0.13, y, 0.84), 0.003, mats["basket"], root, col, 8)
    # Brake calipers and clearly routed flexible cables.
    for x, label in ((-0.56, "Rear"), (0.56, "Front")):
        for side in (-1, 1):
            rod(label + "_Brake_Caliper", (x - 0.05, side * 0.06, 0.63), (x + 0.05, side * 0.06, 0.63), 0.008, mats["chrome"], root, col)
            cube(label + "_Brake_Pad", (x, side * 0.035, 0.625), (0.035, 0.016, 0.018), mats["rubber"], root, col, 0.004)
    tube("Front_Brake_Cable", [(0.46, -0.19, 1.08), (0.58, -0.17, 0.99), (0.48, -0.12, 0.82), (0.51, -0.07, 0.66)], 0.0032, mats["black"], root, col)
    tube("Rear_Brake_Cable", [(0.46, 0.19, 1.08), (0.30, 0.08, 0.92), (-0.10, 0.035, 0.73), (-0.38, 0.04, 0.76), (-0.56, 0.06, 0.65)], 0.0032, mats["black"], root, col)
    # Rear rack, kickstand, bell and lamps complete the city-bike equipment.
    tube("Rear_Rack_Perimeter", [(-0.83, -0.15, 0.75), (-0.34, -0.15, 0.75), (-0.34, 0.15, 0.75), (-0.83, 0.15, 0.75)], 0.007, mats["steel"], root, col, True)
    for y in (-0.10, 0, 0.10):
        rod("Rear_Rack_Slat", (-0.81, y, 0.75), (-0.35, y, 0.75), 0.004, mats["steel"], root, col, 10)
    for side in (-1, 1):
        rod("Rear_Rack_Stay", (-0.56, side * 0.05, 0.37), (-0.77, side * 0.13, 0.75), 0.005, mats["steel"], root, col)
    rod("Kickstand", (-0.20, 0.04, 0.34), (-0.33, 0.18, 0.035), 0.007, mats["steel"], root, col)
    sphere("Handlebar_Bell", (0.49, 0.13, 1.11), (0.031, 0.031, 0.019), mats["chrome"], root, col, 24, 12)
    sphere("Front_Lamp_Housing", (0.86, 0, 0.85), (0.040, 0.035, 0.035), mats["black"], root, col, 24, 12)
    sphere("Front_Lamp_Lens", (0.895, 0, 0.85), (0.012, 0.029, 0.029), mats["lamp"], root, col, 24, 12)
    cube("Rear_Reflector", (-0.85, 0, 0.72), (0.016, 0.06, 0.035), mats["red"], root, col, 0.007)
    return root, col


def select_collection(col):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in col.all_objects:
        obj.select_set(True)
    if col.all_objects:
        bpy.context.view_layer.objects.active = col.all_objects[0]


def mesh_triangles():
    deps = bpy.context.evaluated_depsgraph_get()
    total = 0
    for obj in bpy.context.scene.objects:
        if obj.type in {"MESH", "CURVE", "FONT"}:
            ev = obj.evaluated_get(deps)
            data = ev.to_mesh()
            data.calc_loop_triangles()
            total += len(data.loop_triangles)
            ev.to_mesh_clear()
    return total


def dimensions(root):
    deps = bpy.context.evaluated_depsgraph_get()
    points = []
    for obj in root.children_recursive:
        if obj.type in {"MESH", "CURVE", "FONT"}:
            ev = obj.evaluated_get(deps)
            data = ev.to_mesh()
            for vertex in data.vertices:
                points.append(ev.matrix_world @ vertex.co)
            ev.to_mesh_clear()
    lo = Vector(tuple(min(p[i] for p in points) for i in range(3)))
    hi = Vector(tuple(max(p[i] for p in points) for i in range(3)))
    return [round(v, 4) for v in (hi - lo)]


def save_export(root, col, filename):
    select_collection(col)
    path = os.path.join(OUT, filename)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, filename.replace(".glb", ".blend")))
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_yup=True, export_apply=True, export_animations=False, export_extras=True, export_cameras=False, export_lights=False)
    return path


def glb_stats(path):
    with open(path, "rb") as f:
        header = f.read(12)
        magic, version, total = struct.unpack("<4sII", header)
        chunk_len, chunk_type = struct.unpack("<I4s", f.read(8))
        doc = json.loads(f.read(chunk_len).decode("utf-8"))
    triangles = 0
    for m in doc.get("meshes", []):
        for p in m.get("primitives", []):
            if "indices" in p:
                triangles += doc["accessors"][p["indices"]]["count"] // 3
            else:
                triangles += doc["accessors"][p["attributes"]["POSITION"]]["count"] // 3
    return {
        "file": os.path.basename(path),
        "bytes": os.path.getsize(path),
        "mib": round(os.path.getsize(path) / 1048576, 3),
        "triangles": triangles,
        "node_count": len(doc.get("nodes", [])),
        "nodes": [n.get("name", "unnamed") for n in doc.get("nodes", [])],
        "material_count": len(doc.get("materials", [])),
        "materials": [m.get("name", "unnamed") for m in doc.get("materials", [])],
        "mesh_count": len(doc.get("meshes", [])),
        "animation_count": len(doc.get("animations", [])),
        "up_axis": "Y",
        "units": "meters",
        "glb_header_valid": magic == b"glTF" and version == 2 and total == os.path.getsize(path),
    }


def add_area(name, loc, energy, size, color=(1, 1, 1), target=(0, 0, 0)):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.shape = "DISK"
    data.size = size
    data.color = color
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = loc
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()
    return obj


def studio(paths):
    reset()
    col = collection("Studio_Assets")
    placements = [(-2.40, 1.50, 0, -8), (2.05, 1.65, 0, -8), (0.05, -2.45, -0.019, -14)]
    for path, (x, y, z, deg) in zip(paths, placements):
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=path)
        imported = set(bpy.data.objects) - before
        roots = [o for o in imported if o.parent is None]
        for obj in imported:
            move_to(obj, col)
        for root in roots:
            root.location = (x, y, z)
            root.rotation_euler[2] += math.radians(deg)
    ground_mat = material("Studio Warm Gray", (0.20, 0.225, 0.24), 0.05, 0.62)
    cube("Studio_Ground", (0, 0, -0.055), (30, 30, 0.10), ground_mat, radius=0.04)
    add_area("Key_Softbox", (1, -4, 8), 2100, 6.0, (1.0, 0.92, 0.82), (0, 0, 0.5))
    add_area("Fill_Softbox", (-5, -1, 5), 1600, 5.0, (0.78, 0.88, 1.0), (0, 0, 0.7))
    add_area("Rim_Softbox", (2, 6, 7), 2400, 5.0, (1.0, 1.0, 1.0), (0, 0, 0.7))
    world = bpy.data.worlds.new("Neutral Studio World")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.32, 0.38, 0.44, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.45
    bpy.context.scene.world = world
    cam_data = bpy.data.cameras.new("Preview_Camera")
    cam = bpy.data.objects.new("Preview_Camera", cam_data)
    bpy.context.scene.collection.objects.link(cam)
    cam.location = (8.8, -12.5, 8.0)
    target = Vector((0, 0.25, 0.65))
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = 11.5
    bpy.context.scene.camera = cam
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 48
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 1800
    scene.render.resolution_y = 1150
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "AgX"
    scene.render.filepath = os.path.join(OUT, "preview.png")
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "vehicles_preview.blend"))
    bpy.ops.render.render(write_still=True)


def main():
    mats = make_materials()
    specs = []
    root, col = build_bicycle(mats)
    dims = dimensions(root)
    tris = mesh_triangles()
    path = save_export(root, col, "city_bicycle.glb")
    specs.append((path, dims, tris, "No rider or pedaling animation. Main Agent must author wheel rotation, steering and pedal cadence if rideable behavior is required; verify avatar seat/contact placement separately."))
    for cfg, filename in [
        ({"name": "White_Sedan", "kind": "three_box_sedan", "length": 4.55, "width": 1.80, "wheelbase": 2.68, "rb": -1.43, "rt": -0.72, "ft": 0.43, "fb": 1.05, "roof": 1.43}, "white_sedan.glb"),
        ({"name": "White_Hatchback", "kind": "two_box_hatchback", "length": 4.08, "width": 1.76, "wheelbase": 2.46, "rb": -1.61, "rt": -0.97, "ft": 0.43, "fb": 1.00, "roof": 1.48}, "white_hatchback.glb"),
    ]:
        root, col = build_car(cfg, mats)
        dims = dimensions(root)
        tris = mesh_triangles()
        path = save_export(root, col, filename)
        specs.append((path, dims, tris, "Static asset only. Main Agent must add wheel-spin/steering animation, any suspension behavior, and gameplay collision; headlamps are emissive-looking PBR lenses, not baked light sources."))
    report = {
        "generator": "tools/build_reference_vehicles.py",
        "blender_version": bpy.app.version_string,
        "reference_images": ["reference-cyclist.jpg", "cyclist-4-5.jpg"],
        "method": "Original local mesh/curve modeling and PBR materials; no downloaded assets, paid services, image planes, video textures, or human figures.",
        "coordinate_convention": "Modeled in meters in Blender Z-up with vehicle forward +X; glTF exported Y-up. Wheel and steering pivots are retained as named independent nodes.",
        "assets": [],
        "animation_handoff": "GLBs intentionally contain no animation clips or runtime vehicle controller. Main Agent must use the official CLI/public Scene SDK for subsequent integration and implement/test all motion, rider attachment, collision, and lighting behavior.",
        "preview": "preview.png",
        "blend_files": [s[0].replace(".glb", ".blend") for s in specs] + ["vehicles_preview.blend"],
    }
    paths = []
    for path, dims, blender_tris, animation in specs:
        stat = glb_stats(path)
        stat["dimensions_m_blender_xyz"] = dims
        stat["blender_evaluated_triangles"] = blender_tris
        stat["animation_issues_for_main_agent"] = animation
        stat["budget_pass"] = stat["triangles"] < 30000 and stat["bytes"] < 10 * 1048576
        report["assets"].append(stat)
        paths.append(path)
    with open(os.path.join(OUT, "report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    studio(paths)
    print("VEHICLE_BUILD_COMPLETE")
    for asset in report["assets"]:
        print(asset["file"], asset["triangles"], asset["bytes"], asset["dimensions_m_blender_xyz"], asset["budget_pass"])


if __name__ == "__main__":
    main()
