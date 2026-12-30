-- foul_rules.lua — 犯规地点、纪律级别及点球判定。
local Foul = {}

function Foul.InOwnPenaltyArea(team, attackDir, pos, config)
  local c = config
  local ownGoalX = c.CENTER.x - attackDir * c.PITCH_HALF_L
  return math.abs(pos.x - ownGoalX) <= c.PENALTY_AREA_L
    and math.abs(pos.z - c.CENTER.z) <= c.PENALTY_AREA_HALF_W
end

-- contact={foul,defenderTeam,attackDir,position,severity}; severity=none/yellow/red。
function Foul.Evaluate(contact, config)
  if not contact or not contact.foul then return nil end
  local penalty = Foul.InOwnPenaltyArea(contact.defenderTeam, contact.attackDir, contact.position, config)
  return {
    type = "foul",
    restart = penalty and "penalty" or "direct_free_kick",
    team = config.Opponent(contact.defenderTeam),
    x = contact.position.x,
    z = contact.position.z,
    card = contact.severity or "none",
  }
end

function Start()
  _G.WorldCup = _G.WorldCup or {}
  _G.WorldCup.foul = Foul
end

return Foul
