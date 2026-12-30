"""Generate standalone, meter-scale fan district assets using only Blender.

Run: blender -b --python tools/generate_stadium_district_assets.py
Output: build/fresh-world/district-assets/
"""

from pathlib import Path
import json
import math
import struct

import bpy
from mathutils import Vector


ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "fresh-world" / "district-assets"
OUT.mkdir(parents=True, exist_ok=True)
FONT_PATH = Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")
FONT = bpy.data.fonts.load(str(FONT_PATH)) if FONT_PATH.exists() else None


def material(name, color, metallic=0.0, roughness=0.5, transmission=0.0, emission=0.0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1.0)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1.0)
    shader.inputs["Metallic"].default_value = metallic
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Transmission Weight"].default_value = transmission
    shader.inputs["IOR"].default_value = 1.45
    if emission:
        shader.inputs["Emission Color"].default_value = (*color, 1.0)
        shader.inputs["Emission Strength"].default_value = emission
    return mat


NAVY = material("District | midnight navy powder coat", (0.018, 0.045, 0.09), 0.55, 0.3)
STEEL = material("District | galvanized steel", (0.48, 0.56, 0.62), 0.86, 0.28)
DARK_STEEL = material("District | graphite structural steel", (0.075, 0.11, 0.14), 0.78, 0.3)
WHITE = material("District | warm white enamel", (0.91, 0.94, 0.93), 0.18, 0.34)
CONCRETE = material("District | architectural concrete", (0.47, 0.49, 0.48), 0.0, 0.82)
DARK_CONCRETE = material("District | dark precast concrete", (0.19, 0.22, 0.23), 0.0, 0.78)
GLASS = material("District | laminated blue glass", (0.55, 0.79, 0.88), 0.05, 0.13, 0.88)
GLASS_DARK = material("District | booth solar glass", (0.15, 0.34, 0.42), 0.12, 0.18, 0.64)
WOOD = material("District | oiled thermowood", (0.37, 0.16, 0.065), 0.0, 0.46)
TEAL = material("District | tournament teal", (0.0, 0.53, 0.55), 0.16, 0.38)
MAGENTA = material("District | celebration magenta", (0.72, 0.025, 0.22), 0.08, 0.42)
GOLD = material("District | golden yellow", (0.98, 0.58, 0.055), 0.15, 0.38)
BLUE = material("District | cobalt blue", (0.025, 0.18, 0.62), 0.15, 0.38)
RED = material("District | signal red", (0.76, 0.035, 0.045), 0.1, 0.38)
GREEN = material("District | access green", (0.02, 0.62, 0.24), 0.1, 0.32, emission=0.35)
LIGHT = material("District | neutral LED", (0.82, 0.93, 1.0), 0.0, 0.24, emission=5.0)
SCREEN = material("District | display black", (0.008, 0.018, 0.024), 0.15, 0.25)
SOIL = material("District | planter soil", (0.055, 0.032, 0.018), 0.0, 0.96)
LEAF_DARK = material("District | evergreen foliage", (0.025, 0.19, 0.055), 0.0, 0.78)
LEAF_LIGHT = material("District | new foliage", (0.12, 0.36, 0.065), 0.0, 0.72)
FLOWER_PINK = material("District | pink flowers", (0.92, 0.055, 0.25), 0.0, 0.58)
FLOWER_YELLOW = material("District | yellow flowers", (1.0, 0.62, 0.025), 0.0, 0.58)
FLOWER_WHITE = material("District | white flowers", (0.95, 0.92, 0.8), 0.0, 0.58)


def reset_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for mesh in list(bpy.data.meshes):
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene.cursor.location = (0, 0, 0)


def finish(obj, name, mat):
    obj.name = name
    obj.data.materials.append(mat)
    return obj


def cube(name, loc, size, mat, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.object
    obj.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    finish(obj, name, mat)
    if bevel:
        modifier = obj.modifiers.new("Manufactured edge radius", "BEVEL")
        modifier.width = bevel
        modifier.segments = 2
        bpy.ops.object.modifier_apply(modifier=modifier.name)
    return obj


def cylinder(name, a, b, radius, mat, vertices=12, radius_top=None):
    start = Vector(a)
    end = Vector(b)
    direction = end - start
    if radius_top is None:
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=vertices,
            radius=radius,
            depth=direction.length,
            location=(start + end) / 2,
        )
    else:
        bpy.ops.mesh.primitive_cone_add(
            vertices=vertices,
            radius1=radius,
            radius2=radius_top,
            depth=direction.length,
            location=(start + end) / 2,
        )
    obj = finish(bpy.context.object, name, mat)
    obj.rotation_euler = direction.to_track_quat("Z", "Y").to_euler()
    for polygon in obj.data.polygons:
        polygon.use_smooth = len(polygon.vertices) == 4
    return obj


def sphere(name, loc, scale, mat, segments=12, rings=8, ico=False):
    if ico:
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1, location=loc)
    else:
        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=segments, ring_count=rings, radius=1, location=loc
        )
    obj = finish(bpy.context.object, name, mat)
    obj.scale = scale if hasattr(scale, "__len__") else (scale, scale, scale)
    for polygon in obj.data.polygons:
        polygon.use_smooth = True
    return obj


def mesh_object(name, vertices, faces, mat):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


def solidify(obj, thickness):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    modifier = obj.modifiers.new("Physical sheet thickness", "SOLIDIFY")
    modifier.thickness = thickness
    bpy.ops.object.modifier_apply(modifier=modifier.name)


def text(name, body, loc, size, mat, rotation=(math.pi / 2, 0, 0), max_width=None):
    bpy.ops.object.text_add(location=loc, rotation=rotation)
    obj = bpy.context.object
    obj.name = name
    obj.data.body = body
    obj.data.align_x = "CENTER"
    obj.data.align_y = "CENTER"
    obj.data.size = size
    obj.data.space_character = 1.08
    obj.data.extrude = 0.0015
    obj.data.bevel_depth = 0.0
    obj.data.bevel_resolution = 0
    obj.data.resolution_u = 3
    if FONT:
        obj.data.font = FONT
    obj.data.materials.append(mat)
    bpy.ops.object.convert(target="MESH")
    obj = bpy.context.object
    if max_width and obj.dimensions.x > max_width:
        factor = max_width / obj.dimensions.x
        obj.scale = (factor, factor, factor)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return obj


def fan_gate():
    cube("Gate | floating roof", (0, 0, 4.12), (12, 3.8, 0.18), WHITE, 0.045)
    cube("Gate | roof shadow line", (0, 0, 4.005), (11.8, 3.62, 0.055), DARK_STEEL, 0.012)
    for y in (-1.76, 1.76):
        cube("Gate | edge fascia", (0, y, 4.12), (12, 0.12, 0.32), NAVY, 0.025)
        cube("Gate | longitudinal beam", (0, y * 0.84, 3.88), (11.5, 0.13, 0.22), DARK_STEEL, 0.015)
    for x in (-5.68, 5.68):
        for y in (-1.47, 1.47):
            cube("Gate | column base", (x, y, 0.09), (0.46, 0.46, 0.18), CONCRETE, 0.035)
            cylinder("Gate | circular column", (x, y, 0.18), (x, y, 3.9), 0.09, DARK_STEEL, 16)
            inward = x - math.copysign(0.62, x)
            cylinder("Gate | knee brace", (x, y, 3.2), (inward, y, 3.9), 0.047, STEEL, 12)
    for x in (-3.8, 0, 3.8):
        cube("Gate | roof crossbeam", (x, 0, 3.91), (0.13, 3.4, 0.18), DARK_STEEL, 0.012)
    for x in (-4.5, -1.5, 1.5, 4.5):
        cube("Gate | underside luminaire", (x, -0.2, 3.91), (1.25, 0.16, 0.055), LIGHT, 0.018)

    cube("Gate | tournament sign frame", (0, -1.89, 3.66), (7.8, 0.18, 0.92), DARK_STEEL, 0.06)
    cube("Gate | tournament sign face", (0, -1.995, 3.66), (7.56, 0.045, 0.72), BLUE, 0.025)
    text("Gate | World Cup lettering", "WORLD CUP 2026", (0, -2.026, 3.72), 0.55, WHITE, max_width=7.1)
    text("Gate | entry lettering", "F A N   E N T R Y", (0, -2.028, 3.39), 0.15, GOLD, max_width=4.0)
    for x in (-3.62, 3.62):
        cube("Gate | sign color block", (x, -2.025, 3.66), (0.14, 0.02, 0.58), TEAL)

    for index, x in enumerate((-3.9, -2.34, -0.78, 0.78, 2.34, 3.9), 1):
        for side in (-1, 1):
            cabinet_x = x + side * 0.58
            cube("Turnstile | stainless cabinet", (cabinet_x, 0, 0.54), (0.24, 1.22, 1.08), STEEL, 0.065)
            cube("Turnstile | navy cabinet lid", (cabinet_x, -0.02, 1.085), (0.25, 1.17, 0.07), NAVY, 0.025)
            cube("Turnstile | open glass paddle", (x + side * 0.485, 0.15, 0.64), (0.035, 0.7, 0.64), GLASS, 0.025)
            cube("Turnstile | reader", (cabinet_x, -0.37, 1.135), (0.16, 0.22, 0.055), SCREEN, 0.018)
            cube("Turnstile | reader active light", (cabinet_x, -0.42, 1.165), (0.09, 0.035, 0.012), GREEN, 0.005)
        cube("Turnstile | lane display", (x, 0.62, 1.45), (0.46, 0.1, 0.28), NAVY, 0.035)
        text("Turnstile | lane number", f"{index:02d}", (x, 0.558, 1.46), 0.16, WHITE)
        text("Turnstile | open arrow", "▲", (x, -0.635, 0.88), 0.16, GREEN)

    for x, label in ((-5.28, "TICKETS"), (5.28, "INFO")):
        cube("Booth | raised plinth", (x, 0, 0.075), (1.18, 2.18, 0.15), DARK_CONCRETE, 0.04)
        cube("Booth | lower enclosure", (x, 0, 0.62), (1.12, 2.08, 1.1), NAVY, 0.04)
        cube("Booth | rear wall", (x, 1.0, 1.72), (1.12, 0.08, 1.3), NAVY, 0.025)
        for side in (-1, 1):
            cube("Booth | corner mullion", (x + side * 0.52, -1.0, 1.78), (0.07, 0.08, 1.4), WHITE, 0.012)
            cube("Booth | side glazing", (x + side * 0.535, 0, 1.77), (0.035, 1.86, 1.22), GLASS_DARK, 0.008)
        cube("Booth | front glazing", (x, -1.015, 1.79), (0.96, 0.035, 1.18), GLASS_DARK, 0.008)
        cube("Booth | front transom", (x, -1.04, 1.42), (1.05, 0.055, 0.055), WHITE, 0.008)
        cube("Booth | service counter", (x, -1.12, 1.27), (1.22, 0.32, 0.09), WHITE, 0.025)
        cube("Booth | cap", (x, 0, 2.55), (1.26, 2.2, 0.18), WHITE, 0.04)
        cube("Booth | label panel", (x, -1.12, 2.36), (1.08, 0.06, 0.25), TEAL, 0.018)
        text("Booth | label", label, (x, -1.158, 2.37), 0.145, WHITE, max_width=0.96)


def transit_canopy():
    def roof_z(y):
        return 3.15 + 0.43 * (1.0 - (y / 1.9) ** 2)

    for x in (-7.55, -2.52, 2.52, 7.55):
        cube("Transit | column footing", (x, 1.38, 0.08), (0.48, 0.48, 0.16), CONCRETE, 0.035)
        cylinder("Transit | rear column", (x, 1.38, 0.16), (x, 1.38, 3.22), 0.075, DARK_STEEL, 16)
        cylinder("Transit | cantilever", (x, 1.38, 2.45), (x, -1.48, 3.25), 0.052, DARK_STEEL, 12)
    for x in (-7.55, 7.55):
        cube("Transit | front footing", (x, -1.4, 0.08), (0.44, 0.44, 0.16), CONCRETE, 0.03)
        cylinder("Transit | front column", (x, -1.4, 0.16), (x, -1.4, 3.18), 0.068, DARK_STEEL, 16)

    for x in (-7.6, -3.8, 0, 3.8, 7.6):
        points = []
        for step in range(9):
            y = -1.9 + step * 3.8 / 8
            points.append((x, y, roof_z(y) - 0.055))
        for a, b in zip(points, points[1:]):
            cylinder("Transit | arched roof rib", a, b, 0.048, DARK_STEEL, 10)
    for y in (-1.86, -0.65, 0.65, 1.86):
        cylinder("Transit | roof purlin", (-7.94, y, roof_z(y) - 0.035), (7.94, y, roof_z(y) - 0.035), 0.04, STEEL, 10)

    for x_index in range(8):
        x0 = -8 + x_index * 2 + 0.018
        x1 = x0 + 1.964
        for y_index in range(8):
            y0 = -1.9 + y_index * 3.8 / 8 + 0.008
            y1 = -1.9 + (y_index + 1) * 3.8 / 8 - 0.008
            panel = mesh_object(
                "Transit | curved laminated roof glass",
                [(x0, y0, roof_z(y0)), (x1, y0, roof_z(y0)), (x1, y1, roof_z(y1)), (x0, y1, roof_z(y1))],
                [(0, 1, 2, 3)],
                GLASS,
            )
            solidify(panel, 0.018)
    for y in (-1.9, 1.9):
        cylinder("Transit | roof edge rail", (-8, y, roof_z(y)), (8, y, roof_z(y)), 0.065, WHITE, 12)

    for x in (-6.3, -3.15, 0, 3.15, 6.3):
        cube("Transit | rear windscreen", (x, 1.53, 1.63), (2.95, 0.035, 2.45), GLASS, 0.008)
        cube("Transit | windscreen bottom rail", (x, 1.55, 0.39), (3.0, 0.065, 0.065), STEEL, 0.008)
        cube("Transit | windscreen manifestation", (x, 1.505, 1.4), (2.92, 0.018, 0.075), WHITE)
    for x in (-7.72, 7.72):
        cube("Transit | end windscreen", (x, 0.52, 1.58), (0.035, 1.86, 2.35), GLASS, 0.008)

    for x in (-4.65, 0, 4.65):
        for leg_x in (x - 1.35, x + 1.35):
            cube("Transit | bench support", (leg_x, 0.62, 0.25), (0.12, 0.52, 0.5), DARK_STEEL, 0.025)
            cylinder("Transit | bench back support", (leg_x, 0.85, 0.38), (leg_x, 1.02, 1.02), 0.032, DARK_STEEL, 10)
        for y in (0.38, 0.53, 0.68, 0.83):
            cube("Transit | timber seat slat", (x, y, 0.51), (3.35, 0.125, 0.07), WOOD, 0.018)
        for z in (0.76, 0.94):
            cube("Transit | timber back slat", (x, 0.99, z), (3.35, 0.075, 0.14), WOOD, 0.018)

    cube("Transit | station fascia", (-4.65, -1.91, 3.08), (5.9, 0.16, 0.58), NAVY, 0.04)
    text("Transit | station title", "FAN SHUTTLE", (-4.65, -2.005, 3.14), 0.37, WHITE, max_width=5.45)
    text("Transit | station subtitle", "MATCHDAY TRANSIT", (-4.65, -2.007, 2.91), 0.13, GOLD, max_width=4.5)
    for x in (-1.2, 1.2, 3.6):
        cube("Transit | linear roof light", (x, -0.25, 3.39), (1.6, 0.11, 0.045), LIGHT, 0.012)

    cube("Transit | stop totem", (7.15, -1.48, 1.55), (0.82, 0.18, 2.85), NAVY, 0.07)
    cube("Transit | stop marker", (7.15, -1.59, 2.62), (0.68, 0.045, 0.62), GOLD, 0.04)
    text("Transit | stop letter", "S", (7.15, -1.622, 2.63), 0.42, NAVY)
    text("Transit | stop title", "SHUTTLE", (7.15, -1.59, 2.12), 0.125, WHITE, max_width=0.68)
    text("Transit | routes", "A  B  C", (7.15, -1.59, 1.85), 0.14, TEAL, max_width=0.68)
    cube("Transit | timetable", (7.15, -1.585, 1.05), (0.61, 0.025, 0.91), WHITE, 0.015)
    for index in range(6):
        cube("Transit | timetable line", (7.15, -1.603, 1.34 - index * 0.115), (0.46, 0.008, 0.018), DARK_STEEL)


def fan_banner():
    cube("Banner | concrete footing", (0, 0, 0.11), (0.64, 0.64, 0.22), CONCRETE, 0.055)
    cube("Banner | bolted base plate", (0, 0, 0.245), (0.4, 0.4, 0.055), DARK_STEEL, 0.025)
    for x in (-0.14, 0.14):
        for y in (-0.14, 0.14):
            cylinder("Banner | anchor bolt", (x, y, 0.27), (x, y, 0.32), 0.025, STEEL, 8)
    cylinder("Banner | tapered mast", (0, 0, 0.27), (0, 0, 5.94), 0.065, STEEL, 16, radius_top=0.037)
    sphere("Banner | finial", (0, 0, 5.94), 0.06, GOLD, segments=12, rings=6)

    nx, nz = 10, 20
    vertices = []
    for iz in range(nz + 1):
        z = 2.02 + iz * 3.5 / nz
        for ix in range(nx + 1):
            x = 0.1 + ix * 1.86 / nx
            y = -0.035 + 0.047 * math.sin(ix * 0.75 + iz * 0.21) * (ix / nx)
            vertices.append((x, y, z))
    faces = []
    for iz in range(nz):
        for ix in range(nx):
            a = iz * (nx + 1) + ix
            faces.append((a, a + 1, a + nx + 2, a + nx + 1))
    cloth = mesh_object("Banner | woven color banner", vertices, faces, BLUE)
    cloth.data.materials.append(TEAL)
    cloth.data.materials.append(MAGENTA)
    cloth.data.materials.append(GOLD)
    for polygon in cloth.data.polygons:
        row = polygon.index // nx
        col = polygon.index % nx
        if row < 3:
            polygon.material_index = 1 + ((col // 3 + row) % 3)
        elif row > 16 and col > 6:
            polygon.material_index = 1
        polygon.use_smooth = True
    solidify(cloth, 0.012)
    for z in (2.12, 3.65, 5.42):
        cylinder("Banner | cloth bracket", (0, 0, z), (0.17, 0, z), 0.018, DARK_STEEL, 8)
    text("Banner | World", "WORLD", (1.03, -0.115, 4.82), 0.36, WHITE, max_width=1.63)
    text("Banner | Cup", "CUP", (1.03, -0.115, 4.34), 0.44, WHITE, max_width=1.4)
    text("Banner | year", "2026", (1.03, -0.12, 3.69), 0.44, GOLD, max_width=1.55)
    text("Banner | fan festival", "FAN FESTIVAL", (1.03, -0.12, 3.16), 0.135, WHITE, max_width=1.62)

    cylinder("Banner | pennant cable", (-0.02, 0, 5.77), (-1.82, 0, 5.38), 0.008, DARK_STEEL, 6)
    for index, mat in enumerate((GOLD, TEAL, MAGENTA)):
        x = -0.32 - index * 0.51
        z = 5.77 - (abs(x) / 1.82) * 0.39
        pennant = mesh_object(
            "Banner | celebration pennant",
            [(x, -0.015, z), (x - 0.42, -0.015, z - 0.105), (x - 0.16, -0.04, z - 0.53)],
            [(0, 1, 2)],
            mat,
        )
        solidify(pennant, 0.009)


def crowd_barrier():
    for y in (-0.28, 0.28):
        cylinder("Barrier | foot", (-0.88, y, 0.055), (0.88, y, 0.055), 0.032, STEEL, 10)
        for x in (-0.88, 0.88):
            cylinder("Barrier | foot riser", (x, y, 0.055), (x, 0, 0.32), 0.025, STEEL, 10)
    for x in (-1.0, 1.0):
        cylinder("Barrier | outer upright", (x, 0, 0.16), (x, 0, 1.1), 0.025, STEEL, 12)
    for z in (0.22, 1.08):
        cylinder("Barrier | horizontal frame", (-1.0, 0, z), (1.0, 0, z), 0.025, STEEL, 12)
    cylinder("Barrier | lower rail", (-0.97, 0, 0.37), (0.97, 0, 0.37), 0.016, STEEL, 10)
    for index in range(13):
        x = -0.87 + index * 1.74 / 12
        cylinder("Barrier | vertical infill", (x, 0, 0.37), (x, 0, 1.055), 0.009, STEEL, 8)
    cylinder("Barrier | connection hook", (1.0, 0, 0.88), (1.075, 0, 0.88), 0.014, DARK_STEEL, 8)
    cylinder("Barrier | connection hook drop", (1.075, 0, 0.88), (1.075, 0, 0.78), 0.014, DARK_STEEL, 8)
    cube("Barrier | center plate", (0, -0.022, 0.74), (0.56, 0.025, 0.23), NAVY, 0.018)
    text("Barrier | fan zone label", "FAN ZONE", (0, -0.041, 0.745), 0.09, WHITE, max_width=0.49)


def bench_planter():
    cube("Planter | long concrete base", (0, 0.05, 0.24), (3.6, 1.18, 0.48), CONCRETE, 0.055)
    cube("Planter | rear growing trough", (0, 0.36, 0.59), (3.46, 0.62, 0.42), CONCRETE, 0.045)
    cube("Planter | soil surface", (0, 0.35, 0.805), (3.2, 0.43, 0.035), SOIL, 0.025)
    for x in (-1.48, 1.48):
        cube("Planter | bench leg", (x, -0.4, 0.35), (0.25, 0.52, 0.42), DARK_CONCRETE, 0.035)
    for y in (-0.61, -0.46, -0.31, -0.16):
        cube("Planter | hardwood bench slat", (0, y, 0.52), (3.46, 0.125, 0.085), WOOD, 0.022)
    for x in (-1.77, 1.77):
        cube("Planter | concrete end cheek", (x, 0.02, 0.49), (0.12, 1.1, 0.66), CONCRETE, 0.035)

    shrub_positions = (-1.4, -0.95, -0.48, 0, 0.48, 0.95, 1.4)
    for index, x in enumerate(shrub_positions):
        sphere("Planting | shrub core", (x, 0.36, 1.0), (0.31, 0.24, 0.27), LEAF_DARK, ico=True)
        sphere("Planting | shrub highlight", (x - 0.1, 0.25, 1.14), (0.23, 0.19, 0.22), LEAF_LIGHT, ico=True)
        sphere("Planting | shrub side", (x + 0.14, 0.4, 1.09), (0.2, 0.19, 0.24), LEAF_DARK, ico=True)
    flower_mats = (FLOWER_PINK, FLOWER_YELLOW, FLOWER_WHITE)
    for index in range(15):
        x = -1.45 + index * 2.9 / 14
        y = 0.15 + 0.055 * math.sin(index * 2.1)
        z = 1.21 + 0.08 * math.sin(index * 1.7)
        cylinder("Planting | flower stem", (x, y, 0.88), (x, y, z), 0.008, LEAF_DARK, 6)
        mat = flower_mats[index % len(flower_mats)]
        for petal in range(5):
            angle = petal * math.tau / 5
            sphere(
                "Planting | flower petal",
                (x + 0.042 * math.cos(angle), y + 0.042 * math.sin(angle), z),
                (0.048, 0.029, 0.018),
                mat,
                segments=8,
                rings=4,
            )
        sphere("Planting | flower center", (x, y, z + 0.012), 0.025, GOLD, segments=8, rings=4)


def street_light():
    cube("Light | concrete foundation", (0, 0, 0.09), (0.52, 0.52, 0.18), CONCRETE, 0.045)
    cube("Light | steel base plate", (0, 0, 0.205), (0.36, 0.36, 0.055), DARK_STEEL, 0.025)
    for x in (-0.12, 0.12):
        for y in (-0.12, 0.12):
            cylinder("Light | base anchor", (x, y, 0.23), (x, y, 0.28), 0.022, STEEL, 8)
    cylinder("Light | tapered mast", (0, 0, 0.23), (0, 0, 5.55), 0.083, DARK_STEEL, 16, radius_top=0.045)
    cube("Light | service hatch", (0, -0.078, 0.72), (0.09, 0.018, 0.29), STEEL, 0.014)
    cylinder("Light | upper outreach", (0, 0, 5.35), (0.48, 0, 5.76), 0.045, DARK_STEEL, 12)
    cylinder("Light | horizontal outreach", (0.45, 0, 5.75), (1.15, 0, 5.75), 0.041, DARK_STEEL, 12)
    head = cube("Light | LED housing", (1.12, 0, 5.86), (0.94, 0.3, 0.16), DARK_STEEL, 0.065)
    head.rotation_euler.y = math.radians(-7)
    diffuser = cube("Light | recessed LED diffuser", (1.12, -0.005, 5.774), (0.77, 0.235, 0.025), LIGHT, 0.035)
    diffuser.rotation_euler.y = math.radians(-7)
    cube("Light | top accent", (1.12, 0, 5.949), (0.62, 0.15, 0.018), STEEL, 0.008)


def join_asset(name):
    bpy.ops.object.select_all(action="SELECT")
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    if not meshes:
        raise RuntimeError(f"{name}: no geometry generated")
    bpy.ops.object.select_all(action="DESELECT")
    for obj in meshes:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.join()
    obj = bpy.context.object
    obj.name = name
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    bpy.context.scene.cursor.location = (0, 0, 0)
    bpy.ops.object.origin_set(type="ORIGIN_CURSOR")
    obj["asset_id"] = name
    obj["units"] = "meters"
    obj["front_axis"] = "-Y; ground up +Z in Blender; glTF exporter converts to +Y up"
    return obj


def glb_triangle_count(path):
    payload = path.read_bytes()
    if payload[:4] != b"glTF":
        raise RuntimeError(f"{path.name}: invalid GLB header")
    json_length = struct.unpack_from("<I", payload, 12)[0]
    document = json.loads(payload[20:20 + json_length].decode("utf-8"))
    triangles = 0
    for mesh in document.get("meshes", []):
        for primitive in mesh.get("primitives", []):
            if primitive.get("mode", 4) != 4:
                raise RuntimeError(f"{path.name}: non-triangle primitive")
            if "indices" in primitive:
                triangles += document["accessors"][primitive["indices"]]["count"] // 3
            else:
                triangles += document["accessors"][primitive["attributes"]["POSITION"]]["count"] // 3
    return triangles


def export_asset(name, builder):
    reset_scene()
    builder()
    obj = join_asset(name)
    bpy.context.view_layer.update()
    obj.data.calc_loop_triangles()
    blend_path = OUT / f"{name}.blend"
    glb_path = OUT / f"{name}.glb"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path), compress=True)
    bpy.ops.export_scene.gltf(
        filepath=str(glb_path),
        export_format="GLB",
        use_selection=True,
        export_apply=True,
        export_animations=False,
        export_materials="EXPORT",
        export_extras=True,
    )
    triangles = glb_triangle_count(glb_path)
    if triangles >= 20000:
        raise RuntimeError(f"{name}: {triangles} triangles exceeds the <20000 limit")
    stats = {
        "asset": name,
        "glb": glb_path.name,
        "blend": blend_path.name,
        "bytes": glb_path.stat().st_size,
        "triangles": triangles,
        "source_triangles": len(obj.data.loop_triangles),
        "vertices": len(obj.data.vertices),
        "materials": len({mat.name for mat in obj.data.materials if mat}),
        "dimensions_m": [round(value, 3) for value in obj.dimensions],
        "origin": "ground-center",
        "units": "meters",
        "pbr": "Principled BSDF metallic/roughness; physical glass transmission where applicable",
    }
    if stats["source_triangles"] != triangles:
        raise RuntimeError(f"{name}: source/export triangle mismatch")
    print(json.dumps(stats, ensure_ascii=False), flush=True)
    return stats


def load_asset(name, location=(0, 0, 0), rotation=0.0):
    path = OUT / f"{name}.blend"
    with bpy.data.libraries.load(str(path), link=False) as (data_from, data_to):
        data_to.objects = [name]
    obj = data_to.objects[0]
    bpy.context.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler.z = rotation
    return obj


def duplicate_asset(source, location, rotation=0.0):
    obj = source.copy()
    obj.data = source.data
    bpy.context.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler.z = rotation
    return obj


def point_at(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def build_preview():
    reset_scene()
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "district-preview.blend"), compress=True)
    load_asset("fan-gate", (5, 7, 0))
    load_asset("transit-canopy", (-13, 7, 0))
    banner = load_asset("fan-banner", (-3, -0.5, 0))
    duplicate_asset(banner, (15, 5, 0), math.radians(-12))
    duplicate_asset(banner, (-23, 11, 0), math.radians(8))
    light = load_asset("street-light", (-22, -3, 0))
    duplicate_asset(light, (17, -1, 0), math.radians(-35))
    duplicate_asset(light, (-3, 15, 0), math.radians(150))
    duplicate_asset(light, (19, 14, 0), math.radians(110))
    bench = load_asset("bench-planter", (-9, -5, 0))
    duplicate_asset(bench, (7, -6, 0))
    duplicate_asset(bench, (17, 9, 0), math.pi / 2)
    barrier = load_asset("crowd-barrier", (0.1, 2.2, 0), math.pi / 2)
    for x in (3.9, 6.1, 9.9):
        for y in (1.2, 3.2):
            duplicate_asset(barrier, (x, y, 0), math.pi / 2)
    for x in (1.1, 8.9):
        duplicate_asset(barrier, (x, -0.25, 0))

    paving = material("Preview | pale plaza concrete", (0.36, 0.4, 0.41), 0.0, 0.86)
    grout = material("Preview | paving joints", (0.16, 0.19, 0.2), 0.0, 0.9)
    asphalt = material("Preview | shuttle asphalt", (0.075, 0.09, 0.1), 0.0, 0.92)
    cube("Preview | plaza", (0, 3, -0.16), (52, 38, 0.32), paving, 0.08)
    cube("Preview | shuttle roadway", (-13, 2.2, 0.012), (18.5, 4.2, 0.024), asphalt)
    for x in range(-24, 25, 4):
        cube("Preview | paving joint", (x, 3, 0.006), (0.022, 37, 0.008), grout)
    for y in range(-14, 21, 4):
        cube("Preview | paving joint", (0, y, 0.006), (51, 0.022, 0.008), grout)
    for x in (-0.9, 10.9):
        cube("Preview | entry wayfinding", (x, -4.0, 0.014), (0.1, 9.0, 0.018), GOLD)
    for y in (0.45, 3.9):
        cube("Preview | road edge marking", (-13, y, 0.03), (18.3, 0.09, 0.018), WHITE)
    for x in (-18, -13, -8):
        cube("Preview | shuttle bay dash", (x, 2.15, 0.031), (2.6, 0.1, 0.018), GOLD)

    world = bpy.data.worlds.new("Preview | soft daylight")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.32, 0.42, 0.55, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.45
    bpy.context.scene.world = world
    bpy.ops.object.light_add(type="SUN", location=(10, -12, 24))
    sun = bpy.context.object
    sun.name = "Preview | afternoon sun"
    sun.data.energy = 2.0
    sun.data.angle = math.radians(18)
    sun.rotation_euler = (math.radians(24), math.radians(-28), math.radians(-28))
    bpy.ops.object.light_add(type="AREA", location=(0, -8, 22))
    key = bpy.context.object
    key.name = "Preview | broad sky fill"
    key.data.energy = 2300
    key.data.shape = "DISK"
    key.data.size = 18
    point_at(key, (0, 5, 0))
    bpy.ops.object.camera_add(location=(32, -40, 30))
    camera = bpy.context.object
    camera.name = "Preview | district overview"
    point_at(camera, (-1, 4, 1.5))
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 47
    camera.data.lens = 48
    scene = bpy.context.scene
    scene.camera = camera
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 48
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.transmission_bounces = 6
    scene.render.resolution_x = 1800
    scene.render.resolution_y = 1250
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.film_transparent = False
    scene.render.filepath = str(OUT / "district-preview.png")
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "district-preview.blend"), compress=True)
    bpy.ops.render.render(write_still=True)


def main():
    bpy.context.preferences.filepaths.save_version = 0
    specs = (
        ("fan-gate", fan_gate),
        ("transit-canopy", transit_canopy),
        ("fan-banner", fan_banner),
        ("crowd-barrier", crowd_barrier),
        ("bench-planter", bench_planter),
        ("street-light", street_light),
    )
    manifest = [export_asset(name, builder) for name, builder in specs]
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    build_preview()
    print(json.dumps({"status": "complete", "assets": len(manifest), "preview": "district-preview.png"}), flush=True)


if __name__ == "__main__":
    main()
