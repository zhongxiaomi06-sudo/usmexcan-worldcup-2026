"""Collect public CLI documentation and read-only author contracts; no editor mutations."""
from __future__ import annotations

import concurrent.futures
import datetime
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/gemini-handoff/reference"
TARGETS = {
    "mexico": ("awc-775ec2b5-c1ef-4b2f-a3c8-6059aad86180", "workspace_86cm0r4z", "worldcup-mexico", "project-44aee3bf-f547-4cc1-92fd-a6ea8d689451"),
    "taiwan": ("awc-7baf9d09-2b39-46d5-8a41-d65cf5c7e448", "workspace_v9ufj7r1", "taiwan-island-collision-fix", "project-cc19042d-cf6c-4f9a-b336-8ff4c94af843"),
    "middle-east": ("awc-cfeccbc5-3b77-42e8-833a-1dbbba3050ec", "workspace_1g9ek2je", "tel_aviv_reference", "project-2190a2ac-0d38-42ce-95d1-3125e9174e2c"),
}


def run(args: list[str]) -> tuple[int, str]:
    try:
        p = subprocess.run(["douyin-world", *args], capture_output=True, text=True, timeout=35)
        return p.returncode, p.stdout + ("\n" + p.stderr if p.stderr else "")
    except subprocess.TimeoutExpired:
        return 124, "Read-only query timed out; this is not a successful contract snapshot.\n"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = {"cli-root.txt": ["--help"]}
    for scope in ["instance", "project", "asset", "authoring", "generation", "starlight", "scene", "runtime", "setup", "doctor", "guide"]:
        jobs[f"cli-{scope}.txt"] = [scope, "--help"]
    for topic in ["workflow", "asset", "visual", "generation", "prefab", "map", "building", "quality", "debug", "platform", "skill", "player", "reference", "coverage", "recipes", "cover"]:
        jobs[f"guide-{topic}.md"] = ["guide", topic]
    references = {
        "format-model": "skills/resource-generation/model/README.md",
        "format-ui": "skills/resource-generation/ui/references/ui-html.md",
        "format-ui-assets": "skills/resource-generation/ui/references/ui-assets.md",
        "format-lua": "skills/prefab-edit/scripting/README.md",
        "format-script-management": "skills/prefab-edit/editing/operations/script-management.md",
        "format-animation": "skills/prefab-edit/resources/model/animation.md",
        "format-rigging": "skills/resource-generation/model/rigging-animation/rigging.md",
        "format-map-placement": "skills/resource-generation/map/scad-map-generation/references/placement-contract.md",
        "format-audio": "skills/resource-generation/SKILL.md",
        "api-runtime-scope": "skills/prefab-edit/scripting/references/official-api/core/runtime-scope.md",
    }
    for name, path in references.items():
        jobs[name + ".md"] = ["guide", "reference", path]
    records = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(run, args): (name, args) for name, args in jobs.items()}
        for fut in concurrent.futures.as_completed(futures):
            name, args = futures[fut]
            code, body = fut.result()
            (OUT / name).write_text(body, encoding="utf-8")
            records.append({"file": name, "command": ["douyin-world", *args], "exitCode": code, "sha256": hashlib.sha256(body.encode()).hexdigest()})
    live = {}
    for lane, (instance, workspace, prefab, project) in TARGETS.items():
        live[lane] = {"instanceId": instance, "workspaceId": workspace, "prefabId": prefab, "projectRoot": str(Path.home() / "Library/Application Support/AI World Creator/projects" / project)}
        queries = {
            "status": ["instance", "status", "--instance", instance],
            "capabilities": ["authoring", "prefab", "read", prefab, "context.capabilities", "--workspace-id", workspace, "--instance", instance],
            "component-types": ["authoring", "prefab", "read", prefab, "components.listTypes", "--workspace-id", workspace, "--instance", instance],
        }
        if lane == "taiwan":
            queries["shop-capabilities"] = ["authoring", "prefab", "read", "taiwan-shop-nodes", "context.capabilities", "--workspace-id", workspace, "--instance", instance]
        for label, args in queries.items():
            code, body = run(args)
            name = f"{lane}-{label}.json"
            (OUT / name).write_text(body, encoding="utf-8")
            live[lane][label] = {"file": name, "exitCode": code}
    index = {"capturedAt": datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(), "editorVersion": "1.0.104", "scope": "Public CLI documentation and read-only author contracts. No secrets, sessions, raw chat, scene modifications or model generation.", "documentation": sorted(records, key=lambda x: x["file"]), "targets": live}
    (OUT / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"documentationFiles": len(records), "failedDocumentation": [r["file"] for r in records if r["exitCode"]], "targets": live}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
