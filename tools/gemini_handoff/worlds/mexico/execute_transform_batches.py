import argparse
import json
from pathlib import Path
import subprocess


def cli(instance, *args):
    command = ["rtk", "proxy", "douyin-world", *args, "--workspace-id", "workspace_86cm0r4z", "--instance", instance, "--json"]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stdout[-2500:] + result.stderr[-500:])
    return json.loads(result.stdout)["data"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--instance", required=True)
    parser.add_argument("--file", type=Path, required=True)
    parser.add_argument("--chunk", type=int, default=30)
    args = parser.parse_args()
    lines = [line for line in args.file.read_text(encoding="utf-8").splitlines() if line.startswith("await scene.transforms.set")]
    directory = args.file.parent / "ground-batches"
    directory.mkdir(exist_ok=True)
    for start in range(0, len(lines), args.chunk):
        index = start // args.chunk + 1
        source = directory / f"batch-{index:02}.js"
        receipt = directory / f"batch-{index:02}.json"
        if receipt.exists():
            continue
        source.write_text("\n".join(lines[start:start + args.chunk]) + "\nreturn true;\n", encoding="utf-8")
        before = cli(args.instance, "authoring", "prefab", "read", "worldcup-mexico", "nodes.get", "--args", '[["n1"],{"fields":["handle","name"],"limit":1}]')
        data = cli(args.instance, "authoring", "prefab", "execute", "worldcup-mexico", "--file", str(source), "--revision", before["revision"], "--request-id", f"mex-ground-batch-{index:02}")
        receipt.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"batch": index, "count": min(args.chunk, len(lines) - start), "revision": data["revision"]}), flush=True)


if __name__ == "__main__":
    main()
