-- 阿根廷足球运动员的本地移动与弯腰动作状态
local UnityEngine = CS.UnityEngine
local Time = CS.UnityEngine.Time
local Mathf = CS.UnityEngine.Mathf
local Quaternion = CS.UnityEngine.Quaternion

local MOVE_SPEED = 1.4
local TURN_SPEED = 10.0
local DEAD_ZONE = 0.08
local BEND_DURATION = 1.35
local BEND_ANGLE = -34.0

local rootTrans = nil
local visualTrans = nil
local baseVisualRotation = nil
local inputX = 0
local inputY = 0
local bendTimer = 0
local warnedMissingVisual = false

local function clampInput(x, y)
  local len = math.sqrt(x * x + y * y)
  if len <= DEAD_ZONE then
    return 0, 0, 0
  end
  if len > 1.0 then
    x = x / len
    y = y / len
    len = 1.0
  end
  return x, y, len
end

local function updateMovement(dt)
  local x, y, len = clampInput(inputX, inputY)
  if len <= 0 then
    return
  end

  local pos = rootTrans.position
  rootTrans.position = UnityEngine.Vector3(pos.x + x * MOVE_SPEED * dt, pos.y, pos.z + y * MOVE_SPEED * dt)

  local targetYaw = Mathf.Atan2(x, y) * Mathf.Rad2Deg
  local currentEuler = rootTrans.eulerAngles
  local nextYaw = Mathf.LerpAngle(currentEuler.y, targetYaw, Mathf.Clamp01(TURN_SPEED * dt))
  rootTrans.rotation = Quaternion.Euler(0, nextYaw, 0)
end

local function resolveBendFactor(progress)
  if progress < 0.22 then
    return progress / 0.22
  end
  if progress < 0.72 then
    return 1.0
  end
  return Mathf.Clamp01(1.0 - ((progress - 0.72) / 0.28))
end

local function updateBend(dt)
  if visualTrans == nil or baseVisualRotation == nil then
    return
  end

  if bendTimer <= 0 then
    visualTrans.localRotation = baseVisualRotation
    return
  end

  bendTimer = bendTimer - dt
  local progress = Mathf.Clamp01(1.0 - (bendTimer / BEND_DURATION))
  local factor = resolveBendFactor(progress)
  visualTrans.localRotation = baseVisualRotation * Quaternion.Euler(BEND_ANGLE * factor, 0, 0)
end

function Start()
  rootTrans = self.transform
  visualTrans = rootTrans:Find("model")
  if visualTrans ~= nil then
    baseVisualRotation = visualTrans.localRotation
  elseif not warnedMissingVisual then
    warnedMissingVisual = true
    UnityEngine.Debug.LogWarning("module-argentina-soccer-player: visual node 'model' was not found; bend animation is disabled.")
  end
end

function Update()
  if rootTrans == nil then
    return
  end

  local dt = Time.deltaTime
  updateMovement(dt)
  updateBend(dt)
end

function SetMoveInput(x, y)
  inputX = tonumber(x) or 0
  inputY = tonumber(y) or 0
end

function ClearMoveInput()
  inputX = 0
  inputY = 0
end

function TriggerBend()
  bendTimer = BEND_DURATION
end

function ResetMotion()
  ClearMoveInput()
  bendTimer = 0
  if visualTrans ~= nil and baseVisualRotation ~= nil then
    visualTrans.localRotation = baseVisualRotation
  end
end