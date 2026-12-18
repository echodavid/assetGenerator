"""Generate a reusable local Motor6D mechanism controller for Roblox."""
from pathlib import Path


def generate_mechanism_runtime(output_path):
    """Write a standalone ModuleScript; caller supplies semantic joint configuration."""
    source = r'''-- Generated mechanism and effect state controller.
local RunService = game:GetService("RunService")
local Runtime = {}
local owners = setmetatable({}, {__mode = "k"})

local function finite(n)
    return type(n) == "number" and n == n and math.abs(n) < math.huge
end

local function resolveEffect(model, spec)
    local found
    for _, item in ipairs(model:GetDescendants()) do
        local matches = spec.kind ~= "neon" and
            (item:GetAttribute("AssetGeneratorEffect") == spec.id or
             item:GetAttribute("AssetGeneratorEffectId") == spec.id) or
            spec.kind == "neon" and item:GetAttribute("AssetGeneratorHostId") == spec.id
        if matches then
            assert(not found, "duplicate effect id: " .. spec.id)
            found = item
        end
    end
    assert(found, "missing effect id: " .. spec.id)
    if spec.kind == "light" then
        assert(found:IsA("PointLight") or found:IsA("SpotLight") or found:IsA("SurfaceLight"), "effect is not a Light")
    elseif spec.kind == "neon" then
        assert(found:IsA("BasePart") and found:GetAttribute("AssetGeneratorNeonColor") ~= nil,
            "effect is not an AssetGenerator Neon part")
    elseif spec.kind == "particles" then
        assert(found:IsA("ParticleEmitter"), "effect is not a ParticleEmitter")
    elseif spec.kind == "beam" then
        assert(found:IsA("Beam"), "effect is not a Beam")
    elseif spec.kind == "trail" then
        assert(found:IsA("Trail"), "effect is not a Trail")
    else error("unsupported effect kind") end
    return found
end

function Runtime.bind(model, config, options)
    assert(model and model:IsA("Model"), "model must be a Model")
    options = options or {}
    assert(type(options) == "table", "options must be a table")
    assert(type(config) == "table" and type(config.joints) == "table" and
        type(config.effects) == "table" and type(config.clips) == "table", "config requires joints, effects and clips")
    local joints, initial, values, effects, effectInitial, effectRequested = {}, {}, {}, {}, {}, {}
    for target, spec in pairs(config.joints) do
        assert(type(target) == "string" and type(spec) == "table" and
            type(spec.id) == "string" and (spec.axis == "x" or spec.axis == "y" or spec.axis == "z") and
            (spec.type == "joint_angle" or spec.type == "joint_displacement") and
            (spec.axis == "x" or spec.axis == "y" or spec.axis == "z"), "invalid joint binding")
        local found
        for _, item in ipairs(model:GetDescendants()) do
            if item:GetAttribute("AssetGeneratorJointId") == spec.id then
                assert(not found, "duplicate joint id: " .. spec.id)
                found = item
            end
        end
        assert(found and found:IsA("Motor6D"), "missing Motor6D: " .. spec.id)
        assert(not owners[found], "joint already controlled: " .. spec.id)
        for _, joint in pairs(joints) do assert(joint ~= found, "duplicate joint binding") end
        joints[target], initial[target], values[target] = found, found.Transform, 0
    end
    local masterEnabled = options.masterEnabled ~= false and
        model:GetAttribute("AssetGeneratorMasterEnabled") ~= false
    for target, spec in pairs(config.effects) do
        assert(type(target) == "string" and type(spec) == "table" and type(spec.id) == "string" and
            (spec.kind == "light" or spec.kind == "neon" or spec.kind == "particles" or
             spec.kind == "beam" or spec.kind == "trail"),
            "invalid effect binding")
        local effect = resolveEffect(model, spec)
        assert(not owners[effect], "effect already controlled")
        for _, resolved in pairs(effects) do
            assert(resolved ~= effect, "duplicate effect binding")
        end
        effects[target] = effect
        local actualEnabled
        if not effect:IsA("BasePart") then
            actualEnabled = effect.Enabled
        end
        local intendedAttributeName = effect:IsA("BasePart") and
            "AssetGeneratorNeonIntendedEnabled" or "AssetGeneratorIntendedEnabled"
        local intendedAttribute = effect:GetAttribute(intendedAttributeName)
        local initialEnabled
        if type(intendedAttribute) == "boolean" then
            initialEnabled = intendedAttribute
        elseif not effect:IsA("BasePart") then
            initialEnabled = actualEnabled
        elseif effect:IsA("BasePart") then
            initialEnabled = effect.Transparency < 1
        end
        effectInitial[target] = {enabled = initialEnabled,
            actualEnabled = actualEnabled,
            intendedAttributeName = intendedAttributeName,
            intendedAttribute = intendedAttribute,
            brightness = effect:IsA("Light") and effect.Brightness or nil,
            transparency = effect:IsA("BasePart") and effect.Transparency or nil}
        effectRequested[target] = initialEnabled
    end
    -- Resolve and validate every binding before claiming any instance or
    -- changing a property. A failed bind must leave the model reusable.
    for _, joint in pairs(joints) do owners[joint] = true end
    for target, effect in pairs(effects) do
        owners[effect] = true
        if not masterEnabled then
            if not effect:IsA("BasePart") then
                effect.Enabled = false
            else effect.Transparency = 1 end
        end
    end
    local active, connection, destroyed, state = nil, nil, false, nil
    local eventFired = {}
    local controller = {}
    local function apply(target, value)
        local spec, joint = config.joints[target], joints[target]
        local x = spec.axis == "x" and value or 0
        local y = spec.axis == "y" and value or 0
        local z = spec.axis == "z" and value or 0
        local delta = spec.type == "joint_angle" and CFrame.Angles(x, y, z) or CFrame.new(x, y, z)
        joint.Transform = initial[target] * delta
        values[target] = value
    end
    local function stop()
        active = nil
        if connection then connection:Disconnect(); connection = nil end
    end
    local function setEffect(target, enabled)
        local effect = effects[target]
        assert(effect and type(enabled) == "boolean", "invalid effect state target")
        effectRequested[target] = enabled
        local intendedAttributeName = effect:IsA("BasePart") and
            "AssetGeneratorNeonIntendedEnabled" or "AssetGeneratorIntendedEnabled"
        effect:SetAttribute(intendedAttributeName, enabled)
        if effect:IsA("Light") then
            effect.Enabled = masterEnabled and enabled
            effect.Brightness = enabled and (effectInitial[target].brightness or 1) or 0
        elseif effect:IsA("ParticleEmitter") then
            effect.Enabled = masterEnabled and enabled
        elseif effect:IsA("Beam") or effect:IsA("Trail") then
            effect.Enabled = masterEnabled and enabled
        else
            effect.Transparency = masterEnabled and enabled and (effectInitial[target].transparency or 0) or 1
        end
    end
    local function applyMaster(enabled)
        masterEnabled = enabled
        for target, spec in pairs(config.effects) do
            local requested = effectRequested[target]
            if requested == nil then requested = effectInitial[target].enabled end
            if spec.kind ~= "neon" then
                effects[target].Enabled = masterEnabled and requested
            else
                effects[target].Transparency = masterEnabled and requested and
                    (effectInitial[target].transparency or 0) or 1
            end
        end
    end
    local masterConnection = model:GetAttributeChangedSignal("AssetGeneratorMasterEnabled"):Connect(function()
        applyMaster(model:GetAttribute("AssetGeneratorMasterEnabled") ~= false)
    end)
    local function dispatch(clip, id)
        local eventKey = tostring(clip) .. ":" .. tostring(id)
        if eventFired[eventKey] then return false end
        eventFired[eventKey] = true
        return true
    end
    function controller:Stop()
        assert(not destroyed, "controller destroyed")
        stop()
    end
    function controller:Play(name, options)
        assert(not destroyed, "controller destroyed")
        local clip = config.clips[name]
        assert(type(clip) == "table" and finite(clip.duration_s) and clip.duration_s > 0 and
            type(clip.targets) == "table", "invalid clip")
        options = options or {}
        assert(type(options) == "table", "options must be a table")
        local speed = options.speed or 1
        assert(finite(speed) and speed > 0, "speed must be positive and finite")
        local starts, ends = {}, {}
        for target, value in pairs(clip.targets) do
            assert(joints[target] and finite(value), "invalid clip target: " .. tostring(target))
            starts[target], ends[target] = values[target], value
        end
        local effectEnds = {}
        for target, change in pairs(clip.effects or {}) do
            assert(effects[target] and type(change.initial) == "boolean" and type(change.final) == "boolean",
                "invalid effect target")
            effectEnds[target] = change.final
            setEffect(target, change.initial)
        end
        stop()
        eventFired = {}
        state = nil
        local elapsed = 0
        active = name
        connection = RunService.Heartbeat:Connect(function(dt)
            if not model:IsDescendantOf(workspace) then stop(); state = "interrupted"; return end
            elapsed = math.min(clip.duration_s, elapsed + dt * speed)
            local t = elapsed / clip.duration_s
            local eased = t * t * (3 - 2 * t)
            for target, finish in pairs(ends) do
                apply(target, starts[target] + (finish - starts[target]) * eased)
            end
            for target, finish in pairs(effectEnds) do if t >= 1 then setEffect(target, finish) end end
            for index, event in ipairs(clip.events or {}) do
                if elapsed >= event.time_s and dispatch(name, event.id or index) then
                    if event.type == "effect_state" then setEffect(event.target, event.value)
                    elseif event.type == "state" then state = event.value end
                end
            end
            if t >= 1 then state = clip.state or name; stop() end
        end)
    end
    function controller:GetState() return state, active end
    function controller:Reset()
        assert(not destroyed, "controller destroyed")
        stop()
        for target in pairs(joints) do apply(target, 0) end
        for target, initialValue in pairs(effectInitial) do
            local effect = effects[target]
            if initialValue.enabled ~= nil then setEffect(target, initialValue.enabled)
            else effect.Transparency = initialValue.transparency end
            effect:SetAttribute(initialValue.intendedAttributeName, initialValue.intendedAttribute)
            if effect:IsA("Light") then effect.Brightness = initialValue.brightness end
        end
        state = nil
    end
    function controller:SetMasterEnabled(enabled)
        assert(not destroyed and type(enabled) == "boolean", "enabled must be boolean")
        model:SetAttribute("AssetGeneratorMasterEnabled", enabled)
        applyMaster(enabled)
    end
    function controller:Destroy()
        if destroyed then return end
        stop()
        if masterConnection then masterConnection:Disconnect(); masterConnection = nil end
        for target, joint in pairs(joints) do
            joint.Transform = initial[target]
            owners[joint] = nil
        end
        for target, effect in pairs(effects) do
            local original = effectInitial[target]
            effect:SetAttribute(original.intendedAttributeName, original.intendedAttribute)
            if effect:IsA("Light") then
                effect.Enabled = original.actualEnabled
                effect.Brightness = original.brightness
            elseif effect:IsA("ParticleEmitter") then
                effect.Enabled = original.actualEnabled
            elseif effect:IsA("Beam") or effect:IsA("Trail") then
                effect.Enabled = original.actualEnabled
            else
                effect.Transparency = original.transparency
            end
            owners[effect] = nil
        end
        destroyed = true
    end
    return controller
end
return Runtime
'''
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding='utf-8')
