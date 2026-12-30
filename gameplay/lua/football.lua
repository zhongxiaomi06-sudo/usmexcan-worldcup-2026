-- football.lua — 兼容入口；正式球逻辑唯一事实源为 football_module.lua。
-- 新构建必须绑定 football_module.lua，避免场景版与模组版规则漂移。
local Ball = _G.WorldCup and _G.WorldCup.ball or {}
return Ball
