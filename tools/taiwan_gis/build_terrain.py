#!/usr/bin/env python3
import argparse
import json
import math
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image, ImageDraw
from pyproj import Transformer
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject

WGS84 = "EPSG:4326"
TWD97 = "EPSG:3826"
ANCHORS = [
    {"id": "ntu", "name": "國立臺灣大學", "lon": 121.5384571, "lat": 25.0168175, "source": "OSM relation/4007738"},
    {"id": "tainan-confucius", "name": "臺南孔子廟", "lon": 120.2042518, "lat": 22.9903049, "source": "OSM way/278521263"},
    {"id": "jiaobanian", "name": "噍吧哖事件紀念園區", "lon": 120.4599316, "lat": 23.1250649, "source": "OSM way/620111689"},
]


def largest_component(mask):
    labels = np.zeros(mask.shape, dtype=np.int32)
    sizes = {}
    current = 0
    rows, cols = mask.shape
    for row, col in np.argwhere(mask):
        if labels[row, col]:
            continue
        current += 1
        queue = deque([(int(row), int(col))])
        labels[row, col] = current
        size = 0
        while queue:
            y, x = queue.popleft()
            size += 1
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    ny, nx = y + dy, x + dx
                    if 0 <= ny < rows and 0 <= nx < cols and mask[ny, nx] and not labels[ny, nx]:
                        labels[ny, nx] = current
                        queue.append((ny, nx))
        sizes[current] = size
    return labels == max(sizes, key=sizes.get)


def project_dem(paths, resolution, bounds):
    min_lon, min_lat, max_lon, max_lat = bounds
    transformer = Transformer.from_crs(WGS84, TWD97, always_xy=True)
    eastings, northings = transformer.transform(
        [min_lon, min_lon, max_lon, max_lon], [min_lat, max_lat, min_lat, max_lat]
    )
    min_e, max_e = min(eastings), max(eastings)
    min_n, max_n = min(northings), max(northings)
    width = math.ceil((max_e - min_e) / resolution)
    height = math.ceil((max_n - min_n) / resolution)
    transform = from_origin(min_e, max_n, resolution, resolution)
    dem = np.full((height, width), np.nan, dtype=np.float32)
    for path in paths:
        with rasterio.open(path) as src:
            tile = np.full_like(dem, np.nan)
            reproject(
                source=rasterio.band(src, 1),
                destination=tile,
                src_transform=src.transform,
                src_crs=src.crs,
                src_nodata=src.nodata,
                dst_transform=transform,
                dst_crs=TWD97,
                dst_nodata=np.nan,
                resampling=Resampling.bilinear,
                num_threads=2,
            )
            valid = np.isfinite(tile)
            dem[valid] = tile[valid]
    return dem, transform, (min_e, min_n, max_e, max_n)


def compact_array(values):
    return "[" + ",".join(values) + "]"


def write_scad(path, points, faces, colors):
    terrain_dir = path / "scad" / "terrain"
    terrain_dir.mkdir(parents=True, exist_ok=True)
    for old_chunk in terrain_dir.glob("*.scad"):
        old_chunk.unlink()
    payloads = {}
    series = [
        ("points", points, lambda p: "[" + ",".join(f"{v:.3f}".rstrip("0").rstrip(".") for v in p) + "]"),
        ("faces", faces, lambda f: "[" + ",".join(str(v) for v in f) + "]"),
        ("colors", colors, lambda c: "[" + ",".join(f"{v:.2f}" for v in c) + "]"),
    ]
    for kind, values, formatter in series:
        for index in range(0, len(values), 500):
            chunk_index = index // 500
            name = f"{kind}-{chunk_index}.scad"
            payloads[name] = f"function taiwan_{kind}_{chunk_index}() = " + compact_array(
                formatter(value) for value in values[index:index + 500]
            ) + ";\n"
    for name, content in payloads.items():
        (terrain_dir / name).write_text(content, encoding="utf-8")
    return {name: len(content.encode("utf-8")) for name, content in payloads.items()}


def elevation_color(height):
    if height < 80:
        return np.array([0.35, 0.50, 0.25])
    if height < 500:
        return np.array([0.29, 0.43, 0.22])
    if height < 1500:
        return np.array([0.43, 0.43, 0.25])
    if height < 2500:
        return np.array([0.47, 0.39, 0.30])
    return np.array([0.65, 0.64, 0.60])


def write_preview(path, dem, mask, transform, resolution, anchors, projected_anchors):
    safe = np.where(mask, np.maximum(dem, 0), 0)
    dy, dx = np.gradient(safe, resolution)
    slope = np.hypot(dx, dy)
    shade = np.clip(0.82 - slope * 0.7, 0.42, 1.0)
    rgb = np.zeros((*dem.shape, 3), dtype=np.float32)
    rgb[:] = [0.07, 0.24, 0.38]
    for height in [0, 80, 500, 1500, 2500]:
        selected = mask & (safe >= height)
        rgb[selected] = elevation_color(height)
    rgb[mask] *= shade[mask, None]
    image = Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8), "RGB")
    scale = max(2, min(5, 1000 // image.width))
    image = image.resize((image.width * scale, image.height * scale), Image.Resampling.NEAREST)
    draw = ImageDraw.Draw(image)
    for anchor, (easting, northing) in zip(anchors, projected_anchors):
        x = (easting - transform.c) / resolution * scale
        y = (transform.f - northing) / resolution * scale
        draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill=(255, 70, 45), outline=(255, 255, 255), width=2)
        draw.text((x + 8, y - 7), anchor["id"], fill=(255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0))
    image.save(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--resolution", type=float, default=1500)
    parser.add_argument("--horizontal-scale", type=float, default=0.001)
    parser.add_argument("--vertical-exaggeration", type=float, default=1.0)
    args = parser.parse_args()

    paths = sorted(args.sources.glob("*.tif"))
    if not paths:
        raise SystemExit("No GeoTIFF tiles found")
    args.output.mkdir(parents=True, exist_ok=True)
    dem, transform, projected_bounds = project_dem(
        paths, args.resolution, (120.0, 21.85, 122.05, 25.35)
    )
    mask = largest_component(np.isfinite(dem) & (dem > 0.5))
    dem[~mask] = np.nan

    rows, cols = np.where(mask)
    min_e = transform.c + cols.min() * args.resolution
    max_e = transform.c + (cols.max() + 1) * args.resolution
    max_n = transform.f - rows.min() * args.resolution
    min_n = transform.f - (rows.max() + 1) * args.resolution
    center_e, center_n = (min_e + max_e) / 2, (min_n + max_n) / 2

    indices = np.full(mask.shape, -1, dtype=np.int32)
    points, colors = [], []
    for index, (row, col) in enumerate(zip(rows, cols)):
        indices[row, col] = index
        easting = transform.c + (col + 0.5) * args.resolution
        northing = transform.f - (row + 0.5) * args.resolution
        height = max(0.0, float(dem[row, col]))
        points.append([
            (easting - center_e) * args.horizontal_scale,
            (northing - center_n) * args.horizontal_scale,
            height * args.horizontal_scale * args.vertical_exaggeration,
        ])
        colors.append(elevation_color(height).tolist())

    faces = []
    for row in range(mask.shape[0] - 1):
        for col in range(mask.shape[1] - 1):
            a, b = indices[row, col], indices[row, col + 1]
            c, d = indices[row + 1, col + 1], indices[row + 1, col]
            valid = [int(v) for v in (a, b, c, d) if v >= 0]
            if len(valid) == 4:
                faces.extend([[int(a), int(b), int(c)], [int(a), int(c), int(d)]])
            elif len(valid) == 3:
                faces.append(valid)

    source_sizes = write_scad(args.output, points, faces, colors)
    total_source_bytes = sum(source_sizes.values())
    if total_source_bytes > 2 * 1024 * 1024 or any(v > 1024 * 1024 for v in source_sizes.values()):
        raise SystemExit(f"SCAD source limits exceeded: {source_sizes}")

    transformer = Transformer.from_crs(WGS84, TWD97, always_xy=True)
    projected_anchors = [transformer.transform(a["lon"], a["lat"]) for a in ANCHORS]
    for anchor, (easting, northing) in zip(ANCHORS, projected_anchors):
        anchor["twd97"] = {"easting": easting, "northing": northing}
        anchor["scad"] = {
            "x": (easting - center_e) * args.horizontal_scale,
            "y": (northing - center_n) * args.horizontal_scale,
            "z": None,
            "note": "Z must be sampled from final terrain; it is not sea-level by default",
        }

    np.save(args.output / "elevation-meter.npy", dem)
    (args.output / "anchors.json").write_text(
        json.dumps(ANCHORS, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    write_preview(
        args.output / "terrain-preview.png", dem, mask, transform,
        args.resolution, ANCHORS, projected_anchors
    )
    manifest = {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "source": "Copernicus DEM GLO-30 Public, 2021 release",
        "sourceTiles": [p.name for p in paths],
        "sourceCrs": WGS84,
        "workingCrs": TWD97,
        "verticalDatum": "EGM2008; visualization only, not survey-grade orthometric conversion",
        "demResolutionMeters": args.resolution,
        "horizontalScale": args.horizontal_scale,
        "verticalExaggeration": args.vertical_exaggeration,
        "geographicBounds": {"minLon": 120.0, "minLat": 21.85, "maxLon": 122.05, "maxLat": 25.35},
        "projectedBounds": projected_bounds,
        "originTwd97": {"easting": center_e, "northing": center_n},
        "elevationMaxMeters": float(np.nanmax(dem)),
        "vertices": len(points),
        "triangles": len(faces),
        "scadSourceBytes": source_sizes,
        "scadTotalBytes": total_source_bytes,
        "mainIslandOnly": True,
    }
    (args.output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
