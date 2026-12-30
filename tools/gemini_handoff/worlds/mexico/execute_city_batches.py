import argparse
import json
from pathlib import Path
import subprocess


def cli(instance, *args):
    command = ["rtk", "proxy", "douyin-world", *args, "--workspace-id", "workspace_86cm0r4z", "--instance", instance, "--timeout-ms", "60000", "--json"]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"CLI 失败: {result.stdout[-3000:]} {result.stderr[-1000:]}")
    return json.loads(result.stdout)["data"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--instance", required=True)
    parser.add_argument("--directory", type=Path, required=True)
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    for source in sorted(args.directory.glob("batch-*.js")):
        receipt = source.with_suffix(".json")
        expected = source.read_text(encoding="utf-8").count("instantiateModel")
        if receipt.exists():
            if json.loads(receipt.read_text(encoding="utf-8"))["result"]["count"] >= expected:
                continue
            raise RuntimeError(f"已有不完整回执 {receipt}")
        before = cli(args.instance, "authoring", "prefab", "read", "worldcup-mexico", "nodes.get", "--args", '[["n1"],{"fields":["handle","name"],"limit":1}]')
        data = cli(args.instance, "authoring", "prefab", "execute", "worldcup-mexico", "--file", str(source), "--revision", before["revision"], "--request-id", f"mex-second-city-{source.stem}")
        if data["result"]["count"] != expected:
            raise RuntimeError(f"批次实例数量不符 {source}: {data['result']['count']} != {expected}")
        receipt.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"batch": source.stem, "count": data["result"]["count"], "revision": data["revision"]}), flush=True)


if __name__ == "__main__":
    main()
