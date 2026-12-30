"""脚本↔资产对账校验器(回应三条事故教训:不猜 API、脚本资产对账、强制校验)。

zw.py validate <目标>  —— 目标可以是:
    模组 GLB        校验内嵌脚本与该 GLB 的资产结构契约
    scene.data      校验场景:摆放 uri 可解析、脚本注册/绑定闭环、出生点接地
    exported 目录    批量校验所有模组 GLB

校验项:
    GLB:
      V1 Lua 代码块配对(function/if/for/while ↔ end)
      V2 脚本里 GameObject.Find/ transform.Find 引用的节点名必须存在于节点树
      V3 含 OnActorTriggerEnter 的模组,meta.attributes 必须配置 trigger
      V4 bindings 引用的 scriptId 必须存在于 scripts
    场景:
      V5 aigcModelData.uri 必须匹配上传 uri 形态且在 assets-cache.json 里
         (改过的资产必须重新注册拿新 assetId,否则预览管道拉不到)
      V6 runtimeScripts 与 runtimeScriptBindings 闭环
      V7 出生点 y 必须接近地表(防空降坠落)
"""

from __future__ import annotations

import json
import re
import sys
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from .export import load_scene_data
from .glb import load_glb
from .module_uri import _ASSET_ID_RE, _DIRECT_UPLOAD_RE, _UPLOAD_RE

LUA_API_CALLBACKS = {
    # 已实证(线上模组 pi-auto-pickup.lua 在跑)
    "Start", "Update", "OnDestroy", "OnActorTriggerEnter", "OnActorTriggerExit",
}

# 已实证的 Unity Lua 事件签名(来源:App 内 CLR 事件表 + 官方示例)
# start/cancel 类事件无参,perform 类事件带 Vector2——禁止按类比发明参数
KNOWN_EVENT_SIGNATURES = {
    "onMoveInputStart": 0, "onMoveInputCancel": 0, "onMoveInputPerform": 1,
    "onLookInputStart": 0, "onLookInputCancel": 0, "onLookInputPerform": 1,
    "onJumpInputStart": 0, "onJumpInputCancel": 0, "onJumpInputPerform": 1,
}


@dataclass
class Issue:
    rule: str
    target: str
    message: str


@dataclass
class Report:
    issues: list[Issue] = field(default_factory=list)

    def add(self, rule: str, target: str, message: str) -> None:
        self.issues.append(Issue(rule, target, message))

    @property
    def ok(self) -> bool:
        return not self.issues

    def print(self) -> None:
        if self.ok:
            print("校验通过,无问题")
            return
        for i in self.issues:
            print(f"[{i.rule}] {i.target}: {i.message}")
        print(f"共 {len(self.issues)} 个问题")


def _lua_block_balance(source: str) -> tuple[int, int]:
    src = "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("--")
    )
    opens = len(re.findall(r"\b(function|if|for|while)\b", src))
    closes = len(re.findall(r"\bend\b", src))
    return opens, closes


def _collect_node_names(nodes: list[dict]) -> set[str]:
    names: set[str] = set()
    for n in nodes:
        names.add(n.get("name", ""))
        names |= _collect_node_names(n.get("children", []))
    return names


def validate_glb(glb_path: str | Path, report: Report | None = None) -> Report:
    report = report or Report()
    target = Path(glb_path).name
    glb = load_glb(glb_path)
    scripts = glb.scripts
    node_names = _collect_node_names(glb.node_tree())

    for sid, src in scripts.items():
        # V1 块配对
        opens, closes = _lua_block_balance(src)
        if opens != closes:
            report.add("V1", f"{target}:{sid}", f"Lua 块不配对({opens} opener vs {closes} end)")
        # V2 节点引用存在性
        for m in re.finditer(r'(?:GameObject\.Find|transform\.Find)\(\s*"([^"]+)"\s*\)', src):
            if m.group(1) not in node_names:
                report.add("V2", f"{target}:{sid}", f"Find(\"{m.group(1)}\") 在节点树中不存在(已知: {sorted(node_names)})")
        # 事件签名抽查:已知事件写了参数即报错
        for ev, argc in KNOWN_EVENT_SIGNATURES.items():
            m = re.search(rf"function\s+\w*\.?{ev}\s*\(([^)]*)\)", src)
            if m:
                actual = 0 if not m.group(1).strip() else len(m.group(1).split(","))
                if actual != argc:
                    report.add("V1", f"{target}:{sid}", f"事件 {ev} 应为 {argc} 参,实际 {actual} 参(官方文档签名,勿按类比发明)")

    # V3 触发器依赖
    joined = "\n".join(scripts.values())
    if "OnActorTriggerEnter" in joined or "OnActorTriggerExit" in joined:
        attrs = glb.meta.get("attributes") or {}
        has_trigger = any(isinstance(a, dict) and a.get("trigger") for a in attrs.values())
        if not has_trigger:
            report.add("V3", target, "脚本依赖 OnActorTriggerEnter/Exit 但 meta.attributes 未配置 trigger")

    # V4 绑定闭环
    for b in glb.bindings:
        sid = b.get("script", "")
        if sid and sid not in scripts:
            report.add("V4", target, f"binding 引用不存在的脚本: {sid}")

    # V8 Runtime Module 必须走 Geometry/模块组装。Topology(1) 会把根 Renderer
    # 送进一体铸造的插片树校验，项目加载时报 Leaves/Trunk 结构错误。
    runtime = glb.runtime_module
    if runtime and (runtime.get("editor") or {}).get("modelType") != 2:
        report.add("V8", target, "Runtime Module 的 editor.modelType 必须为 2(Geometry/模块组装)")
    return report


def validate_scene(
    scene_path: str | Path,
    assets_cache: str | Path | None = None,
    report: Report | None = None,
) -> Report:
    report = report or Report()
    target = Path(scene_path).name
    scene = load_scene_data(scene_path)
    pcg = scene.pcg
    nodes = pcg.get("nodeTransformDatas", [])

    # V5 摆放实例 uri 必须可解析
    cached_uris: set[str] = set()
    if assets_cache and Path(assets_cache).exists():
        cached_uris = set(json.loads(Path(assets_cache).read_text(encoding="utf-8")).get("assetCache", {}).keys())
    for n in nodes:
        amd = n.get("aigcModelData")
        if not amd:
            continue
        uri = amd.get("uri", "")
        if not (_UPLOAD_RE.search(uri) or _DIRECT_UPLOAD_RE.search(uri) or _ASSET_ID_RE.search(uri)):
            report.add("V5", f"{target}:{n.get('nodeName')}", f"uri 不是上传/资产形态(需经编辑器注册拿 assetId): {uri}")
        elif cached_uris and uri not in cached_uris:
            report.add("V5", f"{target}:{n.get('nodeName')}", f"uri 不在 assets-cache(可能已被新上传替换): ...{uri[-60:]}")

    # V6 场景脚本闭环
    scripts = pcg.get("runtimeScripts", {})
    for sid, reg in scripts.items():
        if not reg.get("content"):
            report.add("V6", f"{target}:{sid}", "runtimeScript 缺 content")
        else:
            opens, closes = _lua_block_balance(reg["content"])
            if opens != closes:
                report.add("V6", f"{target}:{sid}", f"Lua 块不配对({opens} vs {closes})")
    for n in nodes:
        for b in n.get("runtimeScriptBindings") or []:
            if b.get("scriptId") not in scripts:
                report.add("V6", f"{target}:{n.get('nodeName')}", f"绑定了未注册的脚本: {b.get('scriptId')}")

    # V9 普通场景脚本 ID 必须是 UUID v4；ModuleScript 继续以 referencePath 为键。
    for sid, reg in scripts.items():
        if reg.get("isModuleScript") is True:
            continue
        try:
            parsed = uuid.UUID(sid)
            valid = parsed.version == 4 and str(parsed) == sid.lower()
        except (ValueError, AttributeError):
            valid = False
        if not valid:
            report.add("V9", f"{target}:{sid}", "普通 runtime scriptId 必须是 UUID v4")
        if reg.get("referencePath") == "":
            report.add("V9", f"{target}:{sid}", "空 referencePath 非法，应省略该字段")

    # V10 已知 AI 站位常量损坏：数值与中文注释直接相连会令 Lua 解析失败。
    for sid, reg in scripts.items():
        content = reg.get("content")
        if isinstance(content, str) and re.search(
            r"local HOME_X, HOME_Z = [-\d.]+, [-\d.]+站位", content
        ):
            report.add("V10", f"{target}:{sid}", "AI 站位常量与注释粘连，Lua 语法非法")

    # V7 出生点接地
    spawn_ids = {s.get("id") for s in pcg.get("spawnPointData", [])}
    for n in nodes:
        if n["id"] in spawn_ids and n["pos"]["y"] > 5.0:
            report.add("V7", f"{target}:出生点", f"y={n['pos']['y']} 悬空,会坠落重生循环")
    return report


def validate_dir(exported_dir: str | Path, report: Report | None = None) -> Report:
    report = report or Report()
    for glb_path in sorted(Path(exported_dir).glob("modules/*/model.glb")):
        validate_glb(glb_path, report)
    return report
