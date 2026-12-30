from pathlib import Path
import math

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "joker-street"
ASSETS = OUT / "assets"


def point_at(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def main():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(ASSETS / "joker-master.glb"))
    imported = [obj for obj in bpy.context.scene.objects if obj not in before]
    armatures = [obj for obj in imported if obj.type == "ARMATURE"]
    bpy.context.scene.frame_set(1)
    bpy.context.view_layer.update()
    meshes = [obj for obj in imported if obj.type == "MESH"]
    lowest = min((obj.matrix_world @ Vector(corner)).z for obj in meshes for corner in obj.bound_box)
    for obj in imported:
        if obj.parent not in imported:
            obj.location.z -= lowest
    for obj in meshes:
        for modifier in obj.modifiers:
            if modifier.type == "ARMATURE":
                modifier.show_viewport = False
        decimate = obj.modifiers.new("Realtime silhouette preserving decimation", "DECIMATE")
        decimate.ratio = 0.14
        decimate.use_collapse_triangulate = True
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_move_to_index(modifier=decimate.name, index=0)
        bpy.ops.object.modifier_apply(modifier=decimate.name)
        for modifier in obj.modifiers:
            if modifier.type == "ARMATURE":
                modifier.show_viewport = True
    for image in bpy.data.images:
        if image.source == "FILE" and max(image.size) > 2048:
            image.scale(2048, 2048)
            image.pack()
    scene = bpy.context.scene
    scene.render.fps = 30
    scene.frame_start = 1
    scene.frame_end = 33
    for frame in (8, 24):
        scene.frame_set(frame)
        bpy.ops.wm.save_as_mainfile(filepath=str(ASSETS / "joker-realtime.blend"))
        bpy.ops.export_scene.gltf(filepath=str(ASSETS / "joker.glb"), export_format="GLB",
                                  export_animations=True, export_force_sampling=True)
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 32
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 800
    scene.render.resolution_y = 1000
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 0.6
    world = bpy.data.worlds.new("Character review daylight")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.56, 0.66, 0.77, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.6
    scene.world = world
    bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, -0.015))
    plane = bpy.context.object
    material = bpy.data.materials.new("Review neutral ground")
    material.diffuse_color = (0.17, 0.19, 0.20, 1)
    plane.data.materials.append(material)
    bpy.ops.object.camera_add(location=(2.7, -4.6, 2.25))
    camera = bpy.context.object
    point_at(camera, (0, 0, 0.92))
    camera.data.lens = 62
    scene.camera = camera
    for name, location, energy, size, color in (
        ("Key", (-3, -4, 6), 700, 4, (1.0, 0.88, 0.73)),
        ("Fill", (3, -2, 4), 450, 3, (0.68, 0.82, 1.0)),
        ("Rim", (0, 3, 5), 800, 3, (1.0, 0.96, 0.85)),
    ):
        data = bpy.data.lights.new(name, "AREA")
        data.energy = energy
        data.shape = "DISK"
        data.size = size
        data.color = color
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        obj.location = location
        point_at(obj, (0, 0, 0.9))
    for frame in (8, 24):
        scene.frame_set(frame)
        scene.render.filepath = str(OUT / "draft" / f"joker-review-{frame:03d}.png")
        bpy.ops.render.render(write_still=True)
    print({"vertices": sum(len(obj.data.vertices) for obj in scene.objects if obj.type == "MESH" and obj != plane),
           "armatures": len(armatures), "glb": str(ASSETS / "joker.glb")}, flush=True)


if __name__ == "__main__":
    main()
