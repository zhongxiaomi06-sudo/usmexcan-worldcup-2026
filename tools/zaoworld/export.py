#!/usr/bin/env python3
"""scene.data（ZIP 包）读写与项目导出。

scene.data 是 ZIP：HeightMap_<id>.data / SplatMap_<id>_<i>.png /
MatCoverTex_<id>.png / SerializePcgData.json。
（2026-10-15 从 __pycache__/export.cpython-314.pyc 反汇编重建）
"""
from __future__ import annotations

import io
import json
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class SceneData:
    heightmap: bytes = b""
    splatmaps: list[bytes] = field(default_factory=list)
    mat_cover: bytes = b""
    pcg: dict = field(default_factory=dict)
    heightmap_name: str = ""
    splatmap_names: list[str] = field(default_factory=list)
    mat_cover_name: str = ""

    def stats(self) -> dict:
        return {
            "heightmapBytes": len(self.heightmap),
            "splatmapCount": len(self.splatmaps),
            "matCoverBytes": len(self.mat_cover),
            "pcgKeys": sorted(self.pcg.keys()),
        }


def parse_scene_data(data: bytes) -> SceneData:
    scene = SceneData()
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        for name in zf.namelist():
            payload = zf.read(name)
            if re.match(r"HeightMap_\d+\.data$", name):
                scene.heightmap = payload
                scene.heightmap_name = name
            elif re.match(r"SplatMap_\d+_\d+\.png$", name):
                scene.splatmaps.append(payload)
                scene.splatmap_names.append(name)
            elif re.match(r"MatCoverTex_\d+\.png$", name):
                scene.mat_cover = payload
                scene.mat_cover_name = name
            elif name == "SerializePcgData.json":
                scene.pcg = json.loads(payload.decode("utf-8"))
    return scene


def write_scene_data(scene: SceneData, terrain_node_id: int = 0) -> bytes:
    """把 SceneData 写回 scene.data ZIP。

    条目名优先沿用解析时记录的原始名；新造的场景按
    HeightMap_<terrainNodeId>.data / SplatMap_<terrainNodeId>_<i>.png /
    MatCoverTex_<terrainNodeId>.png 命名（与编辑器命名规则一致）。
    """
    hm_name = scene.heightmap_name or f"HeightMap_{terrain_node_id}.data"
    sp_names = scene.splatmap_names or [
        f"SplatMap_{terrain_node_id}_{i}.png" for i in range(len(scene.splatmaps))
    ]
    mc_name = scene.mat_cover_name or f"MatCoverTex_{terrain_node_id}.png"

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        if scene.heightmap:
            zf.writestr(hm_name, scene.heightmap)
        for name, sp in zip(sp_names, scene.splatmaps):
            zf.writestr(name, sp)
        if scene.mat_cover:
            zf.writestr(mc_name, scene.mat_cover)
        zf.writestr(
            "SerializePcgData.json",
            json.dumps(scene.pcg, ensure_ascii=False).encode("utf-8"),
        )
    return buf.getvalue()


def load_scene_data(path: str | Path) -> SceneData:
    return parse_scene_data(Path(path).read_bytes())

from .glb import extract_scripts, load_glb  # noqa: E402


def export_project(project_dir: str | Path, out_dir: str | Path) -> dict:
    """导出一个造世界项目，返回导出清单（同时写入 manifest.json）。

    产出结构：
        out_dir/
        ├── modules/<resourceId>/model.glb + meta.json + scripts/*.lua + stats.json
        ├── scene/heightmap.data + splatmap_*.png + mat_cover.png + pcg.json
        ├── env.json            # 天空盒/光照参数
        └── manifest.json       # 导出索引（二次开发入口）
    """
    project = Path(project_dir)
    out = Path(out_dir)
    if not project.is_dir():
        raise FileNotFoundError(f"项目目录不存在: {project}")

    manifest: dict = {
        "source": str(project),
        "project": {},
        "world": {},
        "modules": [],
        "scene": None,
        "env": None,
    }

    for name, key in (("project.json", "project"), ("world-config.json", "world")):
        f = project / name
        if f.exists():
            manifest[key] = json.loads(f.read_text(encoding="utf-8"))

    seen = set()
    for glb_path in sorted(project.glob("ai-sessions/workspace_*/package/*.glb")):
        try:
            glb = load_glb(glb_path)
        except Exception as exc:
            manifest["modules"].append({"source": str(glb_path), "error": str(exc)})
            continue
        rid = glb.resource_id or glb_path.stem
        if rid in seen:
            continue
        seen.add(rid)
        mod_dir = out / "modules" / rid
        mod_dir.mkdir(parents=True, exist_ok=True)
        (mod_dir / "model.glb").write_bytes(glb_path.read_bytes())
        if glb.meta:
            (mod_dir / "meta.json").write_text(
                json.dumps(glb.meta, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        scripts = extract_scripts(glb, mod_dir / "scripts")
        stats = glb.stats()
        (mod_dir / "stats.json").write_text(
            json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        manifest["modules"].append(
            {**stats, "dir": f"modules/{rid}", "scripts": [p.name for p in scripts]}
        )

    scene_file = project / "scene.data"
    if scene_file.exists():
        scene = load_scene_data(scene_file)
        scene_dir = out / "scene"
        scene_dir.mkdir(parents=True, exist_ok=True)
        if scene.heightmap:
            (scene_dir / "heightmap.data").write_bytes(scene.heightmap)
        for i, sp in enumerate(scene.splatmaps):
            (scene_dir / f"splatmap_{i}.png").write_bytes(sp)
        if scene.mat_cover:
            (scene_dir / "mat_cover.png").write_bytes(scene.mat_cover)
        if scene.pcg:
            (scene_dir / "pcg.json").write_text(
                json.dumps(scene.pcg, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        manifest["scene"] = scene.stats()

    env_file = project / "settings" / "env-param-overrides.json"
    if env_file.exists():
        env = json.loads(env_file.read_text(encoding="utf-8"))
        (out / "env.json").write_text(
            json.dumps(env, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        manifest["env"] = "env.json"

    out.mkdir(parents=True, exist_ok=True)
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest
