"""场景组装：nodeTransformDatas 生成与 scene.data 写回。

节点字段全集对齐编辑器自写真值(project_wxxc7tqh 的「古老花树01」):
含 isStatic / riverDisplayData / waterAppearanceData / ugcAnimatorData /
text3DData / billboardPlantData 等完整槽位;摆放实例携带 aigcModelData +
assetData + glbSliceData + physicsColliderData,editorOnlyData 标记
nodeKind=combination 的组根。编辑器样例的 resourceRefs 不登记模型条目。
"""

from __future__ import annotations

import hashlib
import math
import random
import re
import uuid
from pathlib import Path

from .export import SceneData, load_scene_data, write_scene_data

# 节点上与摆放无关的扩展槽,默认全部为 None(与编辑器原生节点字段全集对齐,
# 真值来源: project_wxxc7tqh 里编辑器自写的「古老花树01」)
_NULL_SLOTS = (
    "aigcModelData",
    "terrainDisplayData",
    "waterDisplayData",
    "riverDisplayData",
    "localPrefabData",
    "appearanceData",
    "waterAppearanceData",
    "physicsColliderData",
    "assetData",
    "animatorData",
    "ugcAnimatorData",
    "glbSliceData",
    "lightData",
    "text3DData",
    "billboardPlantData",
)

# 编辑器原生默认碰撞体(古老花树01 实测)
_DEFAULT_COLLIDER = {
    "enableCollision": True,
    "dynamicFriction": 0.6,
    "staticFriction": 0.6,
    "bounciness": 0.0,
    "enableRigidBody": False,
    "mass": 1.0,
    "drag": 0.0,
    "angularDrag": 0.0,
    "useGravity": True,
    "isKinematic": False,
}


def _yaw_to_quat(rot_y_deg: float) -> dict:
    half = math.radians(rot_y_deg) / 2.0
    return {"x": 0.0, "y": math.sin(half), "z": 0.0, "w": math.cos(half)}


def new_node_id(existing_ids: set[int]) -> int:
    """生成不与现有节点冲突的非零 int32 id。"""
    while True:
        nid = random.randint(-2**31, 2**31 - 1)
        if nid != 0 and nid not in existing_ids:
            return nid


def make_node(
    node_id: int,
    name: str,
    *,
    tag: str = "Untagged",
    parent_id: int = 0,
    pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rot_y_deg: float = 0.0,
    scale: float | tuple[float, float, float] = 1.0,
) -> dict:
    """构造一个与编辑器输出同构的节点 dict。"""
    if isinstance(scale, (int, float)):
        scale = (scale, scale, scale)
    node = {
        "id": node_id,
        "nodeName": name,
        "pos": {"x": pos[0], "y": pos[1], "z": pos[2]},
        "rot": _yaw_to_quat(rot_y_deg),
        "scale": {"x": scale[0], "y": scale[1], "z": scale[2]},
        "tag": tag,
        "parentId": parent_id,
        "isActive": True,
        "layer": 0,
        "isGameMod": False,
        "editorOnlyData": {"isLock": False, "isGroupRoot": False, "editorData": ""},
    }
    for slot in _NULL_SLOTS:
        node[slot] = None
    return node


def _register_resource_ref(pcg: dict, ref_id: int, path_or_url: str, resource_type: int = 1) -> None:
    refs = pcg.setdefault("resourceRefs", [])
    if not any(r.get("id") == ref_id for r in refs):
        refs.append({"id": ref_id, "resourceType": resource_type, "pathOrUrl": path_or_url})


def place_module(
    pcg: dict,
    resource_id: str,
    *,
    pos: tuple[float, float, float],
    rot_y_deg: float = 0.0,
    scale: float | tuple[float, float, float] = 1.0,
    uri: str | None = None,
    asset_id: str = "",
    name: str | None = None,
    parent_id: int = 0,
) -> dict:
    """往场景摆一个模组实例，返回新建节点。

    节点结构对齐编辑器单模型创建链路:
    - aigcModelData: {uri, meshRefId: 0, isShowTex: True, opType: 2}
    - assetData: {uri, assetID}(assetID 未知时留空,由注册/编辑器补)
    - glbSliceData: {sourceUri, sourceMeshRefId: 0, slicePath: [], ...}
    - physicsColliderData: 默认碰撞体
    - editorOnlyData.editorData: {"nodeKind":"combination"}, isGroupRoot
    注意:编辑器样例的 resourceRefs 不登记模型条目,故不再写 resourceRefs。
    """
    nodes = pcg.setdefault("nodeTransformDatas", [])
    existing = {n["id"] for n in nodes}
    node_id = new_node_id(existing)

    module_uri = uri or resource_id
    node = make_node(
        node_id,
        name or resource_id,
        parent_id=parent_id,
        pos=pos,
        rot_y_deg=rot_y_deg,
        scale=scale,
    )
    node["isStatic"] = False
    node["aigcModelData"] = {
        "uri": module_uri,
        "meshRefId": 0,
        "isShowTex": True,
        "opType": 2,
    }
    node["assetData"] = {"uri": module_uri, "assetID": asset_id}
    node["glbSliceData"] = {
        "sourceUri": module_uri,
        "sourceMeshRefId": 0,
        "slicePath": [],
        "debugSlicePath": "",
        "isShowTex": True,
        "opType": 2,
    }
    node["physicsColliderData"] = dict(_DEFAULT_COLLIDER)
    node["editorOnlyData"] = {
        "isLock": False,
        "isGroupRoot": True,
        "editorData": '{"nodeKind":"combination"}',
    }
    nodes.append(node)
    return node


def register_script(
    pcg: dict,
    script_id: str,
    content: str,
    *,
    is_module_script: bool = False,
    reference_name: str | None = None,
    reference_path: str = "",
) -> str:
    """往 SerializePcgData 注册场景级脚本(runtimeScripts)。

    schema 见 worldplay-toolkit-core runtime-serialization-data.ts:
        runtimeScripts: {scriptId: {content, isModuleScript, referenceName, referencePath}}
    场景级脚本直接随 pcg.json 下发,不需要模组 GLB 重新上传——
    这是玩法脚本的主通道(GLB 内嵌脚本只用于模组自带行为)。
    """
    scripts = pcg.setdefault("runtimeScripts", {})
    runtime_id = script_id if is_module_script else runtime_script_id(script_id)
    registration = {
        "content": content,
        "isModuleScript": is_module_script,
        "referenceName": reference_name or script_id,
    }
    if reference_path:
        registration["referencePath"] = reference_path
    scripts[runtime_id] = registration
    return runtime_id


_UUID_V4 = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")


def runtime_script_id(value: str) -> str:
    """把可读脚本名稳定映射为运行时要求的 UUID v4。"""
    normalized = value.strip().lower()
    if _UUID_V4.fullmatch(normalized):
        return normalized
    raw = bytearray(hashlib.sha256(normalized.encode("utf-8")).digest()[:16])
    raw[6] = (raw[6] & 0x0F) | 0x40
    raw[8] = (raw[8] & 0x3F) | 0x80
    return str(uuid.UUID(bytes=bytes(raw)))


def normalize_runtime_scripts(pcg: dict) -> dict:
    """迁移旧文件名 scriptId，同步绑定，并修复已知 AI 站位行损坏。"""
    scripts = pcg.setdefault("runtimeScripts", {})
    mapping: dict[str, str] = {}
    normalized: dict[str, dict] = {}
    changed_scripts = 0
    changed_contents = 0
    for old_id, registration in scripts.items():
        if not isinstance(registration, dict):
            raise ValueError(f"runtimeScripts.{old_id} 不是对象")
        is_module = registration.get("isModuleScript") is True
        new_id = old_id if is_module else runtime_script_id(old_id)
        item = dict(registration)
        content = item.get("content")
        reference_name = str(item.get("referenceName") or old_id)
        if isinstance(content, str) and reference_name.startswith("player_ai_"):
            repaired = re.sub(
                r"(local HOME_X, HOME_Z = [-\d.]+, [-\d.]+)站位",
                r"\1 -- 站位",
                content,
            )
            if repaired != content:
                item["content"] = repaired
                changed_contents += 1
        if item.get("referencePath") == "":
            item.pop("referencePath")
        if is_module and item.get("referencePath") != old_id:
            raise ValueError(f"ModuleScript 键必须等于 referencePath: {old_id}")
        if new_id in normalized:
            raise ValueError(f"runtime script ID 冲突: {new_id}")
        normalized[new_id] = item
        mapping[old_id] = new_id
        if new_id != old_id or item != registration:
            changed_scripts += 1
    pcg["runtimeScripts"] = normalized

    changed_bindings = 0
    for node in pcg.get("nodeTransformDatas", []):
        for binding in node.get("runtimeScriptBindings") or []:
            old_id = binding.get("scriptId")
            if old_id in mapping and mapping[old_id] != old_id:
                binding["scriptId"] = mapping[old_id]
                changed_bindings += 1
    return {
        "changedScripts": changed_scripts,
        "changedBindings": changed_bindings,
        "changedContents": changed_contents,
        "mapping": mapping,
    }


def bind_script(node: dict, script_id: str) -> None:
    """把已注册的场景脚本绑到节点(runtimeScriptBindings)。"""
    runtime_id = runtime_script_id(script_id)
    bindings = node.setdefault("runtimeScriptBindings", [])
    if not any(b.get("scriptId") == runtime_id for b in bindings):
        bindings.append({"scriptId": runtime_id})


def set_spawn(pcg: dict, pos: tuple[float, float, float]) -> dict:
    """把出生点挪到指定位置（修正悬空出生点用）。返回出生点节点。"""
    spawn_ids = {s.get("id") for s in pcg.get("spawnPointData", [])}
    for node in pcg.get("nodeTransformDatas", []):
        if node["id"] in spawn_ids or node.get("tag") == "BornPoint":
            node["pos"] = {"x": pos[0], "y": pos[1], "z": pos[2]}
            return node
    raise KeyError("场景里没有出生点节点")


def set_audio(pcg: dict, uri: str, *, audio_type: int = 20, volume: int = 100) -> None:
    """替换场景背景音频 uri。"""
    audio = pcg.setdefault("audioData", {})
    audio["audioType"] = audio_type
    audio["volume"] = volume
    audio["uri"] = uri


def save_scene_data(scene: SceneData, path: str | Path, terrain_node_id: int = 0) -> None:
    Path(path).write_bytes(write_scene_data(scene, terrain_node_id))


def place_module_in_file(
    scene_path: str | Path,
    resource_id: str,
    *,
    pos: tuple[float, float, float],
    rot_y_deg: float = 0.0,
    scale: float | tuple[float, float, float] = 1.0,
    uri: str | None = None,
    name: str | None = None,
    out_path: str | Path | None = None,
) -> dict:
    """CLI 用：读 scene.data → 摆放 → 写回（默认原地覆盖）。"""
    scene = load_scene_data(scene_path)
    node = place_module(
        scene.pcg, resource_id, pos=pos, rot_y_deg=rot_y_deg, scale=scale, uri=uri, name=name
    )
    save_scene_data(scene, out_path or scene_path)
    return node
