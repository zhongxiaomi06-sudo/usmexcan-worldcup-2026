#!/usr/bin/env python3
import argparse
import json
import math
import struct
from pathlib import Path

import numpy as np
from pyogrio.raw import read
from pyproj import Transformer

CLASSES = {
    "restaurant": [0.95, 0.45, 0.12, 1],
    "fast_food": [0.85, 0.16, 0.12, 1],
    "cafe": [0.55, 0.31, 0.15, 1],
    "food_court": [0.65, 0.25, 0.65, 1],
    "bakery": [0.95, 0.72, 0.22, 1],
    "pub": [0.25, 0.65, 0.35, 1],
    "bar": [0.25, 0.65, 0.35, 1],
}
FACES = [
    (0, 1, 2), (0, 2, 3), (4, 6, 5), (4, 7, 6),
    (0, 4, 5), (0, 5, 1), (1, 5, 6), (1, 6, 2),
    (2, 6, 7), (2, 7, 3), (3, 7, 4), (3, 4, 0),
]
NORMALS = [
    (0, 0, -1), (0, 0, -1), (0, 0, 1), (0, 0, 1),
    (-1, 0, 0), (-1, 0, 0), (1, 0, 0), (1, 0, 0),
    (0, -1, 0), (0, -1, 0), (0, 1, 0), (0, 1, 0),
]


def write_glb(path, shops):
    vertices = []
    normals = []
    colors = []
    indices = []
    for shop in shops:
        x, y, z = shop["position"]
        color = CLASSES[shop["fclass"]]
        for dx, dy, dz in [
            (-0.22, -0.35, -0.22), (0.22, -0.35, -0.22), (0.22, 0.35, -0.22), (-0.22, 0.35, -0.22),
            (-0.22, -0.35, 0.22), (0.22, -0.35, 0.22), (0.22, 0.35, 0.22), (-0.22, 0.35, 0.22),
        ]:
            vertices.append([x + dx, y + dy, z + dz])
            colors.append(color)
        base = len(vertices) - 8
        for normal, (a, b, c) in zip(NORMALS, FACES):
            normals.extend([normal] * 3)
            indices.extend([base + a, base + b, base + c])
    vertex_bytes = np.asarray(vertices, dtype="<f4").tobytes()
    normal_bytes = np.asarray(normals, dtype="<f4").tobytes()
    color_bytes = np.asarray(colors, dtype="<f4").tobytes()
    index_bytes = np.asarray(indices, dtype="<u4").tobytes()
    views = [vertex_bytes, normal_bytes, color_bytes, index_bytes]
    buffer_views = []
    byte_offset = 0
    for data in views:
        buffer_views.append({"buffer": 0, "byteOffset": byte_offset, "byteLength": len(data)})
        byte_offset += len(data)
    doc = {
        "asset": {"version": "2.0", "generator": "taiwan-gis-shop-nodes"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"name": "shop-node-chunk", "mesh": 0}],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": len(vertices), "type": "VEC3", "min": np.min(vertices, axis=0).tolist(), "max": np.max(vertices, axis=0).tolist()},
            {"bufferView": 1, "componentType": 5126, "count": len(normals), "type": "VEC3"},
            {"bufferView": 2, "componentType": 5126, "count": len(colors), "type": "VEC4"},
            {"bufferView": 3, "componentType": 5125, "count": len(indices), "type": "SCALAR"},
        ],
        "meshes": [{"name": "real-shop-markers", "primitives": [{
            "attributes": {"POSITION": 0, "NORMAL": 1, "COLOR_0": 2},
            "indices": 3,
            "material": 0,
        }]}],
        "materials": [{
            "name": "shop-marker-vertex-colors",
            "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0, "roughnessFactor": 0.65},
        }],
        "bufferViews": buffer_views,
        "buffers": [{"byteLength": byte_offset}],
    }
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * ((4 - len(text) % 4) % 4)
    body = b"".join(views)
    path.write_bytes(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(text) + 8 + len(body)) + struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(body), 0x004E4942) + body)


def nearest_height(dem, transform, resolution, easting, northing):
    col = int((easting - transform.c) / resolution)
    row = int((transform.f - northing) / resolution)
    if 0 <= row < dem.shape[0] and 0 <= col < dem.shape[1] and np.isfinite(dem[row, col]):
        return max(0.0, float(dem[row, col]))
    return 0.0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--gpkg", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-per-chunk", type=int, default=2000)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((args.output.parent / "manifest.json").read_text(encoding="utf-8"))
    dem = np.load(args.output.parent / "elevation-meter.npy")
    resolution = manifest["demResolutionMeters"]
    from rasterio.transform import from_origin
    min_e, _, _, max_n = manifest["projectedBounds"]
    transform = from_origin(min_e, max_n, resolution, resolution)
    center_e = manifest["originTwd97"]["easting"]
    center_n = manifest["originTwd97"]["northing"]
    scale = manifest["horizontalScale"]
    transformer = Transformer.from_crs("EPSG:4326", "EPSG:3826", always_xy=True)
    _, _, geometries, rows = read(
        args.gpkg,
        layer="gis_osm_pois_free",
        columns=["osm_id", "fclass", "name"],
        where="fclass IN ('restaurant','fast_food','cafe','food_court','bakery','pub','bar') AND name <> ''",
    )
    shops = []
    for geometry, osm_id, fclass, name in zip(geometries, *rows):
        from shapely import from_wkb
        point = from_wkb(geometry)
        easting, northing = transformer.transform(point.x, point.y)
        if not (120.0 <= point.x <= 122.05 and 21.85 <= point.y <= 25.35):
            continue
        x = (easting - center_e) * scale
        y = (northing - center_n) * scale
        z = nearest_height(dem, transform, resolution, easting, northing) * scale + 0.37
        zone_x = min(3, max(0, int((point.x - 120.0) / 0.5)))
        zone_y = min(5, max(0, int((point.y - 21.8) / 0.6)))
        shops.append({
            "osmId": str(osm_id), "name": name, "fclass": fclass,
            "lon": point.x, "lat": point.y, "position": [x, z, -y],
            "zone": f"x{zone_x}y{zone_y}",
        })
    chunks = []
    grouped = {}
    for shop in shops:
        grouped.setdefault(shop["zone"], []).append(shop)
    for zone, items in sorted(grouped.items()):
        for start in range(0, len(items), args.max_per_chunk):
            chunk_items = items[start:start + args.max_per_chunk]
            chunk_id = f"{zone}-{start // args.max_per_chunk}"
            model_id = f"shops-{chunk_id}"
            write_glb(args.output / f"{model_id}.glb", chunk_items)
            chunks.append({"modelId": model_id, "zone": zone, "count": len(chunk_items), "shops": chunk_items})
    (args.output / "chunks.json").write_text(json.dumps([
        {"modelId": c["modelId"], "zone": c["zone"], "count": c["count"]} for c in chunks
    ], ensure_ascii=False, indent=2), encoding="utf-8")
    (args.output / "all-shops.json").write_text(json.dumps(shops, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"shops": len(shops), "chunks": len(chunks), "maxTriangles": max(c["count"] * 12 for c in chunks)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
