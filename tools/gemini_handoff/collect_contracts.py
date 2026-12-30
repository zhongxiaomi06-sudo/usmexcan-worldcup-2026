"""Read every currently advertised Scene SDK signature and component schema."""
import concurrent.futures
import json
from pathlib import Path

from collect import OUT, TARGETS, run


def main():
    cap = json.loads((OUT / "mexico-capabilities.json").read_text())["result"]
    instance, workspace, prefab, _ = TARGETS["mexico"]

    def query(kind, name):
        args = ["authoring", "prefab", "read", prefab, kind, "--args", json.dumps([name]), "--instance", instance, "--workspace-id", workspace, "--json"]
        code, body = run(args)
        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            data = {"error": body}
        return name, {"exitCode": code, "response": data}

    for label, kind, names in [("sdk-methods", "context.describe", cap["methods"]), ("component-schemas", "components.schema", cap["components"])]:
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            results = dict(pool.map(lambda n: query(kind, n), names))
        (OUT / (label + ".json")).write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")
        print(label, len(results), "failed", [k for k, v in results.items() if v["exitCode"]])
    for name, args in [("official-skill-catalog.json", ["authoring", "skill", "list", "--json"]), ("platform-api-index.md", ["guide", "reference", "skills/hamlet-skill/SKILL.md"])]:
        code, body = run(args)
        (OUT / name).write_text(body)
        print(name, "exit", code)


if __name__ == "__main__":
    main()
