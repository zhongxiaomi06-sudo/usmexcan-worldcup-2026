"""Offline regressions for AI and ball restart state, not a Unity test.

Runs the current author Lua with separate mocked binding environments. Inputs,
transforms, animation, and physics are simplified; a pass is not playtesting.
"""

import json
from pathlib import Path
import unittest

from lupa import LuaRuntime


REPO = Path(__file__).resolve().parents[4]
TARGET = json.loads(
    (REPO / "docs/gemini-handoff/lanes/mexico/target.json").read_text(encoding="utf-8")
)
SCRIPTS = (
    Path(TARGET["projectRoot"])
    / "ai-sessions"
    / TARGET["workspaceId"]
    / "wprefabs"
    / TARGET["prefabId"]
    / "scripts"
)


class AiRestartTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime(unpack_returned_tuples=True)
        self.lua.execute(
            """
            CS = { UnityEngine = {
                Time = { deltaTime = 0.05, time = 1 },
                Debug = { Log = function() end },
                Vector3 = function(x, y, z) return {x=x, y=y, z=z} end,
                Quaternion = { Euler = function() return {} end },
            } }
            typeof = function(value) return value end
            FreshCup = { players = {}, playerInfo = {} }

            function binding(source, name, position)
                local transform = {position = position,
                    parent = {Find = function() return nil end}}
                local object = {name = name, transform = transform,
                    GetComponent = function() return nil end}
                local env = setmetatable({self = {transform = transform,
                    gameObject = object}}, {__index = _G})
                local chunk = assert(load(source, name, 't', env))
                return env, chunk()
            end

            function setUpvalue(fn, wanted, value)
                for i = 1, math.huge do
                    local name = debug.getupvalue(fn, i)
                    if name == nil then break end
                    if name == wanted then debug.setupvalue(fn, i, value); return end
                end
                error('missing upvalue: ' .. wanted)
            end
            """
        )
        bind = self.lua.globals().binding
        ball_source = (SCRIPTS / "fresh_ball.lua").read_text(encoding="utf-8")
        ai_source = (SCRIPTS / "fresh_ai.lua").read_text(encoding="utf-8")
        position = self.lua.table(x=128, y=78.72, z=128)
        self.ball_env, self.ball = bind(ball_source, "ball", position)
        self.ai_source = ai_source
        self.cup = self.lua.globals().FreshCup
        self.cup.ball = self.ball
        self.cup.ballObject = self.ball_env.self.gameObject

    def bind_ai(self, name, x):
        position = self.lua.table(x=x, y=78.72, z=128)
        env, _ = self.lua.globals().binding(self.ai_source, name, position)
        env.Start()
        return env

    def test_controlled_ai_does_not_move_or_claim_ball_during_restart(self):
        self.ball.phase = "playing"
        self.cup.pes = self.lua.table(controlledId="fresh-home-07", dribbleCooldown=0)
        self.cup.localMoveInput = self.lua.table(x=1, z=0, sprint=False)
        self.cup.possession = "away"
        self.cup.lastTouch = "away-player"
        ai = self.bind_ai("fresh-home-07", 128.5)
        self.lua.globals().setUpvalue(self.ball_env.Update, "resetDelay", 1.0)

        ai.Update()

        with self.subTest("position"):
            self.assertEqual(ai.self.transform.position.x, 128.5)
        with self.subTest("dribbler"):
            self.assertIsNone(self.cup.pes.dribblerId)
        with self.subTest("last touch"):
            self.assertEqual(self.cup.lastTouch, "away-player")
        with self.subTest("possession"):
            self.assertEqual(self.cup.possession, "away")

    def pending_penalty_save(self, phase):
        self.ball.mode = "penalty"
        self.ball.phase = phase
        self.ball.round = 1
        ai = self.bind_ai("fresh-away-01", 128.5)
        self.lua.globals().setUpvalue(
            ai.Update, "pendingSave", self.lua.table(contact=0.01)
        )
        ai.Update()

    def test_pending_save_does_not_advance_finished_match(self):
        self.pending_penalty_save("finished")
        self.assertEqual(self.ball.round, 1)

    def test_pending_save_can_advance_active_penalty(self):
        self.pending_penalty_save("playing")
        self.assertEqual(self.ball.round, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
