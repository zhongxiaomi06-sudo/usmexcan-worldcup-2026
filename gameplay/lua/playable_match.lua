-- playable_match.lua — 可试玩的 90 秒足球：碰撞踢球、进球计分、自动回中圈。
local UnityEngine = CS.UnityEngine
local Time = UnityEngine.Time
local CENTER = { x = 128, y = 78.6, z = 128 }
local HALF_L, GOAL_HALF_W = 52.5, 3.66
local score = { home = 0, away = 0 }
local timeLeft = 90.0
local resetting = false
local lastLog = nil
local Match = { score = score, timeLeft = timeLeft }

local function resetBall()
  local ball = _G.WorldCup and _G.WorldCup.ball
  if ball then ball.ResetTo(CENTER.x, CENTER.y, CENTER.z) end
  resetting = false
end

function Start()
  _G.WorldCup = _G.WorldCup or {}
  _G.WorldCup.match = Match
  resetting = true
end

function Update()
  if timeLeft <= 0 then return end
  timeLeft = math.max(0, timeLeft - Time.deltaTime)
  Match.timeLeft = timeLeft
  if resetting then resetBall() end
  local obj = _G.WorldCup and _G.WorldCup.ballObject
  if not obj then return end
  local p = obj.transform.position
  local side = nil
  if p.x > CENTER.x + HALF_L and math.abs(p.z - CENTER.z) <= GOAL_HALF_W then side = "home" end
  if p.x < CENTER.x - HALF_L and math.abs(p.z - CENTER.z) <= GOAL_HALF_W then side = "away" end
  if side then
    score[side] = score[side] + 1
    resetting = true
    UnityEngine.Debug.Log("PLAYABLE_SCORE home=" .. score.home .. " away=" .. score.away)
  end
  local text = string.format("PLAYABLE_HUD %d:%d %.0f", score.home, score.away, timeLeft)
  if text ~= lastLog then lastLog = text; UnityEngine.Debug.Log(text) end
end

return Match
