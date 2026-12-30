local UnityEngine = CS.UnityEngine
local Time = UnityEngine.Time
local origin = nil
local elapsed = 0.0
local camera = nil

function Start()
  origin = self.transform.position
  camera = UnityEngine.Camera.main
end

function Update()
  if not origin then return end
  local dt = math.min(Time.deltaTime, 0.05)
  elapsed = (elapsed + dt) % 12.0
  local sway = math.sin(elapsed * 1.31)
  local p = self.transform.position
  self.transform.position = UnityEngine.Vector3(origin.x + 0.012 * math.sin(elapsed * 1.7), origin.y, origin.z + elapsed * 0.8)
  if not camera then camera = UnityEngine.Camera.main end
  if camera then
    local current = self.transform.position
    camera.transform.position = UnityEngine.Vector3(current.x + 0.035 * sway, current.y + 1.55, current.z - 6.65)
    camera.transform.LookAt(UnityEngine.Vector3(current.x, current.y + 1.12, current.z))
  end
end
