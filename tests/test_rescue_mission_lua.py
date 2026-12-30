from pathlib import Path

import pytest
from lupa import LuaRuntime

SCRIPT = Path(__file__).resolve().parents[1] / "build" / "joker-street" / "photoreal" / "rescue-mission.lua"


@pytest.fixture
def mission():
    lua = LuaRuntime()
    lua.execute("CS = { UnityEngine = { Time = { time = 10 } } }")
    lua.execute(SCRIPT.read_text(encoding="utf-8"))
    lua.globals().Start()
    return lua.globals()


def test_rescue_requires_ordered_interactions(mission):
    assert not mission.Interact("supply")["accepted"]
    assert mission.GetMissionState()["stage"] == 0
    assert not mission.CanTrafficMove()

    assert mission.Interact("traffic")["accepted"]
    assert mission.CanTrafficMove()
    assert mission.Interact("supply")["accepted"]
    assert mission.GetMissionState()["carryingSupplies"]
    assert mission.Interact("deliver")["accepted"]
    assert not mission.GetMissionState()["carryingSupplies"]
    assert mission.GetMissionState()["delivered"]
    assert mission.Interact("settle")["accepted"]
    assert mission.GetMissionState()["completed"]


def test_duplicate_and_out_of_order_actions_do_not_change_state(mission):
    for action in ("traffic", "supply", "deliver"):
        assert mission.Interact(action)["accepted"]
    state = mission.GetMissionState()
    assert not mission.Interact("deliver")["accepted"]
    assert not mission.Interact("traffic")["accepted"]
    assert mission.GetMissionState()["transitions"] == state["transitions"]
    assert mission.GetMissionState()["stage"] == state["stage"]


def test_settlement_restarts_clean_mission(mission):
    for action in ("traffic", "supply", "deliver", "settle"):
        assert mission.Interact(action)["accepted"]
    assert mission.GetMissionState()["completedAt"] == 10

    assert mission.Interact("settle")["accepted"]
    state = mission.GetMissionState()
    assert state["stage"] == 0
    assert not state["suppliesCollected"]
    assert not state["delivered"]
    assert not state["completed"]
    assert state["completedAt"] == -1
    assert not mission.CanTrafficMove()


def test_dialogue_choice_is_scored_once_and_reset(mission):
    assert mission.RecordDialogueChoice("npc-route-guide", "A", 2)
    assert not mission.RecordDialogueChoice("npc-route-guide", "B", 0)
    assert mission.GetMissionState()["fairnessScore"] == 2
    assert mission.GetMissionState()["residentChoices"] == 1

    for action in ("traffic", "supply", "deliver", "settle"):
        assert mission.Interact(action)["accepted"]
    assert mission.GetMissionState()["fairnessScore"] == 2
    assert mission.GetMissionState()["residentChoices"] == 1
    assert mission.Interact("settle")["accepted"]
    assert mission.GetMissionState()["fairnessScore"] == 0
    assert mission.GetMissionState()["residentChoices"] == 0
