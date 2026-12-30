#!/usr/bin/env python3
"""校准导出模组的编辑器类型；默认只检查，--apply 才写入。"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from zaoworld.glb import load_glb, save_glb
from zaoworld.inject import set_runtime_model_geometry

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODULES = ROOT / "exported" / "world-cup" / "modules"
DEFAULT_BACKUPS = ROOT / "exported" / "backups"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--modules", type=Path, default=DEFAULT_MODULES)
    parser.add_argument("--backup-dir", type=Path, default=DEFAULT_BACKUPS)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    rows = []
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    for path in sorted(args.modules.glob("*/model.glb")):
        glb = load_glb(path)
        before_type = (glb.runtime_module.get("editor") or {}).get("modelType")
        changed = set_runtime_model_geometry(glb)
        row = {
            "resourceId": glb.resource_id,
            "path": str(path),
            "beforeModelType": before_type,
            "afterModelType": 2,
            "changed": changed,
            "beforeSha256": sha256(path),
        }
        if args.apply and changed:
            args.backup_dir.mkdir(parents=True, exist_ok=True)
            backup = args.backup_dir / f"{path.parent.name}-model-{stamp}.glb"
            shutil.copy2(path, backup)
            save_glb(glb, path)
            row.update(backup=str(backup), afterSha256=sha256(path))
        rows.append(row)
    print(json.dumps({"ok": bool(rows), "applied": args.apply, "modules": rows}, ensure_ascii=False, indent=2))
    return 0 if rows else 2


if __name__ == "__main__":
    raise SystemExit(main())
