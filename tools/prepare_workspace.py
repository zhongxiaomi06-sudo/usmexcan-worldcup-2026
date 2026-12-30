#!/usr/bin/env python3
"""prepare-workspace.py — 工具链第五模块:workspace 准备 → agent 注册 回流。

把 exported/ 里的模组整理成编辑器 AI agent 认识的合规 workspace 结构:
    <project>/ai-sessions/workspace_<id>/
    ├── assets/module/<resourceId>/
    │   ├── topology/meta.json          # 紧凑 meta(与 package/meta.json 同内容)
    │   ├── scripts/*.lua               # 脚本(从 GLB 抽出,保持单一事实源)
    │   └── package/
    │       ├── model.glb
    │       ├── meta.json
    │       └── glb-structure.json      # 由我们的 GLB 解析器重新生成
    └── package/<resourceId>.glb        # 工作区级成品

用法:
    python3 tools/prepare-workspace.py module-speed-boost-shoe [module-xxx ...]
    python3 tools/prepare-workspace.py --all

完成后把打印的指令粘给编辑器 AI 对话即可完成注册(自然语言只当触发器)。
"""

from __future__ import annotations

import json
import random
import string
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from zaoworld.export import export_project  # noqa: F401  (保持包导入一致性)
from zaoworld.glb import load_glb, save_glb
from zaoworld.validate import validate_glb

ROOT = Path(__file__).resolve().parent.parent
MODULES_DIR = ROOT / "exported" / "world-cup" / "modules"
DEFAULT_PROJECT = Path.home() / "Library/Application Support/AI World Creator/projects/project_2z39p7q1"


def _workspace_id() -> str:
    return "workspace_" + "".join(random.choices(string.ascii_lowercase + string.digits, k=8))


def _glb_structure(glb_path: Path, resource_id: str, workspace_dir: Path) -> dict:
    """按观测样例(package/glb-structure.json schemaVersion 2)重新生成结构描述。"""
    glb = load_glb(glb_path)
    tree = glb.node_tree()
    nodes = glb.json.get("nodes", [])

    def count(nodes_list, depth=0):
        total, max_depth, meshes = 0, depth, 0
        for n in nodes_list:
            total += 1
            max_depth = max(max_depth, depth)
            if "mesh" in n:
                meshes += 1
            t, d, m = count(n.get("children", []), depth + 1)
            total, max_depth, meshes = total + t, max(max_depth, d), meshes + m
        return total, max_depth, meshes

    node_count, max_depth, mesh_count = count(tree)
    node_names = [n.get("name", f"node_{i}") for i, n in enumerate(nodes)]

    # 位置/旋转/缩放取 glTF 节点 TRS;bbox 用 mesh accessor 的 min/max 聚合(不含节点变换,近似)
    def node_entry(i: int, n: dict, parent_path: str | None, path: str) -> dict:
        t = n.get("translation", [0, 0, 0])
        r = n.get("rotation", [0, 0, 0, 1])
        s = n.get("scale", [1, 1, 1])
        entry = {
            "childCount": len(n.get("children", [])),
            "depth": path.count("/"),
            "kind": "mesh" if "mesh" in n else "group",
            "name": n.get("name", f"node_{i}"),
            "parentPath": parent_path,
            "path": path,
            "position": t,
            "quaternion": r,
            "rotationEuler": [0, 0, 0],
            "scale": s,
            "siblingIndex": 0,
        }
        return entry

    flat = [
        node_entry(i, n, None, n.get("name", f"node_{i}"))
        for i, n in enumerate(nodes)
    ]
    root_name = tree[0]["name"] if tree else "model"
    return {
        "schemaVersion": 2,
        "resourceId": resource_id,
        "displayName": glb.meta.get("displayName", resource_id),
        "workspaceId": str(workspace_dir),
        "exportedAtUtc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "files": {"model": "package/model.glb", "glbStructure": "package/glb-structure.json"},
        "root": {"name": root_name, "path": root_name},
        "tree": {
            "groupCount": node_count - mesh_count,
            "lineCount": 0,
            "maxDepth": max_depth,
            "meshCount": mesh_count,
            "namedNodeCount": len([n for n in node_names if n]),
            "nodeCount": node_count,
            "pointsCount": 0,
            "nodeNames": node_names,
        },
        "structure": flat[0] if flat else {},
        "nodes": flat,
    }


def prepare_module(resource_id: str, project_dir: Path, workspace: Path | None = None) -> Path:
    mod_dir = MODULES_DIR / resource_id
    glb_path = mod_dir / "model.glb"
    if not glb_path.exists():
        raise FileNotFoundError(f"模组不存在: {mod_dir}")

    # 强制校验:带病模组不进 workspace(事故教训三)
    report = validate_glb(glb_path)
    if not report.ok:
        report.print()
        raise ValueError(f"{resource_id} 未通过校验,拒绝进 workspace")

    glb = load_glb(glb_path)
    meta = glb.meta
    workspace = workspace or project_dir / "ai-sessions" / _workspace_id()
    asset_dir = workspace / "assets" / "module" / resource_id
    (asset_dir / "topology").mkdir(parents=True, exist_ok=True)
    (asset_dir / "package").mkdir(parents=True, exist_ok=True)
    (workspace / "package").mkdir(parents=True, exist_ok=True)

    # meta:topology 与 package 各放一份(观测样例如此)
    meta_text = json.dumps(meta, ensure_ascii=False, indent=2)
    (asset_dir / "topology" / "meta.json").write_text(meta_text, encoding="utf-8")
    (asset_dir / "package" / "meta.json").write_text(meta_text, encoding="utf-8")

    # GLB 与脚本(脚本以 GLB 内嵌为单一事实源抽出)
    (asset_dir / "package" / "model.glb").write_bytes(glb_path.read_bytes())
    (workspace / "package" / f"{resource_id}.glb").write_bytes(glb_path.read_bytes())
    scripts = glb.scripts
    if scripts:
        sdir = asset_dir / "scripts"
        sdir.mkdir(exist_ok=True)
        for sid, src in scripts.items():
            (sdir / sid).write_text(src, encoding="utf-8")

    (asset_dir / "package" / "glb-structure.json").write_text(
        json.dumps(_glb_structure(glb_path, resource_id, workspace), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return workspace


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if not a.startswith("--")]
    project_dir = DEFAULT_PROJECT
    for a in argv[1:]:
        if a.startswith("--project="):
            project_dir = Path(a.split("=", 1)[1]).expanduser()

    if "--all" in argv:
        targets = sorted(p.name for p in MODULES_DIR.iterdir() if (p / "model.glb").exists())
    else:
        targets = args
    if not targets:
        print(__doc__)
        return 1

    workspace = None
    for rid in targets:
        workspace = prepare_module(rid, project_dir, workspace)  # 同一批进同一 workspace
        print(f"已准备: {rid}")

    rel = workspace.name
    print()
    print("=" * 60)
    print("把下面这句粘到当前项目的编辑器 AI 对话即可完成注册:")
    print()
    print(f"  把 {rel} 里的模组加入资源库")
    print()
    print("=" * 60)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
