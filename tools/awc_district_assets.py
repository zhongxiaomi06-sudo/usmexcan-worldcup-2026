from pathlib import Path
import json
import math

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "build" / "fresh-world" / "district-assets-assembly.js"
URIS = {
    "fan-gate": "hamlet-ugc/aigc_editor/dev/unity/MS4wLjABAAAAwczXusF3d25OuqdSzO6IA_9BKO-pEc07PStaApI_xiM/dsa4e1vkpfs7bcm5.glb",
    "transit-canopy": "hamlet-ugc/aigc_editor/dev/unity/MS4wLjABAAAAwczXusF3d25OuqdSzO6IA_9BKO-pEc07PStaApI_xiM/qco2fxq4gww35r0u.glb",
    "fan-banner": "hamlet-ugc/aigc_editor/dev/unity/MS4wLjABAAAAwczXusF3d25OuqdSzO6IA_9BKO-pEc07PStaApI_xiM/vglnmi58jfsus7sc.glb",
    "crowd-barrier": "hamlet-ugc/aigc_editor/dev/unity/MS4wLjABAAAAwczXusF3d25OuqdSzO6IA_9BKO-pEc07PStaApI_xiM/7n40kc424yhhkgb1.glb",
    "bench-planter": "hamlet-ugc/aigc_editor/dev/unity/MS4wLjABAAAAwczXusF3d25OuqdSzO6IA_9BKO-pEc07PStaApI_xiM/p3cpye48azpbwv6z.glb",
    "street-light": "hamlet-ugc/aigc_editor/dev/unity/MS4wLjABAAAAwczXusF3d25OuqdSzO6IA_9BKO-pEc07PStaApI_xiM/tf3m2gbirtvcxluz.glb",
}
PLACEMENTS = {
    "fan-gate": [(-66, -28, 90), (-66, 28, 90)],
    "transit-canopy": [(0, 64, 0)],
    "fan-banner": [(-72, -32, 0), (-72, 32, 0), (-56, -32, 0), (-56, 32, 0), (-12, 60, 0), (12, 60, 0), (-64, -40, 0), (-64, 40, 0)],
    "crowd-barrier": [(x, z, 0) for x in (-60, -72) for z in (-24, -16, -8, 0, 8, 16, 24)],
    "bench-planter": [(-80, -28, 0), (-80, 28, 0), (-72, -36, 0), (-72, 36, 0), (-48, -24, 0), (-48, 24, 0), (-16, 60, 0), (16, 60, 0)],
    "street-light": [(-64, -40, 0), (-64, 40, 0), (-48, -40, 0), (-48, 40, 0), (-16, 64, 0), (16, 64, 0), (-96, -40, 0), (-96, 40, 0)],
}


def main() -> None:
    roots = []
    lines = ["const roots = [];", "async function place(name, resource, x, z, degrees) {",
             "  const angle = degrees * Math.PI / 180;",
             "  const created = await scene.assets.instantiateModel({resource,parent:'n1',name});",
             "  const rotation = {x:0,y:Math.sin(angle/2),z:0,w:Math.cos(angle/2)};",
             "  await scene.transforms.set({nodes:[created.root],space:'local',scope:'subtree',value:{position:{x,y:0.02,z},rotation,scale:{x:1,y:1,z:1}}});",
             "  await scene.components.set({nodes:[created.root],type:'physicsColliderData',values:{enableCollision:true,enableRigidBody:false}});",
             "  roots.push(created.root);",
             "}"]
    for asset, placements in PLACEMENTS.items():
        for index, (x, z, yaw) in enumerate(placements, 1):
            lines.append(f"await place('district-{asset}-{index:02}', {json.dumps(URIS[asset])}, {x}, {z}, {yaw});")
    lines.append("return {roots};")
    TARGET.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(TARGET)


if __name__ == "__main__":
    main()
