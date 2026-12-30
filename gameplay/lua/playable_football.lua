-- playable_football.lua — 使用官方 Rigidbody 碰撞；玩家碰球时施加冲量。
local UnityEngine = CS.UnityEngine
local Time = UnityEngine.Time
local rb = nil
local cooldown = 0.0
local groundY = 0.0
local Ball = {}

function Start()
  _G.WorldCup = _G.WorldCup or {}
  _G.WorldCup.ball = Ball
  _G.WorldCup.ballObject = self.gameObject
  groundY = self.transform.position.y
  rb = self.gameObject:GetComponent(typeof(UnityEngine.Rigidbody))
  if rb == nil then
    UnityEngine.Debug.LogError("PLAYABLE_BALL missing Rigidbody")
  else
    rb.useGravity = true
    rb.isKinematic = false
  end
end

function Ball.Kick(dirX, dirZ, force)
  if rb == nil then return end
  local dir = UnityEngine.Vector3(dirX, 0.35, dirZ).normalized
  rb.AddForce(dir * force, UnityEngine.ForceMode.Impulse)
end

function Ball.ResetTo(x, y, z)
  if rb then
    rb.velocity = UnityEngine.Vector3.zero
    rb.angularVelocity = UnityEngine.Vector3.zero
  end
  self.transform.position = UnityEngine.Vector3(x, y, z)
end

function Update()
  cooldown = math.max(0, cooldown - Time.deltaTime)
  if rb then
    local p = self.transform.position
    if p.y < groundY then
      local v = rb.velocity
      rb.velocity = UnityEngine.Vector3(v.x, math.max(0, v.y), v.z)
      self.transform.position = UnityEngine.Vector3(p.x, groundY, p.z)
    end
  end
end

function OnActorTriggerEnter(actor)
  if actor == nil or not actor.isLocal or rb == nil or cooldown > 0 then return end
  local p = self.transform.position
  local a = actor.transform.position
  local dx, dz = p.x - a.x, p.z - a.z
  if dx * dx + dz * dz < 0.0001 then dx, dz = 1, 0 end
  cooldown = 0.35
  Ball.Kick(dx, dz, 5.0)
  UnityEngine.Debug.Log("PLAYABLE_BALL kick")
end

return Ball
