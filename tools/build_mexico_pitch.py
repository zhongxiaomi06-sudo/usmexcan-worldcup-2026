from pathlib import Path

import bpy
from mathutils import Vector


ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "build/fresh-world/assets/pitch.glb"
TEXTURE = ROOT / "build/fresh-world/mexico-assets/pitch-grass.jpg"
OUTPUT = ROOT / "build/fresh-world/mexico-assets/mexico-pitch.glb"
BLEND = ROOT / "build/fresh-world/mexico-assets/mexico-pitch.blend"
PREVIEW = ROOT / "build/fresh-world/mexico-assets/mexico-pitch-preview.png"


def point_at(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    bpy.ops.import_scene.gltf(filepath=str(INPUT))
    image = bpy.data.images.load(str(TEXTURE))
    image.pack()
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH":
            continue
        uv = obj.data.uv_layers.get("PitchMeters") or obj.data.uv_layers.new(name="PitchMeters")
        obj.data.uv_layers.active = uv
        uv.active_render = True
        for polygon in obj.data.polygons:
            for loop_index in polygon.loop_indices:
                vertex = obj.data.vertices[obj.data.loops[loop_index].vertex_index].co
                uv.data[loop_index].uv = ((vertex.x + 52.5) / 105.0, (vertex.y + 34.0) / 68.0)
        for material in obj.data.materials:
            if not material or not material.name.startswith("fresh-pitch"):
                continue
            material.use_nodes = True
            tree = material.node_tree
            tree.nodes.clear()
            output = tree.nodes.new("ShaderNodeOutputMaterial")
            principled = tree.nodes.new("ShaderNodeBsdfPrincipled")
            principled.inputs["Base Color"].default_value = (1, 1, 1, 1)
            principled.inputs["Roughness"].default_value = 0.88
            texture = tree.nodes.new("ShaderNodeTexImage")
            texture.image = image
            texture.extension = "REPEAT"
            uv_node = tree.nodes.new("ShaderNodeUVMap")
            uv_node.uv_map = "PitchMeters"
            tree.links.new(uv_node.outputs["UV"], texture.inputs["Vector"])
            tree.links.new(texture.outputs["Color"], principled.inputs["Base Color"])
            tree.links.new(principled.outputs["BSDF"], output.inputs["Surface"])
            material.diffuse_color = (1, 1, 1, 1)
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
    bpy.ops.export_scene.gltf(
        filepath=str(OUTPUT),
        export_format="GLB",
        use_selection=True,
        export_apply=False,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_yup=True,
    )
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "TEXTURE"
    scene.display.shading.show_shadows = True
    scene.display.shading.show_cavity = True
    scene.display.shading.cavity_type = "BOTH"
    scene.render.resolution_x = 1400
    scene.render.resolution_y = 950
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    bpy.ops.object.camera_add(location=(0, -82, 82))
    camera = bpy.context.object
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 124
    point_at(camera, (0, 0, 0))
    scene.camera = camera
    scene.world = bpy.data.worlds.new("PitchPreviewWorld")
    scene.world.color = (0.4, 0.45, 0.5)
    bpy.ops.object.light_add(type="AREA", location=(0, -25, 55))
    bpy.context.object.data.energy = 1600
    bpy.context.object.data.shape = "DISK"
    bpy.context.object.data.size = 35
    scene.render.filepath = str(PREVIEW)
    bpy.ops.render.render(write_still=True)
    print(OUTPUT)


if __name__ == "__main__":
    main()
