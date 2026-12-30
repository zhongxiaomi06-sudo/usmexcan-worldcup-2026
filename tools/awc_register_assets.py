from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent.parent
INSTANCE = os.environ.get("AWC_INSTANCE", "awc-cc35e00f-584f-4bae-a155-abd32d7a3022")
SESSION = os.environ.get("AWC_SESSION")
WORKSPACE = "workspace_86cm0r4z"
PREFAB = os.environ.get("AWC_PREFAB", "worldcup-pro")
ASSETS = ("pitch", "football", "goal", "player-home", "player-away", "stand", "corner-flag", "board", "scoreboard", "light-tower")
REPORT = ROOT / "build" / "fresh-world" / "awc-resource-uris.json"


def run(*args: str) -> dict:
    session_args = ["--session", SESSION] if SESSION else []
    completed = subprocess.run(
        ["douyin-world", "--instance", INSTANCE, *session_args, *args],
        text=True,
        capture_output=True,
        timeout=300,
    )
    stdout = completed.stdout.strip()
    stderr = completed.stderr.strip()
    output = stdout or stderr
    if completed.returncode:
        raise RuntimeError(f"{' '.join(args)}\n{stdout}\n{stderr}")
    try:
        return json.loads(output)
    except json.JSONDecodeError as error:
        raise RuntimeError(f"{' '.join(args)}\n{output}") from error


def main() -> None:
    record = json.loads(REPORT.read_text()) if REPORT.exists() else {}
    for asset in ASSETS:
        resource = f"model-{asset}"
        current = record.get(asset, {})
        glb = ROOT / "build" / "fresh-world" / "assets" / f"{asset}.glb"
        if "import" not in current:
            current["import"] = run(
                "authoring", "resource", "model", "import", resource,
                "--prefab", PREFAB, "--workspace-id", WORKSPACE, "--glb", str(glb),
            )
            record[asset] = current
            REPORT.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
        if "check" not in current:
            current["check"] = run(
                "authoring", "resource", "model", "check", resource,
                "--prefab", PREFAB, "--workspace-id", WORKSPACE,
            )
            REPORT.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
        if "archive" not in current:
            current["archive"] = run(
                "authoring", "resource", "archive", resource,
                "--kind", "model", "--prefab", PREFAB, "--workspace-id", WORKSPACE,
            )
            REPORT.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
        uri = current["archive"].get("uri") or current["archive"].get("result", {}).get("uri")
        if not uri:
            raise RuntimeError(f"No URI returned for {asset}: {current['archive']}")
        current["uri"] = uri
        REPORT.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
        print(json.dumps({"asset": asset, "uri": uri}, ensure_ascii=False))


if __name__ == "__main__":
    main()
