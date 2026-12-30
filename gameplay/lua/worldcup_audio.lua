---@displayName 世界杯比赛音效
---@start
---@var CrowdSound:UnityEngine.AudioClip=nil
---@name 人群音效
---@refFrom asset
---@assetCategory Music
---@dataType Audio
---@var CrowdSoundVolume:number=0.18
---@name 人群音量
---@desc 0–1，0 表示静音
---@var CrowdSoundMaxDistance:number=180
---@name 人群可听范围
---@desc 距声源的可听半径，单位米
---@var KickSound:UnityEngine.AudioClip=nil
---@name 踢球音效
---@refFrom asset
---@assetCategory Music
---@dataType Audio
---@var KickSoundVolume:number=0.65
---@name 踢球音量
---@desc 0–1，0 表示静音
---@var KickSoundMaxDistance:number=35
---@name 踢球可听范围
---@desc 距声源的可听半径，单位米
---@var WhistleSound:UnityEngine.AudioClip=nil
---@name 哨声音效
---@refFrom asset
---@assetCategory Music
---@dataType Audio
---@var WhistleSoundVolume:number=0.7
---@name 哨声音量
---@desc 0–1，0 表示静音
---@var WhistleSoundMaxDistance:number=90
---@name 哨声可听范围
---@desc 距声源的可听半径，单位米
---@var GoalSound:UnityEngine.AudioClip=nil
---@name 进球音效
---@refFrom asset
---@assetCategory Music
---@dataType Audio
---@var GoalSoundVolume:number=0.75
---@name 进球音量
---@desc 0–1，0 表示静音
---@var GoalSoundMaxDistance:number=120
---@name 进球可听范围
---@desc 距声源的可听半径，单位米
---@var SaveSound:UnityEngine.AudioClip=nil
---@name 扑救音效
---@refFrom asset
---@assetCategory Music
---@dataType Audio
---@var SaveSoundVolume:number=0.65
---@name 扑救音量
---@desc 0–1，0 表示静音
---@var SaveSoundMaxDistance:number=55
---@name 扑救可听范围
---@desc 距声源的可听半径，单位米
---@end

local UnityEngine = CS.UnityEngine
local Audio = { ready = false, sources = {}, currentClips = {} }
local settings = {}

local function makeSource(name)
  local source = self.gameObject:AddComponent(typeof(UnityEngine.AudioSource))
  source.playOnAwake = false
  source.loop = name == "crowd"
  source.spatialBlend = 1
  source.rolloffMode = UnityEngine.AudioRolloffMode.Linear
  Audio.sources[name] = source
end

local function apply(name)
  local setting = settings[name]
  local source = Audio.sources[name]
  if not source then return false end
  if Audio.currentClips[name] ~= setting.clip then
    source:Stop()
    Audio.currentClips[name] = setting.clip
  end
  source.volume = math.max(0, math.min(1, setting.volume))
  if not setting.clip or source.volume == 0 or setting.distance <= 0 then
    source:Stop()
    return false
  end
  source.minDistance = math.min(1, setting.distance * 0.1)
  source.maxDistance = setting.distance
  source.clip = setting.clip
  return true
end

function Audio.Play(name)
  local setting = settings[name]
  if not Audio.ready or not setting then return end
  if apply(name) then Audio.sources[name]:PlayOneShot(Audio.currentClips[name]) end
end

function Start()
  _G.FreshCup = _G.FreshCup or {}
  _G.FreshCup.audio = Audio
  settings = {
    crowd = { clip = CrowdSound, volume = CrowdSoundVolume, distance = CrowdSoundMaxDistance },
    kick = { clip = KickSound, volume = KickSoundVolume, distance = KickSoundMaxDistance },
    whistle = { clip = WhistleSound, volume = WhistleSoundVolume, distance = WhistleSoundMaxDistance },
    goal = { clip = GoalSound, volume = GoalSoundVolume, distance = GoalSoundMaxDistance },
    save = { clip = SaveSound, volume = SaveSoundVolume, distance = SaveSoundMaxDistance },
  }
  for name in pairs(settings) do makeSource(name) end
  Audio.ready = true
  if apply("crowd") then Audio.sources.crowd:Play() end
  UnityEngine.Debug.Log("WORLDCUP_AUDIO ready")
end

function OnDisable()
  for _, source in pairs(Audio.sources) do source:Stop() end
end

function OnDestroy()
  for name, source in pairs(Audio.sources) do
    source:Stop()
    UnityEngine.Object.Destroy(source)
    Audio.sources[name] = nil
  end
end

return Audio
