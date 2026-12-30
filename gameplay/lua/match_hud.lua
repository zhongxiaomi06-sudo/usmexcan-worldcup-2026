-- match_hud.lua — 向官方 Runtime UI 提供只读快照；UI 不可用时保留日志证据。
local Hud = { lastText = nil }

function Hud.GetSnapshot()
  local m = _G.WorldCup and _G.WorldCup.match
  if not m then return nil end
  return {
    state = m.state,
    half = m.half,
    timeLeft = m.timeLeft,
    score = { home = m.score.home, away = m.score.away },
    restart = m.currentRestart,
    discipline = m.discipline,
  }
end

function Update()
  local s = Hud.GetSnapshot()
  if not s then return end
  local text = string.format("H%d %s %d:%d %.1f", s.half, s.state, s.score.home, s.score.away, s.timeLeft)
  if text ~= Hud.lastText then
    Hud.lastText = text
    CS.UnityEngine.Debug.Log("WORLD_CUP_HUD " .. text)
  end
end

return Hud
