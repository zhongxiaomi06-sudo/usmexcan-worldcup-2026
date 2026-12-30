import json
from pathlib import Path
import struct

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "build/fresh-world/district-assets/map-kingdom-category-colored.glb"
OUTPUT = ROOT / "build/fresh-world/district-assets/map-kingdom-colored-optimized.glb"
COMPONENT_DTYPES = {5120: "i1", 5121: "u1", 5122: "i2", 5123: "u2", 5125: "u4", 5126: "f4"}
TYPE_COUNTS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def load_glb(path):
    data = path.read_bytes()
    magic, version, declared_length = struct.unpack_from("<4sII", data)
    json_length, json_type = struct.unpack_from("<II", data, 12)
    if magic != b"glTF" or version != 2 or declared_length != len(data) or json_type != 0x4E4F534A:
        raise RuntimeError("Invalid GLB")
    document = json.loads(data[20:20 + json_length].decode("utf-8"))
    bin_header = 20 + json_length
    bin_length, bin_type = struct.unpack_from("<II", data, bin_header)
    if bin_type != 0x004E4942:
        raise RuntimeError("Missing GLB binary chunk")
    binary = data[bin_header + 8:bin_header + 8 + bin_length]
    return document, binary


def save_glb(path, document, binary):
    encoded = json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    encoded += b" " * ((-len(encoded)) % 4)
    binary = bytes(binary) + b"\0" * ((-len(binary)) % 4)
    length = 12 + 8 + len(encoded) + 8 + len(binary)
    with path.open("wb") as file:
        file.write(struct.pack("<4sII", b"glTF", 2, length))
        file.write(struct.pack("<II", len(encoded), 0x4E4F534A))
        file.write(encoded)
        file.write(struct.pack("<II", len(binary), 0x004E4942))
        file.write(binary)


def read_accessor(document, binary, index):
    accessor = document["accessors"][index]
    view = document["bufferViews"][accessor["bufferView"]]
    components = TYPE_COUNTS[accessor["type"]]
    dtype = np.dtype("<" + COMPONENT_DTYPES[accessor["componentType"]])
    offset = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    stride = view.get("byteStride", components * dtype.itemsize)
    array = np.ndarray(
        shape=(accessor["count"], components),
        dtype=dtype,
        buffer=binary,
        offset=offset,
        strides=(stride, dtype.itemsize),
    )
    return np.array(array, copy=True)


def local_matrix(node):
    if "matrix" in node:
        return np.array(node["matrix"], dtype=np.float64).reshape(4, 4).T
    translation = node.get("translation", [0, 0, 0])
    rotation = node.get("rotation", [0, 0, 0, 1])
    scale = node.get("scale", [1, 1, 1])
    x, y, z, w = rotation
    matrix = np.eye(4, dtype=np.float64)
    matrix[:3, :3] = np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ]) @ np.diag(scale)
    matrix[:3, 3] = translation
    return matrix


def world_matrices(document):
    nodes = document["nodes"]
    parents = {}
    for index, node in enumerate(nodes):
        for child in node.get("children", []):
            parents[child] = index
    cache = {}

    def resolve(index):
        if index not in cache:
            local = local_matrix(nodes[index])
            cache[index] = resolve(parents[index]) @ local if index in parents else local
        return cache[index]

    return [resolve(index) for index in range(len(nodes))]


def fingerprint(groups):
    triangles = []
    for positions, indices in groups:
        if len(indices) == 0:
            continue
        triangles.append(positions[indices.reshape(-1, 3)].reshape(-1, 9))
    if not triangles:
        return np.empty((0, 9))
    triangles = np.sort(np.concatenate(triangles).reshape(-1, 3, 3), axis=1).reshape(-1, 9)
    return np.unique(np.round(triangles, 4), axis=0)


def main():
    document, binary = load_glb(INPUT)
    nodes = document["nodes"]
    if document.get("skins"):
        raise RuntimeError("Unexpected skinned map")
    mesh_nodes = [index for index, node in enumerate(nodes) if "mesh" in node]
    if any(nodes[index].get("children") for index in mesh_nodes):
        raise RuntimeError("Mesh nodes with children require explicit reparenting")
    matrices = world_matrices(document)
    grouped = {}
    source_triangles = []
    for node_index in mesh_nodes:
        node = nodes[node_index]
        mesh = document["meshes"][node["mesh"]]
        world = matrices[node_index]
        linear = world[:3, :3]
        normal_matrix = np.linalg.inv(linear).T
        for primitive in mesh["primitives"]:
            attributes = primitive["attributes"]
            positions = read_accessor(document, binary, attributes["POSITION"]).astype(np.float64)
            positions = positions @ linear.T + world[:3, 3]
            if "NORMAL" in attributes:
                normals = read_accessor(document, binary, attributes["NORMAL"]).astype(np.float64)
                normals = normals @ normal_matrix.T
                normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12)
            else:
                normals = np.tile(np.array([0.0, 1.0, 0.0]), (len(positions), 1))
            if "TEXCOORD_0" in attributes:
                uv = read_accessor(document, binary, attributes["TEXCOORD_0"]).astype(np.float32)
            else:
                uv = np.zeros((len(positions), 2), dtype=np.float32)
            indices = read_accessor(document, binary, primitive["indices"]).reshape(-1).astype(np.uint32)
            material = primitive.get("material", -1)
            grouped.setdefault(material, []).append((positions, normals, uv, indices))
            source_triangles.append((positions, indices))
    before = fingerprint(source_triangles)
    output_binary = bytearray(binary)

    def append(array):
        offset = (len(output_binary) + 3) & ~3
        output_binary.extend(b"\0" * (offset - len(output_binary)))
        output_binary.extend(array.tobytes())
        view_index = len(document["bufferViews"])
        document["bufferViews"].append({"buffer": 0, "byteOffset": offset, "byteLength": array.nbytes})
        return view_index

    def accessor(array, component_type, accessor_type, include_bounds=False):
        view = append(array)
        result = {
            "bufferView": view,
            "componentType": component_type,
            "count": len(array),
            "type": accessor_type,
        }
        if include_bounds:
            result["min"] = np.min(array, axis=0).tolist()
            result["max"] = np.max(array, axis=0).tolist()
        index = len(document["accessors"])
        document["accessors"].append(result)
        return index

    keep = [index for index in range(len(nodes)) if index not in set(mesh_nodes)]
    remap = {old: new for new, old in enumerate(keep)}
    optimized_nodes = []
    for old in keep:
        node = dict(nodes[old])
        if "children" in node:
            node["children"] = [remap[child] for child in node["children"] if child in remap]
        optimized_nodes.append(node)
    for scene in document.get("scenes", []):
        scene["nodes"] = [remap[index] for index in scene.get("nodes", [])]
    root_index = next((index for index, node in enumerate(optimized_nodes) if node.get("name") == "MapRoot"), None)
    if root_index is None:
        raise RuntimeError("MapRoot not found")
    root_children = optimized_nodes[root_index].setdefault("children", [])
    optimized_meshes = []
    merged_triangles = []
    for material, parts in sorted(grouped.items()):
        positions = np.concatenate([part[0] for part in parts]).astype("<f4")
        normals = np.concatenate([part[1] for part in parts]).astype("<f4")
        uv = np.concatenate([part[2] for part in parts]).astype("<f4")
        indices = []
        offset = 0
        for part in parts:
            indices.append(part[3] + offset)
            offset += len(part[0])
        indices = np.concatenate(indices).astype("<u4")
        position_accessor = accessor(positions, 5126, "VEC3", True)
        normal_accessor = accessor(normals, 5126, "VEC3")
        uv_accessor = accessor(uv, 5126, "VEC2")
        index_accessor = accessor(indices, 5125, "SCALAR")
        material_name = document.get("materials", [{}])[material].get("name", str(material)) if material >= 0 else "unassigned"
        mesh = {
            "name": f"Merged_{material_name}",
            "primitives": [{
                "attributes": {"POSITION": position_accessor, "NORMAL": normal_accessor, "TEXCOORD_0": uv_accessor},
                "indices": index_accessor,
                **({"material": material} if material >= 0 else {}),
            }],
        }
        optimized_nodes.append({"name": mesh["name"], "mesh": len(optimized_meshes)})
        root_children.append(len(optimized_nodes) - 1)
        optimized_meshes.append(mesh)
        merged_triangles.append((positions.astype(np.float64), indices))
    after = fingerprint(merged_triangles)
    if before.shape != after.shape:
        raise RuntimeError(f"Triangle fingerprint mismatch: {before.shape} vs {after.shape}")
    geometry_error = float(np.max(np.abs(before - after))) if len(before) else 0.0
    if geometry_error > 0.0002:
        raise RuntimeError(f"Triangle geometry error exceeds tolerance: {geometry_error}")
    document["nodes"] = optimized_nodes
    document["meshes"] = optimized_meshes
    used_textures = sorted({material["pbrMetallicRoughness"]["baseColorTexture"]["index"] for material in document.get("materials", []) if "baseColorTexture" in material.get("pbrMetallicRoughness", {})})
    texture_remap = {old: new for new, old in enumerate(used_textures)}
    document["textures"] = [document["textures"][index] for index in used_textures]
    for material in document.get("materials", []):
        pbr = material.get("pbrMetallicRoughness", {})
        if "baseColorTexture" in pbr:
            pbr["baseColorTexture"]["index"] = texture_remap[pbr["baseColorTexture"]["index"]]
    used_images = sorted({texture["source"] for texture in document["textures"]})
    image_remap = {old: new for new, old in enumerate(used_images)}
    document["images"] = [document["images"][index] for index in used_images]
    for texture in document["textures"]:
        texture["source"] = image_remap[texture["source"]]
    document["buffers"][0]["byteLength"] = len(output_binary)
    save_glb(OUTPUT, document, output_binary)
    stats = {
        "source_node_count": len(nodes),
        "optimized_node_count": len(optimized_nodes),
        "source_mesh_count": len(mesh_nodes),
        "optimized_mesh_count": len(optimized_meshes),
        "non_mesh_node_count_preserved": len(keep),
        "triangle_count": len(before),
        "maximum_world_triangle_error_m": geometry_error,
        "geometry_fingerprint_equal": True,
        "textured_material_count": sum("baseColorTexture" in material.get("pbrMetallicRoughness", {}) for material in document.get("materials", [])),
        "textured_materials_with_base_color_factor": sum("baseColorTexture" in material.get("pbrMetallicRoughness", {}) and "baseColorFactor" in material.get("pbrMetallicRoughness", {}) for material in document.get("materials", [])),
        "size_bytes": OUTPUT.stat().st_size,
    }
    if stats["textured_material_count"] != stats["textured_materials_with_base_color_factor"]:
        raise RuntimeError("Material colors are incomplete")
    OUTPUT.with_name("map-kingdom-colored-optimized-stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main()
