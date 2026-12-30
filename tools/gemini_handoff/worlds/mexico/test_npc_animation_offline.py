import json
from pathlib import Path
import unittest

from lupa import LuaRuntime


REPO = Path(__file__).resolve().parents[4]
TARGET = json.loads((REPO / "docs/gemini-handoff/lanes/mexico/target.json").read_text())
SOURCE = Path(TARGET["projectRoot"]) / "ai-sessions" / TARGET["workspaceId"] / "wprefabs" / TARGET["prefabId"] / "scripts/worldcup_npc.lua"


class NpcAnimationTests(unittest.TestCase):
    def assert_no_slide_without_animation(self, patrol):
        lua = LuaRuntime()
        lua.execute(
            """
            local pos = {x=46.5,y=78.5,z=120.4}
            local actor = {position={x=200,y=78.5,z=200}}
            self = {gameObject={name="district-fan-01"},transform={position=pos},
              EnableInteraction=function() end,DisableInteraction=function() end,
              AddInteractorButton=function() return nil end,RemoveInteractorButton=function() end}
            CS = {DouyinActorService={GetLocalActor=function() return actor end},
              UnityEngine={Quaternion={Euler=function() end},Time={time=1,deltaTime=0.02},
                Debug={Log=function() end},UI={Text={}},KeyCode={},Input={GetKeyDown=function() return false end}}}
            typeof=function(x) return x end
            """
        )
        if patrol:
            lua.globals().EnablePatrol = True
        lua.execute(SOURCE.read_text(encoding="utf-8"))
        lua.globals().Start()
        for _ in range(100):
            lua.globals().Update()
        self.assertEqual(lua.eval('self.transform.position.x'), 46.5)
        self.assertEqual(lua.eval('self.transform.position.z'), 120.4)

    def test_default_idle_does_not_slide(self):
        self.assert_no_slide_without_animation(False)

    def test_patrol_does_not_slide_when_run_cannot_play(self):
        self.assert_no_slide_without_animation(True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
