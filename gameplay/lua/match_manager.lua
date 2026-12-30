-- match_manager.lua — 十一人制友谊赛状态机、比分、时钟、纪律与事件串行化。
local Time = CS.UnityEngine.Time

local Match = {
  state = "boot",
  half = 1,
  timeLeft = 0,
  breakLeft = 0,
  clockScale = 1.0,
  pendingEnd = false,
  score = { home = 0, away = 0 },
  currentRestart = nil,
  discipline = {},
}
local players = {}
local eventQueue = {}
local config = nil

local function activeState()
  return Match.half == 1 and "first_half" or "second_half"
end

function Match.IsPlaying()
  return Match.state == "first_half" or Match.state == "second_half"
end

function Match.RegisterPlayer(player)
  players[#players + 1] = player
end

function Match.RegisterAI(ai)
  Match.RegisterPlayer(ai)
end

function Match.IsSentOff(playerId)
  return playerId ~= nil and Match.discipline[playerId] and Match.discipline[playerId].sentOff or false
end

function Match.ApplyCard(playerId, card)
  if not playerId or card == "none" then return end
  local d = Match.discipline[playerId] or { yellow = 0, red = 0, sentOff = false }
  Match.discipline[playerId] = d
  if card == "yellow" then
    d.yellow = d.yellow + 1
    if d.yellow >= 2 then d.red = d.red + 1; d.sentOff = true end
  elseif card == "red" then
    d.red = d.red + 1
    d.sentOff = true
  end
end

function Match.PlaceBall(x, z)
  local ball = _G.WorldCup and _G.WorldCup.ball
  if ball then ball.PlaceAt(x, z) end
end

function Match.KickoffReset()
  if not config then return end
  Match.PlaceBall(config.CENTER.x, config.CENTER.z)
  for _, player in ipairs(players) do
    if player.PlaceForKickoff then player.PlaceForKickoff(Match.half)
    elseif player.ReturnHome then player.ReturnHome(Match.half) end
  end
end

function Match.BeginHalf(half)
  Match.half = half
  Match.timeLeft = config.HALF_SECONDS
  Match.pendingEnd = false
  Match.currentRestart = { type = "kickoff" }
  Match.state = "kickoff"
  Match.KickoffReset()
  Match.state = activeState()
end

function Match.StartMatch()
  config = _G.WorldCup and _G.WorldCup.config
  if not config then return false end
  Match.score.home, Match.score.away = 0, 0
  Match.discipline = {}
  Match.currentRestart = nil
  eventQueue = {}
  Match.BeginHalf(1)
  return true
end

function Match.Whistle()
  if not Match.pendingEnd then return end
  if Match.half == 1 then
    Match.state = "half_time"
    Match.breakLeft = config.HALFTIME_SECONDS
  else
    Match.state = "ended"
    Match.timeLeft = 0
  end
end

function Match.SubmitEvent(kind, data)
  eventQueue[#eventQueue + 1] = { kind = kind, data = data }
end

function Match.OnGoal(side)
  Match.SubmitEvent("ball_out", { type = "goal", side = side })
end

local function consumeEvent(item)
  local event = item.data
  if not event then return end
  if Match.pendingEnd then Match.Whistle(); return end
  if not Match.IsPlaying() then return end

  if item.kind == "ball_out" and event.type == "goal" then
    local scoringTeam = event.side == config.AttackDir("home", Match.half) and "home" or "away"
    Match.score[scoringTeam] = Match.score[scoringTeam] + 1
    Match.currentRestart = { type = "kickoff", scoringTeam = scoringTeam }
    Match.state = "kickoff"
    Match.KickoffReset()
    Match.state = activeState()
    return
  end

  if item.kind == "foul" then
    Match.ApplyCard(event.playerId, event.card)
  end
  Match.currentRestart = event
  if event.restart == "penalty" and event.team then
    local restart = _G.WorldCup.restart
    local pos = restart.PositionFor("penalty", config.AttackDir(event.team, Match.half), event, config)
    Match.PlaceBall(pos.x, pos.z)
  elseif event.x and event.z then
    Match.PlaceBall(event.x, event.z)
  end
  for _, player in ipairs(players) do
    if player.PrepareRestart then player.PrepareRestart(event) end
  end
end

function Start()
  _G.WorldCup = _G.WorldCup or {}
  _G.WorldCup.match = Match
  Match.StartMatch()
end

function Update()
  if not config then
    if not Match.StartMatch() then return end
  end
  if Match.state == "half_time" then
    Match.breakLeft = math.max(0, Match.breakLeft - Time.deltaTime * Match.clockScale)
    if Match.breakLeft <= 0 then Match.BeginHalf(2) end
    return
  end
  if not Match.IsPlaying() then return end

  while #eventQueue > 0 and Match.IsPlaying() do
    local item = table.remove(eventQueue, 1)
    consumeEvent(item)
  end
  if not Match.IsPlaying() then return end

  Match.timeLeft = math.max(0, Match.timeLeft - Time.deltaTime * Match.clockScale)
  if Match.timeLeft <= 0 then Match.pendingEnd = true end
end

return Match
