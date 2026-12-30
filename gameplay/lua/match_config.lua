-- match_config.lua — 十一人制友谊赛只读配置；运行状态由 match_manager 保存。
local Config = {
  CENTER = { x = 128.0, z = 128.0 },
  PITCH_HALF_L = 52.5,
  PITCH_HALF_W = 34.0,
  GOAL_HALF_W = 3.66,
  GOAL_HEIGHT = 2.44,
  BALL_RADIUS = 0.25,
  PENALTY_AREA_L = 16.5,
  PENALTY_AREA_HALF_W = 20.16,
  GOAL_AREA_L = 5.5,
  GOAL_AREA_HALF_W = 9.16,
  PENALTY_SPOT = 11.0,
  HALF_SECONDS = 2700.0,
  HALFTIME_SECONDS = 900.0,
  PLAYERS_PER_TEAM = 11,
}

-- 4-3-3；home 上半场攻 +x，away 攻 -x。第二名前锋用于中圈开球。
Config.FORMATION = {
  { role = "GK", x = -48, z = 0 },
  { role = "DF", x = -30, z = -20 }, { role = "DF", x = -30, z = -7 },
  { role = "DF", x = -30, z = 7 }, { role = "DF", x = -30, z = 20 },
  { role = "MF", x = -10, z = -18 }, { role = "MF", x = -10, z = 0 },
  { role = "MF", x = -10, z = 18 },
  { role = "FW", x = 8, z = -12 }, { role = "FW", x = -2, z = 0 },
  { role = "FW", x = 8, z = 12 },
}

function Config.Opponent(team)
  return team == "home" and "away" or "home"
end

function Config.AttackDir(team, half)
  local first = team == "home" and 1 or -1
  return half == 2 and -first or first
end

function Config.KickoffPosition(team, index, half)
  local spec = Config.FORMATION[index]
  local dir = Config.AttackDir(team, half)
  return {
    x = Config.CENTER.x + dir * spec.x,
    z = Config.CENTER.z + (team == "home" and 1 or -1) * spec.z,
    role = spec.role,
  }
end

function Start()
  _G.WorldCup = _G.WorldCup or {}
  _G.WorldCup.config = Config
end

return Config
