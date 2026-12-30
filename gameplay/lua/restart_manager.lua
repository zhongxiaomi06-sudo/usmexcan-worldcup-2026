-- restart_manager.lua — 球整体越线判定及法定重启位置；纯判定函数可独立测试。
local Restart = {}

local function sign(v)
  if v > 0 then return 1 elseif v < 0 then return -1 else return 0 end
end

local function crossed(oldV, newV, line, radius)
  return (oldV - line) * (newV - line) < 0
    and math.abs(oldV - line) >= radius
    and math.abs(newV - line) > radius
end

-- 返回 nil（仍在场内）或 goal/throw_in/corner/goal_kick 事件。
-- oldPos/newPos 为球心；lastTouch={team,attackDir}；config 使用 match_config。
function Restart.ClassifyCrossing(oldPos, newPos, lastTouch, config, groundY)
  local c, r = config, config.BALL_RADIUS
  for _, side in ipairs({ -1, 1 }) do
    local gx = c.CENTER.x + side * c.PITCH_HALF_L
    if crossed(oldPos.x, newPos.x, gx, r) then
      local t = (gx - oldPos.x) / (newPos.x - oldPos.x)
      local zAt = oldPos.z + (newPos.z - oldPos.z) * t
      local yAt = oldPos.y + (newPos.y - oldPos.y) * t
      local insidePosts = math.abs(zAt - c.CENTER.z) + r <= c.GOAL_HALF_W
      local belowBar = yAt - (groundY or 0) + r <= c.GOAL_HEIGHT
      if insidePosts and belowBar then
        return { type = "goal", side = side, x = gx, y = yAt, z = zAt }
      end
      local corner = lastTouch and side == -lastTouch.attackDir
      if corner then
        return {
          type = "corner", team = config.Opponent(lastTouch.team),
          x = c.CENTER.x + side * c.PITCH_HALF_L,
          z = c.CENTER.z + sign(zAt - c.CENTER.z) * c.PITCH_HALF_W,
        }
      end
      return {
        type = "goal_kick", team = lastTouch and config.Opponent(lastTouch.team) or nil,
        x = c.CENTER.x + side * (c.PITCH_HALF_L - c.GOAL_AREA_L),
        z = c.CENTER.z,
      }
    end
  end
  for _, side in ipairs({ -1, 1 }) do
    local gz = c.CENTER.z + side * c.PITCH_HALF_W
    if crossed(oldPos.z, newPos.z, gz, r) then
      local t = (gz - oldPos.z) / (newPos.z - oldPos.z)
      return {
        type = "throw_in", team = lastTouch and config.Opponent(lastTouch.team) or nil,
        x = oldPos.x + (newPos.x - oldPos.x) * t,
        z = gz,
      }
    end
  end
  return nil
end

function Restart.PositionFor(kind, attackDir, foulPos, config)
  local c = config
  if kind == "kickoff" then return { x = c.CENTER.x, y = c.BALL_RADIUS, z = c.CENTER.z } end
  if kind == "penalty" and attackDir then
    return { x = c.CENTER.x + attackDir * (c.PITCH_HALF_L - c.PENALTY_SPOT), y = c.BALL_RADIUS, z = c.CENTER.z }
  end
  return foulPos
end

function Start()
  _G.WorldCup = _G.WorldCup or {}
  _G.WorldCup.restart = Restart
end

return Restart
