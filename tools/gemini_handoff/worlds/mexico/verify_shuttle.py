import argparse
import json
import math
from pathlib import Path
import subprocess
import time


def cli(instance, runtime, *args):
    command = ["rtk", "proxy", "douyin-world", *args, "--instance", instance, "--runtime-id", runtime, "--json"]
    for attempt in range(4):
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode == 0:
            return json.loads(result.stdout)["data"]
        time.sleep(0.4)
    raise RuntimeError(result.stdout[-2000:] + result.stderr[-500:])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--instance", required=True)
    parser.add_argument("--runtime-id", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--click", action="store_true")
    args = parser.parse_args()
    def travel():
        if args.click:
            return cli(args.instance, args.runtime_id, "runtime", "input", "mouse", "click:0.145,0.188")
        return cli(args.instance, args.runtime_id, "runtime", "input", "keys", "press:N")
    def state():
        source = """const U=CS.UnityEngine,p=CS.DouyinActorService.GetLocalActor().position,hits=U.Physics.RaycastAll(new U.Vector3(p.x,150,p.z),U.Vector3.down,150);let ground=78.48,best=1e9;for(let i=0;i<hits.Length;i++){const h=hits.get_Item(i),n=h.collider.gameObject.name,delta=Math.abs(h.point.y-p.y);if(h.collider.isTrigger||delta>1||/^(fresh-|district-|local-player|Avatar|ZAIZAI|Player_|Professional_)/i.test(n))continue;if(delta<best){best=delta;ground=h.point.y;}}return {x:p.x,y:p.y,z:p.z,ground};"""
        position = cli(args.instance, args.runtime_id, "runtime", "js", "eval", source)["result"]
        mode = cli(args.instance, args.runtime_id, "runtime", "lua", "eval", "return FreshCup.ball.mode", "--script", "worldcup_kingdom.lua")["result"]
        return dict(position, mode=mode)
    cli(args.instance, args.runtime_id, "runtime", "input", "keys", "press:B")
    cli(args.instance, args.runtime_id, "runtime", "js", "eval", "awaitFrames(40);return true;")
    rows = []
    for expected in (("pyramid", 128, 52), ("trophy", 208, 128), ("lucha", 216, 214), ("xochimilco", 226, 226), ("zocalo", 44, 128)):
        travel()
        cli(args.instance, args.runtime_id, "runtime", "js", "eval", "awaitFrames(20);return true;")
        before = state()
        cli(args.instance, args.runtime_id, "runtime", "input", "keys", "D:600")
        after = state()
        moved = math.hypot(after["x"] - before["x"], after["z"] - before["z"])
        if moved <= 0.05:
            cli(args.instance, args.runtime_id, "runtime", "input", "keys", "W:600")
            after = state()
            moved = math.hypot(after["x"] - before["x"], after["z"] - before["z"])
        rows.append({"stop": expected[0], "expectedXZ": expected[1:], "before": before, "after": after, "movedMeters": moved, "groundDelta": abs(after["y"] - after["ground"]), "pass": after["mode"] == "kingdom" and math.hypot(after["x"] - expected[1], after["z"] - expected[2]) < 4 and moved > 0.05 and abs(after["y"] - after["ground"]) < 0.2})
    travel()
    cli(args.instance, args.runtime_id, "runtime", "js", "eval", "awaitFrames(30);return true;")
    match = state()
    report = {"runtimeId": args.runtime_id, "rows": rows, "match": match, "passed": sum(row["pass"] for row in rows), "matchPass": match["mode"] == "match", "pass": all(row["pass"] for row in rows) and match["mode"] == "match"}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
