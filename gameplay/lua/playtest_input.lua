-- playtest_input.lua — 通过官方输入服务做四方向运动自检；仅用于本地验收。
local UnityEngine = CS.UnityEngine
local Time = UnityEngine.Time
local InputService = CS.DouyinInputService
local elapsed = 0.0
local stage = -1
local directions = {
  UnityEngine.Vector2(0, 1),
  UnityEngine.Vector2(0, -1),
  UnityEngine.Vector2(-1, 0),
  UnityEngine.Vector2(1, 0),
}

function Start()
  UnityEngine.Debug.Log("PLAYTEST_INPUT begin")
end

function Update()
  elapsed = elapsed + Time.deltaTime
  local nextStage = math.floor(elapsed / 2.0)
  if nextStage ~= stage then
    stage = nextStage
    if stage < #directions then
      InputService.onMoveInputCancel:Invoke()
      InputService.onMoveInputStart:Invoke(directions[stage + 1])
      UnityEngine.Debug.Log("PLAYTEST_INPUT direction=" .. stage)
    else
      InputService.onMoveInputCancel:Invoke()
      UnityEngine.Debug.Log("PLAYTEST_INPUT end")
    end
  end
  if stage >= 0 and stage < #directions then
    InputService.onMoveInputPerform:Invoke(directions[stage + 1])
  end
end
