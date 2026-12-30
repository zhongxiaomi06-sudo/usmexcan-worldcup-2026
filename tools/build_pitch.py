#!/usr/bin/env python3
"""build_pitch.py — 纯代码组装世界杯球场 scene.data,零 prompt。

做的事：
1. 代码画 1024×1024 MatCoverTex:105×68m 标准比例球场
   (草坪双色条纹 + 边线/中线/中圈/禁区/球门区/点球点，布局参照 docs/ref-2d-games.md)
2. 修场景数据：出生点放回地面、换掉占位音频
3. 摆实例：广告板沿场边环形摆放(20 块),加速鞋道具 3 只

用法：
    python3 tools/build_pitch.py [输入目录=exported/world-cup/scene] [输出=build/world-cup/scene.data]

坐标约定：场地长轴沿 X(球门在 x=±52.5),宽沿 Z,中心为原点。
TERRAIN_WORLD_SIZE 是地形边长(米)的假设值，首次进编辑器后需校准。
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from zaoworld.export import SceneData, load_scene_data, write_scene_data
from zaoworld.pngutil import encode_png
from zaoworld.scene_build import (
    bind_script,
    place_module,
    register_script,
    set_audio,
    set_spawn,
)

# ---- 场地常量(米,105×68 标准场) ----
PITCH_LENGTH = 105.0
PITCH_WIDTH = 68.0
TERRAIN_WORLD_SIZE = 512.0  # 假设:地形块边长,待编辑器校准
TEXTURE_SIZE = 1024

# ---- 颜色(RGBA) ----
GRASS_LIGHT = (76, 175, 80, 255)
GRASS_DARK = (56, 142, 60, 255)
OUTSIDE = (39, 100, 44, 255)
LINE = (245, 245, 245, 255)

# ---- 模组 resourceId ----
MOD_AD_BOARD = "module-world-cup-2026-stadium-ad-board"
MOD_SPEED_SHOE = "module-speed-boost-shoe"
MOD_PLAYER = "module-argentina-soccer-player"

# AI 球员开球站位(客队,攻左门);玩家出生点即主队
AI_PLAYERS = [
    {"team": "away", "attack_dir": -1, "home": (10.0, 0.0)},
    {"team": "away", "attack_dir": -1, "home": (20.0, 15.0)},
    {"team": "away", "attack_dir": -1, "home": (20.0, -15.0)},
]

LUA_DIR = Path(__file__).resolve().parent.parent / "gameplay" / "lua"
REGISTERED_JSON = Path(__file__).resolve().parent.parent / "exported" / "world-cup" / "registered-modules.json"


def _load_registered() -> dict[str, dict]:
    """注册后的正式身份 {resourceId: {assetID, glbUri}}(agent import 后落盘)。"""
    if not REGISTERED_JSON.exists():
        return {}
    d = json.loads(REGISTERED_JSON.read_text(encoding="utf-8"))
    return {m["resourceId"]: m for m in d.get("modules", [])}


def _identity(rid: str, uri_map: dict, registered: dict) -> dict:
    """摆放用身份:优先注册后的正式 glbUri/assetID,其次 assets-cache 上传 uri。"""
    reg = registered.get(rid)
    if reg:
        return {"uri": reg["glbUri"], "asset_id": reg.get("assetID", "")}
    return {"uri": uri_map.get(rid), "asset_id": ""}

# TODO: 世界杯 BGM 上线后替换此占位 uri
BGM_URI = "hamlet-ugc/world-cup/stadium_bg.wav"

PX_PER_M = TEXTURE_SIZE / TERRAIN_WORLD_SIZE  # 2 px/m


def _to_px(x: float, z: float) -> tuple[int, int]:
    """世界坐标(米) → 纹理像素坐标。"""
    return (
        int((x + TERRAIN_WORLD_SIZE / 2) * PX_PER_M),
        int((z + TERRAIN_WORLD_SIZE / 2) * PX_PER_M),
    )


def _fill_rect(px: bytearray, x0: int, y0: int, x1: int, y1: int, color) -> None:
    x0, x1 = max(0, x0), min(TEXTURE_SIZE, x1)
    y0, y1 = max(0, y0), min(TEXTURE_SIZE, y1)
    row = bytes(color) * (x1 - x0)
    for y in range(y0, y1):
        px[y * TEXTURE_SIZE * 4 + x0 * 4 : y * TEXTURE_SIZE * 4 + x1 * 4] = row


def _stroke_circle(px: bytearray, cx: int, cy: int, r: float, width: int, color) -> None:
    r_out, r_in = r + width / 2, r - width / 2
    for y in range(max(0, int(cy - r_out)), min(TEXTURE_SIZE, int(cy + r_out) + 1)):
        for x in range(max(0, int(cx - r_out)), min(TEXTURE_SIZE, int(cx + r_out) + 1)):
            d2 = (x - cx) ** 2 + (y - cy) ** 2
            if r_in * r_in <= d2 <= r_out * r_out:
                i = (y * TEXTURE_SIZE + x) * 4
                px[i : i + 4] = bytes(color)


def paint_mat_cover() -> bytes:
    """画 1024×1024 球场俯视图,返回 PNG 字节。"""
    px = bytearray(bytes(OUTSIDE) * (TEXTURE_SIZE * TEXTURE_SIZE))

    half_l = PITCH_LENGTH / 2 * PX_PER_M
    half_w = PITCH_WIDTH / 2 * PX_PER_M
    cx = cy = TEXTURE_SIZE // 2
    left, right = int(cx - half_l), int(cx + half_l)
    top, bottom = int(cy - half_w), int(cy + half_w)

    # 草坪条纹(沿 X 分段,14 段 ≈ 7.5m 一段)
    stripe_w = (right - left) // 14
    for i in range(14):
        color = GRASS_LIGHT if i % 2 == 0 else GRASS_DARK
        _fill_rect(px, left + i * stripe_w, top, left + (i + 1) * stripe_w, bottom, color)

    lw = 2  # 线宽 px
    # 边线 + 中线
    _fill_rect(px, left, top, right, top + lw, LINE)
    _fill_rect(px, left, bottom - lw, right, bottom, LINE)
    _fill_rect(px, left, top, left + lw, bottom, LINE)
    _fill_rect(px, right - lw, top, right, bottom, LINE)
    _fill_rect(px, cx - lw // 2, top, cx + lw // 2 + 1, bottom, LINE)
    # 中圈 + 中点
    _stroke_circle(px, cx, cy, 9.15 * PX_PER_M, lw, LINE)
    _fill_rect(px, cx - 2, cy - 2, cx + 2, cy + 2, LINE)

    # 两端:禁区(16.5m × 40.32m)、球门区(5.5m × 18.32m)、点球点(11m)
    box_d, box_w = 16.5 * PX_PER_M, 40.32 / 2 * PX_PER_M
    goal_d, goal_w = 5.5 * PX_PER_M, 18.32 / 2 * PX_PER_M
    spot_d = 11 * PX_PER_M
    for sign in (-1, 1):  # -1 左门 +1 右门
        gx = left if sign < 0 else right
        bx0, bx1 = (gx, gx + box_d) if sign < 0 else (gx - box_d, gx)
        _stroke_rect(px, int(bx0), int(cy - box_w), int(bx1), int(cy + box_w), lw, LINE)
        sx0, sx1 = (gx, gx + goal_d) if sign < 0 else (gx - goal_d, gx)
        _stroke_rect(px, int(sx0), int(cy - goal_w), int(sx1), int(cy + goal_w), lw, LINE)
        sx = int(gx - sign * spot_d)  # 点球点在门线内侧 11m
        _fill_rect(px, sx - 2, cy - 2, sx + 2, cy + 2, LINE)

    return encode_png(TEXTURE_SIZE, TEXTURE_SIZE, px)


def _stroke_rect(px, x0, y0, x1, y1, lw, color) -> None:
    _fill_rect(px, x0, y0, x1, y0 + lw, color)
    _fill_rect(px, x0, y1 - lw, x1, y1, color)
    _fill_rect(px, x0, y0, x0 + lw, y1, color)
    _fill_rect(px, x1 - lw, y0, x1, y1, color)


def ad_board_ring() -> list[dict]:
    """广告板环形布局:长边各 8、短边各 4,朝场地中心。"""
    placements = []
    long_z = PITCH_WIDTH / 2 + 2.0
    short_x = PITCH_LENGTH / 2 + 3.0
    for i in range(8):
        x = -PITCH_LENGTH / 2 + (i + 0.5) * (PITCH_LENGTH / 8)
        placements.append(dict(pos=(x, 0.0, -long_z), rot_y_deg=0.0))
        placements.append(dict(pos=(x, 0.0, long_z), rot_y_deg=180.0))
    for i in range(4):
        z = -PITCH_WIDTH / 2 + (i + 0.5) * (PITCH_WIDTH / 4)
        placements.append(dict(pos=(-short_x, 0.0, z), rot_y_deg=90.0))
        placements.append(dict(pos=(short_x, 0.0, z), rot_y_deg=-90.0))
    return placements


SHOE_SPOTS = [(0.0, 0.0, 20.0), (0.0, 0.0, -20.0), (25.0, 0.0, 0.0)]


def _ai_script_variant(src: str, team: str, attack_dir: int, home: tuple[float, float]) -> str:
    """按球队/站位给 player_ai.lua 模板打配置补丁(改头部常量行)。"""
    src = re.sub(r'local TEAM = ".*"', f'local TEAM = "{team}"', src)
    src = re.sub(r"local ATTACK_DIR = [-\d.]+", f"local ATTACK_DIR = {attack_dir}", src)
    src = re.sub(
        r"local HOME_X, HOME_Z = [^\n]*",
        f"local HOME_X, HOME_Z = {home[0]}, {home[1]} -- 站位",
        src,
    )
    return src


def _setup_gameplay(pcg: dict, uri_map: dict, prop_parent: int, map_id: int) -> int:
    """注册玩法脚本 + 摆 AI 球员并绑定。返回新增节点数。"""
    added = 0
    if not LUA_DIR.is_dir():
        return added

    # 比赛管理器:挂地图根节点
    register_script(pcg, "match_manager.lua", (LUA_DIR / "match_manager.lua").read_text(encoding="utf-8"))
    # 足球脚本:注册备用(球模组生成后再绑定到球节点)
    register_script(pcg, "football.lua", (LUA_DIR / "football.lua").read_text(encoding="utf-8"))
    # 限时加速鞋:注册备用(模组内嵌脚本已被云 uri 锁定,场景级脚本待编辑器确认覆盖关系)
    register_script(pcg, "pickup_timed.lua", (LUA_DIR / "pickup_timed.lua").read_text(encoding="utf-8"))
    for n in pcg["nodeTransformDatas"]:
        if n["id"] == map_id:
            bind_script(n, "match_manager.lua")
            break

    # AI 球员:每实例一个打补丁的脚本变体
    registered = _load_registered()
    ai_template = (LUA_DIR / "player_ai.lua").read_text(encoding="utf-8")
    for i, spec in enumerate(AI_PLAYERS):
        node = place_module(
            pcg,
            MOD_PLAYER,
            pos=(spec["home"][0], 0.0, spec["home"][1]),
            name=f"AI球员-{i + 1}",
            parent_id=prop_parent,
            **_identity(MOD_PLAYER, uri_map, registered),
        )
        script_id = f"player_ai_{spec['team']}_{i}.lua"
        register_script(
            pcg,
            script_id,
            _ai_script_variant(ai_template, spec["team"], spec["attack_dir"], spec["home"]),
        )
        bind_script(node, script_id)
        added += 1
    return added


def build(
    in_dir: Path,
    out_path: Path,
    uri_map: dict[str, str] | None = None,
    *,
    with_gameplay: bool = True,
    with_mat_cover: bool = True,
) -> dict:
    """uri_map: {resourceId: 云端上传 uri},见 zaoworld.module_uri。
    不传则用 resourceId 占位(编辑器无法加载,仅用于离线测验)。
    with_gameplay=False:不注册 runtimeScripts、不摆 AI 球员(二分排障用)。
    with_mat_cover=False:沿用输入目录的原始 mat_cover.png(二分排障用)。"""
    uri_map = uri_map or {}
    pcg = json.loads((in_dir / "pcg.json").read_text(encoding="utf-8"))

    # 地形块 id 决定 HeightMap 等条目命名(HeightMap_<id>.data)
    terrain_id = 0
    for ref in pcg.get("resourceRefs", []):
        m = re.match(r"HeightMap_(-?\d+)\.data$", ref.get("pathOrUrl", ""))
        if m:
            terrain_id = int(m.group(1))
            break

    # 摆放实例挂在「地表物体」(Spawner)节点下,与编辑器结构对齐;
    # 找不到则退化为地图根节点的直接子级
    prop_parent = 0
    map_id = 0
    for n in pcg.get("nodeTransformDatas", []):
        if n.get("tag") == "Map":
            map_id = n["id"]
        if n.get("tag") == "Spawner":
            prop_parent = n["id"]
    if not prop_parent:
        prop_parent = map_id

    scene = SceneData(
        heightmap=(in_dir / "heightmap.data").read_bytes(),
        splatmaps=[(in_dir / f"splatmap_{i}.png").read_bytes() for i in range(2)],
        mat_cover=(
            paint_mat_cover()
            if with_mat_cover
            else (in_dir / "mat_cover.png").read_bytes()
        ),
        pcg=pcg,
        heightmap_name=f"HeightMap_{terrain_id}.data",
        splatmap_names=[f"SplatMap_{terrain_id}_{i}.png" for i in range(2)],
        mat_cover_name=f"MatCoverTex_{terrain_id}.png",
    )

    # 修场景:出生点回地面(中圈后方)、换音频
    set_spawn(pcg, (-10.0, 0.0, 0.0))
    set_audio(pcg, BGM_URI)

    # 摆实例(真实 uri + 挂到地表物体下)
    unresolved = []
    for p in ad_board_ring():
        uri = uri_map.get(MOD_AD_BOARD)
        if not uri:
            unresolved.append(MOD_AD_BOARD)
        place_module(pcg, MOD_AD_BOARD, uri=uri, parent_id=prop_parent, **p)
    for spot in SHOE_SPOTS:
        uri = uri_map.get(MOD_SPEED_SHOE)
        if not uri:
            unresolved.append(MOD_SPEED_SHOE)
        place_module(pcg, MOD_SPEED_SHOE, pos=spot, uri=uri, parent_id=prop_parent)

    # 玩法脚本 + AI 对抗球员
    ai_added = _setup_gameplay(pcg, uri_map, prop_parent, map_id) if with_gameplay else 0

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(write_scene_data(scene, terrain_id))

    return {
        "out": str(out_path),
        "terrainNodeId": terrain_id,
        "propParentId": prop_parent,
        "nodeCount": len(pcg["nodeTransformDatas"]),
        "placedModules": len(ad_board_ring()) + len(SHOE_SPOTS) + ai_added,
        "aiPlayers": ai_added,
        "runtimeScripts": len(pcg.get("runtimeScripts", {})),
        "resolvedUris": len(uri_map),
        "unresolved": sorted(set(unresolved)),
        "matCoverBytes": len(scene.mat_cover),
    }


# 我们往场景里放的东西的标识(用于增量模式幂等清理)
OUR_NODE_PREFIXES = (MOD_AD_BOARD, MOD_SPEED_SHOE, MOD_PLAYER, "AI球员")


def build_into(project_dir: Path, uri_map: dict[str, str]) -> dict:
    """增量模式:把我们的内容叠加进目标项目现有场景(不碰对方地形/贴图/出生点)。

    幂等:先清掉我们以前放的节点再重摆。优先使用注册后的正式身份(uri+assetID)。
    """
    registered = _load_registered()
    scene_file = project_dir / "scene.data"
    scene = load_scene_data(scene_file)
    pcg = scene.pcg
    nodes = pcg["nodeTransformDatas"]
    nodes[:] = [
        n for n in nodes
        if not any(n.get("nodeName", "").startswith(p) for p in OUR_NODE_PREFIXES)
    ]

    prop_parent = 0
    map_id = 0
    for n in nodes:
        if n.get("tag") == "Map":
            map_id = n["id"]
        if n.get("tag") == "Spawner":
            prop_parent = n["id"]
    if not prop_parent:
        prop_parent = map_id

    for p in ad_board_ring():
        place_module(pcg, MOD_AD_BOARD, parent_id=prop_parent, **_identity(MOD_AD_BOARD, uri_map, registered), **p)
    for spot in SHOE_SPOTS:
        place_module(pcg, MOD_SPEED_SHOE, pos=spot, parent_id=prop_parent, **_identity(MOD_SPEED_SHOE, uri_map, registered))
    ai_added = _setup_gameplay(pcg, uri_map, prop_parent, map_id)

    scene_file.write_bytes(write_scene_data(scene))
    return {
        "target": str(scene_file),
        "nodeCount": len(nodes),
        "placedModules": len(ad_board_ring()) + len(SHOE_SPOTS) + ai_added,
        "aiPlayers": ai_added,
        "runtimeScripts": len(pcg.get("runtimeScripts", {})),
        "resolvedUris": len(uri_map),
    }


def write_placements_json(out_path: Path) -> dict:
    """导出机器可读的摆放清单(给编辑器 agent 执行用——云端项目不吃本地 scene.data,
    自然语言只当触发器,摆放内容全在这个 JSON 里)。

    每条: {resourceId, name, pos, rotYDeg, scale, glbUri, assetID, scriptId?}
    """
    registered = _load_registered()
    items = []

    def entry(rid, name, pos, rot=0.0, script=None):
        reg = registered.get(rid, {})
        items.append({
            "resourceId": rid,
            "name": name,
            "pos": list(pos),
            "rotYDeg": rot,
            "scale": 1.0,
            "glbUri": reg.get("glbUri", ""),
            "assetID": reg.get("assetID", ""),
            **({"scriptId": script} if script else {}),
        })

    for i, p in enumerate(ad_board_ring()):
        entry(MOD_AD_BOARD, f"广告板-{i + 1}", p["pos"], p["rot_y_deg"])
    for i, spot in enumerate(SHOE_SPOTS):
        entry(MOD_SPEED_SHOE, f"加速鞋-{i + 1}", spot)
    for i, spec in enumerate(AI_PLAYERS):
        entry(MOD_PLAYER, f"AI球员-{i + 1}", (spec["home"][0], 0.0, spec["home"][1]),
              script=f"player_ai_{spec['team']}_{i}.lua")

    doc = {
        "name": "world-cup-pitch",
        "note": "美加墨世界杯球场布局:24 广告板环场 + 3 加速鞋 + 3 AI 球员;坐标单位米,原点场地中心",
        "spawn": [-10.0, 0.0, 0.0],
        "placements": items,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"out": str(out_path), "placements": len(items)}


def main(argv: list[str]) -> int:
    if "--placements" in argv:
        out = Path(argv[argv.index("--placements") + 1])
        print(json.dumps(write_placements_json(out), ensure_ascii=False))
        return 0

    if "--into" in argv:
        i = argv.index("--into")
        project_dir = Path(argv[i + 1]).expanduser()
        from zaoworld.module_uri import resolve_module_uris

        print(json.dumps(build_into(project_dir, resolve_module_uris(project_dir)), ensure_ascii=False, indent=2))
        return 0

    in_dir = Path(argv[1]) if len(argv) > 1 else Path("exported/world-cup/scene")
    out = Path(argv[2]) if len(argv) > 2 else Path("build/world-cup/scene.data")
    project_dir = argv[3] if len(argv) > 3 else os.path.expanduser(
        "~/Library/Application Support/AI World Creator/projects/project_2z39p7q1"
    )
    from zaoworld.module_uri import resolve_module_uris

    uri_map = resolve_module_uris(project_dir) if os.path.isdir(project_dir) else {}
    with_gameplay = "--no-gameplay" not in argv
    with_mat_cover = "--no-matcover" not in argv
    print(
        json.dumps(
            build(in_dir, out, uri_map, with_gameplay=with_gameplay, with_mat_cover=with_mat_cover),
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
