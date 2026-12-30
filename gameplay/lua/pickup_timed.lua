-- pickup_timed.lua — 限时加速鞋(替换 pi-auto-pickup.lua)
-- 与原版的差异:加速 8 秒到点自动还原;道具 15 秒后重生;
-- 效果互斥不叠加;原速缓存幂等(沿用原版哨兵思路)。
local UnityEngine = CS.UnityEngine
local Time = CS.UnityEngine.Time

local SPEED_BONUS = 2.0
local EFFECT_SECONDS = 8.0
local RESPAWN_SECONDS = 15.0

local savedSpeed = nil
local affectedActor = nil
local effectLeft = 0.0
local respawnLeft = 0.0
local available = true

local renderers = {}
local colliders = {}

local function cacheComponents()
  local r = self.gameObject:GetComponentsInChildren(typeof(UnityEngine.Renderer), true)
  if r then for i = 0, r.Length - 1 do renderers[#renderers + 1] = r[i] end end
  local c = self.gameObject:GetComponentsInChildren(typeof(UnityEngine.Collider), true)
  if c then for i = 0, c.Length - 1 do colliders[#colliders + 1] = c[i] end end
end

local function setVisible(v)
  for _, r in ipairs(renderers) do if r then r.enabled = v end end
  for _, c in ipairs(colliders) do if c then c.enabled = v end end
end

local function restoreSpeed()
  if savedSpeed ~= nil and affectedActor ~= nil then
    affectedActor.speed = savedSpeed
  end
  savedSpeed, affectedActor, effectLeft = nil, nil, 0.0
end

function Start()
  cacheComponents()
end

function Update()
  local dt = Time.deltaTime
  if effectLeft > 0 then
    effectLeft = effectLeft - dt
    if effectLeft <= 0 then restoreSpeed() end
  end
  if not available then
    respawnLeft = respawnLeft - dt
    if respawnLeft <= 0 then
      available = true
      setVisible(true)
    end
  end
end

function OnActorTriggerEnter(actor)
  if not available or actor == nil or not actor.isLocal then return end
  if savedSpeed ~= nil then return end  -- 效果互斥
  available = false
  respawnLeft = RESPAWN_SECONDS
  setVisible(false)
  savedSpeed = actor.speed
  affectedActor = actor
  effectLeft = EFFECT_SECONDS
  actor.speed = savedSpeed + SPEED_BONUS
end

function OnDestroy()
  restoreSpeed()
end
