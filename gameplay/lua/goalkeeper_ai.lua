-- goalkeeper_ai.lua — 守门员在本方罚球区内站位、拦截和解围。
local UnityEngine = CS.UnityEngine
local Time = UnityEngine.Time
local TEAM = "home"
local PLAYER_INDEX = 1
local HOME_X, HOME_Z = 80, 128
local state = "HOME"
local Keeper = { team = TEAM, index = PLAYER_INDEX, role = "GK" }

local function config() return _G.WorldCup and _G.WorldCup.config end
local function match() return _G.WorldCup and _G.WorldCup.match end

local function moveToward(tx, tz, speed, dt)
  local p = self.transform.position
  local dx, dz = tx - p.x, tz - p.z
  local dist = math.sqrt(dx * dx + dz * dz)
  if dist > 1e-4 then
    local step = math.min(speed * dt, dist)
    self.transform.position = UnityEngine.Vector3(p.x + dx / dist * step, p.y, p.z + dz / dist * step)
  end
  return dist
end

function Keeper.PlaceForKickoff(half)
  local c = config()
  if not c then return end
  local h = c.KickoffPosition(TEAM, 1, half)
  local p = self.transform.position
  self.transform.position = UnityEngine.Vector3(h.x, p.y, h.z)
  state = "HOME"
end

function Keeper.ReturnHome(half) Keeper.PlaceForKickoff(half) end
function Keeper.PrepareRestart() state = "HOME" end

function Start()
  _G.WorldCup = _G.WorldCup or {}
  if _G.WorldCup.match then
    _G.WorldCup.match.RegisterPlayer(Keeper)
    Keeper.registered = true
  end
end

function Update()
  local c, m = config(), match()
  if not c or not m then return end
  if not Keeper.registered then m.RegisterPlayer(Keeper); Keeper.registered = true end
  if not m.IsPlaying() or m.IsSentOff(TEAM .. "_1") then return end
  local ballObject = _G.WorldCup.ballObject
  if not ballObject then return end
  local bp = ballObject.transform.position
  local dir = c.AttackDir(TEAM, m.half)
  local ownGoalX = c.CENTER.x - dir * c.PITCH_HALF_L
  local p = self.transform.position
  local dist = math.sqrt((bp.x - p.x) ^ 2 + (bp.z - p.z) ^ 2)
  local inArea = math.abs(bp.x - ownGoalX) <= c.PENALTY_AREA_L
    and math.abs(bp.z - c.CENTER.z) <= c.PENALTY_AREA_HALF_W

  if inArea and dist < 12.0 then
    moveToward(bp.x, bp.z, 5.5, Time.deltaTime)
    if dist <= 1.5 and _G.WorldCup.ball then
      _G.WorldCup.ball.SetLastTouch(TEAM)
      _G.WorldCup.ball.Kick3(dir, 0.45, 0, 20.0)
    end
  else
    moveToward(ownGoalX + dir * 1.5, c.CENTER.z, 4.0, Time.deltaTime)
  end
end

return Keeper
