local UnityEngine = CS.UnityEngine
local Time = UnityEngine.Time
local AI = {}
local team = "away"
local attack = -1.0
local role = "midfield"
local homeX, homeZ = 0.0, 0.0
local speed = 5.4
local baseSpeed = 5.4
local cooldown = 0.0
local goalkeeper = false
local loggedUpdate = false
local ugcAnimator = nil
local unityAnimator = nil
local currentAnimation = nil
local animationClock = 0.0
local nextAnimationAttempt = 0.0
local kickRemaining = 0.0
local pendingKick = nil
local pendingTackle = nil
local pendingSave = nil

local function playAnimation(name)
  if currentAnimation == name or animationClock < nextAnimationAttempt then return currentAnimation == name end
  nextAnimationAttempt = animationClock + 0.25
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
    _G.FreshCup.animationStates[self.gameObject.name] = name
    UnityEngine.Debug.Log("WORLDCUP_ANIMATION " .. self.gameObject.name .. " " .. name)
    return true
  end
  return false
end

local function moveToward(x, z, dt)
  local p = self.transform.position
  local dx, dz = x - p.x, z - p.z
  local distance = math.sqrt(dx * dx + dz * dz)
  if kickRemaining <= 0 then playAnimation(distance > 0.08 and "Run" or "Idle") end
  if distance > 0.08 then
    local step = math.min(speed * dt, distance)
    local nextX, nextZ = p.x + dx / distance * step, p.z + dz / distance * step
    local cup = _G.FreshCup
    if cup and cup.players then
      for name, object in pairs(cup.players) do
        if name ~= self.gameObject.name then
          local other = object.transform.position
          local ox, oz = nextX - other.x, nextZ - other.z
          local separation = math.sqrt(ox * ox + oz * oz)
          if separation < 0.7 then
            local push = 0.7 - separation
            if separation > 0.001 then
              nextX, nextZ = nextX + ox / separation * push, nextZ + oz / separation * push
            else
              nextX = nextX + (name < self.gameObject.name and 0.02 or -0.02)
            end
          end
        end
      end
    end
    self.transform.position = UnityEngine.Vector3(nextX, p.y, nextZ)
    self.transform.rotation = UnityEngine.Quaternion.Euler(0, math.deg(math.atan(dx, dz)), 0)
  end
  return distance
end

local function distance2D(a, b)
  local dx, dz = a.x - b.x, a.z - b.z
  return math.sqrt(dx * dx + dz * dz)
end

local function updateChasers(cup)
  if cup.chaserUpdate and animationClock < cup.chaserUpdate then return end
  cup.chaserUpdate = animationClock + 0.25
  cup.chasers = cup.chasers or {}
  cup.pressure = cup.pressure or {}
  local ballPosition = cup.ballObject.transform.position
  if cup.pendingPass and animationClock > cup.pendingPass.expires then cup.pendingPass = nil end
  local owner = cup.lastTouch and cup.players[cup.lastTouch] or nil
  for _, side in ipairs({"home", "away"}) do
    local bestName, secondName, bestDistance, secondDistance = nil, nil, math.huge, math.huge
    for name, object in pairs(cup.players) do
      local info = cup.playerInfo[name]
      if info and info.team == side and info.role ~= "goalkeeper" then
        local distance = distance2D(object.transform.position, ballPosition)
        if distance < bestDistance then
          secondName, secondDistance = bestName, bestDistance
          bestName, bestDistance = name, distance
        elseif distance < secondDistance then
          secondName, secondDistance = name, distance
        end
      end
    end
    if cup.pendingPass and cup.pendingPass.team == side then bestName = cup.pendingPass.target end
    cup.chasers[side] = bestName
    if owner and cup.playerInfo[cup.lastTouch].team ~= side and owner.transform.position then
      cup.pressure[side] = distance2D(owner.transform.position, ballPosition) < 3.0 and secondName or nil
    else
      cup.pressure[side] = nil
    end
  end
end

local function nearestOpponentDistance(cup, x, z)
  local nearest = math.huge
  for name, object in pairs(cup.players) do
    local info = cup.playerInfo[name]
    if info and info.team ~= team then
      local p = object.transform.position
      local dx, dz = p.x - x, p.z - z
      nearest = math.min(nearest, math.sqrt(dx * dx + dz * dz))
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
    if info and info.team ~= team then
      local p = object.transform.position
      local t = math.max(0.0, math.min(1.0, ((p.x - fromX) * dx + (p.z - fromZ) * dz) / length2))
      local px, pz = fromX + dx * t, fromZ + dz * t
      nearest = math.min(nearest, math.sqrt((p.x - px) ^ 2 + (p.z - pz) ^ 2))
    end
  end
  return nearest
end

local function performKick(cup, ball, kick)
  local ok, kicked, detail = pcall(function() return ball.Kick(kick.dirX, kick.dirZ, kick.power, kick.lift) end)
  if ok and kicked then
    cup.possession = team
    cup.lastTouch = self.gameObject.name
    cup.pendingPass = nil
    if kick.action == "pass" then
      cup.pendingPass = {from = self.gameObject.name, target = kick.target, team = team, expires = animationClock + 8.0}
      cup.passLog = cup.passLog or {}
      cup.passLog[#cup.passLog + 1] = {from = self.gameObject.name, to = kick.target, time = animationClock}
      if #cup.passLog > 20 then table.remove(cup.passLog, 1) end
    end
    UnityEngine.Debug.Log("WORLDCUP_AI_" .. string.upper(kick.action) .. " " .. self.gameObject.name .. " target=" .. tostring(kick.target))
  elseif not ok or detail then
    UnityEngine.Debug.LogError("WORLDCUP_AI_KICK_ERROR " .. self.gameObject.name .. " " .. tostring(detail or kicked))
  end
  cup.kickDiagnostics = cup.kickDiagnostics or {}
  cup.kickDiagnostics[self.gameObject.name] = {
    accepted = ok and kicked == true, action = kick.action, target = kick.target,
    role = role, distance = kick.distance, pressure = kick.pressure,
    time = animationClock, error = not ok and tostring(kicked) or not kicked and tostring(detail) or nil,
  }
  cooldown = kick.action == "dribble" and 0.55 or goalkeeper and 2.2 or 0.85
end

local function scheduleKick(cup, kick, animationName)
  pendingKick = kick
  pendingKick.contact = 0.18
  kickRemaining = 0.67
  nextAnimationAttempt = 0.0
  playAnimation(animationName or "Kick")
end

local function receivePass(cup, ballDistance)
  local pass = cup.pendingPass
  if not pass or pass.target ~= self.gameObject.name or ballDistance > 2.8 then return false end
  local body = cup.ballObject:GetComponent(typeof(UnityEngine.Rigidbody))
  if not body or body.velocity.magnitude > 20.0 then return false end
  local speed = body.velocity.magnitude
  if speed > 3.0 then body.velocity = body.velocity / speed * 3.0 end
  body.angularVelocity = UnityEngine.Vector3.zero
  cup.lastTouch = self.gameObject.name
  cup.possession = team
  cup.pendingPass = nil
  cup.passReceiveLog = cup.passReceiveLog or {}
  cup.passReceiveLog[#cup.passReceiveLog + 1] = {from = pass.from, to = self.gameObject.name, time = animationClock}
  if #cup.passReceiveLog > 20 then table.remove(cup.passReceiveLog, 1) end
  cooldown = 0.3
  UnityEngine.Debug.Log("WORLDCUP_RECEIVE " .. pass.from .. " -> " .. self.gameObject.name)
  return true
end

local function resolveTackle(cup, ball, ballDistance)
  if pendingTackle or cup.nextTackleTime and animationClock < cup.nextTackleTime then return false end
  if cup.nextKickTime and animationClock < cup.nextKickTime then return false end
  local ownerName = cup.lastTouch
  if not ownerName or ownerName == self.gameObject.name then return false end
  local ownerInfo = cup.playerInfo[ownerName]
  if not ownerInfo or ownerInfo.team == team then return false end
  local owner = cup.players[ownerName]
  if not owner or ballDistance > 2.1 or distance2D(owner.transform.position, cup.ballObject.transform.position) > 3.0 then return false end
  local a, b = self.transform.position, owner.transform.position
  local dx, dz = b.x - a.x, b.z - a.z
  local distance = math.sqrt(dx * dx + dz * dz)
  if distance > 2.5 then return false end
  local dirX, dirZ = attack, 0.0
  if distance > 0.01 then dirX, dirZ = dx / distance, dz / distance end
  pendingTackle = {
    contact = 0.25, dirX = dirX, dirZ = dirZ, ownerName = ownerName,
    power = math.max(2.4, 4.6 - distance * 0.55),
  }
  cup.nextTackleTime = animationClock + 1.2
  cup.nextKickTime = animationClock + 0.65
  kickRemaining = 0.9
  nextAnimationAttempt = 0.0
  playAnimation("SlideTackle")
  cooldown = 1.0
  return true
end

local function kickDecision(cup, ball, distance)
  if pendingKick or cup.nextKickTime and animationClock < cup.nextKickTime then return end
  cup.nextKickTime = animationClock + 0.32
  local action = "dribble"
  local target = nil
  local ballPosition = cup.ballObject.transform.position
  local dirX, dirZ = attack, (128.0 - ballPosition.z) * 0.04
  local power = 1.35
  local lift = 0.025
  local pressure = nearestOpponentDistance(cup, self.transform.position.x, self.transform.position.z)
  local bestScore = 0.0
  for name, object in pairs(cup.players) do
    local info = cup.playerInfo[name]
    if info and info.team == team and name ~= self.gameObject.name and info.role ~= "goalkeeper" then
      local position = object.transform.position
      local estimatedDistance = distance2D(position, ballPosition)
      local lead = math.min(4.0, estimatedDistance * 0.18)
      local targetX, targetZ = position.x + attack * lead, position.z
      local dx, dz = targetX - ballPosition.x, targetZ - ballPosition.z
      local passDistance = math.sqrt(dx * dx + dz * dz)
      local advance = (targetX - ballPosition.x) * attack
      local open = nearestOpponentDistance(cup, targetX, targetZ)
      local lane = passLaneClearance(cup, ballPosition.x, ballPosition.z, targetX, targetZ)
      local score = advance * 0.6 + math.min(open, 14.0) * 0.45 + math.min(lane, 12.0) * 0.55 - passDistance * 0.08
      if passDistance > 6.0 and passDistance < 38.0 and lane > 1.1 and score > bestScore then
        bestScore = score
        target = name
        dirX, dirZ = dx / passDistance, dz / passDistance
        power = math.max(3.8, math.min(9.0, 3.0 + passDistance * 0.20))
      end
    end
  end
  if target and (pressure < 10.0 or goalkeeper or bestScore > 4.5) then
    action = "pass"
    lift = 0.055
  elseif not goalkeeper and ((attack > 0 and ballPosition.x > 153.0) or (attack < 0 and ballPosition.x < 103.0)) then
    action = "shoot"
    target = nil
    local goalX = attack > 0 and 181.0 or 75.0
    local goalZ = math.max(125.0, math.min(131.0, ballPosition.z + (homeZ - 128.0) * 0.06))
    local dx, dz = goalX - ballPosition.x, goalZ - ballPosition.z
    local length = math.sqrt(dx * dx + dz * dz)
    dirX, dirZ = dx / length, dz / length
    power = 11.0
    lift = 0.14
  elseif goalkeeper then
    action = "clear"
    power = 10.0
    lift = 0.28
  end
  local animationName = ballPosition.y > 1.1 and action == "shoot" and "Header" or "Kick"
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
  baseSpeed = goalkeeper and 4.8 or role == "forward" and 6.2 or role == "midfield" and 5.7 or 5.4
  speed = baseSpeed
  _G.FreshCup = _G.FreshCup or {}
  _G.FreshCup.players = _G.FreshCup.players or {}
  _G.FreshCup.players[name] = self.gameObject
  _G.FreshCup.playerInfo = _G.FreshCup.playerInfo or {}
  _G.FreshCup.playerInfo[name] = {team = team, role = role, homeX = homeX, homeZ = homeZ, index = index}
  _G.FreshCup.animationStates = _G.FreshCup.animationStates or {}
  _G.FreshCup.resetters = _G.FreshCup.resetters or {}
  _G.FreshCup.resetters[name] = function()
    if _G.FreshCup.ball and _G.FreshCup.ball.mode == "penalty" then
      if goalkeeper and team == "away" then
        self.transform.position = UnityEngine.Vector3(179.0, p.y, 128.0)
      else
        self.transform.position = UnityEngine.Vector3(homeX, p.y, homeZ < 128 and 78.0 or 178.0)
      end
    else
      self.transform.position = UnityEngine.Vector3(homeX, p.y, homeZ)
    end
    cooldown = 0.5
    kickRemaining = 0.0
    pendingKick = nil
    pendingTackle = nil
    pendingSave = nil
    nextAnimationAttempt = 0.0
    playAnimation("Idle")
  end
  playAnimation("Idle")
  UnityEngine.Debug.Log("WORLDCUP_AI started " .. name .. " role=" .. role)
end

function Update()
  local dt = math.min(Time.deltaTime, 0.05)
  animationClock = animationClock + dt
  cooldown = math.max(0, cooldown - dt)
  if kickRemaining > 0 then
    kickRemaining = math.max(0, kickRemaining - dt)
    if kickRemaining == 0 then
      currentAnimation = nil
      nextAnimationAttempt = 0.0
      playAnimation("Idle")
    end
  end
  local cup = _G.FreshCup
  local ballObject = cup and cup.ballObject
  local ball = cup and cup.ball
  if cup and cup.goalSequence and animationClock < cup.goalSequence then
    nextAnimationAttempt = 0.0
    playAnimation("Celebrate")
    return
  end
  if pendingSave then
    pendingSave.contact = pendingSave.contact - dt
    if pendingSave.contact <= 0 then
      pendingSave = nil
      if ball and ball.mode == "penalty" then
        ball.Save()
      elseif ball then
        performKick(cup, ball, {action = "clear", dirX = attack, dirZ = 0.0, power = 10.0, lift = 0.28})
      end
    end
    return
  end
  if pendingTackle then
    pendingTackle.contact = pendingTackle.contact - dt
    if pendingTackle.contact <= 0 then
      local tackle = pendingTackle
      pendingTackle = nil
      local ok, kicked = pcall(function() return ball.Kick(tackle.dirX, tackle.dirZ, tackle.power, 0.08) end)
      if ok and kicked then
        cup.lastTouch = self.gameObject.name
        cup.possession = team
        cup.pendingPass = nil
        cup.tackleLog = cup.tackleLog or {}
        cup.tackleLog[#cup.tackleLog + 1] = {from = tackle.ownerName, to = self.gameObject.name, time = animationClock}
        if #cup.tackleLog > 20 then table.remove(cup.tackleLog, 1) end
        UnityEngine.Debug.Log("WORLDCUP_TACKLE " .. tackle.ownerName .. " -> " .. self.gameObject.name)
      end
    end
    return
  end
  if pendingKick then
    pendingKick.contact = pendingKick.contact - dt
    if pendingKick.contact <= 0 then
      local kick = pendingKick
      pendingKick = nil
      performKick(cup, ball, kick)
    end
    return
  end
  if not loggedUpdate then
    loggedUpdate = true
    UnityEngine.Debug.Log("WORLDCUP_AI update " .. self.gameObject.name ..
      " phase=" .. tostring(ball and ball.phase) .. " ballObject=" .. tostring(ballObject ~= nil))
  end
  if not ballObject or not ball or ball.phase ~= "playing" then
    if kickRemaining <= 0 then playAnimation("Idle") end
    return
  end
  local p = ballObject.transform.position
  local ballDistance = distance2D(self.transform.position, p)
  if goalkeeper and ballDistance < 1.7 and cooldown <= 0 then
    local body = ballObject:GetComponent(typeof(UnityEngine.Rigidbody))
    if body and body.velocity.magnitude > 2.0 then
      pendingSave = {contact = 0.18}
      kickRemaining = 0.9
      nextAnimationAttempt = 0.0
      playAnimation("GoalkeeperDive")
      cooldown = 1.2
      return
    end
  end
  if ball.mode == "penalty" then
    if not goalkeeper or team ~= "away" then
      if kickRemaining <= 0 then playAnimation("Idle") end
      return
    end
    speed = 6.5
    local targetZ = math.max(124.4, math.min(131.6, p.z))
    moveToward(179.0, targetZ, dt)
    local current = self.transform.position
    local dx, dz = p.x - current.x, p.z - current.z
    if p.x > 176.5 and dx * dx + dz * dz < 1.7 and cooldown <= 0 then
      pendingSave = {contact = 0.18}
      kickRemaining = 0.9
      nextAnimationAttempt = 0.0
      playAnimation("GoalkeeperDive")
      cooldown = 1.2
    end
    return
  elseif ball.mode == "training" or ball.mode == "kingdom" then
    if kickRemaining <= 0 then playAnimation("Idle") end
    return
  end
  speed = cup.pendingPass and cup.pendingPass.target == self.gameObject.name and 7.2 or baseSpeed
  updateChasers(cup)
  local owner = cup.lastTouch and cup.players[cup.lastTouch] or nil
  local ownerInfo = cup.lastTouch and cup.playerInfo[cup.lastTouch] or nil
  local ownerHasBall = owner and ownerInfo and ownerInfo.team ~= team and distance2D(owner.transform.position, p) < 2.4
  local pressureTarget = ownerHasBall and cup.pressure[team] == self.gameObject.name
  local distance = 0.0
  if goalkeeper then
    local dx, dz = p.x - homeX, p.z - homeZ
    if dx * dx + dz * dz < 81.0 then
      distance = moveToward(p.x, math.max(124.5, math.min(131.5, p.z)), dt)
    else
      distance = moveToward(homeX, math.max(124.5, math.min(131.5, p.z)), dt)
    end
  elseif cup.chasers[team] == self.gameObject.name then
    if cup.lastTouch == self.gameObject.name and ballDistance < 1.8 and not cup.pendingPass then
      distance = moveToward(self.transform.position.x + attack * 3.0, homeZ, dt)
    else
      if cup.pendingPass and cup.pendingPass.target == self.gameObject.name then
        local body = ballObject:GetComponent(typeof(UnityEngine.Rigidbody))
        local velocity = body and body.velocity or UnityEngine.Vector3.zero
        distance = moveToward(p.x + velocity.x * 0.35, p.z + velocity.z * 0.35, dt)
      else
        distance = moveToward(p.x, p.z, dt)
      end
    end
  elseif pressureTarget then
    local target = owner.transform.position
    distance = moveToward(target.x + attack * 0.8, target.z, dt)
  else
    local shiftX = math.max(-14.0, math.min(14.0, (p.x - 128.0) * 0.38))
    local shiftZ = math.max(-8.0, math.min(8.0, (p.z - 128.0) * 0.32))
    local roleOffset = role == "defender" and -attack * 3.0 or role == "forward" and attack * 6.0 or 0.0
    distance = moveToward(homeX + shiftX + roleOffset, homeZ + shiftZ, dt)
  end
  cup.aiDiagnostics = cup.aiDiagnostics or {}
  cup.aiDiagnostics[self.gameObject.name] = {
    distance = ballDistance,
    targetDistance = distance,
    cooldown = cooldown,
    phase = ball.phase,
    role = role,
    chaser = cup.chasers[team] == self.gameObject.name,
    pressing = pressureTarget,
  }
  if receivePass(cup, ballDistance) then return end
  if resolveTackle(cup, ball, ballDistance) then return end
  local allowedToKick = cup.chasers[team] == self.gameObject.name or goalkeeper
  if cup.pendingPass and cup.pendingPass.team == team and cup.pendingPass.target ~= self.gameObject.name then
    allowedToKick = false
  end
  if ballDistance <= 1.45 and cooldown <= 0 and allowedToKick then
    kickDecision(cup, ball, ballDistance)
  end
end

return AI
