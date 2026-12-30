from pathlib import Path
import json
import math

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "build" / "fresh-world" / "kingdom-assembly.js"
URIS = {
    "food": "hamlet-ugc/aigc_editor/dev/unity/MS4wLjABAAAAwczXusF3d25OuqdSzO6IA_9BKO-pEc07PStaApI_xiM/bovea2nbitp9df5m.glb",
    "drink": "hamlet-ugc/aigc_editor/dev/unity/MS4wLjABAAAAwczXusF3d25OuqdSzO6IA_9BKO-pEc07PStaApI_xiM/6hm0iymzuwmjdna3.glb",
    "feast": "hamlet-ugc/aigc_editor/dev/unity/MS4wLjABAAAAwczXusF3d25OuqdSzO6IA_9BKO-pEc07PStaApI_xiM/vigkh4v3292djxuz.glb",
    "crown": "hamlet-ugc/aigc_editor/dev/unity/MS4wLjABAAAAwczXusF3d25OuqdSzO6IA_9BKO-pEc07PStaApI_xiM/q4gxbvkh2kojsrr4.glb",
}
SHOPS = (("food", -18), ("drink", 0), ("feast", 18))
CROWNS = ((-104, 20), (18, -88), (-18, 108), (104, 16), (-100, -84), (96, 104))


def main() -> None:
    lines = [
        "const root = 'n1';",
        "const roots = {};",
        "async function place(name, uri, position, rotation) {",
        "  const created = await scene.assets.instantiateModel({resource:uri,parent:root,name});",
        "  await scene.transforms.set({nodes:[created.root],space:'local',scope:'subtree',value:{position,rotation,scale:{x:1,y:1,z:1}}});",
        "  roots[name] = created.root;",
        "}",
    ]
    yaw = math.pi / 2
    rotation = {"x": 0, "y": math.sin(yaw / 2), "z": 0, "w": math.cos(yaw / 2)}
    for name, z in SHOPS:
        lines.append(f"await place('kingdom-{name}', {json.dumps(URIS[name])}, {{x:-88,y:0.02,z:{z}}}, {json.dumps(rotation)});")
    lines.append("await scene.components.set({nodes:['kingdom-food','kingdom-drink','kingdom-feast'].map(name=>roots[name]),type:'physicsColliderData',values:{enableCollision:true,enableRigidBody:false}});")
    for index, (x, z) in enumerate(CROWNS, 1):
        lines.append(f"await place('kingdom-crown-{index}', {json.dumps(URIS['crown'])}, {{x:{x},y:1.1,z:{z}}}, {{x:0,y:0,z:0,w:1}});")
    for filename in ("worldcup_kingdom", "worldcup_crown"):
        source = (ROOT / "gameplay" / "lua" / f"{filename}.lua").read_text(encoding="utf-8")
        lines.append(f"const {filename} = await scene.scripts.create({{path:'{filename}.lua',content:{json.dumps(source, ensure_ascii=False)}}});")
    lines.extend([
        "await scene.scripts.bind({nodes:['n2'],script:worldcup_kingdom.id});",
        "await scene.scripts.bind({nodes:Object.entries(roots).filter(([name])=>name.startsWith('kingdom-crown-')).map(([,root])=>root),script:worldcup_crown.id});",
        "await scene.nodes.remove({nodes:['n136']});",
        "return {shops:3,crowns:6,root,kingdomScript:worldcup_kingdom.id,crownScript:worldcup_crown.id};",
    ])
    TARGET.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(TARGET)


if __name__ == "__main__":
    main()
