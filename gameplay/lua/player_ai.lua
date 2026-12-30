-- player_ai.lua — 场上球员 AI；比赛方向、阵容位置和纪律由 match_manager 统一提供。
local UnityEngine = CS.UnityEngine
local Time = UnityEngine.Time

local TEAM = "away"
local PLAYER_INDEX = 10
local ATTACK_DIR = -1 -- 构建期兼容值；运行时优先使用 match_manager 的半场方向。
local HOME_X, HOME_Z = 20, 0
local SPEED_NO_BALL = 5.0
local SPEED_WITH_BALL = 3.8
local KICK_RANGE = 1.2
local SHOOT_RANGE = 12.0
local SHOOT_FORCE = 18.0
local DRIBBLE_FORCE = 4.0
local HOME_ARRIVE = 0.5
local state = "RETURN_HOME"
local AI = { team = TEAM, index = PLAYER_INDEX }

local function pos() return self.transform.position end
local function config() return _G.WorldCup and _G.WorldCup.config end
local function match() return _G.WorldCup and _G.WorldCup.match end
local function ballApi() return _G.WorldCup and _G.WorldCup.ball end

local function seek(tx, tz, speed, dt)
  local p = pos()
  local dx, dz = tx - p.x, tz - p.z
  local dist = math.sqrt(dx * dx + dz * dz)
  if dist > 1e-4 then
    local step = math.min(speed * dt, dist)
    self.transform.position = UnityEngine.Vector3(p.x + dx / dist * step, p.y, p.z + dz / dist * step)
    self.transform.rotation = UnityEngine.Quaternion.Euler(0, math.deg(math.atan2(dx, dz)), 0)
  end
  return dist
end

local function homePosition(half)
  local c = config()
  if c then return c.KickoffPosition(TEAM, PLAYER_INDEX, half or 1) end
  return { x = HOME_X, z = HOME_Z }
end

function AI.PlaceForKickoff(half)
  local h = homePosition(half)
  local p = pos()
  self.transform.position = UnityEngine.Vector3(h.x, p.y, h.z)
  state = "RETURN_HOME"
end

function AI.ReturnHome(half)
  local h = homePosition(half)
  HOME_X, HOME_Z = h.x, h.z
  state = "RETURN_HOME"
end

function AI.PrepareRestart()
  state = "RETURN_HOME"
end

function Start()
  _G.WorldCup = _G.WorldCup or {}
  if _G.WorldCup.match then
    _G.WorldCup.match.RegisterPlayer(AI)
    AI.registered = true
  end
end

function Update()
  local m, c = match(), config()
  if not m or not c then return end
  if not AI.registered then m.RegisterPlayer(AI); AI.registered = true end
  if not m.IsPlaying() or m.IsSentOff(TEAM .. "_" .. PLAYER_INDEX) then return end
  local ball = ballApi()
  local ballObject = _G.WorldCup.ballObject
  if not ball or not ballObject then return end
  local bp = ballObject.transform.position
  local p = pos()
  local dt = Time.deltaTime
  local ballDist = math.sqrt((bp.x - p.x) ^ 2 + (bp.z - p.z) ^ 2)
  local attackDir = c.AttackDir(TEAM, m.half)

  if ballDist <= KICK_RANGE then state = "DRIBBLE"
  elseif state ~= "DRIBBLE" then
    local chaseRange = PLAYER_INDEX >= 6 and 20.0 or 12.0
    if ballDist < chaseRange then state = "CHASE" else state = "RETURN_HOME" end
  end

  if state == "CHASE" then
    seek(bp.x, bp.z, SPEED_NO_BALL, dt)
  elseif state == "DRIBBLE" then
    local goalX = c.CENTER.x + attackDir * c.PITCH_HALF_L
    ball.SetLastTouch(TEAM)
    if math.abs(goalX - p.x) <= SHOOT_RANGE then
      ball.Kick(attackDir, 0, SHOOT_FORCE)
      state = "RETURN_HOME"
    else
      ball.Kick(attackDir, 0, DRIBBLE_FORCE)
      seek(bp.x, bp.z, SPEED_WITH_BALL, dt)
    end
  else
    local h = homePosition(m.half)
    if seek(h.x, h.z, SPEED_NO_BALL, dt) <= HOME_ARRIVE then state = "CHASE" end
  end
end

return AI
