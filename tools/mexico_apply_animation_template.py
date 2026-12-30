from pathlib import Path
import json
import os

from awc_register_assets import PREFAB, WORKSPACE, run


ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "build/fresh-world/mexico-player-rig-replace.json"
TEMPLATE = ROOT / "build/fresh-world/mexico-home01-animation-template.json"
AWAY_URI = "hamlet-ugc/aigc_editor/dev/unity/MS4wLjABAAAAwczXusF3d25OuqdSzO6IA_9BKO-pEc07PStaApI_xiM/co53nousu2ndy1ey.glb"


def main():
    players = json.loads(REPORT.read_text())["data"]["result"]["players"]
    template = json.loads(TEMPLATE.read_text())["data"]["result"]["items"][0]["values"]
    groups = [("home", [player for player in players if player["name"].startswith("fresh-home")]),
              ("away", [player for player in players if player["name"].startswith("fresh-away")])]
    batch_size = int(os.environ.get("MEXICO_ANIMATION_BATCH_SIZE", "1"))
    start_index = int(os.environ.get("MEXICO_ANIMATION_START_INDEX", "0"))
    for side, entries in groups:
        values = json.loads(json.dumps(template))
        if side == "away":
            values["animationAssets"][0]["assetData"]["uri"] = AWAY_URI
        for start in range(start_index, len(entries), batch_size):
            batch = entries[start:start + batch_size]
            batch_id = start // batch_size
            nodes = [entry["root"] for entry in batch]
            operation = {"nodes": nodes, "type": "ugcAnimatorData", "values": values}
            target = ROOT / "build" / "fresh-world" / f"mexico-animation-{side}-{batch_id}.js"
            target.write_text("await scene.components.set(" + json.dumps(operation) + ");\nreturn {count:" + str(len(nodes)) + "};\n", encoding="utf-8")
            current = run("authoring", "prefab", "read", PREFAB, "context.capabilities", "--workspace-id", WORKSPACE)
            result = run("authoring", "prefab", "execute", PREFAB,
                         "--file", str(target), "--revision", current["revision"],
                         "--workspace-id", WORKSPACE, "--request-id", f"mexico-animation-{side}-{batch_id}")
            print(json.dumps({"side": side, "batch": batch_id, "result": result}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
