#!/usr/bin/env python3
"""GLB 读写（glTF 2.0 二进制容器）。

（2026-10-15 从 __pycache__/glb.cpython-314.pyc 反汇编重建）
"""
from __future__ import annotations

import json
import struct
from dataclasses import dataclass, field
from pathlib import Path

GLB_MAGIC = 0x46546C67  # b'glTF'
CHUNK_JSON = 0x4E4F534A  # b'JSON'
CHUNK_BIN = 0x004E4942  # b'BIN\x00'


class GlbFormatError(ValueError):
    pass


@dataclass
class GlbFile:
    """解析后的 GLB。"""

    json: dict
    bin_chunk: bytes = b""
    extra_chunks: list[tuple[int, bytes]] = field(default_factory=list)

    @property
    def extras(self) -> dict:
        return self.json.get("asset", {}).get("extras") or {}

    @property
    def runtime_module(self) -> dict:
        return self.extras.get("gameGenRuntimeModule") or {}

    @property
    def meta(self) -> dict:
        return self.runtime_module.get("meta") or {}

    @property
    def scripts(self) -> dict[str, str]:
        raw = self.runtime_module.get("scripts") or {}
        result = {}
        for name, value in raw.items():
            if isinstance(value, str):
                result[name] = value
            elif isinstance(value, dict):
                result[name] = value.get("content") or ""
        return result

    @property
    def bindings(self) -> list:
        return self.runtime_module.get("bindings") or []

    @property
    def resource_bundle(self) -> dict:
        return self.extras.get("worldplayResourceBundle") or {}

    @property
    def resource_id(self) -> str:
        return self.meta.get("resourceId") or self.resource_bundle.get("resourceId") or ""

    def stats(self) -> dict:
        j = self.json
        return {
            "resourceId": self.resource_id,
            "displayName": self.meta.get("displayName", ""),
            "category": self.meta.get("category", ""),
            "scenes": len(j.get("scenes", [])),
            "nodes": len(j.get("nodes", [])),
            "meshes": len(j.get("meshes", [])),
            "materials": len(j.get("materials", [])),
            "textures": len(j.get("textures", [])),
            "animations": len(j.get("animations", [])),
            "skins": len(j.get("skins", [])),
            "scriptCount": len(self.scripts),
            "bindingCount": len(self.bindings),
            "binBytes": len(self.bin_chunk),
        }

    def node_tree(self) -> list[dict]:
        j = self.json
        nodes = j.get("nodes", [])
        scene_idx = j.get("scene", 0)
        scenes = j.get("scenes", [])
        if not scenes:
            return []

        def build(idx: int) -> dict:
            n = nodes[idx]
            item = {"name": n.get("name", f"node_{idx}")}
            if "mesh" in n:
                item["mesh"] = n["mesh"]
            if "children" in n:
                item["children"] = [build(c) for c in n["children"]]
            return item

        return [build(r) for r in scenes[scene_idx].get("nodes", [])]


def parse_glb(data: bytes) -> GlbFile:
    if len(data) < 12:
        raise GlbFormatError("文件太小，不是 GLB")
    magic, version, total_len = struct.unpack_from("<III", data, 0)
    if magic != GLB_MAGIC:
        raise GlbFormatError(f"magic 错误: 0x{magic:08X}")
    if version != 2:
        raise GlbFormatError(f"仅支持 glTF 2.0 (version=2)，实际 {version}")
    if total_len != len(data):
        raise GlbFormatError(f"声明长度 {total_len} 与实际 {len(data)} 不一致")

    offset = 12
    json_chunk = None
    bin_chunk = b""
    extra: list[tuple[int, bytes]] = []
    while offset + 8 <= len(data):
        clen, ctype = struct.unpack_from("<II", data, offset)
        offset += 8
        payload = data[offset : offset + clen]
        offset += clen
        if ctype == CHUNK_JSON:
            json_chunk = json.loads(payload.decode("utf-8"))
        elif ctype == CHUNK_BIN:
            bin_chunk = payload
        else:
            extra.append((ctype, payload))

    if json_chunk is None:
        raise GlbFormatError("缺少 JSON chunk")
    return GlbFile(json=json_chunk, bin_chunk=bin_chunk, extra_chunks=extra)


def write_glb(glb: GlbFile) -> bytes:
    json_bytes = json.dumps(glb.json, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    json_bytes += b" " * ((4 - len(json_bytes) % 4) % 4)

    chunks = [(CHUNK_JSON, json_bytes)]
    if glb.bin_chunk:
        bin_bytes = glb.bin_chunk + b"\x00" * ((4 - len(glb.bin_chunk) % 4) % 4)
        chunks.append((CHUNK_BIN, bin_bytes))
    chunks.extend(glb.extra_chunks)

    body = b"".join(struct.pack("<II", len(p), t) + p for t, p in chunks)
    return struct.pack("<III", GLB_MAGIC, 2, 12 + len(body)) + body


def load_glb(path: str | Path) -> GlbFile:
    return parse_glb(Path(path).read_bytes())


def save_glb(glb: GlbFile, path: str | Path) -> None:
    Path(path).write_bytes(write_glb(glb))


def extract_scripts(glb: GlbFile, out_dir: str | Path) -> list[Path]:
    out = Path(out_dir)
    written: list[Path] = []
    for name, source in glb.scripts.items():
        safe = "".join(c if (c.isalnum() or c in "-_.") else "_" for c in name)
        if not safe.endswith(".lua"):
            safe += ".lua"
        target = out / safe
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(source, encoding="utf-8")
        written.append(target)
    return written
