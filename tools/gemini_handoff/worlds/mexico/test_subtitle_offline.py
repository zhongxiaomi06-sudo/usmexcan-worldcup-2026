import json
import os
from pathlib import Path
import unittest

from lupa import LuaRuntime


REPO = Path(__file__).resolve().parents[4]
TARGET = json.loads((REPO / "docs/gemini-handoff/lanes/mexico/target.json").read_text())
AUTHOR = Path(TARGET["projectRoot"]) / "ai-sessions" / TARGET["workspaceId"] / "wprefabs" / TARGET["prefabId"]
SOURCE = Path(os.environ.get("MEXICO_HUD_SOURCE", AUTHOR / "scripts/worldcup_hud.lua"))


class SubtitleTests(unittest.TestCase):
    def test_close_hides_future_messages_until_reenabled(self):
        lua = LuaRuntime(unpack_returned_tuples=True)
        lua.execute(
            """
            objects = {}
            buttonsReady = false
            function object(path)
              local go = {path=path,activeSelf=true}
              local text = {text=""}
              local button = {onClick={AddListener=function(_,fn) go.click=fn end,RemoveListener=function() go.click=nil end}}
              local rect = {sizeDelta={x=240,y=16},anchoredPosition={x=0,y=0},position={x=0,y=0}}
              local trigger = {triggers={Add=function() end,Remove=function() end}}
              go.GetComponent=function(_,kind)
                currentGo=go
                if kind == "Text" then return text
                elseif kind == "Button" and not buttonsReady then return nil
                elseif kind == "Button" then return button
                elseif kind == "Rect" then return rect
                elseif kind == "EventTrigger" or kind == CS.UnityEngine.EventSystems.EventTrigger then return trigger end
                return nil
              end
              go.AddComponent=function(_,kind) return go:GetComponent(kind) end
              go.GetComponentInChildren=function() return text end
              go.SetActive=function(_,value) go.activeSelf=value end
              go.text=text
              objects[path]=go
              return go
            end
            scope = {GetGameObjectByPath=function(_,path) return object(path) end}
            require=function() return {from=function() return scope end} end
            typeof=function(value) return value end
            CS = {UnityEngine={
              Time={time=1,deltaTime=.02},
              UI={Text="Text",Button="Button",RectTransform="Rect"},
              EventSystems={EventTrigger={Entry=function()
                local entry={callback={AddListener=function(_,fn) currentGo.click=fn end}}
                return entry
              end},EventTriggerType={PointerClick=1,PointerDown=2,PointerUp=3,PointerExit=4,Cancel=5}},
              RectTransformUtility={WorldToScreenPoint=function() return {x=0,y=0} end},
              Screen={width=1920,height=1080},Vector2=function(x,y) return {x=x,y=y} end,
              Input={GetKeyDown=function() return false end},KeyCode={}
            }}
            FreshCup = {
              ball={mode="match",phase="playing",timeLeft=120,home=0,away=0},
              kingdom={coins=40,crowns=0,totalCrowns=14,totalZones=14,level=1,speed=4.5,stamina=100,currentZoneName="中央球场",message="第一条",messageId=1,messageUntil=100},
              pes={controlledLabel="#10",chargingShot=false,shotCharge=0,bannerText="",bannerUntil=0},
              npcDialog={isOpen=false,nearestNpc=nil,options={}},players={},broadcastEnabled=true
            }
            """
        )
        lua.execute(SOURCE.read_text(encoding="utf-8"))
        lua.globals().Start()
        lua.globals().buttonsReady = True
        lua.globals().Update()
        self.assertFalse(lua.eval('objects["kingdomPanel"].activeSelf'))
        lua.eval('objects["hudRoot/subtitleModeBtn"].click()')
        lua.globals().Update()
        self.assertTrue(lua.eval('objects["kingdomPanel"].activeSelf'))
        lua.eval('objects["kingdomPanel/dismissSubtitleBtn"].click()')
        lua.globals().Update()
        self.assertFalse(lua.eval('objects["kingdomPanel"].activeSelf'))
        self.assertEqual(lua.eval('objects["hudRoot/subtitleModeBtn/subtitleModeLabel"].text.text'), "字幕 · 隐藏")
        lua.execute('FreshCup.kingdom.message="第二条";FreshCup.kingdom.messageId=2')
        lua.globals().Update()
        self.assertFalse(lua.eval('objects["kingdomPanel"].activeSelf'))
        lua.eval('objects["hudRoot/subtitleModeBtn"].click()')
        lua.globals().Update()
        self.assertTrue(lua.eval('objects["kingdomPanel"].activeSelf'))
        self.assertEqual(lua.eval('objects["hudRoot/subtitleModeBtn/subtitleModeLabel"].text.text'), "字幕 · 自动")


if __name__ == "__main__":
    unittest.main(verbosity=2)
