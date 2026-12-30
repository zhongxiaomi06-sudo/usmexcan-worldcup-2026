"""Lua 脚本注入 / 移除：直接改写 GLB 的 gameGenRuntimeModule，不经过编辑器 UI。

payload 形态对齐 worldplay-toolkit-core 的 EmbeddedRuntimePayloadCodec：
    scripts:  {scriptId: {content, type: 1}}
    bindings: [{enabled, fields: [], script: scriptId, targetPath}]
    meta.runtimeBehaviorSourceHash: "sha256:" + sha256(按 bindings 顺序拼接的脚本文本)
    version: 3

hash 算法已对真实模组（module-speed-boost-shoe）验证一致。
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from .glb import GlbFile, load_glb, save_glb


def set_runtime_model_geometry(glb: GlbFile) -> bool:
    """把 Runtime Module 标记为模块组装(Geometry)，避免误走 Topology/插片树校验。"""
    module = _runtime_module(glb)
    editor = module.setdefault("editor", {})
    if editor.get("modelType") == 2:
        return False
    editor["modelType"] = 2
    return True


def _runtime_module(glb: GlbFile) -> dict:
    extras = glb.json.setdefault("asset", {}).setdefault("extras", {})
    return extras.setdefault("gameGenRuntimeModule", {})


def _behavior_hash(module: dict) -> str | None:
    """按 bindings 顺序拼接被绑定脚本的 content，算 sha256。"""
    scripts = module.get("scripts") or {}
    parts: list[str] = []
    for binding in module.get("bindings") or []:
        node = scripts.get(binding.get("script") or "")
        if isinstance(node, dict):
            parts.append(str(node.get("content") or ""))
        elif isinstance(node, str):
            parts.append(node)
    concatenated = "".join(parts)
    if not concatenated:
        return None
    return "sha256:" + hashlib.sha256(concatenated.encode("utf-8")).hexdigest()


def _refresh_hash(module: dict) -> None:
    meta = module.setdefault("meta", {})
    digest = _behavior_hash(module)
    if digest:
        meta["runtimeBehaviorSourceHash"] = digest
    else:
        meta.pop("runtimeBehaviorSourceHash", None)


def inject_script(
    glb: GlbFile,
    script_id: str,
    source: str,
    *,
    target_path: str = "",
    enabled: bool = True,
) -> None:
    """注入（或覆盖）一个 Lua 脚本并按 targetPath 绑定。

    script_id 约定用文件名（如 "match_manager.lua"）。
    同 script_id + target_path 的绑定已存在时不重复添加。
    """
    module = _runtime_module(glb)
    scripts = module.setdefault("scripts", {})
    scripts[script_id] = {"content": source, "type": 1}

    bindings = module.setdefault("bindings", [])
    if not any(
        b.get("script") == script_id and b.get("targetPath", "") == target_path
        for b in bindings
    ):
        bindings.append(
            {"enabled": enabled, "fields": [], "script": script_id, "targetPath": target_path}
        )

    module["version"] = 3
    _refresh_hash(module)


def remove_script(glb: GlbFile, script_id: str) -> bool:
    """移除脚本及其所有绑定，返回是否有改动。"""
    module = _runtime_module(glb)
    scripts = module.get("scripts") or {}
    if script_id not in scripts:
        return False
    del scripts[script_id]
    module["bindings"] = [
        b for b in module.get("bindings") or [] if b.get("script") != script_id
    ]
    _refresh_hash(module)
    return True


def inject_script_in_file(
    glb_path: str | Path,
    script_path: str | Path,
    *,
    script_id: str | None = None,
    target_path: str = "",
    out_path: str | Path | None = None,
) -> None:
    """CLI 用：读 GLB → 注入 .lua 文件 → 写回（默认原地覆盖）。"""
    glb = load_glb(glb_path)
    sid = script_id or Path(script_path).name
    inject_script(glb, sid, Path(script_path).read_text(encoding="utf-8"), target_path=target_path)
    save_glb(glb, out_path or glb_path)
