from pathlib import Path
import json
import os
from awc_district_assets import PLACEMENTS, URIS

ROOT = Path(__file__).resolve().parent.parent
ASSET = os.environ["DISTRICT_ASSET"]
TARGET = ROOT / "build" / "fresh-world" / f"district-asset-{ASSET}.js"


def main() -> None:
    lines = ["const roots = [];", "async function place(name, resource, x, z, degrees) {",
             "  const angle = degrees * Math.PI / 180;",
             "  const created = await scene.assets.instantiateModel({resource,parent:'n1',name});",
             "  const rotation = {x:0,y:Math.sin(angle/2),z:0,w:Math.cos(angle/2)};",
             "  await scene.transforms.set({nodes:[created.root],space:'local',scope:'subtree',value:{position:{x,y:0.02,z},rotation,scale:{x:1,y:1,z:1}}});",
             "  await scene.components.set({nodes:[created.root],type:'physicsColliderData',values:{enableCollision:true,enableRigidBody:false}});",
             "  roots.push(created.root);",
             "}"]
    for index, (x, z, yaw) in enumerate(PLACEMENTS[ASSET], 1):
        lines.append(f"await place('district-{ASSET}-{index:02}', {json.dumps(URIS[ASSET])}, {x}, {z}, {yaw});")
    lines.append("return {roots};")
    TARGET.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(TARGET)


if __name__ == "__main__":
    main()
