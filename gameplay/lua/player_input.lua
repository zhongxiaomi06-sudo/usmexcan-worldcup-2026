-- player_input.lua — 本地玩家移动、传球和射门；不直接处理比分或重启。
local UnityEngine = CS.UnityEngine
local Input = UnityEngine.Input
local Time = UnityEngine.Time
local TEAM = "home"
local PLAYER_INDEX = 10
local MOVE_SPEED = 6.0
local KICK_RANGE = 1.4
local InputController = { team = TEAM, index = PLAYER_INDEX }

local function match() return _G.WorldCup and _G.WorldCup.match end
local function nearBall()
  local b = _G.WorldCup.ballObject
  if not b then return nil end
  local p, bp = self.transform.position, b.transform.position
  local dx, dz = bp.x - p.x, bp.z - p.z
  local dist = math.sqrt(dx * dx + dz * dz)
  if dist > KICK_RANGE then return nil end
  return dx / math.max(dist, 1e-4), dz / math.max(dist, 1e-4)
end

function InputController.PlaceForKickoff(half)
  local c = _G.WorldCup.config
  if not c then return end
  local h = c.KickoffPosition(TEAM, PLAYER_INDEX, half)
  local p = self.transform.position
  self.transform.position = UnityEngine.Vector3(h.x, p.y, h.z)
end
function InputController.ReturnHome(half) InputController.PlaceForKickoff(half) end
function InputController.PrepareRestart() end

function Start()
  _G.WorldCup = _G.WorldCup or {}
  if _G.WorldCup.match then
    _G.WorldCup.match.RegisterPlayer(InputController)
    InputController.registered = true
  end
end

function Update()
  local m = match()
  if not m then return end
  if not InputController.registered then m.RegisterPlayer(InputController); InputController.registered = true end
  if not m.IsPlaying() or m.IsSentOff(TEAM .. "_" .. PLAYER_INDEX) then return end
  local dx = (Input.GetKey(UnityEngine.KeyCode.D) and 1 or 0) - (Input.GetKey(UnityEngine.KeyCode.A) and 1 or 0)
  local dz = (Input.GetKey(UnityEngine.KeyCode.W) and 1 or 0) - (Input.GetKey(UnityEngine.KeyCode.S) and 1 or 0)
  local len = math.sqrt(dx * dx + dz * dz)
  if len > 0 then
    local p = self.transform.position
    self.transform.position = UnityEngine.Vector3(p.x + dx / len * MOVE_SPEED * Time.deltaTime, p.y, p.z + dz / len * MOVE_SPEED * Time.deltaTime)
  end
  local ball = _G.WorldCup.ball
  if not ball then return end
  local bx, bz = nearBall()
  if bx and Input.GetKeyDown(UnityEngine.KeyCode.Space) then
    ball.SetLastTouch(TEAM)
    ball.Kick3(bx, 0.35, bz, 20.0)
  elseif bx and Input.GetKeyDown(UnityEngine.KeyCode.LeftShift) then
    ball.SetLastTouch(TEAM)
    ball.Kick(bx, bz, 8.0)
  end
end

return InputController
