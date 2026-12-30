#!/usr/bin/env python3
"""Approach and kick the ball using native input after a fresh preview spawn."""
import json
from pathlib import Path
import sys

from PIL import Image, ImageChops, ImageStat

sys.path.insert(0, str(Path(__file__).resolve().parent))
import playtest_keyboard as k


def main():
    k.activate()
    k.switch_input()
    before = k.capture("kick-start")
    k.hold(13, 0.8)
    k.hold(2, 0.5)
    k.hold(13, 0.8)
    after = k.capture("kick-end")
    k.switch_input()
    a = Image.open(before).convert("RGB").resize((480, 300))
    b = Image.open(after).convert("RGB").resize((480, 300))
    delta = sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3
    report = {"status": "passed" if delta > 0.5 else "failed",
              "before": before.name, "after": after.name, "meanPixelDelta": round(delta, 3),
              "note": "Native approach sequence; inspect ball displacement in the two screenshots."}
    path = k.OUT / "native-kick-report.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
