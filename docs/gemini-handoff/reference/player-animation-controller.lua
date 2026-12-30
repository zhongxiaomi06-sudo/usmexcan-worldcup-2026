---@displayName 主角动画控制器
-- 主角初始化模板：只挂到唯一 GameRoot/AvatarAnimProxy，修改时复用现有对象。
-- Render 填充与 playerControllerKey 对应的原生参数，Creator 可留空。
---@start
---@var playerControllerKey:string="player.default"
---@var playerInheritedSlots:string=""
---@end

local UE = CS.UnityEngine
local watched = {}
local bindings = {}
local ugcBindings = {}

local function alive(value)
    return value ~= nil and not value:Equals(nil)
end

local function animatorOf(actor)
    if actor == nil or not alive(actor.gameObject) then return nil end
    -- gameObject 是网络对象，Hips 才属于实际渲染的 Avatar。
    local hips = actor:GetBoneTransform(UE.HumanBodyBones.Hips)
    if not alive(hips) then return nil end
    local animator = hips:GetComponentInParent(typeof(UE.Animator))
    if not alive(animator) or not animator.isInitialized or not animator.isHuman
        or not alive(animator.avatar) or not animator.avatar.isValid then return nil end
    return animator
end

local function captureParameters(animator)
    local result = {}
    local parameters = animator.parameters
    for i = 0, parameters.Length - 1 do
        local parameter = parameters[i]
        -- 使用已交付 XLua 包装支持的 nameHash，部分包装没有 name。
        local id = parameter.nameHash
        local value = nil
        if parameter.type == UE.AnimatorControllerParameterType.Float then
            value = animator:GetFloat(id)
        elseif parameter.type == UE.AnimatorControllerParameterType.Int then
            value = animator:GetInteger(id)
        elseif parameter.type == UE.AnimatorControllerParameterType.Bool then
            value = animator:GetBool(id)
        end
        if value ~= nil then result[#result + 1] = { id, parameter.type, value } end
    end
    return result
end

local function restoreParameters(animator, values)
    local supported = {}
    local parameters = animator.parameters
    for i = 0, parameters.Length - 1 do
        supported[parameters[i].nameHash] = parameters[i].type
    end
    for _, value in ipairs(values) do
        if supported[value[1]] == value[2] then
            if value[2] == UE.AnimatorControllerParameterType.Float then
                animator:SetFloat(value[1], value[3])
            elseif value[2] == UE.AnimatorControllerParameterType.Int then
                animator:SetInteger(value[1], value[3])
            else
                animator:SetBool(value[1], value[3])
            end
        end
    end
end

local function overrideClip(controller, clip)
    -- 已交付 XLua 包装只支持字符串索引器，不支持 Clip 重载。
    local value = controller:get_Item(clip.name)
    return alive(value) and value or clip
end

local function releaseBinding(id)
    local ugc = ugcBindings[id]
    ugcBindings[id] = nil
    if alive(ugc) then pcall(function() CS.ModularAnim.Runtime.PlayerAnimatorBinding.Release(ugc) end) end
    local binding = bindings[id]
    bindings[id] = nil
    if binding == nil then return end
    local current = alive(binding.animator) and binding.animator.runtimeAnimatorController or nil
    if alive(current) and current == binding.installed then
        local parameters = captureParameters(binding.animator)
        -- 释放包装前先让 SDK 清除自己的自定义控制器引用。
        pcall(function() binding.actor:SetOverrideAnimationController(nil) end)
        binding.animator.runtimeAnimatorController = binding.baseline
        restoreParameters(binding.animator, parameters)
    end
    if alive(binding.installed) then UE.Object.Destroy(binding.installed) end
end

local function tryNative(actor, key)
    if key ~= playerControllerKey or not alive(playerNativeController) then
        return false, "controller is not defined"
    end
    local animator = animatorOf(actor)
    if animator == nil then return false, "Avatar is not ready" end
    local old = bindings[actor.actorID]
    if old ~= nil and old.animator == animator
        and animator.runtimeAnimatorController == old.installed and old.key == key then return true end
    if old ~= nil then releaseBinding(actor.actorID) end

    local baseline = animator.runtimeAnimatorController
    local parameters = captureParameters(animator)
    local sourceIsOverride = typeof(UE.AnimatorOverrideController):IsInstanceOfType(playerNativeController)
    local baselineIsOverride = alive(baseline)
        and typeof(UE.AnimatorOverrideController):IsInstanceOfType(baseline)
    local inherited = {}
    for name in string.gmatch(playerInheritedSlots or "", "[^\n]+") do inherited[name] = true end
    -- 修改实时 Animator 前解析全部条目，使用导出的基础槽位身份，
    -- 不按 Walk、Jump 等显示名称推测槽位。
    local resolved = {}
    local source = playerNativeController
    if sourceIsOverride then source = source.runtimeAnimatorController end
    local clips = source.animationClips
    local baselineNames = {}
    if baselineIsOverride then
        local baseSource = baseline.runtimeAnimatorController
        local baseClips = baseSource.animationClips
        for i = 0, baseClips.Length - 1 do
            local name = baseClips[i].name
            if baselineNames[name] ~= nil and baselineNames[name] ~= baseClips[i] then
                error("ambiguous Avatar slot: " .. name)
            end
            baselineNames[name] = baseClips[i]
        end
    end
    local sourceNames = {}
    for i = 0, clips.Length - 1 do
        local clip = clips[i]
        if sourceNames[clip.name] ~= nil and sourceNames[clip.name] ~= clip then
            error("ambiguous published slot: " .. clip.name)
        end
        local replacement = sourceIsOverride and overrideClip(playerNativeController, clip) or clip
        if inherited[clip.name] and baselineNames[clip.name] ~= nil then
            replacement = overrideClip(baseline, baselineNames[clip.name])
        end
        if sourceNames[clip.name] == nil then resolved[#resolved + 1] = { clip, replacement } end
        sourceNames[clip.name] = clip
    end

    local installed = nil
    local ok, failure = pcall(function()
        actor:SetOverrideAnimationController(playerNativeController)
        installed = animator.runtimeAnimatorController
        if not alive(installed) or installed == baseline
            or not typeof(UE.AnimatorOverrideController):IsInstanceOfType(installed) then
            error("SDK did not install an override controller")
        end
        -- 兼容旧 SDK：其新包装可能没有复制传入的覆盖表。
        for _, pair in ipairs(resolved) do
            installed:set_Item(pair[1].name, pair[2])
            if installed:get_Item(pair[1].name) ~= pair[2] then
                error("SDK did not apply animation slot: " .. pair[1].name)
            end
        end
        restoreParameters(animator, parameters)
    end)
    if not ok then
        pcall(function() actor:SetOverrideAnimationController(nil) end)
        animator.runtimeAnimatorController = baseline
        pcall(function() restoreParameters(animator, parameters) end)
        if alive(installed) and installed ~= baseline and installed ~= playerNativeController then
            UE.Object.Destroy(installed)
        end
        return false, tostring(failure)
    end
    bindings[actor.actorID] = {
        actor = actor, animator = animator, baseline = baseline, installed = installed, key = key
    }
    return true
end

-- 在 Lua 中提供绑定助手，保留现有客户端入口。
-- 绑定分支只探测实际能力，不判断编辑器、线上世界或具体平台。
function TryUseAnimationController(actor, key)
    if actor == nil or key == nil or key == "" then return false, "actor/key is missing" end
    local ok, applied = pcall(function() return actor:TryUseAnimationController(key) end)
    if ok and applied == true then return true end
    local ugcOk, ugcApplied = pcall(function()
        if key ~= playerControllerKey then return false end
        local animator = animatorOf(actor)
        if animator == nil then return false end
        if CS.ModularAnim.Runtime.PlayerAnimatorBinding.TryUseAnimationController(animator.gameObject, "__player/" .. key) then
            ugcBindings[actor.actorID] = animator.gameObject
            return true
        end
        return false
    end)
    if ugcOk and ugcApplied == true then return true end
    local nativeOk, nativeApplied, reason = pcall(tryNative, actor, key)
    if nativeOk then return nativeApplied, reason end
    return false, tostring(nativeApplied)
end

local function bindReady(actor)
    local applied, reason = TryUseAnimationController(actor, playerControllerKey)
    if not applied then
        print("[PlayerAnimation] keeping current controller: " .. tostring(reason))
    end
end

local function watch(actor)
    if actor == nil or not alive(actor.gameObject) then return end
    local existing = watched[actor.actorID]
    if existing == nil or existing.actor ~= actor then
        if existing ~= nil then existing.actor.onActorLoaded:RemoveListener(existing.callback) end
        local callback = function(loaded) bindReady(loaded) end
        actor.onActorLoaded:AddListener(callback)
        watched[actor.actorID] = { actor = actor, callback = callback }
    end
    -- 脚本启动晚于 Avatar 加载时执行补处理。
    local ok, animator = pcall(animatorOf, actor)
    if ok and animator ~= nil then bindReady(actor) end
end

function Start()
    local actors = CS.DouyinActorService.GetActors()
    for i = 0, actors.Length - 1 do watch(actors[i]) end
end

function OnActorSpawned(actor)
    watch(actor)
end

function OnActorDespawned(actor)
    if actor == nil then return end
    local item = watched[actor.actorID]
    if item ~= nil then
        if item.actor.onActorLoaded ~= nil then item.actor.onActorLoaded:RemoveListener(item.callback) end
        watched[actor.actorID] = nil
    end
    releaseBinding(actor.actorID)
end

function OnDestroy()
    for _, item in pairs(watched) do
        if item.actor.onActorLoaded ~= nil then item.actor.onActorLoaded:RemoveListener(item.callback) end
    end
    watched = {}
    local ids = {}
    for id, _ in pairs(bindings) do ids[#ids + 1] = id end
    for id, _ in pairs(ugcBindings) do if bindings[id] == nil then ids[#ids + 1] = id end end
    for _, id in ipairs(ids) do releaseBinding(id) end
end
