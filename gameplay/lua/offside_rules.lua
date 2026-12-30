-- offside_rules.lua — 越位位置与直接接球例外；是否干扰比赛由调用方事件给出。
local Offside = {}

function Offside.IsOffsidePosition(player, ball, secondLastDefenderX, attackDir, config)
  local c = config
  if (player.x - c.CENTER.x) * attackDir <= 0 then return false end
  if (player.x - ball.x) * attackDir <= 0 then return false end
  return (player.x - secondLastDefenderX) * attackDir > 0
end

function Offside.Evaluate(player, ball, secondLastDefenderX, attackDir, involved, restartType, config)
  if not involved then return nil end
  if restartType == "throw_in" or restartType == "goal_kick" or restartType == "corner" then return nil end
  if not Offside.IsOffsidePosition(player, ball, secondLastDefenderX, attackDir, config) then return nil end
  return { type = "offside", restart = "indirect_free_kick", x = player.x, z = player.z }
end

function Start()
  _G.WorldCup = _G.WorldCup or {}
  _G.WorldCup.offside = Offside
end

return Offside
