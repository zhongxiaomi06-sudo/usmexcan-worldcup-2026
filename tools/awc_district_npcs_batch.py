from pathlib import Path
import json
import os

ROOT = Path(__file__).resolve().parent.parent
HOME = "hamlet-ugc/aigc_editor/dev/unity/MS4wLjABAAAAwczXusF3d25OuqdSzO6IA_9BKO-pEc07PStaApI_xiM/95l1dsuhuql7wi43.glb"
AWAY = "hamlet-ugc/aigc_editor/dev/unity/MS4wLjABAAAAwczXusF3d25OuqdSzO6IA_9BKO-pEc07PStaApI_xiM/6l1ys69zru596nwu.glb"
STEWARD = "hamlet-ugc/aigc_editor/dev/unity/MS4wLjABAAAAwczXusF3d25OuqdSzO6IA_9BKO-pEc07PStaApI_xiM/vg1vfsdbp5hmjfi9.glb"
FANS = ((-82, -16), (-82, -8), (-82, 8), (-82, 16), (-74, -10), (-74, 10),
        (-66, -16), (-66, 16), (-12, 54), (-4, 54), (4, 54), (12, 54))
STEWARDS = ((-66, -28), (-66, 28), (66, -32), (0, 58))
BATCH = int(os.environ["NPC_BATCH"])
SCRIPT_ID = os.environ.get("NPC_SCRIPT_ID", "")
TARGET = ROOT / "build" / "fresh-world" / f"district-npcs-batch-{BATCH}.js"


def main() -> None:
    people = [("fan", index + 1, position) for index, position in enumerate(FANS)]
    people += [("steward", index + 1, position) for index, position in enumerate(STEWARDS)]
    people = people[BATCH * 4:(BATCH + 1) * 4]
    lines = ["const players = [];", "async function place(name, uri, x, z) {",
             "  const created = await scene.assets.instantiateModel({resource:uri,parent:'n1',name});",
             "  await scene.transforms.set({nodes:[created.root],space:'local',scope:'subtree',value:{position:{x,y:0.02,z},rotation:{x:0,y:0,z:0,w:1},scale:{x:1,y:1,z:1}}});",
             "  await scene.components.set({nodes:[created.root],type:'physicsColliderData',values:{enableCollision:true,enableRigidBody:false}});",
             "  players.push({name,root:created.root});",
             "}"]
    for role, index, (x, z) in people:
        uri = STEWARD if role == "steward" else HOME if index % 2 else AWAY
        lines.append(f"await place('district-{role}-{index:02}', {json.dumps(uri)}, {x}, {z});")
    lines.extend([
        f"await scene.scripts.bind({{nodes:players.map(player=>player.root),script:{json.dumps(SCRIPT_ID)}}});",
        "return {players};",
    ])
    TARGET.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(TARGET)


if __name__ == "__main__":
    main()
