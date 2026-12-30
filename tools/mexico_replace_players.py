from pathlib import Path
import json
import os

from awc_register_assets import PREFAB, WORKSPACE, run


ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build/fresh-world/mexico-player-rig-replace.json"
SCRIPT_ID = "256f410d-3fb9-40b0-a3ea-c926fef89622"
HOME_URI = "hamlet-ugc/aigc_editor/dev/unity/MS4wLjABAAAAwczXusF3d25OuqdSzO6IA_9BKO-pEc07PStaApI_xiM/l63g5p0hvm21hj04.glb"
AWAY_URI = "hamlet-ugc/aigc_editor/dev/unity/MS4wLjABAAAAwczXusF3d25OuqdSzO6IA_9BKO-pEc07PStaApI_xiM/co53nousu2ndy1ey.glb"


def main():
    players = [(f"fresh-home-{index:02}", f"n{192 + index}", HOME_URI) for index in range(1, 11)]
    players += [(f"fresh-away-{index:02}", f"n{202 + index}", AWAY_URI) for index in range(1, 12)]
    start_index = int(os.environ.get("MEXICO_PLAYER_START_INDEX", "0"))
    batch_size = int(os.environ.get("MEXICO_PLAYER_BATCH_SIZE", "1"))
    replaced_players = json.loads(OUT.read_text())["data"]["result"]["players"] if OUT.exists() else []
    for start in range(start_index, len(players), batch_size):
        batch = players[start:start + batch_size]
        batch_id = start // batch_size
        lines = ["const players = [];"]
        for name, root, uri in batch:
            lines.extend([
                f"const replaced_{name.replace('-', '_')} = await scene.assets.replaceModel({{root:{json.dumps(root)},replacement:{json.dumps(uri)}}});",
                "players.push({name:" + json.dumps(name) + ",root:replaced_" + name.replace('-', '_') + ".root});",
                f"await scene.components.set({{nodes:[replaced_{name.replace('-', '_')}.root],type:'physicsColliderData',values:{{enableCollision:true,enableRigidBody:false}}}});",
                f"await scene.scripts.bind({{nodes:[replaced_{name.replace('-', '_')}.root],script:{json.dumps(SCRIPT_ID)}}});",
            ])
        lines.append("return {players};")
        target = ROOT / "build" / "fresh-world" / f"mexico-player-batch-{batch_id}.js"
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
        current = run("authoring", "prefab", "read", PREFAB, "context.capabilities", "--workspace-id", WORKSPACE)
        revision = current["revision"]
        result = run("authoring", "prefab", "execute", PREFAB,
                     "--file", str(target), "--revision", revision,
                     "--workspace-id", WORKSPACE, "--request-id", f"mexico-player-batch-{batch_id}")
        replaced_players.extend(result["result"]["players"])
        OUT.write_text(json.dumps({"data": {"result": {"players": replaced_players}}}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"batch": batch_id, "players": result["result"]["players"]}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
