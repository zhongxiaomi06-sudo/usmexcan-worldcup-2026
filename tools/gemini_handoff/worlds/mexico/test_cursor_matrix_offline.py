"""Exercise the public input branches on the authored Lua using a synthetic roster."""
import itertools
import json
import os
from pathlib import Path
import unittest

import test_pes_switch_offline as fixture


CAPTAIN = "local-player"
OUTFIELD = [CAPTAIN] + [f"fresh-home-{i:02}" for i in range(2, 11)]
PASS_COUNTER = {"Q": "passCount", "Z": "throughPassCount", "X": "crossCount"}


class CursorMatrixTests(unittest.TestCase):
    def make_match(self, source, target, key, broadcast):
        env = fixture.SwitchChargeTests("test_same_player_preserves_charge")
        env.setUp()
        lua, pes, ball = env.lua, env.pes, env.ball
        globals_ = lua.globals()
        globals_.roster = lua.table_from(OUTFIELD + ["fresh-home-01", "fresh-away-07"])
        globals_.source, globals_.target = source, target
        globals_.manual = key in ("L", "Tab")
        globals_.FreshCup.broadcastEnabled = broadcast
        lua.execute('''
            local vector = setmetatable({forward = {x=1,y=0,z=0}},
                {__call=function(_,x,y,z) return {x=x,y=y,z=z, magnitude=math.sqrt(x*x+y*y+z*z)} end})
            CS.UnityEngine.Vector3 = vector
            local rotation = setmetatable({}, {__mul=function(_,v) return v end})
            FreshCup.ballObject = self.gameObject
            FreshCup.possession = 'home'
            impulses = 0
            vector.zero = vector(0,0,0)
            CS.UnityEngine.ForceMode = {Impulse=1}
            local body = {velocity=vector.zero, angularVelocity=vector.zero,
                IsNull=function() return false end, WakeUp=function() end,
                AddForce=function(_,v,mode) if mode==1 then impulses=impulses+1 end end}
            self.gameObject.GetComponent = function() return body end
            for _,name in ipairs(roster) do
                local x = 194  -- outside pass range unless eligible below
                if name == source then x = manual and 144 or 128 end
                if name == target then x = manual and 131 or 146 end
                if name == 'fresh-home-01' or name == 'fresh-away-07' then x = 128 end
                local tr = {position = vector(x,78.72,128), rotation = rotation}
                local go = {transform=tr}
                FreshCup.players[name] = go
                FreshCup.playerInfo[name] = {team=name=='fresh-away-07' and 'away' or 'home'}
                if name == 'local-player' then
                    captain = {gameObject=go, position=tr.position, rotation=rotation,
                        Immobilize=function(_,v) locked=v end, StopMove=function() end,
                        MoveContinuously=function() end}
                    CS.DouyinActorService = {GetLocalActor=function() return captain end}
                end
            end
            for i=1,100 do
                local name=debug.getupvalue(Update,i)
                if name=='playerPlacementPending' then debug.setupvalue(Update,i,false) end
                if name=='groundY' then debug.setupvalue(Update,i,78.72) end
            end
        ''')
        ball.phase = "playing"
        ball.CancelShot()
        self.assertTrue(pes.SetControlled(source, "fixture-placement"))
        return env

    def test_directed_transitions(self):
        rows = []
        for source, target in itertools.permutations(OUTFIELD, 2):
            for broadcast, key in itertools.product((False, True), ("L", "Tab", "Q", "Z", "X")):
                with self.subTest(source=source, target=target, broadcast=broadcast, key=key):
                    env = self.make_match(source, target, key, broadcast)
                    g = env.lua.globals()
                    env.ball.BeginShot("pointer")
                    self.assertTrue(env.pes.chargingShot)
                    g.keyDown[key] = True
                    g.Update()
                    self.assertEqual(env.pes.controlledId, target)
                    self.assertFalse(env.pes.chargingShot)
                    g.keyDown[key] = False
                    env.ball.ReleaseShot("pointer")
                    g.Update()
                    self.assertEqual(env.pes.controlledId, target)
                    self.assertEqual(env.pes.shotCount, 0)
                    self.assertEqual(g.impulses, int(key in PASS_COUNTER))
                    self.assertEqual(bool(g.locked), target != CAPTAIN)
                    self.assertFalse(g.FreshCup.localMoveInput.moving)
                    if key in PASS_COUNTER:
                        self.assertEqual(env.pes[PASS_COUNTER[key]], 1)
                        self.assertEqual(g.FreshCup.pendingPass.target, target)
                        self.assertEqual(g.FreshCup.lastTouch, source)
                    rows.append([source, target, broadcast, key])
        self.assertEqual(len(rows), 900)
        if path := os.environ.get("MEXICO_MATRIX_OUT"):
            Path(path).write_text(json.dumps({"columns": ["from", "to", "broadcast", "key"],
                                              "passed": rows}, indent=1))

    def test_switch_while_touching_waits_for_separation(self):
        env = self.make_match(CAPTAIN, "fresh-home-07", "L", True)
        g = env.lua.globals()
        g.captain.position.x = 128
        g.Update()
        self.assertEqual(env.pes.dribblerId, CAPTAIN)
        g.keyDown.L = True
        g.Update()
        g.keyDown.L = False
        g.Update()
        self.assertEqual(env.pes.controlledId, "fresh-home-07")
        g.captain.position.x = 132
        g.Update()
        g.captain.position.x = 128
        g.Update()
        self.assertEqual(env.pes.controlledId, CAPTAIN)


if __name__ == "__main__":
    unittest.main(verbosity=2)
