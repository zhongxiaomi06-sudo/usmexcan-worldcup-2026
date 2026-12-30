"""Read-only player animation inventory for the current Mexico prefab."""

from __future__ import annotations

import json
import re
from pathlib import Path


REPO = Path(__file__).resolve().parents[4]
LANE = REPO / "docs/gemini-handoff/lanes/mexico"
TARGET = json.loads((LANE / "target.json").read_text(encoding="utf-8"))
PREFAB = (
    Path(TARGET["projectRoot"])
    / "ai-sessions"
    / TARGET["workspaceId"]
    / "wprefabs"
    / TARGET["prefabId"]
    / "prefab.json"
)
OUT = REPO / "build/gemini/mexico/phase6-player-static-check.json"
PLAYER_RE = re.compile(r"^fresh-(home|away)-(\d{2})$")


def walk(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)


def main() -> int:
    root = json.loads(PREFAB.read_text(encoding="utf-8"))
    records = []
    for node in walk(root):
        basic = node.get("basic")
        if not isinstance(basic, dict):
            continue
        match = PLAYER_RE.match(str(basic.get("nodeName", "")))
        if not match:
            continue
        model = node.get("resource", {}).get("aigcModelData", {})
        animation = node.get("animation", {}).get("ugcAnimatorData")
        assets = animation.get("animationAssets", []) if isinstance(animation, dict) else []
        clips = assets[0].get("clips", []) if assets and isinstance(assets[0], dict) else []
        records.append({
            "nodeName": basic["nodeName"],
            "nodeId": node.get("id"),
            "modelUri": model.get("uri"),
            "modelRefId": model.get("meshRefId"),
            "hasUgcAnimatorData": isinstance(animation, dict),
            "bindOnLoad": animation.get("bindOnLoad") if isinstance(animation, dict) else None,
            "animationAssetId": assets[0].get("assetId") if assets and isinstance(assets[0], dict) else None,
            "clipNames": [clip.get("animationName") for clip in clips if isinstance(clip, dict)],
            "clipCount": len(clips),
            "valuesField": animation.get("values", "<absent>") if isinstance(animation, dict) else "<absent>",
        })
    records.sort(key=lambda item: item["nodeName"])
    home = [item for item in records if item["nodeName"].startswith("fresh-home-")]
    away = [item for item in records if item["nodeName"].startswith("fresh-away-")]
    expected = ["Idle", "Run", "Kick", "SlideTackle", "GoalkeeperDive", "Header", "Celebrate"]
    result = {
        "check": "phase6-player-static",
        "readOnly": True,
        "source": str(PREFAB),
        "counts": {"all": len(records), "home": len(home), "away": len(away)},
        "allHaveSevenNamedClips": all(item["clipNames"] == expected for item in records),
        "allHaveAnimatorData": all(item["hasUgcAnimatorData"] for item in records),
        "allBindOnLoad": all(item["bindOnLoad"] is True for item in records),
        "home04": next((item for item in records if item["nodeName"] == "fresh-home-04"), None),
        "players": records,
        "limitations": [
            "Animation metadata and clip names do not prove skeleton channels or playback.",
            "A missing values field in this current prefab cannot explain older values:null evidence.",
            "Runtime input and player-view animation remain unverified.",
        ],
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
