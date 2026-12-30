
"""编辑器场景里 aigcModelData.uri 必须是可加载的远程资源地址
(app.asar: collectRemoteUri(node.aigcModelData, "meshRefId", "uri")),
resourceId 占位符会被静默丢弃(已实测)。

uri 来源：项目 assets-cache.json 的键,形态为
    hamlet-ugc/aigc_editor/dev/unity/<uid>/turn_<ts>_<rand>__<resourceId>__upload_<rand>.glb
同一 resourceId 可能有多次上传,取 ts 最大(最新)的一条。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

_UPLOAD_RE = re.compile(r"turn_(\d+)_[a-z0-9]+__([\w-]+)__upload_[a-z0-9]+\.glb")
# AssetImportService.importSource 返回的新式开发桶 URI；资源身份由同节点 assetData.assetID 承载。
_DIRECT_UPLOAD_RE = re.compile(r"/model__upload_[a-z0-9]+\.glb$")
# 编辑器原生资产 uri(数字 assetId 形态,真值: 古老花树01 → 8974625280258.glb)
_ASSET_ID_RE = re.compile(r"/(\d+)\.glb$")


def resolve_module_uris(project_dir: str | Path) -> dict[str, str]:
    """从项目的 assets-cache.json 解析 {resourceId: 最新上传 uri}。"""
    cache_file = Path(project_dir) / "assets-cache.json"
    if not cache_file.exists():
        return {}
    keys = json.loads(cache_file.read_text(encoding="utf-8")).get("assetCache", {}).keys()
    best: dict[str, tuple[int, str]] = {}
    for key in keys:
        m = _UPLOAD_RE.search(key)
        if not m:
            continue
        ts, rid = int(m.group(1)), m.group(2)
        if rid not in best or ts > best[rid][0]:
            best[rid] = (ts, key)
    return {rid: uri for rid, (ts, uri) in best.items()}
