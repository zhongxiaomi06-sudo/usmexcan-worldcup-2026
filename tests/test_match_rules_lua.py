from pathlib import Path

import pytest
from lupa import LuaRuntime

LUA = Path(__file__).resolve().parents[1] / "gameplay" / "lua"


@pytest.fixture
def runtime():
    lua = LuaRuntime()
    lua.execute("CS = { UnityEngine = { Time = { deltaTime = 0 } } }")
    return lua


def load(lua, name):
    return lua.execute((LUA / name).read_text(encoding="utf-8"))


def pos(lua, x, z, y=0.25):
    return lua.table(x=x, y=y, z=z)


def test_goal_requires_full_crossing_between_posts_and_under_bar(runtime):
    config = load(runtime, "match_config.lua")
    restart = load(runtime, "restart_manager.lua")
    touch = runtime.table(team="home", attackDir=1)
    old = pos(runtime, 180.0, 128)
    new = pos(runtime, 181.0, 128)
    assert restart.ClassifyCrossing(old, new, touch, config, 0)["type"] == "goal"
    assert restart.ClassifyCrossing(pos(runtime, 180.3, 128), new, touch, config, 0) is None
    assert restart.ClassifyCrossing(pos(runtime, 180.0, 131.9), pos(runtime, 181.0, 131.9), touch, config, 0)["type"] != "goal"
    assert restart.ClassifyCrossing(pos(runtime, 180.0, 128, 3.0), pos(runtime, 181.0, 128, 3.0), touch, config, 0)["type"] != "goal"


def test_throw_corner_and_goal_kick_assign_correct_team(runtime):
    config = load(runtime, "match_config.lua")
    restart = load(runtime, "restart_manager.lua")
    home = runtime.table(team="home", attackDir=1)
    away = runtime.table(team="away", attackDir=-1)
    throw = restart.ClassifyCrossing(pos(runtime, 128, 161.7), pos(runtime, 128, 162.5), home, config, 0)
    assert throw["type"] == "throw_in" and throw["team"] == "away"
    corner = restart.ClassifyCrossing(pos(runtime, 180, 140), pos(runtime, 181, 140), away, config, 0)
    assert corner["type"] == "corner" and corner["team"] == "home"
    goal_kick = restart.ClassifyCrossing(pos(runtime, 180, 140), pos(runtime, 181, 140), home, config, 0)
    assert goal_kick["type"] == "goal_kick" and goal_kick["team"] == "away"


def test_offside_position_involvement_and_restart_exceptions(runtime):
    config = load(runtime, "match_config.lua")
    offside = load(runtime, "offside_rules.lua")
    player, ball = pos(runtime, 150, 128), pos(runtime, 140, 128)
    assert offside.Evaluate(player, ball, 145, 1, True, None, config)["type"] == "offside"
    assert offside.Evaluate(player, ball, 145, 1, False, None, config) is None
    for kind in ("throw_in", "goal_kick", "corner"):
        assert offside.Evaluate(player, ball, 145, 1, True, kind, config) is None
    assert offside.Evaluate(pos(runtime, 130, 128), ball, 145, 1, True, None, config) is None


def test_foul_penalty_and_discipline(runtime):
    config = load(runtime, "match_config.lua")
    foul = load(runtime, "foul_rules.lua")
    contact = runtime.table(foul=True, defenderTeam="home", attackDir=1,
                            position=pos(runtime, 80, 128), severity="yellow")
    event = foul.Evaluate(contact, config)
    assert event["restart"] == "penalty" and event["team"] == "away"
    match = load(runtime, "match_manager.lua")
    match.ApplyCard("home_2", "yellow")
    match.ApplyCard("home_2", "yellow")
    assert match.IsSentOff("home_2")


def test_match_goal_half_time_and_full_time(runtime):
    config = load(runtime, "match_config.lua")
    runtime.globals().WorldCup = runtime.table(config=config)
    match = load(runtime, "match_manager.lua")
    assert match.StartMatch()
    match.SubmitEvent("ball_out", runtime.table(type="goal", side=1))
    runtime.execute("CS.UnityEngine.Time.deltaTime = 0.01")
    runtime.globals().Update()
    assert match.score.home == 1 and match.state == "first_half"

    match.timeLeft = 0.005
    runtime.globals().Update()
    assert match.pendingEnd
    match.SubmitEvent("ball_out", runtime.table(type="throw_in", x=128, z=162, team="away"))
    runtime.globals().Update()
    assert match.state == "half_time"
    match.breakLeft = 0.005
    runtime.globals().Update()
    assert match.state == "second_half" and match.half == 2

    match.timeLeft = 0.005
    runtime.globals().Update()
    match.SubmitEvent("ball_out", runtime.table(type="goal_kick", x=80, z=128, team="home"))
    runtime.globals().Update()
    assert match.state == "ended"
