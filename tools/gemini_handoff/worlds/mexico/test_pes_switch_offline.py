"""Offline regression checks for the current Mexico PES ball source.

Run with the repository's .venv Python. This does not connect to the editor or
exercise Unity input, physics, animation, or the scene.
"""

import json
import os
from pathlib import Path
import unittest

from lupa import LuaRuntime


REPO = Path(__file__).resolve().parents[4]
TARGET = REPO / "docs/gemini-handoff/lanes/mexico/target.json"
PROJECT = Path(json.loads(TARGET.read_text(encoding="utf-8"))["projectRoot"])
DEFAULT_BALL_SOURCE = (
    PROJECT
    / "ai-sessions/workspace_86cm0r4z/wprefabs/worldcup-mexico/scripts/fresh_ball.lua"
)
BALL_SOURCE = Path(os.environ.get("MEXICO_BALL_SOURCE", DEFAULT_BALL_SOURCE))


class SwitchChargeTests(unittest.TestCase):
    def setUp(self):
        lua = LuaRuntime(unpack_returned_tuples=True)
        lua.execute(
            """
            local tr = {
                position = { x = 128, y = 78.72, z = 128 },
                parent = { Find = function() return nil end },
            }
            self = { transform = tr, gameObject = {
                transform = tr, GetComponent = function() return nil end,
            } }
            typeof = function(value) return value end
            keyDown, keyHeld, shotCalls = {}, {}, 0
            CS = { UnityEngine = {
                Time = { deltaTime = 0, time = 0 },
                Debug = { Log = function() end },
                GameObject = { Find = function() return nil end },
                Input = { GetKey = function(key) return keyHeld[key] or false end,
                          GetKeyDown = function(key) return keyDown[key] or false end },
                KeyCode = setmetatable({}, { __index = function(_, key) return key end }),
            } }
            FreshCup = { players = { ['fresh-home-07'] = {} }, playerInfo = {} }
            """
        )
        ball = lua.execute(BALL_SOURCE.read_text(encoding="utf-8"))
        self.lua = lua
        self.ball = ball
        find_upvalue = lua.eval(
            """function(fn, wanted)
                for i = 1, math.huge do
                    local name, value = debug.getupvalue(fn, i)
                    if name == nil then break end
                    if name == wanted then return value end
                end
                error('missing upvalue: ' .. wanted)
            end"""
        )
        self.pes = find_upvalue(ball.ExecuteChargedShot, "Pes")
        self.pes.chargingShot = True
        self.pes.shotCharge = 0.75

    def test_switch_cancels_charge(self):
        self.assertTrue(self.pes.SetControlled("fresh-home-07", "test-switch"))
        self.assertFalse(self.pes.chargingShot)
        self.assertEqual(self.pes.shotCharge, 0)

    def test_same_player_preserves_charge(self):
        self.assertTrue(self.pes.SetControlled("local-player", "test-same"))
        self.assertTrue(self.pes.chargingShot)
        self.assertEqual(self.pes.shotCharge, 0.75)

    def test_unknown_player_preserves_charge_and_control(self):
        self.assertFalse(self.pes.SetControlled("missing", "test-invalid"))
        self.assertEqual(self.pes.controlledId, "local-player")
        self.assertTrue(self.pes.chargingShot)
        self.assertEqual(self.pes.shotCharge, 0.75)

    def test_charge_switch_release_does_not_shoot(self):
        self.ball.phase = "playing"
        self.pes.chargingShot = False
        self.ball.ExecuteChargedShot = self.lua.eval(
            "function() shotCalls = shotCalls + 1; return true end"
        )
        self.lua.execute("keyDown.E = true; keyHeld.E = true")
        self.lua.globals().Update()
        self.assertTrue(self.pes.chargingShot)
        self.assertTrue(self.pes.SetControlled("fresh-home-07", "test-switch"))
        self.lua.execute("keyDown.E = false; keyHeld.E = false")
        self.lua.globals().Update()
        self.assertEqual(self.lua.globals().shotCalls, 0)
        self.lua.execute("keyDown.E = true; keyHeld.E = true")
        self.lua.globals().Update()
        self.lua.execute("keyDown.E = false; keyHeld.E = false")
        self.lua.globals().Update()
        self.assertEqual(self.lua.globals().shotCalls, 1)

    def test_finished_match_does_not_start_charge(self):
        self.ball.phase = "finished"
        self.pes.chargingShot = False
        self.lua.execute("keyDown.E = true; keyHeld.E = true")
        self.lua.globals().Update()
        self.assertFalse(self.pes.chargingShot)

    def test_restart_delay_cancels_charge(self):
        self.ball.phase = "playing"
        self.lua.execute(
            """for i = 1, math.huge do
                local name = debug.getupvalue(Update, i)
                if name == nil then error('missing resetDelay') end
                if name == 'resetDelay' then debug.setupvalue(Update, i, 1.0); break end
            end"""
        )
        self.lua.execute("keyHeld.E = true")
        self.lua.globals().Update()
        self.assertFalse(self.pes.chargingShot)
        self.assertEqual(self.pes.shotCharge, 0)

    def test_npc_interaction_remains_available_after_match(self):
        self.ball.phase = "finished"
        self.pes.chargingShot = False
        self.lua.execute(
            """npcCalls = 0
            FreshCup.npcDialog = { nearestNpc = {}, nearestDistance = 2,
                TryInteractNearest = function() npcCalls = npcCalls + 1 end }
            keyDown.E = true; keyHeld.E = true"""
        )
        self.lua.globals().Update()
        self.assertEqual(self.lua.globals().npcCalls, 1)
        self.assertFalse(self.pes.chargingShot)

    def test_player_actions_wait_for_set_piece(self):
        actions = ("PesShortPass", "PesThroughBall", "PesHighCross",
                   "ExecuteChargedShot", "ManualKick", "ManualTackle",
                   "TriggerSmartInteract")
        for action in actions:
            for waiting in (False, True):
                with self.subTest(action=action, waiting=waiting):
                    self.setUp()
                    self.ball.phase = "playing"
                    self.lua.execute(
                        """local vector = setmetatable({ forward = { x = 1, y = 0, z = 0 } },
                                { __call = function(_, x, y, z) return { x = x, y = y, z = z } end })
                        CS.UnityEngine.Vector3 = vector
                        local rotation = setmetatable({}, { __mul = function(_, v) return v end })
                        local actor = { position = { x = 128, y = 78.72, z = 128 },
                            rotation = rotation, gameObject = {} }
                        CS.DouyinActorService = { GetLocalActor = function() return actor end }
                        FreshCup.players['fresh-home-07'] = { transform = {
                            position = { x = 140, y = 78.72, z = 128 }, rotation = rotation } }
                        FreshCup.playerInfo['fresh-home-07'] = { team = 'home', label = '07' }
                        kickCalls = 0"""
                    )
                    self.ball.Kick = self.lua.eval(
                        "function() kickCalls = kickCalls + 1; return true end"
                    )
                    self.lua.execute(
                        """function setResetDelay(value)
                            for i = 1, math.huge do
                                local name = debug.getupvalue(Update, i)
                                if name == nil then error('missing resetDelay') end
                                if name == 'resetDelay' then debug.setupvalue(Update, i, value); return end
                            end
                        end"""
                    )
                    self.lua.globals().setResetDelay(1 if waiting else 0)
                    getattr(self.ball, action)()
                    if action == "TriggerSmartInteract":
                        # The NPC/shop interaction must never kick, including during play.
                        self.assertEqual(self.lua.globals().kickCalls, 0)
                        self.ball.CancelShot()
                        self.ball.BeginShot("pointer")
                        self.assertEqual(self.pes.chargingShot, not waiting)
                        self.ball.ReleaseShot("pointer")
                        # The mock starts with the actor and ball already placed.
                        self.lua.execute("""for i = 1, 100 do
                            if debug.getupvalue(Update, i) == 'playerPlacementPending' then
                                debug.setupvalue(Update, i, false); break
                            end
                        end""")
                        self.lua.globals().Update()
                        self.assertEqual(self.lua.globals().kickCalls, 0 if waiting else 1)
                    else:
                        self.assertEqual(self.lua.globals().kickCalls, 0 if waiting else 1)

    def test_scheduled_set_piece_still_kicks(self):
        self.ball.phase = "playing"
        self.pes.chargingShot = False
        self.lua.globals().CS.UnityEngine.Time.deltaTime = 0.1
        self.lua.execute(
            """function setUpvalue(fn, wanted, value)
                for i = 1, math.huge do
                    local name = debug.getupvalue(fn, i)
                    if name == nil then error('missing upvalue: ' .. wanted) end
                    if name == wanted then debug.setupvalue(fn, i, value); return end
                end
            end
            forceCalls = 0
            local rigidbody = { IsNull = function() return false end,
                WakeUp = function() end, AddForce = function() forceCalls = forceCalls + 1 end }
            self.gameObject.GetComponent = function() return rigidbody end
            CS.UnityEngine.Vector3 = setmetatable({ zero = {} },
                { __call = function(_, x, y, z) return { x = x, y = y, z = z } end })
            CS.UnityEngine.ForceMode = { Impulse = 1 }"""
        )
        self.ball.ResetTo = self.lua.eval("function() end")
        setup = self.lua.globals().setUpvalue
        setup(self.lua.globals().Update, "resetDelay", 0.05)
        setup(self.lua.globals().Update, "pendingSetPiece",
              self.lua.table(kind="GOAL-KICK", team="away", bx=175, bz=128))
        self.lua.globals().Update()
        self.assertEqual(self.lua.globals().forceCalls, 1)
        self.assertEqual(self.lua.globals().FreshCup.lastTouch, "fresh-away-06")

    def test_real_kick_is_rejected_during_restart(self):
        self.ball.phase = "playing"
        self.lua.execute(
            """forceCalls = 0
            local rigidbody = { IsNull = function() return false end,
                WakeUp = function() end, AddForce = function() forceCalls = forceCalls + 1 end }
            self.gameObject.GetComponent = function() return rigidbody end
            CS.UnityEngine.Vector3 = setmetatable({ zero = {} },
                { __call = function(_, x, y, z) return { x = x, y = y, z = z } end })
            CS.UnityEngine.ForceMode = { Impulse = 1 }
            function setResetDelay(value)
            for i = 1, math.huge do
                local name = debug.getupvalue(Update, i)
                if name == nil then error('missing resetDelay') end
                if name == 'resetDelay' then debug.setupvalue(Update, i, value); return end
            end end
            setResetDelay(1)"""
        )
        self.assertFalse(self.ball.Kick(1, 0, 10, 0.1, 0))
        self.assertEqual(self.lua.globals().forceCalls, 0)
        self.lua.globals().setResetDelay(0)
        self.assertTrue(self.ball.Kick(1, 0, 10, 0.1, 0))
        self.assertEqual(self.lua.globals().forceCalls, 1)

    def test_restart_tackle_preserves_cooldown_and_dribbler(self):
        self.ball.phase = "playing"
        self.pes.dribblerId = "local-player"
        self.lua.execute(
            """local rotation = setmetatable({}, { __mul = function(_, v) return v end })
            CS.UnityEngine.Vector3 = { forward = { x = 1, y = 0, z = 0 } }
            local actor = { position = { x = 128, y = 78.72, z = 128 },
                rotation = rotation, gameObject = {} }
            CS.DouyinActorService = { GetLocalActor = function() return actor end }
            for i = 1, math.huge do
                local name = debug.getupvalue(Update, i)
                if name == nil then error('missing resetDelay') end
                if name == 'resetDelay' then debug.setupvalue(Update, i, 1); break end
            end"""
        )
        self.assertFalse(self.ball.ManualTackle())
        self.assertIsNone(self.lua.globals().FreshCup.nextTackleTime)
        self.assertEqual(self.pes.dribblerId, "local-player")

    def test_one_second_of_match_time_at_different_frame_rates(self):
        for fps in (10, 30, 60):
            with self.subTest(fps=fps):
                self.ball.phase = "playing"
                self.ball.timeLeft = 120
                self.pes.chargingShot = False
                self.lua.globals().CS.UnityEngine.Time.deltaTime = 1 / fps
                for _ in range(fps):
                    self.lua.globals().Update()
                self.assertAlmostEqual(self.ball.timeLeft, 119, places=6)


if __name__ == "__main__":
    unittest.main(verbosity=2)
