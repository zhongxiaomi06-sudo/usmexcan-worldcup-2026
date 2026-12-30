local RuntimeScope = require("official.core.runtime_scope")
local scope = nil
local scoreText = nil
local modeText = nil
local kingdomPanel = nil
local kingdomStats = nil
local kingdomHint = nil
local kingdomCrowns = nil
local kingdomSpeed = nil
local lastText = ""

function Start()
  scope = RuntimeScope.from(self.gameObject)
  if scope then
    scoreText = scope:GetGameObjectByPath("hudRoot/score"):GetComponent(typeof(CS.UnityEngine.UI.Text))
    modeText = scope:GetGameObjectByPath("hudRoot/mode"):GetComponent(typeof(CS.UnityEngine.UI.Text))
    kingdomPanel = scope:GetGameObjectByPath("kingdomPanel")
    kingdomStats = scope:GetGameObjectByPath("kingdomPanel/stats"):GetComponent(typeof(CS.UnityEngine.UI.Text))
    kingdomHint = scope:GetGameObjectByPath("kingdomPanel/hint"):GetComponent(typeof(CS.UnityEngine.UI.Text))
    kingdomCrowns = scope:GetGameObjectByPath("kingdomPanel/crownsText"):GetComponent(typeof(CS.UnityEngine.UI.Text))
    kingdomSpeed = scope:GetGameObjectByPath("kingdomPanel/speedText"):GetComponent(typeof(CS.UnityEngine.UI.Text))
  end
end

function Update()
  local cup = _G.FreshCup
  local ball = cup and cup.ball
  if not scope or not scoreText or not modeText or not ball then return end
  if kingdomPanel then kingdomPanel:SetActive(ball.mode == "kingdom") end
  if ball.mode == "kingdom" then
    local kingdom = cup.kingdom
    scoreText.text = string.format("王国探索  LV.%d", kingdom and kingdom.level or 1)
    modeText.text = "B: 返回球场   E: 购买 / 互动"
    if kingdom and kingdomStats then kingdomStats.text = string.format("金币 %d", kingdom.coins) end
    if kingdom and kingdomCrowns then
      kingdomCrowns.text = string.format("王冠 %d/%d", kingdom.crowns, kingdom.totalCrowns)
    end
    if kingdom and kingdomSpeed then
      kingdomSpeed.text = string.format("速度 %.1f · 体力 %d", kingdom.speed, math.floor(kingdom.stamina))
    end
    if kingdom and kingdomHint then kingdomHint.text = kingdom.message end
    return
  end
  local minutes = math.floor(ball.timeLeft / 60)
  local seconds = math.floor(ball.timeLeft % 60)
  local text = string.format("%d : %d   %02d:%02d", ball.home, ball.away, minutes, seconds)
  if text ~= lastText then
    scoreText.text = text
    lastText = text
  end
  if ball.phase == "finished" then
    modeText.text = "FULL TIME  R: RESTART"
  elseif ball.mode == "penalty" then
    modeText.text = string.format("PENALTY %d/5  M:MODE T:WEATHER", ball.round)
  elseif ball.mode == "training" then
    modeText.text = string.format("TRAINING +%d  M:MODE T:WEATHER", ball.award)
  else
    modeText.text = "M: MODE  T: WEATHER  R: RESTART"
  end
end

return {}
