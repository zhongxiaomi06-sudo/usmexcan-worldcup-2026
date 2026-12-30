from pathlib import Path
import random

import numpy as np
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "build/fresh-world/district-assets/textures/grass_diff.jpg"
OUTPUT = ROOT / "build/fresh-world/mexico-assets/pitch-grass.jpg"


def main():
    random.seed(2026)
    source = Image.open(SOURCE).convert("RGB").resize((256, 256))
    texture = Image.new("RGB", (1024, 1024))
    for y in range(0, 1024, 256):
        for x in range(0, 1024, 256):
            texture.paste(source, (x, y))
    pixels = np.asarray(texture).astype(np.float32)
    yy, xx = np.mgrid[0:1024, 0:1024]
    pixels *= np.array([0.72, 1.08, 0.72], dtype=np.float32)
    stripe = np.where((xx // 73) % 2 == 0, 0.88, 1.08)
    pixels *= stripe[:, :, None]
    wear = np.zeros((1024, 1024), dtype=np.float32)
    for cx, cy, rx, ry, strength in [
        (90, 512, 115, 245, 0.24),
        (934, 512, 115, 245, 0.24),
        (512, 512, 85, 70, 0.11),
        (170, 230, 65, 90, 0.08),
        (850, 780, 70, 95, 0.08),
    ]:
        distance = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2
        wear = np.maximum(wear, np.clip(1.0 - distance, 0.0, 1.0) * strength)
    noise = np.array([[random.uniform(-8, 8) for _ in range(1024)] for _ in range(1024)], dtype=np.float32)
    pixels = pixels * (1.0 - wear[:, :, None]) + np.array([110, 104, 74], dtype=np.float32) * wear[:, :, None]
    pixels += noise[:, :, None]
    Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8), "RGB").save(OUTPUT, quality=94)
    print(OUTPUT)


if __name__ == "__main__":
    main()
