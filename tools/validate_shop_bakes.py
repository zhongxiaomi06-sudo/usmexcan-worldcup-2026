#!/usr/bin/env python3
import json
import struct
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SHOPS = ["cafe-b", "market-c", "bakery-d", "bookstore-e", "pharmacy-f"]
PARTS = ["architecture", "furniture", "service", "props"]
TYPES = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
DTYPES = {5120: "i1", 5121: "u1", 5122: "u2", 5123: "u2", 5125: "u4", 5126: "f4"}


def load(path):
    raw = path.read_bytes()
    if raw[:4] != b"glTF":
        raise ValueError(f"Invalid GLB: {path}")
    length = struct.unpack_from("<I", raw, 12)[0]
    document = json.loads(raw[20:20 + length])
    binary = raw[28 + length:]
    return document, binary


def accessor(document, binary, index):
    source = document["accessors"][index]
    view = document["bufferViews"][source["bufferView"]]
    dtype = np.dtype("<" + DTYPES[source["componentType"]])
    count = TYPES[source["type"]]
    offset = view.get("byteOffset", 0) + source.get("byteOffset", 0)
    stride = view.get("byteStride", count * dtype.itemsize)
    return np.array(np.ndarray((source["count"], count), dtype=dtype, buffer=binary, offset=offset, strides=(stride, dtype.itemsize)), copy=True)


def matrix(node):
    if "matrix" in node:
        return np.array(node["matrix"], dtype=np.float64).reshape(4, 4).T
    translation = node.get("translation", [0, 0, 0])
    rotation = node.get("rotation", [0, 0, 0, 1])
    scale = node.get("scale", [1, 1, 1])
    x, y, z, w = rotation
    result = np.eye(4)
    result[:3, :3] = np.array([
        [1 - 2 * (y*y + z*z), 2 * (x*y - z*w), 2 * (x*z + y*w)],
        [2 * (x*y + z*w), 1 - 2 * (x*x + z*z), 2 * (y*z - x*w)],
        [2 * (x*z - y*w), 2 * (y*z + x*w), 1 - 2 * (x*x + y*y)],
    ]) @ np.diag(scale)
    result[:3, 3] = translation
    return result


def inspect(path):
    document, binary = load(path)
    parents = {child: index for index, node in enumerate(document.get("nodes", [])) for child in node.get("children", [])}
    minimum = np.full(3, np.inf)
    maximum = np.full(3, -np.inf)
    triangles = 0
    nonidentity = []

    def world(index):
        node = document["nodes"][index]
        return (world(parents[index]) @ matrix(node)) if index in parents else matrix(node)

    for index, node in enumerate(document.get("nodes", [])):
        transform = world(index)
        if not np.allclose(np.linalg.norm(transform[:3, :3], axis=0), np.ones(3), atol=1e-6):
            nonidentity.append(node.get("name", str(index)))
        if "mesh" not in node:
            continue
        for primitive in document["meshes"][node["mesh"]]["primitives"]:
            positions = accessor(document, binary, primitive["attributes"]["POSITION"]).astype(np.float64)
            positions = positions @ transform[:3, :3].T + transform[:3, 3]
            minimum = np.minimum(minimum, positions.min(axis=0))
            maximum = np.maximum(maximum, positions.max(axis=0))
            triangles += document["accessors"][primitive["indices"]]["count"] // 3
    return {"triangles": triangles, "min": minimum.tolist(), "max": maximum.tolist(), "nonidentity": nonidentity}


def main():
    records = []
    failures = []
    for shop in SHOPS:
        for part in PARTS:
            directory = ROOT / "build/joker-street/photoreal/shops" / shop
            source = inspect(directory / "glb" / f"{part}.glb")
            baked = inspect(directory / "baked" / f"{part}.glb")
            bound_error = np.abs(np.array(source["min"] + source["max"]) - np.array(baked["min"] + baked["max"])).max()
            record = {"shop": shop, "part": part, "sourceTriangles": source["triangles"], "bakedTriangles": baked["triangles"], "maxBoundErrorMeters": float(bound_error), "nonidentityNodes": baked["nonidentity"]}
            if source["triangles"] != baked["triangles"]:
                failures.append(f"{shop}/{part}: triangles {source['triangles']} != {baked['triangles']}")
            if bound_error > 0.0002:
                failures.append(f"{shop}/{part}: bound error {bound_error}")
            if baked["nonidentity"]:
                failures.append(f"{shop}/{part}: nonidentity nodes {baked['nonidentity']}")
            records.append(record)
    output = ROOT / "build/joker-street/photoreal/shop-bake-validation.json"
    output.write_text(json.dumps({"status": "PASS" if not failures else "FAIL", "receivers": records, "failures": failures}, indent=2) + "\n")
    print(json.dumps({"status": "PASS" if not failures else "FAIL", "checked": len(records), "failures": failures, "output": str(output)}, indent=2))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
