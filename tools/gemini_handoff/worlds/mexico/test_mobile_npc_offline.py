"""Exercise the actual NPC Lua without loading the match guide or an editor."""
import unittest

from lupa import LuaRuntime

from mexico_cli import PREFAB_PATH


class IndependentNpcTests(unittest.TestCase):
    def test_referee_registers_interacts_and_cleans_up_without_coach(self):
        lua = LuaRuntime()
        lua.execute('''
          local pos = {x=50.6,y=78.5,z=130.3}
          local actor = {position={x=50.6,y=78.5,z=128}}
          self = {gameObject={name="district-steward-02"},transform={position=pos},
            EnableInteraction=function() enabled=true end,
            DisableInteraction=function() enabled=false end,
            AddInteractorButton=function() return {GetComponentInChildren=function() return nil end} end,
            RemoveInteractorButton=function() removed=true end}
          CS = {DouyinActorService={GetLocalActor=function() return actor end},
            UnityEngine={Quaternion={Euler=function() end},Time={time=1,deltaTime=0.02},
              Debug={Log=function() end},UI={Text={}},KeyCode={},Input={GetKeyDown=function() return false end}}}
          typeof=function(x) return x end
        ''')
        lua.execute((PREFAB_PATH / 'scripts/worldcup_npc.lua').read_text())
        lua.execute('Start(); FreshCup.npcDialog.Tick(); Update(); OnFocus(); OnInteractorButtonClick(1)')
        self.assertEqual(lua.eval('FreshCup.npcDialog.activeNpcName'), 'district-steward-02')
        self.assertTrue(lua.eval('enabled and #FreshCup.npcDialog.options == 3'))
        self.assertIsNone(lua.eval('FreshCup.npcStates["district-steward-01"]'))
        lua.execute('OnDestroy()')
        self.assertTrue(lua.eval('removed and not enabled and not FreshCup.npcDialog.isOpen'))
        self.assertIsNone(lua.eval('next(FreshCup.npcStates)'))
        self.assertIsNone(lua.eval('FreshCup.npcDialog.FindNearest()'))


if __name__ == '__main__':
    unittest.main()
