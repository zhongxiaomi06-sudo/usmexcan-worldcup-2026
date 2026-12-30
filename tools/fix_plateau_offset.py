#!/usr/bin/env python3
"""fix_plateau_offset.py — 修复高原地形导致的出生点坠落 / 模组埋地。

背景(2026-10-15 实测):
  项目地形块 256m,角落映射(世界 [0,256]²),中心高原表面 y≈78。
  验证:古老花树01 y=77.55 与高度图采样 h(81,33)=77.57 吻合。
  而球场内容按平地原点设计:出生点 y=0、30 个模组 y=0,且大半在负坐标
  (地形之外)→ 本地运行角色坠入虚空,模组全部不可见。

修复(幂等,已迁移的节点会被坐标范围守卫跳过):
  1. 出生点 + 30 个模组: x,z +128(移到高原中心,即纹理/球场中心),
     y = 高度图采样值(出生点再 +0.5 防穿地)。
  2. 内嵌玩法脚本替换为 +128 坐标的新源(match_manager / football /
     player_ai_away_0..2,源文件 gameplay/lua/,已同步修改)。
  3. MatCoverTex 在纹理中心(=世界 128,128)画球场:1024 纹理 / 256m = 4 px/m。

安全: 编辑器运行时拒写;写前备份到 exported/backups/。
用法: python3 tools/fix_plateau_offset.py [--apply]
"""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from zaoworld.export import load_scene_data, write_scene_data
from zaoworld.heightmap import read_heightmap

ROOT = Path(__file__).resolve().parent.parent
PROJECT = Path.home() / "Library/Application Support/AI World Creator/projects/project_wxxc7tqh"
LUA_DIR = ROOT / "gameplay" / "lua"
BACKUP_DIR = ROOT / "exported" / "backups"

# 高原中心 = 地形(角落映射 [0,256]²)中心
CENTER_X = CENTER_Z = 128.0
TERRAIN_SIZE_M = 256.0

# 旧布局守卫:仅迁移仍处在原点坐标系的节点(幂等)
OLD_X_RANGE = (-60.0, 60.0)
OLD_Z_RANGE = (-40.0, 40.0)

OUR_PREFIXES = ("module-world-cup-2026-stadium-ad-board", "module-speed-boost-shoe", "module-argentina-soccer-player", "AI球员")

# player_ai 变体站位(世界坐标,与 match_manager.lua KICKOFF.away 一致)
AI_VARIANTS = {
    "player_ai_away_0.lua": ("away", -1, (138.0, 128.0)),
    "player_ai_away_1.lua": ("away", -1, (148.0, 143.0)),
    "player_ai_away_2.lua": ("away", -1, (148.0, 113.0)),
}

# 球场视觉(与 build_pitch.py 一致)
PITCH_LENGTH = 105.0
PITCH_WIDTH = 68.0
GRASS_LIGHT = (76, 175, 80, 255)
GRASS_DARK = (56, 142, 60, 255)
LINE = (245, 245, 245, 255)


def editor_is_running() -> bool:
    return subprocess.run(
        ["pgrep", "-f", "/造世界编辑器.app/Contents/MacOS/"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ).returncode == 0


def make_height_sampler(heightmap: bytes):
    size, heights = read_heightmap(heightmap)

    def sample(x: float, z: float) -> float:
        # 角落映射:世界 (x,z) 米 = 高度图格子 (x,z),值 × 地形高度系数
        ix = max(0, min(size - 1, int(round(x))))
        iz = max(0, min(size - 1, int(round(z))))
        return heights[iz * size + ix] * TERRAIN_SIZE_M

    return sample


def ai_variant(src: str, team: str, attack_dir: int, home: tuple[float, float]) -> str:
    import re
    src = re.sub(r'local TEAM = ".*"', f'local TEAM = "{team}"', src)
    src = re.sub(r"local ATTACK_DIR = [-\d.]+", f"local ATTACK_DIR = {attack_dir}", src)
    src = re.sub(r"local HOME_X, HOME_Z = [^\n]*", f"local HOME_X, HOME_Z = {home[0]}, {home[1]} -- 站位", src)
    return src


def paint_pitch_on_mat_cover(old_png: bytes) -> bytes:
    """在既有 MatCoverTex 上,于纹理中心画 105×68 球场(4 px/m)。"""
    from PIL import Image, ImageDraw

    img = Image.open(io.BytesIO(old_png)).convert("RGBA")
    size = img.width
    px_m = size / TERRAIN_SIZE_M  # 1024/256 = 4
    cx = cy = size // 2
    half_l = PITCH_LENGTH / 2 * px_m
    half_w = PITCH_WIDTH / 2 * px_m
    left, right = int(cx - half_l), int(cx + half_l)
    top, bottom = int(cy - half_w), int(cy + half_w)
    draw = ImageDraw.Draw(img)

    stripe_w = (right - left) // 14
    for i in range(14):
        draw.rectangle([left + i * stripe_w, top, left + (i + 1) * stripe_w, bottom],
                       fill=GRASS_LIGHT if i % 2 == 0 else GRASS_DARK)
    lw = 3
    draw.rectangle([left, top, right, bottom], outline=LINE, width=lw)
    draw.line([(cx, top), (cx, bottom)], fill=LINE, width=lw)
    r = 9.15 * px_m
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=LINE, width=lw)
    draw.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=LINE)
    box_d, box_w = 16.5 * px_m, 40.32 / 2 * px_m
    goal_d, goal_w = 5.5 * px_m, 18.32 / 2 * px_m
    spot_d = 11 * px_m
    for sign in (-1, 1):
        gx = left if sign < 0 else right
        bx = (gx, gx + box_d) if sign < 0 else (gx - box_d, gx)
        draw.rectangle([bx[0], cy - box_w, bx[1], cy + box_w], outline=LINE, width=lw)
        sx = (gx, gx + goal_d) if sign < 0 else (gx - goal_d, gx)
        draw.rectangle([sx[0], cy - goal_w, sx[1], cy + goal_w], outline=LINE, width=lw)
        px_ = int(gx - sign * spot_d)  # 点球点在门线内侧 11m
        draw.ellipse([px_ - 4, cy - 4, px_ + 4, cy + 4], fill=LINE)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def main() -> int:
    apply = "--apply" in sys.argv
    scene_path = PROJECT / "scene.data"
    scene = load_scene_data(scene_path)
    pcg = scene.pcg
    sample = make_height_sampler(scene.heightmap)

    moved, scripts_updated = [], []
    for node in pcg["nodeTransformDatas"]:
        name = node.get("nodeName") or ""
        pos = node.get("pos") or {}
        x, z = pos.get("x", 0.0), pos.get("z", 0.0)
        in_old_range = OLD_X_RANGE[0] <= x <= OLD_X_RANGE[1] and OLD_Z_RANGE[0] <= z <= OLD_Z_RANGE[1]
        is_ours = any(name.startswith(p) for p in OUR_PREFIXES)
        is_spawn = node.get("tag") == "BornPoint"
        if not in_old_range or not (is_ours or is_spawn):
            continue
        nx, nz = x + CENTER_X, z + CENTER_Z
        ny = sample(nx, nz) + (0.5 if is_spawn else 0.0)
        node["pos"] = {"x": nx, "y": ny, "z": nz}
        moved.append({"name": name or node.get("tag"), "from": [x, pos.get("y", 0.0), z], "to": [nx, round(ny, 2), nz]})

    rs = pcg.get("runtimeScripts", {})
    new_sources = {
        "match_manager.lua": (LUA_DIR / "match_manager.lua").read_text(encoding="utf-8"),
        "football.lua": (LUA_DIR / "football.lua").read_text(encoding="utf-8"),
    }
    ai_template = (LUA_DIR / "player_ai.lua").read_text(encoding="utf-8")
    for ref, (team, ad, home) in AI_VARIANTS.items():
        new_sources[ref] = ai_variant(ai_template, team, ad, home)
    for sid, reg in rs.items():
        ref = reg.get("referenceName")
        if ref in new_sources and reg.get("content") != new_sources[ref]:
            reg["content"] = new_sources[ref]
            scripts_updated.append(ref)

    new_cover = paint_pitch_on_mat_cover(scene.mat_cover)
    cover_changed = new_cover != scene.mat_cover

    report = {
        "apply": apply,
        "movedNodes": len(moved),
        "spawnY": next((m["to"][1] for m in moved if m["name"] == "BornPoint"), None),
        "scriptsUpdated": sorted(scripts_updated),
        "matCoverRepainted": cover_changed,
        "sample": moved[:3],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))

    if not apply:
        print("dry-run：加 --apply 才会写回 scene.data")
        return 0
    if editor_is_running():
        print("拒绝写入:编辑器正在运行。请先正常退出造世界编辑器。", file=sys.stderr)
        return 2
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    backup = BACKUP_DIR / f"scene.data.{time.strftime('%Y%m%d-%H%M%S')}.bak"
    shutil.copy2(scene_path, backup)
    scene.mat_cover = new_cover
    scene_path.write_bytes(write_scene_data(scene))
    print(f"已写回 scene.data,备份: {backup}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
