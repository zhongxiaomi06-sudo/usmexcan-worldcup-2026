"""Check real handoff contracts, paths, scopes and archive byte integrity."""
import csv
import hashlib
import json
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs/gemini-handoff"


def main():
    checks = []
    for p in DOC.rglob("*.json"):
        json.loads(p.read_text())
    checks.append("JSON parse: pass")
    index = json.loads((DOC / "reference/index.json").read_text())
    for record in index["documentation"]:
        p = DOC / "reference" / record["file"]
        assert record["exitCode"] == 0, p
        assert hashlib.sha256(p.read_bytes()).hexdigest() == record["sha256"], p
    checks.append(f"Official documentation: {len(index['documentation'])} successful commands and matching hashes")
    caps = json.loads((DOC / "reference/mexico-capabilities.json").read_text())["result"]
    for file, names in [("sdk-methods.json", caps["methods"]), ("component-schemas.json", caps["components"])]:
        d = json.loads((DOC / "reference" / file).read_text())
        assert set(d) == set(names), file
        for name, result in d.items():
            assert result["exitCode"] == 0 and result["response"].get("ok") is True, (file, name)
    checks.append(f"Public SDK: {len(caps['methods'])} signatures, {len(caps['components'])} schemas")
    roots = set()
    for lane in ["mexico", "taiwan", "middle-east"]:
        p = DOC / "lanes" / lane
        target = json.loads((p / "target.json").read_text())
        assert target["world"] == lane
        assert Path(target["projectRoot"]).is_dir()
        assert target["projectRoot"] not in roots
        roots.add(target["projectRoot"])
        author = Path(target["projectRoot"]) / "ai-sessions" / target["workspaceId"] / "wprefabs" / target["prefabId"]
        assert author.is_dir(), author
        for name in ["START-PROMPT.md", "AGENTS.md", "STATUS.md"]:
            assert (p / name).is_file()
        assert str(author.parent.parent.parent.parent) == target["projectRoot"]
    checks.append("Three unique project targets and real author paths: pass")
    broken = []
    # Original vendor snapshots preserve upstream relative references. Their lookup
    # mechanism is guide reference, so only authored navigation is checked here.
    for p in DOC.rglob("*.md"):
        if "reference" in p.relative_to(DOC).parts:
            continue
        for match in re.findall(r"\[[^\]]*\]\(([^)]+)\)", p.read_text()):
            link = match.split("#", 1)[0]
            if not link or re.match(r"[a-z]+://", link):
                continue
            if not (p.parent / link).exists():
                broken.append((str(p.relative_to(DOC)), link))
    assert not broken, broken
    checks.append("Authored Markdown navigation: pass")
    with (DOC / "file-inventory.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert rows
    released_path = DOC / "cloud-released-files.json"
    released_files = json.loads(released_path.read_text()).get("files", {}) if released_path.is_file() else {}
    cleaned_path = DOC / "cleaned-caches.json"
    cleaned_prefixes = tuple(x["path"].rstrip("/") + "/" for x in (json.loads(cleaned_path.read_text()).get("items", []) if cleaned_path.is_file() else []))
    local_count = 0
    cloud_released_count = 0
    cleaned_cache_count = 0
    missing = []
    for r in rows:
        rel = r["repositoryRelativePath"]
        if (ROOT / rel).is_file():
            local_count += 1
        elif rel in released_files:
            rec = released_files[rel]
            assert rec.get("remoteVerified") is True and rec.get("restoreVerified") is True and rec.get("localReleased") is True, rel
            assert int(rec.get("bytes", -1)) == int(r["bytes"]) and len(str(rec.get("sha256", ""))) == 64, rel
            cloud_released_count += 1
        elif cleaned_prefixes and rel.startswith(cleaned_prefixes):
            cleaned_cache_count += 1
        else:
            missing.append(rel)
    assert not missing, missing[:10]
    invalid = [r["repositoryRelativePath"] for r in rows if r["formatCheck"] in ["invalid-header-or-length", "short-header"]]
    checks.append(f"Inventory: {len(rows)} tracked ({local_count} local, {cloud_released_count} cloud-verified released, {cleaned_cache_count} cleaned public caches); {len(invalid)} invalid GLB headers")
    zpath = DOC / "gemini-three-world-handoff.zip"
    if zpath.exists():
        manifest = json.loads((DOC / "package-manifest.json").read_text())
        with zipfile.ZipFile(zpath) as z:
            assert z.testzip() is None
            assert len(z.namelist()) == len(set(z.namelist()))
            for r in manifest["files"]:
                data = z.read(r["path"])
                assert len(data) == r["bytes"] and hashlib.sha256(data).hexdigest() == r["sha256"]
                assert hashlib.sha256((ROOT / r["path"]).read_bytes()).hexdigest() == r["sha256"], r["path"]
            assert all(not n.startswith("build/") for n in z.namelist())
        expected = (DOC / "package-sha256.txt").read_text().split()[0]
        assert hashlib.sha256(zpath.read_bytes()).hexdigest() == expected
        checks.append("ZIP restore bytes, selected-file hashes, no world binaries: pass")
    for s in checks:
        print(s)
    if invalid:
        print("Existing invalid GLB paths:", json.dumps(invalid[:20], ensure_ascii=False))


if __name__ == "__main__":
    main()
