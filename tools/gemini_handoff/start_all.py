"""Start three Gemini task windows only when there is enough local working space."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
LANES = {"mexico": "墨西哥足球", "taiwan": "台湾探索", "middle-east": "中东街区"}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    free = shutil.disk_usage(ROOT).free / 1024**3
    result = {"root": str(ROOT), "freeGiB": round(free, 2), "minimumFreeGiB": 5, "taskWindows": list(LANES.values()), "started": False}
    for lane, name in LANES.items():
        assert (ROOT / "启动命令" / (name + ".command")).is_file()
        assert (ROOT / "docs/gemini-handoff/lanes" / lane / "START-PROMPT.md").is_file()
    if a.check:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if free < 5:
        print("磁盘保护：先完成云端归档和本地副本释放，再自动启动三任务。" + json.dumps(result, ensure_ascii=False))
        return 75
    for name in LANES.values():
        subprocess.run(["/usr/bin/open", "-a", "Terminal", str(ROOT / "启动命令" / (name + ".command"))], check=True)
    result["started"] = True
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
