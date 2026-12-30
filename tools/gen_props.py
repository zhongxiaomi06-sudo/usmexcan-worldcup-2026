#!/usr/bin/env python3
"""gen_props.py — 程序化生成世界杯道具 GLB(纯标准库,低模卡通风格)。

产出(exported/world-cup/modules/<rid>/model.glb + meta.json):
  module-football       足球(细分二十面体,黑白面片,内嵌 football_module.lua,带 trigger)
  module-goal           足球门(白色门柱+横梁+半透明球网)
  module-corner-flag    角旗(白杆+红三角旗)
  module-stand          看台(灰色基座+蓝/红座椅带)

GLB 结构对齐官方模组(参照 module-speed-boost-shoe):
  asset.extras.gameGenRuntimeModule = {bindings, editor, meta, scripts, runtimeBehaviorSourceHash}
  顶点色 COLOR_0 承载配色(材质 baseColorFactor 为白,相乘生效)。
"""

from __future__ import annotations

import hashlib
import json
import math
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from zaoworld.glb import GlbFile, save_glb, load_glb
from zaoworld.validate import validate_glb

ROOT = Path(__file__).resolve().parent.parent
MODULES = ROOT / "exported" / "world-cup" / "modules"
LUA_DIR = ROOT / "gameplay" / "lua"

WHITE = (1.0, 1.0, 1.0, 1.0)
BLACK = (0.08, 0.08, 0.08, 1.0)
GOAL_WHITE = (0.95, 0.95, 0.95, 1.0)
NET_GREEN = (0.3, 0.7, 0.4, 0.35)
FLAG_RED = (0.85, 0.15, 0.15, 1.0)
POLE_WHITE = (0.92, 0.92, 0.92, 1.0)
STAND_GREY = (0.55, 0.58, 0.62, 1.0)
SEAT_BLUE = (0.15, 0.35, 0.85, 1.0)
SEAT_RED = (0.8, 0.2, 0.25, 1.0)


# ---------- 网格构建 ----------

class MeshBuilder:
    """累积 (位置, 法线) 顶点与索引,按颜色分材质组 primitives。

    注:2026-10-15 实测编辑器渲染管线不吃 COLOR_0 顶点色,
    颜色必须烘到材质 baseColorFactor(每个颜色一个材质)。"""

    def __init__(self) -> None:
        self.parts: dict[int, dict] = {}  # material_idx -> {verts:[], idxs:[]}
        self._mat_of_color: dict[tuple, int] = {}

    def mat_index(self, color) -> int:
        key = tuple(round(c, 4) for c in color)
        if key not in self._mat_of_color:
            self._mat_of_color[key] = len(self._mat_of_color)
        return self._mat_of_color[key]

    def materials(self) -> list[dict]:
        mats = []
        for color, idx in sorted(self._mat_of_color.items(), key=lambda kv: kv[1]):
            m = {
                "name": f"mat_{idx}",
                "doubleSided": True,
                "pbrMetallicRoughness": {"baseColorFactor": list(color), "metallicFactor": 0.1, "roughnessFactor": 0.7},
            }
            if color[3] < 1.0:
                m["alphaMode"] = "BLEND"
            mats.append(m)
        return mats

    def _add_vert(self, part: dict, p, n, c) -> int:
        part["verts"].append((p, n, c))
        return len(part["verts"]) - 1

    def add_box(self, mat, cx, cy, cz, sx, sy, sz, color) -> None:
        """轴对齐盒子,逐面法线(平直着色)。mat 参数忽略,按 color 分材质。"""
        part = self.parts.setdefault(self.mat_index(color), {"verts": [], "idxs": []})
        x0, x1 = cx - sx / 2, cx + sx / 2
        y0, y1 = cy - sy / 2, cy + sy / 2
        z0, z1 = cz - sz / 2, cz + sz / 2
        faces = [
            ((0, 0, 1), [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]),
            ((0, 0, -1), [(x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0)]),
            ((0, 1, 0), [(x0, y1, z1), (x1, y1, z1), (x1, y1, z0), (x0, y1, z0)]),
            ((0, -1, 0), [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)]),
            ((1, 0, 0), [(x1, y0, z1), (x1, y0, z0), (x1, y1, z0), (x1, y1, z1)]),
            ((-1, 0, 0), [(x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)]),
        ]
        for n, quad in faces:
            base = len(part["verts"])
            for p in quad:
                self._add_vert(part, p, n, color)
            part["idxs"] += [base, base + 1, base + 2, base, base + 2, base + 3]

    def add_tri(self, mat, p1, p2, p3, color) -> None:
        """双面三角形(旗面),法线取叉乘。mat 参数忽略,按 color 分材质。"""
        part = self.parts.setdefault(self.mat_index(color), {"verts": [], "idxs": []})
        ux, uy, uz = (p2[i] - p1[i] for i in range(3))
        vx, vy, vz = (p3[i] - p1[i] for i in range(3))
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
        n = (nx / ln, ny / ln, nz / ln)
        base = len(part["verts"])
        for p in (p1, p2, p3):
            self._add_vert(part, p, n, color)
        part["idxs"] += [base, base + 1, base + 2]

    def add_icosphere(self, mat: int, cx, cy, cz, r, color_of) -> None:
        """细分 1 级的二十面体(80 面),逐面平直着色,color_of(face_idx, centroid)->颜色。"""
        t = (1 + math.sqrt(5)) / 2
        verts = [
            (-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0),
            (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
            (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1),
        ]
        verts = [tuple(v[i] / math.sqrt(1 + t * t) for i in range(3)) for v in verts]
        faces = [
            (0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11),
            (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
            (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9),
            (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1),
        ]
        # 细分 1 级
        mid_cache = {}

        def mid(a, b):
            key = tuple(sorted((a, b)))
            if key not in mid_cache:
                m = tuple((verts[a][i] + verts[b][i]) / 2 for i in range(3))
                ln = math.sqrt(sum(c * c for c in m))
                mid_cache[key] = len(verts)
                verts.append(tuple(c / ln for c in m))
            return mid_cache[key]

        tris = []
        for a, b, c in faces:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            tris += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]

        for fi, (a, b, c) in enumerate(tris):
            pa, pb, pc = verts[a], verts[b], verts[c]
            centroid = tuple((pa[i] + pb[i] + pc[i]) / 3 for i in range(3))
            color = color_of(fi, centroid)
            part = self.parts.setdefault(self.mat_index(color), {"verts": [], "idxs": []})
            ux, uy, uz = (pb[i] - pa[i] for i in range(3))
            vx, vy, vz = (pc[i] - pa[i] for i in range(3))
            nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
            n = (nx / ln, ny / ln, nz / ln)
            base = len(part["verts"])
            for p in (pa, pb, pc):
                wp = (cx + p[0] * r, cy + p[1] * r, cz + p[2] * r)
                self._add_vert(part, wp, n, color)
            part["idxs"] += [base, base + 1, base + 2]


def build_glb(path: Path, builder: MeshBuilder, materials: list[dict] | None, extras: dict) -> None:
    """把 MeshBuilder 的内容写成最小合法 glTF 2.0 GLB。materials 传 None 时按颜色自动生成。"""
    materials = builder.materials() if materials is None else materials
    bin_data = bytearray()
    accessors, buffer_views, primitives = [], [], []

    def push_view(data: bytes, target: int) -> int:
        while len(bin_data) % 4:
            bin_data.append(0)
        buffer_views.append({"buffer": 0, "byteOffset": len(bin_data), "byteLength": len(data), "target": target})
        bin_data.extend(data)
        return len(buffer_views) - 1

    for mat_idx in sorted(builder.parts):
        part = builder.parts[mat_idx]
        pos = [v[0] for v in part["verts"]]
        nrm = [v[1] for v in part["verts"]]
        pos_bytes = b"".join(struct.pack("<fff", *p) for p in pos)
        nrm_bytes = b"".join(struct.pack("<fff", *n) for n in nrm)
        idx_bytes = b"".join(struct.pack("<I", i) for i in part["idxs"])
        mins = [min(p[i] for p in pos) for i in range(3)]
        maxs = [max(p[i] for p in pos) for i in range(3)]
        accessors.append({"bufferView": push_view(pos_bytes, 34962), "componentType": 5126, "count": len(pos), "type": "VEC3", "min": mins, "max": maxs})
        pa = len(accessors) - 1
        accessors.append({"bufferView": push_view(nrm_bytes, 34962), "componentType": 5126, "count": len(nrm), "type": "VEC3"})
        na = len(accessors) - 1
        accessors.append({"bufferView": push_view(idx_bytes, 34963), "componentType": 5125, "count": len(part["idxs"]), "type": "SCALAR"})
        ia = len(accessors) - 1
        primitives.append({"attributes": {"POSITION": pa, "NORMAL": na}, "indices": ia, "material": mat_idx})

    gltf = {
        "asset": {"version": "2.0", "generator": "gen_props.py", "extras": extras},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "name": "model"}],
        "meshes": [{"primitives": primitives}],
        "materials": materials,
        "accessors": accessors,
        "bufferViews": buffer_views,
        "buffers": [{"byteLength": len(bin_data)}],
    }
    save_glb(GlbFile(json=gltf, bin_chunk=bytes(bin_data)), path)


# ---------- 模组装配 ----------

def make_extras(resource_id: str, display_name: str, summary: str, *, trigger: dict | None = None, scripts: dict[str, str] | None = None) -> dict:
    meta = {
        "schemaVersion": 3,
        "resourceId": resource_id,
        "displayName": display_name,
        "category": "prop",
        "summary": summary,
        "scale": [1.0, 1.0, 1.0],
        "attributes": {"": {"trigger": trigger}} if trigger else {},
    }
    bindings = []
    script_map = {}
    if scripts:
        for sid in scripts:
            bindings.append({"enabled": True, "fields": [], "script": sid, "targetPath": ""})
        script_map = {sid: {"content": src} for sid, src in scripts.items()}
        concat = "".join(scripts[sid] for sid in scripts)
        meta["runtimeBehaviorSourceHash"] = "sha256:" + hashlib.sha256(concat.encode("utf-8")).hexdigest()
    module = {
        "bindings": bindings,
        "editor": {"modelType": 2, "resourceType": 1, "style": 2},
        "meta": meta,
        "scripts": script_map,
    }
    return {"gameGenRuntimeModule": module}


def write_module(resource_id: str, display_name: str, summary: str, build_mesh, materials=None, *, trigger=None, script_files=None) -> Path:
    builder = MeshBuilder()
    build_mesh(builder)
    scripts = None
    if script_files:
        scripts = {name: (LUA_DIR / name).read_text(encoding="utf-8") for name in script_files}
    extras = make_extras(resource_id, display_name, summary, trigger=trigger, scripts=scripts)
    mod_dir = MODULES / resource_id
    mod_dir.mkdir(parents=True, exist_ok=True)
    glb_path = mod_dir / "model.glb"
    build_glb(glb_path, builder, materials, extras)
    # meta.json 旁路一份(与 GLB 内嵌一致,便于查阅)
    (mod_dir / "meta.json").write_text(json.dumps(extras["gameGenRuntimeModule"]["meta"], ensure_ascii=False, indent=2), encoding="utf-8")
    report = validate_glb(glb_path)
    if not report.ok:
        report.print()
        raise ValueError(f"{resource_id} 未通过校验")
    print(f"已生成 {resource_id}: {glb_path.stat().st_size} 字节,校验通过")
    return glb_path


# ---------- 四个道具 ----------

def gen_football() -> None:
    def mesh(b: MeshBuilder) -> None:
        b.add_icosphere(None, 0.0, 0.25, 0.0, 0.25, lambda fi, c: BLACK if (fi * 7) % 10 < 2 else WHITE)

    write_module(
        "module-football", "足球", "世界杯比赛用球:碰到即踢,进球自动回中圈.",
        mesh,
        trigger={"shape": "box", "size": [1.5, 1.5, 1.5], "center": [0, 0.25, 0]},
        script_files=["football_module.lua"],
    )


def gen_goal() -> None:
    """球门:开口朝 +x,立柱沿 z=±3.66,高 2.44,球网在 -x 侧。"""
    def mesh(b: MeshBuilder) -> None:
        b.add_box(None, 0, 1.22, -3.66, 0.12, 2.44, 0.12, GOAL_WHITE)   # 左柱
        b.add_box(None, 0, 1.22, 3.66, 0.12, 2.44, 0.12, GOAL_WHITE)    # 右柱
        b.add_box(None, 0, 2.44, 0, 0.12, 0.12, 7.44, GOAL_WHITE)       # 横梁
        b.add_box(None, -0.9, 1.22, 0, 0.06, 2.44, 7.32, NET_GREEN)     # 后网
        b.add_box(None, -0.45, 1.22, -3.66, 0.9, 2.44, 0.06, NET_GREEN) # 左侧网
        b.add_box(None, -0.45, 1.22, 3.66, 0.9, 2.44, 0.06, NET_GREEN)  # 右侧网

    write_module(
        "module-goal", "足球球门", "7.32m 标准球门,白色门框配绿色球网.",
        mesh,
        [
            {"name": "frame_mat", "doubleSided": False, "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.2, "roughnessFactor": 0.4}},
            {"name": "net_mat", "doubleSided": True, "alphaMode": "BLEND", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.0, "roughnessFactor": 0.9}},
        ],
    )


def gen_corner_flag() -> None:
    def mesh(b: MeshBuilder) -> None:
        b.add_box(None, 0, 0.75, 0, 0.05, 1.5, 0.05, POLE_WHITE)                       # 杆
        b.add_tri(None, (0, 1.5, 0), (0, 1.1, 0), (0.45, 1.3, 0), FLAG_RED)           # 旗面
        b.add_tri(None, (0, 1.5, 0), (0.45, 1.3, 0), (0, 1.1, 0), FLAG_RED)           # 背面

    write_module(
        "module-corner-flag", "角旗", "球场四角标志旗,白杆红三角旗.",
        mesh,
        [
            {"name": "pole_mat", "doubleSided": False, "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.1, "roughnessFactor": 0.5}},
            {"name": "flag_mat", "doubleSided": True, "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.0, "roughnessFactor": 0.8}},
        ],
    )


def gen_stand() -> None:
    """看台:80m 长基座 + 两层座椅带(长边沿 x 轴)。"""
    def mesh(b: MeshBuilder) -> None:
        b.add_box(None, 0, 1.5, 0, 80.0, 3.0, 8.0, STAND_GREY)   # 基座
        b.add_box(None, 0, 3.5, -1.0, 80.0, 1.0, 6.0, SEAT_BLUE) # 下层座椅
        b.add_box(None, 0, 4.5, -2.0, 80.0, 1.0, 4.0, SEAT_RED)  # 上层座椅

    write_module(
        "module-stand", "观众看台", "体育场看台,灰基座配蓝红座椅带.",
        mesh,
        [
            {"name": "base_mat", "doubleSided": False, "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.0, "roughnessFactor": 0.9}},
            {"name": "seat_blue_mat", "doubleSided": False, "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.0, "roughnessFactor": 0.8}},
            {"name": "seat_red_mat", "doubleSided": False, "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.0, "roughnessFactor": 0.8}},
        ],
    )


def main() -> int:
    gen_football()
    gen_goal()
    gen_corner_flag()
    gen_stand()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
