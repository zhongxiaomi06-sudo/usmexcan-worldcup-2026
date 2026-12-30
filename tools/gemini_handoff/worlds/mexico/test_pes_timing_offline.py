"""Offline timing regression for Mexico's ball Lua; not a Unity integration test."""

import json
import os
from pathlib import Path
import unittest

from lupa import LuaRuntime


REPO = Path(__file__).resolve().parents[4]
TARGET = json.loads((REPO / "docs/gemini-handoff/lanes/mexico/target.json").read_text())
AUTHOR = (
    Path(TARGET["projectRoot"])
    / "ai-sessions"
    / TARGET["workspaceId"]
    / "wprefabs"
    / TARGET["prefabId"]
    / "scripts/fresh_ball.lua"
)
SOURCE = Path(os.environ.get("MEXICO_TIMING_SOURCE", AUTHOR))


class TimingTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime(unpack_returned_tuples=True)
        self.lua.execute(
            """
            local tr = { position = { x = 128, y = 78.72, z = 128 },
                         parent = { Find = function() return nil end } }
            self = { transform = tr, gameObject = { transform = tr,
                     GetComponent = function() return nil end } }
            typeof = function(value) return value end
            held = {}
            CS = { UnityEngine = {
                Time = { deltaTime = 0, time = 0 },
                Debug = { Log = function() end },
                GameObject = { Find = function() return nil end },
                Input = { GetKey = function(key) return held[key] or false end,
                          GetKeyDown = function() return false end },
                KeyCode = setmetatable({}, { __index = function(_, key) return key end }),
            } }
            FreshCup = { players = {}, playerInfo = {} }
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
            """
        )
        self.ball = self.lua.execute(SOURCE.read_text(encoding="utf-8"))
        self.update = self.lua.globals().Update
        self.pes = self.lua.globals().getup(self.ball.ExecuteChargedShot, "Pes")
        self.ball.phase = "playing"
        self.ball.timeLeft = 120

    def frames(self, fps, n):
        self.lua.globals().CS.UnityEngine.Time.deltaTime = 1 / fps
        clock = self.lua.globals().CS.UnityEngine.Time
        for _ in range(n):
            clock.time += clock.deltaTime
            self.update()

    def test_match_clock_tracks_elapsed_time(self):
        for fps in (10, 30, 60):
            with self.subTest(fps=fps):
                self.ball.timeLeft = 120
                self.frames(fps, fps)
                self.assertAlmostEqual(self.ball.timeLeft, 119, places=6)

    def test_charge_tracks_elapsed_time(self):
        self.lua.globals().held["E"] = True
        for fps in (10, 30, 60):
            with self.subTest(fps=fps):
                self.ball.CancelShot()
                self.ball.BeginShot("keyboard")
                self.assertTrue(self.pes.chargingShot)
                self.frames(fps, 3 * fps // 10)
                self.assertAlmostEqual(self.pes.shotCharge, 0.625, places=6)

    def test_finished_and_kingdom_pause_match_clock(self):
        for fps in (10, 30, 60):
            with self.subTest(fps=fps):
                self.ball.phase = "finished"
                self.ball.mode = "match"
                self.frames(fps, fps)
                self.assertEqual(self.ball.timeLeft, 120)
                self.ball.phase = "playing"
                self.ball.mode = "kingdom"
                self.frames(fps, fps)
                self.assertEqual(self.ball.timeLeft, 120)

    def test_zero_delta_does_not_advance_clock_or_delay(self):
        self.lua.globals().setup(self.update, "resetDelay", 0.53)
        self.lua.globals().CS.UnityEngine.Time.deltaTime = 0
        self.update()
        self.assertEqual(self.ball.timeLeft, 120)
        self.assertEqual(self.lua.globals().getup(self.update, "resetDelay"), 0.53)

    def test_restart_delay_stops_clock_and_dispatches_once(self):
        for fps in (10, 30, 60):
            with self.subTest(fps=fps):
                self.setUp()
                self.lua.execute("restarts = 0; function reset_stub() restarts = restarts + 1 end")
                self.ball.ResetPosition = self.lua.globals().reset_stub
                self.lua.globals().setup(self.update, "resetDelay", 0.53)
                self.frames(fps, int(0.53 * fps))
                self.assertEqual(self.ball.timeLeft, 120)
                self.assertEqual(self.lua.globals().restarts, 0)
                self.frames(fps, 1)
                self.assertEqual(self.ball.timeLeft, 120)
                self.assertEqual(self.lua.globals().restarts, 1)
                self.frames(fps, 1)
                self.assertAlmostEqual(self.ball.timeLeft, 120 - 1 / fps, places=6)
                self.assertEqual(self.lua.globals().restarts, 1)

    def test_set_piece_delay_routes_without_counting_match_time(self):
        for fps in (10, 30, 60):
            with self.subTest(fps=fps):
                self.setUp()
                self.lua.execute("dispatches = 0; function dispatch_stub() dispatches = dispatches + 1 end")
                setup = self.lua.globals().setup
                setup(self.update, "pendingSetPiece", self.lua.table(kind="test"))
                setup(self.update, "executePendingSetPiece", self.lua.globals().dispatch_stub)
                setup(self.update, "resetDelay", 0.53)
                self.frames(fps, int(0.53 * fps))
                self.assertEqual(self.ball.timeLeft, 120)
                self.assertEqual(self.lua.globals().dispatches, 0)
                self.frames(fps, 1)
                self.assertEqual(self.ball.timeLeft, 120)
                self.assertEqual(self.lua.globals().dispatches, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
