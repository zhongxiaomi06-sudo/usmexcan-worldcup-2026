from pathlib import Path
import argparse
import sys

import bpy

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "joker-street"


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true")
    parser.add_argument("--path-tracing", action="store_true")
    parser.add_argument("--samples", type=int, default=24)
    parser.add_argument("--width", type=int, default=1280)
    args = parser.parse_args(argv)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES" if args.path_tracing else "BLENDER_EEVEE"
    if args.path_tracing:
        scene.cycles.samples = args.samples
        scene.cycles.use_denoising = True
        scene.cycles.adaptive_threshold = 0.08
    elif hasattr(scene, "eevee"):
        if hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = args.samples
        if hasattr(scene.eevee, "use_raytracing"):
            scene.eevee.use_raytracing = True
    scene.render.resolution_x = args.width
    scene.render.resolution_y = round(args.width * 9 / 16)
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.fps = 24
    scene.render.use_file_extension = True
    if hasattr(scene.render, "use_motion_blur"):
        scene.render.use_motion_blur = True
        scene.render.motion_blur_shutter = 0.35
    if args.test:
        scene.frame_set(144)
        scene.render.filepath = str(OUT / "draft" / "video-engine-test.png")
        bpy.ops.render.render(write_still=True)
        return
    frames = OUT / "frames"
    frames.mkdir(parents=True, exist_ok=True)
    scene.frame_start = 1
    scene.frame_end = 288
    scene.render.filepath = str(frames / "joker-")
    bpy.ops.render.render(animation=True)


if __name__ == "__main__":
    main()
