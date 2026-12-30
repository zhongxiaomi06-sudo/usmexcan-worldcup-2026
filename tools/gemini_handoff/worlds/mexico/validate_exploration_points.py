import argparse
import json
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw

from recheck_runtime_visuals import capture, colors


ZONES = [("宪法广场玛利亚奇集市",40,128),("特奥蒂瓦坎太阳金字塔",128,32),("梅里达雨林球迷营地",128,224),("大力神杯圣坛与青训花园",216,128),("阿兹特克日历石观景台",32,32),("卢查自由摔角竞技擂台",216,224),("蒙特雷仙人掌北山门",128,16),("瓜达拉哈拉万寿菊花田",16,128),("坎昆加勒比海风驿站",240,128),("阿兹特克南迎宾国门",128,240),("哈利斯科龙舌兰风车庄园",232,24),("瓜纳华托殖民钟楼古塔",24,24),("霍奇米尔科彩色花船码头",232,232),("瓦哈卡彩绘神兽营地",24,224)]
SHOPS = [("塔可铺",40,110),("洛神花米浆",40,128),("冠军战袍",40,146),("坎昆青柠",240,128),("可可玉米卷",128,224)]
STOPS = [("中央球场",125.5,128),("宪法广场站",44,128),("太阳金字塔站",128,52),("大力神杯站",208,128),("卢查站",216,214),("花船码头站",226,226)]
CROWNS = [(24,148),(146,40),(110,236),(232,144),(28,44),(224,232),(136,16),(16,136),(240,120),(120,240),(232,32),(24,32),(232,224),(24,224)]
VIEWS = [
    ("overhead", [128,420,128], [128,0,128.02], 140),
    ("market", [33,80.8,115], [23,80.6,106], 0),
    ("pyramid", [154,81.4,50], [128,84.2,32], 0),
    ("dock", [147,81.1,211], [142,80.6,231], 0),
    ("street", [57,91,229], [97,81,202], 0),
    ("arcades", [111,81.2,75], [100,80.6,69], 0),
    ("promenade", [161,81.45,240], [135,81.9,251], 0),
]

CHECK_JS = r"""const U=CS.UnityEngine;const points=POINTS;
function ground(x,z){const hits=U.Physics.RaycastAll(new U.Vector3(x,150,z),U.Vector3.down,150);let best=null,bestY=-1e9;for(let i=0;i<hits.Length;i++){const h=hits.get_Item(i),n=h.collider.gameObject.name;if(h.collider.isTrigger||/^(fresh-|district-|local-player|Avatar|ZAIZAI|Player_|Professional_)/i.test(n)||h.point.y>82)continue;if(h.point.y>bestY){best=h.collider;bestY=h.point.y;}}return best?{name:best.gameObject.name,y:bestY,delta:Math.abs(bestY-78.5)}:null;}
function clear(x,z,g){const hits=U.Physics.OverlapCapsule(new U.Vector3(x,g.y+.35,z),new U.Vector3(x,g.y+1.65,z),.32);let blocks=[];for(let i=0;i<hits.Length;i++){const c=hits.get_Item(i),n=c.gameObject.name;if(c.isTrigger||n==g.name||/^(fresh-|district-|local-player|Avatar|ZAIZAI|Player_|Professional_)/i.test(n))continue;if(c.bounds.min.y<g.y+.25)continue;blocks.push(n);}return blocks;}
const offsets=[[0,0],[1.5,0],[-1.5,0],[0,1.5],[0,-1.5],[3,0],[-3,0],[0,3],[0,-3],[5,0],[-5,0],[0,5],[0,-5],[7.5,0],[-7.5,0],[0,7.5],[0,-7.5],[10,0],[-10,0],[0,10],[0,-10]];let rows=[];
for(const p of points){let found=null,attempts=[];for(const o of offsets){const x=p.x+o[0],z=p.z+o[1];if(Math.hypot(o[0],o[1])>p.radius)continue;const g=ground(x,z);if(!g){attempts.push({offset:o,ground:null});continue;}const blocks=clear(x,z,g);attempts.push({offset:o,ground:g.name,y:g.y,delta:g.delta,blocks});if(g.delta<=3.6&&!blocks.length){found={id:p.id,kind:p.kind,pass:true,position:[x,g.y,z],ground:g.name,offset:Math.hypot(o[0],o[1])};break;}}if(!found)found={id:p.id,kind:p.kind,pass:false,attempts};rows.push(found);}
return {checked:rows.length,passed:rows.filter(r=>r.pass).length,failed:rows.filter(r=>!r.pass),rows};"""


def cli(instance, runtime, *args):
    command = ["rtk", "proxy", "douyin-world", *args, "--instance", instance, "--runtime-id", runtime, "--json"]
    result = subprocess.run(command, check=True, capture_output=True, text=True)
    return json.loads(result.stdout)["data"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--instance", required=True)
    parser.add_argument("--runtime-id", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    points = []
    for name, x, z in ZONES:
        points.append({"id": f"zone:{name}", "kind": "zone", "x": x, "z": z, "radius": 10})
    for name, x, z in SHOPS:
        points.append({"id": f"shop:{name}", "kind": "shop", "x": x, "z": z, "radius": 4.5})
    for name, x, z in STOPS:
        points.append({"id": f"stop:{name}", "kind": "stop", "x": x, "z": z, "radius": 2.5})
    for index, (x, z) in enumerate(CROWNS, 1):
        points.append({"id": f"crown:{index}", "kind": "crown", "x": x, "z": z, "radius": 2.4})
    npc_result = cli(args.instance, args.runtime_id, "runtime", "lua", "eval", "local out={};for name,s in pairs(FreshCup.npcStates or {}) do out[name]={x=s.x,z=s.z,radius=s.radius} end;return out", "--script", "worldcup_kingdom.lua")["result"]
    for name, value in npc_result.items():
        points.append({"id": f"npc:{name}", "kind": "npc", "x": value["x"], "z": value["z"], "radius": min(value["radius"], 3.8)})
    for name, x, z in [("西南",16,240),("东南",240,240),("西北",16,16),("东北",240,16),("中央球场",128,128),("西北五人制",52,68),("东北五人制",204,68),("西南五人制",52,188),("东南五人制",204,188)]:
        points.append({"id": f"area:{name}", "kind": "area", "x": x, "z": z, "radius": 3})
    source = CHECK_JS.replace("POINTS", json.dumps(points, ensure_ascii=False))
    (args.out / "points.js").write_text(source, encoding="utf-8")
    report = cli(args.instance, args.runtime_id, "runtime", "js", "eval", "--file", str(args.out / "points.js"))["result"]
    report["runtimeId"] = args.runtime_id
    report["totalDefinitions"] = {"zones": len(ZONES), "shops": len(SHOPS), "stops": len(STOPS), "crowns": len(CROWNS), "npcs": len(npc_result), "areas": 9}
    report["views"] = {}
    for name, position, target, size in VIEWS:
        capture(args.instance, args.runtime_id, name, position, target, size, args.out)
        report["views"][name] = colors(args.out / f"{name}.jpg")
    sheet = Image.new("RGB", (1152 * 2, 396 * 4), "white")
    draw = ImageDraw.Draw(sheet)
    for index, (name, *_rest) in enumerate(VIEWS):
        image = Image.open(args.out / f"{name}.jpg").convert("RGB").resize((1152, 360))
        x, y = (index % 2) * 1152, (index // 2) * 396
        sheet.paste(image, (x, y + 36))
        draw.text((x + 12, y + 10), name, fill="black")
    sheet.save(args.out / "exploration-views.jpg", quality=90)
    report["temporaryHooks"] = cli(args.instance, args.runtime_id, "runtime", "verifyNoTempHooks")
    (args.out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"checked": report["checked"], "passed": report["passed"], "failed": report["failed"], "report": str(args.out / "report.json")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
