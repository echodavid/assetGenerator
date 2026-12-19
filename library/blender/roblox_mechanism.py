"""Generate a reusable local Motor6D mechanism controller for Roblox."""
import json
from pathlib import Path


def mechanism_clip_bindings(config, clip):
    """Summarize the concrete runtime identities used by one compiled clip."""
    if not isinstance(config, dict) or not isinstance(clip, dict):
        raise ValueError('compiled mechanism config and clip must be objects')
    joints, roots, effects = (config.get('joints', {}), config.get('roots', {}),
                              config.get('effects', {}))
    targets = set(clip.get('targets', {})) | set(clip.get('roots', {})) | set(clip.get('effects', {}))
    targets.update(event['target'] for event in clip.get('events', [])
                   if event.get('type') == 'effect_state' and 'target' in event)
    result = []
    for target in sorted(targets):
        if target in joints:
            binding = joints[target]
            record = {'target': target, 'channel': 'joint', 'id': binding['id'],
                      'type': binding['type'], 'axis': binding['axis']}
            if 'limits' in binding:
                record['limits'] = dict(binding['limits'])
                record['constraint_space'] = 'roblox_joint_local_offset'
            result.append(record)
        elif target in roots:
            channels = sorted(clip['roots'][target])
            record = {'target': target, 'channel': 'root', 'id': roots[target]['id'],
                      'type': 'root_translation' if channels == ['translation'] else 'root_transform'}
            if channels != ['translation']:
                record['channels'] = channels
            result.append(record)
        elif target in effects:
            result.append({'target': target, 'channel': 'effect', 'id': effects[target]['id'],
                           'type': 'effect_state', 'effect_kind': effects[target]['kind']})
        else:
            raise ValueError('compiled mechanism target has no binding: ' + str(target))
    return result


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
    assert(options.onMarker == nil or type(options.onMarker) == "function",
        "onMarker must be a callback function")
    local onMarker = options.onMarker
    assert(options.rootMotionOnly == nil or type(options.rootMotionOnly) == "boolean",
        "rootMotionOnly must be a boolean")
    local rootMotionOnly = options.rootMotionOnly == true
    assert(type(config) == "table" and type(config.joints) == "table" and
        type(config.effects) == "table" and type(config.clips) == "table" and
        (config.roots == nil or type(config.roots) == "table"),
        "config requires joints, effects, clips and optional roots")
    local jointWriteMode = options.jointWriteMode or "replicated_c0"
    assert(jointWriteMode == "transform" or jointWriteMode == "replicated_c0",
        "jointWriteMode must be transform or replicated_c0")
    if not rootMotionOnly and next(config.joints) ~= nil then
        for _, item in ipairs(model:GetDescendants()) do
            assert(not item:IsA("Animator"),
                "mechanism runtime cannot write Motor6D joints controlled by an Animator")
        end
    end
    local joints, jointTargetsByInstance = {}, {}
    local initial, initialC0, values, roots, rootPart, rootInitial = {}, {}, {}, {}, {}, nil, nil
    local effects, effectInitial, effectRequested = {}, {}, {}
    if not rootMotionOnly then
        for target, spec in pairs(config.joints) do
            assert(type(target) == "string" and type(spec) == "table" and
                type(spec.id) == "string" and (spec.axis == "x" or spec.axis == "y" or spec.axis == "z") and
                (spec.type == "joint_angle" or spec.type == "joint_displacement") and
                (spec.axis == "x" or spec.axis == "y" or spec.axis == "z"), "invalid joint binding")
            if spec.limits ~= nil then
                assert(type(spec.limits) == "table" and finite(spec.limits.min) and finite(spec.limits.max) and
                    spec.limits.min <= 0 and spec.limits.max >= 0 and spec.limits.min < spec.limits.max,
                    "invalid joint limits")
            end
            local found
            for _, item in ipairs(model:GetDescendants()) do
                if item:GetAttribute("AssetGeneratorJointId") == spec.id then
                    assert(not found, "duplicate joint id: " .. spec.id)
                    found = item
                end
            end
            assert(found and found:IsA("Motor6D"), "missing Motor6D: " .. spec.id)
            assert(not owners[found], "joint already controlled: " .. spec.id)
            if jointWriteMode == "replicated_c0" then
                assert(found.Transform == CFrame.identity,
                    "replicated_c0 requires identity rest Transform: " .. spec.id)
            end
            local aliases = jointTargetsByInstance[found]
            if not aliases then
                aliases = {}
                jointTargetsByInstance[found] = aliases
            else
                local firstSpec = config.joints[aliases[1]]
                assert(firstSpec.type == spec.type,
                    "joint aliases must use the same channel type: " .. spec.id)
                for _, alias in ipairs(aliases) do
                    assert(config.joints[alias].axis ~= spec.axis,
                        "joint aliases cannot bind the same axis twice: " .. spec.id)
                end
            end
            table.insert(aliases, target)
            joints[target], initial[target], initialC0[target], values[target] =
                found, found.Transform, found.C0, 0
        end
    end
    for target, spec in pairs(config.roots or {}) do
        assert(type(target) == "string" and type(spec) == "table" and type(spec.id) == "string",
            "invalid root binding")
        assert(not rootPart, "runtime supports one model root binding")
        rootPart = model.PrimaryPart
        assert(rootPart and rootPart:IsA("BasePart") and rootPart.Name == spec.id and
            rootPart:IsDescendantOf(model), "root binding must match the model PrimaryPart")
        roots[target] = rootPart
    end
    if rootPart then
        assert(not owners[model], "model root already controlled")
        rootInitial = model:GetPivot()
    end
    local masterInitialAttribute = model:GetAttribute("AssetGeneratorMasterEnabled")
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
    if rootPart then owners[model] = true end
    for _, joint in pairs(joints) do owners[joint] = true end
    for target, effect in pairs(effects) do
        owners[effect] = true
        if not masterEnabled then
            if not effect:IsA("BasePart") then
                effect.Enabled = false
            else effect.Transparency = 1 end
        end
    end
    local active, connection, activeStep, paused, destroyed, state = nil, nil, nil, false, false, nil
    local eventFired = {}
    local lifetimeConnections, lifetimeTracked = {}, {}
    local controller = {}
    local function setJointValue(target, value)
        local spec, joint = config.joints[target], joints[target]
        assert(finite(value) and (not spec.limits or
            (value >= spec.limits.min and value <= spec.limits.max)),
            "joint value exceeds declared limits: " .. tostring(target))
        values[target] = value
        return joint
    end
    local function writeJoint(target)
        local spec, joint = config.joints[target], joints[target]
        local x, y, z = 0, 0, 0
        for _, alias in ipairs(jointTargetsByInstance[joint]) do
            local aliasSpec, aliasValue = config.joints[alias], values[alias]
            if aliasSpec.axis == "x" then x = aliasValue
            elseif aliasSpec.axis == "y" then y = aliasValue
            else z = aliasValue end
        end
        local delta = spec.type == "joint_angle" and CFrame.Angles(x, y, z) or CFrame.new(x, y, z)
        if jointWriteMode == "replicated_c0" then
            -- Transform is not replicated. Move the same rest-relative delta
            -- into C0 for server-driven mechanical rigs without an Animator.
            joint.Transform = CFrame.identity
            joint.C0 = initialC0[target] * initial[target] * delta
        else
            joint.Transform = initial[target] * delta
        end
    end
    local function apply(target, value)
        setJointValue(target, value)
        writeJoint(target)
    end
    local rootOffset, rootYawOffset = Vector3.zero, 0
    local rootRotationOffset = Vector3.zero
    local rootCarryTranslation, rootCarryYaw = Vector3.zero, 0
    local rootCarryRotation = Vector3.zero
    local function rootOrientation(rotation, yaw)
        -- Blender XYZ composes Rz * Ry * Rx; convert each axis and retain
        -- that product order (Blender +Y maps to Roblox -Z).
        return CFrame.Angles(0, yaw + rotation.Z, 0) *
            CFrame.Angles(0, 0, -rotation.Y) * CFrame.Angles(rotation.X, 0, 0)
    end
    local function applyRoot(base, translation, yaw, rotation)
        rootOffset = Vector3.new(translation[1], translation[2], translation[3])
        rootYawOffset = yaw
        rootRotationOffset = Vector3.new(rotation[1], rotation[2], rotation[3])
        model:PivotTo(base * CFrame.new(translation[1], translation[2], translation[3]) *
            rootOrientation(rootRotationOffset, yaw))
    end
    local function sampleRootTrack(track, time)
        local keys = track.keys
        local value = keys[#keys][2]
        for keyIndex = 2, #keys do
            local left, right = keys[keyIndex - 1], keys[keyIndex]
            if time <= right[1] then
                local alpha = math.max(0, (time - left[1]) / (right[1] - left[1]))
                if track.interpolation == "smooth" then alpha = alpha * alpha * (3 - 2 * alpha) end
                if type(left[2]) == "table" then
                    value = {
                        left[2][1] + (right[2][1] - left[2][1]) * alpha,
                        left[2][2] + (right[2][2] - left[2][2]) * alpha,
                        left[2][3] + (right[2][3] - left[2][3]) * alpha,
                    }
                else
                    value = left[2] + (right[2] - left[2]) * alpha
                end
                break
            end
        end
        return value
    end
    local function stop()
        active = nil
        activeStep = nil
        paused = false
        if connection then connection:Disconnect(); connection = nil end
    end
    local function bindingsAlive()
        if rootPart and (not rootPart.Parent or not rootPart:IsDescendantOf(model)) then
            return false
        end
        for _, joint in pairs(joints) do
            if not joint.Parent or not joint:IsDescendantOf(model) then return false end
        end
        for _, effect in pairs(effects) do
            if not effect.Parent or not effect:IsDescendantOf(model) then return false end
        end
        return true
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
                if effects[target].Parent and effects[target]:IsDescendantOf(model) then
                    effects[target].Enabled = masterEnabled and requested
                end
            else
                if effects[target].Parent and effects[target]:IsDescendantOf(model) then
                    effects[target].Transparency = masterEnabled and requested and
                        (effectInitial[target].transparency or 0) or 1
                end
            end
        end
    end
    local masterConnection = model:GetAttributeChangedSignal("AssetGeneratorMasterEnabled"):Connect(function()
        applyMaster(model:GetAttribute("AssetGeneratorMasterEnabled") ~= false)
    end)
    table.insert(lifetimeConnections, masterConnection)
    local function disconnectLifetime()
        for _, listener in ipairs(lifetimeConnections) do listener:Disconnect() end
        lifetimeConnections = {}
        lifetimeTracked = {}
        masterConnection = nil
    end
    local function interrupt()
        if destroyed or not active then return end
        stop()
        state = "interrupted"
    end
    local function watchAncestry(instance)
        if not instance or lifetimeTracked[instance] then return end
        lifetimeTracked[instance] = true
        table.insert(lifetimeConnections, instance.AncestryChanged:Connect(function()
            if active and (not model:IsDescendantOf(workspace) or not bindingsAlive()) then
                interrupt()
            end
        end))
    end
    watchAncestry(model)
    watchAncestry(rootPart)
    for _, joint in pairs(joints) do watchAncestry(joint) end
    for _, effect in pairs(effects) do watchAncestry(effect) end
    table.insert(lifetimeConnections, model.Destroying:Connect(function()
        interrupt()
        controller:Destroy()
    end))
    local function dispatch(clip, id)
        local eventKey = tostring(clip) .. ":" .. tostring(id)
        if eventFired[eventKey] then return false end
        eventFired[eventKey] = true
        return true
    end
    local function connectActiveStep()
        connection = RunService.PreSimulation:Connect(function(dt)
            local step, clipName = activeStep, active
            if not step then return end
            local ok, failure = pcall(step, dt)
            if not ok then
                stop()
                state = "error"
                warn("AssetGenerator mechanism runtime failed for " .. tostring(clipName) .. ": " .. tostring(failure))
            end
        end)
    end
    function controller:Stop()
        assert(not destroyed, "controller destroyed")
        local wasActive = active ~= nil
        stop()
        if wasActive then state = "stopped" end
    end
    function controller:Pause()
        assert(not destroyed, "controller destroyed")
        if not active or paused then return false end
        paused = true
        if connection then connection:Disconnect(); connection = nil end
        return true
    end
    function controller:Resume()
        assert(not destroyed, "controller destroyed")
        if not active or not paused then return false end
        paused = false
        connectActiveStep()
        return true
    end
    function controller:Play(name, options)
        assert(not destroyed, "controller destroyed")
        assert(bindingsAlive(), "mechanism runtime binding was removed; rebind the model")
        local clip = config.clips[name]
        assert(type(clip) == "table" and finite(clip.duration_s) and clip.duration_s > 0 and
            type(clip.targets) == "table" and
            (clip.roots == nil or type(clip.roots) == "table"), "invalid clip")
        if rootMotionOnly then
            assert(next(clip.targets) == nil,
                "rootMotionOnly controller cannot play joint clips")
        end
        options = options or {}
        assert(type(options) == "table", "options must be a table")
        local speed = options.speed or 1
        assert(finite(speed) and speed > 0, "speed must be positive and finite")
        local fadeTime = options.fadeTime
        if fadeTime == nil then fadeTime = 0.2 end
        assert(finite(fadeTime) and fadeTime >= 0 and fadeTime <= 10,
            "fadeTime must be finite and between 0 and 10 seconds")
        local loopStartValues = {}
        local starts, ends = {}, {}
        for target, value in pairs(clip.targets) do
            assert(joints[target], "invalid clip target: " .. tostring(target))
            if type(value) == "table" then
                assert(not clip.loop and type(value.keys) == "table" and #value.keys >= 2 and
                    value.interpolation == "linear", "one-shot curve requires linear multi-key data")
                local previousTime = -1
                for _, key in ipairs(value.keys) do
                    assert(type(key) == "table" and #key == 2 and finite(key[1]) and finite(key[2]) and
                        key[1] > previousTime and key[1] <= clip.duration_s,
                        "one-shot joint keys must be finite and increasing")
                    previousTime = key[1]
                end
                assert(value.keys[1][1] == 0 and value.keys[#value.keys][1] == clip.duration_s,
                    "one-shot joint keys must span the clip")
                starts[target], ends[target] = values[target], value
            elseif clip.loop then
                assert(type(value) == "table" and type(value.keys) == "table" and
                    #value.keys >= 3 and
                    (value.interpolation == "linear" or value.interpolation == "smooth"),
                    "loop target requires a multi-key curve")
                local first = value.keys[1]
                assert(type(first) == "table" and #first == 2 and first[1] == 0 and finite(first[2]),
                    "loop target must start at zero")
                local previousTime = -1
                for _, key in ipairs(value.keys) do
                    assert(type(key) == "table" and #key == 2 and finite(key[1]) and finite(key[2]) and
                        key[1] > previousTime and key[1] <= clip.duration_s,
                        "loop target keys must be finite and increasing")
                    previousTime = key[1]
                end
                local last = value.keys[#value.keys]
                local closes = math.abs(first[2] - last[2]) <= 1e-6
                if config.joints[target].type == "joint_angle" then
                    closes = math.abs((last[2] - first[2] + math.pi) % (2 * math.pi) - math.pi) <= 1e-6
                end
                assert(#value.keys >= 3 and last[1] == clip.duration_s and closes,
                    "loop target must span the clip and close to the same physical pose")
                starts[target] = first[2]
                loopStartValues[target] = values[target]
                ends[target] = value
            else
                assert(finite(value), "invalid clip target: " .. tostring(target))
                starts[target], ends[target] = values[target], value
            end
        end
        local rootTracks, rootBase = {}, nil
        for target, track in pairs(clip.roots or {}) do
            assert(roots[target] and type(track) == "table" and
                (track.translation ~= nil or track.rotation ~= nil or track.yaw ~= nil) and
                (track.translation == nil or type(track.translation) == "table") and
                (track.rotation == nil or type(track.rotation) == "table") and
                (track.yaw == nil or type(track.yaw) == "table"), "invalid root transform target")
            for channel, rootTrack in pairs(track) do
                assert((channel == "translation" or channel == "rotation" or channel == "yaw") and
                    type(rootTrack) == "table" and
                    type(rootTrack.keys) == "table" and #rootTrack.keys >= 2 and
                    (rootTrack.interpolation == "linear" or rootTrack.interpolation == "smooth"),
                    "invalid root channel")
                local previousTime = -1
                for _, key in ipairs(rootTrack.keys) do
                    assert(type(key) == "table" and #key == 2 and finite(key[1]) and
                        key[1] > previousTime and key[1] <= clip.duration_s, "invalid root key time")
                    local validValue = channel == "translation" and type(key[2]) == "table" and
                        #key[2] == 3 and finite(key[2][1]) and finite(key[2][2]) and finite(key[2][3]) or
                        channel == "rotation" and type(key[2]) == "table" and #key[2] == 3 and
                            finite(key[2][1]) and finite(key[2][2]) and finite(key[2][3]) or
                        channel == "yaw" and finite(key[2])
                    assert(validValue, "invalid root key value")
                    previousTime = key[1]
                end
                assert(rootTrack.keys[1][1] == 0 and
                    rootTrack.keys[#rootTrack.keys][1] == clip.duration_s,
                    "root channel keys must span the clip")
                if clip.loop then
                    assert(#rootTrack.keys >= 3, "loop root channel requires three keys")
                    local first, last = rootTrack.keys[1][2], rootTrack.keys[#rootTrack.keys][2]
                    if channel == "translation" then
                        assert(math.abs(first[1] - last[1]) <= 1e-6 and
                            math.abs(first[2] - last[2]) <= 1e-6 and
                            math.abs(first[3] - last[3]) <= 1e-6,
                            "loop root translation must close continuously")
                    elseif channel == "rotation" then
                        for axis = 1, 3 do
                            assert(math.abs((first[axis] - last[axis] + math.pi) % (2 * math.pi) - math.pi) <= 1e-6,
                                "loop root rotation must close continuously")
                        end
                    else
                        assert(math.abs((first - last + math.pi) % (2 * math.pi) - math.pi) <= 1e-6,
                            "loop root yaw must close continuously")
                    end
                end
            end
            rootTracks[target] = track
        end
        local hasRootTracks = next(rootTracks) ~= nil
        assert(hasRootTracks == (clip.root_motion == "runtime"),
            "runtime root_motion requires root tracks and vice versa")
        assert(not (hasRootTracks and next(rootTracks, next(rootTracks)) ~= nil),
            "runtime supports one root transform binding per clip")
        local effectEnds, effectStarts = {}, {}
        for target, change in pairs(clip.effects or {}) do
            assert(effects[target], "invalid effect target")
            if clip.loop then
                assert(type(change) == "table" and type(change.keys) == "table" and #change.keys >= 2,
                    "loop effect requires step keys")
                local previousTime = -1
                for _, key in ipairs(change.keys) do
                    assert(type(key) == "table" and #key == 2 and finite(key[1]) and
                        type(key[2]) == "boolean" and key[1] > previousTime and
                        key[1] <= clip.duration_s, "loop effect keys must be ordered boolean states")
                    previousTime = key[1]
                end
                assert(change.keys[1][1] == 0 and change.keys[#change.keys][1] == clip.duration_s,
                    "loop effect keys must span the clip")
                effectStarts[target] = change.keys[1][2]
            else
                assert(type(change) == "table" and type(change.initial) == "boolean" and type(change.final) == "boolean",
                    "invalid effect target")
                effectEnds[target] = change.final
                effectStarts[target] = change.initial
            end
        end
        local rootEntryTranslation, rootEntryYaw = rootOffset, rootYawOffset
        local rootEntryRotation = rootRotationOffset
        stop()
        if hasRootTracks then
            rootCarryTranslation, rootCarryYaw = rootOffset, rootYawOffset
            rootCarryRotation = rootRotationOffset
            rootBase = model:GetPivot() * rootOrientation(rootRotationOffset, rootYawOffset):Inverse() *
                CFrame.new(-rootOffset)
            rootOffset, rootYawOffset = Vector3.zero, 0
            rootRotationOffset = Vector3.zero
        end
        eventFired = {}
        state = clip.initial_state or "playing"
        for target, initialValue in pairs(effectStarts) do setEffect(target, initialValue) end
        -- Resolve time-zero events synchronously so callers observing GetState()
        -- immediately after Play see the requested state, not a one-frame delay.
        if not clip.loop then
            for index, event in ipairs(clip.events or {}) do
                if event.time_s == 0 and dispatch(name, event.id or index) then
                    if event.type == "effect_state" then setEffect(event.target, event.value)
                    elseif event.type == "state" then state = event.value
                    elseif event.type == "marker" and onMarker then
                        task.spawn(onMarker, event.name, name, event)
                    end
                end
            end
        end
        if hasRootTracks then
            applyRoot(rootBase,
                {rootEntryTranslation.X, rootEntryTranslation.Y, rootEntryTranslation.Z},
                rootEntryYaw,
                {rootEntryRotation.X, rootEntryRotation.Y, rootEntryRotation.Z})
        end
        local elapsed, previousElapsed = 0, 0
        local dirtyJoints = {}
        active = name
        activeStep = function(dt)
            if not model:IsDescendantOf(workspace) or not bindingsAlive() then
                stop(); state = "interrupted"; return
            end
            previousElapsed = elapsed
            elapsed = clip.loop and (elapsed + dt * speed) or
                math.min(clip.duration_s, elapsed + dt * speed)
            local localElapsed = elapsed
            if clip.loop then
                localElapsed = elapsed % clip.duration_s
                if elapsed > 0 and localElapsed == 0 then
                    localElapsed = clip.duration_s
                end
                if math.floor(elapsed / clip.duration_s) - math.floor(previousElapsed / clip.duration_s) > 10000 then
                    stop(); state = "cycle_budget_exceeded"; return
                end
            end
            local t = localElapsed / clip.duration_s
            local eased = t * t * (3 - 2 * t)
            local transitionElapsed = elapsed / speed
            local transitionAlpha = fadeTime == 0 and 1 or math.min(1, transitionElapsed / fadeTime)
            transitionAlpha = transitionAlpha * transitionAlpha * (3 - 2 * transitionAlpha)
            for joint in pairs(dirtyJoints) do dirtyJoints[joint] = nil end
            for target, finish in pairs(ends) do
                local value
                if clip.loop then
                    local keys = clip.targets[target].keys
                    value = keys[#keys][2]
                    for keyIndex = 2, #keys do
                        local left, right = keys[keyIndex - 1], keys[keyIndex]
                        if localElapsed <= right[1] then
                            local alpha = math.max(0, (localElapsed - left[1]) / (right[1] - left[1]))
                            if clip.targets[target].interpolation == "smooth" then
                                alpha = alpha * alpha * (3 - 2 * alpha)
                            end
                            value = left[2] + (right[2] - left[2]) * alpha
                            break
                        end
                    end
                    local entry = loopStartValues[target]
                    value = entry + (value - entry) * transitionAlpha
                elseif type(finish) == "table" then
                    local keys = finish.keys
                    value = keys[#keys][2]
                    for keyIndex = 2, #keys do
                        local left, right = keys[keyIndex - 1], keys[keyIndex]
                        if localElapsed <= right[1] then
                            local alpha = math.max(0, (localElapsed - left[1]) / (right[1] - left[1]))
                            value = left[2] + (right[2] - left[2]) * alpha
                            break
                        end
                    end
                    local authoredStart = keys[1][2]
                    local authoredEnd = keys[#keys][2]
                    local authoredDelta = authoredEnd - authoredStart
                    local progress = math.abs(authoredDelta) <= 1e-8 and 0 or
                        math.max(0, math.min(1, (value - authoredStart) / authoredDelta))
                    local entry = starts[target]
                    value = entry + (authoredEnd - entry) * progress * transitionAlpha
                else
                    value = starts[target] + (finish - starts[target]) * eased
                end
                local joint = setJointValue(target, value)
                dirtyJoints[joint] = target
            end
            -- Multiple semantic axes can alias one Motor6D. Compose all of
            -- them first, then write that joint once per simulation step.
            for _, target in pairs(dirtyJoints) do
                writeJoint(target)
            end
            for target, track in pairs(rootTracks) do
                local sampledTranslation = track.translation and
                    sampleRootTrack(track.translation, localElapsed) or
                    {rootCarryTranslation.X, rootCarryTranslation.Y, rootCarryTranslation.Z}
                local translation = {
                    rootEntryTranslation.X + (sampledTranslation[1] - rootEntryTranslation.X) * transitionAlpha,
                    rootEntryTranslation.Y + (sampledTranslation[2] - rootEntryTranslation.Y) * transitionAlpha,
                    rootEntryTranslation.Z + (sampledTranslation[3] - rootEntryTranslation.Z) * transitionAlpha,
                }
                local sampledYaw = track.yaw and sampleRootTrack(track.yaw, localElapsed) or rootCarryYaw
                local yaw = rootEntryYaw + (sampledYaw - rootEntryYaw) * transitionAlpha
                local sampledRotation = track.rotation and sampleRootTrack(track.rotation, localElapsed) or
                    {rootCarryRotation.X, rootCarryRotation.Y, rootCarryRotation.Z}
                local rotation = {
                    rootEntryRotation.X + (sampledRotation[1] - rootEntryRotation.X) * transitionAlpha,
                    rootEntryRotation.Y + (sampledRotation[2] - rootEntryRotation.Y) * transitionAlpha,
                    rootEntryRotation.Z + (sampledRotation[3] - rootEntryRotation.Z) * transitionAlpha,
                }
                applyRoot(rootBase, translation, yaw, rotation)
            end
            if clip.loop then
                for target, track in pairs(clip.effects or {}) do
                    local value = track.keys[1][2]
                    for keyIndex = 2, #track.keys do
                        local key = track.keys[keyIndex]
                        if localElapsed >= key[1] then value = key[2] else break end
                    end
                    if effectRequested[target] ~= value then setEffect(target, value) end
                end
            else
                for target, finish in pairs(effectEnds) do if t >= 1 then setEffect(target, finish) end end
            end
            for index, event in ipairs(clip.events or {}) do
                if clip.loop then
                    local firstCycle = math.floor(previousElapsed / clip.duration_s)
                    local lastCycle = math.floor(elapsed / clip.duration_s)
                    for eventCycle = firstCycle, lastCycle do
                        local occurrence = eventCycle * clip.duration_s + event.time_s
                        local crossed = occurrence > previousElapsed and occurrence <= elapsed
                        if previousElapsed == 0 and occurrence == 0 then crossed = true end
                        if crossed then
                            if event.type == "effect_state" then setEffect(event.target, event.value)
                            elseif event.type == "state" then state = event.value
                            elseif event.type == "marker" and onMarker then
                                task.spawn(onMarker, event.name, clipName, event)
                            end
                        end
                    end
                elseif elapsed >= event.time_s and dispatch(name, event.id or index) then
                    if event.type == "effect_state" then setEffect(event.target, event.value)
                    elseif event.type == "state" then state = event.value
                    elseif event.type == "marker" and onMarker then
                        task.spawn(onMarker, event.name, clipName, event)
                    end
                end
            end
            if t >= 1 then
                state = clip.state or name
                if not clip.loop then stop() end
            end
        end
        connectActiveStep()
    end
    function controller:GetState() return state, active, paused end
    function controller:Reset()
        assert(not destroyed, "controller destroyed")
        stop()
        if rootInitial and rootPart.Parent and rootPart:IsDescendantOf(model) then
            model:PivotTo(rootInitial)
        end
        rootOffset = Vector3.zero
        rootYawOffset = 0
        rootRotationOffset = Vector3.zero
        rootCarryTranslation, rootCarryYaw = Vector3.zero, 0
        rootCarryRotation = Vector3.zero
        local dirtyJoints = {}
        for target, joint in pairs(joints) do
            if joint.Parent and joint:IsDescendantOf(model) then
                setJointValue(target, 0)
                dirtyJoints[joint] = target
            end
        end
        for joint, target in pairs(dirtyJoints) do
            if joint.Parent and joint:IsDescendantOf(model) then writeJoint(target) end
        end
        for target, initialValue in pairs(effectInitial) do
            local effect = effects[target]
            if effect.Parent and effect:IsDescendantOf(model) then
                if initialValue.enabled ~= nil then setEffect(target, initialValue.enabled)
                else effect.Transparency = initialValue.transparency end
                effect:SetAttribute(initialValue.intendedAttributeName, initialValue.intendedAttribute)
                if effect:IsA("Light") then effect.Brightness = initialValue.brightness end
            end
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
        disconnectLifetime()
        for target, joint in pairs(joints) do
            if joint.Parent and joint:IsDescendantOf(model) then
                joint.C0 = initialC0[target]
                joint.Transform = initial[target]
            end
            owners[joint] = nil
        end
        for target, effect in pairs(effects) do
            local original = effectInitial[target]
            if effect.Parent and effect:IsDescendantOf(model) then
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
            end
            owners[effect] = nil
        end
        if rootPart then
            if rootPart.Parent and rootPart:IsDescendantOf(model) then
                model:PivotTo(rootInitial)
            end
            rootOffset = Vector3.zero
            rootYawOffset = 0
            rootRotationOffset = Vector3.zero
            rootCarryTranslation, rootCarryYaw = Vector3.zero, 0
            rootCarryRotation = Vector3.zero
            owners[model] = nil
        end
        if model.Parent then
            model:SetAttribute("AssetGeneratorMasterEnabled", masterInitialAttribute)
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


def mechanism_config_source(config):
    """Return deterministic Luau source that decodes the canonical JSON config."""
    if not isinstance(config, dict):
        raise ValueError('mechanism runtime config must be an object')
    payload = json.dumps(config, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
    level = ''
    closing = ']' + level + ']'
    while closing in payload:
        level += '='
        closing = ']' + level + ']'
    opening = '[' + level + '['
    source = ('-- Generated mechanism config; edit the MotionSpec source instead.\n'
              'local HttpService = game:GetService("HttpService")\n'
              'local payload = ' + opening + payload + closing + '\n'
              'return HttpService:JSONDecode(payload)\n')
    return source


def generate_mechanism_config(config, output_path):
    """Write an importable Luau config module backed by the canonical JSON sidecar."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(mechanism_config_source(config), encoding='utf-8')
