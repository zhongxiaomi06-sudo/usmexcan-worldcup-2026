local UnityEngine = CS.UnityEngine
local homeX, homeZ = 0.0, 0.0
local targetX, targetZ = 0.0, 0.0
local direction = 1
local speed = 1.15
local clock = 0.0
local steward = false
local ugcAnimator = nil
local unityAnimator = nil
local currentAnimation = nil
local nextAnimationAttempt = 0.0
local nextDiagnostic = 0.0

local function playAnimation(name)
  if currentAnimation == name or clock < nextAnimationAttempt then return currentAnimation == name end
  nextAnimationAttempt = clock + 0.25
  local ok, played = pcall(function()
    if ugcAnimator == nil and unityAnimator == nil then
      local typeOk, ugcType = pcall(function() return typeof(CS.ModularAnim.Runtime.UGCAnimator) end)
      if typeOk and ugcType ~= nil then ugcAnimator = self.gameObject:GetComponent(ugcType) end
      if ugcAnimator == nil then unityAnimator = self.gameObject:GetComponent(typeof(UnityEngine.Animator)) end
    end
    if ugcAnimator ~= nil then
      if not ugcAnimator.enabled or ugcAnimator.Controller == nil then return false end
      return ugcAnimator:Play(name)
    end
    if unityAnimator == nil or not unityAnimator.enabled or unityAnimator.runtimeAnimatorController == nil then return false end
    local stateHash = UnityEngine.Animator.StringToHash(name)
    if not unityAnimator:HasState(0, stateHash) then return false end
    unityAnimator:Play(name, 0, 0.0)
    return true
  end)
  if ok and played then
    currentAnimation = name
    if _G.FreshCup then
      _G.FreshCup.animationStates = _G.FreshCup.animationStates or {}
      _G.FreshCup.animationStates[self.gameObject.name] = name
    end
    return true
  end
  return false
end

function Start()
  local position = self.transform.position
  homeX, homeZ = position.x, position.z
  targetX, targetZ = homeX + 4.0, homeZ + 3.0
  steward = self.gameObject.name:find("steward", 1, true) ~= nil
  _G.FreshCup = _G.FreshCup or {}
  _G.FreshCup.npcStates = _G.FreshCup.npcStates or {}
  if steward then
    self.transform.rotation = UnityEngine.Quaternion.Euler(0, 90, 0)
    playAnimation("Idle")
  end
end

function Update()
  local dt = math.min(UnityEngine.Time.deltaTime, 0.05)
  clock = clock + dt
  if steward then
    playAnimation("Idle")
  else
    local position = self.transform.position
    local dx, dz = targetX - position.x, targetZ - position.z
    local distance = math.sqrt(dx * dx + dz * dz)
    if distance < 0.2 then
      direction = -direction
      targetX = homeX + direction * 4.0
      targetZ = homeZ + direction * 3.0
      dx, dz = targetX - position.x, targetZ - position.z
      distance = math.sqrt(dx * dx + dz * dz)
    end
    if distance > 0.001 then
      local step = math.min(speed * dt, distance)
      self.transform.position = UnityEngine.Vector3(position.x + dx / distance * step, position.y, position.z + dz / distance * step)
      self.transform.rotation = UnityEngine.Quaternion.Euler(0, math.deg(math.atan(dx, dz)), 0)
      playAnimation("Run")
    end
  end
  if clock >= nextDiagnostic then
    nextDiagnostic = clock + 0.5
    local p = self.transform.position
    _G.FreshCup.npcStates[self.gameObject.name] = {
      x = p.x, z = p.z, role = steward and "steward" or "fan",
      animation = currentAnimation,
      clock = clock, targetX = targetX, targetZ = targetZ,
      direction = direction,
    }
  end
end

return {}
