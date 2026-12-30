-- 疾速球鞋靠近自动拾取：本地玩家进入触发区后获得 +2 移速、道具隐藏并播放光效。
local UnityEngine = CS.UnityEngine
local Time = CS.UnityEngine.Time

local SPEED_BONUS = 2.0
local DEFAULT_SPEED = 4.0
local FX_DURATION = 0.65
local FX_INTENSITY = 5.0
local FX_RANGE = 2.0

local localActor = nil
local picked = false

local savedSpeed = nil
local affectedActor = nil

local renderers = {}
local colliders = {}
local fxObject = nil
local fxLight = nil
local fxElapsed = 0

local function cacheVisualComponents()
  renderers = {}
  colliders = {}

  local rendererArray = self.gameObject:GetComponentsInChildren(typeof(UnityEngine.Renderer), true)
  if rendererArray ~= nil then
    for i = 0, rendererArray.Length - 1 do
      local renderer = rendererArray[i]
      if renderer ~= nil then
        renderers[#renderers + 1] = renderer
      end
    end
  end

  local colliderArray = self.gameObject:GetComponentsInChildren(typeof(UnityEngine.Collider), true)
  if colliderArray ~= nil then
    for i = 0, colliderArray.Length - 1 do
      local collider = colliderArray[i]
      if collider ~= nil then
        colliders[#colliders + 1] = collider
      end
    end
  end
end

-- 施加：仅当无效果时缓存一次原速，再按 scale 缩放。
-- 幂等、不叠加、绝不把“已经改过的速度”当成原速缓存。
local function applySpeedScale(actor, scale)
  if actor == nil or not actor.isLocal then
    return
  end

  if savedSpeed == nil then
    savedSpeed = actor.speed
    affectedActor = actor
  end

  affectedActor.speed = savedSpeed * scale
end

local function applySpeedBonus(actor)
  if actor == nil or not actor.isLocal then
    return
  end

  local baseSpeed = actor.speed
  if baseSpeed == nil then
    UnityEngine.Debug.LogWarning("Speed boost shoe could not read actor.speed.")
    return
  end

  if baseSpeed <= 0.01 then
    if savedSpeed == nil then
      savedSpeed = baseSpeed
      affectedActor = actor
    end
    affectedActor.speed = savedSpeed + SPEED_BONUS
    return
  end

  applySpeedScale(actor, (baseSpeed + SPEED_BONUS) / baseSpeed)
end

-- 还原：把 speed 还回缓存原速，并清空哨兵。幂等（无效果时直接返回）。
local function restoreSpeed()
  if savedSpeed == nil then
    return
  end

  if affectedActor ~= nil then
    affectedActor.speed = savedSpeed
  end

  savedSpeed = nil
  affectedActor = nil
end

local function hidePickupVisuals()
  for i = 1, #renderers do
    local renderer = renderers[i]
    if renderer ~= nil then
      renderer.enabled = false
    end
  end

  for i = 1, #colliders do
    local collider = colliders[i]
    if collider ~= nil then
      collider.enabled = false
    end
  end
end

local function playPickupLight()
  if fxObject ~= nil then
    UnityEngine.GameObject.Destroy(fxObject)
    fxObject = nil
    fxLight = nil
  end

  fxObject = UnityEngine.GameObject("SpeedBoostPickupLight")
  if fxObject == nil then
    return
  end

  fxObject.transform.position = self.transform.position
  fxLight = fxObject:AddComponent(typeof(UnityEngine.Light))
  if fxLight ~= nil then
    fxLight.type = UnityEngine.LightType.Point
    fxLight.color = UnityEngine.Color(0.25, 0.85, 1.0, 1.0)
    fxLight.range = FX_RANGE
    fxLight.intensity = FX_INTENSITY
  end
  fxElapsed = 0
end

local function performAutoPickup(actor)
  if picked then
    return
  end
  if actor == nil or not actor.isLocal then
    return
  end

  picked = true
  applySpeedBonus(actor)
  hidePickupVisuals()
  playPickupLight()
end

function Start()
  cacheVisualComponents()
end

function Update()
  if fxObject == nil or fxLight == nil then
    return
  end

  fxElapsed = fxElapsed + Time.deltaTime
  local ratio = fxElapsed / FX_DURATION
  if ratio >= 1 then
    UnityEngine.GameObject.Destroy(fxObject)
    fxObject = nil
    fxLight = nil
    return
  end

  local fade = 1 - ratio
  fxLight.intensity = FX_INTENSITY * fade
  fxLight.range = FX_RANGE * (1 + ratio)
end

function OnActorTriggerEnter(actor)
  if actor == nil or not actor.isLocal then
    return
  end

  localActor = actor
  performAutoPickup(actor)
end

function OnActorTriggerExit(actor)
  if actor == nil or not actor.isLocal then
    return
  end

  if actor == localActor then
    localActor = nil
  end
end

-- 效果仍生效时宿主被销毁，避免玩家永久卡在改速状态。
function OnDestroy()
  restoreSpeed()
  if fxObject ~= nil then
    UnityEngine.GameObject.Destroy(fxObject)
    fxObject = nil
    fxLight = nil
  end
end