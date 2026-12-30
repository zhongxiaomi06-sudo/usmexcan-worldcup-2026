local UnityEngine = CS.UnityEngine
local baseY = 0.0
local phase = 0.0

function Start()
  baseY = self.transform.position.y
  phase = math.abs(self.transform.position.x + self.transform.position.z)
end

function Update()
  local t = UnityEngine.Time.time + phase
  local position = self.transform.position
  self.transform.position = UnityEngine.Vector3(position.x, baseY + math.sin(t * 2.0) * 0.18, position.z)
  self.transform.rotation = UnityEngine.Quaternion.Euler(0, t * 75.0, 0)
end

return {}
