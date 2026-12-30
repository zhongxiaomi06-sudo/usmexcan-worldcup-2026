-- 阿根廷足球运动员的输入采样与靠近按钮弯腰交互
local UnityEngine = CS.UnityEngine
local DouyinInputService = CS.DouyinInputService

local moveVec = UnityEngine.Vector2.zero
local onMoveInputStart = nil
local onMoveInputPerform = nil
local onMoveInputCancel = nil
local localActor = nil
local interactionButton = nil
local motion = nil
local warnedMissingMotion = false

local function getMotion()
  if motion ~= nil then
    return motion
  end

  local scriptHost = self:GetDouyinScript("ms-footballer-motion.lua")
  if scriptHost ~= nil then
    motion = scriptHost.script
  end

  if motion == nil and not warnedMissingMotion then
    warnedMissingMotion = true
    UnityEngine.Debug.LogWarning("module-argentina-soccer-player: ms-footballer-motion.lua is not available yet.")
  end

  return motion
end

local function pushMoveInput()
  local m = getMotion()
  if m ~= nil and m.SetMoveInput ~= nil then
    m.SetMoveInput(moveVec.x, moveVec.y)
  end
end

local function clearMoveInput()
  moveVec = UnityEngine.Vector2.zero
  local m = getMotion()
  if m ~= nil and m.ClearMoveInput ~= nil then
    m.ClearMoveInput()
  end
end

local function setButtonText(text)
  if interactionButton == nil then
    return
  end

  local label = interactionButton:GetComponentInChildren(typeof(UnityEngine.UI.Text))
  if label ~= nil then
    label.text = text
  end
end

function Start()
  getMotion()

  onMoveInputStart = function(vec)
    moveVec = vec
    pushMoveInput()
  end
  onMoveInputPerform = function(vec)
    moveVec = vec
    pushMoveInput()
  end
  onMoveInputCancel = function()
    clearMoveInput()
  end

  DouyinInputService.onMoveInputStart:AddListener(onMoveInputStart)
  DouyinInputService.onMoveInputPerform:AddListener(onMoveInputPerform)
  DouyinInputService.onMoveInputCancel:AddListener(onMoveInputCancel)
end

function OnDestroy()
  clearMoveInput()

  if onMoveInputStart ~= nil then
    DouyinInputService.onMoveInputStart:RemoveListener(onMoveInputStart)
  end
  if onMoveInputPerform ~= nil then
    DouyinInputService.onMoveInputPerform:RemoveListener(onMoveInputPerform)
  end
  if onMoveInputCancel ~= nil then
    DouyinInputService.onMoveInputCancel:RemoveListener(onMoveInputCancel)
  end
end

function OnActorTriggerEnter(actor)
  if actor == nil or not actor.isLocal then
    return
  end

  localActor = actor
  self:EnableInteraction()
end

function OnActorTriggerExit(actor)
  if actor == nil or not actor.isLocal then
    return
  end

  self:DisableInteraction()
  if actor == localActor then
    localActor = nil
  end
end

function OnFocus(handType)
  interactionButton = self:AddInteractorButton()
  setButtonText("弯腰")
end

function OnInteractorButtonClick(index)
  if index ~= 1 or localActor == nil then
    return
  end

  local m = getMotion()
  if m ~= nil and m.TriggerBend ~= nil then
    m.TriggerBend()
  end
end

function OnLostFocus(handType)
  if interactionButton ~= nil then
    self:RemoveInteractorButton(interactionButton)
  end
  interactionButton = nil
end