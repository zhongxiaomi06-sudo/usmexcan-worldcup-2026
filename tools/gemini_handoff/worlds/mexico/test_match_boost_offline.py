import json
import os
from pathlib import Path
import unittest

from lupa import LuaRuntime

import test_pes_switch_offline as fixture


REPO = Path(__file__).resolve().parents[4]
TARGET = json.loads((REPO / "docs/gemini-handoff/lanes/mexico/target.json").read_text())
AUTHOR = Path(TARGET["projectRoot"]) / "ai-sessions" / TARGET["workspaceId"] / "wprefabs" / TARGET["prefabId"]
KINGDOM_SOURCE = Path(os.environ.get("MEXICO_KINGDOM_SOURCE", AUTHOR / "scripts/worldcup_kingdom.lua"))


class KingdomBoostTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime(unpack_returned_tuples=True)
        self.lua.execute(
            """
            local tr = { position = {x=0,y=78.5,z=0}, parent = {Find=function() return nil end} }
            actor = {isLocal=true,speed=4.5,position={x=0,y=78.5,z=0}}
            self = {gameObject={transform=tr},transform=tr}
            CS = {
              DouyinActorService={GetLocalActor=function() return actor end},
              UnityEngine={
                Time={time=0,deltaTime=0.05},Debug={Log=function() end},
                Input={GetKey=function() return false end},KeyCode={},
                Quaternion={Euler=function() return nil end}
              }
            }
            """
        )
        self.kingdom = self.lua.execute(KINGDOM_SOURCE.read_text(encoding="utf-8"))
        self.lua.globals().Start()
        self.actor = self.lua.globals().actor

    def test_purchase_adds_timed_match_boost(self):
        self.assertTrue(self.kingdom.BuyShopByIndex(1))
        self.assertEqual(self.kingdom.coins, 32)
        self.assertAlmostEqual(self.kingdom.shopShotBonus, 0.10)
        self.assertAlmostEqual(self.kingdom.shotBonus, 0.10)
        self.assertEqual(self.kingdom.shotBoostRemaining, 50)
        self.assertEqual(self.kingdom.stamina, 100)
        self.assertEqual(self.kingdom.purchaseLog[1].shot, 0.10)

    def test_medallion_training_survives_shop_expiry(self):
        self.kingdom.BuyShopByIndex(1)
        self.actor.position.x, self.actor.position.z = 24, 148
        self.lua.globals().Update()
        self.assertEqual(self.kingdom.crowns, 1)
        self.assertAlmostEqual(self.kingdom.shotTraining, 0.01)
        self.assertAlmostEqual(self.kingdom.shotBonus, 0.11)
        self.actor.position.x, self.actor.position.z = 0, 0
        for _ in range(1001):
            self.lua.globals().Update()
        self.assertEqual(self.kingdom.shotBoostRemaining, 0)
        self.assertEqual(self.kingdom.shopShotBonus, 0)
        self.assertAlmostEqual(self.kingdom.shotBonus, 0.01)

    def test_shuttle_key_uses_real_ground_height(self):
        self.lua.execute(
            """
            local vector = setmetatable({down={x=0,y=-1,z=0}}, {__call=function(_,x,y,z) return {x=x,y=y,z=z} end})
            CS.UnityEngine.Vector3 = vector
            hits = {
              Length = 2,
              [0] = {collider={isTrigger=false,gameObject={name="MexicoTerrainCentered"}},point={y=82.1}},
              [1] = {collider={isTrigger=false,gameObject={name="Professional_Soccer_Player"}},point={y=84.0}}
            }
            CS.UnityEngine.Physics = {RaycastAll=function() return hits end}
            CS.UnityEngine.KeyCode.N = "N"
            CS.UnityEngine.Input.GetKeyDown = function(key) return key == "N" end
            FreshCup.ball = {mode="kingdom",groundY=78.48}
            actor.Teleport = function(_,position) teleported=position end
            """
        )
        self.lua.globals().Update()
        self.assertEqual(self.lua.globals().teleported.x, 128)
        self.assertEqual(self.lua.globals().teleported.z, 52)
        self.assertAlmostEqual(self.lua.globals().teleported.y, 82.55)

    def test_all_medallions_and_best_shop_stay_balanced(self):
        positions = [(24,148),(146,40),(110,236),(232,144),(28,44),(224,232),(136,16),(16,136),(240,120),(120,240),(232,32),(24,32),(232,224),(24,224)]
        for x, z in positions:
            self.actor.position.x, self.actor.position.z = x, z
            self.lua.globals().Update()
        self.assertEqual(self.kingdom.crowns, 14)
        self.assertAlmostEqual(self.kingdom.shotTraining, 0.14)
        self.kingdom.BuyShopByIndex(3)
        self.assertAlmostEqual(self.kingdom.shotBonus, 0.34)
        self.assertLessEqual(self.kingdom.shotBonus, 0.35)


class MatchShotBoostTests(unittest.TestCase):
    def test_actual_shot_function_applies_and_caps_bonus(self):
        env = fixture.SwitchChargeTests("test_same_player_preserves_charge")
        env.setUp()
        env.ball.phase = "playing"
        env.pes.controlledId = "local-player"
        env.lua.execute(
            """
            local vector = setmetatable({ forward = { x = 1, y = 0, z = 0 } },
              { __call = function(_, x, y, z) return { x = x, y = y, z = z } end })
            CS.UnityEngine.Vector3 = vector
            local rotation = setmetatable({}, { __mul = function(_, v) return v end })
            local actor = { position = { x = 128, y = 78.72, z = 128 }, rotation = rotation, gameObject = {} }
            CS.DouyinActorService = { GetLocalActor = function() return actor end }
            FreshCup.kingdom = { shotBonus = 0 }
            shotPower = nil
            """
        )
        env.ball.Kick = env.lua.eval("function(_,_,power) shotPower = power; return true end")
        self.assertTrue(env.ball.ExecuteChargedShot(1.0))
        self.assertAlmostEqual(env.lua.globals().shotPower, 19.0)
        env.lua.globals().FreshCup.kingdom.shotBonus = 0.20
        env.ball.ExecuteChargedShot(1.0)
        self.assertAlmostEqual(env.lua.globals().shotPower, 22.8)
        env.lua.globals().FreshCup.kingdom.shotBonus = 0.80
        env.ball.ExecuteChargedShot(1.0)
        self.assertAlmostEqual(env.lua.globals().shotPower, 25.65)


if __name__ == "__main__":
    unittest.main(verbosity=2)
