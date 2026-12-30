-- football_module.lua — 三维球运动；越线后只上报事件，不直接计分或选择重启。
local UnityEngine = CS.UnityEngine
local Time = UnityEngine.Time

local vel = { x = 0.0, y = 0.0, z = 0.0 }
local groundY = 0.0
local oldCenter = nil
local lastTouch = nil
local Ball = {}

local function config() return _G.WorldCup and _G.WorldCup.config end
local function match() return _G.WorldCup and _G.WorldCup.match end

local function centerPosition()
  local p = self.transform.position
  local c = config()
  return { x = p.x, y = p.y + (c and c.BALL_RADIUS or 0.25), z = p.z }
end

function Ball.Speed()
  return math.sqrt(vel.x * vel.x + vel.y * vel.y + vel.z * vel.z)
end

function Ball.Kick(dirX, dirZ, force)
  Ball.Kick3(dirX, 0, dirZ, force)
end

function Ball.Kick3(dirX, dirY, dirZ, force)
  local len = math.sqrt(dirX * dirX + dirY * dirY + dirZ * dirZ)
  if len < 1e-6 then return end
  vel.x, vel.y, vel.z = dirX / len * force, dirY / len * force, dirZ / len * force
end

function Ball.Trap()
  vel.x, vel.y, vel.z = 0.0, 0.0, 0.0
end

function Ball.PlaceAt(x, z)
  groundY = self.transform.position.y
  self.transform.position = UnityEngine.Vector3(x, groundY, z)
  Ball.Trap()
  lastTouch = nil
  oldCenter = centerPosition()
end

function Ball.SetLastTouch(team)
  local m, c = match(), config()
  if not m or not c then return end
  lastTouch = { team = team, attackDir = c.AttackDir(team, m.half) }
end

function Start()
  _G.WorldCup = _G.WorldCup or {}
  _G.WorldCup.ball = Ball
  _G.WorldCup.ballObject = self.gameObject
  groundY = self.transform.position.y
  oldCenter = centerPosition()
end

function Update()
  local c, m = config(), match()
  if not c or not m or not m.IsPlaying() then return end
  local restart = _G.WorldCup.restart
  if not restart then return end
  local dt = Time.deltaTime

  vel.y = vel.y - 9.81 * dt
  local groundFriction = math.max(0, 1 - 2.0 * dt)
  vel.x, vel.z = vel.x * groundFriction, vel.z * groundFriction

  local old = centerPosition()
  local next = { x = old.x + vel.x * dt, y = old.y + vel.y * dt, z = old.z + vel.z * dt }
  local nextGround = next.y - c.BALL_RADIUS
  if nextGround <= groundY then
    nextGround = groundY
    next.y = groundY + c.BALL_RADIUS
    if vel.y < -1.0 then vel.y = -vel.y * 0.45 else vel.y = 0.0 end
  end

  local event = restart.ClassifyCrossing(old, next, lastTouch, c, groundY)
  if event then
    Ball.Trap()
    m.SubmitEvent("ball_out", event)
    oldCenter = old
    return
  end

  self.transform.position = UnityEngine.Vector3(next.x, nextGround, next.z)
  oldCenter = next
end

function OnActorTriggerEnter(actor)
  local m = match()
  if not m or not m.IsPlaying() or actor == nil or not actor.isLocal then return end
  if Ball.Speed() > 1.0 then return end
  local dirX, dirZ = 1.0, 0.0
  local ok, apos = pcall(function() return actor.transform.position end)
  if ok and apos then
    local p = self.transform.position
    local dx, dz = p.x - apos.x, p.z - apos.z
    if dx * dx + dz * dz > 1e-4 then dirX, dirZ = dx, dz end
  end
  Ball.SetLastTouch("home")
  Ball.Kick(dirX, dirZ, 6.0)
end

return Ball
