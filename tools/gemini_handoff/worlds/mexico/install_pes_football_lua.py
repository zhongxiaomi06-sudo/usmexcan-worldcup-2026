#!/usr/bin/env python3
"""Upgrade worldcup-mexico's football & HUD scripts to the Classic PES 11v11 Full-Team Cursor-Switch Engine:
- Full 11-man squad cursor switching (L / UI button + auto-switch on every pass & interception)
- Captain #10 ZAIZAI striker linkage (autonomous off-ball forward runs when teammate controlled; seamless direct control when cursor on ZAIZAI)
- Magnetic close-control dribbling + Sprint knock-on (Shift)
- Hold-to-charge PES Shot Power Gauge (E) + Short Pass (Q) + Through Ball (Z) + Lofted Cross & Aerial Header (X) + Slide Tackle (F)
- Authentic FIFA/PES Set Pieces: Throw-In (界外球), Corner Kick (角球), Goal Kick (球门球), and 4-3-3 Formations
- Live 2D PES Tactical Radar Minimap (22 players + ball) & 3D Glowing Foot Cursor Ring
"""
from __future__ import annotations

import json

import mexico_cli as mc

FRESH_AI_PES_LUA = """---@id 256f410d-3fb9-40b0-a3ea-c926fef89622
---@referenceName fresh_ai.lua
---@displayName 实况11v11球员AI与全队切人受控驱动
---@start
---@var BaseAiSpeed:number=5.6
---@name AI基础跑动速度
---@end

local UnityEngine = CS.UnityEngine
local Time = UnityEngine.Time
local AI = {}
local team = "away"
local attack = -1.0
local role = "midfield"
local homeX, homeZ = 0.0, 0.0
local speed = 5.6
local baseSpeed = 5.6
local cooldown = 0.0
local goalkeeper = false
local ugcAnimator = nil
local unityAnimator = nil
local currentAnimation = nil
local animationClock = 0.0
local nextAnimationAttempt = 0.0
local kickRemaining = 0.0
local pendingKick = nil
local pendingTackle = nil
local pendingSave = nil

local SQUAD_LABELS = {
  ["fresh-home-01"] = "#01 奥乔亚(GK)",
  ["fresh-home-02"] = "#02 桑切斯(RB)",
  ["fresh-home-03"] = "#03 蒙特斯(CB)",
  ["fresh-home-04"] = "#04 巴斯克斯(CB)",
  ["fresh-home-05"] = "#05 加利亚多(LB)",
  ["fresh-home-06"] = "#06 阿尔瓦雷斯(CDM)",
  ["fresh-home-07"] = "#07 查韦斯(CAM)",
  ["fresh-home-08"] = "#08 罗莫(CM)",
  ["fresh-home-09"] = "#09 洛萨诺(LW)",
  ["fresh-home-10"] = "#11 安图纳(RW)",
}

local function playAnimation(name, forceImmediate)
  if forceImmediate then
    currentAnimation = nil
    nextAnimationAttempt = 0.0
  end
  if currentAnimation == name or animationClock < nextAnimationAttempt then return currentAnimation == name end
  nextAnimationAttempt = animationClock + 0.18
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
    if _G.FreshCup and _G.FreshCup.animationStates then
      _G.FreshCup.animationStates[self.gameObject.name] = name
    end
    return true
  end
  return false
end

local function distance2D(a, b)
  local dx, dz = a.x - b.x, a.z - b.z
  return math.sqrt(dx * dx + dz * dz)
end

local function clampPitch(x, z)
  return math.max(74.8, math.min(181.2, x)), math.max(93.4, math.min(162.6, z))
end

local function moveToward(x, z, dt, moveSpd)
  local p = self.transform.position
  local dx, dz = x - p.x, z - p.z
  local distance = math.sqrt(dx * dx + dz * dz)
  if kickRemaining <= 0 then playAnimation(distance > 0.06 and "Run" or "Idle") end
  if distance > 0.06 then
    local step = math.min((moveSpd or speed) * dt, distance)
    local nextX, nextZ = p.x + dx / distance * step, p.z + dz / distance * step
    local cup = _G.FreshCup
    if cup and cup.players then
      for name, object in pairs(cup.players) do
        if name ~= self.gameObject.name and object ~= nil then
          local okP, other = pcall(function() return object.transform.position end)
          if okP and other then
            local ox, oz = nextX - other.x, nextZ - other.z
            local separation = math.sqrt(ox * ox + oz * oz)
            if separation < 0.68 and separation > 0.001 then
              local push = (0.68 - separation) * 0.65
              nextX, nextZ = nextX + ox / separation * push, nextZ + oz / separation * push
            end
          end
        end
      end
    end
    nextX, nextZ = clampPitch(nextX, nextZ)
    self.transform.position = UnityEngine.Vector3(nextX, p.y, nextZ)
    self.transform.rotation = UnityEngine.Quaternion.Euler(0, math.deg(math.atan(dx, dz)), 0)
  end
  return distance
end

local function updateChasers(cup)
  if cup.chaserUpdate and Time.time < cup.chaserUpdate then return end
  cup.chaserUpdate = Time.time + 0.22
  cup.chasers = cup.chasers or {}
  cup.pressure = cup.pressure or {}
  local ballPosition = cup.ballObject.transform.position
  if cup.pendingPass and Time.time > cup.pendingPass.expires then cup.pendingPass = nil end
  local controlledId = cup.pes and cup.pes.controlledId or nil
  for _, side in ipairs({"home", "away"}) do
    local bestName, secondName, bestDistance, secondDistance = nil, nil, math.huge, math.huge
    for name, object in pairs(cup.players) do
      local info = cup.playerInfo[name]
      if info and info.team == side and info.role ~= "goalkeeper" and name ~= controlledId then
        local okP, pos = pcall(function() return object.transform.position end)
        if okP and pos then
          local d = distance2D(pos, ballPosition)
          if d < bestDistance then
            secondName, secondDistance = bestName, bestDistance
            bestName, bestDistance = name, d
          elseif d < secondDistance then
            secondName, secondDistance = name, d
          end
        end
      end
    end
    if cup.pendingPass and cup.pendingPass.team == side and cup.pendingPass.target ~= controlledId then
      bestName = cup.pendingPass.target
    end
    cup.chasers[side] = bestName
    cup.pressure[side] = secondName
  end
end

local function nearestOpponentDistance(cup, x, z)
  local nearest = math.huge
  for name, object in pairs(cup.players) do
    local info = cup.playerInfo[name]
    if info and info.team ~= team and object ~= nil then
      local okP, p = pcall(function() return object.transform.position end)
      if okP and p then
        local dx, dz = p.x - x, p.z - z
        nearest = math.min(nearest, math.sqrt(dx * dx + dz * dz))
      end
    end
  end
  return nearest
end

local function passLaneClearance(cup, fromX, fromZ, toX, toZ)
  local dx, dz = toX - fromX, toZ - fromZ
  local length2 = dx * dx + dz * dz
  if length2 < 0.01 then return 99.0 end
  local nearest = math.huge
  for name, object in pairs(cup.players) do
    local info = cup.playerInfo[name]
    if info and info.team ~= team and object ~= nil then
      local okP, p = pcall(function() return object.transform.position end)
      if okP and p then
        local t = math.max(0.0, math.min(1.0, ((p.x - fromX) * dx + (p.z - fromZ) * dz) / length2))
        local px, pz = fromX + dx * t, fromZ + dz * t
        nearest = math.min(nearest, math.sqrt((p.x - px) ^ 2 + (p.z - pz) ^ 2))
      end
    end
  end
  return nearest
end

local function performKick(cup, ball, kick)
  if cup.pes and cup.pes.dribblerId == self.gameObject.name then
    cup.pes.dribblerId = nil
    cup.pes.dribbleCooldown = Time.time + 0.35
  end
  local ok, kicked = pcall(function() return ball.Kick(kick.dirX, kick.dirZ, kick.power, kick.lift, kick.spin) end)
  if ok and kicked then
    cup.possession = team
    cup.lastTouch = self.gameObject.name
    cup.pendingPass = nil
    if kick.action == "pass" and kick.target then
      cup.pendingPass = {from = self.gameObject.name, target = kick.target, team = team, leadPos = kick.leadPos, expires = Time.time + 5.5}
      if team == "home" and cup.pes and cup.pes.SetControlled then
        cup.pes.SetControlled(kick.target, "ai-assist-pass")
      end
    end
  end
  cooldown = kick.action == "dribble" and 0.45 or goalkeeper and 1.8 or 0.75
end

local function scheduleKick(cup, kick, animationName)
  pendingKick = kick
  pendingKick.contact = 0.14
  kickRemaining = 0.58
  playAnimation(animationName or "Kick", true)
end

local function kickDecision(cup, ball, distance)
  if pendingKick or cup.nextKickTime and Time.time < cup.nextKickTime then return end
  cup.nextKickTime = Time.time + 0.28
  local action = "dribble"
  local target = nil
  local ballPosition = cup.ballObject.transform.position
  local dirX, dirZ = attack, (128.0 - ballPosition.z) * 0.04
  local power = 2.2
  local lift = 0.02
  local pressure = nearestOpponentDistance(cup, self.transform.position.x, self.transform.position.z)
  local bestScore = 0.0
  for name, object in pairs(cup.players) do
    local info = cup.playerInfo[name]
    if info and info.team == team and name ~= self.gameObject.name and info.role ~= "goalkeeper" and object ~= nil then
      local okP, position = pcall(function() return object.transform.position end)
      if okP and position then
        local estimatedDistance = distance2D(position, ballPosition)
        local lead = math.min(4.5, estimatedDistance * 0.20)
        local tx, tz = position.x + attack * lead, position.z
        local dx, dz = tx - ballPosition.x, tz - ballPosition.z
        local passDistance = math.sqrt(dx * dx + dz * dz)
        local advance = (tx - ballPosition.x) * attack
        local open = nearestOpponentDistance(cup, tx, tz)
        local lane = passLaneClearance(cup, ballPosition.x, ballPosition.z, tx, tz)
        -- Home AI strongly favors feeding Captain #10 ZAIZAI ("local-player") when ZAIZAI makes a run!
        local captainBonus = (team == "home" and name == "local-player") and 5.5 or 0.0
        local score = advance * 0.65 + math.min(open, 14.0) * 0.45 + math.min(lane, 12.0) * 0.55 - passDistance * 0.07 + captainBonus
        if passDistance > 5.5 and passDistance < 42.0 and lane > 1.1 and score > bestScore then
          bestScore = score
          target = name
          dirX, dirZ = dx / passDistance, dz / passDistance
          power = math.max(5.5, math.min(12.5, 4.2 + passDistance * 0.24))
        end
      end
    end
  end
  if target and (pressure < 9.5 or goalkeeper or bestScore > 5.0) then
    action = "pass"
    lift = 0.04
  elseif not goalkeeper and ((attack > 0 and ballPosition.x > 154.0) or (attack < 0 and ballPosition.x < 102.0)) then
    action = "shoot"
    target = nil
    local goalX = attack > 0 and 181.0 or 75.0
    local goalZ = math.max(125.1, math.min(130.9, ballPosition.z + (homeZ - 128.0) * 0.06))
    local dx, dz = goalX - ballPosition.x, goalZ - ballPosition.z
    local length = math.sqrt(dx * dx + dz * dz)
    dirX, dirZ = dx / length, dz / length
    power = 12.8
    lift = 0.14
  elseif goalkeeper then
    action = "clear"
    power = 12.5
    lift = 0.32
  end
  local gy = (ball and ball.groundY) or self.transform.position.y
  local animationName = (ballPosition.y > gy + 0.85) and action == "shoot" and "Header" or "Kick"
  scheduleKick(cup, {
    action = action, target = target, dirX = dirX, dirZ = dirZ,
    power = power, lift = lift, distance = distance, pressure = pressure,
  }, animationName)
end

function Start()
  local name = self.gameObject.name or ""
  team = name:find("fresh-home", 1, true) and "home" or "away"
  attack = team == "home" and 1.0 or -1.0
  local index = tonumber(name:match("%-(%d+)$")) or 6
  goalkeeper = index == 1
  role = goalkeeper and "goalkeeper" or index <= 5 and "defender" or index <= 8 and "midfield" or "forward"
  local p = self.transform.position
  homeX, homeZ = p.x, p.z
  baseSpeed = goalkeeper and 5.0 or role == "forward" and 6.3 or role == "midfield" and 5.9 or 5.5
  speed = baseSpeed
  _G.FreshCup = _G.FreshCup or {}
  local cup = _G.FreshCup
  cup.players = cup.players or {}
  cup.players[name] = self.gameObject
  cup.playerInfo = cup.playerInfo or {}
  cup.playerInfo[name] = {
    team = team,
    role = role,
    homeX = homeX,
    homeZ = homeZ,
    index = index,
    label = SQUAD_LABELS[name] or name,
  }
  cup.animationStates = cup.animationStates or {}
  cup.aiActionHooks = cup.aiActionHooks or {}
  cup.aiActionHooks[name] = function(animName, dur)
    kickRemaining = dur or 0.58
    playAnimation(animName or "Kick", true)
  end
  cup.resetters = cup.resetters or {}
  cup.resetters[name] = function()
    if cup.ball and cup.ball.mode == "penalty" then
      if goalkeeper and team == "away" then
        self.transform.position = UnityEngine.Vector3(179.0, p.y, 128.0)
      else
        self.transform.position = UnityEngine.Vector3(homeX, p.y, homeZ < 128 and 82.0 or 174.0)
      end
    else
      self.transform.position = UnityEngine.Vector3(homeX, p.y, homeZ)
    end
    cooldown = 0.35
    kickRemaining = 0.0
    pendingKick = nil
    pendingTackle = nil
    pendingSave = nil
    playAnimation("Idle", true)
  end
  playAnimation("Idle", true)
end

function Update()
  local dt = math.min(Time.deltaTime, 0.05)
  local elapsed = math.max(0, Time.deltaTime)
  animationClock = animationClock + elapsed
  cooldown = math.max(0, cooldown - elapsed)
  if kickRemaining > 0 then
    kickRemaining = math.max(0, kickRemaining - elapsed)
    if kickRemaining == 0 then
      playAnimation("Idle", true)
    end
  end

  local cup = _G.FreshCup
  local ballObject = cup and cup.ballObject
  local ball = cup and cup.ball
  if not cup or not ballObject or not ball then return end

  if cup.goalSequence and Time.time < cup.goalSequence then
    pendingKick = nil
    pendingSave = nil
    if cup.goalTeam == team then playAnimation("Celebrate") else playAnimation("Idle") end
    return
  end

  -- =========================================================================
  -- A stoppage also suspends the manually controlled teammate.
  if ball.IsPlayable and not ball.IsPlayable() then
    pendingKick, pendingSave, pendingTackle = nil, nil, nil
    if kickRemaining <= 0 then playAnimation("Idle") end
    return
  end
  -- CLASSIC PES FULL-TEAM CURSOR CONTROL:
  -- When cup.pes.controlledId == this player's name, WASD + Shift directly
  -- drives this player at responsive PES speed with real Run/Kick/Tackle anims!
  -- =========================================================================
  if team == "home" and not goalkeeper and cup.pes and cup.pes.controlledId == self.gameObject.name and ball.mode ~= "kingdom" then
    pendingKick = nil
    pendingTackle = nil
    local inp = cup.localMoveInput or {x = 0, z = 0, sprint = false}
    local curP = self.transform.position
    local bp = ballObject.transform.position
    local bDist = distance2D(curP, bp)

    if cup.pes.dribblerId == self.gameObject.name and bDist > 2.6 then
      cup.pes.dribblerId = nil
    end
    -- Auto-trap into PES close-control dribble when touching ground ball!
    local gy = ball.groundY or curP.y
    if ball.phase == "playing" and bDist <= 1.42 and bp.y <= gy + 0.85 and Time.time >= (cup.pes.dribbleCooldown or 0) then
      cup.pes.dribblerId = self.gameObject.name
      cup.possession = "home"
      cup.lastTouch = self.gameObject.name
    end

    local ctrlSpeed = inp.sprint and 8.2 or 6.6
    if inp.x ~= 0 or inp.z ~= 0 then
      local len = math.sqrt(inp.x * inp.x + inp.z * inp.z)
      local nx, nz = inp.x / len, inp.z / len
      local nextX, nextZ = clampPitch(curP.x + nx * ctrlSpeed * dt, curP.z + nz * ctrlSpeed * dt)
      self.transform.position = UnityEngine.Vector3(nextX, curP.y, nextZ)
      self.transform.rotation = UnityEngine.Quaternion.Euler(0, math.deg(math.atan(nx, nz)), 0)
      if kickRemaining <= 0 then playAnimation("Run") end
    elseif cup.pes.teamPressUntil and Time.time < cup.pes.teamPressUntil and cup.pes.dribblerId ~= self.gameObject.name then
      -- Holding/tapping off-ball Press (E) closes down the ball automatically!
      moveToward(bp.x, bp.z, dt, 7.1)
    else
      if kickRemaining <= 0 then playAnimation("Idle") end
    end
    return
  end

  if pendingSave then
    if ball.phase ~= "playing" or ball.mode == "training" or ball.mode == "kingdom" then
      pendingSave = nil
      return
    end
    pendingSave.contact = pendingSave.contact - elapsed
    if pendingSave.contact <= 0 then
      pendingSave = nil
      if distance2D(self.transform.position, ballObject.transform.position) > 1.85 then
        return
      elseif ball.mode == "penalty" then
        ball.Save()
      else
        performKick(cup, ball, {action = "clear", dirX = attack, dirZ = 0.0, power = 12.0, lift = 0.30})
      end
    end
    return
  end
  if pendingKick then
    if ball.phase ~= "playing" or ball.mode == "training" or ball.mode == "kingdom" then
      pendingKick = nil
      return
    end
    pendingKick.contact = pendingKick.contact - elapsed
    if pendingKick.contact <= 0 then
      local kick = pendingKick
      pendingKick = nil
      if distance2D(self.transform.position, ballObject.transform.position) <= 1.48 then performKick(cup, ball, kick) end
    end
    return
  end

  if ball.phase ~= "playing" or ball.mode == "training" or ball.mode == "kingdom" then
    if kickRemaining <= 0 then playAnimation("Idle") end
    return
  end

  local p = ballObject.transform.position
  local ballDistance = distance2D(self.transform.position, p)

  -- Goalkeeper diving save & box command
  if goalkeeper and ballDistance < 1.85 and cooldown <= 0 then
    local body = ballObject:GetComponent(typeof(UnityEngine.Rigidbody))
    if body and body.velocity.magnitude > 2.2 then
      pendingSave = {contact = 0.14}
      kickRemaining = 0.85
      playAnimation("GoalkeeperDive", true)
      cooldown = 1.1
      return
    end
  end

  if ball.mode == "penalty" then
    if not goalkeeper or team ~= "away" then
      if kickRemaining <= 0 then playAnimation("Idle") end
      return
    end
    local targetZ = math.max(124.4, math.min(131.6, p.z))
    moveToward(179.0, targetZ, dt, 6.6)
    if p.x > 176.5 and ballDistance < 1.85 and cooldown <= 0 then
      pendingSave = {contact = 0.14}
      kickRemaining = 0.85
      playAnimation("GoalkeeperDive", true)
      cooldown = 1.1
    end
    return
  end

  -- Auto-switch cursor to Home AI player if they intercept an opponent ball!
  if team == "home" and not goalkeeper and ballDistance <= 1.30 and cooldown <= 0 and cup.possession ~= "home" and Time.time >= (cup.pes and cup.pes.dribbleCooldown or 0) then
    if cup.pes and cup.pes.SetControlled then
      cup.possession = "home"
      cup.lastTouch = self.gameObject.name
      cup.pes.dribblerId = self.gameObject.name
      cup.pes.SetControlled(self.gameObject.name, "interception")
      return
    end
  end

  updateChasers(cup)
  local isPassTarget = cup.pendingPass and cup.pendingPass.team == team and cup.pendingPass.target == self.gameObject.name
  local isSecondPress = (team == "home" and cup.pes and cup.pes.teamPressUntil and Time.time < cup.pes.teamPressUntil and cup.chasers.home == self.gameObject.name)

  if goalkeeper then
    local gx = team == "home" and 76.8 or 179.2
    moveToward(gx, math.max(124.5, math.min(131.5, p.z)), dt, 5.2)
  elseif isPassTarget then
    local dest = cup.pendingPass.leadPos or p
    moveToward(dest.x, dest.z, dt, 7.5)
  elseif isSecondPress or (team == "away" and (cup.chasers.away == self.gameObject.name or (cup.possession == "home" and cup.pressure.away == self.gameObject.name))) then
    moveToward(p.x, p.z, dt, baseSpeed * 1.08)
  elseif team == "home" and cup.chasers.home == self.gameObject.name and cup.possession ~= "home" then
    moveToward(p.x, p.z, dt, baseSpeed * 1.05)
  else
    -- Dynamic 4-3-3 PES Tactical Formation Shift (attacking expansion vs defensive compactness)
    local shiftX = math.max(-18.0, math.min(22.0, (p.x - 128.0) * 0.44))
    local shiftZ = math.max(-9.0, math.min(9.0, (p.z - 128.0) * 0.30))
    local attackPush = (cup.possession == team) and (attack * (role == "forward" and 12.0 or role == "midfield" and 7.5 or 3.0)) or (-attack * 3.5)
    moveToward(homeX + shiftX + attackPush, homeZ + shiftZ, dt, baseSpeed)
  end

  -- Both teams' uncontrolled AI execute pass/shot/tackle when on ball
  if ballDistance <= 1.48 and cooldown <= 0 then
    if team == "away" and cup.pes and cup.pes.dribblerId ~= nil then
      -- Away defender challenges Home dribbler!
      cup.pes.dribblerId = nil
      cup.pes.dribbleCooldown = Time.time + 0.45
      playAnimation("SlideTackle", true)
      kickRemaining = 0.7
    end
    kickDecision(cup, ball, ballDistance)
  end
end

return AI
"""


FRESH_BALL_PES_LUA = """---@id 8ccc9822-cfed-450f-92b5-4188022407e7
---@referenceName fresh_ball.lua
---@displayName 实况足球11v11全队切人与赛事核心引擎
---@start
---@var MatchDurationSeconds:number=120
---@name 单场时长秒数
---@end

local UnityEngine = CS.UnityEngine
local Time = UnityEngine.Time
local CENTER = { x = 128.0, z = 128.0 }
local PITCH = { minX = 75.4, maxX = 180.6, minZ = 94.0, maxZ = 162.0, goalHalfZ = 3.66 }
local MODES = { "match", "penalty", "training" }

local Ball = {
  home = 0,
  away = 0,
  timeLeft = 120.0,
  phase = "kickoff",
  mode = "match",
  round = 1,
  award = 0,
  totalGoalsScored = 0,
  groundY = 78.72,
}

local Pes = {
  controlledId = "local-player",
  controlledLabel = "#10 仔仔(队长CF)",
  dribblerId = nil,
  dribbleCooldown = 0.0,
  chargingShot = false,
  shotCharge = 0.0,
  lastShotPowerPct = 0,
  switchCount = 0,
  passCount = 0,
  throughPassCount = 0,
  crossCount = 0,
  shotCount = 0,
  setPieceCount = 0,
  lastSetPiece = "KICK-OFF",
  bannerText = "",
  bannerUntil = 0.0,
  teamPressUntil = 0.0,
  zaizaiAiState = "direct-control",
}

local body = nil
local groundY = 0.0
local resetDelay = 0.0
local pendingSetPiece = nil
local lastHud = ""
local continuousMoving = false
local playerPlacementPending = true
local activeCursorTr = nil
local targetCursorTr = nil
local lastAimDir = { x = 1.0, z = 0.0 }

local stickX, stickZ = 0, 0
local moveEvents, lockedActor, shotOwner, shotStart, pendingShot = nil, nil, nil, 0, nil
local function clearStick() stickX, stickZ = 0, 0 end
local function sampleStick(vec) stickX, stickZ = vec.x, vec.y end
local function setMovementLock(actor)
  if lockedActor == actor then return end
  if lockedActor then lockedActor:Immobilize(false) end
  lockedActor = actor
  if actor then actor:Immobilize(true) end
end

function Ball.CancelShot()
  shotOwner, pendingShot = nil, nil
  Pes.chargingShot, Pes.shotCharge = false, 0
end

local function playable()
  local dialog = _G.FreshCup and _G.FreshCup.npcDialog
  return Ball.mode ~= "kingdom" and Ball.phase == "playing" and resetDelay <= 0 and not (dialog and dialog.isOpen)
end

Ball.IsPlayable = playable

function Ball.BeginShot(source)
  if shotOwner or not playable() then return end
  shotOwner, shotStart = source, Time.time
  Pes.chargingShot, Pes.shotCharge = true, 0.22
end

local function chargeNow() return math.min(1, 0.22 + (Time.time - shotStart) * 1.35) end
function Ball.ReleaseShot(source)
  if shotOwner ~= source then return end
  local power = chargeNow()
  Ball.CancelShot()
  if playable() then pendingShot = power end
end

local waitForSeparation = false
local function tryCaptainTouch(actor)
  if not playable() or Time.time < Pes.dribbleCooldown then return false end
  local p, bp = actor.position, self.transform.position
  local dx, dz = p.x-bp.x, p.z-bp.z
  if dx*dx+dz*dz > 1.45^2 or math.abs(p.y-bp.y) > 1.5 then
    waitForSeparation = false
    return false
  end
  if waitForSeparation or bp.y > groundY+0.85 then return false end
  Pes.dribblerId = "local-player"
  _G.FreshCup.possession, _G.FreshCup.lastTouch = "home", "local-player"
  return true
end

local HOME_ORDER = {
  "local-player",
  "fresh-home-09",
  "fresh-home-10",
  "fresh-home-07",
  "fresh-home-08",
  "fresh-home-06",
  "fresh-home-02",
  "fresh-home-03",
  "fresh-home-04",
  "fresh-home-05",
}

local function getLocalActor()
  local ok, actor = pcall(function() return CS.DouyinActorService.GetLocalActor() end)
  return ok and actor or nil
end

local function announce(text, duration)
  Pes.bannerText = text
  Pes.bannerUntil = Time.time + (duration or 3.2)
  if _G.FreshCup and _G.FreshCup.kingdom and _G.FreshCup.kingdom.Notify then
    _G.FreshCup.kingdom.Notify(text, duration or 3.2)
  end
  UnityEngine.Debug.Log("PES_EVENT " .. text)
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

local function distance2D(a, b)
  local dx, dz = a.x - b.x, a.z - b.z
  return math.sqrt(dx * dx + dz * dz)
end

local function registerZaizaiInSquad(actor)
  local cup = _G.FreshCup
  if not cup or not actor then return end
  cup.players = cup.players or {}
  cup.playerInfo = cup.playerInfo or {}
  cup.players["local-player"] = actor.gameObject
  cup.playerInfo["local-player"] = {
    team = "home",
    role = "forward",
    homeX = 126.2,
    homeZ = 128.0,
    index = 10,
    label = "#10 仔仔(队长CF)",
  }
end

local function getUnitPositionAndForward(unitId)
  local cup = _G.FreshCup
  if unitId == "local-player" then
    local actor = getLocalActor()
    if actor then
      registerZaizaiInSquad(actor)
      local fwd = actor.rotation * UnityEngine.Vector3.forward
      return actor.position, fwd
    end
  elseif cup and cup.players and cup.players[unitId] then
    local go = cup.players[unitId]
    local ok, pos = pcall(function() return go.transform.position end)
    if ok and pos then
      local fwd = go.transform.rotation * UnityEngine.Vector3.forward
      return pos, fwd
    end
  end
  return nil, nil
end

function Pes.SetControlled(targetId, reason)
  local cup = _G.FreshCup
  if not targetId then return false end
  if targetId ~= "local-player" and (not cup or not cup.players or not cup.players[targetId]) then
    return false
  end
  if Pes.controlledId ~= targetId then
    if Pes.controlledId == "local-player" and (reason == "manual-switch" or reason == "radar-select") then
      local actor = getLocalActor()
      waitForSeparation = actor ~= nil and distance2D(actor.position, self.transform.position) <= 1.45
      if Pes.dribblerId == "local-player" then Pes.dribblerId = nil end
    elseif targetId == "local-player" then
      waitForSeparation = false
    end
    Ball.CancelShot()
    Pes.switchCount = Pes.switchCount + 1
  end
  Pes.controlledId = targetId
  local info = cup and cup.playerInfo and cup.playerInfo[targetId]
  Pes.controlledLabel = (info and info.label) or (targetId == "local-player" and "#10 仔仔(队长CF)" or targetId)
  UnityEngine.Debug.Log("PES_CURSOR_SET " .. tostring(targetId) .. " (" .. tostring(reason or "manual") .. ")")
  return true
end

-- Switch cursor to the Home outfield player closest to the ball (or second closest if already on closest!)
function Pes.SwitchCursor()
  local cup = _G.FreshCup
  if not cup or not cup.ballObject then return nil end
  local actor = getLocalActor()
  if actor then registerZaizaiInSquad(actor) end
  local bp = cup.ballObject.transform.position
  local candidates = {}
  for _, id in ipairs(HOME_ORDER) do
    local pos = getUnitPositionAndForward(id)
    if pos then
      candidates[#candidates + 1] = { id = id, dist = distance2D(pos, bp) }
    end
  end
  table.sort(candidates, function(a, b) return a.dist < b.dist end)
  for _, c in ipairs(candidates) do
    if c.id ~= Pes.controlledId then
      Pes.SetControlled(c.id, "manual-switch")
      announce("光标切人 → " .. Pes.controlledLabel, 2.0)
      return c.id
    end
  end
  return Pes.controlledId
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
    if not ok2 then actor.position = pos end
    pcall(function() actor.rotation = rot end)
  end
end

local function stopBody()
  if body then
    body.velocity = UnityEngine.Vector3.zero
    body.angularVelocity = UnityEngine.Vector3.zero
  end
end

local function validBody()
  if body == nil or body:IsNull() then
    body = self.gameObject:GetComponent(typeof(UnityEngine.Rigidbody))
  end
  return body ~= nil and not body:IsNull()
end

local function updateHud3D()
  local signature = table.concat({Ball.mode, Ball.phase, Ball.home, Ball.away, Ball.round, math.floor(Ball.timeLeft)}, ":")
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
end

local function resetPlayers()
  local cup = _G.FreshCup
  if cup and cup.resetters then
    for _, reset in pairs(cup.resetters) do pcall(reset) end
  end
  local actor = getLocalActor()
  if actor then
    registerZaizaiInSquad(actor)
    if Ball.mode == "kingdom" then
      teleportActor(actor, 48.0, groundY + 0.35, 128.0, 270)
    elseif Ball.mode == "penalty" then
      teleportActor(actor, 138.0, groundY + 0.35, 128.0, 90)
    else
      teleportActor(actor, 126.2, groundY + 0.35, 128.0, 90)
    end
    Pes.SetControlled("local-player", "reset")
    playerPlacementPending = false
  else
    playerPlacementPending = true
  end
end

function Ball.ResetTo(x, y, z)
  waitForSeparation = false
  stopBody()
  Pes.dribblerId = nil
  self.transform.position = UnityEngine.Vector3(x, y, z)
end

function Ball.ResetPosition()
  playerPlacementPending = true
  pendingSetPiece = nil
  if Ball.mode == "penalty" then
    Ball.ResetTo(139.5, groundY, 128.0)
  else
    Ball.ResetTo(CENTER.x, groundY, CENTER.z)
  end
  resetPlayers()
end

function Ball.Restart()
  Ball.CancelShot()
  Ball.home = 0
  Ball.away = 0
  Ball.round = 1
  Ball.award = 0
  local matchDur = (type(MatchDurationSeconds) == "number" and MatchDurationSeconds > 10) and MatchDurationSeconds or 120.0
  Ball.timeLeft = Ball.mode == "match" and matchDur or Ball.mode == "penalty" and 60.0 or 45.0
  Ball.phase = "playing"
  resetDelay = 0.0
  pendingSetPiece = nil
  Pes.dribblerId = nil
  Pes.chargingShot = false
  Pes.shotCharge = 0.0
  Pes.lastSetPiece = "KICK-OFF"
  if _G.FreshCup then
    _G.FreshCup.pendingPass = nil
    _G.FreshCup.lastTouch = nil
    _G.FreshCup.possession = "home"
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

function Ball.Kick(dirX, dirZ, power, lift, curveSpinY)
  if not validBody() or Ball.phase ~= "playing" or resetDelay > 0 then return false end
  Pes.dribblerId = nil
  Pes.dribbleCooldown = Time.time + 0.28
  local ok, err = pcall(function()
    local len = math.sqrt(dirX * dirX + dirZ * dirZ)
    local nx, nz = len > 0.001 and (dirX / len) or 1.0, len > 0.001 and (dirZ / len) or 0.0
    local impulseVec = UnityEngine.Vector3(nx * power, power * (lift or 0.14), nz * power)
    body.velocity = UnityEngine.Vector3.zero
    body:WakeUp()
    body:AddForce(impulseVec, UnityEngine.ForceMode.Impulse)
    body.angularVelocity = UnityEngine.Vector3(0, curveSpinY or (nz * power * 0.45), -nx * power * 0.5)
  end)
  if not ok then return false, tostring(err) end
  pcall(function() sound("kick") end)
  return true
end

local function playControlledStrikeAnim(animName, dur)
  local cup = _G.FreshCup
  if Pes.controlledId == "local-player" then
    triggerZaizai("TriggerKick")
  elseif cup and cup.aiActionHooks and cup.aiActionHooks[Pes.controlledId] then
    pcall(cup.aiActionHooks[Pes.controlledId], animName or "Kick", dur or 0.58)
  end
end

-- Choose the best Home pass receiver aligned with player WASD aim (or toward goal/ZAIZAI)
local function selectBestTeammate(fromPos, modeKind)
  local cup = _G.FreshCup
  local actor = getLocalActor()
  if actor then registerZaizaiInSquad(actor) end
  local aimX, aimZ = lastAimDir.x, lastAimDir.z
  local bestId, bestScore, bestPos = nil, -9999.0, nil
  for _, id in ipairs(HOME_ORDER) do
    if id ~= Pes.controlledId then
      local tPos = getUnitPositionAndForward(id)
      if tPos then
        local dx, dz = tPos.x - fromPos.x, tPos.z - fromPos.z
        local dist = math.sqrt(dx * dx + dz * dz)
        if dist >= 2.5 and dist <= 58.0 then
          local dot = (dx / dist) * aimX + (dz / dist) * aimZ
          local forwardGain = (tPos.x - fromPos.x) * 0.35
          local captainBonus = (id == "local-player") and 4.5 or 0.0
          local score = dot * 12.0 + forwardGain + captainBonus - dist * 0.14
          if modeKind == "through" then
            score = forwardGain * 2.2 + dot * 8.0 + ((id == "local-player") and 7.5 or 0.0) - math.abs(dist - 18.0) * 0.22
          elseif modeKind == "cross" then
            score = (tPos.x - 128.0) * 0.45 + ((id == "local-player") and 8.5 or 0.0) + math.abs(dz) * 0.12
          end
          if score > bestScore then
            bestScore = score
            bestId = id
            bestPos = tPos
          end
        end
      end
    end
  end
  return bestId, bestPos
end

-- Q: Classic PES Ground Short Pass + Auto-Cursor Switch to Receiver!
function Ball.PesShortPass()
  local cup = _G.FreshCup
  if not cup or not playable() then return false end
  -- In defensive phase (opponent holds ball & far from controlled player), Q also switches cursor!
  local cPos, cFwd = getUnitPositionAndForward(Pes.controlledId)
  local bp = self.transform.position
  if not cPos then return false end
  if distance2D(cPos, bp) > 3.3 then
    if cup.possession ~= "home" then
      Pes.SwitchCursor()
    end
    return false
  end
  local targetId, tPos = selectBestTeammate(bp, "short")
  if not targetId or not tPos then return false end
  local leadX = tPos.x + 1.6
  local leadZ = tPos.z
  local dx, dz = leadX - bp.x, leadZ - bp.z
  local dist = math.max(1.0, math.sqrt(dx * dx + dz * dz))
  local power = math.max(7.2, math.min(14.5, 5.2 + dist * 0.28))
  playControlledStrikeAnim("Kick", 0.52)
  if Ball.Kick(dx / dist, dz / dist, power, 0.035, 0.0) then
    Pes.passCount = Pes.passCount + 1
    cup.lastTouch = Pes.controlledId
    cup.possession = "home"
    cup.pendingPass = {
      from = Pes.controlledId,
      target = targetId,
      team = "home",
      leadPos = { x = leadX, z = leadZ },
      expires = Time.time + 4.5,
    }
    Pes.SetControlled(targetId, "short-pass")
    announce("地面短传 → " .. Pes.controlledLabel, 2.2)
    return true
  end
  return false
end

-- Z: Classic PES Leading Through-Ball into Open Space + Auto-Cursor Switch!
function Ball.PesThroughBall()
  local cup = _G.FreshCup
  if not cup or not playable() then return false end
  local cPos = getUnitPositionAndForward(Pes.controlledId)
  local bp = self.transform.position
  if not cPos or distance2D(cPos, bp) > 3.4 then return false end
  local targetId, tPos = selectBestTeammate(bp, "through")
  if not targetId or not tPos then return Ball.PesShortPass() end
  local leadX = math.min(176.5, tPos.x + 8.5)
  local leadZ = math.max(97.0, math.min(159.0, tPos.z + (128.0 - tPos.z) * 0.18))
  local dx, dz = leadX - bp.x, leadZ - bp.z
  local dist = math.max(1.0, math.sqrt(dx * dx + dz * dz))
  local power = math.max(8.8, math.min(16.2, 6.2 + dist * 0.30))
  playControlledStrikeAnim("Kick", 0.58)
  if Ball.Kick(dx / dist, dz / dist, power, 0.045, 0.0) then
    Pes.throughPassCount = Pes.throughPassCount + 1
    Pes.passCount = Pes.passCount + 1
    cup.lastTouch = Pes.controlledId
    cup.possession = "home"
    cup.pendingPass = {
      from = Pes.controlledId,
      target = targetId,
      team = "home",
      leadPos = { x = leadX, z = leadZ },
      expires = Time.time + 5.2,
    }
    Pes.SetControlled(targetId, "through-ball")
    announce("△ 致命直塞！切控 → " .. Pes.controlledLabel, 2.6)
    return true
  end
  return false
end

-- X: Classic PES Lofted Long Pass / Penalty-Box Whipped Cross!
function Ball.PesHighCross()
  local cup = _G.FreshCup
  if not cup or not playable() then return false end
  local cPos = getUnitPositionAndForward(Pes.controlledId)
  local bp = self.transform.position
  if not cPos or distance2D(cPos, bp) > 3.4 then return false end
  local targetId, tPos = selectBestTeammate(bp, "cross")
  if not targetId or not tPos then return false end
  local inWingCrossZone = bp.x > 142.0
  local leadX = inWingCrossZone and math.min(173.5, math.max(165.0, tPos.x + 3.5)) or math.min(174.0, tPos.x + 4.0)
  local leadZ = inWingCrossZone and (128.0 + (tPos.z - 128.0) * 0.35) or tPos.z
  local dx, dz = leadX - bp.x, leadZ - bp.z
  local dist = math.max(1.0, math.sqrt(dx * dx + dz * dz))
  local power = math.max(9.5, math.min(16.8, 7.0 + dist * 0.25))
  playControlledStrikeAnim("Kick", 0.62)
  if Ball.Kick(dx / dist, dz / dist, power, 0.48, (128.0 - bp.z) * 0.35) then
    Pes.crossCount = Pes.crossCount + 1
    Pes.passCount = Pes.passCount + 1
    cup.lastTouch = Pes.controlledId
    cup.possession = "home"
    cup.pendingPass = {
      from = Pes.controlledId,
      target = targetId,
      team = "home",
      leadPos = { x = leadX, z = leadZ },
      aerial = true,
      expires = Time.time + 5.5,
    }
    Pes.SetControlled(targetId, "high-cross")
    announce("○ 高空弧线传中！争顶 → " .. Pes.controlledLabel, 2.8)
    return true
  end
  return false
end

-- E: PES Power-Gauge Driven / Curled Shot (or Header when ball is aerial!)
function Ball.ExecuteChargedShot(chargeRatio)
  local cup = _G.FreshCup
  if not cup or not playable() then return false end
  local cPos = getUnitPositionAndForward(Pes.controlledId)
  local bp = self.transform.position
  if not cPos then return false end
  if distance2D(cPos, bp) > 3.5 then
    -- Off-ball E triggers PES Containment Press & Team Double-Press!
    Pes.teamPressUntil = Time.time + 1.4
    return false
  end
  local ratio = math.max(0.22, math.min(1.0, chargeRatio or 0.58))
  Pes.lastShotPowerPct = math.floor(ratio * 100 + 0.5)
  local inp = cup.localMoveInput or { x = 0, z = 0 }
  local aimCornerZ = 128.0 + (inp.z ~= 0 and (inp.z * 2.95) or ((bp.z < 128.0) and 2.55 or -2.55))
  local dx, dz = 181.2 - bp.x, aimCornerZ - bp.z
  local dist = math.max(1.0, math.sqrt(dx * dx + dz * dz))
  local isAerial = bp.y > groundY + 0.78
  local shotBoost = cup.kingdom and math.min(0.35, cup.kingdom.shotBonus or 0.0) or 0.0
  local power = (11.2 + ratio * 7.8) * (1.0 + shotBoost)
  local lift = isAerial and 0.06 or (ratio > 0.92 and 0.44 or (0.09 + ratio * 0.17))
  local curveSpin = (aimCornerZ > 128.0 and -1.0 or 1.0) * 6.5
  playControlledStrikeAnim(isAerial and "Header" or "Kick", 0.64)
  if Ball.Kick(dx / dist, dz / dist, power, lift, curveSpin) then
    Pes.shotCount = Pes.shotCount + 1
    cup.lastTouch = Pes.controlledId
    cup.possession = "home"
    cup.pendingPass = nil
    local shotTag = isAerial and "强力冲顶头球" or (ratio > 0.92 and "过载爆射" or "蓄力劲射")
    announce(string.format("□ %s (%d%% · 街区加成+%d%%) · %s！", shotTag, Pes.lastShotPowerPct, math.floor(shotBoost * 100 + 0.5), Pes.controlledLabel), 2.5)
    return true
  end
  return false
end

function Ball.ManualKick(power, lift)
  return Ball.ExecuteChargedShot(0.58)
end

function Ball.ManualPass()
  return Ball.PesShortPass()
end

function Ball.ManualTackle()
  local cup = _G.FreshCup
  if not cup or not playable() then return false end
  if cup.nextTackleTime and Time.time < cup.nextTackleTime then return false end
  local cPos, cFwd = getUnitPositionAndForward(Pes.controlledId)
  local bp = self.transform.position
  if not cPos then return false end
  playControlledStrikeAnim("SlideTackle", 0.75)
  cup.nextTackleTime = Time.time + 0.85
  if distance2D(cPos, bp) <= 3.4 then
    Pes.dribblerId = nil
    local dir = cFwd or UnityEngine.Vector3(1, 0, 0)
    if Ball.Kick(dir.x, dir.z, 6.8, 0.06, 0.0) then
      cup.lastTouch = Pes.controlledId
      cup.possession = "home"
      cup.pendingPass = nil
      announce("干净滑铲断球！· " .. Pes.controlledLabel, 2.2)
      return true
    end
  end
  return false
end

function Ball.Save()
  if Ball.mode ~= "penalty" or not playable() then return end
  sound("save")
  triggerZaizai("TriggerSigh", 1.5)
  Ball.round = Ball.round + 1
  resetDelay = 1.2
  stopBody()
  if Ball.round > 5 then Ball.phase = "finished" end
end

local function rewardHomeGoal()
  Ball.totalGoalsScored = Ball.totalGoalsScored + 1
  triggerZaizai("TriggerCheer", 2.8)
  local cup = _G.FreshCup
  local scorerLabel = (cup and cup.lastTouch and cup.playerInfo and cup.playerInfo[cup.lastTouch] and cup.playerInfo[cup.lastTouch].label) or Pes.controlledLabel
  if cup and cup.kingdom then
    cup.kingdom.coins = cup.kingdom.coins + 20
    cup.kingdom.xp = cup.kingdom.xp + 25
    if cup.kingdom.scorerQuestActive and not cup.kingdom.scorerQuestDone then
      cup.kingdom.scorerQuestDone = true
      cup.kingdom.coins = cup.kingdom.coins + 30
      announce("¡GOLAZO! " .. scorerLabel .. " 破门！完成主帅悬赏 +50 金币！", 5.0)
    else
      announce("¡GOLAZO DE MÉXICO! " .. scorerLabel .. " 破门得分 (+20 金币)！", 4.5)
    end
  end
end

-- The ball starts 0.24 m above the pitch and the goal base is at 0.02 m.
-- Posts and crossbar have a 0.065 m radius in the authored goal mesh.
local function insideGoalMouth(p)
  local radius = 0.24
  local goalBase = groundY - radius + 0.02
  return math.abs(p.z - CENTER.z) + radius <= PITCH.goalHalfZ - 0.065
    and p.y + radius <= goalBase + 2.44 - 0.065
end

local function lastTouchTeam(fallback)
  local cup = _G.FreshCup
  local info = cup.playerInfo and cup.playerInfo[cup.lastTouch]
  return (info and info.team) or cup.possession or fallback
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
end

-- Authentic FIFA / PES Set Pieces: Throw-In, Corner Kick, and Goal Kick!
local function scheduleSetPiece(kind, teamSide, bx, bz, receiverId, rx, rz)
  stopBody()
  Pes.dribblerId = nil
  Pes.setPieceCount = Pes.setPieceCount + 1
  Pes.lastSetPiece = kind .. ":" .. teamSide
  resetDelay = 1.15
  pendingSetPiece = {
    kind = kind,
    team = teamSide,
    bx = bx,
    bz = bz,
    receiverId = receiverId,
    rx = rx,
    rz = rz,
  }
  local cn = kind == "CORNER" and "角球 CORNER KICK" or (kind == "THROW-IN" and "界外球 THROW-IN" or "球门球 GOAL KICK")
  local sideCn = teamSide == "home" and "墨西哥主队" or "世界杯客队"
  sound("whistle")
  announce("【" .. cn .. "】判给 " .. sideCn .. "！", 3.2)
end

local function executePendingSetPiece()
  local sp = pendingSetPiece
  pendingSetPiece = nil
  if not sp then
    Ball.ResetPosition()
    return
  end
  local cup = _G.FreshCup
  Ball.ResetTo(sp.bx, groundY + 0.02, sp.bz)
  cup.possession = sp.team
  cup.pendingPass = nil

  local actor = getLocalActor()
  if sp.kind == "CORNER" and sp.team == "home" then
    -- Put winger at corner flag and Captain #10 ZAIZAI at prime header spot (170.5, 128)!
    local taker = cup.players and cup.players["fresh-home-10"]
    if taker then
      taker.transform.position = UnityEngine.Vector3(sp.bx - 0.6, taker.transform.position.y, sp.bz)
    end
    if actor then
      teleportActor(actor, 170.5, groundY + 0.35, 128.0, 90)
    end
    Pes.SetControlled("local-player", "corner-box-captain")
    -- Winger whips high corner cross toward Captain ZAIZAI!
    local dx, dz = 171.5 - sp.bx, 128.0 - sp.bz
    local d = math.max(1.0, math.sqrt(dx * dx + dz * dz))
    Ball.Kick(dx / d, dz / d, 13.2, 0.52, 0.0)
    cup.lastTouch = "fresh-home-10"
    cup.pendingPass = { from = "fresh-home-10", target = "local-player", team = "home", aerial = true, leadPos = {x = 171.2, z = 128.0}, expires = Time.time + 4.5 }
  elseif sp.kind == "THROW-IN" and sp.team == "home" then
    local thrower = cup.players and cup.players["fresh-home-07"]
    if thrower then
      thrower.transform.position = UnityEngine.Vector3(sp.bx, thrower.transform.position.y, sp.bz)
    end
    local rx = math.max(84.0, math.min(172.0, sp.bx + 7.5))
    local rz = sp.bz < 128.0 and (sp.bz + 9.5) or (sp.bz - 9.5)
    if actor then
      teleportActor(actor, rx, groundY + 0.35, rz, 90)
    end
    Pes.SetControlled("local-player", "throw-in-receiver")
    local dx, dz = rx - sp.bx, rz - sp.bz
    local d = math.max(1.0, math.sqrt(dx * dx + dz * dz))
    Ball.Kick(dx / d, dz / d, 9.2, 0.18, 0.0)
    cup.lastTouch = "fresh-home-07"
  elseif sp.kind == "GOAL-KICK" and sp.team == "home" then
    local gk = cup.players and cup.players["fresh-home-01"]
    if gk then
      gk.transform.position = UnityEngine.Vector3(80.2, gk.transform.position.y, 128.0)
    end
    Pes.SetControlled("fresh-home-07", "goal-kick-mid")
    Ball.Kick(1.0, 0.05, 13.0, 0.26, 0.0)
    cup.lastTouch = "fresh-home-01"
  else
    -- Away set piece: play ball back toward center
    local dirX = sp.bx > 128.0 and -1.0 or 1.0
    local dirZ = (128.0 - sp.bz) * 0.04
    Ball.Kick(dirX, dirZ, 11.5, 0.24, 0.0)
    cup.lastTouch = "fresh-away-06"
  end
end

-- Update local player input + Captain #10 ZAIZAI off-ball striker linkage when teammate is controlled!
local function updatePlayerAndCaptainLinkage(dt)
  local cup = _G.FreshCup
  local broadcast = cup and cup.broadcastEnabled == true and Ball.mode ~= "kingdom"
  local x = (UnityEngine.Input.GetKey(UnityEngine.KeyCode.D) and 1 or 0) -
    (UnityEngine.Input.GetKey(UnityEngine.KeyCode.A) and 1 or 0)
  local z = (UnityEngine.Input.GetKey(UnityEngine.KeyCode.W) and 1 or 0) -
    (UnityEngine.Input.GetKey(UnityEngine.KeyCode.S) and 1 or 0)
  if x == 0 and z == 0 then x, z = stickX, stickZ end
  local sprint = UnityEngine.Input.GetKey(UnityEngine.KeyCode.LeftShift) or UnityEngine.Input.GetKey(UnityEngine.KeyCode.RightShift)
  if x ~= 0 or z ~= 0 then
    local l = math.sqrt(x * x + z * z)
    lastAimDir = { x = x / l, z = z / l }
  end
  if cup then
    cup.localMoveInput = { x = x, z = z, sprint = sprint, broadcast = broadcast, moving = (x ~= 0 or z ~= 0) }
  end

  local actor = getLocalActor()
  if not actor then return end
  registerZaizaiInSquad(actor)

  local captain = Pes.controlledId == "local-player"
  local nativeMovement = captain or Ball.mode == "kingdom"
  if nativeMovement then
    if continuousMoving then actor:StopMove(); continuousMoving = false end
    setMovementLock(nil)
    Pes.zaizaiAiState = Ball.mode == "kingdom" and "fiesta-free" or "direct-control"
    if captain then tryCaptainTouch(actor) end
    return
  end
  setMovementLock(actor)

  -- Match Mode Case 2: Cursor is controlling a Teammate (fresh-home-02..10)!
  -- Captain #10 ZAIZAI autonomously makes intelligent PES Striker runs into space & penalty box!
  if not playable() then
    if continuousMoving then
      pcall(function() actor:StopMove() end)
      continuousMoving = false
    end
    return
  end

  local ap = actor.position
  local bp = self.transform.position
  local targetX, targetZ
  if cup.pendingPass and cup.pendingPass.target == "local-player" and cup.pendingPass.leadPos then
    targetX, targetZ = cup.pendingPass.leadPos.x, cup.pendingPass.leadPos.z
    Pes.zaizaiAiState = "receiving-pass"
  elseif cup.possession == "home" then
    -- Intelligent diagonal CF spearhead run ahead of ball!
    targetX = math.min(172.5, math.max(134.0, bp.x + 14.5))
    targetZ = 128.0 + math.sin(Time.time * 0.85) * 7.5
    Pes.zaizaiAiState = "striker-forward-run"
  else
    -- High striker press near halfway / opponent build-up
    targetX = math.max(118.0, math.min(150.0, bp.x - 5.5))
    targetZ = 128.0 + (bp.z - 128.0) * 0.38
    Pes.zaizaiAiState = "striker-press"
  end

  local dx, dz = targetX - ap.x, targetZ - ap.z
  local dist = math.sqrt(dx * dx + dz * dz)
  if dist > 1.25 then
    local aiDir = UnityEngine.Vector3(dx / dist, 0, dz / dist)
    local ok = pcall(function() actor:MoveContinuously(aiDir) end)
    if ok then continuousMoving = true end
  elseif continuousMoving then
    pcall(function() actor:StopMove() end)
    continuousMoving = false
  end

  -- If loose ball reaches Captain ZAIZAI in opponent box, auto-switch cursor onto ZAIZAI!
  if tryCaptainTouch(actor) then
    Pes.SetControlled("local-player", "captain-touch")
  end
end

-- Keep ball magnetically at dribbler's feet during PES Close-Control Dribble!
local function updateCloseControlDribble(dt)
  if not Pes.dribblerId or Ball.phase ~= "playing" or Ball.mode == "kingdom" or resetDelay > 0 then
    return
  end
  if Time.time < Pes.dribbleCooldown then
    Pes.dribblerId = nil
    return
  end
  local dPos, dFwd = getUnitPositionAndForward(Pes.dribblerId)
  if not dPos or not dFwd then
    Pes.dribblerId = nil
    return
  end
  local bp = self.transform.position
  if distance2D(dPos, bp) > 2.6 then
    Pes.dribblerId = nil
    return
  end
  local inp = _G.FreshCup and _G.FreshCup.localMoveInput
  local leadDist = (inp and inp.sprint) and 1.22 or 0.86
  local targetX = math.max(PITCH.minX + 0.3, math.min(PITCH.maxX - 0.3, dPos.x + dFwd.x * leadDist))
  local targetZ = math.max(PITCH.minZ + 0.3, math.min(PITCH.maxZ - 0.3, dPos.z + dFwd.z * leadDist))
  local lerpT = math.min(1.0, dt * 16.0)
  local nx = bp.x + (targetX - bp.x) * lerpT
  local nz = bp.z + (targetZ - bp.z) * lerpT
  self.transform.position = UnityEngine.Vector3(nx, groundY + 0.02, nz)
  if validBody() then
    body.velocity = UnityEngine.Vector3((targetX - bp.x) * 4.0, 0.0, (targetZ - bp.z) * 4.0)
    body.angularVelocity = UnityEngine.Vector3(dFwd.z * 8.0, 0.0, -dFwd.x * 8.0)
  end
end

-- Update 3D Glowing PES Foot Cursor Ring & Pass Target Ring!
local function updatePesCursorRings()
  if not activeCursorTr then
    local goA = UnityEngine.GameObject.Find("pes-active-cursor")
    local goT = UnityEngine.GameObject.Find("pes-target-cursor")
    if goA then activeCursorTr = goA.transform end
    if goT then targetCursorTr = goT.transform end
  end
  if not activeCursorTr then return end
  if Ball.mode == "kingdom" then
    activeCursorTr.gameObject:SetActive(false)
    if targetCursorTr then targetCursorTr.gameObject:SetActive(false) end
    return
  end
  local cPos, cFwd = getUnitPositionAndForward(Pes.controlledId)
  if cPos then
    activeCursorTr.gameObject:SetActive(true)
    activeCursorTr.position = UnityEngine.Vector3(cPos.x, groundY - 0.14, cPos.z)
    local yaw = math.deg(math.atan(lastAimDir.x, lastAimDir.z))
    activeCursorTr.rotation = UnityEngine.Quaternion.Euler(0, yaw, 0)
  end
  if targetCursorTr then
    local pp = _G.FreshCup and _G.FreshCup.pendingPass
    if pp and pp.team == "home" and pp.target and Time.time < pp.expires then
      local tPos = getUnitPositionAndForward(pp.target)
      if tPos then
        targetCursorTr.gameObject:SetActive(true)
        targetCursorTr.position = UnityEngine.Vector3(tPos.x, groundY - 0.14, tPos.z)
      else
        targetCursorTr.gameObject:SetActive(false)
      end
    else
      targetCursorTr.gameObject:SetActive(false)
    end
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
    return false
  end
end

function Start()
  _G.FreshCup = _G.FreshCup or {}
  _G.FreshCup.ball = Ball
  _G.FreshCup.pes = Pes
  _G.FreshCup.ballObject = self.gameObject
  moveEvents = CS.DouyinInputService
  if moveEvents then
    moveEvents.onMoveInputStart:AddListener(clearStick)
    moveEvents.onMoveInputPerform:AddListener(sampleStick)
    moveEvents.onMoveInputCancel:AddListener(clearStick)
  end
  groundY = self.transform.position.y
  Ball.groundY = groundY
  body = self.gameObject:GetComponent(typeof(UnityEngine.Rigidbody))
  if body ~= nil then
    body.useGravity = true
    body.isKinematic = false
    body.drag = 0.05
    body.angularDrag = 0.20
    body.collisionDetectionMode = UnityEngine.CollisionDetectionMode.ContinuousDynamic
  end
  Ball.phase = "playing"
  Ball.Restart()
  UnityEngine.Debug.Log("PES_WORLDCUP_MATCH started")
end

function Update()
  local elapsed = math.max(0, Time.deltaTime)
  local dt = math.min(elapsed, 0.05)
  if playerPlacementPending then resetPlayers() end
  local cup = _G.FreshCup
  local dialog = cup.npcDialog
  if dialog then
    local wasOpen = dialog.isOpen
    if dialog.Tick then dialog.Tick() end
    if wasOpen or dialog.isOpen then
      Ball.CancelShot()
      clearStick()
      if continuousMoving then local a=getLocalActor(); if a then a:StopMove() end; continuousMoving=false end
      cup.localMoveInput = {x=0,z=0,moving=false,sprint=false}
      setMovementLock(dialog.isOpen and getLocalActor() or nil)
      return
    end
  end
  updatePlayerAndCaptainLinkage(dt)
  updateCloseControlDribble(dt)
  updatePesCursorRings()

  if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.B) and _G.FreshCup.kingdom then
    _G.FreshCup.kingdom.Toggle()
  end
  if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.M) then Ball.CycleMode() end
  if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.R) then Ball.Restart() end
  if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.T) then
    if _G.FreshCup and _G.FreshCup.weather then _G.FreshCup.weather.Cycle() end
  end

  if Ball.mode == "kingdom" then
    if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.E) then Ball.TriggerSmartInteract() end
    updateHud3D()
    return
  end

  -- PES Match / Penalty / Training Controls
  if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.L) or UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.Tab) then
    Pes.SwitchCursor()
  end
  if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.Q) then Ball.PesShortPass() end
  if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.Z) or UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.U) then
    Ball.PesThroughBall()
  end
  if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.X) or UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.O) then
    Ball.PesHighCross()
  end
  if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.F) then Ball.ManualTackle() end

  -- Hold-to-charge PES Shot Power Gauge on 'E'
  if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.E) then
    local cup = _G.FreshCup
    if not (cup.npcDialog and cup.npcDialog.TryInteractNearest()) then Ball.BeginShot("keyboard") end
  end
  if not playable() then Ball.CancelShot() end
  if shotOwner == "keyboard" and not UnityEngine.Input.GetKey(UnityEngine.KeyCode.E) then
    Ball.ReleaseShot("keyboard")
  end
  if shotOwner then Pes.shotCharge = chargeNow() end
  if pendingShot then
    local power = pendingShot
    pendingShot = nil
    Ball.ExecuteChargedShot(power)
  end

  if Ball.phase == "finished" then
    updateHud3D()
    return
  end
  if resetDelay > 0 then
    resetDelay = math.max(0, resetDelay - elapsed)
    if resetDelay == 0 then
      if pendingSetPiece then executePendingSetPiece() else Ball.ResetPosition() end
    end
    updateHud3D()
    return
  end

  Ball.timeLeft = math.max(0, Ball.timeLeft - elapsed)
  if Ball.timeLeft == 0 then
    Ball.phase = "finished"
    sound("whistle")
    if Ball.home > Ball.away then triggerZaizai("TriggerCheer", 3.0) end
    updateHud3D()
    return
  end

  local p = self.transform.position
  if validBody() and not Pes.dribblerId then
    local velocity = body.velocity
    if velocity.magnitude > 28.0 then body.velocity = velocity.normalized * 28.0 end
    if p.y <= groundY + 0.03 then
      local damping = math.max(0, 1.0 - dt * 0.36)
      body.velocity = UnityEngine.Vector3(velocity.x * damping, velocity.y, velocity.z * damping)
    end
    local spin = body.angularVelocity
    local magnus = UnityEngine.Vector3(
      (spin.y * velocity.z - spin.z * velocity.y) * 0.0025,
      (spin.z * velocity.x - spin.x * velocity.z) * 0.0025,
      (spin.x * velocity.y - spin.y * velocity.x) * 0.0025
    )
    if magnus.magnitude > 0.001 then body:AddForce(magnus) end
    if p.y < groundY then
      velocity = body.velocity
      body.velocity = UnityEngine.Vector3(velocity.x, math.max(0, velocity.y), velocity.z)
      self.transform.position = UnityEngine.Vector3(p.x, groundY, p.z)
      p = self.transform.position
    end
  end

  -- Goal & Authentic PES Boundary Rules
  if Ball.mode == "penalty" then
    if p.x > PITCH.maxX and insideGoalMouth(p) then finishAttempt(true)
    elseif p.x > PITCH.maxX or p.x < 132 or math.abs(p.z - 128.0) > 16 then finishAttempt(false) end
  elseif Ball.mode == "training" then
    if p.x > 175.0 and math.abs(p.z - 128.0) <= 10.0 then
      local distance = math.abs(p.z - 128.0)
      Ball.award = distance <= 2.5 and 30 or distance <= 5.0 and 20 or 10
      Ball.home = Ball.home + Ball.award
      sound("goal")
      triggerZaizai("TriggerCheer", 2.0)
      resetDelay = 1.4
      stopBody()
    elseif p.x < 72 or p.x > 186 or p.z < 90 or p.z > 166 then
      resetDelay = 0.9
      stopBody()
    end
  else
    -- 1. Check Goal Scored
    local scorer = nil
    if p.x > PITCH.maxX and insideGoalMouth(p) then scorer = "home"
    elseif p.x < PITCH.minX and insideGoalMouth(p) then scorer = "away" end
    if scorer then
      Ball[scorer] = Ball[scorer] + 1
      _G.FreshCup.goalSequence = Time.time + 2.8
      _G.FreshCup.goalTeam = scorer
      sound("goal")
      if scorer == "home" then
        rewardHomeGoal()
      else
        triggerZaizai("TriggerSigh", 1.8)
        announce("客队破门！重整旗鼓中圈开球！", 3.5)
      end
      resetDelay = 1.8
      pendingSetPiece = nil
      stopBody()
    -- 2. Check Touchline Out -> PES THROW-IN (界外球)
    elseif p.z < PITCH.minZ or p.z > PITCH.maxZ then
      local lastSide = lastTouchTeam("away")
      local awardSide = lastSide == "home" and "away" or "home"
      local tz = p.z < PITCH.minZ and (PITCH.minZ + 0.35) or (PITCH.maxZ - 0.35)
      local tx = math.max(80.0, math.min(176.0, p.x))
      scheduleSetPiece("THROW-IN", awardSide, tx, tz)
    -- 3. Check Right Endline Out -> Home Corner Kick vs Away Goal Kick
    elseif p.x > PITCH.maxX then
      local lastSide = lastTouchTeam("home")
      if lastSide == "away" then
        local cz = p.z < 128.0 and (PITCH.minZ + 0.6) or (PITCH.maxZ - 0.6)
        scheduleSetPiece("CORNER", "home", PITCH.maxX - 0.5, cz)
      else
        scheduleSetPiece("GOAL-KICK", "away", 175.2, 128.0)
      end
    -- 4. Check Left Endline Out -> Away Corner Kick vs Home Goal Kick
    elseif p.x < PITCH.minX then
      local lastSide = lastTouchTeam("away")
      if lastSide == "home" then
        local cz = p.z < 128.0 and (PITCH.minZ + 0.6) or (PITCH.maxZ - 0.6)
        scheduleSetPiece("CORNER", "away", PITCH.minX + 0.5, cz)
      else
        scheduleSetPiece("GOAL-KICK", "home", 80.8, 128.0)
      end
    end
  end
  updateHud3D()
end

function OnDisable()
  Ball.CancelShot()
  clearStick()
  setMovementLock(nil)
  if continuousMoving then
    local actor = getLocalActor()
    if actor then pcall(function() actor:StopMove() end) end
    continuousMoving = false
  end
end

function OnDestroy()
  if moveEvents then
    moveEvents.onMoveInputStart:RemoveListener(clearStick)
    moveEvents.onMoveInputPerform:RemoveListener(sampleStick)
    moveEvents.onMoveInputCancel:RemoveListener(clearStick)
  end
  OnDisable()
end

function OnActorTriggerEnter(actor)
  if Ball.mode == "kingdom" or actor == nil or not actor.isLocal then return end
  registerZaizaiInSquad(actor)
  local accepted = tryCaptainTouch(actor)
  UnityEngine.Debug.Log("PES_ACTOR_TRIGGER enter accepted=" .. tostring(accepted) .. " cursor=" .. Pes.controlledId)
  if accepted and Pes.controlledId ~= "local-player" then
    Pes.SetControlled("local-player", "trigger-touch")
  end
end

function OnActorTriggerExit(actor)
  if actor and actor.isLocal and Ball.mode ~= "kingdom" then
    UnityEngine.Debug.Log("PES_ACTOR_TRIGGER exit")
  end
end

return Ball
"""


WORLDCUP_CAMERA_PES_LUA = """---@id 20fdc4be-a86f-4161-b38c-c6b031eac3e9
---@referenceName worldcup_camera.lua
---@displayName 实况广角转播与街区探索双模镜头
---@start
---@var StartInBroadcast:boolean=true
---@name 开局使用实况广角转播镜头
---@end

local UnityEngine = CS.UnityEngine
local Camera = UnityEngine.Camera

local CamCtrl = { mode = "broadcast" }
local broadcastEnabled = true
local broadcastCamera = nil
local defaultCamera = nil
local smoothFocusX = 128.0
local smoothFocusZ = 128.0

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
    local bp = cup and cup.ballObject and cup.ballObject.transform.position
    local bx = bp and bp.x or 128.0
    local bz = bp and bp.z or 128.0
    -- Blend 70% ball + 30% controlled player so both ball & active PES cursor stay cleanly in frame!
    if cup and cup.pes and cup.pes.controlledId and cup.players and cup.players[cup.pes.controlledId] then
      local okP, cp = pcall(function() return cup.players[cup.pes.controlledId].transform.position end)
      if okP and cp then
        bx = bx * 0.72 + cp.x * 0.28
        bz = bz * 0.75 + cp.z * 0.25
      end
    end
    bx = math.max(88.0, math.min(168.0, bx))
    bz = math.max(114.0, math.min(142.0, bz))
    local dt = math.min(UnityEngine.Time.deltaTime, 0.05)
    smoothFocusX = smoothFocusX + (bx - smoothFocusX) * math.min(1.0, dt * 6.5)
    smoothFocusZ = smoothFocusZ + (bz - smoothFocusZ) * math.min(1.0, dt * 6.5)
    position = UnityEngine.Vector3(smoothFocusX - 6.0, baseY + 28.5, smoothFocusZ - 36.5)
    target = UnityEngine.Vector3(smoothFocusX + 3.0, baseY + 0.8, smoothFocusZ + 1.5)
  end
  broadcastCamera.transform.position = position
  broadcastCamera.transform.rotation = UnityEngine.Quaternion.LookRotation(target - position, UnityEngine.Vector3.up)
  broadcastCamera.fieldOfView = 50.0
  broadcastCamera.nearClipPlane = 0.15
  broadcastCamera.farClipPlane = 680.0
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


WORLDCUP_HUD_PES_LUA = """---@id af40ee8b-8b7c-4b54-ac8a-ebd85927ca62
---@referenceName worldcup_hud.lua
---@displayName 实况足球2D雷达+蓄力槽+NPC对话HUD
---@start
---@var ShowActionBar:boolean=true
---@name 显示实况快捷指令栏
---@end

local RuntimeScope = require("official.core.runtime_scope")
local runtimeScope = RuntimeScope.from(self)

local UnityEngine = CS.UnityEngine
local TextType = typeof(UnityEngine.UI.Text)
local ButtonType = typeof(UnityEngine.UI.Button)
local RectType = typeof(UnityEngine.RectTransform)

local scope = nil
local nodes = {}
local texts = {}
local buttonListeners = {}
local dialogWasOpen = nil

local radarHomeRects = {}
local radarAwayRects = {}
local radarActiveRect = nil
local radarBallRect = nil
local radarCenterBase = nil
local radarActiveBase = nil

local powerFillRect = nil
local powerFullWidth = 240.0
local powerFullHeight = 16.0

local HOME_RADAR_KEYS = {
  "fresh-home-01", "fresh-home-02", "fresh-home-03", "fresh-home-04", "fresh-home-05",
  "fresh-home-06", "fresh-home-07", "fresh-home-08", "fresh-home-09", "fresh-home-10",
  "local-player",
}

local AWAY_RADAR_KEYS = {
  "fresh-away-01", "fresh-away-02", "fresh-away-03", "fresh-away-04", "fresh-away-05",
  "fresh-away-06", "fresh-away-07", "fresh-away-08", "fresh-away-09", "fresh-away-10",
  "fresh-away-11",
}

local function getGo(path)
  if not scope then return nil end
  local ok, go = pcall(function() return scope:GetGameObjectByPath(path) end)
  return ok and go or nil
end

local function getRect(path)
  local go = getGo(path)
  if not go then return nil end
  local ok, rt = pcall(function() return go:GetComponent(RectType) end)
  return ok and rt or nil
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

local subtitleMode = 3
local modeNames = {"自动", "常显", "隐藏"}
local lastNpc, npcUntil, dismissedKey, shownKey = nil, 0, nil, nil
local npcVisit = 0
local trigger, pointerEntries = nil, {}
local heldPointer, intent, expectedNpc = nil, nil, nil

local function cancelPointer()
  local cup = _G.FreshCup
  if intent == "shot" and cup and cup.ball then cup.ball.CancelShot() end
  heldPointer, intent, expectedNpc = nil, nil, nil
end

local function bindInteract()
  if trigger then return end
  local go = getGo("actionBarRoot/btnInteract")
  if not go then return end
  local events = UnityEngine.EventSystems
  trigger = go:GetComponent(typeof(events.EventTrigger)) or go:AddComponent(typeof(events.EventTrigger))
  local function listen(kind, callback)
    local entry = events.EventTrigger.Entry()
    entry.eventID = kind
    entry.callback:AddListener(callback)
    trigger.triggers:Add(entry)
    pointerEntries[#pointerEntries+1] = entry
  end
  listen(events.EventTriggerType.PointerDown, function(e)
    local cup = _G.FreshCup
    if heldPointer or not cup or not cup.ball or (cup.npcDialog and cup.npcDialog.isOpen) then return end
    heldPointer = e.pointerId
    expectedNpc = cup.npcDialog and cup.npcDialog.FindNearest()
    if expectedNpc then intent = "npc"
    elseif cup.ball.mode == "kingdom" then intent = "shop"
    else intent = "shot"; cup.ball.BeginShot("touch") end
  end)
  listen(events.EventTriggerType.PointerUp, function(e)
    if heldPointer ~= e.pointerId then return end
    local cup = _G.FreshCup
    if intent == "shot" then cup.ball.ReleaseShot("touch")
    elseif intent == "npc" then cup.npcDialog.TryInteractNearest(expectedNpc)
    elseif intent == "shop" and cup.ball.mode == "kingdom" then cup.ball.TriggerSmartInteract() end
    heldPointer, intent, expectedNpc = nil, nil, nil
  end)
  listen(events.EventTriggerType.PointerExit, function(e)
    if e.pointerId == heldPointer then cancelPointer() end
  end)
  listen(events.EventTriggerType.Cancel, cancelPointer)
end

local function updateSubtitle(cup, modal)
  local now, k, d, pes = UnityEngine.Time.time, cup.kingdom, cup.npcDialog, cup.pes
  local npc = d and d.nearestNpc
  if npc ~= lastNpc then
    lastNpc, npcUntil, npcVisit = npc, now+3.5, npcVisit+1
  end
  local text, key
  if k and now < k.messageUntil then text, key = k.message, "event" .. k.messageId
  elseif pes and now < pes.bannerUntil then text, key = pes.bannerText, "match" .. pes.bannerUntil
  elseif npc and now < npcUntil then text, key = d.nearestPrompt, "npc" .. npcVisit
  elseif subtitleMode == 2 then text, key = (d and d.nearestPrompt) or (k and k.currentZoneName) or "阿兹特克球场", "idle" end
  shownKey = key
  if nodes.kingdomPanel then nodes.kingdomPanel:SetActive(not modal and subtitleMode ~= 3 and key ~= nil and key ~= dismissedKey) end
  setText("hint", text or "")
  setText("subtitleModeLabel", "字幕 · " .. modeNames[subtitleMode])
end

local function setDialogVisible(open)
  if dialogWasOpen == open then return end
  dialogWasOpen = open
  if nodes.npcDialogPanel then
    nodes.npcDialogPanel:SetActive(open)
  end
end

-- Map world pitch (X in [75.4, 180.6], Z in [94.0, 162.0]) onto 248x148 radar pitch!
-- Note: Broadcast camera sits on South side (+Z = 166) looking North (-Z = 90),
-- so screen-right corresponds to -X or +X depending on camera yaw; let's align with standard PES left->right Home(+X)!
local function setRadarBlip(rect, baseAnchored, wx, wz)
  if not rect or not baseAnchored then return end
  local nx = math.max(-1.02, math.min(1.02, (wx - 128.0) / 52.6))
  local nz = math.max(-1.02, math.min(1.02, (wz - 128.0) / 34.0))
  -- Screen RIGHT is +X, Screen UP is +Z (matching broadcast camera at z-36.5 looking +Z!)
  local dx = nx * 120.0
  local dy = nz * 70.0
  rect.anchoredPosition = UnityEngine.Vector2(baseAnchored.x + dx, baseAnchored.y + dy)
end

local radarTrigger, radarClick = nil, nil

local function bindRadarSelection()
  if radarTrigger or not nodes.radarPanel then return end
  local skin = getGo("radarPanel/radarSkin")
  local image = skin and skin:GetComponent(typeof(UnityEngine.UI.Image))
  if image then image.raycastTarget = true end
  local events = UnityEngine.EventSystems
  radarTrigger = nodes.radarPanel:GetComponent(typeof(events.EventTrigger)) or nodes.radarPanel:AddComponent(typeof(events.EventTrigger))
  radarClick = events.EventTrigger.Entry()
  radarClick.eventID = events.EventTriggerType.PointerClick
  radarClick.callback:AddListener(function(event)
    local cup = _G.FreshCup
    if not cup or not cup.pes or not cup.ball or cup.ball.phase ~= "playing" or cup.ball.mode == "kingdom" then return end
    if cup.npcDialog and cup.npcDialog.isOpen then return end
    local point = event.position
    local radius = math.max(12, math.min(UnityEngine.Screen.width, UnityEngine.Screen.height) * 0.022)
    local best, distance = nil, radius * radius
    for index = 2, #HOME_RADAR_KEYS do
      local key, rect = HOME_RADAR_KEYS[index], radarHomeRects[index]
      if rect and cup.players and cup.players[key] then
        local screen = UnityEngine.RectTransformUtility.WorldToScreenPoint(event.pressEventCamera, rect.position)
        local dx, dy = screen.x - point.x, screen.y - point.y
        local squared = dx * dx + dy * dy
        if squared < distance then best, distance = key, squared end
      end
    end
    if best and best ~= cup.pes.controlledId then cup.pes.SetControlled(best, "radar-select") end
  end)
  radarTrigger.triggers:Add(radarClick)
end

local dismissTrigger, dismissEntry = nil, nil
local function bindDismiss()
  if dismissTrigger then return end
  local go = getGo("kingdomPanel/dismissSubtitleBtn")
  if not go then return end
  local events = UnityEngine.EventSystems
  dismissTrigger = go:GetComponent(typeof(events.EventTrigger)) or go:AddComponent(typeof(events.EventTrigger))
  dismissEntry = events.EventTrigger.Entry()
  dismissEntry.eventID = events.EventTriggerType.PointerClick
  dismissEntry.callback:AddListener(function()
    subtitleMode = 3
    dismissedKey = shownKey
  end)
  dismissTrigger.triggers:Add(dismissEntry)
end

local function bindButtons()
  scope = runtimeScope or RuntimeScope.from(self.gameObject)
  if not scope then return end

  nodes.hudRoot = getGo("hudRoot")
  nodes.kingdomPanel = getGo("kingdomPanel")
  nodes.actionBarRoot = getGo("actionBarRoot")
  nodes.powerBarRoot = getGo("powerBarRoot")
  nodes.radarPanel = getGo("radarPanel")
  nodes.npcDialogPanel = getGo("npcDialogPanel")

  cacheText("title", "hudRoot/title")
  cacheText("score", "hudRoot/score")
  cacheText("mode", "hudRoot/mode")
  cacheText("stats", "kingdomPanel/stats")
  cacheText("crownsText", "kingdomPanel/crownsText")
  cacheText("speedText", "kingdomPanel/speedText")
  cacheText("hint", "kingdomPanel/hint")
  cacheText("powerLabel", "powerBarRoot/powerLabel")
  cacheText("radarLabel", "radarPanel/radarLabel")

  cacheText("btnSwitchLabel", "actionBarRoot/btnSwitchPlayer/btnSwitchLabel")
  cacheText("btnPassLabel", "actionBarRoot/btnPassShort/btnPassLabel")
  cacheText("btnThroughLabel", "actionBarRoot/btnThroughBall/btnThroughLabel")
  cacheText("btnCrossLabel", "actionBarRoot/btnHighCross/btnCrossLabel")
  cacheText("btnInteractLabel", "actionBarRoot/btnInteract/btnInteractLabel")
  cacheText("btnToggleLabel", "actionBarRoot/btnToggleWorld/btnToggleLabel")

  cacheText("npcNameText", "npcDialogPanel/npcNameText")
  cacheText("npcZoneBadge", "npcDialogPanel/npcZoneBadge")
  cacheText("npcBodyText", "npcDialogPanel/npcBodyText")
  cacheText("opt1Label", "npcDialogPanel/opt1Btn/opt1Label")
  cacheText("opt2Label", "npcDialogPanel/opt2Btn/opt2Label")
  cacheText("opt3Label", "npcDialogPanel/opt3Btn/opt3Label")

  powerFillRect = getRect("powerBarRoot/powerFill")
  if powerFillRect then
    powerFullWidth = powerFillRect.sizeDelta.x
    powerFullHeight = powerFillRect.sizeDelta.y
  end
  if nodes.powerBarRoot then nodes.powerBarRoot:SetActive(false) end

  for i = 1, 11 do
    radarHomeRects[i] = getRect("radarPanel/dotHome" .. i)
    radarAwayRects[i] = getRect("radarPanel/dotAway" .. i)
  end
  radarActiveRect = getRect("radarPanel/dotActive")
  radarBallRect = getRect("radarPanel/dotBall")
  if radarBallRect then radarCenterBase = radarBallRect.anchoredPosition end
  if radarActiveRect then radarActiveBase = radarActiveRect.anchoredPosition end

  bindRadarSelection()
  setDialogVisible(false)
  if nodes.actionBarRoot then nodes.actionBarRoot:SetActive(ShowActionBar ~= false) end

  bindBtn("actionBarRoot/btnSwitchPlayer", function()
    local cup = _G.FreshCup
    if not cup then return end
    if cup.ball and cup.ball.mode == "kingdom" then
      if cup.camera then cup.camera.Toggle() end
    elseif cup.pes and cup.pes.SwitchCursor then
      cup.pes.SwitchCursor()
    end
  end)
  bindBtn("actionBarRoot/btnPassShort", function()
    local cup = _G.FreshCup
    if not cup then return end
    if cup.ball and cup.ball.mode == "kingdom" then
      if cup.zaizai then cup.zaizai.TriggerCheer(2.4) end
    elseif cup.ball and cup.ball.PesShortPass then
      cup.ball.PesShortPass()
    end
  end)
  bindBtn("actionBarRoot/btnThroughBall", function()
    local cup = _G.FreshCup
    if not cup then return end
    if cup.ball and cup.ball.mode == "kingdom" then
      if cup.zaizai then cup.zaizai.ToggleDance() end
    elseif cup.ball and cup.ball.PesThroughBall then
      cup.ball.PesThroughBall()
    end
  end)
  bindBtn("actionBarRoot/btnHighCross", function()
    local cup = _G.FreshCup
    if not cup then return end
    if cup.ball and cup.ball.mode == "kingdom" then
      if cup.zaizai then cup.zaizai.TriggerPhoto() end
    elseif cup.ball and cup.ball.PesHighCross then
      cup.ball.PesHighCross()
    end
  end)
  bindInteract()
  cacheText("cameraLabel", "hudRoot/cameraBtn/cameraLabel")
  bindBtn("hudRoot/cameraBtn", function()
    local cup = _G.FreshCup
    if cup and cup.camera and not (cup.npcDialog and cup.npcDialog.isOpen) then cup.camera.Toggle() end
  end)
  bindBtn("hudRoot/travelBtn", function()
    local cup = _G.FreshCup
    if cup and cup.kingdom and not (cup.npcDialog and cup.npcDialog.isOpen) then cup.kingdom.NextShuttle() end
  end)
  cacheText("subtitleModeLabel", "hudRoot/subtitleModeBtn/subtitleModeLabel")
  bindBtn("hudRoot/subtitleModeBtn", function()
    subtitleMode = subtitleMode % 3 + 1
    dismissedKey = nil
  end)
  bindDismiss()
  bindBtn("actionBarRoot/btnToggleWorld", function()
    if _G.FreshCup and _G.FreshCup.kingdom then _G.FreshCup.kingdom.Toggle() end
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

function Start() bindButtons() end

function Update()
  if #buttonListeners == 0 then bindButtons() end
  if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.H) then
    subtitleMode = subtitleMode == 3 and 1 or 3
    dismissedKey = nil
  end
  local cup = _G.FreshCup
  local ball = cup and cup.ball
  if not scope or not ball then return end

  local kingdom = cup.kingdom
  local dlg = cup.npcDialog
  local pes = cup.pes

  local modal = dlg and dlg.isOpen or false
  setText("cameraLabel", cup.broadcastEnabled and "镜头 · 转播" or "镜头 · 跟随")
  updateSubtitle(cup, modal)
  setDialogVisible(modal)
  if nodes.hudRoot then nodes.hudRoot:SetActive(not modal) end
  if nodes.actionBarRoot then nodes.actionBarRoot:SetActive(not modal and ShowActionBar ~= false) end
  if modal then
    cancelPointer()
    if nodes.radarPanel then nodes.radarPanel:SetActive(false) end
    if nodes.powerBarRoot then nodes.powerBarRoot:SetActive(false) end
    setText("npcNameText", dlg.title)
    setText("npcZoneBadge", dlg.zone)
    setText("npcBodyText", dlg.body)
    setText("opt1Label", dlg.options[1] and dlg.options[1].label or "")
    setText("opt2Label", dlg.options[2] and dlg.options[2].label or "")
    setText("opt3Label", dlg.options[3] and dlg.options[3].label or "")
    return
  end
  if kingdom then
    setText("stats", string.format("金币 %d", kingdom.coins))
    setText("crownsText", string.format("太阳金徽 %d/%d", kingdom.crowns, kingdom.totalCrowns))
    if ball.mode == "kingdom" then
      setText("speedText", string.format("速度 %.1f · 体力 %d", kingdom.speed, math.floor(kingdom.stamina)))
    else
      setText("speedText", string.format("速度 %.1f · 射门 +%d%%", kingdom.speed, math.floor((kingdom.shotBonus or 0.0) * 100 + 0.5)))
    end
  end

  if ball.mode == "kingdom" then
    if nodes.radarPanel then nodes.radarPanel:SetActive(false) end
    if nodes.powerBarRoot then nodes.powerBarRoot:SetActive(false) end
    setText("btnSwitchLabel", "切换视角 C")
    setText("btnPassLabel", "仔仔欢呼 G")
    setText("btnThroughLabel", "嘉年华舞 V")
    setText("btnCrossLabel", "打卡自拍 P")
    setText("btnToggleLabel", "返回球场 B")
    setText("btnInteractLabel", (dlg and dlg.nearestPrompt) and "NPC对话 E" or "购买/互动 E")
    setText("title", "MEXICO 2026 · 全景文化街区嘉年华")
    setText("score", string.format("%s  (LV.%d)", kingdom and kingdom.currentZoneName or "阿兹特克街区", kingdom and kingdom.level or 1))
    setText("mode", "街区探索 · 走近人物可对话")

  else
    -- Show PES 2D Tactical Radar in Match / Penalty / Training (hide only if NPC dialog is open)
    local showRadar = not (dlg and dlg.isOpen)
    if nodes.radarPanel then nodes.radarPanel:SetActive(showRadar) end
    setText("btnSwitchLabel", "光标切人 L")
    setText("btnPassLabel", "地面短传 Q")
    setText("btnThroughLabel", "妙传直塞 Z")
    setText("btnCrossLabel", "高球传中 X")
    setText("btnInteractLabel", (dlg and dlg.nearestNpc) and "NPC 对话" or "按住射门")
    setText("btnToggleLabel", "全景街区 B")

    local ctrlLabel = pes and pes.controlledLabel or "#10 仔仔(队长CF)"
    setText("title", "PES 2026 实况全队切人 · 当前受控: " .. ctrlLabel)
    local minutes = math.floor(ball.timeLeft / 60)
    local seconds = math.floor(ball.timeLeft % 60)
    setText("score", string.format("MEX %d : %d RIVAL   %02d:%02d", ball.home, ball.away, minutes, seconds))

    if ball.phase == "finished" then
      setText("mode", "终场 · R 重新开球")
    elseif ball.mode == "penalty" then
      setText("mode", string.format("点球决胜 · 第 %d/5 轮", ball.round))
    elseif ball.mode == "training" then
      setText("mode", string.format("射门训练 · 得分 %d", ball.award))
    else
      setText("mode", "11 对 11 · 正式比赛")
    end

    -- Update PES Shot Power Gauge Bar
    if nodes.powerBarRoot and pes then
      if pes.chargingShot and pes.shotCharge > 0.01 then
        nodes.powerBarRoot:SetActive(true)
        local pct = math.floor(pes.shotCharge * 100 + 0.5)
        setText("powerLabel", string.format("蓄力 %d%%", pct))
        if powerFillRect then
          powerFillRect.sizeDelta = UnityEngine.Vector2(math.max(8.0, powerFullWidth * pes.shotCharge), powerFullHeight)
        end
      else
        nodes.powerBarRoot:SetActive(false)
      end
    end

    -- Update 22-Player + Ball 2D PES Tactical Radar Blips!
    if showRadar and radarCenterBase and cup.players then
      setText("radarLabel", "点绿点切人 · " .. ctrlLabel)
      for i, key in ipairs(HOME_RADAR_KEYS) do
        local go = cup.players[key]
        if go and radarHomeRects[i] then
          local okP, p = pcall(function() return go.transform.position end)
          if okP and p then
            setRadarBlip(radarHomeRects[i], radarCenterBase, p.x, p.z)
            if pes and pes.controlledId == key and radarActiveRect and radarActiveBase then
              setRadarBlip(radarActiveRect, radarActiveBase, p.x, p.z)
            end
          end
        end
      end
      for i, key in ipairs(AWAY_RADAR_KEYS) do
        local go = cup.players[key]
        if go and radarAwayRects[i] then
          local okP, p = pcall(function() return go.transform.position end)
          if okP and p then
            setRadarBlip(radarAwayRects[i], radarCenterBase, p.x, p.z)
          end
        end
      end
      if cup.ballObject and radarBallRect then
        local bp = cup.ballObject.transform.position
        setRadarBlip(radarBallRect, radarCenterBase, bp.x, bp.z)
      end
    end
  end


end

function OnDisable() cancelPointer() end
function OnApplicationFocus(focus) if not focus then cancelPointer() end end
function OnDestroy()
  if dismissTrigger and dismissEntry then dismissTrigger.triggers:Remove(dismissEntry) end
  dismissTrigger, dismissEntry = nil, nil
  if radarTrigger and radarClick then radarTrigger.triggers:Remove(radarClick) end
  radarTrigger, radarClick = nil, nil
  cancelPointer()
  for _, entry in ipairs(pointerEntries) do trigger.triggers:Remove(entry) end
  pointerEntries = {}
  for _, item in ipairs(buttonListeners) do
    pcall(function() item.btn.onClick:RemoveListener(item.fn) end)
  end
  buttonListeners = {}
end

return {}
"""


WORLDCUP_KINGDOM_PES_LUA = """---@id 90c84a9a-1dc3-4317-bb7d-3de7ab3834f5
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
  shotTraining = 0.0,
  shopShotBonus = 0.0,
  shotBonus = 0.0,
  shotBoostRemaining = 0.0,
  discoveredCount = 0,
  currentZoneName = "阿兹特克中央球场",
  scorerQuestActive = false,
  scorerQuestDone = false,
  triviaDone = false,
  message = "",
  messageId = 0,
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
  {root = "kingdom-food", name = "牧人菠萝烤肉塔可 (Tacos al Pastor)", cost = 8, bonus = 1.4, shot = 0.10, duration = 50, xp = 8, x = 40, z = 110},
  {root = "kingdom-drink", name = "洛神花冰镇米浆 (Horchata & Jamaica)", cost = 12, bonus = 2.3, shot = 0.06, duration = 65, xp = 12, x = 40, z = 128},
  {root = "kingdom-feast", name = "El Tri 绿白红冠军战袍礼盒", cost = 20, bonus = 3.2, shot = 0.20, duration = 95, xp = 18, x = 40, z = 146},
  {root = "kingdom-drink-east", name = "坎昆青柠海风特饮", cost = 10, bonus = 2.0, shot = 0.08, duration = 60, xp = 10, x = 240, z = 128},
  {root = "kingdom-food-forest", name = "梅里达可可辣味玉米卷", cost = 6, bonus = 1.2, shot = 0.12, duration = 45, xp = 8, x = 128, z = 224},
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
local SHUTTLE_ORDER = { "pyramid", "trophy", "lucha", "xochimilco", "zocalo", "stadium" }
local shuttleIndex = 0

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
  Kingdom.messageId = Kingdom.messageId + 1
  Kingdom.messageUntil = UnityEngine.Time.time + (duration or 4.0)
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

local function refreshShotBonus()
  Kingdom.shotBonus = math.min(0.35, Kingdom.shotTraining + Kingdom.shopShotBonus)
end

function Kingdom.NextShuttle()
  shuttleIndex = shuttleIndex % #SHUTTLE_ORDER + 1
  return Kingdom.TeleportToStop(SHUTTLE_ORDER[shuttleIndex])
end

function Kingdom.Toggle()
  local cup = _G.FreshCup
  if not cup or not cup.ball then return end
  local target = cup.ball.mode == "kingdom" and "match" or "kingdom"
  cup.ball.SetMode(target)
  if target == "kingdom" then
    Kingdom.Notify("进入【墨西哥世界杯全景探索】！N 城铁跨区 · 走近 NPC 按 E 对话 · 吃喝收集提升回场数值", 5.0)
  else
    Kingdom.Notify(string.format("增益已带回球场：速度 %.1f · 射门 +%d%%！按 E 射门 · Q 传球", Kingdom.speed, math.floor(Kingdom.shotBonus * 100 + 0.5)), 4.0)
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
    local ground = baseY
    local hits = UnityEngine.Physics.RaycastAll(UnityEngine.Vector3(stop.x, baseY + 30.0, stop.z), UnityEngine.Vector3.down, 60.0)
    for i = 0, hits.Length - 1 do
      local hit = hits[i]
      local name = hit.collider.gameObject.name
      local actorPart = name:match("^fresh%-") or name:match("^district%-") or name:match("^local%-player") or name:match("^Player_") or name:match("^Avatar") or name:match("^ZAIZAI") or name:match("^Professional_")
      if not hit.collider.isTrigger and not actorPart and hit.point.y > ground and hit.point.y <= baseY + 6.5 then ground = hit.point.y end
    end
    local pos = UnityEngine.Vector3(stop.x, ground + 0.45, stop.z)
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
  Kingdom.shopShotBonus = math.max(Kingdom.shopShotBonus, shop.shot)
  Kingdom.shotBoostRemaining = math.max(Kingdom.shotBoostRemaining, shop.duration)
  refreshShotBonus()
  Kingdom.stamina = 100.0
  Kingdom.purchaseLog[#Kingdom.purchaseLog + 1] = {
    item = shop.name, cost = shop.cost, bonus = shop.bonus, shot = shop.shot,
    duration = shop.duration, time = clock,
  }
  if _G.FreshCup and _G.FreshCup.zaizai then
    _G.FreshCup.zaizai.TriggerCheer(1.8)
  end
  Kingdom.Notify(string.format("已享用【%s】！回场移速 +%.1f · 射门 +%d%% · 体力回满", shop.name, shop.bonus, math.floor(Kingdom.shotBonus * 100 + 0.5)), 5.0)
  UnityEngine.Debug.Log(string.format("KINGDOM_PURCHASE %s bonus=%.1f shot=%.2f", shop.name, shop.bonus, Kingdom.shotBonus))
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
  if Kingdom.shotBoostRemaining > 0 then
    Kingdom.shotBoostRemaining = math.max(0, Kingdom.shotBoostRemaining - dt)
    if Kingdom.shotBoostRemaining == 0 then
      Kingdom.shopShotBonus = 0.0
      refreshShotBonus()
    end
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

local nearbyShop = nil
local function updateHint(player)
  local found = nil
  for _, shop in ipairs(shops) do
    if distance(player, shop.x, shop.z) <= 4.5 then found = shop; break end
  end
  if found and found ~= nearbyShop then
    Kingdom.Notify("附近商铺 · " .. found.name .. " · " .. found.cost .. " 金币", 3.5)
  end
  nearbyShop = found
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

  if _G.FreshCup.ball and _G.FreshCup.ball.mode == "kingdom" and UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.N) then
    Kingdom.NextShuttle()
    return
  end

  for index, crown in ipairs(crowns) do
    if not crown.collected and distance(player, crown.x, crown.z) <= 2.4 then
      crown.collected = true
      Kingdom.crowns = Kingdom.crowns + 1
      Kingdom.coins = Kingdom.coins + 8
      Kingdom.xp = Kingdom.xp + 12
      Kingdom.shotTraining = math.min(0.14, Kingdom.shotTraining + 0.01)
      refreshShotBonus()
      Kingdom.collectionLog[#Kingdom.collectionLog + 1] = {index = index, time = clock, shotTraining = Kingdom.shotTraining}
      local object = medallionNodes[index] or self.gameObject.transform.parent:Find(crown.root)
      if object then object.gameObject:SetActive(false) end
      if _G.FreshCup and _G.FreshCup.zaizai then _G.FreshCup.zaizai.TriggerCheer(1.6) end
      Kingdom.Notify(string.format("拾取【太阳金徽 %d/14】！金币 +8 · 永久射门训练 +1%%（当前 +%d%%）", Kingdom.crowns, math.floor(Kingdom.shotTraining * 100 + 0.5)), 5.0)
      UnityEngine.Debug.Log(string.format("MEXICO_SUN_MEDALLION %d shotTraining=%.2f", index, Kingdom.shotTraining))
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
  else
    nearbyShop = nil
  end
end

function OnDestroy()
  restoreActorSpeed()
end

return Kingdom
"""


WORLDCUP_NPC_PES_LUA = """---@id 65c09f05-afad-4afd-8780-856cc63f00ce
---@referenceName worldcup_npc.lua
---@displayName 墨西哥世界杯NPC严格对话与行为系统
---@start
---@var InteractRadius:number=3.8
---@name 对话触发半径
---@var EnablePatrol:boolean=false
---@name 启用NPC巡逻（需要真实跑步动画）
---@end

local UnityEngine = CS.UnityEngine

-- Shared singleton Dialogue Manager across all 16 NPC instances
local function ensureDialogManager()
  _G.FreshCup = _G.FreshCup or {}
  if _G.FreshCup.npcDialog then return _G.FreshCup.npcDialog end

  local Profiles = {
    ["district-steward-01"] = {
      title = "卡洛斯主帅 · 墨西哥国家队战术教练",
      zone = "阿兹特克中圈迎宾点",
      greet = function(cup)
        local h = cup.ball and cup.ball.home or 0
        local a = cup.ball and cup.ball.away or 0
        return string.format("¡Hola 仔仔！欢迎来到阿兹特克圣殿！当前比分 %d:%d。记住：靠近足球按 E 劲射破门、按 Q 短传给队友、按 F 滑铲断球！准备好改写比分了吗？", h, a)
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

  function Manager.FindNearest()
    local best, distance = nil, math.huge
    local actor = CS.DouyinActorService.GetLocalActor()
    if actor then
      local p = actor.position
      for name, state in pairs(_G.FreshCup.npcStates or {}) do
        local d = math.sqrt((p.x-state.x)^2 + (p.z-state.z)^2)
        if math.abs(p.y-state.y) <= 2.5 and d <= state.radius and
          (d < distance or (d == distance and name < best)) then
          best, distance = name, d
        end
      end
    end
    Manager.nearestNpc, Manager.nearestDistance = best, distance
    Manager.nearestPrompt = best and ("附近可对话 · " .. Profiles[best].title) or nil
    return best
  end

  function Manager.Tick()
    Manager.FindNearest()
    if Manager.isOpen then
      if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.Alpha1) or UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.Keypad1) then
        Manager.SelectOption(1)
      elseif UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.Alpha2) or UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.Keypad2) then
        Manager.SelectOption(2)
      elseif UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.Alpha3) or UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.Keypad3) then
        Manager.SelectOption(3)
      elseif UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.Escape) then
        Manager.Close()
      end
    end
  end

  function Manager.TryInteractNearest(expected)
    if Manager.isOpen then return false end
    local nearest = Manager.FindNearest()
    if not nearest or (expected and expected ~= nearest) then return false end
    return Manager.Open(nearest)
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
local state, myName, interactionButton
local interactionEnabled = false

function OnLostFocus()
  if interactionButton then self:RemoveInteractorButton(interactionButton) end
  interactionButton = nil
end

function OnFocus()
  if not interactionEnabled or interactionButton then return end
  interactionButton = self:AddInteractorButton()
  if interactionButton then
    local label = interactionButton:GetComponentInChildren(typeof(UnityEngine.UI.Text), true)
    if label then label.text = "对话 · " .. state.title end
  end
end

function OnInteractorButtonClick(index)
  if index == 1 and interactionEnabled then ensureDialogManager().TryInteractNearest(myName) end
end

local function enableInteraction(enabled)
  if interactionEnabled == enabled then return end
  interactionEnabled = enabled
  if enabled then self:EnableInteraction() else OnLostFocus(); self:DisableInteraction() end
end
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
  myName = self.gameObject.name
  local profile = mgr.Profiles[myName]
  if not profile then return end
  state = {x=homeX, y=position.y, z=homeZ, title=profile.title,
    radius=tonumber(InteractRadius) or 3.8, role=steward and "steward" or "fan"}
  _G.FreshCup.npcStates[myName] = state
  if steward then
    self.transform.rotation = UnityEngine.Quaternion.Euler(0, 90, 0)
    playAnimation("Idle")
  end
end

function Update()
  local dt = math.min(UnityEngine.Time.deltaTime, 0.05)
  clock = clock + dt
  local mgr = ensureDialogManager()
  if not state then return end
  enableInteraction(mgr.nearestNpc == myName and not mgr.isOpen)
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
    elseif steward or EnablePatrol ~= true then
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
      if distance > 0.001 and playAnimation("Run") then
        local step = math.min(speed * dt, distance)
        self.transform.position = UnityEngine.Vector3(position.x + dx / distance * step, position.y, position.z + dz / distance * step)
        self.transform.rotation = UnityEngine.Quaternion.Euler(0, math.deg(math.atan(dx, dz)), 0)
      end
    end
  end

  local p = self.transform.position
  state.x, state.y, state.z = p.x, p.y, p.z
  state.animation, state.clock = currentAnimation, clock
end

function OnDestroy()
  enableInteraction(false)
  local cup = _G.FreshCup
  if state and cup and cup.npcStates and cup.npcStates[myName] == state then
    cup.npcStates[myName] = nil
    if cup.npcDialog.activeNpcName == myName then cup.npcDialog.Close() end
    cup.npcDialog.FindNearest()
  end
end

return {}
"""


def main() -> None:
    scripts_dir = mc.PREFAB_PATH / "scripts"
    assert scripts_dir.is_dir(), f"Missing scripts dir: {scripts_dir}"

    updates = {
        "fresh_ai.lua": FRESH_AI_PES_LUA,
        "fresh_ball.lua": FRESH_BALL_PES_LUA,
        "worldcup_camera.lua": WORLDCUP_CAMERA_PES_LUA,
        "worldcup_hud.lua": WORLDCUP_HUD_PES_LUA,
    }
    updates["worldcup_kingdom.lua"] = WORLDCUP_KINGDOM_PES_LUA
    updates["worldcup_npc.lua"] = WORLDCUP_NPC_PES_LUA
    for fname, src in updates.items():
        target = scripts_dir / fname
        target.write_text(src.strip() + "\n", encoding="utf-8")
        print(f"Installed PES script {fname}: {len(src.encode('utf-8'))} bytes")


if __name__ == "__main__":
    main()
