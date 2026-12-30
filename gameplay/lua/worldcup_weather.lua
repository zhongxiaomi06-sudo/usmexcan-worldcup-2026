local UnityEngine = CS.UnityEngine
local Weather = { index = 1, names = { "CLEAR", "CLOUDY", "NIGHT" } }

local function apply()
  local mode = Weather.names[Weather.index]
  local ok, err = pcall(function()
    local settings = UnityEngine.RenderSettings
    settings.fog = mode ~= "CLEAR"
    settings.fogMode = UnityEngine.FogMode.Linear
    settings.fogStartDistance = mode == "CLOUDY" and 55 or 35
    settings.fogEndDistance = mode == "CLOUDY" and 180 or 140
    settings.fogColor = mode == "CLOUDY" and UnityEngine.Color(0.52, 0.62, 0.68) or UnityEngine.Color(0.025, 0.04, 0.1)
    settings.ambientIntensity = mode == "CLEAR" and 0.9 or mode == "CLOUDY" and 0.5 or 0.18
    settings.ambientLight = mode == "NIGHT" and UnityEngine.Color(0.12, 0.17, 0.32) or UnityEngine.Color(0.72, 0.78, 0.85)
  end)
  if not ok then
    UnityEngine.Debug.LogWarning("WORLDCUP_WEATHER apply failed: " .. tostring(err))
  end
  UnityEngine.Debug.Log("WORLDCUP_WEATHER " .. mode)
end

function Weather.Cycle()
  Weather.index = Weather.index % #Weather.names + 1
  apply()
end

function Start()
  _G.FreshCup = _G.FreshCup or {}
  _G.FreshCup.weather = Weather
  apply()
end

return Weather
