"""Package only the small handoff documents, skills and helper scripts."""
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs/gemini-handoff"
ZIP = DOC / "gemini-three-world-handoff.zip"


def main():
    files = [p for p in DOC.rglob("*") if p.is_file() and not p.is_symlink() and p != ZIP and p.name not in {"package-manifest.json", "package-sha256.txt"}]
    files += [p for p in (ROOT / "tools/gemini_handoff").glob("*.py") if p.is_file()]
    files += [ROOT / ".agents/skills/three-world-handoff/SKILL.md"]
    files += [ROOT / "造世界建模.command"]
    files += list((ROOT / "启动命令").glob("*.command"))
    files += [p for p in (ROOT / "specs/004-gemini-three-world-handoff").rglob("*") if p.is_file()]
    records = [{"path": p.relative_to(ROOT).as_posix(), "bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(set(files))]
    manifest = DOC / "package-manifest.json"
    manifest.write_text(json.dumps({"schemaVersion": 1, "includesWorldBinaries": False, "files": records}, ensure_ascii=False, indent=2) + "\n")
    with zipfile.ZipFile(ZIP, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(set(files)):
            z.write(p, p.relative_to(ROOT).as_posix())
        z.write(manifest, manifest.relative_to(ROOT).as_posix())
    (DOC / "package-sha256.txt").write_text(hashlib.sha256(ZIP.read_bytes()).hexdigest() + "  " + ZIP.name + "\n")
    print(json.dumps({"files": len(records) + 1, "zipBytes": ZIP.stat().st_size, "sha256": hashlib.sha256(ZIP.read_bytes()).hexdigest()}))


if __name__ == "__main__":
    main()
