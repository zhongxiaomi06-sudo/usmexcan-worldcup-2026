"""Offline regression checks for Mexico player AI; no Unity/editor integration."""

import json
import os
from pathlib import Path
import unittest

from lupa import LuaRuntime


REPO = Path(__file__).resolve().parents[4]
TARGET = json.loads((REPO / "docs/gemini-handoff/lanes/mexico/target.json").read_text(encoding="utf-8"))
AUTHOR = (Path(TARGET["projectRoot"]) / "ai-sessions" / TARGET["workspaceId"]
          / "wprefabs" / TARGET["prefabId"] / "scripts/fresh_ai.lua")
SOURCE = Path(os.environ.get("MEXICO_AI_TIMING_SOURCE", AUTHOR))


class AiTimingTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime(unpack_returned_tuples=True)
        self.lua.execute("""
            CS = { UnityEngine = { Time = { deltaTime = 0, time = 0 } } }
            local tr = { position = { x = 128, y = 0, z = 128 } }
            self = { transform = tr, gameObject = { name = 'fresh-away-07', transform = tr } }
            kicks, saves = 0, 0
            FreshCup = { players = {}, playerInfo = {}, pes = {},
                ballObject = { transform = { position = { x = 129, y = 0, z = 128 } } },
                ball = { phase = 'playing', mode = 'match', groundY = 0,
                    Kick = function() kicks = kicks + 1; return true end,
                    Save = function() saves = saves + 1 end } }
            function getup(fn, wanted)
                for i = 1, math.huge do
                    local name, value = debug.getupvalue(fn, i)
                    if name == nil then break end
                    if name == wanted then return value end
                end
                error('missing upvalue: ' .. wanted)
            end
            function setup(fn, wanted, value)
                for i = 1, math.huge do
                    local name = debug.getupvalue(fn, i)
                    if name == nil then break end
                    if name == wanted then debug.setupvalue(fn, i, value); return end
                end
                error('missing upvalue: ' .. wanted)
            end
        """)
        self.source = SOURCE.read_text(encoding="utf-8")
        self.lua.execute(self.source)
        self.update = self.lua.globals().Update
        self.getup = self.lua.globals().getup
        self.setup = self.lua.globals().setup

    def test_local_timers_advance_for_elapsed_seconds(self):
        for fps in (10, 30, 60):
            with self.subTest(fps=fps):
                self.setUp()
                self.lua.globals().FreshCup = None
                self.setup(self.update, "cooldown", 2.0)
                self.setup(self.update, "kickRemaining", 2.0)
                self.lua.globals().CS.UnityEngine.Time.deltaTime = 1 / fps
                for _ in range(fps):
                    self.update()
                self.assertAlmostEqual(self.getup(self.update, "animationClock"), 1, places=6)
                self.assertAlmostEqual(self.getup(self.update, "cooldown"), 1, places=6)
                self.assertAlmostEqual(self.getup(self.update, "kickRemaining"), 1, places=6)

    def test_delayed_kick_rechecks_ball_distance_and_phase(self):
        for distance, phase, mode, expected in ((1.0, "playing", "match", 1),
                                                  (3.0, "playing", "match", 0),
                                                  (1.0, "finished", "match", 0),
                                                  (1.0, "playing", "kingdom", 0)):
            with self.subTest(distance=distance, phase=phase, mode=mode):
                self.setUp()
                cup = self.lua.globals().FreshCup
                cup.ballObject.transform.position.x = 128 + distance
                cup.ball.phase, cup.ball.mode = phase, mode
                self.setup(self.update, "pendingKick", self.lua.table(
                    contact=0.14, action="dribble", dirX=1, dirZ=0, power=1, lift=0, spin=0))
                self.lua.globals().CS.UnityEngine.Time.deltaTime = 0.1
                self.update()
                if phase == "playing" and mode == "match":
                    self.update()
                if not expected:
                    self.assertIsNone(self.getup(self.update, "pendingKick"))
                self.assertEqual(self.lua.globals().kicks, expected)

    def test_delayed_save_rechecks_ball_distance_and_phase(self):
        for distance, phase, expected in ((1.0, "playing", 1), (3.0, "playing", 0),
                                           (1.0, "finished", 0)):
            with self.subTest(distance=distance, phase=phase):
                self.setUp()
                cup = self.lua.globals().FreshCup
                cup.ballObject.transform.position.x = 128 + distance
                cup.ball.phase, cup.ball.mode = phase, "penalty"
                self.setup(self.update, "pendingSave", self.lua.table(contact=0.14))
                self.lua.globals().CS.UnityEngine.Time.deltaTime = 0.1
                self.update()
                if phase == "playing":
                    self.update()
                if not expected:
                    self.assertIsNone(self.getup(self.update, "pendingSave"))
                self.assertEqual(self.lua.globals().saves, expected)

    def test_goal_sequence_clears_delayed_actions(self):
        cup = self.lua.globals().FreshCup
        cup.goalSequence = 2
        self.setup(self.update, "pendingKick", self.lua.table(contact=0.14))
        self.setup(self.update, "pendingSave", self.lua.table(contact=0.14))
        self.update()
        self.assertIsNone(self.getup(self.update, "pendingKick"))
        self.assertIsNone(self.getup(self.update, "pendingSave"))
        self.assertEqual(self.lua.globals().kicks, 0)
        self.assertEqual(self.lua.globals().saves, 0)

    def test_shared_chaser_deadline_uses_common_clock(self):
        first = self.getup(self.update, "updateChasers")
        self.setup(self.update, "animationClock", 5.0)
        self.lua.execute(self.source)
        second_update = self.lua.globals().Update
        second = self.getup(second_update, "updateChasers")
        self.setup(second_update, "animationClock", 0.5)
        cup = self.lua.globals().FreshCup
        self.lua.globals().CS.UnityEngine.Time.time = 5.0
        first(cup)
        self.lua.globals().CS.UnityEngine.Time.time = 5.3
        second(cup)
        self.assertAlmostEqual(cup.chaserUpdate, 5.52, places=6)

    def test_shared_kick_deadline_uses_common_clock(self):
        first = self.getup(self.update, "kickDecision")
        self.setup(self.update, "animationClock", 5.0)
        self.lua.execute(self.source)
        second_update = self.lua.globals().Update
        second = self.getup(second_update, "kickDecision")
        self.setup(second_update, "animationClock", 0.5)
        self.lua.execute("scheduled = 0; function schedule_stub() scheduled = scheduled + 1 end")
        self.setup(first, "scheduleKick", self.lua.globals().schedule_stub)
        self.setup(second, "scheduleKick", self.lua.globals().schedule_stub)
        cup = self.lua.globals().FreshCup
        self.lua.globals().CS.UnityEngine.Time.time = 5.0
        first(cup, cup.ball, 1.0)
        self.lua.globals().CS.UnityEngine.Time.time = 5.3
        second(cup, cup.ball, 1.0)
        self.assertEqual(self.lua.globals().scheduled, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
