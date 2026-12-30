from pathlib import Path
import argparse
import sys

import bpy

ROOT = Path(__file__).resolve().parent.parent


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--triangles", type=int, default=28000)
    parser.add_argument("--image-size", type=int, default=1024)
    args = parser.parse_args(argv)
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    bpy.ops.import_scene.gltf(filepath=str(args.input.resolve()))
    for obj in list(bpy.context.scene.objects):
        if obj.type == "MESH" and obj.name == "Icosphere":
            bpy.data.objects.remove(obj, do_unlink=True)
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    triangle_count = sum(sum(len(poly.vertices) - 2 for poly in obj.data.polygons) for obj in meshes)
    ratio = min(1.0, args.triangles / max(triangle_count, 1))
    for obj in meshes:
        for modifier in obj.modifiers:
            if modifier.type == "ARMATURE":
                modifier.show_viewport = False
        decimate = obj.modifiers.new("Official triangle budget", "DECIMATE")
        decimate.ratio = ratio
        decimate.use_collapse_triangulate = True
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_move_to_index(modifier=decimate.name, index=0)
        bpy.ops.object.modifier_apply(modifier=decimate.name)
        for modifier in obj.modifiers:
            if modifier.type == "ARMATURE":
                modifier.show_viewport = True
    for image in bpy.data.images:
        if image.source == "FILE" and max(image.size) > args.image_size:
            image.scale(args.image_size, args.image_size)
            image.pack()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(args.output.resolve()), export_format="GLB",
                              export_animations=True, export_force_sampling=True)
    remaining = sum(sum(len(poly.vertices) - 2 for poly in obj.data.polygons) for obj in meshes)
    print({"inputTriangles": triangle_count, "outputTriangles": remaining,
           "ratio": ratio, "bytes": args.output.stat().st_size}, flush=True)


if __name__ == "__main__":
    main()
