local UnityEngine = CS.UnityEngine
local Camera = UnityEngine.Camera
local broadcastEnabled = true
local broadcastCamera = nil
local defaultCamera = nil

local function applyBroadcast()
  if not broadcastCamera then return end
  local cup = _G.FreshCup
  local position, target
  if cup and cup.ball.mode == "kingdom" then
    local actor = CS.DouyinActorService.GetLocalActor()
    if actor then
      position = actor.position + UnityEngine.Vector3(-8.0, 12.0, -18.0)
      target = actor.position + UnityEngine.Vector3(0.0, 1.0, 5.0)
    else
      position = UnityEngine.Vector3(50.0, 14.0, 110.0)
      target = UnityEngine.Vector3(58.0, 1.0, 128.0)
    end
  else
    local ballX = cup and cup.ballObject and cup.ballObject.transform.position.x or 128.0
    ballX = math.max(88.0, math.min(168.0, ballX))
    position = UnityEngine.Vector3(ballX - 12.0, 34.0, 94.0)
    target = UnityEngine.Vector3(ballX + 6.0, 1.0, 128.0)
  end
  broadcastCamera.transform.position = position
  broadcastCamera.transform.rotation = UnityEngine.Quaternion.LookRotation(target - position, UnityEngine.Vector3.up)
  broadcastCamera.fieldOfView = 52.0
  broadcastCamera.nearClipPlane = 0.1
  broadcastCamera.farClipPlane = 600.0
end

function Start()
  defaultCamera = Camera.main
  local object = UnityEngine.GameObject("WorldcupBroadcastCamera")
  object.tag = "MainCamera"
  broadcastCamera = object:AddComponent(typeof(Camera))
  broadcastCamera.depth = 100.0
  if defaultCamera then defaultCamera.enabled = false end
  applyBroadcast()
  UnityEngine.Debug.Log("WORLDCUP_CAMERA broadcast")
end

function Update()
  if UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.C) then
    broadcastEnabled = not broadcastEnabled
    _G.FreshCup.broadcastEnabled = broadcastEnabled
    if broadcastCamera then broadcastCamera.enabled = broadcastEnabled end
    if defaultCamera then defaultCamera.enabled = not broadcastEnabled end
  end
end

function LateUpdate()
  if broadcastEnabled then applyBroadcast() end
end

return {}
