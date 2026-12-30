from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "build" / "fresh-world" / "district-npcs.js"
HOME = "hamlet-ugc/aigc_editor/dev/unity/MS4wLjABAAAAwczXusF3d25OuqdSzO6IA_9BKO-pEc07PStaApI_xiM/95l1dsuhuql7wi43.glb"
AWAY = "hamlet-ugc/aigc_editor/dev/unity/MS4wLjABAAAAwczXusF3d25OuqdSzO6IA_9BKO-pEc07PStaApI_xiM/6l1ys69zru596nwu.glb"
STEWARD = "hamlet-ugc/aigc_editor/dev/unity/MS4wLjABAAAAwczXusF3d25OuqdSzO6IA_9BKO-pEc07PStaApI_xiM/vg1vfsdbp5hmjfi9.glb"
FANS = ((-82, -16), (-82, -8), (-82, 8), (-82, 16), (-74, -10), (-74, 10),
        (-66, -16), (-66, 16), (-12, 54), (-4, 54), (4, 54), (12, 54))
STEWARDS = ((-66, -28), (-66, 28), (66, -32), (0, 58))


def main() -> None:
    lines = ["const players = [];", "async function place(name, uri, x, z) {",
             "  const created = await scene.assets.instantiateModel({resource:uri,parent:'n1',name});",
             "  await scene.transforms.set({nodes:[created.root],space:'local',scope:'subtree',value:{position:{x,y:0.02,z},rotation:{x:0,y:0,z:0,w:1},scale:{x:1,y:1,z:1}}});",
             "  await scene.components.set({nodes:[created.root],type:'physicsColliderData',values:{enableCollision:true,enableRigidBody:false}});",
             "  players.push({name,root:created.root});",
             "}"]
    for index, (x, z) in enumerate(FANS, 1):
        uri = HOME if index % 2 else AWAY
        lines.append(f"await place('district-fan-{index:02}', {json.dumps(uri)}, {x}, {z});")
    for index, (x, z) in enumerate(STEWARDS, 1):
        lines.append(f"await place('district-steward-{index:02}', {json.dumps(STEWARD)}, {x}, {z});")
    source = (ROOT / "gameplay" / "lua" / "worldcup_npc.lua").read_text(encoding="utf-8")
    lines.extend([
        f"const npcScript = await scene.scripts.create({{path:'worldcup_npc.lua',content:{json.dumps(source, ensure_ascii=False)}}});",
        "await scene.scripts.bind({nodes:players.map(player=>player.root),script:npcScript.id});",
        "return {players,npcScript:npcScript.id};",
    ])
    TARGET.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(TARGET)


if __name__ == "__main__":
    main()
