"""Generate a Roblox AnimationController/Animator playback ModuleScript."""
from pathlib import Path


def _luau_string(value):
    parts = ['"']
    for char in str(value):
        codepoint = ord(char)
        if char == '\\':
            parts.append('\\\\')
        elif char == '"':
            parts.append('\\"')
        elif char == '\n':
            parts.append('\\n')
        elif char == '\r':
            parts.append('\\r')
        elif codepoint < 32 or codepoint == 127:
            parts.append('\\{:03d}'.format(codepoint))
        else:
            parts.append(char)
    parts.append('"')
    return ''.join(parts)


def generate_animation_player(animations, output_path):
    """Write a Luau module with explicit empty ID slots for verified clips."""
    if not isinstance(animations, list):
        raise ValueError('animations debe ser una lista')
    records = []
    seen = set()
    priorities = {'Core', 'Idle', 'Movement', 'Action', 'Action2', 'Action3', 'Action4'}
    for animation in animations:
        if not isinstance(animation, dict):
            raise ValueError('cada animation debe ser un objeto')
        logical_id = animation.get('logical_id')
        looped = animation.get('looped', False)
        priority = animation.get('priority', 'Action')
        if not isinstance(logical_id, str) or not logical_id.strip() or logical_id in seen:
            raise ValueError('logical_id de animación debe ser único y no vacío')
        if not isinstance(looped, bool):
            raise ValueError('looped debe ser booleano: ' + logical_id)
        if priority not in priorities:
            raise ValueError('priority debe ser un Enum.AnimationPriority válido: ' + logical_id)
        seen.add(logical_id)
        records.append((logical_id, looped, priority))
    records.sort()
    config = '{' + ', '.join(
        '[' + _luau_string(identifier) + '] = {looped = ' +
        ('true' if looped else 'false') + ', priority = ' +
        _luau_string(priority) + '}'
        for identifier, looped, priority in records) + '}'
    source = '''-- Generated animation playback harness. No remote asset IDs are fabricated.
local Player = {}
local CONFIG = __ANIMATION_CONFIG__
local RunService = game:GetService("RunService")
local KeyframeSequenceProvider = game:GetService("KeyframeSequenceProvider")
local IDS = {}
local tracks = setmetatable({}, {__mode = "k"})
local cleanupEntry

for logicalId in pairs(CONFIG) do IDS[logicalId] = "" end

function Player.setId(logicalId, assetId)
    assert(CONFIG[logicalId], "Unknown logical animation ID: " .. tostring(logicalId))
    assert(type(assetId) == "string", "assetId must be a decimal ID or rbxassetid:// ID")
    local digits = string.match(assetId, "^rbxassetid://(%d+)$") or string.match(assetId, "^(%d+)$")
    assert(digits and digits ~= "0", "assetId must contain a real positive numeric ID")
    IDS[logicalId] = "rbxassetid://" .. digits
    for model, modelTracks in pairs(tracks) do
        local cached = modelTracks[logicalId]
        if cached then
            cleanupEntry(cached, true)
            modelTracks[logicalId] = nil
        end
    end
end

local function getAnimator(model)
    assert(model and model:IsA("Model"), "AnimationPlayer expects a Model")
    assert(model:IsDescendantOf(workspace), "Model must be parented under Workspace before loading")
    local humanoid = model:FindFirstChildOfClass("Humanoid")
    local owner = humanoid or model:FindFirstChildOfClass("AnimationController")
    if not owner then
        assert(RunService:IsServer(), "Create AnimationController on the server for replicated playback")
        owner = Instance.new("AnimationController")
        owner.Name = "AssetGeneratorAnimationController"
        owner.Parent = model
    end
    local animator = owner:FindFirstChildOfClass("Animator")
    if not animator then
        assert(RunService:IsServer(), "Create Animator on the server for replicated playback")
        animator = Instance.new("Animator")
        animator.Parent = owner
    end
    return animator
end

local function configureTrack(track, config, options)
    local looped = if options.looped == nil then config.looped else options.looped
    assert(type(looped) == "boolean", "looped must be a boolean")
    local priority = options.priority or config.priority
    if type(priority) == "string" then priority = Enum.AnimationPriority[priority] end
    assert(typeof(priority) == "EnumItem", "priority must be an AnimationPriority name or EnumItem")
    local ok, err = pcall(function()
        track.Looped = looped
        track.Priority = priority
    end)
    return ok, err
end

cleanupEntry = function(entry, stopTrack)
    if entry.track then
        if stopTrack then pcall(function() entry.track:Stop(0.1) end) end
    end
    if entry.endedConnection then pcall(function() entry.endedConnection:Disconnect() end) end
    for connection in pairs(entry.markerConnections or {}) do
        pcall(function() connection:Disconnect() end)
    end
    entry.markerConnections = {}
    if entry.animation then pcall(function() entry.animation:Destroy() end) end
end

local function watchEntry(model, logicalId, entry)
    if entry.endedConnection then entry.endedConnection:Disconnect() end
    entry.endedConnection = entry.track.Ended:Connect(function()
        local current = tracks[model]
        if current and current[logicalId] == entry then
            cleanupEntry(entry, false)
            current[logicalId] = nil
        end
    end)
end

function Player.load(model, logicalId, options)
    options = options or {}
    assert(type(options) == "table", "options must be a table")
    local config = CONFIG[logicalId]
    assert(config, "Unknown logical animation ID: " .. tostring(logicalId))
    local animationId = IDS[logicalId]
    assert(animationId and animationId ~= "", "Set the uploaded Animation asset ID first: " .. logicalId)
    local animator = getAnimator(model)
    local modelTracks = tracks[model]
    if not modelTracks then modelTracks = {}; tracks[model] = modelTracks end
    local cached = modelTracks[logicalId]
    if cached and cached.animator == animator then
        local cache_valid, alive = pcall(function()
            return cached.track.Parent ~= nil and cached.animation.Parent == animator and
                cached.animation.AnimationId == animationId and animator:IsDescendantOf(workspace)
        end)
        if cache_valid and alive then
            local configured, configureError = configureTrack(cached.track, config, options)
            if not configured then return nil, tostring(configureError) end
            return cached.track
        end
        cleanupEntry(cached, true)
        modelTracks[logicalId] = nil
    end
    local animation = Instance.new("Animation")
    animation.Name = logicalId
    animation.AnimationId = animationId
    animation.Parent = animator
    local ok, trackOrError = pcall(function() return animator:LoadAnimation(animation) end)
    if not ok then
        animation:Destroy()
        warn("[AssetGenerator] Failed to load " .. logicalId .. ": " .. tostring(trackOrError))
        return nil, tostring(trackOrError)
    end
    local track = trackOrError
    local entry = {track = track, animation = animation, animator = animator,
                   markerConnections = {}}
    modelTracks[logicalId] = entry
    local configured, configureError = configureTrack(track, config, options)
    if not configured then
        cleanupEntry(entry, true)
        modelTracks[logicalId] = nil
        return nil, tostring(configureError)
    end
    return track
end

function Player.onMarker(model, logicalId, markerName, callback)
    assert(type(markerName) == "string" and #markerName > 0,
           "markerName must be a non-empty string")
    assert(type(callback) == "function", "callback must be a function")
    local track, loadError = Player.load(model, logicalId)
    if not track then return nil, loadError end
    local entry = tracks[model] and tracks[model][logicalId]
    if not entry then return nil, "AnimationTrack entry expired while connecting marker" end
    local ok, connection = pcall(function()
        return track:GetMarkerReachedSignal(markerName):Connect(callback)
    end)
    if not ok then return nil, tostring(connection) end
    entry.markerConnections[connection] = true
    return connection
end

function Player.play(model, logicalId, options)
    options = options or {}
    assert(type(options) == "table", "options must be a table")
    assert(options.stopOthers == nil or type(options.stopOthers) == "boolean",
           "stopOthers must be a boolean")
    for _, key in ipairs({"fadeTime", "weight", "speed"}) do
        local value = options[key]
        if value ~= nil then
            assert(type(value) == "number" and value == value and math.abs(value) < math.huge,
                   key .. " must be finite")
        end
    end
    assert(options.fadeTime == nil or options.fadeTime >= 0, "fadeTime must be non-negative")
    assert(options.weight == nil or options.weight >= 0, "weight must be non-negative")
    assert(options.speed == nil or options.speed > 0, "speed must be positive")
    local track, loadError = Player.load(model, logicalId, options)
    if not track then return nil, loadError end
    local modelTracks = tracks[model]
    local entry = modelTracks and modelTracks[logicalId]
    if entry then watchEntry(model, logicalId, entry) end
    local ok, playError = pcall(function()
        track:Play(options.fadeTime or 0.1, options.weight or 1, options.speed or 1)
    end)
    if not ok then
        if entry and entry.endedConnection then
            entry.endedConnection:Disconnect()
            entry.endedConnection = nil
        end
        warn("[AssetGenerator] Failed to play " .. logicalId .. ": " .. tostring(playError))
        return nil, tostring(playError)
    end
    if options.stopOthers then
        local fadeTime = options.fadeTime or 0.1
        for otherId, otherEntry in pairs(modelTracks) do
            if otherId ~= logicalId and otherEntry.track then
                local playingOk, isPlaying = pcall(function() return otherEntry.track.IsPlaying end)
                if playingOk and isPlaying then
                    pcall(function() otherEntry.track:Stop(fadeTime) end)
                end
            end
        end
    end
    print("[AssetGenerator] Playing " .. logicalId .. " (" .. tostring(track.Length) .. " seconds)")
    return track
end

-- Studio-only local preview. RegisterKeyframeSequence creates a temporary ID;
-- it does not upload or publish an Animation asset.
function Player.playPreview(model, sequence, options)
    options = options or {}
    assert(type(options) == "table", "options must be a table")
    for _, key in ipairs({"fadeTime", "weight", "speed"}) do
        local value = options[key]
        if value ~= nil then
            assert(type(value) == "number" and value == value and math.abs(value) < math.huge,
                   key .. " must be finite")
        end
    end
    assert(options.fadeTime == nil or options.fadeTime >= 0, "fadeTime must be non-negative")
    assert(options.weight == nil or options.weight >= 0, "weight must be non-negative")
    assert(options.speed == nil or options.speed > 0, "speed must be positive")
    assert(sequence and sequence:IsA("KeyframeSequence"),
           "playPreview expects a KeyframeSequence")
    local animator = getAnimator(model)
    local ok, temporaryId = pcall(function()
        return KeyframeSequenceProvider:RegisterKeyframeSequence(sequence)
    end)
    if not ok then return nil, tostring(temporaryId) end
    local animation = Instance.new("Animation")
    animation.Name = sequence.Name .. "_LocalPreview"
    animation.AnimationId = temporaryId
    animation.Parent = animator
    local loaded, trackOrError = pcall(function()
        return animator:LoadAnimation(animation)
    end)
    if not loaded then
        animation:Destroy()
        return nil, tostring(trackOrError)
    end
    local track = trackOrError
    local config = {looped = false, priority = "Action"}
    local configured, configureError = configureTrack(track, config, options)
    if not configured then
        pcall(function() track:Stop(0.1) end)
        animation:Destroy()
        return nil, tostring(configureError)
    end
    local played, playError = pcall(function()
        track:Play(options.fadeTime or 0.1, options.weight or 1, options.speed or 1)
    end)
    if not played then
        pcall(function() track:Stop(0.1) end)
        animation:Destroy()
        return nil, tostring(playError)
    end
    local released = false
    local function release()
        if released then return false end
        released = true
        pcall(function() track:Stop(0.1) end)
        animation:Destroy()
        return true
    end
    return track, release
end

function Player.stop(model, logicalId, fadeTime)
    assert(type(fadeTime) == "nil" or (type(fadeTime) == "number" and
           fadeTime == fadeTime and math.abs(fadeTime) < math.huge and fadeTime >= 0),
           "fadeTime must be finite and non-negative")
    local modelTracks = tracks[model]
    local cached = modelTracks and modelTracks[logicalId]
    if not cached then return false end
    local ok, err = pcall(function() cached.track:Stop(fadeTime or 0.1) end)
    if not ok then return false, tostring(err) end
    return true
end

function Player.release(model)
    local modelTracks = tracks[model]
    if not modelTracks then return 0 end
    local count = 0
    for _, cached in pairs(modelTracks) do
        if cached.endedConnection then cached.endedConnection:Disconnect() end
        cleanupEntry(cached, true)
        count += 1
    end
    tracks[model] = nil
    return count
end

return Player
'''.replace('__ANIMATION_CONFIG__', config)
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding='utf-8')
    return path
