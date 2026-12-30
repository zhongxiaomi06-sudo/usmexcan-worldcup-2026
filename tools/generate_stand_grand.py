from pathlib import Path
import json
import math
import random

import bpy
from mathutils import Vector


ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "fresh-world" / "assets"
OUT.mkdir(parents=True, exist_ok=True)
GLB_PATH = OUT / "stand-grand.glb"
BLEND_PATH = OUT / "stand-grand.blend"
PNG_PATH = OUT / "stand-grand.png"

WIDTH = 60.0
DEPTH = 14.0
HEIGHT = 12.0
ROWS = 16
MAX_TRIANGLES = 25000


def material(name, color, metallic=0.0, roughness=0.65):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.diffuse_color = (*color, 1.0)
    mat.use_backface_culling = False
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1.0)
    shader.inputs["Metallic"].default_value = metallic
    shader.inputs["Roughness"].default_value = roughness
    return mat


class MeshBuilder:
    def __init__(self, materials):
        self.materials = materials
        self.material_indices = {name: index for index, name in enumerate(materials)}
        self.vertices = []
        self.faces = []
        self.face_materials = []

    def add(self, vertices, faces, material_name):
        offset = len(self.vertices)
        self.vertices.extend(tuple(vertex) for vertex in vertices)
        self.faces.extend(tuple(offset + index for index in face) for face in faces)
        self.face_materials.extend([self.material_indices[material_name]] * len(faces))

    def quad(self, vertices, material_name):
        self.add(vertices, [(0, 1, 2, 3)], material_name)

    def box(self, center, size, material_name):
        cx, cy, cz = center
        hx, hy, hz = (value / 2 for value in size)
        vertices = [
            (cx - hx, cy - hy, cz - hz),
            (cx + hx, cy - hy, cz - hz),
            (cx + hx, cy + hy, cz - hz),
            (cx - hx, cy + hy, cz - hz),
            (cx - hx, cy - hy, cz + hz),
            (cx + hx, cy - hy, cz + hz),
            (cx + hx, cy + hy, cz + hz),
            (cx - hx, cy + hy, cz + hz),
        ]
        faces = [
            (0, 3, 2, 1),
            (4, 5, 6, 7),
            (0, 1, 5, 4),
            (1, 2, 6, 5),
            (2, 3, 7, 6),
            (3, 0, 4, 7),
        ]
        self.add(vertices, faces, material_name)

    def beam(self, start, end, width, depth, material_name):
        start = Vector(start)
        end = Vector(end)
        axis = (end - start).normalized()
        reference = Vector((0, 0, 1)) if abs(axis.z) < 0.95 else Vector((0, 1, 0))
        u = axis.cross(reference).normalized() * (width / 2)
        v = axis.cross(u).normalized() * (depth / 2)
        vertices = [
            start - u - v,
            start + u - v,
            start + u + v,
            start - u + v,
            end - u - v,
            end + u - v,
            end + u + v,
            end - u + v,
        ]
        faces = [
            (0, 3, 2, 1),
            (4, 5, 6, 7),
            (0, 1, 5, 4),
            (1, 2, 6, 5),
            (2, 3, 7, 6),
            (3, 0, 4, 7),
        ]
        self.add(vertices, faces, material_name)

    def seat(self, x, y, z, material_name):
        half_width = 0.28
        self.quad(
            [
                (x - half_width, y - 0.23, z + 0.25),
                (x + half_width, y - 0.23, z + 0.25),
                (x + half_width, y + 0.18, z + 0.25),
                (x - half_width, y + 0.18, z + 0.25),
            ],
            material_name,
        )
        self.quad(
            [
                (x - half_width, y + 0.18, z + 0.25),
                (x + half_width, y + 0.18, z + 0.25),
                (x + half_width, y + 0.25, z + 0.65),
                (x - half_width, y + 0.25, z + 0.65),
            ],
            material_name,
        )

    def fan(self, x, y, z, shirt_material):
        self.box((x, y + 0.015, z + 0.59), (0.36, 0.26, 0.46), shirt_material)
        center = Vector((x, y - 0.005, z + 0.96))
        vertices = [
            center + Vector((0, 0, 0.15)),
            center + Vector((0, 0, -0.13)),
            center + Vector((0.12, 0, 0)),
            center + Vector((0, 0.12, 0)),
            center + Vector((-0.12, 0, 0)),
            center + Vector((0, -0.12, 0)),
        ]
        faces = [
            (0, 2, 3),
            (0, 3, 4),
            (0, 4, 5),
            (0, 5, 2),
            (1, 3, 2),
            (1, 4, 3),
            (1, 5, 4),
            (1, 2, 5),
        ]
        self.add(vertices, faces, "skin")

    def roof_panel(self, x_min, x_max):
        vertices = [
            (x_min, 0, 10.03),
            (x_max, 0, 10.03),
            (x_max, 14, 11.88),
            (x_min, 14, 11.88),
            (x_min, 0, 10.15),
            (x_max, 0, 10.15),
            (x_max, 14, 12.0),
            (x_min, 14, 12.0),
        ]
        faces = [
            (0, 3, 2, 1),
            (4, 5, 6, 7),
            (0, 1, 5, 4),
            (1, 2, 6, 5),
            (2, 3, 7, 6),
            (3, 0, 4, 7),
        ]
        self.add(vertices, faces, "roof")

    def object(self):
        mesh = bpy.data.meshes.new("Stand_Grand_Geometry")
        mesh.from_pydata(self.vertices, [], self.faces)
        mesh.update()
        for mat in self.materials.values():
            mesh.materials.append(mat)
        for polygon, material_index in zip(mesh.polygons, self.face_materials):
            polygon.material_index = material_index
        obj = bpy.data.objects.new("Stand_Grand_60m", mesh)
        bpy.context.collection.objects.link(obj)
        return obj


def build_stand():
    materials = {
        name: material(name, color, metallic, roughness)
        for name, color, metallic, roughness in [
            ("concrete", (0.31, 0.35, 0.38), 0.0, 0.88),
            ("concourse", (0.61, 0.65, 0.65), 0.0, 0.82),
            ("steel", (0.075, 0.12, 0.16), 0.72, 0.32),
            ("roof", (0.63, 0.72, 0.76), 0.68, 0.3),
            ("seat_teal", (0.015, 0.29, 0.31), 0.05, 0.5),
            ("seat_navy", (0.025, 0.09, 0.19), 0.05, 0.52),
            ("crowd_green", (0.025, 0.43, 0.21), 0.0, 0.72),
            ("crowd_red", (0.72, 0.055, 0.065), 0.0, 0.72),
            ("crowd_gold", (0.95, 0.59, 0.08), 0.0, 0.72),
            ("crowd_white", (0.87, 0.89, 0.86), 0.0, 0.76),
            ("skin", (0.65, 0.39, 0.24), 0.0, 0.78),
        ]
    }
    mesh = MeshBuilder(materials)

    mesh.box((0, 7, 0.1), (60, 14, 0.2), "concourse")
    mesh.box((0, 13.2, 7.35), (60, 1.6, 0.2), "concourse")
    mesh.box((0, 13.9, 1.25), (60, 0.2, 2.5), "concrete")
    mesh.box((0, 0.28, 2.0), (60, 0.35, 0.28), "concrete")

    for index in range(11):
        x = -29.86 + index * 5.972
        mesh.box((x, 0.35, 1.0), (0.28, 0.5, 2.0), "concrete")
    for index in range(10):
        x = -27 + index * 6
        mesh.quad(
            [(x - 2.1, 0.085, 0.2), (x + 2.1, 0.085, 0.2),
             (x + 2.1, 0.085, 1.76), (x - 2.1, 0.085, 1.76)],
            "steel",
        )

    for row in range(ROWS):
        y = 1.15 + row * 0.73
        z = 2.05 + row * 0.35
        mesh.box((0, y, z - 0.09), (60, 0.73, 0.18), "concrete")
        previous_z = z - 0.35 if row else 0.2
        mesh.quad(
            [(-30, y - 0.365, previous_z), (30, y - 0.365, previous_z),
             (30, y - 0.365, z - 0.18), (-30, y - 0.365, z - 0.18)],
            "concrete",
        )
        for aisle_x in (-10, 10):
            mesh.quad(
                [(aisle_x - 0.85, y - 0.365, z + 0.012),
                 (aisle_x + 0.85, y - 0.365, z + 0.012),
                 (aisle_x + 0.85, y + 0.365, z + 0.012),
                 (aisle_x - 0.85, y + 0.365, z + 0.012)],
                "concourse",
            )

    rng = random.Random(2026)
    crowd_colors = ["crowd_green", "crowd_red", "crowd_gold", "crowd_white"]
    for row in range(ROWS):
        y = 1.15 + row * 0.73
        z = 2.05 + row * 0.35
        for section, center in enumerate((-19.85, 0.0, 19.85)):
            section_bias = (0.02, 0.07, -0.01)[section]
            for seat_index in range(22):
                x = center + (seat_index - 10.5) * 0.78
                seat_material = "seat_teal" if (seat_index // 4 + section) % 3 else "seat_navy"
                mesh.seat(x, y, z, seat_material)
                if rng.random() < 0.69 + section_bias:
                    color_index = (seat_index // 3 + row // 2 + section + rng.randrange(3)) % 4
                    mesh.fan(x, y, z, crowd_colors[color_index])

    for aisle_x in (-10, 10):
        for edge_x in (aisle_x - 0.82, aisle_x + 0.82):
            rail_rows = (0, 4, 8, 12, 15)
            for row in rail_rows:
                y = 1.15 + row * 0.73
                z = 2.05 + row * 0.35
                mesh.box((edge_x, y, z + 0.47), (0.055, 0.055, 0.94), "steel")
            for first, last in zip(rail_rows, rail_rows[1:]):
                mesh.beam(
                    (edge_x, 1.15 + first * 0.73, 2.97 + first * 0.35),
                    (edge_x, 1.15 + last * 0.73, 2.97 + last * 0.35),
                    0.06,
                    0.06,
                    "steel",
                )

    for side_x in (-29.72, 29.72):
        mesh.beam((side_x, 0.8, 1.8), (side_x, 12.5, 7.25), 0.2, 0.24, "steel")
        for row in range(ROWS):
            y = 1.15 + row * 0.73
            z = 2.05 + row * 0.35
            mesh.box((side_x, y, z + 0.48), (0.06, 0.06, 0.96), "steel")
        for row in range(ROWS - 1):
            mesh.beam(
                (side_x, 1.15 + row * 0.73, 2.98 + row * 0.35),
                (side_x, 1.15 + (row + 1) * 0.73, 2.98 + (row + 1) * 0.35),
                0.065,
                0.065,
                "steel",
            )

    for x in (-27, -18, -9, 0, 9, 18, 27):
        mesh.box((x, 13.35, 5.85), (0.26, 0.3, 11.7), "steel")
        mesh.beam((x, 13.35, 7.55), (x, 7.4, 10.88), 0.2, 0.2, "steel")
    for index, x in enumerate((-27, -18, -9, 0, 9, 18)):
        start_z, end_z = (7.6, 11.55) if index % 2 == 0 else (11.55, 7.6)
        mesh.beam((x, 13.42, start_z), (x + 9, 13.42, end_z), 0.14, 0.14, "steel")

    for index in range(21):
        x = -29.97 + index * 2.997
        mesh.box((x, 13.82, 8.02), (0.055, 0.055, 1.15), "steel")
    for z in (7.62, 8.55):
        mesh.box((0, 13.82, z), (60, 0.065, 0.065), "steel")

    for panel in range(10):
        mesh.roof_panel(-30 + panel * 6 + 0.025, -30 + (panel + 1) * 6 - 0.025)
    for index in range(11):
        x = -29.85 + index * 5.97
        mesh.beam((x, 0.15, 9.98), (x, 13.75, 11.73), 0.13, 0.18, "steel")
    mesh.box((0, 0.06, 10.03), (60, 0.12, 0.24), "roof")
    mesh.box((0, 13.94, 11.82), (60, 0.12, 0.24), "roof")

    return mesh.object()


def point_at(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def add_area_light(name, location, energy, size, color, target):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.shape = "DISK"
    data.size = size
    data.color = color
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    obj.location = location
    point_at(obj, target)


def setup_studio():
    scene = bpy.context.scene
    ground_material = material("studio_ground", (0.115, 0.14, 0.17), 0.0, 0.92)
    bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 6, -0.025))
    ground = bpy.context.object
    ground.name = "Studio_Ground_Not_Exported"
    ground.data.materials.append(ground_material)

    camera_data = bpy.data.cameras.new("Stand_Grand_Camera")
    camera = bpy.data.objects.new("Stand_Grand_Camera", camera_data)
    bpy.context.collection.objects.link(camera)
    camera.location = (63, -75, 44)
    camera_data.lens = 49
    point_at(camera, (0, 6.3, 4.8))
    scene.camera = camera

    add_area_light("Key_Softbox", (-24, -30, 46), 7000, 32, (1.0, 0.9, 0.78), (0, 5, 3))
    add_area_light("Fill_Softbox", (28, -2, 28), 5000, 25, (0.72, 0.84, 1.0), (0, 7, 5))
    sun_data = bpy.data.lights.new("Daylight", "SUN")
    sun_data.energy = 2.0
    sun_data.angle = math.radians(18)
    sun = bpy.data.objects.new("Daylight", sun_data)
    bpy.context.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(28), math.radians(-24), math.radians(-32))

    world = bpy.data.worlds.new("Stand_Grand_World")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.18, 0.23, 0.3, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.45
    scene.world = world

    scene.render.engine = "CYCLES"
    scene.cycles.samples = 48
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 1500
    scene.render.resolution_y = 1000
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(PNG_PATH)
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        pass


def main():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for data in list(bpy.data.materials):
        bpy.data.materials.remove(data)

    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.length_unit = "METERS"
    asset = build_stand()
    bpy.context.view_layer.update()

    triangles = sum(len(polygon.vertices) - 2 for polygon in asset.data.polygons)
    dimensions = tuple(asset.dimensions)
    assert triangles < MAX_TRIANGLES, f"Triangle budget exceeded: {triangles}"
    assert all(abs(actual - expected) < 0.001 for actual, expected in zip(dimensions, (WIDTH, DEPTH, HEIGHT))), dimensions

    asset["asset_type"] = "football_grandstand"
    asset["rows"] = ROWS
    asset["aisles"] = 2
    asset["seats"] = ROWS * 66
    asset["dimensions_m"] = list(dimensions)
    asset["triangle_count"] = triangles

    bpy.ops.object.select_all(action="DESELECT")
    asset.select_set(True)
    bpy.context.view_layer.objects.active = asset
    bpy.ops.export_scene.gltf(
        filepath=str(GLB_PATH),
        export_format="GLB",
        use_selection=True,
        export_apply=False,
        export_animations=False,
        export_cameras=False,
        export_lights=False,
        export_extras=True,
        export_yup=True,
    )

    setup_studio()
    bpy.ops.object.select_all(action="DESELECT")
    asset.select_set(True)
    bpy.context.view_layer.objects.active = asset
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_PATH))
    bpy.ops.render.render(write_still=True)

    stats = {
        "asset": "stand-grand",
        "dimensions_m": [round(value, 3) for value in dimensions],
        "rows": ROWS,
        "seats": ROWS * 66,
        "triangles": triangles,
        "vertices": len(asset.data.vertices),
        "materials": len({polygon.material_index for polygon in asset.data.polygons}),
        "glb_bytes": GLB_PATH.stat().st_size,
        "blend_bytes": BLEND_PATH.stat().st_size,
        "png_bytes": PNG_PATH.stat().st_size,
        "glb": str(GLB_PATH),
        "blend": str(BLEND_PATH),
        "png": str(PNG_PATH),
    }
    print("STAND_GRAND_STATS=" + json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main()
