local UnityEngine = CS.UnityEngine
local Time = UnityEngine.Time
local CENTER = { x = 128.0, z = 128.0 }
local MODES = { "match", "penalty", "training" }
local Ball = { home = 0, away = 0, timeLeft = 90.0, phase = "kickoff", mode = "match", round = 1, award = 0 }
local body = nil
local groundY = 0.0
local kickDelay = 0.0
local resetDelay = 0.0
local hud = nil
local lastHud = ""
local moveX, moveZ, moving = 0.0, 0.0, false
local playerPlacementPending = true

local function getLocalActor()
  local ok, actor = pcall(function() return CS.DouyinActorService.GetLocalActor() end)
  return ok and actor or nil
end

local function sound(name)
  local cup = _G.FreshCup
  if cup and cup.audio then cup.audio.Play(name) end
end

local function updateHud()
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
    actor:StopMove()
    moving = false
    moveX, moveZ = 0.0, 0.0
    actor.position = Ball.mode == "kingdom"
      and UnityEngine.Vector3(58.0, groundY + 0.5, 128.0)
      or Ball.mode == "penalty"
      and UnityEngine.Vector3(138.0, groundY + 0.5, 128.0)
      or UnityEngine.Vector3(126.0, groundY + 0.5, 128.0)
    actor.rotation = UnityEngine.Quaternion.Euler(0, 90, 0)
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
  Ball.timeLeft = Ball.mode == "match" and 90.0 or Ball.mode == "penalty" and 60.0 or 45.0
  Ball.phase = "playing"
  resetDelay = 0.0
  if _G.FreshCup then
    _G.FreshCup.pendingPass = nil
    _G.FreshCup.lastTouch = nil
    _G.FreshCup.possession = nil
  end
  Ball.ResetPosition()
  sound("whistle")
  updateHud()
  UnityEngine.Debug.Log("WORLDCUP_RESTART " .. Ball.mode)
end

function Ball.CycleMode()
  local index = 1
  for i, mode in ipairs(MODES) do if mode == Ball.mode then index = i end end
  Ball.mode = MODES[index % #MODES + 1]
  Ball.Restart()
  UnityEngine.Debug.Log("WORLDCUP_MODE " .. Ball.mode)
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
  local audioOk, audioErr = pcall(function() sound("kick") end)
  if not audioOk then UnityEngine.Debug.LogWarning("WORLDCUP_KICK_AUDIO " .. tostring(audioErr)) end
  return true
end

function Ball.Save()
  if Ball.mode ~= "penalty" or resetDelay > 0 then return end
  sound("save")
  Ball.round = Ball.round + 1
  resetDelay = 1.2
  stopBody()
  if Ball.round > 5 then Ball.phase = "finished" end
  UnityEngine.Debug.Log("WORLDCUP_SAVE round=" .. Ball.round)
end

local function finishAttempt(scored)
  if scored then
    Ball.home = Ball.home + 1
    sound("goal")
  end
  Ball.round = Ball.round + 1
  resetDelay = 1.5
  stopBody()
  if Ball.round > 5 then Ball.phase = "finished" end
  UnityEngine.Debug.Log("WORLDCUP_PENALTY round=" .. Ball.round .. " scored=" .. tostring(scored))
end

local function distance2D(a, b)
  local dx, dz = a.x - b.x, a.z - b.z
  return math.sqrt(dx * dx + dz * dz)
end

local function manualKick(power, lift)
  local cup = _G.FreshCup
  local actor = nil
  local ok, localActor = pcall(function() return CS.DouyinActorService.GetLocalActor() end)
  if ok then actor = localActor end
  if not actor or Ball.phase ~= "playing" then return end
  local p, a = self.transform.position, actor.position
  local dx, dz = p.x - a.x, p.z - a.z
  if dx * dx + dz * dz > 6.25 then return end
  local direction = actor.rotation * UnityEngine.Vector3.forward
  if Ball.Kick(direction.x, direction.z, power, lift) then
    cup.lastTouch = "local-player"
    cup.possession = "home"
    cup.pendingPass = nil
    cup.playerInfo["local-player"] = {team = "home", role = "player"}
    cup.players["local-player"] = actor.gameObject
    UnityEngine.Debug.Log("WORLDCUP_MANUAL_KICK power=" .. power)
  end
end

local function manualPass()
  local cup = _G.FreshCup
  local ok, actor = pcall(function() return CS.DouyinActorService.GetLocalActor() end)
  if not ok or not actor or Ball.phase ~= "playing" then return end
  local ballPosition = self.transform.position
  local bestName, bestScore = nil, math.huge
  for name, object in pairs(cup.players or {}) do
    local info = cup.playerInfo[name]
    if info and info.team == "home" and name ~= "local-player" and info.role ~= "goalkeeper" then
      local target = object.transform.position
      local distance = math.sqrt((target.x - ballPosition.x) ^ 2 + (target.z - ballPosition.z) ^ 2)
      if distance < bestScore and distance < 35.0 then bestName, bestScore = name, distance end
    end
  end
  if not bestName then manualKick(3.8, 0.045) return end
  local target = cup.players[bestName].transform.position
  local dx, dz = target.x - ballPosition.x, target.z - ballPosition.z
  local distance = math.sqrt(dx * dx + dz * dz)
  if distance < 0.01 then return end
  local power = math.max(3.8, math.min(9.0, 3.0 + distance * 0.20))
  if Ball.Kick(dx / distance, dz / distance, power, 0.055) then
    cup.lastTouch = "local-player"
    cup.possession = "home"
    cup.playerInfo["local-player"] = {team = "home", role = "player"}
    cup.players["local-player"] = actor.gameObject
    cup.pendingPass = {from = "local-player", target = bestName, team = "home", expires = Time.time + 8.0}
    UnityEngine.Debug.Log("WORLDCUP_LOCAL_PASS target=" .. bestName)
  end
end

local function manualTackle()
  local cup = _G.FreshCup
  local ok, actor = pcall(function() return CS.DouyinActorService.GetLocalActor() end)
  if not ok or not actor or Ball.phase ~= "playing" then return end
  if cup.nextTackleTime and Time.time < cup.nextTackleTime then return end
  local ownerName = cup.lastTouch
  local ownerInfo = ownerName and cup.playerInfo[ownerName]
  if not ownerName or ownerName == "local-player" or not ownerInfo or ownerInfo.team == "home" then return end
  local owner = cup.players[ownerName]
  if not owner then return end
  local ballPosition = self.transform.position
  if distance2D(actor.position, ballPosition) > 3.0 or distance2D(owner.transform.position, ballPosition) > 3.0 then return end
  local direction = actor.rotation * UnityEngine.Vector3.forward
  if Ball.Kick(direction.x, direction.z, 5.2, 0.06) then
    cup.lastTouch = "local-player"
    cup.possession = "home"
    cup.pendingPass = nil
    cup.nextTackleTime = Time.time + 1.0
    cup.playerInfo["local-player"] = {team = "home", role = "player"}
    cup.players["local-player"] = actor.gameObject
    UnityEngine.Debug.Log("WORLDCUP_LOCAL_TACKLE " .. ownerName)
  end
end

local function updateLocalMovement(dt)
  local cup = _G.FreshCup
  local broadcast = not cup or cup.broadcastEnabled ~= false
  local x = (UnityEngine.Input.GetKey(UnityEngine.KeyCode.D) and 1 or 0) -
    (UnityEngine.Input.GetKey(UnityEngine.KeyCode.A) and 1 or 0)
  local z = (UnityEngine.Input.GetKey(UnityEngine.KeyCode.W) and 1 or 0) -
    (UnityEngine.Input.GetKey(UnityEngine.KeyCode.S) and 1 or 0)
  if cup then cup.localMoveInput = {x = x, z = z, broadcast = broadcast, moving = moving} end
  if not broadcast or x == 0 and z == 0 then
    if moving then
      local actor = getLocalActor()
      if actor then actor:StopMove() end
      moving = false
      moveX, moveZ = 0.0, 0.0
    end
    return
  end
  local actor = getLocalActor()
  if not actor or not actor:CanMove() then return end
  local position = actor.position
  local sprinting = UnityEngine.Input.GetKey(UnityEngine.KeyCode.LeftShift) or UnityEngine.Input.GetKey(UnityEngine.KeyCode.RightShift)
  local speed = sprinting and 6.4 or 4.0
  local minX, maxX, minZ, maxZ = 70.0, 186.0, 88.0, 168.0
  if cup and cup.ball.mode == "kingdom" then
    speed = cup.kingdom and cup.kingdom.speed or 4.0
    if cup.kingdom and cup.kingdom.sprinting then speed = speed * 1.35 end
    minX, maxX, minZ, maxZ = 4.0, 252.0, 4.0, 252.0
  end
  actor.position = UnityEngine.Vector3(
    math.max(minX, math.min(maxX, position.x + x * speed * dt)),
    position.y,
    math.max(minZ, math.min(maxZ, position.z + z * speed * dt)))
  actor.rotation = UnityEngine.Quaternion.Euler(0, math.deg(math.atan(x, z)), 0)
  moveX, moveZ, moving = x, z, true
end

function Start()
  _G.FreshCup = _G.FreshCup or {}
  _G.FreshCup.ball = Ball
  _G.FreshCup.ballObject = self.gameObject
  groundY = self.transform.position.y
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
  updateLocalMovement(dt)
  if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.B) and _G.FreshCup.kingdom then
    _G.FreshCup.kingdom.Toggle()
  end
  if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.M) then Ball.CycleMode() end
  if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.R) then Ball.Restart() end
  if Ball.mode ~= "kingdom" then
    if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.E) then manualKick(10.0, 0.16) end
    if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.Q) then manualPass() end
    if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.F) then manualTackle() end
  end
  if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.T) then
    if _G.FreshCup and _G.FreshCup.weather then _G.FreshCup.weather.Cycle() end
  end
  if Ball.mode == "kingdom" then
    updateHud()
    return
  end
  if Ball.phase == "finished" then
    updateHud()
    return
  end
  if resetDelay > 0 then
    resetDelay = math.max(0, resetDelay - dt)
    if resetDelay == 0 then Ball.ResetPosition() end
    updateHud()
    return
  end
  Ball.timeLeft = math.max(0, Ball.timeLeft - dt)
  if Ball.timeLeft == 0 then
    Ball.phase = "finished"
    sound("whistle")
    updateHud()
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
      resetDelay = 1.5
      stopBody()
      UnityEngine.Debug.Log("WORLDCUP_SCORE home=" .. Ball.home .. " away=" .. Ball.away)
    elseif math.abs(p.x - 128.0) > 62 or math.abs(p.z - 128.0) > 43 then
      resetDelay = 1.0
      stopBody()
    end
  end
  updateHud()
end

function OnDisable()
  if moving then
    local actor = getLocalActor()
    if actor then actor:StopMove() end
    moving = false
    moveX, moveZ = 0.0, 0.0
  end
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
  kickDelay = 0.3
  Ball.Kick(dx, dz, Ball.mode == "penalty" and 8.5 or 5.5)
  UnityEngine.Debug.Log("WORLDCUP_KICK local")
end

return Ball
