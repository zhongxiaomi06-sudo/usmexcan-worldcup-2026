import io
import json
from pathlib import Path

import numpy as np
from PIL import Image

from optimize_kingdom_map_glb import ROOT, load_glb, save_glb


INPUT = ROOT / "build/fresh-world/district-assets/map-kingdom-textured.glb"
OUTPUT = ROOT / "build/fresh-world/district-assets/map-kingdom-category-colored.glb"
TEXTURE_STEMS = {
    "grass": "grass",
    "concrete": "concrete",
    "asphalt": "asphalt",
    "roof_wood": "concrete",
    "sand": "concrete",
}


def srgb_to_linear(values):
    return np.where(values <= 0.04045, values / 12.92, ((values + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(values):
    return np.where(values <= 0.0031308, values * 12.92, 1.055 * np.maximum(values, 0.0) ** (1.0 / 2.4) - 0.055)


def main():
    document, binary = load_glb(INPUT)
    source_stats = json.loads(INPUT.with_name("map-kingdom-texture-stats.json").read_text(encoding="utf-8"))
    source_colors = {entry["material"]: entry["source_base_color_linear"] for entry in source_stats["materials"]}
    output_binary = bytearray(binary)
    category_textures = {}
    category_colors = {}
    for material in document.get("materials", []):
        category = material.get("extras", {}).get("texture_category")
        if category not in TEXTURE_STEMS:
            continue
        pbr = material.setdefault("pbrMetallicRoughness", {})
        target = np.array(source_colors[material["name"]][:3], dtype=np.float32)
        if category not in category_textures:
            source_texture = document["textures"][pbr["baseColorTexture"]["index"]]
            source_image = document["images"][source_texture["source"]]
            view = document["bufferViews"][source_image["bufferView"]]
            start = view.get("byteOffset", 0)
            encoded = binary[start:start + view["byteLength"]]
            pixels = np.asarray(Image.open(io.BytesIO(encoded)).convert("RGB"), dtype=np.float32) / 255.0
            linear = srgb_to_linear(np.clip(pixels, 0.0, 1.0))
            luminance = np.sum(linear * np.array([0.2126, 0.7152, 0.0722], dtype=np.float32), axis=2)
            modulation = np.clip(luminance / max(float(luminance.mean()), 1e-5), 0.45, 1.8) ** 0.8
            strength = 0.72 if category in {"roof_wood", "sand"} else 0.9
            modulation = 1.0 + (modulation - 1.0) * strength
            result = np.clip(target[None, None, :] * modulation[:, :, None], 0.0, 1.0)
            colored = np.clip(linear_to_srgb(result) * 255.0, 0, 255).astype(np.uint8)
            buffer = io.BytesIO()
            Image.fromarray(colored, "RGB").save(buffer, format="JPEG", quality=92)
            image_bytes = buffer.getvalue()
            offset = (len(output_binary) + 3) & ~3
            output_binary.extend(b"\0" * (offset - len(output_binary)))
            output_binary.extend(image_bytes)
            view_index = len(document["bufferViews"])
            document["bufferViews"].append({"buffer": 0, "byteOffset": offset, "byteLength": len(image_bytes)})
            image_index = len(document["images"])
            document["images"].append({"mimeType": "image/jpeg", "bufferView": view_index, "name": f"{category}_albedo"})
            texture_index = len(document["textures"])
            document["textures"].append({"source": image_index, "sampler": 0})
            category_textures[category] = texture_index
            category_colors[category] = target.tolist()
        pbr["baseColorTexture"]["index"] = category_textures[category]
        pbr["baseColorFactor"] = [1.0, 1.0, 1.0, 1.0]
    document["buffers"][0]["byteLength"] = len(output_binary)
    save_glb(OUTPUT, document, output_binary)
    stats = {
        "category_textures": category_textures,
        "category_colors": category_colors,
        "size_bytes": OUTPUT.stat().st_size,
        "method": "Five category-tinted 512px albedo textures; runtime-independent baseColorFactor=1",
    }
    OUTPUT.with_name("map-kingdom-category-colored-stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main()
