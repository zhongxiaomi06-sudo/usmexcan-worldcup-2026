#!/usr/bin/env python3
"""pack_world_cup_mix.py — 按 recipes/world-cup.json 打出 world-cup.mix。

用法：
    python3 tools/pack_world_cup_mix.py   # → exported/world-cup/world-cup.mix
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    return subprocess.call(
        [
            sys.executable,
            str(ROOT / "tools" / "zw.py"),
            "pack-mix",
            str(ROOT / "recipes" / "world-cup.json"),
            str(ROOT / "exported" / "world-cup" / "world-cup.mix"),
        ]
    )


if __name__ == "__main__":
    raise SystemExit(main())
