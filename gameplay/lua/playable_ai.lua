-- playable_ai.lua — 简单可验证的球员追球、回位和踢球，不依赖完整比赛状态机。
local UnityEngine = CS.UnityEngine
local Time = UnityEngine.Time
local TEAM = "away"
local PLAYER_INDEX = 1
local ATTACK_DIR = -1
local HOME_X, HOME_Z = 128, 128
local SPEED = 2.5
local KICK_COOLDOWN = 1.0
local cooldown = 0.0
local AI = {}

local function moveToward(tx, tz, dt)
  local p = self.transform.position
  local dx, dz = tx - p.x, tz - p.z
  local dist = math.sqrt(dx * dx + dz * dz)
  if dist > 0.05 then
    local step = math.min(SPEED * dt, dist)
    self.transform.position = UnityEngine.Vector3(p.x + dx / dist * step, p.y, p.z + dz / dist * step)
    self.transform.rotation = UnityEngine.Quaternion.Euler(0, math.deg(math.atan2(dx, dz)), 0)
  end
  return dist
end

function Start()
  local name = self.gameObject.name or ""
  TEAM = name:find("home") and "home" or "away"
  ATTACK_DIR = TEAM == "home" and 1 or -1
  local p = self.transform.position
  HOME_X, HOME_Z = p.x, p.z
  _G.WorldCup = _G.WorldCup or {}
  _G.WorldCup.aiPlayers = _G.WorldCup.aiPlayers or {}
  _G.WorldCup.aiPlayers[name] = self.gameObject
end

function Update()
  cooldown = math.max(0, cooldown - Time.deltaTime)
  local obj = _G.WorldCup and _G.WorldCup.ballObject
  if not obj then return end
  local bp = obj.transform.position
  local dist = moveToward(bp.x, bp.z, Time.deltaTime)
  if dist > 12.0 then
    moveToward(HOME_X, HOME_Z, Time.deltaTime)
  elseif dist <= 1.35 and cooldown <= 0 and _G.WorldCup.ball then
    _G.WorldCup.ball.Kick(ATTACK_DIR, 0, 4.0)
    cooldown = KICK_COOLDOWN
  end
end

return AI
