local UnityEngine = CS.UnityEngine
local baseYaw = 0.0
local phase = 0.0
local nextUpdate = 0.0

function Start()
  baseYaw = self.transform.eulerAngles.y
  phase = math.abs(self.transform.position.x + self.transform.position.z) * 0.1
end

function Update()
  if UnityEngine.Time.time < nextUpdate then return end
  nextUpdate = UnityEngine.Time.time + 0.08
  local t = UnityEngine.Time.time + phase
  local yaw = baseYaw + math.sin(t * 1.4) * 6.0
  local roll = math.sin(t * 2.1) * 3.0
  self.transform.rotation = UnityEngine.Quaternion.Euler(0, yaw, roll)
end

return {}
