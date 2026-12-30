import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "build" / "joker-street" / "reference" / "manifest"
STAGES = {"any", "traffic", "supply", "deliver", "settle", "completed"}
SOURCES = {"verified", "creative_supplement", "source_missing"}


def test_dialogue_ids_references_and_sources():
    people = json.loads((MANIFEST / "people.json").read_text(encoding="utf-8"))["people"]
    npc_ids = {person["id"] for person in people if person["id"].startswith("npc-")}
    rows = [json.loads(line) for line in (MANIFEST / "dialogue.jsonl").read_text().splitlines() if line.strip()]
    assert len(rows) >= 16
    assert len({row["dialogueId"] for row in rows}) == len(rows)
    for row in rows:
        assert row["npcId"] in npc_ids
        assert row["sourceType"] in SOURCES
        assert row["missionStage"] in STAGES
        assert row["speaker"] and row["text"]
        if row["sourceType"] == "verified":
            assert row["timecodes"]
        if row["sourceType"] == "creative_supplement":
            assert "创作" in row["speaker"]


def test_each_primary_npc_has_daily_and_mission_dialogue():
    rows = [json.loads(line) for line in (MANIFEST / "dialogue.jsonl").read_text().splitlines() if line.strip()]
    counts = Counter(row["npcId"] for row in rows)
    assert set(counts) == {"npc-restaurant-owner", "npc-cafe-owner", "npc-market-vendor", "npc-route-guide", "npc-bookstore-owner", "npc-pharmacy-staff"}
    for npc_id, count in counts.items():
        assert count >= 4
        assert any(row["missionStage"] == "any" for row in rows if row["npcId"] == npc_id)
        assert any(row["missionStage"] == "completed" for row in rows if row["npcId"] == npc_id)


def test_branch_choices_have_responses_and_fairness_outcomes():
    rows = [json.loads(line) for line in (MANIFEST / "dialogue.jsonl").read_text().splitlines() if line.strip()]
    assert len(rows) >= 40
    choices = [row for row in rows if "choiceA" in row]
    assert len(choices) >= 8
    for row in choices:
        assert row["choiceA"] and row["choiceB"]
        assert row["responseA"] and row["responseB"]
        assert row["fairnessA"] > 0 and row["fairnessB"] == 0
