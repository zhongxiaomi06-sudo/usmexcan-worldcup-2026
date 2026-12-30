#!/usr/bin/env python3
"""Install and bind the full Mexico World Cup 2026 Lua suite:
1. mexico_zaizai_actions.lua (ZAIZAI 8-action scene-adapted controller on AvatarAnimProxy)
2. fresh_ball.lua (11v11 Match / Penalty / Training + smooth MoveContinuously/Teleport + ZAIZAI pitch triggers)
3. worldcup_camera.lua (Broadcast stadium camera + automatic 3rd-person Fiesta exploration camera)
4. worldcup_kingdom.lua (14 Mexican Cultural Zones + 5 Authentic Shops + 14 Sun Medallions + 6-stop Shuttle)
5. worldcup_npc.lua (16 Named Mexican & World Cup NPCs with strict branching dialogue, quests & match reactions)
6. worldcup_hud.lua (Dual-orientation HUD + Action Bar buttons + Interactive NPC Dialogue Panel)
"""
from __future__ import annotations

import json
from pathlib import Path
import uuid

import mexico_cli as mc


ZAIZAI_ACTIONS_LUA = """---@displayName 仔仔墨西哥场景动作控制器
-- 驱动主角仔仔在球场、NPC对话、玛利亚奇舞台与四大打卡圣坛的场景自适应动作。
---@start
---@var EnableAutoStageDance:boolean=true
---@name 舞台自动共舞
---@end

local UE = CS.UnityEngine
local Time = UE.Time

local Zaizai = {
  currentAction = 0,
  actionName = "Idle",
  actionUntil = 0.0,
  looping = false,
  talking = false,
  actionCount = 0,
  stampedLandmarks = {},
  stampedCount = 0,
}

local ACTION_NAMES = {
  [0] = "Idle",
  [1] = "MexKick",
  [2] = "MexCheer",
  [3] = "MexSigh",
  [4] = "MexWave",
  [5] = "MexTalk",
  [6] = "MexDance",
  [7] = "MexPhoto",
}

local PHOTO_SPOTS = {
  { id = "trophy-east", name = "大力神杯荣耀圣坛", x = 216.0, z = 128.0, r = 7.5 },
  { id = "mirador-nw", name = "阿兹特克日历石观景台", x = 32.0, z = 32.0, r = 8.0 },
  { id = "pyramid-sol", name = "特奥蒂瓦坎太阳金字塔", x = 128.0, z = 32.0, r = 16.0 },
  { id = "sunstone-arch", name = "阿兹特克太阳石凯旋门", x = 50.5, z = 128.0, r = 8.5 },
}

local MARIACHI_STAGE = { x = 30.0, z = 128.0, enterR = 4.6, exitR = 5.4 }

local clock = 0.0
local lastAppliedCode = -1
local inStageZone = false
local stageCancelledByMove = false
local lastPos = nil
local mexActionHash = UE.Animator.StringToHash("MexAction")

local function alive(obj)
  return obj ~= nil and not obj:Equals(nil)
end

local function getLocalActor()
  local ok, actor = pcall(function() return CS.DouyinActorService.GetLocalActor() end)
  if ok and actor ~= nil then return actor end
  local ok2, actors = pcall(function() return CS.DouyinActorService.GetActors() end)
  if ok2 and actors ~= nil and actors.Length > 0 then return actors[0] end
  return nil
end

local function writeMexAction(actor, code)
  if actor == nil then return false, "no-actor" end
  local okHips, hips = pcall(function() return actor:GetBoneTransform(UE.HumanBodyBones.Hips) end)
  if not okHips or not alive(hips) then return false, "no-hips" end

  -- 1. Prefer enabled ModularAnim.Runtime.UGCAnimator on Avatar
  local ugcOk, wroteUgc = pcall(function()
    local ugcType = typeof(CS.ModularAnim.Runtime.UGCAnimator)
    local ugc = hips:GetComponentInParent(ugcType)
    if alive(ugc) and ugc.enabled then
      local sOk = pcall(function() ugc:SetInteger("MexAction", code) end)
      if not sOk then ugc:SetInteger(mexActionHash, code) end
      return true
    end
    return false
  end)
  if ugcOk and wroteUgc then
    lastAppliedCode = code
    return true, "ugc"
  end

  -- 2. Fallback to native UnityEngine.Animator
  local natOk, wroteNat = pcall(function()
    local anim = hips:GetComponentInParent(typeof(UE.Animator))
    if alive(anim) and anim.enabled then
      anim:SetInteger(mexActionHash, code)
      return true
    end
    return false
  end)
  if natOk and wroteNat then
    lastAppliedCode = code
    return true, "native"
  end
  return false, "driver-not-ready"
end

local function setAction(code, duration, isLoop)
  Zaizai.currentAction = code
  Zaizai.actionName = ACTION_NAMES[code] or "Idle"
  Zaizai.looping = isLoop == true
  Zaizai.actionUntil = isLoop and (clock + 3600.0) or (clock + (duration or 1.8))
  if code > 0 then
    Zaizai.actionCount = Zaizai.actionCount + 1
  end
  local actor = getLocalActor()
  local ok, driver = writeMexAction(actor, code)
  UE.Debug.Log("MEXICO_ZAIZAI_ACTION " .. Zaizai.actionName .. " code=" .. tostring(code) .. " driver=" .. tostring(driver))
  return ok
end

function Zaizai.ClearAction()
  if Zaizai.currentAction ~= 0 or lastAppliedCode ~= 0 then
    Zaizai.currentAction = 0
    Zaizai.actionName = "Idle"
    Zaizai.looping = false
    Zaizai.actionUntil = 0.0
    writeMexAction(getLocalActor(), 0)
  end
end

function Zaizai.TriggerKick()
  return setAction(1, 0.62, false)
end

function Zaizai.TriggerCheer(duration)
  return setAction(2, duration or 2.4, false)
end

function Zaizai.TriggerSigh(duration)
  return setAction(3, duration or 1.7, false)
end

function Zaizai.TriggerWave(duration)
  if Zaizai.talking or Zaizai.currentAction == 5 then return false end
  return setAction(4, duration or 1.5, false)
end

function Zaizai.SetTalking(active)
  Zaizai.talking = active == true
  if Zaizai.talking then
    return setAction(5, 300.0, true)
  elseif Zaizai.currentAction == 5 then
    Zaizai.ClearAction()
  end
  return true
end

function Zaizai.ToggleDance(forceOn)
  if forceOn == false or (forceOn == nil and Zaizai.currentAction == 6) then
    Zaizai.ClearAction()
    return false
  end
  return setAction(6, 300.0, true)
end

function Zaizai.TriggerPhoto()
  local actor = getLocalActor()
  setAction(7, 2.1, false)
  local cup = _G.FreshCup
  if actor ~= nil and cup ~= nil and cup.kingdom ~= nil then
    local p = actor.position
    for _, spot in ipairs(PHOTO_SPOTS) do
      local d = math.sqrt((p.x - spot.x) ^ 2 + (p.z - spot.z) ^ 2)
      if d <= spot.r and not Zaizai.stampedLandmarks[spot.id] then
        Zaizai.stampedLandmarks[spot.id] = true
        Zaizai.stampedCount = Zaizai.stampedCount + 1
        cup.kingdom.coins = cup.kingdom.coins + 12
        cup.kingdom.xp = cup.kingdom.xp + 15
        if cup.kingdom.Notify then
          cup.kingdom.Notify("打卡成功【" .. spot.name .. "】(" .. Zaizai.stampedCount .. "/4)：金币 +12！", 5.0)
        end
        UE.Debug.Log("MEXICO_PHOTO_STAMP " .. spot.id .. " count=" .. Zaizai.stampedCount)
        return true
      end
    end
    if cup.kingdom.Notify then
      cup.kingdom.Notify("仔仔摆出世界杯纪念自拍姿势！前往金杯/金字塔/凯旋门可集章领奖", 3.5)
    end
  end
  return true
end

local function isPlayerMovingInput()
  return UE.Input.GetKey(UE.KeyCode.W)
    or UE.Input.GetKey(UE.KeyCode.A)
    or UE.Input.GetKey(UE.KeyCode.S)
    or UE.Input.GetKey(UE.KeyCode.D)
    or UE.Input.GetKey(UE.KeyCode.Space)
end

local function sampleDiagnostics(actor)
  local cup = _G.FreshCup
  if not cup or not actor then return end
  local hipPos, headPos, rightHandPos = nil, nil, nil
  pcall(function()
    local h = actor:GetBoneTransform(UE.HumanBodyBones.Hips)
    local hd = actor:GetBoneTransform(UE.HumanBodyBones.Head)
    local rh = actor:GetBoneTransform(UE.HumanBodyBones.RightHand)
    if alive(h) then hipPos = { x = h.position.x, y = h.position.y, z = h.position.z } end
    if alive(hd) then headPos = { x = hd.position.x, y = hd.position.y, z = hd.position.z } end
    if alive(rh) then rightHandPos = { x = rh.position.x, y = rh.position.y, z = rh.position.z } end
  end)
  cup.zaizaiDiagnostics = {
    actionCode = Zaizai.currentAction,
    actionName = Zaizai.actionName,
    lastAppliedCode = lastAppliedCode,
    actionCount = Zaizai.actionCount,
    stampedCount = Zaizai.stampedCount,
    actorPos = { x = actor.position.x, y = actor.position.y, z = actor.position.z },
    hipPos = hipPos,
    headPos = headPos,
    rightHandPos = rightHandPos,
    clock = clock,
  }
end

function Start()
  _G.FreshCup = _G.FreshCup or {}
  _G.FreshCup.zaizai = Zaizai
  UE.Debug.Log("MEXICO_ZAIZAI_READY")
end

function Update()
  local dt = math.min(Time.deltaTime, 0.05)
  clock = clock + dt
  local actor = getLocalActor()
  if not actor then return end

  if UE.Input.GetKeyDown(UE.KeyCode.G) then Zaizai.TriggerCheer(2.4) end
  if UE.Input.GetKeyDown(UE.KeyCode.V) then Zaizai.ToggleDance() end
  if UE.Input.GetKeyDown(UE.KeyCode.P) then Zaizai.TriggerPhoto() end

  local pos = actor.position
  local movedDist = 0.0
  if lastPos ~= nil then
    movedDist = math.sqrt((pos.x - lastPos.x) ^ 2 + (pos.z - lastPos.z) ^ 2)
  end
  lastPos = pos

  local movingNow = isPlayerMovingInput() or (movedDist > dt * 0.65)

  -- Mariachi Kiosk Stage automatic fiesta dance when standing on stage deck!
  if EnableAutoStageDance then
    local dStage = math.sqrt((pos.x - MARIACHI_STAGE.x) ^ 2 + (pos.z - MARIACHI_STAGE.z) ^ 2)
    if dStage <= MARIACHI_STAGE.enterR then
      if not inStageZone then
        inStageZone = true
        stageCancelledByMove = false
      end
      if not movingNow and not stageCancelledByMove and Zaizai.currentAction == 0 then
        Zaizai.ToggleDance(true)
        if _G.FreshCup and _G.FreshCup.kingdom and _G.FreshCup.kingdom.Notify then
          _G.FreshCup.kingdom.Notify("登上玛利亚奇八角音乐舞台！仔仔随节拍狂欢共舞（移动即退）", 4.0)
        end
      end
    elseif dStage >= MARIACHI_STAGE.exitR and inStageZone then
      inStageZone = false
      stageCancelledByMove = false
      if Zaizai.currentAction == 6 then Zaizai.ClearAction() end
    end
  end

  -- Interrupt stationary actions (2..7) immediately when player moves or jumps
  if Zaizai.currentAction >= 2 and movingNow then
    if inStageZone and Zaizai.currentAction == 6 then stageCancelledByMove = true end
    if _G.FreshCup and _G.FreshCup.npcDialog and _G.FreshCup.npcDialog.isOpen and movedDist > dt * 1.2 then
      _G.FreshCup.npcDialog.Close()
    end
    Zaizai.ClearAction()
  elseif Zaizai.currentAction > 0 and not Zaizai.looping and clock >= Zaizai.actionUntil then
    Zaizai.ClearAction()
  elseif lastAppliedCode ~= Zaizai.currentAction then
    writeMexAction(actor, Zaizai.currentAction)
  end

  sampleDiagnostics(actor)
end

function OnDestroy()
  Zaizai.ClearAction()
end

return Zaizai
"""


FRESH_BALL_LUA = """---@id 8ccc9822-cfed-450f-92b5-4188022407e7
---@referenceName fresh_ball.lua
---@displayName 世界杯足球比赛核心控制
---@start
---@var MatchDurationSeconds:number=90
---@name 单场时长秒数
---@end

local UnityEngine = CS.UnityEngine
local Time = UnityEngine.Time
local CENTER = { x = 128.0, z = 128.0 }
local MODES = { "match", "penalty", "training" }
local Ball = { home = 0, away = 0, timeLeft = 90.0, phase = "kickoff", mode = "match", round = 1, award = 0, totalGoalsScored = 0 }
local body = nil
local groundY = 0.0
local kickDelay = 0.0
local resetDelay = 0.0
local lastHud = ""
local continuousMoving = false
local playerPlacementPending = true

local function getLocalActor()
  local ok, actor = pcall(function() return CS.DouyinActorService.GetLocalActor() end)
  return ok and actor or nil
end

local function teleportActor(actor, x, y, z, yawDeg)
  if not actor then return end
  pcall(function() actor:StopMove() end)
  continuousMoving = false
  local pos = UnityEngine.Vector3(x, y, z)
  local rot = UnityEngine.Quaternion.Euler(0, yawDeg or 90, 0)
  local ok = pcall(function() actor:Teleport(pos, rot) end)
  if not ok then
    local ok2 = pcall(function() actor:Teleport(pos) end)
    if not ok2 then
      actor.position = pos
    end
    pcall(function() actor.rotation = rot end)
  end
end

local function triggerZaizai(fnName, arg)
  local cup = _G.FreshCup
  if cup and cup.zaizai and type(cup.zaizai[fnName]) == "function" then
    pcall(cup.zaizai[fnName], arg)
  end
end

local function sound(name)
  local cup = _G.FreshCup
  if cup and cup.audio then cup.audio.Play(name) end
end

local function updateHud3D()
  local signature = table.concat({Ball.mode, Ball.phase, Ball.home, Ball.away, Ball.round,
    math.floor(Ball.timeLeft), Ball.award}, ":")
  if signature == lastHud then return end
  lastHud = signature
  local root = self.gameObject.transform.parent:Find("worldcup-hud")
  if not root then return end
  local minutes = math.floor(Ball.timeLeft / 60)
  local seconds = math.floor(Ball.timeLeft % 60)
  local values = {
    ["home-tens"] = math.floor(Ball.home / 10) % 10,
    ["home-ones"] = Ball.home % 10,
    ["away-tens"] = math.floor(Ball.away / 10) % 10,
    ["away-ones"] = Ball.away % 10,
    ["min-tens"] = math.floor(minutes / 10),
    ["min-ones"] = minutes % 10,
    ["sec-tens"] = math.floor(seconds / 10),
    ["sec-ones"] = seconds % 10,
  }
  for prefix, selected in pairs(values) do
    for value = 0, 9 do
      local node = root:Find("hud-" .. prefix .. "-" .. value)
      if node then node:SetActive(value == selected) end
    end
  end
  for _, label in ipairs({"match", "training", "finish"}) do
    local node = root:Find("hud-label-" .. label)
    if node then node:SetActive(label == Ball.mode or label == "finish" and Ball.phase == "finished") end
  end
  for round = 1, 5 do
    local node = root:Find("hud-round-" .. round)
    if node then node:SetActive(Ball.mode == "penalty" and Ball.phase ~= "finished" and Ball.round == round) end
  end
end

local function stopBody()
  if body then
    body.velocity = UnityEngine.Vector3.zero
    body.angularVelocity = UnityEngine.Vector3.zero
  end
end

local function resetPlayers()
  local cup = _G.FreshCup
  if cup and cup.resetters then
    for _, reset in pairs(cup.resetters) do pcall(reset) end
  end
  local actor = getLocalActor()
  if actor then
    if Ball.mode == "kingdom" then
      teleportActor(actor, 48.0, groundY + 0.35, 128.0, 270)
    elseif Ball.mode == "penalty" then
      teleportActor(actor, 138.0, groundY + 0.35, 128.0, 90)
    else
      teleportActor(actor, 125.5, groundY + 0.35, 128.0, 90)
    end
    playerPlacementPending = false
  else
    playerPlacementPending = true
  end
end

function Ball.ResetTo(x, y, z)
  stopBody()
  self.transform.position = UnityEngine.Vector3(x, y, z)
end

function Ball.ResetPosition()
  playerPlacementPending = true
  if Ball.mode == "penalty" then
    Ball.ResetTo(139.5, groundY, 128.0)
  else
    Ball.ResetTo(CENTER.x, groundY, CENTER.z)
  end
  resetPlayers()
end

function Ball.Restart()
  Ball.home = 0
  Ball.away = 0
  Ball.round = 1
  Ball.award = 0
  local matchDur = (type(MatchDurationSeconds) == "number" and MatchDurationSeconds > 10) and MatchDurationSeconds or 90.0
  Ball.timeLeft = Ball.mode == "match" and matchDur or Ball.mode == "penalty" and 60.0 or 45.0
  Ball.phase = "playing"
  resetDelay = 0.0
  if _G.FreshCup then
    _G.FreshCup.pendingPass = nil
    _G.FreshCup.lastTouch = nil
    _G.FreshCup.possession = nil
  end
  Ball.ResetPosition()
  sound("whistle")
  updateHud3D()
  UnityEngine.Debug.Log("WORLDCUP_RESTART " .. Ball.mode)
end

function Ball.SetMode(targetMode)
  Ball.mode = targetMode
  if _G.FreshCup and _G.FreshCup.camera and _G.FreshCup.camera.SyncForMode then
    _G.FreshCup.camera.SyncForMode(targetMode)
  end
  Ball.Restart()
  UnityEngine.Debug.Log("WORLDCUP_MODE " .. Ball.mode)
end

function Ball.CycleMode()
  local index = 1
  for i, mode in ipairs(MODES) do if mode == Ball.mode then index = i end end
  Ball.SetMode(MODES[index % #MODES + 1])
end

local function validBody()
  if body == nil or body:IsNull() then
    body = self.gameObject:GetComponent(typeof(UnityEngine.Rigidbody))
  end
  return body ~= nil and not body:IsNull()
end

function Ball.Kick(dirX, dirZ, power, lift)
  if not validBody() or Ball.phase ~= "playing" or resetDelay > 0 then return false end
  local ok, err = pcall(function()
    local direction = UnityEngine.Vector3(dirX, lift or 0.28, dirZ).normalized
    body:WakeUp()
    body:AddForce(direction * power, UnityEngine.ForceMode.Impulse)
    body.angularVelocity = UnityEngine.Vector3(0, dirZ * power * 0.35, 0)
  end)
  if not ok then return false, "physics: " .. tostring(err) end
  pcall(function() sound("kick") end)
  return true
end

function Ball.Save()
  if Ball.mode ~= "penalty" or resetDelay > 0 then return end
  sound("save")
  triggerZaizai("TriggerSigh", 1.5)
  Ball.round = Ball.round + 1
  resetDelay = 1.2
  stopBody()
  if Ball.round > 5 then Ball.phase = "finished" end
  UnityEngine.Debug.Log("WORLDCUP_SAVE round=" .. Ball.round)
end

local function rewardHomeGoal()
  Ball.totalGoalsScored = Ball.totalGoalsScored + 1
  triggerZaizai("TriggerCheer", 2.6)
  local cup = _G.FreshCup
  if cup and cup.kingdom then
    cup.kingdom.coins = cup.kingdom.coins + 20
    cup.kingdom.xp = cup.kingdom.xp + 25
    if cup.kingdom.scorerQuestActive and not cup.kingdom.scorerQuestDone then
      cup.kingdom.scorerQuestDone = true
      cup.kingdom.coins = cup.kingdom.coins + 30
      if cup.kingdom.Notify then
        cup.kingdom.Notify("完成卡洛斯主帅【阿兹特克破门悬赏】！额外奖励 +30 金币！", 5.0)
      end
    elseif cup.kingdom.Notify then
      cup.kingdom.Notify("¡GOL DE MÉXICO! 精彩破门！奖励 +20 阿兹特克金币！", 4.0)
    end
  end
end

local function finishAttempt(scored)
  if scored then
    Ball.home = Ball.home + 1
    sound("goal")
    rewardHomeGoal()
  else
    triggerZaizai("TriggerSigh", 1.6)
  end
  Ball.round = Ball.round + 1
  resetDelay = 1.6
  stopBody()
  if Ball.round > 5 then Ball.phase = "finished" end
  UnityEngine.Debug.Log("WORLDCUP_PENALTY round=" .. Ball.round .. " scored=" .. tostring(scored))
end

local function distance2D(a, b)
  local dx, dz = a.x - b.x, a.z - b.z
  return math.sqrt(dx * dx + dz * dz)
end

function Ball.ManualKick(power, lift)
  local cup = _G.FreshCup
  local actor = getLocalActor()
  if not actor or Ball.phase ~= "playing" then return false end
  triggerZaizai("TriggerKick")
  local p, a = self.transform.position, actor.position
  local dx, dz = p.x - a.x, p.z - a.z
  if dx * dx + dz * dz > 9.0 then return false end
  local direction = actor.rotation * UnityEngine.Vector3.forward
  if dx * dx + dz * dz > 0.04 then
    local len = math.sqrt(dx * dx + dz * dz)
    direction = UnityEngine.Vector3((direction.x * 0.45 + dx / len * 0.55), 0, (direction.z * 0.45 + dz / len * 0.55)).normalized
  end
  if Ball.Kick(direction.x, direction.z, power or 10.5, lift or 0.16) then
    cup.lastTouch = "local-player"
    cup.possession = "home"
    cup.pendingPass = nil
    cup.playerInfo = cup.playerInfo or {}
    cup.players = cup.players or {}
    cup.playerInfo["local-player"] = {team = "home", role = "player"}
    cup.players["local-player"] = actor.gameObject
    UnityEngine.Debug.Log("WORLDCUP_MANUAL_KICK power=" .. tostring(power or 10.5))
    return true
  end
  return false
end

function Ball.ManualPass()
  local cup = _G.FreshCup
  local actor = getLocalActor()
  if not actor or Ball.phase ~= "playing" then return false end
  triggerZaizai("TriggerKick")
  local ballPosition = self.transform.position
  if distance2D(actor.position, ballPosition) > 3.2 then return false end
  local bestName, bestScore = nil, math.huge
  for name, object in pairs(cup.players or {}) do
    local info = cup.playerInfo[name]
    if info and info.team == "home" and name ~= "local-player" and info.role ~= "goalkeeper" then
      local target = object.transform.position
      local distance = math.sqrt((target.x - ballPosition.x) ^ 2 + (target.z - ballPosition.z) ^ 2)
      if distance < bestScore and distance < 36.0 then bestName, bestScore = name, distance end
    end
  end
  if not bestName then return Ball.ManualKick(4.2, 0.05) end
  local target = cup.players[bestName].transform.position
  local dx, dz = target.x - ballPosition.x, target.z - ballPosition.z
  local distance = math.sqrt(dx * dx + dz * dz)
  if distance < 0.01 then return false end
  local power = math.max(3.8, math.min(9.0, 3.0 + distance * 0.20))
  if Ball.Kick(dx / distance, dz / distance, power, 0.055) then
    cup.lastTouch = "local-player"
    cup.possession = "home"
    cup.playerInfo["local-player"] = {team = "home", role = "player"}
    cup.players["local-player"] = actor.gameObject
    cup.pendingPass = {from = "local-player", target = bestName, team = "home", expires = Time.time + 8.0}
    UnityEngine.Debug.Log("WORLDCUP_LOCAL_PASS target=" .. bestName)
    return true
  end
  return false
end

function Ball.ManualTackle()
  local cup = _G.FreshCup
  local actor = getLocalActor()
  if not actor or Ball.phase ~= "playing" then return false end
  if cup.nextTackleTime and Time.time < cup.nextTackleTime then return false end
  triggerZaizai("TriggerKick")
  local ballPosition = self.transform.position
  if distance2D(actor.position, ballPosition) > 3.2 then return false end
  local direction = actor.rotation * UnityEngine.Vector3.forward
  if Ball.Kick(direction.x, direction.z, 5.6, 0.06) then
    cup.lastTouch = "local-player"
    cup.possession = "home"
    cup.pendingPass = nil
    cup.nextTackleTime = Time.time + 0.9
    cup.playerInfo["local-player"] = {team = "home", role = "player"}
    cup.players["local-player"] = actor.gameObject
    UnityEngine.Debug.Log("WORLDCUP_LOCAL_TACKLE")
    return true
  end
  return false
end

-- Smooth native locomotion via MoveContinuously ONLY when broadcast camera overrides default camera;
-- in 3rd-person / fiesta exploration mode, Hamlet's native CharacterController handles WASD + Jump + Joystick directly!
local function updateBroadcastMovement()
  local cup = _G.FreshCup
  local broadcast = cup and cup.broadcastEnabled == true and Ball.mode ~= "kingdom"
  local x = (UnityEngine.Input.GetKey(UnityEngine.KeyCode.D) and 1 or 0) -
    (UnityEngine.Input.GetKey(UnityEngine.KeyCode.A) and 1 or 0)
  local z = (UnityEngine.Input.GetKey(UnityEngine.KeyCode.W) and 1 or 0) -
    (UnityEngine.Input.GetKey(UnityEngine.KeyCode.S) and 1 or 0)
  if cup then cup.localMoveInput = {x = x, z = z, broadcast = broadcast, moving = (x ~= 0 or z ~= 0)} end

  if not broadcast then
    if continuousMoving then
      local actor = getLocalActor()
      if actor then pcall(function() actor:StopMove() end) end
      continuousMoving = false
    end
    return
  end

  local actor = getLocalActor()
  if not actor then return end
  if x == 0 and z == 0 then
    if continuousMoving then
      pcall(function() actor:StopMove() end)
      continuousMoving = false
    end
    return
  end

  local dir = UnityEngine.Vector3(x, 0, z).normalized
  local ok = pcall(function() actor:MoveContinuously(dir) end)
  if ok then
    continuousMoving = true
  end
end

function Ball.TriggerSmartInteract()
  local cup = _G.FreshCup
  if cup and cup.npcDialog and cup.npcDialog.TryInteractNearest and cup.npcDialog.TryInteractNearest() then
    return
  end
  if Ball.mode == "kingdom" then
    if cup and cup.kingdom and cup.kingdom.TryInteract then
      cup.kingdom.TryInteract()
    end
  else
    Ball.ManualKick(10.5, 0.16)
  end
end

function Start()
  _G.FreshCup = _G.FreshCup or {}
  _G.FreshCup.ball = Ball
  _G.FreshCup.ballObject = self.gameObject
  groundY = self.transform.position.y
  Ball.groundY = groundY
  body = self.gameObject:GetComponent(typeof(UnityEngine.Rigidbody))
  if body == nil then
    UnityEngine.Debug.LogError("WORLDCUP_BALL missing Rigidbody")
  else
    body.useGravity = true
    body.isKinematic = false
    body.drag = 0.04
    body.angularDrag = 0.18
    body.collisionDetectionMode = UnityEngine.CollisionDetectionMode.ContinuousDynamic
  end
  Ball.phase = "playing"
  Ball.Restart()
  UnityEngine.Debug.Log("WORLDCUP_MATCH started")
end

function Update()
  local dt = math.min(Time.deltaTime, 0.05)
  kickDelay = math.max(0, kickDelay - dt)
  if playerPlacementPending then resetPlayers() end
  updateBroadcastMovement()

  if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.B) and _G.FreshCup.kingdom then
    _G.FreshCup.kingdom.Toggle()
  end
  if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.M) then Ball.CycleMode() end
  if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.R) then Ball.Restart() end
  if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.E) then Ball.TriggerSmartInteract() end
  if Ball.mode ~= "kingdom" then
    if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.Q) then Ball.ManualPass() end
    if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.F) then Ball.ManualTackle() end
  end
  if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.T) then
    if _G.FreshCup and _G.FreshCup.weather then _G.FreshCup.weather.Cycle() end
  end

  if Ball.mode == "kingdom" or Ball.phase == "finished" then
    updateHud3D()
    return
  end
  if resetDelay > 0 then
    resetDelay = math.max(0, resetDelay - dt)
    if resetDelay == 0 then Ball.ResetPosition() end
    updateHud3D()
    return
  end
  Ball.timeLeft = math.max(0, Ball.timeLeft - dt)
  if Ball.timeLeft == 0 then
    Ball.phase = "finished"
    sound("whistle")
    if Ball.home > Ball.away then triggerZaizai("TriggerCheer", 3.0) end
    updateHud3D()
    UnityEngine.Debug.Log("WORLDCUP_MATCH finished " .. Ball.mode)
    return
  end

  local p = self.transform.position
  if validBody() then
    local velocity = body.velocity
    if velocity.magnitude > 28.0 then body.velocity = velocity.normalized * 28.0 end
    if p.y <= groundY + 0.03 then
      local damping = math.max(0, 1.0 - dt * 0.38)
      body.velocity = UnityEngine.Vector3(velocity.x * damping, velocity.y, velocity.z * damping)
    end
    local spin = body.angularVelocity
    local magnus = UnityEngine.Vector3(
      (spin.y * velocity.z - spin.z * velocity.y) * 0.002,
      (spin.z * velocity.x - spin.x * velocity.z) * 0.002,
      (spin.x * velocity.y - spin.y * velocity.x) * 0.002)
    if magnus.magnitude > 0.001 then body:AddForce(magnus) end
    if p.y < groundY then
      velocity = body.velocity
      body.velocity = UnityEngine.Vector3(velocity.x, math.max(0, velocity.y), velocity.z)
      self.transform.position = UnityEngine.Vector3(p.x, groundY, p.z)
      p = self.transform.position
    end
  end

  if Ball.mode == "penalty" then
    if p.x > 180.5 and math.abs(p.z - 128.0) <= 3.66 then finishAttempt(true)
    elseif p.x > 188 or p.x < 132 or math.abs(p.z - 128.0) > 16 then finishAttempt(false) end
  elseif Ball.mode == "training" then
    if p.x > 175.0 and math.abs(p.z - 128.0) <= 10.0 then
      local distance = math.abs(p.z - 128.0)
      Ball.award = distance <= 2.5 and 30 or distance <= 5.0 and 20 or 10
      Ball.home = Ball.home + Ball.award
      sound("goal")
      triggerZaizai("TriggerCheer", 2.0)
      resetDelay = 1.5
      stopBody()
      UnityEngine.Debug.Log("WORLDCUP_TRAINING award=" .. Ball.award .. " total=" .. Ball.home)
    elseif math.abs(p.x - 128.0) > 62 or math.abs(p.z - 128.0) > 43 then
      resetDelay = 1.0
      stopBody()
    end
  else
    local scorer = nil
    if p.x > 180.5 and math.abs(p.z - 128.0) <= 3.66 then scorer = "home"
    elseif p.x < 75.5 and math.abs(p.z - 128.0) <= 3.66 then scorer = "away" end
    if scorer then
      Ball[scorer] = Ball[scorer] + 1
      _G.FreshCup.goalSequence = Time.time + 3.0
      _G.FreshCup.goalTeam = scorer
      sound("goal")
      if scorer == "home" then rewardHomeGoal() else triggerZaizai("TriggerSigh", 1.8) end
      resetDelay = 1.8
      stopBody()
      UnityEngine.Debug.Log("WORLDCUP_SCORE home=" .. Ball.home .. " away=" .. Ball.away)
    elseif math.abs(p.x - 128.0) > 62 or math.abs(p.z - 128.0) > 43 then
      resetDelay = 1.0
      stopBody()
    end
  end
  updateHud3D()
end

function OnDisable()
  if continuousMoving then
    local actor = getLocalActor()
    if actor then pcall(function() actor:StopMove() end) end
    continuousMoving = false
  end
end

function OnDestroy()
  OnDisable()
end

function OnActorTriggerEnter(actor)
  if Ball.mode == "kingdom" then return end
  if actor == nil or not actor.isLocal or not validBody() then return end
  _G.FreshCup.localPlayer = actor
  if Ball.phase == "finished" then
    Ball.Restart()
    return
  end
  if kickDelay > 0 then return end
  local p = self.transform.position
  local a = actor.position
  local dx, dz = p.x - a.x, p.z - a.z
  if dx * dx + dz * dz < 0.0001 then dx, dz = 1, 0 end
  kickDelay = 0.32
  triggerZaizai("TriggerKick")
  if Ball.Kick(dx, dz, Ball.mode == "penalty" and 8.8 or 5.8) then
    _G.FreshCup.lastTouch = "local-player"
    _G.FreshCup.possession = "home"
    UnityEngine.Debug.Log("WORLDCUP_KICK local")
  end
end

return Ball
"""


WORLDCUP_CAMERA_LUA = """---@id 20fdc4be-a86f-4161-b38c-c6b031eac3e9
---@referenceName worldcup_camera.lua
---@displayName 阿兹特克球场与探索双模镜头
---@start
---@var StartInBroadcast:boolean=true
---@name 开局使用转播全景镜头
---@end

local UnityEngine = CS.UnityEngine
local Camera = UnityEngine.Camera

local CamCtrl = { mode = "broadcast" }
local broadcastEnabled = true
local broadcastCamera = nil
local defaultCamera = nil

local function setBroadcastActive(active)
  broadcastEnabled = active == true
  CamCtrl.mode = broadcastEnabled and "broadcast" or "thirdperson"
  if _G.FreshCup then
    _G.FreshCup.broadcastEnabled = broadcastEnabled
  end
  if broadcastCamera then broadcastCamera.enabled = broadcastEnabled end
  if defaultCamera then defaultCamera.enabled = not broadcastEnabled end
end

function CamCtrl.Toggle()
  setBroadcastActive(not broadcastEnabled)
  UnityEngine.Debug.Log("WORLDCUP_CAMERA_TOGGLE " .. CamCtrl.mode)
end

function CamCtrl.SyncForMode(gameMode)
  if gameMode == "kingdom" then
    -- Switch automatically to native 3rd-person camera in Mexican Fiesta Exploration so player can climb & explore freely!
    setBroadcastActive(false)
  else
    setBroadcastActive(true)
  end
end

local function applyBroadcast()
  if not broadcastCamera then return end
  local cup = _G.FreshCup
  local baseY = (cup and cup.ball and cup.ball.groundY)
    or (cup and cup.ballObject and cup.ballObject.transform.position.y)
    or self.transform.position.y
  local position, target
  if cup and cup.ball and cup.ball.mode == "kingdom" then
    local ok, actor = pcall(function() return CS.DouyinActorService.GetLocalActor() end)
    if ok and actor then
      local fwd = actor.rotation * UnityEngine.Vector3.forward
      position = actor.position - fwd * 8.5 + UnityEngine.Vector3(0.0, 5.2, 0.0)
      target = actor.position + UnityEngine.Vector3(0.0, 1.5, 0.0)
    else
      position = UnityEngine.Vector3(68.0, baseY + 11.0, 128.0)
      target = UnityEngine.Vector3(48.0, baseY + 1.8, 128.0)
    end
  else
    local ballX = cup and cup.ballObject and cup.ballObject.transform.position.x or 128.0
    ballX = math.max(88.0, math.min(168.0, ballX))
    position = UnityEngine.Vector3(ballX - 10.0, baseY + 28.5, 92.0)
    target = UnityEngine.Vector3(ballX + 4.0, baseY + 0.8, 128.0)
  end
  broadcastCamera.transform.position = position
  broadcastCamera.transform.rotation = UnityEngine.Quaternion.LookRotation(target - position, UnityEngine.Vector3.up)
  broadcastCamera.fieldOfView = 50.0
  broadcastCamera.nearClipPlane = 0.15
  broadcastCamera.farClipPlane = 650.0
end

function Start()
  _G.FreshCup = _G.FreshCup or {}
  _G.FreshCup.camera = CamCtrl
  defaultCamera = Camera.main
  local object = UnityEngine.GameObject("WorldcupBroadcastCamera")
  object.tag = "MainCamera"
  broadcastCamera = object:AddComponent(typeof(Camera))
  broadcastCamera.depth = 100.0
  setBroadcastActive(StartInBroadcast ~= false)
  applyBroadcast()
  UnityEngine.Debug.Log("WORLDCUP_CAMERA ready mode=" .. CamCtrl.mode)
end

function Update()
  if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.C) then
    CamCtrl.Toggle()
  end
end

function LateUpdate()
  if broadcastEnabled then applyBroadcast() end
end

function OnDestroy()
  if defaultCamera then defaultCamera.enabled = true end
  if broadcastCamera and broadcastCamera.gameObject then
    UnityEngine.Object.Destroy(broadcastCamera.gameObject)
  end
end

return CamCtrl
"""


WORLDCUP_KINGDOM_LUA = """---@id 90c84a9a-1dc3-4317-bb7d-3de7ab3834f5
---@referenceName worldcup_kingdom.lua
---@displayName 墨西哥2026世界杯全景街区探索系统
---@start
---@var StartingCoins:int=40
---@name 初始阿兹特克金币
---@end

local UnityEngine = CS.UnityEngine
local Kingdom = {
  coins = 40,
  xp = 0,
  crowns = 0,
  totalCrowns = 14,
  totalZones = 14,
  level = 1,
  speed = 4.5,
  stamina = 100.0,
  sprinting = false,
  speedBonus = 0.0,
  boostRemaining = 0.0,
  discoveredCount = 0,
  currentZoneName = "阿兹特克中央球场",
  scorerQuestActive = false,
  scorerQuestDone = false,
  triviaDone = false,
  message = "按 B 切换全图嘉年华探索 · 走近 NPC 按 E 对话",
  messageUntil = 0.0,
  purchaseLog = {},
  collectionLog = {},
  discoveryLog = {},
}

local clock = 0.0
local savedBaseSpeed = nil
local speedAffectedActor = nil
local medallionNodes = {}

local shops = {
  {root = "kingdom-food", name = "牧人菠萝烤肉塔可 (Tacos al Pastor)", cost = 8, bonus = 1.4, duration = 50, xp = 8, x = 40, z = 110},
  {root = "kingdom-drink", name = "洛神花冰镇米浆 (Horchata & Jamaica)", cost = 12, bonus = 2.3, duration = 65, xp = 12, x = 40, z = 128},
  {root = "kingdom-feast", name = "El Tri 绿白红冠军战袍礼盒", cost = 20, bonus = 3.2, duration = 95, xp = 18, x = 40, z = 146},
  {root = "kingdom-drink-east", name = "坎昆青柠海风特饮", cost = 10, bonus = 2.0, duration = 60, xp = 10, x = 240, z = 128},
  {root = "kingdom-food-forest", name = "梅里达可可辣味玉米卷", cost = 6, bonus = 1.2, duration = 45, xp = 8, x = 128, z = 224},
}

local zones = {
  {id = "zocalo-fiesta", name = "宪法广场玛利亚奇集市", x = 40, z = 128},
  {id = "pyramid-sol", name = "特奥蒂瓦坎太阳金字塔", x = 128, z = 32},
  {id = "maya-camp", name = "梅里达雨林球迷营地", x = 128, z = 224},
  {id = "tricolor-trophy", name = "大力神杯圣坛与青训花园", x = 216, z = 128},
  {id = "mirador-azteca", name = "阿兹特克日历石观景台", x = 32, z = 32},
  {id = "arena-lucha", name = "卢查自由摔角竞技擂台", x = 216, z = 224},
  {id = "puerta-norte", name = "蒙特雷仙人掌北山门", x = 128, z = 16},
  {id = "campo-marigold", name = "瓜达拉哈拉万寿菊花田", x = 16, z = 128},
  {id = "estacion-caribe", name = "坎昆加勒比海风驿站", x = 240, z = 128},
  {id = "arco-sur", name = "阿兹特克南迎宾国门", x = 128, z = 240},
  {id = "rancho-agave", name = "哈利斯科龙舌兰风车庄园", x = 232, z = 24},
  {id = "torre-colonial", name = "瓜纳华托殖民钟楼古塔", x = 24, z = 24},
  {id = "muelle-xochimilco", name = "霍奇米尔科彩色花船码头", x = 232, z = 232},
  {id = "aldea-oaxaca", name = "瓦哈卡彩绘神兽营地", x = 24, z = 224},
}

local SHUTTLE_STOPS = {
  stadium = { name = "阿兹特克中央球场", x = 125.5, y = 0.5, z = 128.0, yaw = 90, mode = "match" },
  zocalo = { name = "宪法广场与玛利亚奇舞台", x = 44.0, y = 0.5, z = 128.0, yaw = 270, mode = "kingdom" },
  pyramid = { name = "特奥蒂瓦坎太阳金字塔前广场", x = 128.0, y = 0.5, z = 52.0, yaw = 180, mode = "kingdom" },
  trophy = { name = "2026大力神杯打卡圣坛", x = 208.0, y = 0.5, z = 128.0, yaw = 90, mode = "kingdom" },
  lucha = { name = "卢查自由摔角竞技擂台", x = 216.0, y = 0.5, z = 214.0, yaw = 0, mode = "kingdom" },
  xochimilco = { name = "霍奇米尔科花船水岸码头", x = 226.0, y = 0.5, z = 226.0, yaw = 135, mode = "kingdom" },
}

local crowns = {
  {x = 24, z = 148}, {x = 146, z = 40}, {x = 110, z = 236},
  {x = 232, z = 144}, {x = 28, z = 44}, {x = 224, z = 232},
  {x = 136, z = 16}, {x = 16, z = 136}, {x = 240, z = 120}, {x = 120, z = 240},
  {x = 232, z = 32}, {x = 24, z = 32}, {x = 232, z = 224}, {x = 24, z = 224},
}
local discovered = {}

local function getActor()
  local ok, value = pcall(function() return CS.DouyinActorService.GetLocalActor() end)
  return ok and value or nil
end

local function distance(a, x, z)
  local dx, dz = a.x - x, a.z - z
  return math.sqrt(dx * dx + dz * dz)
end

function Kingdom.Notify(text, duration)
  Kingdom.message = text
  Kingdom.messageUntil = clock + (duration or 4.0)
end

local function applyActorSpeedScale(actor, scale)
  if actor == nil or not actor.isLocal then return end
  pcall(function()
    if savedBaseSpeed == nil then
      savedBaseSpeed = actor.speed
      if savedBaseSpeed == nil or savedBaseSpeed <= 0.1 then savedBaseSpeed = 4.5 end
      speedAffectedActor = actor
    end
    speedAffectedActor.speed = savedBaseSpeed * scale
  end)
end

local function restoreActorSpeed()
  if savedBaseSpeed == nil then return end
  pcall(function()
    if speedAffectedActor ~= nil then
      speedAffectedActor.speed = savedBaseSpeed
    end
  end)
  savedBaseSpeed = nil
  speedAffectedActor = nil
end

function Kingdom.Toggle()
  local cup = _G.FreshCup
  if not cup or not cup.ball then return end
  local target = cup.ball.mode == "kingdom" and "match" or "kingdom"
  cup.ball.SetMode(target)
  if target == "kingdom" then
    Kingdom.Notify("进入【墨西哥世界杯全景探索】！走近 NPC 按 E 对话，上舞台自动共舞", 5.0)
  else
    Kingdom.Notify("返回【阿兹特克中央球场】！按 E 射门 · Q 传球 · F 抢断", 4.0)
  end
  UnityEngine.Debug.Log("KINGDOM_MODE " .. cup.ball.mode)
end

function Kingdom.TeleportToStop(stopKey)
  local stop = SHUTTLE_STOPS[stopKey]
  local cup = _G.FreshCup
  if not stop or not cup or not cup.ball then return false end
  if cup.ball.mode ~= stop.mode then
    cup.ball.mode = stop.mode
    if cup.camera and cup.camera.SyncForMode then cup.camera.SyncForMode(stop.mode) end
    if stop.mode == "match" then
      cup.ball.Restart()
      return true
    end
  end
  local a = getActor()
  if a then
    local baseY = (cup.ball and cup.ball.groundY) or self.transform.position.y
    local pos = UnityEngine.Vector3(stop.x, baseY + 0.45, stop.z)
    local rot = UnityEngine.Quaternion.Euler(0, stop.yaw, 0)
    local ok = pcall(function() a:Teleport(pos, rot) end)
    if not ok then pcall(function() a.position = pos end) end
  end
  Kingdom.Notify("城铁专线已抵达：【" .. stop.name .. "】", 4.5)
  UnityEngine.Debug.Log("MEXICO_SHUTTLE_TELEPORT " .. stopKey)
  return true
end

function Kingdom.BuyShopByIndex(shopIdx)
  local shop = shops[shopIdx]
  if not shop then return false end
  if Kingdom.coins < shop.cost then
    Kingdom.Notify("金币不足（需 " .. shop.cost .. " 金币）：收集太阳金徽、打卡地标或进球均可获金币！", 4.5)
    return false
  end
  Kingdom.coins = Kingdom.coins - shop.cost
  Kingdom.xp = Kingdom.xp + shop.xp
  Kingdom.speedBonus = math.max(Kingdom.speedBonus, shop.bonus)
  Kingdom.boostRemaining = math.max(Kingdom.boostRemaining, shop.duration)
  Kingdom.stamina = 100.0
  Kingdom.purchaseLog[#Kingdom.purchaseLog + 1] = {
    item = shop.name, cost = shop.cost, bonus = shop.bonus,
    duration = shop.duration, time = clock,
  }
  if _G.FreshCup and _G.FreshCup.zaizai then
    _G.FreshCup.zaizai.TriggerCheer(1.8)
  end
  Kingdom.Notify("已享用【" .. shop.name .. "】！移速提升 +" .. tostring(shop.bonus) .. "，体力回满！", 5.0)
  UnityEngine.Debug.Log("KINGDOM_PURCHASE " .. shop.name .. " bonus=" .. shop.bonus)
  return true
end

function Kingdom.TryInteract()
  local playerActor = getActor()
  if not playerActor then return false end
  local player = playerActor.position
  local nearestIdx, nearestDistance = nil, math.huge
  for idx, shop in ipairs(shops) do
    local d = distance(player, shop.x, shop.z)
    if d < nearestDistance then nearestIdx, nearestDistance = idx, d end
  end
  if nearestIdx and nearestDistance <= 4.5 then
    return Kingdom.BuyShopByIndex(nearestIdx)
  end
  Kingdom.Notify("靠近墨西哥塔可铺/饮品坊按 E 购买增益，或靠近任意 NPC 按 E 交谈！", 3.5)
  return false
end

local function updateStats(dt)
  if Kingdom.boostRemaining > 0 then
    Kingdom.boostRemaining = math.max(0, Kingdom.boostRemaining - dt)
    if Kingdom.boostRemaining == 0 then Kingdom.speedBonus = 0.0 end
  end
  Kingdom.level = 1 + math.floor(Kingdom.xp / 40)
  local levelBonus = math.min(1.0, (Kingdom.level - 1) * 0.25)
  Kingdom.speed = 4.5 + levelBonus + Kingdom.speedBonus
  local sprintHeld = (UnityEngine.Input.GetKey(UnityEngine.KeyCode.LeftShift) or
    UnityEngine.Input.GetKey(UnityEngine.KeyCode.RightShift)) and Kingdom.stamina > 0
  Kingdom.sprinting = sprintHeld
  if sprintHeld then
    Kingdom.stamina = math.max(0, Kingdom.stamina - dt * 15.0)
  else
    Kingdom.stamina = math.min(100.0, Kingdom.stamina + dt * 10.0)
  end

  local a = getActor()
  if a then
    local mult = (Kingdom.speed / 4.5) * (sprintHeld and 1.28 or 1.0)
    if math.abs(mult - 1.0) > 0.03 then
      applyActorSpeedScale(a, math.min(2.1, mult))
    else
      restoreActorSpeed()
    end
  end
end

local function updateHint(player)
  if clock < Kingdom.messageUntil then return end
  if _G.FreshCup and _G.FreshCup.npcDialog and _G.FreshCup.npcDialog.nearestPrompt then
    Kingdom.message = _G.FreshCup.npcDialog.nearestPrompt
    return
  end
  for _, shop in ipairs(shops) do
    if distance(player, shop.x, shop.z) <= 4.5 then
      Kingdom.message = "按 E 购买【" .. shop.name .. "】· " .. shop.cost .. " 金币"
      return
    end
  end
  Kingdom.message = "当前区域：" .. Kingdom.currentZoneName .. " · 走近NPC按E对话 · P地标自拍 · B回球场"
end

function Start()
  if type(StartingCoins) == "number" and StartingCoins > 0 then
    Kingdom.coins = StartingCoins
  end
  _G.FreshCup = _G.FreshCup or {}
  _G.FreshCup.kingdom = Kingdom
  for index = 1, #crowns do
    crowns[index].root = "kingdom-crown-" .. index
    local obj = self.gameObject.transform.parent:Find(crowns[index].root)
    if obj then medallionNodes[index] = obj end
  end
  UnityEngine.Debug.Log("MEXICO_FIESTA_READY shops=5 medallions=14 zones=14")
end

function Update()
  local dt = math.min(UnityEngine.Time.deltaTime, 0.05)
  clock = clock + dt
  updateStats(dt)

  -- Gently spin visible Azteca Golden Sun Medallions
  for index, obj in pairs(medallionNodes) do
    if obj and not crowns[index].collected and obj.gameObject.activeSelf then
      obj.transform:Rotate(0, dt * 75.0, 0)
    end
  end

  local playerActor = getActor()
  if not playerActor then return end
  local player = playerActor.position

  for index, crown in ipairs(crowns) do
    if not crown.collected and distance(player, crown.x, crown.z) <= 2.4 then
      crown.collected = true
      Kingdom.crowns = Kingdom.crowns + 1
      Kingdom.coins = Kingdom.coins + 8
      Kingdom.xp = Kingdom.xp + 12
      Kingdom.collectionLog[#Kingdom.collectionLog + 1] = {index = index, time = clock}
      local object = medallionNodes[index] or self.gameObject.transform.parent:Find(crown.root)
      if object then object.gameObject:SetActive(false) end
      if _G.FreshCup and _G.FreshCup.zaizai then _G.FreshCup.zaizai.TriggerCheer(1.6) end
      Kingdom.Notify("拾取【阿兹特克太阳金徽 " .. Kingdom.crowns .. "/" .. Kingdom.totalCrowns .. "】！金币 +8，经验 +12", 5.0)
      UnityEngine.Debug.Log("MEXICO_SUN_MEDALLION " .. index)
    end
  end

  for _, zone in ipairs(zones) do
    local d = distance(player, zone.x, zone.z)
    if d <= 18.0 then
      Kingdom.currentZoneName = zone.name
    end
    if not discovered[zone.id] and d <= 10.0 then
      discovered[zone.id] = true
      Kingdom.discoveredCount = Kingdom.discoveredCount + 1
      Kingdom.coins = Kingdom.coins + 8
      Kingdom.xp = Kingdom.xp + 10
      Kingdom.discoveryLog[#Kingdom.discoveryLog + 1] = {zone = zone.id, time = clock}
      Kingdom.Notify("解锁墨西哥文化区【" .. zone.name .. "】(" .. Kingdom.discoveredCount .. "/14)：金币 +8！", 5.0)
      UnityEngine.Debug.Log("MEXICO_DISCOVERY " .. zone.id)
    end
  end

  if _G.FreshCup and _G.FreshCup.ball and _G.FreshCup.ball.mode == "kingdom" then
    updateHint(player)
  end
end

function OnDestroy()
  restoreActorSpeed()
end

return Kingdom
"""


WORLDCUP_NPC_LUA = """---@id 65c09f05-afad-4afd-8780-856cc63f00ce
---@referenceName worldcup_npc.lua
---@displayName 墨西哥世界杯NPC严格对话与行为系统
---@start
---@var InteractRadius:number=3.8
---@name 对话触发半径
---@end

local UnityEngine = CS.UnityEngine

-- Shared singleton Dialogue Manager across all 16 NPC instances
local function ensureDialogManager()
  _G.FreshCup = _G.FreshCup or {}
  if _G.FreshCup.npcDialog then return _G.FreshCup.npcDialog end

  local Profiles = {
    ["district-steward-01"] = {
      title = "卡洛斯主帅 · 墨西哥国家队战术教练",
      zone = "阿兹特克西南通道",
      greet = function(cup)
        local h = cup.ball and cup.ball.home or 0
        local a = cup.ball and cup.ball.away or 0
        return string.format("¡Hola 仔仔！欢迎来到阿兹特克圣殿！当前比分 %d:%d。记住：靠近足球按 E 劲射破门、按 Q 精准直塞队友、按 F 滑铲断球！准备好改写比分了吗？", h, a)
      end,
      options = {
        { label = "[1] 立即切回绿茵场，开启 11v11 世界杯正式赛！", action = "mode_match", reply = "太棒了！全队听令，围绕仔仔展开进攻，向对手球门发起冲击！" },
        { label = "[2] 开启五轮点球大战特训（Penalty Shootout）", action = "mode_penalty", reply = "点球决胜最考验大心脏！瞄准死角，果断按下 E 键抽射吧！" },
        { label = "[3] 接取【阿兹特克射手悬赏】（进1球额外奖30金币）", action = "quest_scorer", reply = "悬赏已签发！只要你在正式赛或点球中攻入一球，立即发放 30 枚阿兹特克金币！" },
      },
    },
    ["district-steward-02"] = {
      title = "埃尔南德斯 · FIFA 国际级主裁判",
      zone = "阿兹特克西北通道",
      greet = function()
        return "2026美加墨世界杯首次扩军至48支劲旅，而这座阿兹特克球场更是人类历史上唯一承办过 1970、1986、2026 三届世界杯揭幕战的传奇球场！需要调整场地条件吗？"
      end,
      options = {
        { label = "[1] 开启【精准射门靶标训练】模式", action = "mode_training", reply = "射门训练已就绪！命中球门中心区域可斩获最高 +30 分奖励！" },
        { label = "[2] 切换球场高原晴空 / 暮色 / 璀璨夜赛天气", action = "cycle_weather", reply = "球场天色与探照灯氛围已切换！夜幕下的阿兹特克最具史诗感！" },
        { label = "[3] 鸣哨重新开球，重置当前比分", action = "restart_match", reply = "哔——！比赛已重新鸣哨开球，祝双方踢出公平精彩的对决！" },
      },
    },
    ["district-steward-03"] = {
      title = "瓦莱丽亚 · 世界杯官方首席摄影师",
      zone = "东看台金杯大道",
      greet = function(cup)
        local cnt = cup.zaizai and cup.zaizai.stampedCount or 0
        return string.format("¡Qué tal! 我正在拍摄《2026阿兹特克荣耀画册》！全图共有4座传奇地标（大力神杯圣坛、太阳金字塔、太阳石凯旋门、日历石观景台），你已集章 %d/4 处！", cnt)
      end,
      options = {
        { label = "[1] 现场摆出【世界杯自拍】姿势留念！", action = "zaizai_photo", reply = "咔嚓！镜头感满分！前往东侧金杯圣坛或北侧太阳金字塔按 P 键还能收集地标印章！" },
        { label = "[2] 带我直达东侧【2026大力神杯打卡圣坛】", action = "tp_trophy", reply = "出发！纯金大力神杯就在你面前，快按下 P 键或右下角自拍按钮合影吧！" },
        { label = "[3] 欢呼喝彩，点燃全场快门瞬间", action = "zaizai_cheer", reply = "这股热情太棒了！这就是墨西哥世界杯独一无二的感染力！" },
      },
    },
    ["district-steward-04"] = {
      title = "哈维尔站长 · 阿兹特克城铁总调度",
      zone = "北侧城铁接驳总站",
      greet = function()
        return "欢迎搭乘墨西哥城 Tren Ligero 世界杯球迷专线！256×256米全景场馆四大文化区均已通车，请问您想前往哪一站探索？"
      end,
      options = {
        { label = "[1] 搭乘北线 → 直达【特奥蒂瓦坎太阳金字塔】", action = "tp_pyramid", reply = "北线列车发车！沿着28级中央古石阶即可徒步登顶俯瞰整座世界杯球场！" },
        { label = "[2] 搭乘西线 → 直达【宪法广场玛利亚奇塔可集市】", action = "tp_zocalo", reply = "西线抵达！快去尝尝牧人烤肉塔可，再登上八角铸铁舞台跳支舞吧！" },
        { label = "[3] 搭乘东南线 → 直达【卢查摔角擂台与花船区】", action = "tp_lucha", reply = "东南竞技专线已送达！摔角擂台和彩色运河码头就在前方！" },
      },
    },
    ["district-fan-01"] = {
      title = "唐·马特奥 · 百年牧人塔可老店主厨",
      zone = "宪法广场嘉年华南铺",
      greet = function(cup)
        local c = cup.kingdom and cup.kingdom.coins or 0
        return string.format("¡Bienvenido Amigo! 闻到炭火旋转烤肉架上的焦香菠萝与秘制辣椒香了吗？1986年球王夺冠后都来吃我的 Tacos al Pastor！（当前持有 %d 金币）", c)
      end,
      options = {
        { label = "[1] 购买【牧人菠萝烤肉塔可】（8金币 · 提速+1.4 & 满体力）", action = "buy_1", reply = "刚出炉的热腾腾玉米饼配烤肉与青柠汁，慢用！浑身充满奔跑劲头了吧！" },
        { label = "[2] 听主厨讲述阿兹特克球场美食秘闻", action = "lore_only", reply = "在墨西哥城海拔2240米高原踢球极耗体能，一份正宗玉米塔可配辣椒莎莎酱就是球迷的灵魂燃料！" },
        { label = "[3] 为美食欢呼点赞！", action = "zaizai_cheer", reply = "¡Gracias! 祝你在球场上连中三元！" },
      },
    },
    ["district-fan-02"] = {
      title = "卢皮塔大婶 · 洛神花与米浆鲜饮匠人",
      zone = "宪法广场嘉年华中铺",
      greet = function()
        return "高原阳光热烈，来一杯用肉桂大米慢磨的冰镇米浆（Horchata）或是红宝石般的洛神花冰茶（Agua de Jamaica）解解暑吧！"
      end,
      options = {
        { label = "[1] 购买【洛神花冰镇米浆】（12金币 · 提速+2.3 持续65秒）", action = "buy_2", reply = "清甜沁凉直达心底！你的移动速度已大幅提升，快去全场飞驰吧！" },
        { label = "[2] 打听【阿兹特克太阳金徽】藏宝线索", action = "lore_only", reply = "全图14个文化分区各悬浮着一枚旋转的鎏金太阳金徽，西侧万寿菊花田和北侧金字塔脚下都有哦！" },
        { label = "[3] 与卢皮塔大婶挥手致意", action = "zaizai_cheer", reply = "愿太阳神祝福你的每一次射门，孩子！" },
      },
    },
    ["district-fan-03"] = {
      title = "圣地亚哥 · 玛利亚奇小号首席乐手",
      zone = "玛利亚奇八角舞台旁",
      greet = function()
        return "♪ Ay, ay, ay, ay, canta y no llores! ♪ 听见小号与吉他维胡埃拉琴的合奏了吗？只要走上西侧那座铜顶八角舞台，音乐就会为你奏响！"
      end,
      options = {
        { label = "[1] 立即随玛利亚奇乐曲【狂欢共舞】（领首次互动赏金+10金币）", action = "mariachi_dance", reply = "¡Bravo! 舞步太灵动了！收下乐队送你的嘉年华赏金，移动脚步即可随时收舞！" },
        { label = "[2] 点播《Cielito Lindo》为墨西哥主队助威", action = "zaizai_cheer", reply = "全场八万球迷齐声高唱《美丽的天空》，气势如虹！" },
        { label = "[3] 了解玛利亚奇世界非遗音乐传统", action = "lore_only", reply = "玛利亚奇起源于哈利斯科州，银扣查罗礼服、宽檐帽与嘹亮小号是墨西哥待客的最高礼仪！" },
      },
    },
    ["district-fan-04"] = {
      title = "迭戈店长 · El Tri 世界杯官方旗舰店",
      zone = "宪法广场嘉年华北铺",
      greet = function()
        return "欢迎光临2026官方纪念品工坊！最新款墨西哥国家队（El Tri）羽蛇神暗纹绿白红战袍刚刚上架，穿上它你将拥有全场巅峰冲刺速度！"
      end,
      options = {
        { label = "[1] 购入【El Tri 绿白红冠军战袍】（20金币 · 极速+3.2 持续95秒）", action = "buy_3", reply = "战袍加身，绿茵封神！你已获得全图最高等级速度加成！" },
        { label = "[2] 试穿展示冠军自拍姿态", action = "zaizai_photo", reply = "帅气十足！这套配色与阿兹特克太阳石凯旋门简直绝配！" },
        { label = "[3] 查看主客队22人阵容编制说明", action = "lore_only", reply = "场上主队10名AI队友与你组成完整11人墨西哥首发，迎战11名满编世界杯客队强敌！" },
      },
    },
    ["district-fan-05"] = {
      title = "伊莎贝拉 · 特奥蒂瓦坎考古文化学者",
      zone = "太阳石凯旋门东广场",
      greet = function()
        return "你知道吗？墨西哥不仅是现代足球热土，三千年前的中美洲古文明就已经在石砌球场进行神圣橡胶球赛（Juego de Pelota）了！想挑战一道世界杯文化问答吗？"
      end,
      options = {
        { label = "[1] 回答：阿兹特克球场共举办过【三届】世界杯揭幕战！（赢15金币）", action = "trivia_correct", reply = "完全正确！1970贝利、1986马拉多纳，再到2026美加墨，三冠传奇独步全球！" },
        { label = "[2] 请学者带路前往北侧【特奥蒂瓦坎太阳金字塔】", action = "tp_pyramid", reply = "已抵达太阳金字塔正南神道！快拾级而上，感受古文明与现代世界杯的时空交汇吧！" },
        { label = "[3] 询问剪纸彩旗（Papel Picado）的寓意", action = "lore_only", reply = "头顶横跨街巷的镂空彩旗象征风神的律动与节庆喜悦，每一抹紫红与金黄都在迎接八方来客！" },
      },
    },
    ["district-fan-06"] = {
      title = "黄金神鹰 · 卢查自由摔角蒙面拳王",
      zone = "太阳石凯旋门北侧",
      greet = function()
        return "¡Arriba! 我乃阿兹特克擂台不败蒙面王“黄金神鹰”！在墨西哥，Lucha Libre 摔角与足球并称两大国民热血运动！想锤炼你的对抗爆发力吗？"
      end,
      options = {
        { label = "[1] 接受【黄金神鹰爆发力特训】（立刻补满100体力并欢呼）", action = "lucha_boost", reply = "¡Fuerza Total! 你的体能已瞬间充盈！回到球场按 F 键给对手来一次干净利落的抢断吧！" },
        { label = "[2] 前往东南【卢查自由摔角三色绳圈擂台】参观", action = "tp_lucha", reply = "欢迎来到我的主场擂台！踩着铁阶登上宝蓝擂台垫感受冠军气场吧！" },
        { label = "[3] 询问摔角面具的荣耀法则", action = "lore_only", reply = "蒙面摔角手的面具承载着神鹰、美洲虎与太阳战士的图腾，绝不轻言放弃！" },
      },
    },
    ["district-fan-07"] = {
      title = "索菲亚 · 墨西哥城国立大学铁杆球迷",
      zone = "西检票口欢呼广场",
      greet = function(cup)
        local h = cup.ball and cup.ball.home or 0
        local a = cup.ball and cup.ball.away or 0
        if h > a then return string.format("¡Sí se puede! 我们 %d:%d 领先啦！仔仔刚才在场上的跑位太帅了，继续保持胜势！", h, a)
        elseif h < a then return string.format("现在 %d:%d 暂时落后，但阿兹特克永不言败！快回球场带球反击，我们在看台为你呐喊！", h, a)
        else return string.format("双方 %d:%d 激战正酣！打破僵局的英雄一定会是你，仔仔加油！", h, a) end
      end,
      options = {
        { label = "[1] 与索菲亚一起振臂高呼 ¡México! ", action = "zaizai_cheer", reply = "¡Viva México! 听，整座球场的声浪都在回应我们！" },
        { label = "[2] 立即重返赛场为我们攻入制胜球", action = "mode_match", reply = "冲吧我们的10号核心！我会在西看台第一排为你挥旗呐喊！" },
        { label = "[3] 合影留念记录球迷狂欢时刻", action = "zaizai_photo", reply = "耶！2026世界杯最棒的球场偶遇！" },
      },
    },
    ["district-fan-08"] = {
      title = "米格尔 · 瓜达拉哈拉鼓手助威团长",
      zone = "西检票口北广场",
      greet = function()
        return "咚咚——咚咚咚！全世界体育场最著名的观众“人浪（La Ola / Mexican Wave）”，正是在1986年墨西哥世界杯由我们传遍全球的！"
      end,
      options = {
        { label = "[1] 掀起一轮阿兹特克人浪欢呼！", action = "zaizai_cheer", reply = "¡Olé——! 双手高举，这就是席卷全球的墨西哥人浪魅力！" },
        { label = "[2] 随鼓点节奏跳起街头庆典舞", action = "mariachi_dance", reply = "鼓点加密！你的节奏感简直像土生土长的哈利斯科舞者！" },
        { label = "[3] 询问瓜达拉哈拉万寿菊花田位置", action = "lore_only", reply = "沿着西侧集市继续向西走到地图边缘 (16, 128)，就能看到金灿灿的万寿菊花海啦！" },
      },
    },
    ["district-fan-09"] = {
      title = "安德烈斯 · 蒙特雷远征军旗手",
      zone = "北侧球迷走廊西",
      greet = function()
        return "我们从北境山城蒙特雷一路自驾南下！本届世界杯墨西哥共有墨西哥城、瓜达拉哈拉、蒙特雷三座主办城市联袂献礼！"
      end,
      options = {
        { label = "[1] 为三大主办城市共同欢呼！", action = "zaizai_cheer", reply = "三城同心，绿茵筑梦！北境仙人掌山门也有一枚太阳金徽等着你去摘取！" },
        { label = "[2] 传送探访北侧【太阳金字塔与北山门】", action = "tp_pyramid", reply = "一路向北！金字塔再往北走几步就是蒙特雷风情北山门！" },
        { label = "[3] 互相鼓励切磋球技", action = "lore_only", reply = "善用 Q 键把球分给边路插上的队友，撕开对手防线易如反掌！" },
      },
    },
    ["district-fan-10"] = {
      title = "卡米拉 · 瓦哈卡奇幻木雕彩绘师",
      zone = "北侧球迷走廊中",
      greet = function()
        return "你好呀旅行者！我带来了瓦哈卡传统阿莱布里赫（Alebrije）彩绘手工艺品，第一次见面的朋友都能收到我的幸运彩绘祝福币哦！"
      end,
      options = {
        { label = "[1] 收下卡米拉的【瓦哈卡幸运祝福礼】（首次 +10 金币）", action = "camila_gift", reply = "愿斑斓色彩伴随你的世界杯之旅！西南角还有我们的瓦哈卡彩绘营地欢迎你去玩！" },
        { label = "[2] 与手工艺师开心自拍留念", action = "zaizai_photo", reply = "色彩绚丽的背景拍出来太出片啦！" },
        { label = "[3] 欣赏头顶的剪纸彩旗跨街拱廊", action = "lore_only", reply = "每一张彩旗图案都是匠人手工雕琢的太阳、飞鸟与足球纹样呢！" },
      },
    },
    ["district-fan-11"] = {
      title = "卢卡斯 · 远道而来的世界客队球迷代表",
      zone = "北侧球迷走廊中东",
      greet = function(cup)
        local h = cup.ball and cup.ball.home or 0
        local a = cup.ball and cup.ball.away or 0
        return string.format("虽然我支持客队（当前客队 %d : %d 主队），但墨西哥人的热情、塔可美味和这座恢弘球场彻底征服了我！敢回球场跟我们的门将较量一番吗？", a, h)
      end,
      options = {
        { label = "[1] 欣然应战！回球场用进球说话！", action = "mode_match", reply = "哈哈，有魄力！客队11名球员已经在场上严阵以待，球场见真章！" },
        { label = "[2] 友好握手欢呼，展现世界杯体育精神", action = "zaizai_cheer", reply = "足球无国界，友谊万岁！这才是世界杯最动人的篇章！" },
        { label = "[3] 推荐卢卡斯去吃牧人菠萝烤肉塔可", action = "lore_only", reply = "我已经连吃三份啦，配冰镇米浆简直是人间美味！" },
      },
    },
    ["district-fan-12"] = {
      title = "希梅娜 · 霍奇米尔科彩色花船导览员",
      zone = "北侧球迷走廊东",
      greet = function()
        return "探索累了吗？在地图东南角的水岸码头，停泊着墨西哥世界文化遗产——霍奇米尔科鲜花彩绘平底船（Trajinera），微风拂面美不胜收！"
      end,
      options = {
        { label = "[1] 随导览员直达东南【霍奇米尔科花船水岸码头】", action = "tp_xochimilco", reply = "欢迎来到水岸花船码头！别忘了顺路拾取水岸边的阿兹特克太阳金徽哦！" },
        { label = "[2] 购买一份东境青柠特饮解渴（10金币 · 提速+2.0）", action = "buy_4", reply = "酸爽青柠配海盐冰饮已送达，步伐轻盈如风！" },
        { label = "[3] 跳支欢快舞步庆祝美好假期", action = "mariachi_dance", reply = "花船上的歌谣与你的舞步相得益彰！" },
      },
    },
  }

  local Manager = {
    isOpen = false,
    activeNpcName = nil,
    title = "",
    zone = "",
    body = "",
    options = {},
    nearestNpc = nil,
    nearestDistance = math.huge,
    nearestPrompt = nil,
    danceRewarded = false,
    camilaGifted = false,
    dialogCount = 0,
  }

  function Manager.Open(npcName)
    local prof = Profiles[npcName]
    if not prof then return false end
    local cup = _G.FreshCup
    Manager.isOpen = true
    Manager.activeNpcName = npcName
    Manager.title = prof.title
    Manager.zone = prof.zone
    Manager.body = type(prof.greet) == "function" and prof.greet(cup) or tostring(prof.greet)
    Manager.options = prof.options
    Manager.dialogCount = Manager.dialogCount + 1
    if cup.zaizai then cup.zaizai.SetTalking(true) end
    UnityEngine.Debug.Log("MEXICO_NPC_DIALOG_OPEN " .. npcName .. " title=" .. prof.title)
    return true
  end

  function Manager.Close()
    if not Manager.isOpen then return end
    Manager.isOpen = false
    Manager.activeNpcName = nil
    if _G.FreshCup and _G.FreshCup.zaizai then
      _G.FreshCup.zaizai.SetTalking(false)
    end
    UnityEngine.Debug.Log("MEXICO_NPC_DIALOG_CLOSE")
  end

  function Manager.SelectOption(optIndex)
    if not Manager.isOpen or not Manager.options then return false end
    local opt = Manager.options[optIndex]
    if not opt then return false end
    local cup = _G.FreshCup
    local act = opt.action
    Manager.body = opt.reply or Manager.body
    UnityEngine.Debug.Log("MEXICO_NPC_OPTION " .. tostring(Manager.activeNpcName) .. " opt=" .. tostring(optIndex) .. " act=" .. tostring(act))

    if act == "mode_match" and cup.ball then
      Manager.Close()
      cup.ball.SetMode("match")
    elseif act == "mode_penalty" and cup.ball then
      Manager.Close()
      cup.ball.SetMode("penalty")
    elseif act == "mode_training" and cup.ball then
      Manager.Close()
      cup.ball.SetMode("training")
    elseif act == "restart_match" and cup.ball then
      Manager.Close()
      cup.ball.Restart()
    elseif act == "cycle_weather" and cup.weather then
      cup.weather.Cycle()
    elseif act == "quest_scorer" and cup.kingdom then
      cup.kingdom.scorerQuestActive = true
      if cup.kingdom.scorerQuestDone then
        Manager.body = "你已经圆满完成了阿兹特克射手悬赏！真不愧是绿茵传奇！"
      end
    elseif act == "buy_1" and cup.kingdom then
      cup.kingdom.BuyShopByIndex(1)
    elseif act == "buy_2" and cup.kingdom then
      cup.kingdom.BuyShopByIndex(2)
    elseif act == "buy_3" and cup.kingdom then
      cup.kingdom.BuyShopByIndex(3)
    elseif act == "buy_4" and cup.kingdom then
      cup.kingdom.BuyShopByIndex(4)
    elseif act == "tp_pyramid" and cup.kingdom then
      Manager.Close()
      cup.kingdom.TeleportToStop("pyramid")
    elseif act == "tp_zocalo" and cup.kingdom then
      Manager.Close()
      cup.kingdom.TeleportToStop("zocalo")
    elseif act == "tp_trophy" and cup.kingdom then
      Manager.Close()
      cup.kingdom.TeleportToStop("trophy")
    elseif act == "tp_lucha" and cup.kingdom then
      Manager.Close()
      cup.kingdom.TeleportToStop("lucha")
    elseif act == "tp_xochimilco" and cup.kingdom then
      Manager.Close()
      cup.kingdom.TeleportToStop("xochimilco")
    elseif act == "zaizai_photo" and cup.zaizai then
      Manager.Close()
      cup.zaizai.TriggerPhoto()
    elseif act == "zaizai_cheer" and cup.zaizai then
      Manager.Close()
      cup.zaizai.TriggerCheer(2.5)
    elseif act == "mariachi_dance" and cup.zaizai then
      Manager.Close()
      cup.zaizai.ToggleDance(true)
      if not Manager.danceRewarded and cup.kingdom then
        Manager.danceRewarded = true
        cup.kingdom.coins = cup.kingdom.coins + 10
        cup.kingdom.Notify("玛利亚奇共舞喝彩赏金 +10 金币！", 4.0)
      end
    elseif act == "trivia_correct" and cup.kingdom then
      if not Manager.triviaAnswered then
        Manager.triviaAnswered = true
        cup.kingdom.coins = cup.kingdom.coins + 15
        cup.kingdom.xp = cup.kingdom.xp + 20
        cup.kingdom.Notify("文化问答满分！赢得考古学者奖励 +15 金币！", 4.5)
      else
        Manager.body = "你已经答对领过考古大奖啦！快去太阳金字塔顶看看圣火坛吧！"
      end
    elseif act == "lucha_boost" and cup.kingdom then
      cup.kingdom.stamina = 100.0
      cup.kingdom.speedBonus = math.max(cup.kingdom.speedBonus, 1.8)
      cup.kingdom.boostRemaining = math.max(cup.kingdom.boostRemaining, 35.0)
      Manager.Close()
      if cup.zaizai then cup.zaizai.TriggerCheer(2.0) end
      cup.kingdom.Notify("黄金神鹰特训生效！体力回满，爆发提速 +1.8！", 4.5)
    elseif act == "camila_gift" and cup.kingdom then
      if not Manager.camilaGifted then
        Manager.camilaGifted = true
        cup.kingdom.coins = cup.kingdom.coins + 10
        cup.kingdom.Notify("收到卡米拉的瓦哈卡彩绘祝福币 +10！", 4.0)
      else
        Manager.body = "祝福币已经放进你的行囊啦，愿你一路好运连连！"
      end
    end
    return true
  end

  function Manager.TryInteractNearest()
    if Manager.isOpen then
      Manager.Close()
      return true
    end
    if Manager.nearestNpc and Manager.nearestDistance <= 4.0 then
      return Manager.Open(Manager.nearestNpc)
    end
    return false
  end

  Manager.Profiles = Profiles
  _G.FreshCup.npcDialog = Manager
  return Manager
end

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
local greetedThisVisit = false

local function getLocalActor()
  local ok, actor = pcall(function() return CS.DouyinActorService.GetLocalActor() end)
  return ok and actor or nil
end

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
  local mgr = ensureDialogManager()
  local position = self.transform.position
  homeX, homeZ = position.x, position.z
  targetX, targetZ = homeX + 3.2, homeZ + 2.2
  steward = self.gameObject.name:find("steward", 1, true) ~= nil
  _G.FreshCup.npcStates = _G.FreshCup.npcStates or {}
  if steward then
    self.transform.rotation = UnityEngine.Quaternion.Euler(0, 90, 0)
    playAnimation("Idle")
  end
end

function Update()
  local dt = math.min(UnityEngine.Time.deltaTime, 0.05)
  clock = clock + dt
  local mgr = ensureDialogManager()
  local myName = self.gameObject.name
  local prof = mgr.Profiles[myName]

  -- Handle keyboard 1/2/3/ESC only once on district-steward-01 to avoid 16x duplicate key reads
  if myName == "district-steward-01" then
    mgr.nearestNpc = nil
    mgr.nearestDistance = math.huge
    mgr.nearestPrompt = nil
    local actor = getLocalActor()
    if actor and _G.FreshCup.npcStates then
      local ap = actor.position
      for nName, st in pairs(_G.FreshCup.npcStates) do
        local d = math.sqrt((ap.x - st.x) ^ 2 + (ap.z - st.z) ^ 2)
        if d < mgr.nearestDistance then
          mgr.nearestDistance = d
          mgr.nearestNpc = nName
        end
      end
      local rLim = (type(InteractRadius) == "number" and InteractRadius > 1.0) and InteractRadius or 3.8
      if mgr.nearestNpc and mgr.nearestDistance <= rLim then
        local np = mgr.Profiles[mgr.nearestNpc]
        if np then
          mgr.nearestPrompt = "【按 E 或点击互动】对话：" .. np.title
        end
      end
    end
    if mgr.isOpen then
      if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.Alpha1) or UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.Keypad1) then
        mgr.SelectOption(1)
      elseif UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.Alpha2) or UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.Keypad2) then
        mgr.SelectOption(2)
      elseif UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.Alpha3) or UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.Keypad3) then
        mgr.SelectOption(3)
      elseif UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.Escape) then
        mgr.Close()
      end
    end
  end

  local position = self.transform.position
  local actor = getLocalActor()
  local playerDist = math.huge
  if actor then
    playerDist = math.sqrt((actor.position.x - position.x) ^ 2 + (actor.position.z - position.z) ^ 2)
  end

  -- When player approaches <= 3.8m, pause patrol, face ZAIZAI, and trigger ZAIZAI greeting wave once!
  if playerDist <= 3.8 and actor then
    local dx, dz = actor.position.x - position.x, actor.position.z - position.z
    if dx * dx + dz * dz > 0.01 then
      self.transform.rotation = UnityEngine.Quaternion.Euler(0, math.deg(math.atan(dx, dz)), 0)
    end
    if _G.FreshCup.goalSequence and UnityEngine.Time.time < _G.FreshCup.goalSequence then
      playAnimation("Kick")
    else
      playAnimation("Idle")
    end
    if not greetedThisVisit and playerDist <= 2.8 then
      greetedThisVisit = true
      if _G.FreshCup.zaizai and not (_G.FreshCup.localMoveInput and _G.FreshCup.localMoveInput.moving) then
        _G.FreshCup.zaizai.TriggerWave(1.5)
      end
    end
  else
    if playerDist > 4.6 then greetedThisVisit = false end
    if _G.FreshCup.goalSequence and UnityEngine.Time.time < _G.FreshCup.goalSequence then
      playAnimation("Kick")
    elseif steward then
      playAnimation("Idle")
    else
      local dx, dz = targetX - position.x, targetZ - position.z
      local distance = math.sqrt(dx * dx + dz * dz)
      if distance < 0.2 then
        direction = -direction
        targetX = homeX + direction * 3.2
        targetZ = homeZ + direction * 2.2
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
  end

  if clock >= nextDiagnostic then
    nextDiagnostic = clock + 0.35
    local p = self.transform.position
    _G.FreshCup.npcStates[myName] = {
      x = p.x, z = p.z,
      role = steward and "steward" or "fan",
      title = prof and prof.title or myName,
      animation = currentAnimation,
      clock = clock,
    }
  end
end

return {}
"""


WORLDCUP_HUD_LUA = """---@id af40ee8b-8b7c-4b54-ac8a-ebd85927ca62
---@referenceName worldcup_hud.lua
---@displayName 墨西哥世界杯HUD与NPC对话界面
---@start
---@var ShowActionBar:boolean=true
---@name 显示底部动作快捷栏
---@end

local RuntimeScope = require("official.core.runtime_scope")
local runtimeScope = RuntimeScope.from(self)

local UnityEngine = CS.UnityEngine
local TextType = typeof(UnityEngine.UI.Text)
local ButtonType = typeof(UnityEngine.UI.Button)

local scope = nil
local nodes = {}
local texts = {}
local buttonListeners = {}
local lastScoreText = ""
local dialogWasOpen = nil

local function getGo(path)
  if not scope then return nil end
  local ok, go = pcall(function() return scope:GetGameObjectByPath(path) end)
  return ok and go or nil
end

local function cacheText(key, path)
  local go = getGo(path)
  if go then
    local ok, comp = pcall(function() return go:GetComponent(TextType) end)
    if ok and comp then texts[key] = comp end
  end
end

local function setText(key, val)
  local t = texts[key]
  if t and val ~= nil and t.text ~= val then
    t.text = val
  end
end

local function bindBtn(path, fn)
  local go = getGo(path)
  if not go then return end
  local ok, btn = pcall(function() return go:GetComponent(ButtonType) end)
  if ok and btn and btn.onClick then
    btn.onClick:AddListener(fn)
    buttonListeners[#buttonListeners + 1] = { btn = btn, fn = fn }
  end
end

local function setDialogVisible(open)
  if dialogWasOpen == open then return end
  dialogWasOpen = open
  if nodes.npcDialogPanel then
    nodes.npcDialogPanel:SetActive(open)
  end
end

function Start()
  scope = runtimeScope or RuntimeScope.from(self.gameObject)
  if not scope then return end

  nodes.kingdomPanel = getGo("kingdomPanel")
  nodes.actionBarRoot = getGo("actionBarRoot")
  nodes.npcDialogPanel = getGo("npcDialogPanel")

  cacheText("title", "hudRoot/title")
  cacheText("score", "hudRoot/score")
  cacheText("mode", "hudRoot/mode")
  cacheText("stats", "kingdomPanel/stats")
  cacheText("crownsText", "kingdomPanel/crownsText")
  cacheText("speedText", "kingdomPanel/speedText")
  cacheText("hint", "kingdomPanel/hint")
  cacheText("btnInteractLabel", "actionBarRoot/btnInteract/btnInteractLabel")

  cacheText("npcNameText", "npcDialogPanel/npcNameText")
  cacheText("npcZoneBadge", "npcDialogPanel/npcZoneBadge")
  cacheText("npcBodyText", "npcDialogPanel/npcBodyText")
  cacheText("opt1Label", "npcDialogPanel/opt1Btn/opt1Label")
  cacheText("opt2Label", "npcDialogPanel/opt2Btn/opt2Label")
  cacheText("opt3Label", "npcDialogPanel/opt3Btn/opt3Label")

  setDialogVisible(false)
  if nodes.actionBarRoot then nodes.actionBarRoot:SetActive(ShowActionBar ~= false) end

  bindBtn("actionBarRoot/btnToggleWorld", function()
    if _G.FreshCup and _G.FreshCup.kingdom then _G.FreshCup.kingdom.Toggle() end
  end)
  bindBtn("actionBarRoot/btnCamera", function()
    if _G.FreshCup and _G.FreshCup.camera then _G.FreshCup.camera.Toggle() end
  end)
  bindBtn("actionBarRoot/btnInteract", function()
    if _G.FreshCup and _G.FreshCup.ball then _G.FreshCup.ball.TriggerSmartInteract() end
  end)
  bindBtn("actionBarRoot/btnCheer", function()
    if _G.FreshCup and _G.FreshCup.zaizai then _G.FreshCup.zaizai.TriggerCheer(2.4) end
  end)
  bindBtn("actionBarRoot/btnDance", function()
    if _G.FreshCup and _G.FreshCup.zaizai then _G.FreshCup.zaizai.ToggleDance() end
  end)
  bindBtn("actionBarRoot/btnPhoto", function()
    if _G.FreshCup and _G.FreshCup.zaizai then _G.FreshCup.zaizai.TriggerPhoto() end
  end)

  bindBtn("npcDialogPanel/closeDialogBtn", function()
    if _G.FreshCup and _G.FreshCup.npcDialog then _G.FreshCup.npcDialog.Close() end
  end)
  bindBtn("npcDialogPanel/opt1Btn", function()
    if _G.FreshCup and _G.FreshCup.npcDialog then _G.FreshCup.npcDialog.SelectOption(1) end
  end)
  bindBtn("npcDialogPanel/opt2Btn", function()
    if _G.FreshCup and _G.FreshCup.npcDialog then _G.FreshCup.npcDialog.SelectOption(2) end
  end)
  bindBtn("npcDialogPanel/opt3Btn", function()
    if _G.FreshCup and _G.FreshCup.npcDialog then _G.FreshCup.npcDialog.SelectOption(3) end
  end)
end

function Update()
  local cup = _G.FreshCup
  local ball = cup and cup.ball
  if not scope or not ball then return end

  local kingdom = cup.kingdom
  local dlg = cup.npcDialog

  -- Always show fiesta resource bar so coins/medallions/hints are visible across both pitch & street!
  if nodes.kingdomPanel then nodes.kingdomPanel:SetActive(true) end
  if kingdom then
    setText("stats", string.format("金币 %d", kingdom.coins))
    setText("crownsText", string.format("太阳金徽 %d/%d", kingdom.crowns, kingdom.totalCrowns))
    setText("speedText", string.format("速度 %.1f · 体力 %d", kingdom.speed, math.floor(kingdom.stamina)))
  end

  if dlg and dlg.nearestPrompt then
    setText("btnInteractLabel", "NPC对话 E")
    setText("hint", dlg.nearestPrompt)
  elseif ball.mode == "kingdom" then
    setText("btnInteractLabel", "购买/互动 E")
    if kingdom then setText("hint", kingdom.message) end
  else
    setText("btnInteractLabel", "劲射破门 E")
    if kingdom and kingdom.messageUntil > 0 and UnityEngine.Time.time > 0 then
      setText("hint", kingdom.message)
    end
  end

  if ball.mode == "kingdom" then
    setText("title", "MEXICO 2026 · 全景文化街区嘉年华")
    setText("score", string.format("%s  (LV.%d)", kingdom and kingdom.currentZoneName or "阿兹特克街区", kingdom and kingdom.level or 1))
    setText("mode", "B:返回球场 · E:对话/购买 · V:舞台共舞 · P:地标自拍 · C:切换视角")
  else
    setText("title", "COPA MUNDIAL MEXICO 2026 · 阿兹特克球场")
    local minutes = math.floor(ball.timeLeft / 60)
    local seconds = math.floor(ball.timeLeft % 60)
    local text = string.format("MEX %d : %d RIVAL   %02d:%02d", ball.home, ball.away, minutes, seconds)
    if text ~= lastScoreText then
      setText("score", text)
      lastScoreText = text
    end
    if ball.phase == "finished" then
      setText("mode", "全场比赛结束 · 按 R 重新开球 · 按 B 探索墨西哥街区")
    elseif ball.mode == "penalty" then
      setText("mode", string.format("点球决胜 第 %d/5 轮 · E:主罚射门 · M:模式 · B:街区探索", ball.round))
    elseif ball.mode == "training" then
      setText("mode", string.format("射门训练 +%d · E:射门 · M:切换模式 · T:天气 · B:街区", ball.award))
    else
      setText("mode", "E:射门 · Q:传球 · F:抢断 · M:模式 · R:重开 · B:探索墨西哥全景")
    end
  end

  -- Update NPC Dialogue Panel
  if dlg and dlg.isOpen then
    setDialogVisible(true)
    setText("npcNameText", dlg.title)
    setText("npcZoneBadge", dlg.zone)
    setText("npcBodyText", dlg.body)
    setText("opt1Label", dlg.options[1] and dlg.options[1].label or "")
    setText("opt2Label", dlg.options[2] and dlg.options[2].label or "")
    setText("opt3Label", dlg.options[3] and dlg.options[3].label or "")
  else
    setDialogVisible(false)
  end
end

function OnDestroy()
  for _, item in ipairs(buttonListeners) do
    pcall(function() item.btn.onClick:RemoveListener(item.fn) end)
  end
  buttonListeners = {}
end

return {}
"""


def main() -> None:
    inst = mc.discover_mexico_instance()
    scripts_dir = mc.PREFAB_PATH / "scripts"
    assert scripts_dir.is_dir(), f"Missing scripts dir: {scripts_dir}"

    # 1. Write the 4 existing registered scripts in-place (preserving exact @id and @referenceName headers!)
    in_place_updates = {
        "fresh_ball.lua": FRESH_BALL_LUA,
        "worldcup_camera.lua": WORLDCUP_CAMERA_LUA,
        "worldcup_kingdom.lua": WORLDCUP_KINGDOM_LUA,
        "worldcup_npc.lua": WORLDCUP_NPC_LUA,
        "worldcup_hud.lua": WORLDCUP_HUD_LUA,
    }
    for fname, src in in_place_updates.items():
        target = scripts_dir / fname
        target.write_text(src.strip() + "\n", encoding="utf-8")
        print(f"Updated registered Lua script: {fname} ({len(src.encode('utf-8'))} bytes)")

    # Fix aerial header threshold in fresh_ai.lua relative to groundY instead of y=0
    ai_path = scripts_dir / "fresh_ai.lua"
    if ai_path.is_file():
        ai_src = ai_path.read_text(encoding="utf-8")
        ai_new = ai_src.replace(
            'local animationName = ballPosition.y > 1.1 and action == "shoot" and "Header" or "Kick"',
            'local gy = (ball and ball.groundY) or self.transform.position.y\n  local animationName = (ballPosition.y > gy + 0.95) and action == "shoot" and "Header" or "Kick"',
        )
        if ai_new != ai_src:
            ai_path.write_text(ai_new, encoding="utf-8")
            print("Patched fresh_ai.lua groundY-relative Header threshold.")

    # 2. Register & bind mexico_zaizai_actions.lua onto AvatarAnimProxy + elevate map-pitch (n218) 3cm for zero Z-fighting
    req_id = f"mexico-bind-zaizai-lua-{uuid.uuid4().hex[:8]}"
    js_file = mc.BUILD_DIR / f"{req_id}.js"
    zaizai_src_json = json.dumps(ZAIZAI_ACTIONS_LUA.strip() + "\n", ensure_ascii=False)
    js_code = f"""
const rot0 = {{x: 0, y: 0, z: 0, w: 1}};
const rot90 = {{x: 0, y: 0.70710678, z: 0, w: 0.70710678}};
const s1 = {{x: 1, y: 1, z: 1}};
await scene.transforms.set({{nodes: ["n218"], space: "local", scope: "subtree", value: {{position: {{x: 41.5, y: 0.04, z: 0}}, rotation: rot0, scale: s1}}}});
await scene.transforms.set({{nodes: ["n3279"], space: "local", scope: "subtree", value: {{position: {{x: -77.5, y: 0.02, z: 0}}, rotation: rot90, scale: s1}}}});
await scene.transforms.set({{nodes: ["n3693"], space: "local", scope: "subtree", value: {{position: {{x: -84.0, y: 0.02, z: -14}}, rotation: rot90, scale: s1}}}});
await scene.transforms.set({{nodes: ["n3746"], space: "local", scope: "subtree", value: {{position: {{x: -84.0, y: 0.02, z: 0}}, rotation: rot90, scale: s1}}}});
await scene.transforms.set({{nodes: ["n3799"], space: "local", scope: "subtree", value: {{position: {{x: -84.0, y: 0.02, z: 14}}, rotation: rot90, scale: s1}}}});
await scene.transforms.set({{nodes: ["n3852"], space: "local", scope: "subtree", value: {{position: {{x: 0, y: 0.02, z: 60}}, rotation: rot0, scale: s1}}}});
await scene.transforms.set({{nodes: ["n1982"], space: "local", scope: "subtree", value: {{position: {{x: -82.5, y: 0.02, z: -2.0}}, rotation: rot0, scale: s1}}}});
const q = await scene.nodes.query({{name: {{equals: "AvatarAnimProxy"}}}});
if (!q.items || !q.items[0]) {{
  throw new Error("AvatarAnimProxy not found!");
}}
const proxy = q.items[0].handle;
const binds = await scene.scripts.bindings([proxy]);
let existingScript = null;
for (const b of (binds.items || [])) {{
  if ((b.filePath || "").includes("mexico_zaizai_actions.lua")) {{
    existingScript = b.script;
  }}
}}
let actionScriptId = existingScript;
if (!actionScriptId) {{
  const created = await scene.scripts.create({{
    path: "mexico_zaizai_actions.lua",
    content: {zaizai_src_json}
  }});
  actionScriptId = typeof created === "string" ? created : (created.id || created.handle);
  await scene.scripts.bind({{nodes: [proxy], script: actionScriptId}});
}}
return {{proxy, actionScriptId, reused: Boolean(existingScript)}};
"""
    js_file.write_text(js_code.strip() + "\n", encoding="utf-8")
    rev = mc.current_revision(inst)
    res = mc.run_awc(
        "authoring",
        "prefab",
        "execute",
        mc.PREFAB_ID,
        "--file",
        str(js_file),
        "--revision",
        rev,
        "--workspace-id",
        mc.WORKSPACE_ID,
        "--request-id",
        req_id,
        instance_id=inst,
    )
    if res["data"]["result"].get("reused"):
        # Also update file content on disk preserving its generated @id & @referenceName header!
        zaizai_file = scripts_dir / "mexico_zaizai_actions.lua"
        old_lines = zaizai_file.read_text(encoding="utf-8").splitlines()
        header = [ln for ln in old_lines[:4] if ln.startswith("---@id") or ln.startswith("---@referenceName")]
        zaizai_file.write_text("\n".join(header) + "\n" + ZAIZAI_ACTIONS_LUA.strip() + "\n", encoding="utf-8")

    (mc.BUILD_DIR / "phase4b-gameplay-lua-receipt.json").write_text(
        json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("Bound mexico_zaizai_actions.lua:", json.dumps(res["data"]["result"], ensure_ascii=False))


if __name__ == "__main__":
    main()
