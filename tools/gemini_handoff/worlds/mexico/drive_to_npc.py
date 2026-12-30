import argparse
import json
import math
from pathlib import Path
import subprocess
import time


def call(instance, runtime, *args):
    command = ["rtk", "proxy", "douyin-world", *args, "--instance", instance, "--runtime-id", runtime, "--json"]
    for attempt in range(6):
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode == 0:
            return json.loads(result.stdout)["data"]
        time.sleep(0.5)
    raise RuntimeError(f"CLI 读取失败: {result.stdout[-2000:]} {result.stderr[-1000:]}")


def state(instance, runtime):
    source = """const U=CS.UnityEngine;let c=U.Camera.main;if(!c){const cs=U.Object.FindObjectsOfType(puer.$typeof(U.Camera));for(let i=0;i<cs.Length;i++){const candidate=cs.get_Item(i);if(candidate.enabled&&candidate.gameObject.activeInHierarchy){c=candidate;break;}}}if(!c)throw new Error('No enabled camera');const a=CS.DouyinActorService.GetLocalActor();const f=c.transform.forward;f.y=0;f.Normalize();const r=c.transform.right;r.y=0;r.Normalize();return {pos:{x:a.position.x,z:a.position.z},forward:{x:f.x,z:f.z},right:{x:r.x,z:r.z},camera:c.name};"""
    return call(instance, runtime, "runtime", "js", "eval", source)["result"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--instance", required=True)
    parser.add_argument("--runtime-id", required=True)
    parser.add_argument("--waypoints", required=True)
    parser.add_argument("--step-ms", type=int, default=350)
    parser.add_argument("--tolerance", type=float, default=1.25)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    waypoints = json.loads(args.waypoints)
    trace = []
    for target in waypoints:
        previous = None
        stalled = 0
        for _step in range(45):
            current = state(args.instance, args.runtime_id)
            p, f, r = current["pos"], current["forward"], current["right"]
            dx, dz = target[0] - p["x"], target[1] - p["z"]
            distance = math.hypot(dx, dz)
            trace.append({"target": target, "position": [p["x"], p["z"]], "distance": distance, "camera": current["camera"]})
            if distance < args.tolerance:
                break
            candidates = []
            for key, vector, sign in (("W", f, 1), ("S", f, -1), ("D", r, 1), ("A", r, -1)):
                score = (dx * vector["x"] + dz * vector["z"]) * sign / max(distance, 0.001)
                candidates.append((score, key))
            candidates.sort(reverse=True)
            choice = candidates[0][1]
            if previous is not None and distance > previous - 0.08:
                stalled += 1
            else:
                stalled = 0
            if stalled >= 5:
                choice = candidates[1][1]
            call(args.instance, args.runtime_id, "runtime", "input", "keys", f"{choice}:{args.step_ms}", "wait:100")
            previous = distance
        else:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps({"waypoints": waypoints, "trace": trace, "failedTarget": target}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            raise RuntimeError(f"未到达路点 {target}，最后位置 {trace[-1]}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"waypoints": waypoints, "trace": trace, "final": state(args.instance, args.runtime_id)}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(trace[-1], ensure_ascii=False))


if __name__ == "__main__":
    main()
