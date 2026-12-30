"""Open exactly the three handoff workspaces; does not send prompts or edit worlds."""
from pathlib import Path
import argparse
import datetime
import json
import subprocess

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs/gemini-handoff"
CODE = Path("/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code")
LANES = ("mexico", "taiwan", "middle-east")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="Check workspace inputs without opening windows")
    args = parser.parse_args()
    for lane in LANES:
        workspace = DOC / f"{lane}.code-workspace"
        prompt = DOC / "lanes" / lane / "START-PROMPT.md"
        d = json.loads(workspace.read_text())
        assert prompt.is_file()
        assert len(d["folders"]) == 1
        for folder in d["folders"]:
            assert (workspace.parent / folder["path"]).resolve().is_dir()
    assert CODE.is_file()
    if args.check:
        print("PASS: 3 lightweight lane workspaces and prompt paths")
        return
    result = []
    for lane in LANES:
        command = [str(CODE), "--new-window", str(DOC / f"{lane}.code-workspace"), str(DOC / "lanes" / lane / "START-PROMPT.md")]
        try:
            p = subprocess.run(command, capture_output=True, text=True, timeout=30)
            result.append({"world": lane, "exitCode": p.returncode, "stderr": p.stderr[:1500]})
        except subprocess.TimeoutExpired:
            result.append({"world": lane, "exitCode": 124, "note": "CLI timed out; inspect existing windows before reopening"})
    receipt = {"at": datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(), "windows": result, "promptsSubmitted": False, "note": "Command acceptance is not UI verification; inspect VS Code status separately."}
    (DOC / "window-launch.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
