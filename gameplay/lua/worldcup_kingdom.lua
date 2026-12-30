local UnityEngine = CS.UnityEngine
local Kingdom = {
  coins = 30,
  xp = 0,
  crowns = 0,
  totalCrowns = 12,
  totalZones = 14,
  level = 1,
  speed = 4.0,
  stamina = 100.0,
  sprinting = false,
  speedBonus = 0.0,
  boostRemaining = 0.0,
  discoveredCount = 0,
  message = "B 返回球场，探索十四个区域",
  messageUntil = 0.0,
  purchaseLog = {},
  collectionLog = {},
  discoveryLog = {},
}
local clock = 0.0
local shops = {
  {root = "kingdom-food", name = "王国三明治", cost = 8, bonus = 1.2, duration = 45, xp = 5, x = 40, z = 110},
  {root = "kingdom-drink", name = "能量饮料", cost = 12, bonus = 2.2, duration = 60, xp = 8, x = 40, z = 128},
  {root = "kingdom-feast", name = "冠军套餐", cost = 20, bonus = 3.0, duration = 90, xp = 12, x = 40, z = 146},
  {root = "kingdom-drink-east", name = "东境能量饮料", cost = 10, bonus = 2.0, duration = 60, xp = 8, x = 240, z = 128},
  {root = "kingdom-food-forest", name = "森林三明治", cost = 6, bonus = 1.0, duration = 45, xp = 5, x = 128, z = 224},
}
local zones = {
  {id = "market", name = "王城集市", x = 40, z = 128},
  {id = "lake", name = "湖畔村镇", x = 128, z = 32},
  {id = "forest", name = "森林营地", x = 128, z = 224},
  {id = "training", name = "训练花园", x = 216, z = 128},
  {id = "lookout", name = "王国观景台", x = 32, z = 32},
  {id = "obstacle", name = "障碍训练区", x = 216, z = 224},
  {id = "north-gate", name = "北境山门", x = 128, z = 16},
  {id = "west-meadow", name = "西野花田", x = 16, z = 128},
  {id = "east-post", name = "东境驿站", x = 240, z = 128},
  {id = "south-gate", name = "南国门", x = 128, z = 240},
  {id = "northeast-windmill", name = "东北风车", x = 232, z = 24},
  {id = "northwest-tower", name = "西北古塔", x = 24, z = 24},
  {id = "southeast-dock", name = "东南码头", x = 232, z = 232},
  {id = "southwest-camp", name = "西南营地", x = 24, z = 232},
}
local crowns = {
  {x = 24, z = 148}, {x = 146, z = 40}, {x = 110, z = 236},
  {x = 232, z = 144}, {x = 28, z = 44}, {x = 224, z = 232},
  {x = 136, z = 16}, {x = 16, z = 136}, {x = 240, z = 120}, {x = 120, z = 240},
  {x = 232, z = 32}, {x = 24, z = 32}, {x = 232, z = 224}, {x = 24, z = 224},
}
local discovered = {}

local function actor()
  local ok, value = pcall(function() return CS.DouyinActorService.GetLocalActor() end)
  return ok and value or nil
end

local function distance(a, x, z)
  local dx, dz = a.x - x, a.z - z
  return math.sqrt(dx * dx + dz * dz)
end

local function notify(text, duration)
  Kingdom.message = text
  Kingdom.messageUntil = clock + (duration or 4.0)
end

function Kingdom.Toggle()
  local cup = _G.FreshCup
  if not cup or not cup.ball then return end
  cup.ball.mode = cup.ball.mode == "kingdom" and "match" or "kingdom"
  cup.ball.Restart()
  UnityEngine.Debug.Log("KINGDOM_MODE " .. cup.ball.mode)
end

local function buy(player)
  local nearest, nearestDistance = nil, math.huge
  for _, shop in ipairs(shops) do
    local d = distance(player, shop.x, shop.z)
    if d < nearestDistance then nearest, nearestDistance = shop, d end
  end
  if not nearest or nearestDistance > 3.2 then
    notify("靠近商铺按 E 购买，继续探索寻找王冠")
    return false
  end
  if Kingdom.coins < nearest.cost then
    notify("金币不足：发现区域和收集王冠可获得金币")
    return false
  end
  Kingdom.coins = Kingdom.coins - nearest.cost
  Kingdom.xp = Kingdom.xp + nearest.xp
  Kingdom.speedBonus = math.max(Kingdom.speedBonus, nearest.bonus)
  Kingdom.boostRemaining = math.max(Kingdom.boostRemaining, nearest.duration)
  Kingdom.stamina = 100.0
  Kingdom.purchaseLog[#Kingdom.purchaseLog + 1] = {
    item = nearest.name, cost = nearest.cost, bonus = nearest.bonus,
    duration = nearest.duration, time = clock,
  }
  notify(nearest.name .. " 已购买：速度提升，体力恢复", 5.0)
  UnityEngine.Debug.Log("KINGDOM_PURCHASE " .. nearest.name .. " bonus=" .. nearest.bonus)
  return true
end

local function updateStats(dt)
  if Kingdom.boostRemaining > 0 then
    Kingdom.boostRemaining = math.max(0, Kingdom.boostRemaining - dt)
    if Kingdom.boostRemaining == 0 then Kingdom.speedBonus = 0.0 end
  end
  Kingdom.level = 1 + math.floor(Kingdom.xp / 40)
  local levelBonus = math.min(1.0, (Kingdom.level - 1) * 0.25)
  Kingdom.speed = 4.0 + levelBonus + Kingdom.speedBonus
  local cup = _G.FreshCup
  local moving = cup and cup.localMoveInput and cup.localMoveInput.moving
  Kingdom.sprinting = cup and cup.ball.mode == "kingdom" and moving and
    (UnityEngine.Input.GetKey(UnityEngine.KeyCode.LeftShift) or
    UnityEngine.Input.GetKey(UnityEngine.KeyCode.RightShift)) and Kingdom.stamina > 0
  if Kingdom.sprinting then
    Kingdom.stamina = math.max(0, Kingdom.stamina - dt * 18.0)
  else
    Kingdom.stamina = math.min(100.0, Kingdom.stamina + dt * 9.0)
  end
end

local function updateHint(player)
  if clock < Kingdom.messageUntil then return end
  for _, shop in ipairs(shops) do
    if distance(player, shop.x, shop.z) <= 3.2 then
      Kingdom.message = "E 购买 " .. shop.name .. " · " .. shop.cost .. " 金币"
      return
    end
  end
  Kingdom.message = "B 返回球场 · 探索十四个区域 · E 购买"
end

function Start()
  _G.FreshCup = _G.FreshCup or {}
  _G.FreshCup.kingdom = Kingdom
  for index = 1, #crowns do
    crowns[index].root = "kingdom-crown-" .. index
  end
  UnityEngine.Debug.Log("KINGDOM_READY shops=5 crowns=12 zones=14")
end

function Update()
  local dt = math.min(UnityEngine.Time.deltaTime, 0.05)
  clock = clock + dt
  updateStats(dt)
  local cup = _G.FreshCup
  if not cup or cup.ball.mode ~= "kingdom" then return end
  local playerActor = actor()
  if not playerActor then return end
  local player = playerActor.position
  if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.E) then buy(player) end
  for index, crown in ipairs(crowns) do
    if not crown.collected and distance(player, crown.x, crown.z) <= 2.0 then
      crown.collected = true
      Kingdom.crowns = Kingdom.crowns + 1
      Kingdom.coins = Kingdom.coins + 5
      Kingdom.xp = Kingdom.xp + 10
      Kingdom.collectionLog[#Kingdom.collectionLog + 1] = {index = index, time = clock}
      local object = self.gameObject.transform.parent:Find(crown.root)
      if object then object:SetActive(false) end
      notify("获得王冠 " .. Kingdom.crowns .. "/" .. Kingdom.totalCrowns .. "：金币 +5，经验 +10", 5.0)
      UnityEngine.Debug.Log("KINGDOM_CROWN " .. index)
    end
  end
  for _, zone in ipairs(zones) do
    if not discovered[zone.id] and distance(player, zone.x, zone.z) <= 8.0 then
      discovered[zone.id] = true
      Kingdom.discoveredCount = Kingdom.discoveredCount + 1
      Kingdom.coins = Kingdom.coins + 8
      Kingdom.xp = Kingdom.xp + 10
      Kingdom.discoveryLog[#Kingdom.discoveryLog + 1] = {zone = zone.id, time = clock}
      notify("发现 " .. zone.name .. "：金币 +8，经验 +10", 5.0)
      UnityEngine.Debug.Log("KINGDOM_DISCOVERY " .. zone.id)
    end
  end
  updateHint(player)
end

return Kingdom
